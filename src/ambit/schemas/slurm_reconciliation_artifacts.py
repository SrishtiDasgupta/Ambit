"""Verified artifact inputs for one Slurm reconciliation."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .slurm_normalized_snapshot import SlurmNormalizedSnapshot
from .slurm_reconciliation import (
    SlurmFinalJobEmptyEvidence,
    SlurmFinalJobUnusableEvidence,
)
from .slurm_snapshot import SlurmSnapshotKind


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SlurmReconciliationArtifactReference:
    source_kind: SlurmSnapshotKind
    source_snapshot_id: str
    source_snapshot_sidecar_sha256: str
    normalization_id: str
    normalization_report_sha256: str
    observation_sha256: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.source_kind, SlurmSnapshotKind):
            raise ValueError("source_kind must be a SlurmSnapshotKind")
        for field in ("source_snapshot_id", "normalization_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{field} must be non-empty text")
        for field in (
            "source_snapshot_sidecar_sha256",
            "normalization_report_sha256",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
                raise ValueError(f"{field} must be a lowercase SHA-256 digest")
        if self.observation_sha256 is not None and not _SHA256_RE.fullmatch(
            self.observation_sha256
        ):
            raise ValueError(
                "observation_sha256 must be a lowercase SHA-256 digest or null"
            )


@dataclass(frozen=True)
class SlurmReconciliationArtifacts:
    run_id: str
    live_job_observation: SlurmNormalizedSnapshot | None
    live_step_observation: SlurmNormalizedSnapshot | None
    final_accounting_observation: SlurmNormalizedSnapshot | None
    final_job_observation: SlurmNormalizedSnapshot | None
    final_job_empty_evidence: SlurmFinalJobEmptyEvidence | None
    final_job_unusable_evidence: SlurmFinalJobUnusableEvidence | None
    references: tuple[SlurmReconciliationArtifactReference, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise ValueError("run_id must be non-empty text")
        if not isinstance(self.references, tuple) or len(self.references) != 4:
            raise ValueError("references must contain exactly four sources")
        kinds = tuple(reference.source_kind for reference in self.references)
        expected = (
            SlurmSnapshotKind.LIVE_JOB,
            SlurmSnapshotKind.LIVE_STEP,
            SlurmSnapshotKind.FINAL_ACCOUNTING,
            SlurmSnapshotKind.FINAL_JOB,
        )
        if kinds != expected:
            raise ValueError("references must follow the four-source order")
