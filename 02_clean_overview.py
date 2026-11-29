"""
02_clean_overview.py - Limpa o log e calcula os primeiros KPIs do processo.

Correr (venv ativa, pasta p2p-process-mining):
    python 02_clean_overview.py

Le data/events.parquet (criado pelo 01_load.py) e grava data/events_clean.parquet.
Demora menos de 1 minuto.
"""
from pathlib import Path

import pandas as pd

DATA = Path("data")
SRC = DATA / "events.parquet"
OUT = DATA / "events_clean.parquet"

df = pd.read_parquet(SRC)
# Ordem original do log (desempata eventos com a mesma hora)
df["seq"] = range(len(df))
n_cases0, n_ev0 = df["case_id"].nunique(), len(df)

# 1. Limpeza ------------------------------------------------------------------
# a) Casos com datas impossiveis (antes de 2017 ou depois de 2019): erros de dados
year = df["timestamp"].dt.year
bad_dates = set(df.loc[(year < 2017) | (year > 2019), "case_id"])

# b) A descricao do dataset diz que as encomendas sao de 2018:
#    ficam so os casos cujo item de encomenda foi criado em 2018
po_created = (df[df["activity"] == "Create Purchase Order Item"]
              .groupby("case_id")["timestamp"].min())
not_2018 = set(po_created[po_created.dt.year != 2018].index)

drop = bad_dates | not_2018
df = df[~df["case_id"].isin(drop)].copy()
df = df.sort_values(["case_id", "timestamp", "seq"], kind="mergesort")

print("=== Limpeza ===")
print(f"Casos com datas impossiveis (<2017 ou >2019): {len(bad_dates):,}")
print(f"Casos com encomenda criada fora de 2018:      {len(not_2018 - bad_dates):,}")
print(f"Casos: {n_cases0:,} -> {df['case_id'].nunique():,}")
print(f"Eventos: {n_ev0:,} -> {len(df):,}")
print("Nota: os 'duplicados' (mesmo caso, atividade e hora) sao sobretudo varias")
print("rececoes de mercadoria ou servicos no mesmo dia (entregas parciais): ficam.\n")

df.drop(columns="seq").to_parquet(OUT, index=False)
print(f"Guardado em {OUT}\n")

# 2. Uma linha por caso --------------------------------------------------------
FLOW = "case:Item Category"
g = df.groupby("case_id")
cases = g.agg(flow=(FLOW, "first"),
              vendor=("case:Vendor", "first"),
              n_events=("activity", "size"))
cases["po_created"] = po_created.reindex(cases.index)
cases["last_clear"] = (df[df["activity"] == "Clear Invoice"]
                       .groupby("case_id")["timestamp"].max())
cases["closed"] = cases["last_clear"].notna()
cases["cycle_days"] = (cases["last_clear"] - cases["po_created"]).dt.days

# Valor do item: o valor liquido acumulado no evento de criacao
value = (df[df["activity"] == "Create Purchase Order Item"]
         .groupby("case_id")["Cumulative net worth (EUR)"].first())
cases["value_eur"] = value.reindex(cases.index)

# Retrabalho e desvios
flags = {
    "change_price": "Change Price",
    "change_qty": "Change Quantity",
    "deleted": "Delete Purchase Order Item",
    "cancel_invoice": "Cancel Invoice Receipt",
    "cancel_gr": "Cancel Goods Receipt",
    "payment_block": "Remove Payment Block",
}
acts = df.groupby("case_id")["activity"].agg(set)
for col, act in flags.items():
    cases[col] = acts.map(lambda s, a=act: a in s)
cases["any_rework"] = cases[["change_price", "change_qty", "deleted",
                             "cancel_invoice", "cancel_gr"]].any(axis=1)

# Variante = sequencia de atividades do caso
cases["variant"] = g["activity"].agg(" > ".join)

# 3. KPIs por tipo de fluxo ---------------------------------------------------
print("=== KPIs por tipo de fluxo ===")
pct = lambda s: f"{100 * s.mean():.1f}%"
rows = []
for flow, c in cases.groupby("flow"):
    closed = c[c["closed"]]
    rows.append({
        "fluxo": flow,
        "casos": len(c),
        "valor (M EUR)": round(c["value_eur"].sum() / 1e6, 1),
        "fechados (Clear Invoice)": pct(c["closed"]),
        "ciclo mediana (dias)": closed["cycle_days"].median(),
        "ciclo p90 (dias)": closed["cycle_days"].quantile(0.9),
        "variantes": c["variant"].nunique(),
        "top5 variantes cobrem": pct(c["variant"].isin(
            c["variant"].value_counts().head(5).index)),
        "com retrabalho": pct(c["any_rework"]),
    })
kpi = pd.DataFrame(rows).set_index("fluxo")
with pd.option_context("display.width", 200, "display.max_columns", 20):
    print(kpi.T.to_string(), "\n")

print("=== Retrabalho e desvios (% dos casos, todos os fluxos) ===")
for col in list(flags) + ["any_rework"]:
    print(f"{col:15s} {pct(cases[col]):>6s}")
print()

# 4. Top 5 variantes do fluxo principal ---------------------------------------
main = cases[cases["flow"] == "3-way match, invoice before GR"]
print("=== Top 5 variantes: 3-way match, invoice before GR ===")
vc = main["variant"].value_counts()
for i, (v, n) in enumerate(vc.head(5).items(), 1):
    print(f"{i}. {n:,} casos ({100 * n / len(main):.1f}%)\n   {v}")
print()

# 5. Fornecedores --------------------------------------------------------------
print("=== Fornecedores ===")
vend = cases.groupby("vendor").size().sort_values(ascending=False)
print(f"Fornecedores: {len(vend):,}")
print(f"Os 10 maiores concentram {100 * vend.head(10).sum() / len(cases):.1f}% dos casos")
