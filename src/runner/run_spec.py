"""Run specification dataclass."""

from __future__ import annotations

from dataclasses import dataclass

from src.common.types import Architecture, Condition


@dataclass
class RunSpecification:
    """Specifies a batch of experiment runs."""

    task_id: str  # e.g. "ned-analysis", "fsd-config", "ces-orchestrator", ...
    runtime: str  # "apptainer" or "enroot"
    architecture: Architecture
    condition: Condition
    backend_type: str  # "mock" or "slurm"
    num_runs: int = 30
    temperature: float = 0.4
    model_id: str = ""
