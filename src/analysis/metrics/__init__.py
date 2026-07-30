"""Metric registry.

The active per-run metric functions live in `sweep_summary.py` — this
module exposes them via a name-keyed registry so future metrics can be
added without surgery on the summariser.

A registered metric is a callable: `(run_dir: Path, spec: TaskSpec|None) -> int`.

Usage:
    from src.analysis.metrics import REGISTRY, register

    @register("my_metric")
    def my_metric(run_dir, spec): ...

Built-in metrics are registered by `wrappers.py` on import.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

MetricFn = Callable[[Path, Optional[object]], int]

REGISTRY: dict[str, MetricFn] = {}


def register(name: str) -> Callable[[MetricFn], MetricFn]:
    def deco(fn: MetricFn) -> MetricFn:
        if name in REGISTRY:
            raise ValueError(f"metric {name!r} already registered")
        REGISTRY[name] = fn
        return fn
    return deco


def get(name: str) -> Optional[MetricFn]:
    return REGISTRY.get(name)


def names() -> list[str]:
    return sorted(REGISTRY.keys())


# Built-in active metrics — register on import.
from src.analysis.metrics import wrappers  # noqa: F401, E402
