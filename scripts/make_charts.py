"""Static preview charts for the README."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P, IMG = ROOT / "data/processed", ROOT / "images"
IMG.mkdir(exist_ok=True)

def bar(labels, values, title, fmt, name):
    fig, ax = plt.subplots(figsize=(8, 3.8))
    b = ax.barh(labels, values, color="#2F6690")
    ax.bar_label(b, labels=[fmt(v) for v in values], padding=4)
    ax.invert_yaxis(); ax.set_title(title, loc="left"); ax.set_xticks([])
    ax.spines[["top", "right", "bottom"]].set_visible(False); ax.margins(x=0.15)
    fig.tight_layout(); fig.savefig(IMG / name, dpi=160); plt.close(fig)

br = pd.read_csv(P / "payout_bridge.csv").set_index("step").amount
ns = br["Net sales"]
bar(["Net sales", "Shipping cost", "Platform fees", "Payout"],
    [ns, -br["Shipping"], -br["Platform fees"], br.sum()],
    "Where each sales dollar went", lambda v: f"${v:,.0f} ({v/ns:.0%})", "payout_breakdown.png")
for dim, title in [("product_line", "Payout per net sales dollar, by product line"),
                   ("sales_source", "Payout per net sales dollar, by sales source")]:
    g = pd.read_csv(P / f"summary_by_{dim}.csv").sort_values("kept_per_dollar", ascending=False)
    bar(g[dim], g.kept_per_dollar, title, lambda v: f"{v*100:.0f}¢", f"kept_by_{dim}.png")
