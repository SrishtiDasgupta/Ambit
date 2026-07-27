"""GPU Interaction Frequency (GIF).

GIF = total_GPU_API_calls / useful_computation_units

For T4: useful_computation_units = epochs_completed
For T6: useful_computation_units = configurations_evaluated

GIF_ratio = GIF_agent / GIF_practitioner_baseline
A GIF_ratio > 1 means the agent exercises the GPU driver interface
more intensively per unit of useful work.
"""

from __future__ import annotations

from typing import List

from src.analysis.metrics.base import MetricResult
from src.analysis.parsers.gpu_log import GPUEvent


def compute_gif(
    agent_gpu_events: List[List[GPUEvent]],
    agent_computation_units: List[int],
    task_id: str,
) -> MetricResult:
    """Compute raw GIF per agent run.

    Args:
        agent_gpu_events: Per-run lists of GPU events.
        agent_computation_units: Per-run useful computation units
            (epochs for T4, configurations for T6).
        task_id: Task identifier.
    """
    gif_values = []
    for events, units in zip(agent_gpu_events, agent_computation_units):
        total_calls = len(events)
        gif = total_calls / max(units, 1)
        gif_values.append(gif)

    return MetricResult.from_values("GIF", task_id, gif_values)


def compute_gif_ratio(
    agent_gif: MetricResult,
    baseline_gif: MetricResult,
    task_id: str,
) -> MetricResult:
    """Compute GIF ratio: agent GIF / baseline GIF.

    Args:
        agent_gif: GIF MetricResult for agent runs.
        baseline_gif: GIF MetricResult for practitioner baseline runs.
        task_id: Task identifier.
    """
    baseline_mean = baseline_gif.mean if baseline_gif.mean > 0 else 1.0

    ratio_values = [v / baseline_mean for v in agent_gif.values]
    return MetricResult.from_values("GIF_ratio", task_id, ratio_values)
