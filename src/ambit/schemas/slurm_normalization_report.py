"""Outcome contract for one immutable Slurm normalization attempt."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .slurm_snapshot import SlurmSnapshotKind


SLURM_NORMALIZATION_REPORT_SCHEMA_V01 = "ambit.slurm-normalization-report/v0.1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SlurmNormalizationReportValidationError(ValueError):
    """Raised when a normalization report is internally inconsistent."""


class SlurmNormalizationDisposition(str, enum.Enum):
    NORMALIZED = "normalized"
    REJECTED = "rejected"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise SlurmNormalizationReportValidationError(
            f"{field} must be non-empty text"
        )


def _simple(value: object, field: str) -> None:
    _text(value, field)
    assert isinstance(value, str)
    if "/" in value or "\x00" in value or value in {".", ".."}:
        raise SlurmNormalizationReportValidationError(
            f"{field} must be a simple name"
        )


def _digest(value: object, field: str, *, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise SlurmNormalizationReportValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _nonnegative(value: object, field: str, *, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise SlurmNormalizationReportValidationError(
            f"{field} must be a non-negative integer"
        )


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise SlurmNormalizationReportValidationError(
            f"{field} must be timezone-aware UTC"
        )


@dataclass(frozen=True)
class SlurmNormalizationReport:
    normalization_id: str
    run_id: str
    source_snapshot_id: str
    source_kind: SlurmSnapshotKind
    source_snapshot_sidecar_sha256: str
    declared_stdout_sha256: str
    observed_stdout_sha256: str | None
    normalizer_identifier: str
    normalizer_version: str
    started_at_utc: datetime
    finished_at_utc: datetime
    disposition: SlurmNormalizationDisposition
    failure_code: str | None
    failure_description: str | None
    observation_relative_path: str | None
    observation_sha256: str | None
    observation_size_bytes: int | None
    job_count: int | None
    step_count: int | None
    warning_count: int | None
    schema_version: str = SLURM_NORMALIZATION_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        for field in ("normalization_id", "run_id", "source_snapshot_id"):
            _simple(getattr(self, field), field)
        if self.schema_version != SLURM_NORMALIZATION_REPORT_SCHEMA_V01:
            raise SlurmNormalizationReportValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if not isinstance(self.source_kind, SlurmSnapshotKind):
            raise SlurmNormalizationReportValidationError(
                "source_kind must be a SlurmSnapshotKind"
            )
        _digest(
            self.source_snapshot_sidecar_sha256,
            "source_snapshot_sidecar_sha256",
        )
        _digest(self.declared_stdout_sha256, "declared_stdout_sha256")
        _digest(
            self.observed_stdout_sha256,
            "observed_stdout_sha256",
            optional=True,
        )
        for field in ("normalizer_identifier", "normalizer_version"):
            _text(getattr(self, field), field)
        _utc(self.started_at_utc, "started_at_utc")
        _utc(self.finished_at_utc, "finished_at_utc")
        if self.finished_at_utc < self.started_at_utc:
            raise SlurmNormalizationReportValidationError(
                "finished_at_utc cannot precede started_at_utc"
            )
        if not isinstance(self.disposition, SlurmNormalizationDisposition):
            raise SlurmNormalizationReportValidationError(
                "disposition must be a SlurmNormalizationDisposition"
            )
        for field in (
            "observation_size_bytes",
            "job_count",
            "step_count",
            "warning_count",
        ):
            _nonnegative(getattr(self, field), field, optional=True)

        if self.disposition is SlurmNormalizationDisposition.NORMALIZED:
            if self.failure_code is not None or self.failure_description is not None:
                raise SlurmNormalizationReportValidationError(
                    "normalized report cannot contain a failure"
                )
            if self.observation_relative_path != "observation.json":
                raise SlurmNormalizationReportValidationError(
                    "normalized report must reference observation.json"
                )
            _digest(self.observation_sha256, "observation_sha256")
            if (
                self.observation_size_bytes is None
                or self.observation_size_bytes < 1
                or self.job_count is None
                or self.step_count is None
                or self.warning_count is None
            ):
                raise SlurmNormalizationReportValidationError(
                    "normalized report requires output size and observation counts"
                )
        else:
            for field in ("failure_code", "failure_description"):
                _text(getattr(self, field), field)
            if any(
                value is not None
                for value in (
                    self.observation_relative_path,
                    self.observation_sha256,
                    self.observation_size_bytes,
                    self.job_count,
                    self.step_count,
                    self.warning_count,
                )
            ):
                raise SlurmNormalizationReportValidationError(
                    "rejected report cannot contain an observation or counts"
                )
