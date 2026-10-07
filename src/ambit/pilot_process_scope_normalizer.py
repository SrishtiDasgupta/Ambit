"""Pure cgroup-scope attribution for the Slurm/Apptainer identity pilot.

This module answers one narrow question: which independently verified cgroup
boundary contained each process-lifecycle event?  It does not infer container
identity, platform ownership, process ancestry, or task-authority classification.
"""

from __future__ import annotations

import enum
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable

from .schemas.process_sensor_records import (
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
)


PILOT_PROCESS_SCOPE_NORMALIZATION_SCHEMA_V01 = (
    "ambit.pilot-process-scope-normalization/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotProcessScopeNormalizationError(ValueError):
    """Raised when scope evidence cannot support complete event attribution."""


class ProcessScopeRole(str, enum.Enum):
    """Evidence-supported location of an event within one Slurm job cgroup."""

    VERIFIED_JOB_ROOT = "verified-job-root"
    VERIFIED_BATCH_SCOPE = "verified-batch-scope"
    VERIFIED_WORKLOAD_STEP = "verified-workload-step"
    UNRESOLVED_JOB_DESCENDANT = "unresolved-job-descendant"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise PilotProcessScopeNormalizationError(
            f"{field} must be non-empty text"
        )


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotProcessScopeNormalizationError(
            f"{field} must be a positive integer"
        )


def _sha256(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotProcessScopeNormalizationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _canonical_absolute_path(value: object, field: str) -> PurePosixPath:
    _text(value, field)
    assert isinstance(value, str)
    path = PurePosixPath(value)
    if (
        not path.is_absolute()
        or value != path.as_posix()
        or value == "/"
        or ".." in path.parts
    ):
        raise PilotProcessScopeNormalizationError(
            f"{field} must be a canonical absolute non-root path"
        )
    return path


def _job_root(path: PurePosixPath, job_id: int) -> PurePosixPath | None:
    marker = f"job_{job_id}"
    indices = [index for index, part in enumerate(path.parts) if part == marker]
    if len(indices) != 1:
        return None
    return PurePosixPath(*path.parts[: indices[0] + 1])


@dataclass(frozen=True)
class PilotProcessScopeEvidence:
    """Exact verified identities and immutable inputs to one normalization."""

    run_id: str
    cluster_name: str
    node_name: str
    boot_id: str
    job_id: int
    step_id: str
    job_root_cgroup_id: int
    job_root_cgroup_path: str
    job_batch_cgroup_id: int
    job_batch_cgroup_path: str
    workload_step_cgroup_id: int
    workload_step_cgroup_path: str
    process_stream_sha256: str
    job_verification_sha256: str
    step_verification_sha256: str

    def __post_init__(self) -> None:
        for field in ("run_id", "cluster_name", "node_name", "step_id"):
            _text(getattr(self, field), field)
        try:
            parsed_boot_id = uuid.UUID(self.boot_id)
        except (AttributeError, ValueError) as exc:
            raise PilotProcessScopeNormalizationError(
                "boot_id must be a canonical UUID"
            ) from exc
        if str(parsed_boot_id) != self.boot_id:
            raise PilotProcessScopeNormalizationError(
                "boot_id must be a canonical UUID"
            )
        _positive(self.job_id, "job_id")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise PilotProcessScopeNormalizationError(
                "step_id must belong to job_id"
            )

        ids = (
            self.job_root_cgroup_id,
            self.job_batch_cgroup_id,
            self.workload_step_cgroup_id,
        )
        for field in (
            "job_root_cgroup_id",
            "job_batch_cgroup_id",
            "workload_step_cgroup_id",
        ):
            _positive(getattr(self, field), field)
        if len(set(ids)) != len(ids):
            raise PilotProcessScopeNormalizationError(
                "verified cgroup identities must be distinct"
            )

        root = _canonical_absolute_path(
            self.job_root_cgroup_path, "job_root_cgroup_path"
        )
        batch = _canonical_absolute_path(
            self.job_batch_cgroup_path, "job_batch_cgroup_path"
        )
        workload = _canonical_absolute_path(
            self.workload_step_cgroup_path, "workload_step_cgroup_path"
        )
        expected_root = _job_root(batch, self.job_id)
        workload_root = _job_root(workload, self.job_id)
        if expected_root is None or workload_root is None:
            raise PilotProcessScopeNormalizationError(
                "verified cgroup paths must contain the exact Slurm job identity"
            )
        if root != expected_root or root != workload_root:
            raise PilotProcessScopeNormalizationError(
                "verified cgroup paths must share the exact job root"
            )
        if batch != root / "step_batch" / "user" / "task_0":
            raise PilotProcessScopeNormalizationError(
                "job_batch_cgroup_path must identify the verified batch task"
            )
        step_component = self.step_id.split(".", 1)[1]
        if workload != root / f"step_{step_component}" / "user" / "task_0":
            raise PilotProcessScopeNormalizationError(
                "workload_step_cgroup_path must identify the verified explicit step"
            )

        for field in (
            "process_stream_sha256",
            "job_verification_sha256",
            "step_verification_sha256",
        ):
            _sha256(getattr(self, field), field)


@dataclass(frozen=True, order=True)
class ProcessScopeRoleCount:
    scope_role: ProcessScopeRole
    event_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.scope_role, ProcessScopeRole):
            raise PilotProcessScopeNormalizationError("scope_role is invalid")
        if (
            isinstance(self.event_count, bool)
            or not isinstance(self.event_count, int)
            or self.event_count < 0
        ):
            raise PilotProcessScopeNormalizationError(
                "event_count must be a non-negative integer"
            )


@dataclass(frozen=True)
class ProcessScopeEventAttribution:
    """One raw event attributed only by its exact numeric cgroup identity."""

    source_sequence: int
    event_kind: ProcessEventKind
    cgroup_id: int
    pid: int
    tgid: int
    uid: int
    gid: int
    scope_role: ProcessScopeRole

    def __post_init__(self) -> None:
        for field in ("source_sequence", "cgroup_id", "pid", "tgid"):
            _positive(getattr(self, field), field)
        for field in ("uid", "gid"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise PilotProcessScopeNormalizationError(
                    f"{field} must be a non-negative integer"
                )
        if not isinstance(self.event_kind, ProcessEventKind):
            raise PilotProcessScopeNormalizationError("event_kind is invalid")
        if not isinstance(self.scope_role, ProcessScopeRole):
            raise PilotProcessScopeNormalizationError("scope_role is invalid")


@dataclass(frozen=True)
class PilotProcessScopeNormalization:
    """Complete, provenance-bound attribution of one clean sensor stream."""

    run_id: str
    job_id: int
    step_id: str
    sensor_instance_id: str
    process_stream_sha256: str
    job_verification_sha256: str
    step_verification_sha256: str
    event_count: int
    role_counts: tuple[ProcessScopeRoleCount, ...]
    events: tuple[ProcessScopeEventAttribution, ...]
    schema_version: str = PILOT_PROCESS_SCOPE_NORMALIZATION_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PILOT_PROCESS_SCOPE_NORMALIZATION_SCHEMA_V01:
            raise PilotProcessScopeNormalizationError(
                "unsupported process-scope normalization schema"
            )
        _text(self.run_id, "run_id")
        _positive(self.job_id, "job_id")
        _text(self.step_id, "step_id")
        _text(self.sensor_instance_id, "sensor_instance_id")
        for field in (
            "process_stream_sha256",
            "job_verification_sha256",
            "step_verification_sha256",
        ):
            _sha256(getattr(self, field), field)
        if self.event_count != len(self.events):
            raise PilotProcessScopeNormalizationError(
                "event_count must equal the number of event attributions"
            )
        if tuple(item.source_sequence for item in self.events) != tuple(
            sorted(item.source_sequence for item in self.events)
        ):
            raise PilotProcessScopeNormalizationError(
                "event attributions must be ordered by source sequence"
            )
        expected_roles = tuple(ProcessScopeRole)
        if tuple(item.scope_role for item in self.role_counts) != expected_roles:
            raise PilotProcessScopeNormalizationError(
                "role_counts must contain every role in schema order"
            )
        actual_counts = Counter(item.scope_role for item in self.events)
        if any(
            item.event_count != actual_counts[item.scope_role]
            for item in self.role_counts
        ):
            raise PilotProcessScopeNormalizationError(
                "role_counts do not account for all events"
            )


def _require_clean_stream(
    records: Iterable[ProcessSensorRecord],
) -> tuple[ProcessSensorRecord, ...]:
    try:
        materialized = validate_process_sensor_stream(records)
    except (TypeError, ValueError) as exc:
        raise PilotProcessScopeNormalizationError(
            "process evidence requires a valid clean terminal stream"
        ) from exc
    terminal = materialized[-1]
    events = tuple(
        item for item in materialized if isinstance(item, ProcessLifecycleEvent)
    )
    if (
        not isinstance(terminal, ProcessSensorHealth)
        or terminal.status is not ProcessSensorStatus.STOPPED
        or terminal.ring_reservation_failures != 0
        or terminal.abi_records_rejected != 0
        or terminal.userspace_write_failures != 0
        or terminal.events_written != len(events)
        or terminal.userspace_events_received != len(events)
        or terminal.ring_events_submitted != len(events)
        or terminal.kernel_events_observed != len(events)
    ):
        raise PilotProcessScopeNormalizationError(
            "process evidence requires a clean terminal stream"
        )
    return materialized


def _require_matching_context(
    evidence: PilotProcessScopeEvidence,
    context: ProcessSensorContext,
) -> None:
    expected_target_path = f"/sys/fs/cgroup{evidence.job_root_cgroup_path}"
    if (
        context.cluster_name != evidence.cluster_name
        or context.node_name != evidence.node_name
        or context.boot_id != evidence.boot_id
        or context.scope_type is not ProcessSensorScopeType.CGROUP_V2
        or context.scope_match is not ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        or context.target_cgroup_id != evidence.job_root_cgroup_id
        or context.target_cgroup_path != expected_target_path
    ):
        raise PilotProcessScopeNormalizationError(
            "sensor context does not match the verified job context"
        )


def _role(evidence: PilotProcessScopeEvidence, cgroup_id: int) -> ProcessScopeRole:
    if cgroup_id == evidence.job_root_cgroup_id:
        return ProcessScopeRole.VERIFIED_JOB_ROOT
    if cgroup_id == evidence.job_batch_cgroup_id:
        return ProcessScopeRole.VERIFIED_BATCH_SCOPE
    if cgroup_id == evidence.workload_step_cgroup_id:
        return ProcessScopeRole.VERIFIED_WORKLOAD_STEP
    return ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT


def normalize_pilot_process_scope(
    evidence: PilotProcessScopeEvidence,
    records: Iterable[ProcessSensorRecord],
) -> PilotProcessScopeNormalization:
    """Attribute every event without inferring ownership from names or UIDs."""

    if not isinstance(evidence, PilotProcessScopeEvidence):
        raise TypeError("evidence must be PilotProcessScopeEvidence")
    materialized = _require_clean_stream(records)
    context = materialized[0]
    assert isinstance(context, ProcessSensorContext)
    _require_matching_context(evidence, context)

    attributed = tuple(
        ProcessScopeEventAttribution(
            source_sequence=item.common.sequence,
            event_kind=item.event_kind,
            cgroup_id=item.common.cgroup_id,
            pid=item.common.pid,
            tgid=item.common.tgid,
            uid=item.common.uid,
            gid=item.common.gid,
            scope_role=_role(evidence, item.common.cgroup_id),
        )
        for item in materialized
        if isinstance(item, ProcessLifecycleEvent)
    )
    counts = Counter(item.scope_role for item in attributed)
    return PilotProcessScopeNormalization(
        run_id=evidence.run_id,
        job_id=evidence.job_id,
        step_id=evidence.step_id,
        sensor_instance_id=context.sensor_instance_id,
        process_stream_sha256=evidence.process_stream_sha256,
        job_verification_sha256=evidence.job_verification_sha256,
        step_verification_sha256=evidence.step_verification_sha256,
        event_count=len(attributed),
        role_counts=tuple(
            ProcessScopeRoleCount(role, counts[role]) for role in ProcessScopeRole
        ),
        events=attributed,
    )
