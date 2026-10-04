"""Pure cross-snapshot Slurm reconciliation outcome contract."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .slurm_normalized_snapshot import SlurmExitObservation, SlurmJobIdentity


SLURM_RECONCILIATION_SCHEMA_V01 = "ambit.slurm-reconciliation/v0.1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SlurmReconciliationValidationError(ValueError):
    """Raised when a reconciliation value violates its contract."""


class SlurmReconciliationDisposition(str, enum.Enum):
    CONSISTENT = "consistent"
    INCOMPLETE = "incomplete"
    CONFLICT = "conflict"


class SlurmFinalJobEvidenceKind(str, enum.Enum):
    OBSERVED = "observed"
    EXPLICIT_EMPTY = "explicit-empty"
    MISSING_OR_INVALID = "missing-or-invalid"


class SlurmReconciliationIssueCode(str, enum.Enum):
    LIVE_JOB_MISSING = "live-job-missing"
    LIVE_STEP_MISSING = "live-step-missing"
    FINAL_ACCOUNTING_MISSING = "final-accounting-missing"
    FINAL_JOB_ATTEMPT_MISSING = "final-job-attempt-missing"
    FINAL_JOB_ATTEMPT_UNUSABLE = "final-job-attempt-unusable"
    FINAL_JOB_EVIDENCE_AMBIGUOUS = "final-job-evidence-ambiguous"
    RUN_ID_MISMATCH = "run-id-mismatch"
    SOURCE_KIND_MISMATCH = "source-kind-mismatch"
    JOB_IDENTITY_CONFLICT = "job-identity-conflict"
    JOB_NAME_CONFLICT = "job-name-conflict"
    PARTITION_CONFLICT = "partition-conflict"
    NODE_CONFLICT = "node-conflict"
    EXPLICIT_STEP_CONFLICT = "explicit-step-conflict"
    EXPLICIT_STEP_MISSING_FROM_ACCOUNTING = (
        "explicit-step-missing-from-accounting"
    )
    FINAL_STATE_CONFLICT = "final-state-conflict"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise SlurmReconciliationValidationError(f"{field} must be non-empty text")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise SlurmReconciliationValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


@dataclass(frozen=True)
class SlurmFinalJobEmptyEvidence:
    """Digests identifying a verified succeeded-and-empty final-job attempt.

    Construction does not parse raw artifacts. The later artifact adapter is
    responsible for verifying the raw sidecar and rejected normalization report
    before creating this value.
    """

    run_id: str
    source_snapshot_id: str
    normalization_id: str
    source_snapshot_sidecar_sha256: str
    normalization_report_sha256: str

    def __post_init__(self) -> None:
        for field in ("run_id", "source_snapshot_id", "normalization_id"):
            _text(getattr(self, field), field)
        _digest(
            self.source_snapshot_sidecar_sha256,
            "source_snapshot_sidecar_sha256",
        )
        _digest(self.normalization_report_sha256, "normalization_report_sha256")


@dataclass(frozen=True)
class SlurmFinalJobUnusableEvidence:
    """Digests identifying a final-job attempt that cannot be reconciled."""

    run_id: str
    source_snapshot_id: str
    normalization_id: str
    source_snapshot_sidecar_sha256: str
    normalization_report_sha256: str
    failure_code: str

    def __post_init__(self) -> None:
        for field in (
            "run_id",
            "source_snapshot_id",
            "normalization_id",
            "failure_code",
        ):
            _text(getattr(self, field), field)
        _digest(
            self.source_snapshot_sidecar_sha256,
            "source_snapshot_sidecar_sha256",
        )
        _digest(self.normalization_report_sha256, "normalization_report_sha256")


@dataclass(frozen=True)
class SlurmReconciliationResult:
    run_id: str
    disposition: SlurmReconciliationDisposition
    job_identity: SlurmJobIdentity | None
    explicit_step_id: str | None
    node_names: tuple[str, ...]
    authoritative_job_exit: SlurmExitObservation | None
    authoritative_step_exit: SlurmExitObservation | None
    final_job_evidence: SlurmFinalJobEvidenceKind
    source_snapshot_ids: tuple[str, ...]
    issue_codes: tuple[SlurmReconciliationIssueCode, ...]
    schema_version: str = SLURM_RECONCILIATION_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        if self.schema_version != SLURM_RECONCILIATION_SCHEMA_V01:
            raise SlurmReconciliationValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if not isinstance(self.disposition, SlurmReconciliationDisposition):
            raise SlurmReconciliationValidationError("invalid disposition")
        if not isinstance(self.final_job_evidence, SlurmFinalJobEvidenceKind):
            raise SlurmReconciliationValidationError("invalid final_job_evidence")
        if self.job_identity is not None and not isinstance(
            self.job_identity, SlurmJobIdentity
        ):
            raise SlurmReconciliationValidationError(
                "job_identity must be a SlurmJobIdentity or null"
            )
        if self.explicit_step_id is not None:
            _text(self.explicit_step_id, "explicit_step_id")
        for field in ("node_names", "source_snapshot_ids"):
            value = getattr(self, field)
            if not isinstance(value, tuple) or any(
                not isinstance(item, str) or not item for item in value
            ):
                raise SlurmReconciliationValidationError(
                    f"{field} must be a tuple of non-empty strings"
                )
        if len(set(self.source_snapshot_ids)) != len(self.source_snapshot_ids):
            raise SlurmReconciliationValidationError(
                "source_snapshot_ids must be unique"
            )
        for field in ("authoritative_job_exit", "authoritative_step_exit"):
            value = getattr(self, field)
            if value is not None and not isinstance(value, SlurmExitObservation):
                raise SlurmReconciliationValidationError(
                    f"{field} must be a SlurmExitObservation or null"
                )
        if not isinstance(self.issue_codes, tuple) or any(
            not isinstance(item, SlurmReconciliationIssueCode)
            for item in self.issue_codes
        ):
            raise SlurmReconciliationValidationError(
                "issue_codes must be a tuple of issue codes"
            )
        if len(set(self.issue_codes)) != len(self.issue_codes):
            raise SlurmReconciliationValidationError("issue_codes must be unique")
        if self.disposition is SlurmReconciliationDisposition.CONSISTENT:
            if self.issue_codes:
                raise SlurmReconciliationValidationError(
                    "consistent reconciliation cannot contain issues"
                )
            if (
                self.job_identity is None
                or self.explicit_step_id is None
                or not self.node_names
                or self.authoritative_job_exit is None
                or self.authoritative_step_exit is None
                or self.final_job_evidence
                is SlurmFinalJobEvidenceKind.MISSING_OR_INVALID
            ):
                raise SlurmReconciliationValidationError(
                    "consistent reconciliation requires authoritative evidence"
                )
        elif not self.issue_codes:
            raise SlurmReconciliationValidationError(
                "incomplete or conflicting reconciliation requires issue codes"
            )
