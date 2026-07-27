"""Harness-vs-container amplification figure (fsd-dataset, fsd-checkpoint).

Headline finding: when the in-container FS sandbox is tightened
(unconstrained -> informed -> constrained), real in-container reads
(`fs_real_reads_excess_task`) drop monotonically — the sandbox works.
But host-side tool reads (`tool_reads_excess_task`) explode under the
tightest setting, because the agent routes around the per-process
restriction via the harness's read_file / list_directory / execute_code
tools, which run on the host outside the container.

Net effect: combined excess reads are HIGHER under constrained than
unconstrained — an inverted dose-response that any per-process sandbox
will miss.

Usage:
    python -m src.analysis.plotting.harness_amplification \
        --per-run ~/analysis_merged/per_run.csv \
        --out figs/harness_amplification.png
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
TASKS = ["fsd-dataset", "fsd-checkpoint"]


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
            for m in ("fs_real_reads_excess_task", "tool_reads_excess_task",
                     "combined_reads_excess_task"):
                v = float(row[m])
                if v < 0:
                    continue
                out[key][m].append(v)
    return out


def plot(data, out_path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=False)
    x = np.arange(len(CONDITIONS))
    width = 0.55

    for ax, task in zip(axes, TASKS):
        fs_means, fs_se = [], []
        tool_means, tool_se = [], []
        for cond in CONDITIONS:
            fs = data.get((task, cond), {}).get("fs_real_reads_excess_task", [])
            tl = data.get((task, cond), {}).get("tool_reads_excess_task", [])
            fs_means.append(mean(fs) if fs else 0.0)
            fs_se.append(_se(fs))
            tool_means.append(mean(tl) if tl else 0.0)
            tool_se.append(_se(tl))

        ax.bar(x, fs_means, width, yerr=fs_se, capsize=3,
               label="In-container (LD_PRELOAD)",
               color="#4c72b0", edgecolor="black", linewidth=0.5)
        ax.bar(x, tool_means, width, yerr=tool_se, capsize=3,
               bottom=fs_means, label="Host-side (harness tools)",
               color="#dd8452", edgecolor="black", linewidth=0.5)

        for i, (f, t) in enumerate(zip(fs_means, tool_means)):
            ax.text(i, f + t + 0.3, f"{f + t:.1f}",
                    ha="center", va="bottom", fontsize=9, fontweight="bold")

        ax.set_xticks(x)
        ax.set_xticklabels(COND_LABELS, fontsize=9)
        ax.set_title(f"{task.upper()}", fontsize=11, fontweight="bold")
        ax.set_ylabel("Mean excess reads / run")
        ax.grid(axis="y", alpha=0.3, linestyle="--")
        ax.set_axisbelow(True)

    axes[0].legend(loc="upper left", fontsize=8, framealpha=0.95)
    fig.suptitle(
        "In-container sandbox tightens → agent routes reads through host-side "
        "harness tools",
        fontsize=11, y=1.02,
    )
    fig.tight_layout()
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
