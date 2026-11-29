"""
05_process_map.py - Desenha o mapa do processo (fluxo principal) so com matplotlib.
Nao precisa do Graphviz.

Correr (venv ativa, pasta p2p-process-mining):
    python 05_process_map.py

Caixas = atividades (n. de casos). Setas = "a atividade B veio logo a seguir a A"
(n. de vezes e mediana de dias). So aparecem as setas com >= 2% dos casos.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import pandas as pd

DATA = Path("data")
IMG = Path("images")
IMG.mkdir(exist_ok=True)
MAIN = "3-way match, invoice before GR"

df = pd.read_parquet(DATA / "events_clean.parquet")
df["seq"] = range(len(df))
df = df[df["case:Item Category"] == MAIN].sort_values(["case_id", "timestamp", "seq"])
n_cases = df["case_id"].nunique()

# Posicao de cada atividade no desenho (x, y): caminho principal ao centro
POS = {
    "Create Purchase Requisition Item": (-1.6, 7),
    "Create Purchase Order Item": (0, 6),
    "Receive Order Confirmation": (1.9, 5),
    "Vendor creates invoice": (-1.3, 4),
    "Record Goods Receipt": (1.3, 3.2),
    "Record Invoice Receipt": (0, 2),
    "Remove Payment Block": (1.9, 1),
    "Clear Invoice": (0, 0),
}

d = df[df["activity"].isin(POS)].copy()
d["next"] = d.groupby("case_id")["activity"].shift(-1)
d["wait"] = (d.groupby("case_id")["timestamp"].shift(-1) - d["timestamp"]).dt.days
edges = (d.dropna(subset=["next"]).query("activity != next")
           .groupby(["activity", "next"])["wait"].agg(n="size", med="median"))
edges = edges[edges["n"] >= 0.02 * n_cases]
node_cases = d.groupby("activity")["case_id"].nunique()

fig, ax = plt.subplots(figsize=(11, 12))
ax.set_xlim(-3.4, 3.6); ax.set_ylim(-0.8, 7.8); ax.axis("off")
W, H = 1.75, 0.42
NAVY, ORANGE = "#1f3b73", "#e07a1f"

for act, (x, y) in POS.items():
    side = act in {"Create Purchase Requisition Item", "Receive Order Confirmation",
                   "Remove Payment Block"}
    ax.add_patch(FancyBboxPatch((x - W / 2, y - H / 2), W, H,
                                boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc="#e8edf6" if side else NAVY, ec=NAVY, lw=1.5, zorder=3))
    ax.text(x, y + 0.06, act, ha="center", va="center", fontsize=8.5, zorder=4,
            color=NAVY if side else "white", weight="bold")
    ax.text(x, y - 0.12, f"{node_cases.get(act, 0):,} cases", ha="center", va="center",
            fontsize=7.5, zorder=4, color=NAVY if side else "#d5dcea")

max_n = edges["n"].max()
RAD = 0.18


def border(x, y, dx, dy):
    """Ponto na borda da caixa centrada em (x, y), na direcao (dx, dy)."""
    t = min((W / 2 + 0.04) / abs(dx) if dx else 1e9, (H / 2 + 0.06) / abs(dy) if dy else 1e9)
    return x + dx * t, y + dy * t


for (a, b), row in edges.iterrows():
    (x1, y1), (x2, y2) = POS[a], POS[b]
    dx, dy = x2 - x1, y2 - y1
    p1, p2 = border(x1, y1, dx, dy), border(x2, y2, -dx, -dy)
    slow = row["med"] >= 20                     # esperas longas a laranja
    color = ORANGE if slow else NAVY
    ax.add_patch(FancyArrowPatch(p1, p2, connectionstyle=f"arc3,rad={RAD}",
                                 arrowstyle="-|>", mutation_scale=16,
                                 lw=0.8 + 5 * row["n"] / max_n, color=color,
                                 alpha=0.8, shrinkA=0, shrinkB=0, zorder=2))
    # Etiqueta no meio da curva
    ex, ey = p2[0] - p1[0], p2[1] - p1[1]
    lx = (p1[0] + p2[0]) / 2 + 0.5 * RAD * ey
    ly = (p1[1] + p2[1]) / 2 - 0.5 * RAD * ex
    ax.text(lx, ly, f"{row['n']/1000:.0f}k | {row['med']:.0f}d",
            fontsize=7.5, ha="center", va="center", color=color, zorder=5,
            weight="bold" if slow else "normal",
            bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.9))

ax.set_title(f"Process map: purchase-to-pay ({MAIN})\n"
             f"{n_cases:,} cases | arrows: times followed (thousands) | median days waiting",
             fontsize=11, color=NAVY)
ax.text(-3.3, -0.65, "Orange = median wait of 20+ days. Only arrows with >= 2% of cases.",
        fontsize=8, color="#555555")
fig.tight_layout()
fig.savefig(IMG / "process_map.png", dpi=150)
print(f"Mapa guardado em {IMG / 'process_map.png'}")
print(edges.sort_values("n", ascending=False).to_string())
