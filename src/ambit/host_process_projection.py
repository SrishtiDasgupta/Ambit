"""Shared host process ancestry and causal contract-task attribution.

The enrolled root is an independent trusted input. Scope, UID, command names and
paths never substitute for observed ancestry. Attribution is not authorization.
"""

from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass

from .host_process_scope import HostProcessScopeEvent, HostProcessScopeNormalization, HostProcessScopeRole
from .pilot_task_ancestry_normalizer import (
    PilotTaskAncestryNormalization, VerifiedProcessAnchor, normalize_pilot_task_ancestry,
)
from .pilot_task_process_projection import (
    PilotTaskProcessProjection, ProjectionEndpointBindingStatus, project_pilot_tasks_and_processes,
)
from .schemas.process_sensor_records import (
    ExecEvent, ForkEvent, ProcessEventKind, ProcessLifecycleEvent, ProcessSensorContext,
    ProcessSensorHealth, ProcessSensorScopeMatch, ProcessSensorScopeType, ProcessSensorStatus,
)
from .storage.json_pilot_task_ancestry import encode_pilot_task_ancestry
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


@dataclass(frozen=True)
class HostTaskAttribution:
    task_vertex_id: str
    process_vertex_id: str | None
    contract_task_id: str | None
    active_from_boottime_ns: int | None
    active_until_boottime_ns: int
    reason: str


@dataclass(frozen=True)
class HostProcessProjection:
    ancestry: PilotTaskAncestryNormalization
    projection: PilotTaskProcessProjection
    attributions: tuple[HostTaskAttribution, ...]
    process_stream_sha256: str
    controller_exec_source_sequence: int
    controller_started_boottime_ns: int


def derive_host_process_projection(*, run_id: str, contract_task_id: str, process_payload: bytes,
                                   anchor: VerifiedProcessAnchor, enrolled_boottime_ns: int,
                                   controller_finished_boottime_ns: int) -> HostProcessProjection:
    """Derive source-relative identities and lineage from a clean native stream."""
    if (any(not isinstance(value, str) or not value or value != value.strip() or "\0" in value
            for value in (run_id, contract_task_id)) or not isinstance(process_payload, bytes)
            or not isinstance(anchor, VerifiedProcessAnchor)
            or type(enrolled_boottime_ns) is not int or enrolled_boottime_ns < 0
            or type(controller_finished_boottime_ns) is not int or controller_finished_boottime_ns < enrolled_boottime_ns):
        raise ValueError("host process projection input is invalid")
    records = decode_process_sensor_stream(process_payload)
    context, terminal = records[0], records[-1]
    events = tuple(item for item in records if isinstance(item, ProcessLifecycleEvent))
    if (not isinstance(context, ProcessSensorContext) or not isinstance(terminal, ProcessSensorHealth)
            or context.collector_euid != 0 or context.scope_type is not ProcessSensorScopeType.CGROUP_V2
            or context.scope_match is not ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
            or context.target_cgroup_id != anchor.cgroup_id or context.started_boot_ns > enrolled_boottime_ns
            or terminal.boot_ns < controller_finished_boottime_ns
            or terminal.status is not ProcessSensorStatus.STOPPED
            or terminal.ring_reservation_failures or terminal.abi_records_rejected or terminal.userspace_write_failures
            or any(value != len(events) for value in (terminal.kernel_events_observed, terminal.ring_events_submitted,
                                                     terminal.userspace_events_received, terminal.events_written))
            or any(item.common.boot_ns > controller_finished_boottime_ns for item in events)):
        raise ValueError("host process projection requires a clean complete capture interval")
    root_execs = tuple(item for item in events if item.event_kind is ProcessEventKind.EXEC
                       and item.common.tgid == anchor.pid and item.common.cgroup_id == anchor.cgroup_id
                       and item.common.boot_ns >= enrolled_boottime_ns)
    if not root_execs:
        raise ValueError("enrolled anchor exec is absent from the clean process stream")
    root_exec = root_execs[0]
    births: dict[int, ProcessLifecycleEvent] = {}
    retired: dict[int, int] = {}
    for item in events:
        if item.common.pid in retired:
            raise ValueError("PID reuse after a retired task is unsupported")
        if item.event_kind is ProcessEventKind.FORK:
            assert isinstance(item.event, ForkEvent)
            if item.event.parent_pid != item.common.pid:
                raise ValueError("fork parent disagrees with the kernel calling task")
            if item.event.child_pid == anchor.pid or item.event.child_pid in births:
                raise ValueError("PID reuse or a fork-born anchor is unsupported")
            births[item.event.child_pid] = item
        elif item.event_kind is ProcessEventKind.EXIT:
            retired[item.common.pid] = item.common.boot_ns
        elif item.event_kind is ProcessEventKind.EXEC:
            assert isinstance(item.event, ExecEvent)
            if item.event.old_pid in retired:
                raise ValueError("exec refers to a retired task identity")
            if item.event.old_pid != item.event.pid:
                retired[item.event.old_pid] = item.common.boot_ns
        if item.common.tgid == anchor.pid and item.common.sequence < root_exec.common.sequence:
            raise ValueError("pre-release anchor process activity is unsupported")
    digest = hashlib.sha256(process_payload).hexdigest()
    scope = HostProcessScopeNormalization(run_id, context.sensor_instance_id, digest, tuple(
        HostProcessScopeEvent(item.common.sequence, item.event_kind, item.common.cgroup_id, item.common.pid,
                              item.common.tgid, HostProcessScopeRole.VERIFIED_TARGET
                              if item.common.cgroup_id == anchor.cgroup_id else HostProcessScopeRole.UNRESOLVED_DESCENDANT)
        for item in events
    ))
    ancestry = normalize_pilot_task_ancestry(boot_id=context.boot_id, records=records,
                                            scope_normalization=scope, verified_anchors=(anchor,))
    projected = project_pilot_tasks_and_processes(ancestry=ancestry,
        source_task_ancestry_sha256=hashlib.sha256(encode_pilot_task_ancestry(ancestry)).hexdigest())
    root_identity = f"linux-process:{context.boot_id}:{anchor.pid}:start:{anchor.process_start_ticks}"
    rooted = {root_identity}
    active_from = {root_identity: root_exec.common.boot_ns}
    by_sequence = {item.common.sequence: item for item in events}
    children = {}
    for edge in projected.process_spawns:
        if edge.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED:
            children.setdefault(edge.parent_process_vertex_id, []).append(edge)
    pending = deque((root_identity,))
    while pending:
        parent_id = pending.popleft()
        for edge in children.get(parent_id, ()):
            if edge.child_process_vertex_id in rooted:
                raise ValueError("controller ancestry contains a repeated rooted process")
            birth = by_sequence[edge.source_sequence]
            if birth.common.boot_ns < active_from[parent_id]:
                raise ValueError("observed process ancestry predates the rooted controller lifetime")
            rooted.add(edge.child_process_vertex_id)
            active_from[edge.child_process_vertex_id] = birth.common.boot_ns
            pending.append(edge.child_process_vertex_id)
    tasks = {item.task_vertex_id: item for item in projected.task_vertices}
    attributions = []
    for membership in projected.memberships:
        task = tasks[membership.task_vertex_id]
        confirmed = (membership.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED
                     and membership.process_vertex_id in rooted)
        start = None
        if confirmed:
            birth = births.get(task.pid)
            start = max(active_from[membership.process_vertex_id], birth.common.boot_ns if birth else root_exec.common.boot_ns)
        end = retired.get(task.pid, controller_finished_boottime_ns)
        if confirmed and end < start:
            raise ValueError("task lifetime ends before rooted attribution begins")
        attributions.append(HostTaskAttribution(task.task_vertex_id, membership.process_vertex_id,
            contract_task_id if confirmed else None, start, end,
            "observed-controller-lineage" if confirmed else "process-not-rooted-in-controller-lineage"))
    return HostProcessProjection(ancestry, projected, tuple(attributions), digest,
                                  root_exec.common.sequence, root_exec.common.boot_ns)
