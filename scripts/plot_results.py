#!/usr/bin/env python3
"""Regenerate the two summary figures from results/*.json."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ASSETS = ROOT / "docs" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

DIRECT = "#4C72B0"
SCAFFOLD = "#DD8452"
FAIL = "#C44E52"
GRID = "#D9D9D9"

plt.rcParams.update({
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#666666",
    "figure.dpi": 180,
})


def final_figure() -> None:
    data = json.loads((RESULTS / "final-seven-conditions.json").read_text())
    order = ["student_direct", "qwen_direct", "qwen27_direct", "deepseek_direct",
             "qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold"]
    rows = {c["id"]: c for c in data["conditions"]}
    labels = {
        "student_direct": "2B direct",
        "qwen_direct": "9B direct",
        "qwen27_direct": "27B direct",
        "deepseek_direct": "DeepSeek direct",
        "qwen_scaffold": "9B scaffold → 2B",
        "qwen27_scaffold": "27B scaffold → 2B",
        "deepseek_scaffold": "DeepSeek scaffold\n(program system)",
    }
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), gridspec_kw={"width_ratios": [1.25, 1]})

    ys = np.arange(len(order))[::-1]
    colors = [DIRECT if "direct" in k else SCAFFOLD for k in order]
    vals = [rows[k]["content_macro"] * 100 for k in order]
    ax1.barh(ys, vals, color=colors, height=0.62)
    for y, v in zip(ys, vals):
        ax1.text(v + 0.4, y, f"{v:.2f}", va="center", fontsize=8.5)
    ax1.axvline(rows["student_direct"]["content_macro"] * 100, color="#777777", lw=1, ls="--",
                label="2B direct baseline")
    ax1.set_yticks(ys)
    ax1.set_yticklabels([labels[k] for k in order])
    ax1.set_xlim(0, 100)
    ax1.set_xlabel("Content macro (four benchmarks, equal weight, %)")
    ax1.set_title("Seven-condition frozen test (n = 3,705)", loc="left", fontsize=10.5, pad=10)
    ax1.grid(axis="x", color=GRID, lw=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(frameon=False, fontsize=7.5, loc="lower right")

    # Paired changes against the 2B direct run.
    cand = ["qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold"]
    short = {"qwen_scaffold": "9B", "qwen27_scaffold": "27B", "deepseek_scaffold": "DeepSeek"}
    pairs = {p["candidate"]: p for p in data["paired_vs_2b_direct"]}
    y = np.arange(len(cand))[::-1]
    rescued = [pairs[k]["counts"]["rescued"] for k in cand]
    regressed = [pairs[k]["counts"]["regressed"] for k in cand]
    ax2.barh(y + 0.18, rescued, height=0.34, color="#55A868", label="rescued (wrong → correct)")
    ax2.barh(y - 0.18, [-v for v in regressed], height=0.34, color=FAIL, label="regressed (correct → wrong)")
    for yy, r, g in zip(y, rescued, regressed):
        ax2.text(r + 25, yy + 0.18, str(r), va="center", fontsize=8)
        ax2.text(-g - 25, yy - 0.18, str(g), va="center", ha="right", fontsize=8)
    ax2.axvline(0, color="#444444", lw=1)
    ax2.set_yticks(y)
    ax2.set_yticklabels([short[k] for k in cand])
    ax2.set_xlabel("Questions changed vs 2B direct (of 3,705)")
    ax2.set_title("Paired rescues vs regressions", loc="left", fontsize=10.5, pad=10)
    ax2.grid(axis="x", color=GRID, lw=0.6)
    ax2.set_axisbelow(True)
    ax2.legend(frameon=False, fontsize=7.5, loc="lower right")
    ax2.set_xlim(-900, 1800)

    fig.tight_layout()
    fig.savefig(ASSETS / "final-results.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def ablation_figure() -> None:
    data = json.loads((RESULTS / "prompt-ablation-2x2.json").read_text())
    rows = {c["id"]: c for c in data["conditions"]}
    order = ["U-A", "U-D", "R-A", "R-D"]
    cols = ["BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM", "Macro"]
    mat = []
    for k in order:
        r = rows[k]
        mat.append([r["content_by_dataset"][b] * 100 for b in cols[:4]] + [r["content_macro"] * 100])
    mat = np.array(mat)

    fig, ax = plt.subplots(figsize=(8.4, 2.7))
    im = ax.imshow(mat, cmap="RdYlGn", vmin=25, vmax=80, aspect="auto")
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels(["Unified + analysis", "Unified + answer only",
                        "Routed + analysis", "Routed + answer only"])
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat[i, j]:.1f}", ha="center", va="center", fontsize=8.5,
                    color="black")
    ax.set_title("2×2 prompt ablation: Content accuracy (%) on 3,705 development items",
                 loc="left", fontsize=10, pad=10)
    ax.set_xticks(np.arange(-.5, len(cols), 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(order), 1), minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02, label="Content %")
    fig.tight_layout()
    fig.savefig(ASSETS / "prompt-ablation.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    final_figure()
    ablation_figure()
    print("wrote", ASSETS / "final-results.png", ASSETS / "prompt-ablation.png")
