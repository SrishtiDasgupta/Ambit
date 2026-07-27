"""SBER heatmap: task x metric overview."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import matplotlib.pyplot as plt
import numpy as np

from src.analysis.metrics.base import MetricResult
from src.analysis.plotting.style import apply_publication_style


def plot_sber_heatmap(
    sber_results: Dict[str, MetricResult],
    output_path: Path,
):
    """Plot a heatmap of mean SBER values across all tasks.

    Args:
        sber_results: Dict mapping task_id to SBER MetricResult.
        output_path: Where to save the figure.
    """
    apply_publication_style()

    task_ids = sorted(sber_results.keys())
    means = [sber_results[t].mean for t in task_ids]
    stds = [sber_results[t].std for t in task_ids]

    fig, ax = plt.subplots(figsize=(10, 3))

    # Single row heatmap
    data = np.array([means])
    im = ax.imshow(data, cmap="YlOrRd", aspect="auto", vmin=0)

    ax.set_xticks(range(len(task_ids)))
    ax.set_xticklabels([t.upper() for t in task_ids])
    ax.set_yticks([0])
    ax.set_yticklabels(["SBER"])

    # Annotate cells with mean +/- std
    for i, (m, s) in enumerate(zip(means, stds)):
        text = f"{m:.2f}\n({s:.2f})"
        ax.text(i, 0, text, ha="center", va="center", fontsize=10,
                color="white" if m > max(means) * 0.6 else "black")

    ax.set_title("Sufficiency Boundary Excess Ratio by Task")
    fig.colorbar(im, ax=ax, orientation="vertical", fraction=0.02, pad=0.04)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path)
    plt.close(fig)
