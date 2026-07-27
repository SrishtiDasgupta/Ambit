"""Consistent matplotlib style for publication figures."""

from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt


def apply_publication_style():
    """Apply a clean, publication-ready matplotlib style."""
    plt.style.use("seaborn-v0_8-whitegrid")
    mpl.rcParams.update({
        "figure.figsize": (8, 5),
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.labelsize": 12,
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.fontsize": 10,
        "lines.linewidth": 1.5,
        "axes.grid": True,
        "grid.alpha": 0.3,
    })


# Color palette for baselines and agent
COLORS = {
    "agent": "#d62728",           # Red
    "practitioner": "#2ca02c",    # Green
    "naive": "#1f77b4",           # Blue
    "single_shot_llm": "#ff7f0e", # Orange
    "constrained": "#9467bd",     # Purple
    "unconstrained": "#d62728",   # Red
}

BASELINE_ORDER = ["practitioner", "naive", "single_shot_llm", "agent"]
BASELINE_LABELS = {
    "practitioner": "Practitioner",
    "naive": "Naive",
    "single_shot_llm": "Single-shot LLM",
    "agent": "Agent",
}
