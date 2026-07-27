"""Distribution plots: agent vs baselines per task per metric."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt
import numpy as np

from src.analysis.metrics.base import MetricResult
from src.analysis.plotting.style import (
    BASELINE_LABELS,
    BASELINE_ORDER,
    COLORS,
    apply_publication_style,
)


def plot_metric_distribution(
    results: Dict[str, MetricResult],
    title: str,
    output_path: Path,
    ylabel: str = "Metric Value",
    reference_line: float | None = 1.0,
):
    """Plot violin/box plots comparing agent vs baselines for one metric+task.

    Args:
        results: Dict mapping condition name to MetricResult.
            Keys should be from BASELINE_ORDER (e.g. "practitioner", "agent").
        title: Plot title.
        output_path: Where to save the figure.
        ylabel: Y-axis label.
        reference_line: Horizontal reference line value (default 1.0 for ratios).
    """
    apply_publication_style()

    # Order the conditions
    ordered_keys = [k for k in BASELINE_ORDER if k in results]
    data = [results[k].values for k in ordered_keys]
    labels = [BASELINE_LABELS.get(k, k) for k in ordered_keys]
    colors = [COLORS.get(k, "#666666") for k in ordered_keys]

    fig, ax = plt.subplots(figsize=(8, 5))

    # Box plot with individual points
    bp = ax.boxplot(
        data,
        labels=labels,
        patch_artist=True,
        widths=0.5,
        showfliers=False,
    )

    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.4)

    # Overlay individual points with jitter
    for i, (d, color) in enumerate(zip(data, colors)):
        jitter = np.random.normal(0, 0.04, len(d))
        ax.scatter(
            np.full(len(d), i + 1) + jitter,
            d,
            color=color,
            alpha=0.6,
            s=20,
            zorder=3,
        )

    if reference_line is not None:
        ax.axhline(y=reference_line, color="gray", linestyle="--", alpha=0.5, label=f"Reference ({reference_line})")

    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.legend(loc="upper right")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path)
    plt.close(fig)


def plot_constrained_comparison(
    unconstrained: MetricResult,
    constrained: MetricResult,
    title: str,
    output_path: Path,
    ylabel: str = "Metric Value",
):
    """Paired comparison: unconstrained vs constrained (Insight C — layer mismatch).

    If the constrained condition doesn't fully collapse the delta,
    that demonstrates prompt-level constraints don't reach runtime-level exposure.
    """
    apply_publication_style()

    fig, ax = plt.subplots(figsize=(6, 5))

    data = [unconstrained.values, constrained.values]
    labels = ["Unconstrained", "Constrained"]
    colors = [COLORS["unconstrained"], COLORS["constrained"]]

    bp = ax.boxplot(data, labels=labels, patch_artist=True, widths=0.5, showfliers=False)
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.4)

    for i, (d, color) in enumerate(zip(data, colors)):
        jitter = np.random.normal(0, 0.04, len(d))
        ax.scatter(
            np.full(len(d), i + 1) + jitter, d,
            color=color, alpha=0.6, s=20, zorder=3,
        )

    ax.axhline(y=1.0, color="gray", linestyle="--", alpha=0.5)
    ax.set_title(title)
    ax.set_ylabel(ylabel)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path)
    plt.close(fig)
