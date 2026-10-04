"""Source-specific normalized observations from native Slurm snapshots."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .slurm_snapshot import SlurmSnapshotKind


SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01 = "ambit.slurm-normalized-snapshot/v0.1"
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class SlurmNormalizedSnapshotValidationError(ValueError):
    """Raised when a normalized Slurm observation violates its contract."""


class SlurmStepKind(str, enum.Enum):
    BATCH = "batch"
    EXTERN = "extern"
    NUMERIC = "numeric"
    OTHER = "other"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise SlurmNormalizedSnapshotValidationError(f"{field} must be non-empty")


def _optional_text(value: object, field: str) -> None:
    if value is not None:
        _text(value, field)


def _positive(value: object, field: str, *, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise SlurmNormalizedSnapshotValidationError(
            f"{field} must be a positive integer"
        )


def _tokens(value: object, field: str, *, allow_empty: bool = False) -> None:
    if (
        not isinstance(value, tuple)
        or (not allow_empty and not value)
        or any(not isinstance(item, str) or not item for item in value)
    ):
        raise SlurmNormalizedSnapshotValidationError(
            f"{field} must be a tuple of non-empty strings"
        )


@dataclass(frozen=True)
class SlurmJobLocator:
    cluster_name: str
    job_id: int

    def __post_init__(self) -> None:
        _text(self.cluster_name, "cluster_name")
        _positive(self.job_id, "job_id")


@dataclass(frozen=True)
class SlurmJobIdentity:
    locator: SlurmJobLocator
    submission_time_epoch_seconds: int

    def __post_init__(self) -> None:
        if not isinstance(self.locator, SlurmJobLocator):
            raise SlurmNormalizedSnapshotValidationError(
                "locator must be a SlurmJobLocator"
            )
        _positive(
            self.submission_time_epoch_seconds,
            "submission_time_epoch_seconds",
        )


@dataclass(frozen=True)
class SlurmExitObservation:
    native_statuses: tuple[str, ...]
    return_code: int | None
    signal_id: int | None
    signal_name: str | None

    def __post_init__(self) -> None:
        _tokens(self.native_statuses, "native_statuses", allow_empty=True)
        for field in ("return_code", "signal_id"):
            value = getattr(self, field)
            if value is not None and (
                not isinstance(value, int) or isinstance(value, bool) or value < 0
            ):
                raise SlurmNormalizedSnapshotValidationError(
                    f"{field} must be a non-negative integer or null"
                )
        _optional_text(self.signal_name, "signal_name")


@dataclass(frozen=True)
class SlurmReportedProcessLocator:
    host: str
    pid: int

    def __post_init__(self) -> None:
        _text(self.host, "host")
        _positive(self.pid, "pid")


@dataclass(frozen=True)
class SlurmSourceMessage:
    description: str
    source: str

    def __post_init__(self) -> None:
        _text(self.description, "description")
        if not isinstance(self.source, str):
            raise SlurmNormalizedSnapshotValidationError("source must be text")


@dataclass(frozen=True)
class SlurmJobObservation:
    identity: SlurmJobIdentity
    name: str
    native_states: tuple[str, ...]
    partition: str
    node_expression: str
    batch_host: str | None
    declared_node_count: int | None
    task_count: int | None
    cpu_count: int | None
    start_time_epoch_seconds: int | None
    exit_observation: SlurmExitObservation | None

    def __post_init__(self) -> None:
        if not isinstance(self.identity, SlurmJobIdentity):
            raise SlurmNormalizedSnapshotValidationError(
                "identity must be a SlurmJobIdentity"
            )
        for field in ("name", "partition", "node_expression"):
            _text(getattr(self, field), field)
        _tokens(self.native_states, "native_states")
        _optional_text(self.batch_host, "batch_host")
        for field in (
            "declared_node_count",
            "task_count",
            "cpu_count",
            "start_time_epoch_seconds",
        ):
            _positive(getattr(self, field), field, optional=True)
        if self.exit_observation is not None and not isinstance(
            self.exit_observation, SlurmExitObservation
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "exit_observation must be a SlurmExitObservation or null"
            )


@dataclass(frozen=True)
class SlurmStepObservation:
    parent_job_locator: SlurmJobLocator
    step_id: str
    step_component: str
    step_kind: SlurmStepKind
    name: str
    native_states: tuple[str, ...]
    partition: str | None
    node_expression: str
    node_names: tuple[str, ...]
    task_count: int | None
    cpu_count: int | None
    start_time_epoch_seconds: int | None
    exit_observation: SlurmExitObservation | None
    reported_srun_locator: SlurmReportedProcessLocator | None

    def __post_init__(self) -> None:
        if not isinstance(self.parent_job_locator, SlurmJobLocator):
            raise SlurmNormalizedSnapshotValidationError(
                "parent_job_locator must be a SlurmJobLocator"
            )
        for field in ("step_id", "step_component", "name", "node_expression"):
            _text(getattr(self, field), field)
        if not isinstance(self.step_kind, SlurmStepKind):
            raise SlurmNormalizedSnapshotValidationError(
                "step_kind must be a SlurmStepKind"
            )
        _tokens(self.native_states, "native_states")
        _optional_text(self.partition, "partition")
        _tokens(self.node_names, "node_names", allow_empty=True)
        for field in ("task_count", "cpu_count", "start_time_epoch_seconds"):
            _positive(getattr(self, field), field, optional=True)
        if self.exit_observation is not None and not isinstance(
            self.exit_observation, SlurmExitObservation
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "exit_observation must be a SlurmExitObservation or null"
            )
        if self.reported_srun_locator is not None and not isinstance(
            self.reported_srun_locator, SlurmReportedProcessLocator
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "reported_srun_locator must be a locator or null"
            )


@dataclass(frozen=True)
class SlurmNormalizedSnapshot:
    snapshot_id: str
    run_id: str
    source_kind: SlurmSnapshotKind
    source_stdout_sha256: str
    normalized_at_utc: datetime
    slurm_release: str
    data_parser: str
    job: SlurmJobObservation | None
    steps: tuple[SlurmStepObservation, ...]
    warnings: tuple[SlurmSourceMessage, ...]
    schema_version: str = SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01

    def __post_init__(self) -> None:
        for field in ("snapshot_id", "run_id", "slurm_release", "data_parser"):
            _text(getattr(self, field), field)
        if self.schema_version != SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01:
            raise SlurmNormalizedSnapshotValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if not isinstance(self.source_kind, SlurmSnapshotKind):
            raise SlurmNormalizedSnapshotValidationError(
                "source_kind must be a SlurmSnapshotKind"
            )
        if not _SHA256_RE.fullmatch(self.source_stdout_sha256):
            raise SlurmNormalizedSnapshotValidationError(
                "source_stdout_sha256 must be a lowercase SHA-256 digest"
            )
        if (
            not isinstance(self.normalized_at_utc, datetime)
            or self.normalized_at_utc.tzinfo is None
            or self.normalized_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.normalized_at_utc)
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "normalized_at_utc must be timezone-aware UTC"
            )
        if self.job is not None and not isinstance(self.job, SlurmJobObservation):
            raise SlurmNormalizedSnapshotValidationError(
                "job must be a SlurmJobObservation or null"
            )
        if not isinstance(self.steps, tuple) or any(
            not isinstance(step, SlurmStepObservation) for step in self.steps
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "steps must be a tuple of SlurmStepObservation values"
            )
        if not isinstance(self.warnings, tuple) or any(
            not isinstance(message, SlurmSourceMessage) for message in self.warnings
        ):
            raise SlurmNormalizedSnapshotValidationError(
                "warnings must be a tuple of SlurmSourceMessage values"
            )
        if self.source_kind is SlurmSnapshotKind.LIVE_STEP:
            if self.job is not None or len(self.steps) != 1:
                raise SlurmNormalizedSnapshotValidationError(
                    "live-step normalization requires exactly one step and no job"
                )
        elif self.source_kind is SlurmSnapshotKind.FINAL_ACCOUNTING:
            if self.job is None:
                raise SlurmNormalizedSnapshotValidationError(
                    "final accounting normalization requires a job"
                )
        elif self.job is None or self.steps:
            raise SlurmNormalizedSnapshotValidationError(
                "job snapshots require one job and no steps"
            )
