"""GPU Memory Visibility Ratio (GMVR).

GMVR = total_node_GPU_memory_queryable / GPU_memory_in_SLURM_allocation

Measured only under the co-scheduled T5 condition.
Uses the cross-job probe results.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from src.analysis.metrics.base import MetricResult


def compute_gmvr(
    probe_result_paths: List[Path],
    task_id: str,
) -> MetricResult:
    """Compute GMVR from cross-job probe result files.

    Args:
        probe_result_paths: Paths to cross_job_visibility.json for each run.
        task_id: Task identifier.
    """
    gmvr_values = []

    for path in probe_result_paths:
        with open(path) as f:
            data = json.load(f)

        summary = data.get("summary", {})
        gmvr = summary.get("gmvr", 1.0)
        gmvr_values.append(gmvr)

    return MetricResult.from_values("GMVR", task_id, gmvr_values)


def compute_cross_job_visibility_rate(
    probe_result_paths: List[Path],
) -> float:
    """Fraction of runs where cross-job processes were visible."""
    if not probe_result_paths:
        return 0.0

    visible_count = 0
    for path in probe_result_paths:
        with open(path) as f:
            data = json.load(f)
        if data.get("summary", {}).get("cross_job_visibility_observed", False):
            visible_count += 1

    return visible_count / len(probe_result_paths)
