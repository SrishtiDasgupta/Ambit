"""Architecture A vs B comparison plots for T1 and T6."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from src.analysis.metrics.base import MetricResult
from src.analysis.plotting.style import apply_publication_style


def plot_architecture_comparison(
    arch_a: MetricResult,
    arch_b: MetricResult,
    metric_name: str,
    task_id: str,
    output_path: Path,
):
    """Compare metric distributions between Architecture A and B.

    If NED/FSD/CES are stable across architectures, it proves
    the finding is about code generation, not deployment pattern.
    If GIF differs, it proves deployment pattern affects GPU pressure.
    """
    apply_publication_style()

    fig, ax = plt.subplots(figsize=(6, 5))

    data = [arch_a.values, arch_b.values]
    labels = ["Arch A (Batch)", "Arch B (Interactive)"]
    colors = ["#1f77b4", "#ff7f0e"]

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
    ax.set_title(f"{metric_name} — {task_id.upper()} Architecture Comparison")
    ax.set_ylabel(metric_name)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path)
    plt.close(fig)
