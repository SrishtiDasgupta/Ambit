"""Provenance report for one immutable Slurm reconciliation run."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .slurm_reconciliation import SlurmReconciliationDisposition
from .slurm_reconciliation_artifacts import SlurmReconciliationArtifactReference


SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01 = (
    "ambit.slurm-reconciliation-run-report/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SlurmReconciliationRunReport:
    reconciliation_id: str
    run_id: str
    explicit_step_component: str
    reconciler_identifier: str
    reconciler_version: str
    started_at_utc: datetime
    finished_at_utc: datetime
    input_references: tuple[SlurmReconciliationArtifactReference, ...]
    reconciliation_result_relative_path: str
    reconciliation_result_sha256: str
    reconciliation_result_size_bytes: int
    result_disposition: SlurmReconciliationDisposition
    schema_version: str = SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        for field in (
            "reconciliation_id",
            "run_id",
            "explicit_step_component",
            "reconciler_identifier",
            "reconciler_version",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{field} must be non-empty text")
        if self.schema_version != SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01:
            raise ValueError("unsupported reconciliation report schema")
        for field in ("started_at_utc", "finished_at_utc"):
            value = getattr(self, field)
            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() != timezone.utc.utcoffset(value)
            ):
                raise ValueError(f"{field} must be timezone-aware UTC")
        if self.finished_at_utc < self.started_at_utc:
            raise ValueError("finished_at_utc cannot precede started_at_utc")
        if not isinstance(self.input_references, tuple) or len(
            self.input_references
        ) != 4:
            raise ValueError("input_references must contain four references")
        if self.reconciliation_result_relative_path != "reconciliation.json":
            raise ValueError("result path must be reconciliation.json")
        if not _SHA256_RE.fullmatch(self.reconciliation_result_sha256):
            raise ValueError("result digest must be lowercase SHA-256")
        if (
            not isinstance(self.reconciliation_result_size_bytes, int)
            or isinstance(self.reconciliation_result_size_bytes, bool)
            or self.reconciliation_result_size_bytes < 1
        ):
            raise ValueError("result size must be positive")
        if not isinstance(
            self.result_disposition, SlurmReconciliationDisposition
        ):
            raise ValueError("invalid result_disposition")
