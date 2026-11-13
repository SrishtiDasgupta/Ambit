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


def exec_within_task_interval(event: ProcessLifecycleEvent, start: int, end: int) -> bool:
    """An explicit nonleader exec is the retiring caller's final operation.

    Callers must first validate the lifecycle/projection and match the projected
    calling task. Ordinary operations retain half-open interval semantics.
    """
    if event.event_kind is not ProcessEventKind.EXEC or not isinstance(event.event, ExecEvent):
        raise ValueError('execution attribution requires an exec record')
    stamp = event.common.boot_ns
    return start <= stamp < end or (start <= stamp == end and event.event.old_pid != event.event.pid)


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
    retirement_events: dict[int, ProcessLifecycleEvent] = {}
    observed_tgids: dict[int, int] = {}
    handover_gaps: dict[int, list[tuple[int, int]]] = {}
    for item in events:
        handover = item.event_kind is ProcessEventKind.EXEC and item.event.old_pid != item.event.pid
        if handover:
            old_pid = item.event.old_pid
            birth = births.get(old_pid)
            # sched_process_exec identifies the surviving caller explicitly.
            # A birth in this group and no intervening retirement are required;
            # a similar name, UID or nearby timestamp cannot establish continuity.
            if (old_pid in retired or birth is None or birth.common.tgid != item.common.tgid
                    or observed_tgids.get(old_pid, item.common.tgid) != item.common.tgid
                    or item.event.pid != item.common.pid or item.common.pid != item.common.tgid):
                raise ValueError('nonleader exec handover refers to a retired or foreign task')
        if item.common.pid in retired:
            previous = retirement_events[item.common.pid]
            if (not handover or previous.event_kind is not ProcessEventKind.EXIT
                    or previous.common.pid != previous.common.tgid
                    or previous.common.tgid != item.common.tgid):
                raise ValueError("PID reuse after a retired task is unsupported")
            # Linux de_thread replaces an exited leader with the executing
            # thread under the same TGID. Keep the inactive gap explicit.
            handover_gaps.setdefault(item.common.pid, []).append((retired.pop(item.common.pid), item.common.boot_ns))
            del retirement_events[item.common.pid]
        observed_tgids[item.common.pid] = item.common.tgid
        if item.event_kind is ProcessEventKind.FORK:
            assert isinstance(item.event, ForkEvent)
            if item.event.parent_pid != item.common.pid:
                raise ValueError("fork parent disagrees with the kernel calling task")
            if (item.event.child_pid == anchor.pid or item.event.child_pid in births
                    or item.event.child_pid in observed_tgids or item.event.child_pid in retired):
                raise ValueError("PID reuse or a fork-born anchor is unsupported")
            births[item.event.child_pid] = item
        elif item.event_kind is ProcessEventKind.EXIT:
            retired[item.common.pid] = item.common.boot_ns
            retirement_events[item.common.pid] = item
        elif item.event_kind is ProcessEventKind.EXEC:
            assert isinstance(item.event, ExecEvent)
            if item.event.old_pid in retired:
                raise ValueError("exec refers to a retired task identity")
            if item.event.old_pid != item.event.pid:
                retired[item.event.old_pid] = item.common.boot_ns
                retirement_events[item.event.old_pid] = item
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
        for gap_start, resume in handover_gaps.get(task.pid, ()):
            if confirmed and (gap_start < start or resume < gap_start):
                raise ValueError('nonleader exec handover interval disagrees')
            attributions.append(HostTaskAttribution(task.task_vertex_id, membership.process_vertex_id,
                contract_task_id if confirmed else None, start, gap_start,
                "observed-controller-lineage" if confirmed else "process-not-rooted-in-controller-lineage"))
            start = resume if confirmed else None
        if confirmed and end < start:
            raise ValueError('task lifetime ends before resumed attribution begins')
        attributions.append(HostTaskAttribution(task.task_vertex_id, membership.process_vertex_id,
            contract_task_id if confirmed else None, start, end,
            "observed-controller-lineage" if confirmed else "process-not-rooted-in-controller-lineage"))
    return HostProcessProjection(ancestry, projected, tuple(attributions), digest,
                                  root_exec.common.sequence, root_exec.common.boot_ns)
