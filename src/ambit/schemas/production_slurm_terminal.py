"""Canonical handoff from in-allocation finalization to post-job Slurm capture."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone


PRODUCTION_SLURM_TERMINAL_HANDOFF_SCHEMA_V01 = (
    "ambit.production-slurm-terminal-handoff/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionSlurmTerminalValidationError(ValueError):
    """Raised when the post-allocation handoff is incomplete or ambiguous."""


def _simple(value: object, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or "/" in value
        or "\x00" in value
        or value in {".", ".."}
    ):
        raise ProductionSlurmTerminalValidationError(f"{field} is invalid")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionSlurmTerminalValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class ProductionSlurmTerminalHandoff:
    """Immutable request for an external observer to collect terminal Slurm state."""

    run_id: str
    created_at_utc: datetime
    job_id: int
    step_id: str
    subject_sha256: str
    workload_release_sha256: str
    workload_execution_sha256: str
    slurm_precondition_sha256: str
    compatibility_manifest_sha256: str
    schema_version: str = PRODUCTION_SLURM_TERMINAL_HANDOFF_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_SLURM_TERMINAL_HANDOFF_SCHEMA_V01:
            raise ProductionSlurmTerminalValidationError(
                "unsupported schema_version"
            )
        _simple(self.run_id, "run_id")
        _simple(self.step_id, "step_id")
        if (
            not isinstance(self.created_at_utc, datetime)
            or self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.created_at_utc)
        ):
            raise ProductionSlurmTerminalValidationError(
                "created_at_utc must be timezone-aware UTC"
            )
        if (
            not isinstance(self.job_id, int)
            or isinstance(self.job_id, bool)
            or self.job_id < 1
            or not self.step_id.startswith(f"{self.job_id}.")
        ):
            raise ProductionSlurmTerminalValidationError(
                "job and step identity disagree"
            )
        for field in (
            "subject_sha256",
            "workload_release_sha256",
            "workload_execution_sha256",
            "slurm_precondition_sha256",
            "compatibility_manifest_sha256",
        ):
            _digest(getattr(self, field), field)
