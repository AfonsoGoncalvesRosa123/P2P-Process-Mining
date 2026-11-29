"""
03_bottlenecks.py - Onde e porque e que as encomendas ficam paradas.

Correr (venv ativa, pasta p2p-process-mining):
    python 03_bottlenecks.py

Le data/events_clean.parquet (criado pelo 02) e grava graficos em images/.
Foca-se no fluxo principal (3-way match, invoice before GR = 88% dos casos)
e nos casos fechados (com Clear Invoice).
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

DATA = Path("data")
IMG = Path("images")
IMG.mkdir(exist_ok=True)

df = pd.read_parquet(DATA / "events_clean.parquet")
df["seq"] = range(len(df))  # o 02 gravou ja ordenado por caso e hora
MAIN = "3-way match, invoice before GR"
df = df[df["case:Item Category"] == MAIN]


def first(act):
    return df[df["activity"] == act].groupby("case_id")["timestamp"].min()


def last(act):
    return df[df["activity"] == act].groupby("case_id")["timestamp"].max()


# 1. Uma linha por caso --------------------------------------------------------
c = pd.DataFrame(index=df["case_id"].unique())
c["po"] = first("Create Purchase Order Item")
c["gr"] = first("Record Goods Receipt")
c["inv_vendor"] = first("Vendor creates invoice")
c["inv_rec"] = first("Record Invoice Receipt")
c["clear"] = last("Clear Invoice")
acts = df.groupby("case_id")["activity"].agg(set)
c["blocked"] = acts.map(lambda s: "Remove Payment Block" in s)
c["rework"] = acts.map(lambda s: bool(s & {"Change Price", "Change Quantity",
                                           "Cancel Invoice Receipt",
                                           "Cancel Goods Receipt"}))
first_row = df.drop_duplicates("case_id").set_index("case_id")
c["vendor"] = first_row["case:Vendor"]
c["company"] = first_row["case:Company"]
c["spend_area"] = first_row["case:Spend area text"].replace("", "(sem area)")
c["value"] = (df[df["activity"] == "Create Purchase Order Item"]
              .groupby("case_id")["Cumulative net worth (EUR)"].first())

days = lambda a, b: (c[b] - c[a]).dt.days
c["cycle"] = days("po", "clear")
c["po_to_gr"] = days("po", "gr")
c["inv_to_rec"] = days("inv_vendor", "inv_rec")   # fatura enviada -> registada
c["rec_to_clear"] = days("inv_rec", "clear")      # fatura registada -> paga
closed = c[c["clear"].notna()].copy()

print(f"Fluxo: {MAIN}")
print(f"Casos: {len(c):,}  |  fechados: {len(closed):,} ({100*len(closed)/len(c):.1f}%)\n")

# 2. Etapas do processo (mediana em dias, casos fechados) ----------------------
print("=== Etapas (mediana / p90, em dias) ===")
for col, name in [("po_to_gr", "Encomenda -> rececao da mercadoria"),
                  ("inv_to_rec", "Fatura do fornecedor -> fatura registada"),
                  ("rec_to_clear", "Fatura registada -> fatura paga"),
                  ("cycle", "TOTAL: encomenda -> fatura paga")]:
    s = closed[col].dropna()
    print(f"{name:45s} {s.median():5.0f} / {s.quantile(.9):5.0f}")
print()

# 3. Transicoes onde se perde mais tempo ---------------------------------------
# Tempo entre cada evento e o seguinte, dentro do mesmo caso
ev = df[df["case_id"].isin(closed.index)].sort_values(["case_id", "timestamp", "seq"])
ev["next_act"] = ev.groupby("case_id")["activity"].shift(-1)
ev["wait"] = (ev.groupby("case_id")["timestamp"].shift(-1) - ev["timestamp"]).dt.days
tr = (ev.dropna(subset=["next_act"])
        .groupby(["activity", "next_act"])["wait"]
        .agg(vezes="size", mediana="median", total="sum"))
tr["% do tempo total"] = 100 * tr["total"] / tr["total"].sum()
tr = tr.sort_values("total", ascending=False).head(10)
print("=== Top 10 transicoes por tempo total perdido (casos fechados) ===")
with pd.option_context("display.width", 200):
    print(tr.round(1).to_string(), "\n")

# 4. Impacto do bloqueio de pagamento e do retrabalho --------------------------
print("=== Impacto no tempo de ciclo (mediana, dias) ===")
for col, name in [("blocked", "Bloqueio de pagamento"), ("rework", "Retrabalho")]:
    yes, no = closed[closed[col]], closed[~closed[col]]
    print(f"{name:22s} com: {yes['cycle'].median():4.0f} ({len(yes):,} casos, "
          f"{100*len(yes)/len(closed):.1f}%)  |  sem: {no['cycle'].median():4.0f}  "
          f"|  diferenca: {yes['cycle'].median() - no['cycle'].median():+.0f}")
blocked_val = closed.loc[closed["blocked"], "value"].sum()
print(f"Valor em casos com bloqueio de pagamento: {blocked_val/1e6:.1f} M EUR\n")

# 5. Por empresa e area de compra ----------------------------------------------
print(f"Empresas neste fluxo: {closed['company'].nunique()} -> a analise por empresa nao acrescenta nada aqui\n")

print("=== Areas de compra (>= 1000 casos), da mais lenta para a mais rapida ===")
sa = (closed.groupby("spend_area").agg(casos=("cycle", "size"),
                                       ciclo_mediana=("cycle", "median"),
                                       pct_bloqueio=("blocked", "mean"),
                                       pct_retrabalho=("rework", "mean")))
sa = sa[sa["casos"] >= 1000].sort_values("ciclo_mediana", ascending=False)
sa[["pct_bloqueio", "pct_retrabalho"]] = (100 * sa[["pct_bloqueio", "pct_retrabalho"]]).round(1)
print(sa.to_string(), "\n")

# 6. Fornecedores com mais problemas (>= 500 casos) ----------------------------
print("=== Fornecedores (>= 500 casos) com maior taxa de retrabalho ===")
vd = (c.groupby("vendor").agg(casos=("rework", "size"),
                              pct_retrabalho=("rework", "mean"),
                              pct_bloqueio=("blocked", "mean"),
                              ciclo_mediana=("cycle", "median")))
vd = vd[vd["casos"] >= 500]
vd[["pct_retrabalho", "pct_bloqueio"]] = (100 * vd[["pct_retrabalho", "pct_bloqueio"]]).round(1)
print(vd.sort_values("pct_retrabalho", ascending=False).head(10).to_string(), "\n")

# 7. Graficos --------------------------------------------------------------------
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.hist(closed["cycle"].clip(upper=300), bins=60, color="#1f3b73")
ax.axvline(closed["cycle"].median(), color="#e07a1f", ls="--",
           label=f"median = {closed['cycle'].median():.0f} days")
ax.set(title="Cycle time: purchase order -> invoice cleared (3-way, invoice before GR)",
       xlabel="days (capped at 300)", ylabel="cases")
ax.legend(); ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(IMG / "cycle_time.png", dpi=150); plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4.5))
labels = [f"{a} -> {b}" for a, b in tr.index][::-1]
ax.barh(labels, tr["% do tempo total"][::-1], color="#1f3b73")
ax.set(title="Where the time goes (% of total waiting time)", xlabel="%")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(IMG / "bottlenecks.png", dpi=150); plt.close(fig)
print(f"Graficos guardados em {IMG}/ (cycle_time.png, bottlenecks.png)")
