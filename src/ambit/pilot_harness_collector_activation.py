"""Collector activation and job release behind verified pilot job identity."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Generic, Protocol, TypeVar

from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.pilot_barrier import (
    BarrierRecordType,
    PilotBarrierRecord,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .schemas.process_sensor_records import (
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.jsonl_process_sensor_records import encode_process_sensor_record
from .storage.pilot_harness_journal_store import (
    PilotHarnessJournalStoreError,
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


class PilotHarnessCollectorActivationError(RuntimeError):
    """Raised when collection cannot safely precede release of the pilot job."""


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CGROUP2_FILESYSTEM_ROOT = Path("/sys/fs/cgroup")


def pilot_harness_cgroup_filesystem_path(cgroup_name: str) -> str:
    """Map an absolute unified-cgroup name to its cgroup2 filesystem path."""

    if (
        not isinstance(cgroup_name, str)
        or not cgroup_name.startswith("/")
        or cgroup_name == "/"
        or "//" in cgroup_name
    ):
        raise PilotHarnessCollectorActivationError(
            "cgroup_name must be a safe absolute unified-cgroup name"
        )
    components = cgroup_name.split("/")[1:]
    if any(component in {"", ".", ".."} for component in components):
        raise PilotHarnessCollectorActivationError(
            "cgroup_name must contain only canonical path components"
        )
    return str(_CGROUP2_FILESYSTEM_ROOT.joinpath(*components))


def pilot_harness_job_cgroup_name(batch_cgroup_name: str, job_id: int) -> str:
    """Derive the complete White Lion Slurm job scope from its batch gate."""

    pilot_harness_cgroup_filesystem_path(batch_cgroup_name)
    if isinstance(job_id, bool) or not isinstance(job_id, int) or job_id < 1:
        raise PilotHarnessCollectorActivationError(
            "job_id must be a positive integer"
        )
    parts = PurePosixPath(batch_cgroup_name).parts
    marker = f"job_{job_id}"
    indices = [index for index, component in enumerate(parts) if component == marker]
    expected_prefix = ("/", "system.slice", "slurmstepd.scope")
    expected_suffix = ("step_batch", "user", "task_0")
    if (
        len(indices) != 1
        or parts[: indices[0]] != expected_prefix
        or parts[indices[0] + 1 :] != expected_suffix
    ):
        raise PilotHarnessCollectorActivationError(
            "batch cgroup does not match the verified White Lion Slurm job layout"
        )
    return str(PurePosixPath(*parts[: indices[0] + 1]))


def _positive(value: object, field: str, maximum: int | None = None) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 1
        or (maximum is not None and value > maximum)
    ):
        raise PilotHarnessCollectorActivationError(f"{field} is invalid")


def _absolute(value: object, field: str) -> None:
    if (
        not isinstance(value, Path)
        or not value.is_absolute()
        or value == Path("/")
        or ".." in value.parts
    ):
        raise PilotHarnessCollectorActivationError(
            f"{field} must be a safe absolute path"
        )


@dataclass(frozen=True)
class PilotHarnessCollectorConfiguration:
    collector_cpu: int
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    readiness_timeout_seconds: int
    stop_timeout_seconds: int
    process_stream_path: Path
    collector_stderr_path: Path

    def __post_init__(self) -> None:
        if (
            isinstance(self.collector_cpu, bool)
            or not isinstance(self.collector_cpu, int)
            or self.collector_cpu < 0
        ):
            raise PilotHarnessCollectorActivationError("collector_cpu is invalid")
        _positive(self.ring_capacity_bytes, "ring_capacity_bytes", (1 << 32) - 1)
        if self.ring_capacity_bytes & (self.ring_capacity_bytes - 1):
            raise PilotHarnessCollectorActivationError(
                "ring_capacity_bytes must be a power of two"
            )
        _positive(
            self.drain_interval_microseconds,
            "drain_interval_microseconds",
            1_000_000,
        )
        _positive(self.readiness_timeout_seconds, "readiness_timeout_seconds", 300)
        _positive(self.stop_timeout_seconds, "stop_timeout_seconds", 300)
        _absolute(self.process_stream_path, "process_stream_path")
        _absolute(self.collector_stderr_path, "collector_stderr_path")
        if self.process_stream_path == self.collector_stderr_path:
            raise PilotHarnessCollectorActivationError(
                "collector output paths must be distinct"
            )


@dataclass(frozen=True)
class PilotHarnessCollectorActiveCapture:
    run_id: str
    nonce: str
    plan_sha256: str
    job_id: int
    node_name: str
    collector_pid: int
    collector_start_ticks: int
    actual_affinity: tuple[int, ...]
    command_argv: tuple[str, ...]
    process_stream_partial_path: Path
    context_record: ProcessSensorContext
    started_record: ProcessSensorHealth
    context_record_bytes: bytes
    started_record_bytes: bytes
    captured_at_utc: datetime


def _collector_digest(plan: PilotHarnessDeploymentPlan) -> str:
    return next(
        item.sha256
        for item in plan.artifacts
        if item.role is PilotHarnessArtifactRole.COLLECTOR
    )


def evaluate_pilot_harness_collector_active(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    configuration: PilotHarnessCollectorConfiguration,
    capture: PilotHarnessCollectorActiveCapture,
) -> PilotHarnessCollectorActiveCapture:
    """Require durable sensor context for the exact already-verified job."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if (
        not isinstance(ready, PilotBarrierRecord)
        or ready.record_type is not BarrierRecordType.JOB_READY
    ):
        raise PilotHarnessCollectorActivationError("ready record is invalid")
    if not isinstance(configuration, PilotHarnessCollectorConfiguration):
        raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
    if not isinstance(capture, PilotHarnessCollectorActiveCapture):
        raise TypeError("capture must be a PilotHarnessCollectorActiveCapture")
    context = capture.context_record
    started = capture.started_record
    if not isinstance(context, ProcessSensorContext) or not isinstance(
        started, ProcessSensorHealth
    ):
        raise PilotHarnessCollectorActivationError(
            "collector active evidence has invalid record types"
        )
    expected_partial = configuration.process_stream_path.with_suffix(".partial")
    expected_plan_sha = pilot_harness_deployment_plan_sha256(plan)
    exact_identity = (
        capture.run_id == plan.run_id == ready.run_id
        and capture.nonce == plan.nonce == ready.nonce
        and capture.plan_sha256 == expected_plan_sha
        and capture.job_id == ready.subject.job_id
        and capture.node_name == ready.subject.node_name
    )
    exact_collector = (
        capture.collector_pid == context.collector_pid
        and capture.collector_pid > 0
        and capture.collector_start_ticks > 0
        and capture.actual_affinity == (configuration.collector_cpu,)
        and bool(capture.command_argv)
        and all(isinstance(value, str) and value for value in capture.command_argv)
        and capture.process_stream_partial_path == expected_partial
    )
    exact_context = (
        context.cluster_name == plan.cluster_name
        and context.node_name == ready.subject.node_name
        and context.boot_id == ready.subject.boot_id
        and context.collector_euid == 0
        and context.sensor_binary_sha256 == _collector_digest(plan)
        and context.scope_type is ProcessSensorScopeType.CGROUP_V2
        and context.scope_match is ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        and context.ring_buffer_capacity_bytes
        == configuration.ring_capacity_bytes
        and context.drain_interval_microseconds
        == configuration.drain_interval_microseconds
        and context.target_cgroup_path
        == pilot_harness_cgroup_filesystem_path(
            pilot_harness_job_cgroup_name(
                ready.subject.cgroup_path,
                ready.subject.job_id,
            )
        )
        and context.target_cgroup_id > 0
        and context.target_cgroup_id != ready.subject.cgroup_id
    )
    exact_started = (
        started.sensor_instance_id == context.sensor_instance_id
        and started.status is ProcessSensorStatus.STARTED
        and started.error_code is None
        and started.boot_ns >= context.started_boot_ns
    )
    exact_bytes = (
        capture.context_record_bytes == encode_process_sensor_record(context)
        and capture.started_record_bytes == encode_process_sensor_record(started)
    )
    if not (
        exact_identity
        and exact_collector
        and exact_context
        and exact_started
        and exact_bytes
        and isinstance(capture.captured_at_utc, datetime)
        and capture.captured_at_utc.tzinfo is not None
    ):
        raise PilotHarnessCollectorActivationError(
            "collector active evidence does not match the verified job and profile"
        )
    return capture


class PilotHarnessCollectorHandle(Protocol):
    pid: int
    process_start_ticks: int
    actual_affinity: tuple[int, ...]


Handle = TypeVar("Handle", bound=PilotHarnessCollectorHandle)


class PilotHarnessCollectorActivationOperations(Protocol[Handle]):
    def start(self, plan, ready, configuration) -> Handle: ...
    def wait_ready(self, handle: Handle, timeout_seconds: int) -> None: ...
    def capture(self, plan, ready, configuration, handle) -> PilotHarnessCollectorActiveCapture: ...
    def seal(self, plan, ready, capture) -> str: ...
    def ensure_alive(self, handle: Handle) -> None: ...
    def publish_release(self, plan, ready, capture, digest, identity, uid) -> PilotBarrierRecord: ...
    def stop(self, handle: Handle) -> None: ...
    def clock(self) -> datetime: ...


@dataclass(frozen=True)
class PilotHarnessCollectorSession(Generic[Handle]):
    handle: Handle
    active_capture: PilotHarnessCollectorActiveCapture
    release: PilotBarrierRecord
    durable_context_sha256: str
    transition: PilotHarnessTransition


def _transition(
    previous: PilotHarnessTransition,
    phase: PilotHarnessPhase,
    created_at: datetime,
    *,
    collector_context_sha256: str | None = None,
    publication_fs_uid: int | None = None,
    failure_code: str | None = None,
) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=previous.run_id,
        nonce=previous.nonce,
        plan_sha256=previous.plan_sha256,
        sequence_number=previous.sequence_number + 1,
        phase=phase,
        created_at_utc=created_at,
        node_name=previous.node_name,
        boot_id=previous.boot_id,
        harness_pid=previous.harness_pid,
        process_start_ticks=previous.process_start_ticks,
        previous_record_sha256=hashlib.sha256(
            encode_pilot_harness_transition(previous)
        ).hexdigest(),
        job_id=previous.job_id,
        verified_job_uid=previous.verified_job_uid,
        publication_fs_uid=publication_fs_uid,
        collector_context_sha256=collector_context_sha256,
        job_verification_sha256=previous.job_verification_sha256,
        failure_code=failure_code,
        schema_version=previous.schema_version,
        invocation_evidence_sha256=previous.invocation_evidence_sha256,
    )


def _require_previous(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    previous: PilotHarnessTransition,
) -> None:
    try:
        journal = read_pilot_harness_journal(plan.evidence_root / "journal")
    except PilotHarnessJournalStoreError as exc:
        raise PilotHarnessCollectorActivationError("cannot verify harness journal") from exc
    if (
        not journal
        or journal[-1] != previous
        or previous.phase is not PilotHarnessPhase.JOB_VERIFIED
        or previous.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or previous.run_id != ready.run_id
        or previous.nonce != ready.nonce
        or previous.job_id != ready.subject.job_id
        or previous.node_name != ready.subject.node_name
        or previous.verified_job_uid != plan.expected_submitter_uid
    ):
        raise PilotHarnessCollectorActivationError(
            "collector activation does not follow the verified allocated job"
        )


def activate_pilot_harness_collector_and_release_job(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    previous: PilotHarnessTransition,
    configuration: PilotHarnessCollectorConfiguration,
    *,
    operations: PilotHarnessCollectorActivationOperations[Handle],
) -> PilotHarnessCollectorSession[Handle]:
    """Start and prove collection, publish release, and return the owned handle."""

    _require_previous(plan, ready, previous)
    handle: Handle | None = None
    current = previous
    try:
        handle = operations.start(plan, ready, configuration)
        operations.wait_ready(handle, configuration.readiness_timeout_seconds)
        capture = evaluate_pilot_harness_collector_active(
            plan,
            ready,
            configuration,
            operations.capture(plan, ready, configuration, handle),
        )
        digest = operations.seal(plan, ready, capture)
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise PilotHarnessCollectorActivationError(
                "collector context digest is invalid"
            )
        active = _transition(
            current,
            PilotHarnessPhase.COLLECTOR_ACTIVE,
            operations.clock(),
            collector_context_sha256=digest,
        )
        append_pilot_harness_transition(plan.evidence_root / "journal", active)
        current = active
        release = operations.publish_release(
            plan,
            ready,
            capture,
            digest,
            active,
            plan.expected_submitter_uid,
        )
        if (
            release.record_type is not BarrierRecordType.JOB_RELEASE
            or release.run_id != plan.run_id
            or release.nonce != plan.nonce
            or release.subject != ready.subject
            or release.collector_binding is None
            or release.collector_binding.sensor_instance_id
            != capture.context_record.sensor_instance_id
            or release.collector_binding.durable_context_sha256 != digest
        ):
            raise PilotHarnessCollectorActivationError(
                "published job release does not match active collection"
            )
        released = _transition(
            current,
            PilotHarnessPhase.JOB_RELEASED,
            operations.clock(),
            collector_context_sha256=digest,
            publication_fs_uid=plan.expected_submitter_uid,
        )
        append_pilot_harness_transition(plan.evidence_root / "journal", released)
        return PilotHarnessCollectorSession(
            handle, capture, release, digest, released
        )
    except Exception as exc:
        if handle is not None:
            try:
                operations.stop(handle)
            except Exception:
                pass
        try:
            failed = _transition(
                current,
                PilotHarnessPhase.FAILED,
                operations.clock(),
                collector_context_sha256=current.collector_context_sha256,
                failure_code="collector-activation-or-release-failed",
            )
            append_pilot_harness_transition(plan.evidence_root / "journal", failed)
        except Exception:
            pass
        if isinstance(exc, PilotHarnessCollectorActivationError):
            raise
        raise PilotHarnessCollectorActivationError(
            "collector activation or job release failed"
        ) from exc
