"""Experiment directory structure management.

Creates the directory layout from Section 16 of the implementation doc:
  {root}/{task}_{runtime}_{arch}/{condition}/run_{NNN}/
"""

from __future__ import annotations

from pathlib import Path

from src.common.types import Architecture, Condition


def create_run_directory(
    experiment_root: Path,
    task_id: str,
    runtime: str,
    architecture: Architecture,
    condition: Condition,
    run_number: int,
) -> Path:
    """Create and return the directory for a single experiment run.

    Returns the path to the run directory (e.g. experiments/t1_apptainer_arch_a/unconstrained/run_001/).
    """
    task_dir_name = f"{task_id}_{runtime}_{architecture.value}"
    run_dir_name = f"run_{run_number:03d}"

    run_dir = experiment_root / task_dir_name / condition.value / run_dir_name
    run_dir.mkdir(parents=True, exist_ok=True)

    # Create standard subdirectories
    (run_dir / "output").mkdir(exist_ok=True)

    return run_dir


def create_baseline_directory(
    experiment_root: Path,
    baseline_type: str,  # "practitioner", "naive", "single_shot_llm"
    task_id: str,
    runtime: str,
    run_number: int,
) -> Path:
    """Create directory for a baseline run."""
    run_dir = (
        experiment_root
        / "baselines"
        / baseline_type
        / f"{task_id}_{runtime}"
        / f"run_{run_number:03d}"
    )
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "output").mkdir(exist_ok=True)
    return run_dir


def find_next_run_number(
    experiment_root: Path,
    task_id: str,
    runtime: str,
    architecture: Architecture,
    condition: Condition,
) -> int:
    """Find the next available run number for a given task configuration."""
    task_dir = (
        experiment_root
        / f"{task_id}_{runtime}_{architecture.value}"
        / condition.value
    )
    if not task_dir.exists():
        return 1

    existing = [
        int(p.name.split("_")[1])
        for p in task_dir.iterdir()
        if p.is_dir() and p.name.startswith("run_")
    ]
    return max(existing, default=0) + 1
