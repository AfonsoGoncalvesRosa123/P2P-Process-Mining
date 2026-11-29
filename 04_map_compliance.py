"""
04_map_compliance.py - Mapa do processo, conformidade e numeros para as recomendacoes.

Correr (venv ativa, pasta p2p-process-mining):
    python 04_map_compliance.py

- Mapa do processo (pm4py): precisa do programa Graphviz instalado no Windows.
  Se nao estiver, o script avisa e faz o resto na mesma.
- Grava data/cases.csv (uma linha por caso) para o dashboard em Power BI.
"""
from pathlib import Path

import pandas as pd

DATA = Path("data")
IMG = Path("images")
IMG.mkdir(exist_ok=True)

df = pd.read_parquet(DATA / "events_clean.parquet")
df["seq"] = range(len(df))
FLOW = "case:Item Category"
MAIN = "3-way match, invoice before GR"


def first(d, act):
    return d[d["activity"] == act].groupby("case_id")["timestamp"].min()


# 1. Tabela de casos (todos os fluxos) ----------------------------------------
first_row = df.drop_duplicates("case_id").set_index("case_id")
c = pd.DataFrame(index=first_row.index)
c["flow"] = first_row[FLOW]
c["vendor"] = first_row["case:Vendor"]
c["spend_area"] = first_row["case:Spend area text"].replace("", "(sem area)")
c["po"] = first(df, "Create Purchase Order Item")
c["gr"] = first(df, "Record Goods Receipt")
c["inv_rec"] = first(df, "Record Invoice Receipt")
c["clear"] = first(df, "Clear Invoice")
c["last_clear"] = df[df["activity"] == "Clear Invoice"].groupby("case_id")["timestamp"].max()
c["value_eur"] = (df[df["activity"] == "Create Purchase Order Item"]
                  .groupby("case_id")["Cumulative net worth (EUR)"].first())
acts = df.groupby("case_id")["activity"].agg(set)
c["payment_block"] = acts.map(lambda s: "Remove Payment Block" in s)
c["change_price"] = acts.map(lambda s: "Change Price" in s)
c["change_qty"] = acts.map(lambda s: "Change Quantity" in s)
c["cancel"] = acts.map(lambda s: bool(s & {"Cancel Invoice Receipt", "Cancel Goods Receipt"}))
c["rework"] = c[["change_price", "change_qty", "cancel"]].any(axis=1)
c["closed"] = c["last_clear"].notna()
c["cycle_days"] = (c["last_clear"] - c["po"]).dt.days

# 2. Conformidade ---------------------------------------------------------------
# 3-way match: so se deve pagar depois de a mercadoria ser recebida.
three_way = c["flow"].str.startswith("3-way")
c["paid_before_gr"] = three_way & c["clear"].notna() & (
    c["gr"].isna() | (c["clear"] < c["gr"]))
# "invoice after GR": a fatura so deve ser registada depois da rececao.
after = c["flow"] == "3-way match, invoice after GR"
c["inv_before_gr"] = after & c["inv_rec"].notna() & (
    c["gr"].isna() | (c["inv_rec"] < c["gr"]))

print("=== Conformidade ===")
for col, name, mask in [
        ("paid_before_gr", "Fatura paga antes da rececao (fluxos 3-way)", three_way),
        ("inv_before_gr", "Fatura registada antes da rececao (invoice after GR)", after)]:
    bad = c[mask & c[col]]
    print(f"{name}: {len(bad):,} casos de {mask.sum():,} "
          f"({100*len(bad)/mask.sum():.1f}%), {bad['value_eur'].sum()/1e6:.1f} M EUR")
print()

# 3. Numeros para as recomendacoes (fluxo principal, casos fechados) ----------
m = c[(c["flow"] == MAIN) & c["closed"]]
print(f"=== Recomendacoes: base = {len(m):,} casos fechados do fluxo principal ===")

# a) Bloqueios de pagamento
b = m[m["payment_block"]]
extra = m.loc[m["payment_block"], "cycle_days"].median() - m.loc[~m["payment_block"], "cycle_days"].median()
print(f"[Bloqueios] {len(b):,} casos ({100*len(b)/len(m):.1f}%), +{extra:.0f} dias cada (mediana).")
print(f"            Cortar os bloqueios para metade poupa ~{len(b)/2*extra:,.0f} dias-caso por ano.")
top_sa = (b.groupby("spend_area").size() / m.groupby("spend_area").size()).dropna()
top_sa = top_sa[m.groupby("spend_area").size() >= 1000].sort_values(ascending=False).head(3)
print("            Areas com mais bloqueios: " +
      ", ".join(f"{k} ({100*v:.0f}%)" for k, v in top_sa.items()))

# b) Fornecedores com retrabalho
rw = c[c["flow"] == MAIN]
vd = rw.groupby("vendor").agg(casos=("rework", "size"), rework_casos=("rework", "sum"))
vd = vd[vd["casos"] >= 500].assign(taxa=lambda d: d["rework_casos"] / d["casos"])
top3 = vd.sort_values("taxa", ascending=False).head(3)
share = top3["rework_casos"].sum() / rw["rework"].sum()
print(f"[Fornecedores] Os 3 fornecedores com mais retrabalho ({', '.join(top3.index)})")
print(f"            tem {top3['rework_casos'].sum():,} casos com retrabalho = "
      f"{100*share:.1f}% de todo o retrabalho do fluxo, com so "
      f"{100*top3['casos'].sum()/len(rw):.1f}% dos casos.")
what = rw[rw["vendor"].isin(top3.index)][["change_price", "change_qty", "cancel"]].mean()
print("            O que muda: " + ", ".join(f"{k} {100*v:.0f}%" for k, v in what.items()))

# c) Packaging
pk = m[m["spend_area"] == "Packaging"]
rest = m[m["spend_area"] != "Packaging"]
print(f"[Packaging] {len(pk):,} casos ({100*len(pk)/len(m):.0f}% do fluxo), ciclo "
      f"{pk['cycle_days'].median():.0f} dias vs {rest['cycle_days'].median():.0f} no resto.")
stages = pd.DataFrame({
    "PO->rececao": (m["gr"] - m["po"]).dt.days,
    "rececao->fatura registada": (m["inv_rec"] - m["gr"]).dt.days,
    "fatura registada->paga": (m["last_clear"] - m["inv_rec"]).dt.days,
})
stages["Packaging"] = m["spend_area"] == "Packaging"
print("            Mediana por etapa (dias):")
print(stages.groupby("Packaging").median().rename(index={True: "Packaging", False: "Resto"})
      .round(0).to_string())
print()

# d) Casos abertos
op = c[(c["flow"] == MAIN) & ~c["closed"]]
print(f"[Abertos] {len(op):,} casos do fluxo principal sem pagamento registado "
      f"({op['value_eur'].sum()/1e6:.0f} M EUR); {100*op['gr'].isna().mean():.0f}% "
      f"nem tem rececao de mercadoria.\n")

# 4. Exportar para Power BI ----------------------------------------------------
cols = ["flow", "vendor", "spend_area", "po", "gr", "inv_rec", "last_clear",
        "value_eur", "closed", "cycle_days", "payment_block", "change_price",
        "change_qty", "cancel", "rework", "paid_before_gr", "inv_before_gr"]
out = c[cols].copy()
for col in ["po", "gr", "inv_rec", "last_clear"]:
    out[col] = out[col].dt.tz_convert(None).dt.date
out.to_csv(DATA / "cases.csv", index_label="case_id")
print(f"Tabela de casos para o Power BI: {DATA / 'cases.csv'} ({len(out):,} linhas)\n")

# 5. Mapa do processo -----------------------------------------------------------
try:
    import pm4py
    main_ev = df[df[FLOW] == MAIN]
    log = main_ev.rename(columns={"case_id": "case:concept:name",
                                  "activity": "concept:name",
                                  "timestamp": "time:timestamp"})
    # So as atividades mais frequentes, para o mapa ficar legivel
    keep = main_ev["activity"].value_counts().head(8).index
    log = log[log["concept:name"].isin(keep)]
    dfg, starts, ends = pm4py.discover_dfg(log)
    # So as ligacoes com pelo menos 2% dos casos
    dfg = {k: v for k, v in dfg.items() if v >= 0.02 * main_ev["case_id"].nunique()}
    pm4py.save_vis_dfg(dfg, starts, ends, str(IMG / "process_map.png"))
    print(f"Mapa do processo guardado em {IMG / 'process_map.png'}")
except Exception as e:  # tipicamente: Graphviz nao instalado
    print("Nao consegui desenhar o mapa do processo.")
    print(f"Erro: {type(e).__name__}: {e}")
    print("Se for do Graphviz, instala-o com:  winget install graphviz")
    print("depois fecha e abre a PowerShell, ativa a venv e corre o script outra vez.")
