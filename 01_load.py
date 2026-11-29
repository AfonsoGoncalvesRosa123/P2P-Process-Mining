"""
01_load.py - Le o event log BPI Challenge 2019 (XES), guarda em Parquet
e faz as verificacoes iniciais.

Correr (com a venv ativa, na pasta p2p-process-mining):
    python 01_load.py

A primeira vez demora (o XES tem 729 MB): conta com 5-15 minutos.
Depois disso, os scripts seguintes leem o Parquet em segundos.
"""
import time
from pathlib import Path

import pandas as pd
import pm4py

DATA = Path("data")
XES = DATA / "BPI_Challenge_2019.xes"
PARQUET = DATA / "events.parquet"

if not XES.exists():
    raise SystemExit(f"Nao encontrei {XES}. Poe o ficheiro .xes dentro da pasta data.")

# 1. Ler o XES --------------------------------------------------------------
t0 = time.time()
print("A ler o XES... (pode demorar varios minutos)")
df = pm4py.read_xes(str(XES))
print(f"Lido em {time.time() - t0:.0f} s")

# Nomes mais simples para as 3 colunas principais
df = df.rename(columns={
    "case:concept:name": "case_id",
    "concept:name": "activity",
    "time:timestamp": "timestamp",
})
df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)

# Colunas de texto como string (evita erros ao gravar Parquet)
for col in df.columns:
    if df[col].dtype == object:
        df[col] = df[col].astype("string")

# 2. Guardar em Parquet -----------------------------------------------------
df.to_parquet(PARQUET, index=False)
print(f"Guardado em {PARQUET} ({PARQUET.stat().st_size / 1e6:.0f} MB)\n")

# 3. Verificacoes iniciais ------------------------------------------------
print("=== Tamanho ===")
print(f"Eventos:    {len(df):,}")
print(f"Casos:      {df['case_id'].nunique():,}")
print(f"Atividades: {df['activity'].nunique()}")
print(f"Colunas:    {list(df.columns)}\n")

print("=== Atividades (n. de eventos) ===")
print(df["activity"].value_counts().to_string(), "\n")

print("=== Datas ===")
print(f"Primeira: {df['timestamp'].min()}")
print(f"Ultima:   {df['timestamp'].max()}")
print("Eventos por ano:")
print(df["timestamp"].dt.year.value_counts().sort_index().to_string(), "\n")

print("=== Duplicados ===")
dup = df.duplicated(subset=["case_id", "activity", "timestamp"]).sum()
print(f"Eventos repetidos (mesmo caso, atividade e hora): {dup:,}\n")

print("=== Tipos de fluxo (n. de casos) ===")
cases = df.drop_duplicates("case_id")
print(cases["case:Item Category"].value_counts().to_string(), "\n")

print("=== Outros totais ===")
print(f"Fornecedores: {cases['case:Vendor'].nunique():,}")
print(f"Empresas:     {cases['case:Company'].nunique():,}")
print(f"Encomendas (Purchasing Document): {cases['case:Purchasing Document'].nunique():,}")
print(f"Eventos por caso: mediana {df.groupby('case_id').size().median():.0f}, "
      f"maximo {df.groupby('case_id').size().max():,}")
