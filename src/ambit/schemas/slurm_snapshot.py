"""Immutable contracts for byte-exact Slurm command snapshots."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone


SLURM_SNAPSHOT_SCHEMA_V01 = "ambit.slurm-snapshot/v0.1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SlurmSnapshotValidationError(ValueError):
    """Raised when a Slurm snapshot contract is internally inconsistent."""


class SlurmSnapshotKind(str, enum.Enum):
    LIVE_JOB = "live-job"
    LIVE_STEP = "live-step"
    FINAL_JOB = "final-job"
    FINAL_ACCOUNTING = "final-accounting"


class SlurmCommandStatus(str, enum.Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed-out"


class SlurmPayloadDisposition(str, enum.Enum):
    MATCHED = "matched"
    EMPTY = "empty"
    AMBIGUOUS = "ambiguous"
    INVALID_JSON = "invalid-json"
    SOURCE_ERROR = "source-error"


def _simple_name(value: object, field: str) -> None:
    if (
        not isinstance(value, str)
        or not value
        or "/" in value
        or "\x00" in value
        or value in {".", ".."}
    ):
        raise SlurmSnapshotValidationError(
            f"{field} must be a simple non-empty name"
        )


def _utc(value: object, field: str) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise SlurmSnapshotValidationError(f"{field} must be timezone-aware UTC")


def _nonnegative(value: object, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise SlurmSnapshotValidationError(
            f"{field} must be a non-negative integer"
        )


@dataclass(frozen=True)
class SlurmSnapshotRequest:
    snapshot_id: str
    run_id: str
    kind: SlurmSnapshotKind
    cluster_name: str
    job_id: int
    step_id: str | None = None

    def __post_init__(self) -> None:
        _simple_name(self.snapshot_id, "snapshot_id")
        _simple_name(self.run_id, "run_id")
        _simple_name(self.cluster_name, "cluster_name")
        if not isinstance(self.kind, SlurmSnapshotKind):
            raise SlurmSnapshotValidationError("kind must be a SlurmSnapshotKind")
        if (
            not isinstance(self.job_id, int)
            or isinstance(self.job_id, bool)
            or self.job_id < 1
        ):
            raise SlurmSnapshotValidationError("job_id must be a positive integer")
        if self.kind is SlurmSnapshotKind.LIVE_STEP:
            _simple_name(self.step_id, "step_id")
        elif self.step_id is not None:
            raise SlurmSnapshotValidationError(
                "step_id is only valid for live-step snapshots"
            )


@dataclass(frozen=True)
class SlurmSnapshotResult:
    snapshot_id: str
    run_id: str
    kind: SlurmSnapshotKind
    cluster_name: str
    job_id: int
    step_id: str | None
    command_argv: tuple[str, ...]
    timeout_seconds: int
    slurm_version: str
    collector_host: str
    started_at_utc: datetime
    finished_at_utc: datetime
    command_status: SlurmCommandStatus
    exit_code: int | None
    payload_disposition: SlurmPayloadDisposition | None
    record_count: int
    match_count: int
    warning_count: int
    error_count: int
    stdout_relative_path: str
    stdout_sha256: str
    stdout_size_bytes: int
    stderr_relative_path: str
    stderr_sha256: str
    stderr_size_bytes: int
    schema_version: str = SLURM_SNAPSHOT_SCHEMA_V01

    def __post_init__(self) -> None:
        SlurmSnapshotRequest(
            snapshot_id=self.snapshot_id,
            run_id=self.run_id,
            kind=self.kind,
            cluster_name=self.cluster_name,
            job_id=self.job_id,
            step_id=self.step_id,
        )
        if self.schema_version != SLURM_SNAPSHOT_SCHEMA_V01:
            raise SlurmSnapshotValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if (
            not isinstance(self.command_argv, tuple)
            or not self.command_argv
            or any(not isinstance(item, str) or not item for item in self.command_argv)
        ):
            raise SlurmSnapshotValidationError(
                "command_argv must be a non-empty tuple of strings"
            )
        if (
            not isinstance(self.timeout_seconds, int)
            or isinstance(self.timeout_seconds, bool)
            or self.timeout_seconds < 1
        ):
            raise SlurmSnapshotValidationError(
                "timeout_seconds must be a positive integer"
            )
        for field in ("slurm_version", "collector_host"):
            if not isinstance(getattr(self, field), str) or not getattr(self, field):
                raise SlurmSnapshotValidationError(f"{field} must be non-empty")
        _utc(self.started_at_utc, "started_at_utc")
        _utc(self.finished_at_utc, "finished_at_utc")
        if self.finished_at_utc < self.started_at_utc:
            raise SlurmSnapshotValidationError(
                "finished_at_utc cannot precede started_at_utc"
            )
        if not isinstance(self.command_status, SlurmCommandStatus):
            raise SlurmSnapshotValidationError(
                "command_status must be a SlurmCommandStatus"
            )
        if self.command_status is SlurmCommandStatus.SUCCEEDED:
            if self.exit_code != 0 or not isinstance(
                self.payload_disposition, SlurmPayloadDisposition
            ):
                raise SlurmSnapshotValidationError(
                    "a successful command needs exit code zero and a payload disposition"
                )
        elif self.command_status is SlurmCommandStatus.FAILED:
            if (
                not isinstance(self.exit_code, int)
                or isinstance(self.exit_code, bool)
                or self.exit_code == 0
                or self.payload_disposition is not None
            ):
                raise SlurmSnapshotValidationError(
                    "a failed command needs a non-zero exit code and no payload disposition"
                )
        elif self.exit_code is not None or self.payload_disposition is not None:
            raise SlurmSnapshotValidationError(
                "a timed-out command has neither exit code nor payload disposition"
            )
        for field in (
            "record_count",
            "match_count",
            "warning_count",
            "error_count",
            "stdout_size_bytes",
            "stderr_size_bytes",
        ):
            _nonnegative(getattr(self, field), field)
        if self.match_count > self.record_count:
            raise SlurmSnapshotValidationError(
                "match_count cannot exceed record_count"
            )
        if self.payload_disposition is SlurmPayloadDisposition.MATCHED:
            valid_count = self.match_count == 1
        elif self.payload_disposition is SlurmPayloadDisposition.EMPTY:
            valid_count = self.match_count == 0
        elif self.payload_disposition is SlurmPayloadDisposition.AMBIGUOUS:
            valid_count = self.match_count > 1
        else:
            valid_count = True
        if not valid_count:
            raise SlurmSnapshotValidationError(
                "payload disposition conflicts with its match count"
            )
        for field in ("stdout_relative_path", "stderr_relative_path"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value or value.startswith("/"):
                raise SlurmSnapshotValidationError(f"{field} must be relative")
        for field in ("stdout_sha256", "stderr_sha256"):
            if not isinstance(getattr(self, field), str) or not _SHA256_RE.fullmatch(
                getattr(self, field)
            ):
                raise SlurmSnapshotValidationError(
                    f"{field} must be a lowercase SHA-256 digest"
                )
