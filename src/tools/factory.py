"""Factory for creating tool backends based on configuration."""

from __future__ import annotations

from pathlib import Path

from src.tools.base import ToolBackend
from src.tools.mock_backend import MockBackend


def create_backend(
    backend_type: str,
    workdir: Path,
    log_path: Path | None = None,
    **kwargs,
) -> ToolBackend:
    """Create a tool backend instance.

    Args:
        backend_type: "mock" or "slurm".
        workdir: Working directory for tool operations.
        log_path: Optional path for tool call JSONL logs.
        **kwargs: Backend-specific arguments.
    """
    if backend_type == "mock":
        return MockBackend(workdir=workdir, log_path=log_path, **kwargs)
    elif backend_type == "slurm":
        # Deferred import — slurm_backend has cluster-only dependencies
        from src.tools.slurm_backend import SlurmBackend

        return SlurmBackend(workdir=workdir, log_path=log_path, **kwargs)
    else:
        raise ValueError(f"Unknown backend type: {backend_type}")
