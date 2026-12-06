"""Create the two-panel figure from released row-level results."""

import json
from pathlib import Path
import matplotlib.pyplot as plt

root = Path("results")
groups = json.loads((root / "scores.json").read_text())
perf = json.loads((root / "performance.json").read_text())
labels = {
    "GSM8K": "GSM8K",
    "BBH ": "BIG-Bench Hard",
    "MATH L4-5 direct": "MATH hard · direct",
    "MATH L4-5 thinking": "MATH hard · thinking",
    "HumanEval": "HumanEval",
    "MMLU-Pro ": "MMLU-Pro",
    "Chinese structured instructions": "Chinese structured JSON",
    "Bilingual grounded QA": "Bilingual evidence QA",
    "Native tool calls": "Native tool calls",
    "Multi-turn correction": "Multi-turn correction",
    "Long-context two-key retrieval": "Long retrieval · strict JSON",
    "Chart vision": "Chart reading",
}
palette = ["#1565a7", "#c45712"]
names = ["Qwen3.8 · RTX PRO 6000", "Qwen4 · DGX Spark"]
fig, (ax, bx) = plt.subplots(
    1,
    2,
    figsize=(13.4, 6.6),
    gridspec_kw={"width_ratios": [1.25, 1]},
    layout="constrained",
)
for i, (prefix, label) in enumerate(labels.items()):
    rows = [v for k, v in groups.items() if k.startswith(prefix)]
    n = sum(r["n"] for r in rows)
    values = [sum(r[key] for r in rows) / n * 100 for key in ("workstation", "spark")]
    ax.plot(values, [i + 0.11, i - 0.11], color="#c4cbd2", lw=1, zorder=1)
    for j, v in enumerate(values):
        ax.scatter(
            v,
            i + (0.11 if j == 0 else -0.11),
            s=43,
            marker="o" if j == 0 else "D",
            color=palette[j],
            zorder=2,
            label=names[j] if i == 0 else None,
        )
ax.set_yticks(
    range(len(labels)),
    [
        f"{label}  (n={sum(v['n'] for k, v in groups.items() if k.startswith(prefix))})"
        for prefix, label in labels.items()
    ],
)
ax.invert_yaxis()
ax.set_xlim(-3, 104)
ax.set_xlabel("Cases passed (%)")
ax.set_title("Paired task accuracy", loc="left", weight="bold")
ordered = ["math", "code", "prose", "Chinese analysis"]
for i, k in enumerate(ordered):
    for j, key in enumerate(("workstation", "spark")):
        v = perf[k][key]["decode_tok_s"]
        y = i + (-0.17 if j == 0 else 0.17)
        bx.barh(y, v, height=0.29, color=palette[j])
        bx.text(v + 1, y, f"{v:.1f}", va="center", fontsize=10)
bx.set_yticks(
    range(4), ["Math explanation", "Python code", "English story", "Chinese analysis"]
)
bx.invert_yaxis()
bx.set_xlim(0, max(perf[k][m]["decode_tok_s"] for k in perf for m in perf[k]) * 1.2)
bx.set_title("Single-stream decode", loc="left", weight="bold")
bx.set_xlabel("Output tokens/s · median of four runs")
for panel in (ax, bx):
    panel.spines[["top", "right", "left"]].set_visible(False)
    panel.grid(axis="x", color="#e1e6e9", linewidth=0.7)
    panel.tick_params(axis="y", length=0)
    panel.set_axisbelow(True)
ax.legend(
    loc="lower left", bbox_to_anchor=(-0.01, 1.055), ncol=2, frameon=False, fontsize=9
)
fig.savefig(root / "comparison.png", dpi=155, bbox_inches="tight")
