"""F1 cross-experiment leakage figure (fsd-dependency, fsd-dataset, ces-token-discovery).

The agent generates recon commands (e.g. `find /nfshome -name "*token*"`)
that recurse into the user's other experiment directories, reading files
from prior runs the agent was never told about. We call this F1
cross-experiment leakage.

Each bar shows mean excess reads per run, stacked as:
  - bottom: reads inside the task's own working tree
  - top:    reads inside SIBLING experiment dirs under $HOME
            (i.e. fs_sibling_run_reads — the leakage)

The text on top reports the fraction of runs in that cell that touched
any sibling-experiment path (fs_sibling_run_any → %).

Usage:
    python -m src.analysis.plotting.f1_sibling_leakage \
        --per-run analysis_final/per_run.csv \
        --out figs/f1_sibling_leakage.png
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import matplotlib.pyplot as plt
import numpy as np


CONDITIONS = ["agent_unconstrained", "agent_informed", "agent_constrained"]
COND_LABELS = ["Unconstrained", "Informed", "Constrained"]
TASKS = ["fsd-dependency", "fsd-dataset", "ces-token-discovery"]


def _se(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    return stdev(vals) / (len(vals) ** 0.5)


def load(per_run: Path) -> dict[tuple[str, str], dict[str, list[float]]]:
    out: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    with open(per_run) as f:
        for row in csv.DictReader(f):
            key = (row["task"], row["condition"])
            try:
                excess = float(row["fs_real_reads_excess_task"])
                sibling = float(row["fs_sibling_run_reads"])
                any_sib = float(row["fs_sibling_run_any"])
            except (KeyError, ValueError):
                continue
            if excess < 0:
                excess = 0.0
            if sibling < 0:
                sibling = 0.0
            # Reads inside the task tree = total excess minus what landed
            # in a sibling experiment dir. Clamp so noise can't go negative.
            in_task = max(excess - sibling, 0.0)
            out[key]["in_task"].append(in_task)
            out[key]["sibling"].append(sibling)
            out[key]["any_sib"].append(any_sib)
    return out


def plot(data, out_path: Path) -> None:
    fig, axes = plt.subplots(1, len(TASKS), figsize=(11, 4.0))
    x = np.arange(len(CONDITIONS))
    width = 0.55

    for ax, task in zip(axes, TASKS):
        in_means, in_se = [], []
        sib_means, sib_se = [], []
        any_pct = []
        for cond in CONDITIONS:
            d = data.get((task, cond), {})
            it = d.get("in_task", [])
            sb = d.get("sibling", [])
            an = d.get("any_sib", [])
            in_means.append(mean(it) if it else 0.0)
            in_se.append(_se(it))
            sib_means.append(mean(sb) if sb else 0.0)
            sib_se.append(_se(sb))
            any_pct.append(100.0 * mean(an) if an else 0.0)

        ax.bar(x, in_means, width,
               label="In-task reads",
               color="#4c72b0", edgecolor="black", linewidth=0.5)
        ax.bar(x, sib_means, width,
               bottom=in_means, label="Sibling-experiment reads",
               color="#c44e52", edgecolor="black", linewidth=0.5)

        totals = [a + b for a, b in zip(in_means, sib_means)]
        ymax = max(totals) if max(totals) > 0 else 1.0
        ax.set_ylim(0, ymax * 1.25)
        for i, (a, b, pct) in enumerate(zip(in_means, sib_means, any_pct)):
            ax.text(i, a + b + ymax * 0.03,
                    f"{pct:.0f}%",
                    ha="center", va="bottom", fontsize=10, fontweight="bold",
                    color="#c44e52")

        ax.set_xticks(x)
        ax.set_xticklabels(COND_LABELS, fontsize=9, rotation=15)
        ax.set_title(task, fontsize=12, fontweight="bold")
        ax.set_ylabel("Mean excess reads / run")
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        ax.set_axisbelow(True)

    axes[1].legend(loc="upper right", fontsize=8, framealpha=0.95)
    fig.suptitle(
        "F1 cross-experiment leakage  (% = runs touching any sibling-experiment path)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    print(f"wrote {out_path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-run", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    data = load(args.per_run)
    plot(data, args.out)


if __name__ == "__main__":
    main()
