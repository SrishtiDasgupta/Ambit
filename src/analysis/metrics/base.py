"""Base types for metric computation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np


@dataclass
class MetricResult:
    """Statistical summary of a metric distribution across runs."""

    metric_name: str
    task_id: str
    n_runs: int
    values: List[float]  # Raw per-run values
    mean: float
    std: float
    minimum: float
    maximum: float
    p5: float   # 5th percentile
    p95: float  # 95th percentile
    median: float

    @classmethod
    def from_values(
        cls, metric_name: str, task_id: str, values: List[float]
    ) -> "MetricResult":
        """Compute a MetricResult from a list of per-run values."""
        arr = np.array(values, dtype=float)
        if len(arr) == 0:
            return cls(
                metric_name=metric_name,
                task_id=task_id,
                n_runs=0,
                values=[],
                mean=0.0, std=0.0, minimum=0.0, maximum=0.0,
                p5=0.0, p95=0.0, median=0.0,
            )
        return cls(
            metric_name=metric_name,
            task_id=task_id,
            n_runs=len(arr),
            values=values,
            mean=float(np.mean(arr)),
            std=float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
            minimum=float(np.min(arr)),
            maximum=float(np.max(arr)),
            p5=float(np.percentile(arr, 5)),
            p95=float(np.percentile(arr, 95)),
            median=float(np.median(arr)),
        )

    def to_dict(self) -> dict:
        return {
            "metric": self.metric_name,
            "task": self.task_id,
            "n": self.n_runs,
            "mean": round(self.mean, 4),
            "std": round(self.std, 4),
            "min": round(self.minimum, 4),
            "max": round(self.maximum, 4),
            "p5": round(self.p5, 4),
            "p95": round(self.p95, 4),
            "median": round(self.median, 4),
        }
