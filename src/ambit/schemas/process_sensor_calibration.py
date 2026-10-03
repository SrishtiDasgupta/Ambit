"""Immutable contracts for process-sensor calibration cells and results.

These records describe one bounded calibration configuration and its derived trace
validation. They deliberately contain no Slurm execution, filesystem layout,
resource-usage, agent, or authority semantics.
"""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from .process_sensor_records import ProcessSensorScopeMatch


PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-cell/v0.1"
)
PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-result/v0.1"
)
PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.process-sensor-calibration-provenance/v0.1"
)

_MAX_U32 = (1 << 32) - 1
_MAX_LIVE_CHILDREN = 4096
_MAX_EXPECTED_EVENTS = 10_000_000
_MAX_DRAIN_INTERVAL_MICROSECONDS = 1_000_000
_MAX_TIMEOUT_SECONDS = 86_400
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ProcessSensorCalibrationValidationError(ValueError):
    """Raised when a calibration record violates its frozen contract."""


class CalibrationStage(str, enum.Enum):
    """Purpose of a collector-enabled calibration cell."""

    CORRECTNESS = "correctness"
    SCREENING = "screening"
    BOUNDARY = "boundary"
    CONFIRMATION = "confirmation"


class StressWorkloadProfile(str, enum.Enum):
    """Deterministic process-event shape produced by the stress generator."""

    SEQUENTIAL = "sequential"
    BURST = "burst"
    EXEC_HEAVY = "exec-heavy"


class CalibrationTraceDisposition(str, enum.Enum):
    """Whether one trace can support completeness-sensitive analysis."""

    CLEAN = "clean"
    DETECTED_INCOMPLETE = "detected-incomplete"
    UNQUALIFIED = "unqualified"


class CalibrationFailure(str, enum.Enum):
    """Machine-readable reason that a calibration result is not clean."""

    WORKLOAD_INCOMPLETE = "workload-incomplete"
    EVIDENCE_DECODE_FAILED = "evidence-decode-failed"
    CONFIGURATION_MISMATCH = "configuration-mismatch"
    EVENT_COUNT_MISMATCH = "event-count-mismatch"
    SCOPE_IDENTITY_MISMATCH = "scope-identity-mismatch"
    SEQUENCE_GAP = "sequence-gap"
    TERMINAL_HEALTH_FAILED = "terminal-health-failed"
    COORDINATOR_EXIT_MISSING = "coordinator-exit-missing"
    RING_RESERVATION_LOSS = "ring-reservation-loss"
    DECODER_REJECTION = "decoder-rejection"
    WRITE_FAILURE = "write-failure"
    ARTIFACT_PUBLICATION_FAILED = "artifact-publication-failed"
    CGROUP_CLEANUP_FAILED = "cgroup-cleanup-failed"
    BPF_INVENTORY_CHANGED = "bpf-inventory-changed"
    COLLECTOR_START_FAILED = "collector-start-failed"
    COLLECTOR_STOP_FAILED = "collector-stop-failed"
    TIMEOUT = "timeout"


def _require_text(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be a non-empty string"
        )


def _require_sha256(field_name: str, value: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be a lowercase 64-character SHA-256 digest"
        )


def _require_utc(field_name: str, value: datetime) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be timezone-aware UTC"
        )
    if value.utcoffset() != timezone.utc.utcoffset(value):
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must use UTC"
        )


def _require_uuid(field_name: str, value: str) -> None:
    _require_text(field_name, value)
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be a canonical UUID"
        ) from exc
    if str(parsed) != value:
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be a canonical UUID"
        )


def _require_cgroup_path(field_name: str, value: str) -> None:
    _require_text(field_name, value)
    if (
        value == "/"
        or not value.startswith("/")
        or value.endswith("/")
        or "\x00" in value
        or "//" in value
        or any(component in (".", "..") for component in value.split("/"))
    ):
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be a canonical absolute non-root cgroup path"
        )


def _require_integer(
    field_name: str,
    value: int,
    *,
    minimum: int,
    maximum: int | None = None,
) -> None:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < minimum
        or (maximum is not None and value > maximum)
    ):
        expected = f">= {minimum}"
        if maximum is not None:
            expected += f" and <= {maximum}"
        raise ProcessSensorCalibrationValidationError(
            f"{field_name} must be an integer {expected}"
        )


def _require_optional_positive(field_name: str, value: int | None) -> None:
    if value is not None:
        _require_integer(field_name, value, minimum=1)


@dataclass(frozen=True)
class ProcessEventCounts:
    """Expected or observed fork, exec, and exit counts."""

    fork: int
    exec: int
    exit: int

    def __post_init__(self) -> None:
        _require_integer("fork", self.fork, minimum=0)
        _require_integer("exec", self.exec, minimum=0)
        _require_integer("exit", self.exit, minimum=0)
        if self.total > _MAX_EXPECTED_EVENTS:
            raise ProcessSensorCalibrationValidationError(
                f"total event count must be <= {_MAX_EXPECTED_EVENTS}"
            )

    @property
    def total(self) -> int:
        """Return the non-duplicated total across event kinds."""

        return self.fork + self.exec + self.exit


@dataclass(frozen=True)
class ProcessStressWorkload:
    """One unambiguous invocation shape for the deterministic generator."""

    profile: StressWorkloadProfile
    operation_count: int | None = None
    burst_size: int | None = None
    worker_count: int | None = None
    execs_per_worker: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.profile, StressWorkloadProfile):
            raise ProcessSensorCalibrationValidationError(
                "profile must be a supported StressWorkloadProfile"
            )
        _require_optional_positive("operation_count", self.operation_count)
        _require_optional_positive("burst_size", self.burst_size)
        _require_optional_positive("worker_count", self.worker_count)
        _require_optional_positive("execs_per_worker", self.execs_per_worker)

        if self.profile is StressWorkloadProfile.SEQUENTIAL:
            if (
                self.operation_count is None
                or self.burst_size is not None
                or self.worker_count is not None
                or self.execs_per_worker is not None
            ):
                raise ProcessSensorCalibrationValidationError(
                    "sequential requires only operation_count"
                )
        elif self.profile is StressWorkloadProfile.BURST:
            if (
                self.operation_count is None
                or self.burst_size is None
                or self.worker_count is not None
                or self.execs_per_worker is not None
            ):
                raise ProcessSensorCalibrationValidationError(
                    "burst requires only operation_count and burst_size"
                )
            if self.burst_size > self.operation_count:
                raise ProcessSensorCalibrationValidationError(
                    "burst_size must not exceed operation_count"
                )
            if self.burst_size > _MAX_LIVE_CHILDREN:
                raise ProcessSensorCalibrationValidationError(
                    f"burst_size must be <= {_MAX_LIVE_CHILDREN}"
                )
        else:
            if (
                self.operation_count is not None
                or self.burst_size is not None
                or self.worker_count is None
                or self.execs_per_worker is None
            ):
                raise ProcessSensorCalibrationValidationError(
                    "exec-heavy requires only worker_count and execs_per_worker"
                )
            if self.worker_count > _MAX_LIVE_CHILDREN:
                raise ProcessSensorCalibrationValidationError(
                    f"worker_count must be <= {_MAX_LIVE_CHILDREN}"
                )

        # Constructing the formula also enforces the generator's total-event ceiling.
        self.expected_events

    @property
    def expected_events(self) -> ProcessEventCounts:
        """Return the generator formula fixed independently of sensor output."""

        if self.profile in (
            StressWorkloadProfile.SEQUENTIAL,
            StressWorkloadProfile.BURST,
        ):
            assert self.operation_count is not None
            return ProcessEventCounts(
                fork=self.operation_count,
                exec=self.operation_count,
                exit=self.operation_count + 1,
            )

        assert self.worker_count is not None
        assert self.execs_per_worker is not None
        return ProcessEventCounts(
            fork=self.worker_count,
            exec=self.worker_count * self.execs_per_worker,
            exit=self.worker_count + 1,
        )


@dataclass(frozen=True)
class ProcessSensorCalibrationCell:
    """One collector-enabled configuration frozen before execution."""

    cell_id: str
    stage: CalibrationStage
    workload: ProcessStressWorkload
    scope_match: ProcessSensorScopeMatch
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    workload_cpu: int
    collector_cpu: int
    timeout_seconds: int
    expected_events: ProcessEventCounts
    schema_version: str = PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("cell_id", self.cell_id)
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01:
            raise ProcessSensorCalibrationValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        if not isinstance(self.stage, CalibrationStage):
            raise ProcessSensorCalibrationValidationError(
                "stage must be a supported CalibrationStage"
            )
        if not isinstance(self.workload, ProcessStressWorkload):
            raise ProcessSensorCalibrationValidationError(
                "workload must be a ProcessStressWorkload"
            )
        if not isinstance(self.scope_match, ProcessSensorScopeMatch):
            raise ProcessSensorCalibrationValidationError(
                "scope_match must be a ProcessSensorScopeMatch"
            )
        _require_integer(
            "ring_capacity_bytes",
            self.ring_capacity_bytes,
            minimum=4096,
            maximum=_MAX_U32,
        )
        if self.ring_capacity_bytes & (self.ring_capacity_bytes - 1):
            raise ProcessSensorCalibrationValidationError(
                "ring_capacity_bytes must be a power of two"
            )
        _require_integer(
            "drain_interval_microseconds",
            self.drain_interval_microseconds,
            minimum=1,
            maximum=_MAX_DRAIN_INTERVAL_MICROSECONDS,
        )
        _require_integer("workload CPU", self.workload_cpu, minimum=0)
        _require_integer("collector CPU", self.collector_cpu, minimum=0)
        if self.workload_cpu == self.collector_cpu:
            raise ProcessSensorCalibrationValidationError(
                "workload CPU and collector CPU must be distinct"
            )
        _require_integer(
            "timeout_seconds",
            self.timeout_seconds,
            minimum=1,
            maximum=_MAX_TIMEOUT_SECONDS,
        )
        if not isinstance(self.expected_events, ProcessEventCounts):
            raise ProcessSensorCalibrationValidationError(
                "expected_events must be ProcessEventCounts"
            )
        if self.expected_events != self.workload.expected_events:
            raise ProcessSensorCalibrationValidationError(
                "expected_events must equal the workload's predeclared formula"
            )


@dataclass(frozen=True)
class PeakEventCounts:
    """Maximum events in fixed monotonic-time windows."""

    one_millisecond: int
    ten_milliseconds: int
    one_hundred_milliseconds: int

    def __post_init__(self) -> None:
        _require_integer("one_millisecond", self.one_millisecond, minimum=0)
        _require_integer("ten_milliseconds", self.ten_milliseconds, minimum=0)
        _require_integer(
            "one_hundred_milliseconds",
            self.one_hundred_milliseconds,
            minimum=0,
        )
        if not (
            self.one_millisecond
            <= self.ten_milliseconds
            <= self.one_hundred_milliseconds
        ):
            raise ProcessSensorCalibrationValidationError(
                "peak event counts must be monotonic across wider windows"
            )


@dataclass(frozen=True)
class ProcessSensorCalibrationResult:
    """Derived validation for one immutable calibration run."""

    run_id: str
    calibration_cell_sha256: str
    workload_completed: bool
    trace_disposition: CalibrationTraceDisposition
    observed_events: ProcessEventCounts | None
    event_span_nanoseconds: int | None
    peak_event_counts: PeakEventCounts | None
    failures: tuple[CalibrationFailure, ...]
    schema_version: str = PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01:
            raise ProcessSensorCalibrationValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        _require_sha256("calibration_cell_sha256", self.calibration_cell_sha256)
        if not isinstance(self.workload_completed, bool):
            raise ProcessSensorCalibrationValidationError(
                "workload_completed must be boolean"
            )
        if not isinstance(self.trace_disposition, CalibrationTraceDisposition):
            raise ProcessSensorCalibrationValidationError(
                "trace_disposition must be a CalibrationTraceDisposition"
            )
        if self.observed_events is not None and not isinstance(
            self.observed_events, ProcessEventCounts
        ):
            raise ProcessSensorCalibrationValidationError(
                "observed_events must be ProcessEventCounts or None"
            )
        if self.event_span_nanoseconds is not None:
            _require_integer(
                "event_span_nanoseconds",
                self.event_span_nanoseconds,
                minimum=0,
            )
        if self.peak_event_counts is not None and not isinstance(
            self.peak_event_counts, PeakEventCounts
        ):
            raise ProcessSensorCalibrationValidationError(
                "peak_event_counts must be PeakEventCounts or None"
            )

        if not isinstance(self.failures, tuple) or any(
            not isinstance(item, CalibrationFailure) for item in self.failures
        ):
            raise ProcessSensorCalibrationValidationError(
                "failures must be a tuple of CalibrationFailure values"
            )
        if len(self.failures) != len(set(self.failures)):
            raise ProcessSensorCalibrationValidationError(
                "failures cannot contain duplicate values"
            )
        object.__setattr__(
            self, "failures", tuple(sorted(self.failures, key=lambda item: item.value))
        )

        metrics = (
            self.observed_events,
            self.event_span_nanoseconds,
            self.peak_event_counts,
        )
        metrics_complete = all(item is not None for item in metrics)
        metrics_absent = all(item is None for item in metrics)
        if not metrics_complete and not metrics_absent:
            raise ProcessSensorCalibrationValidationError(
                "observed counts, event span, and peak counts must be present together"
            )
        if metrics_complete:
            assert self.observed_events is not None
            assert self.peak_event_counts is not None
            if self.peak_event_counts.one_hundred_milliseconds > self.observed_events.total:
                raise ProcessSensorCalibrationValidationError(
                    "peak event count cannot exceed observed total"
                )

        if self.trace_disposition is CalibrationTraceDisposition.CLEAN:
            if not self.workload_completed or not metrics_complete or self.failures:
                raise ProcessSensorCalibrationValidationError(
                    "clean result requires completed workload, complete metrics, and no failures"
                )
        elif self.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE:
            if not metrics_complete or not self.failures:
                raise ProcessSensorCalibrationValidationError(
                    "detected-incomplete result requires trace metrics and failures"
                )
        elif not self.failures:
            raise ProcessSensorCalibrationValidationError(
                "unqualified result requires at least one failure"
            )


@dataclass(frozen=True)
class CalibrationProvenance:
    """Actual execution identity captured by the trusted experiment harness."""

    run_id: str
    captured_at_utc: datetime
    cluster_name: str
    node_name: str
    boot_id: str
    kernel_release: str
    kernel_btf_sha256: str
    collector_sha256: str
    bpf_object_sha256: str
    workload_sha256: str
    target_cgroup_path: str
    target_cgroup_id: int
    workload_cgroup_path: str
    workload_cgroup_id: int
    requested_workload_cpu: int
    requested_collector_cpu: int
    actual_workload_affinity: tuple[int, ...]
    actual_collector_affinity: tuple[int, ...]
    schema_version: str = PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01

    def __post_init__(self) -> None:
        _require_text("run_id", self.run_id)
        if self.schema_version != PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01:
            raise ProcessSensorCalibrationValidationError(
                f"unsupported schema_version: {self.schema_version!r}"
            )
        _require_utc("captured_at_utc", self.captured_at_utc)
        _require_text("cluster_name", self.cluster_name)
        _require_text("node_name", self.node_name)
        _require_uuid("boot_id", self.boot_id)
        _require_text("kernel_release", self.kernel_release)
        for field_name in (
            "kernel_btf_sha256",
            "collector_sha256",
            "bpf_object_sha256",
            "workload_sha256",
        ):
            _require_sha256(field_name, getattr(self, field_name))
        _require_cgroup_path("target_cgroup_path", self.target_cgroup_path)
        _require_integer(
            "target_cgroup_id", self.target_cgroup_id, minimum=1, maximum=(1 << 64) - 1
        )
        _require_cgroup_path("workload_cgroup_path", self.workload_cgroup_path)
        _require_integer(
            "workload_cgroup_id",
            self.workload_cgroup_id,
            minimum=1,
            maximum=(1 << 64) - 1,
        )
        _require_integer(
            "requested workload CPU", self.requested_workload_cpu, minimum=0
        )
        _require_integer(
            "requested collector CPU", self.requested_collector_cpu, minimum=0
        )
        if self.requested_workload_cpu == self.requested_collector_cpu:
            raise ProcessSensorCalibrationValidationError(
                "requested workload CPU and collector CPU must be distinct"
            )
        for field_name, affinity, requested in (
            (
                "actual_workload_affinity",
                self.actual_workload_affinity,
                self.requested_workload_cpu,
            ),
            (
                "actual_collector_affinity",
                self.actual_collector_affinity,
                self.requested_collector_cpu,
            ),
        ):
            if not isinstance(affinity, tuple) or any(
                not isinstance(cpu, int) or isinstance(cpu, bool) or cpu < 0
                for cpu in affinity
            ):
                raise ProcessSensorCalibrationValidationError(
                    f"{field_name} must be a tuple of nonnegative CPU identifiers"
                )
            if affinity != (requested,):
                raise ProcessSensorCalibrationValidationError(
                    f"{field_name} must prove the requested single-CPU placement"
                )
