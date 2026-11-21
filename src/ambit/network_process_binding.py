"""Conservative temporal joins between network operations and process evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Union

from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
)
from .schemas.network_operation_records import NetworkCanonicalOperationRecord
from .schemas.network_process_bindings import (
    NetworkProcessBinding,
    NetworkProcessBindingSet,
    NetworkProcessBindingStatus,
)
from .schemas.process_sensor_records import (
    ExitEvent,
    ForkEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .storage.jsonl_network_operations import validate_network_operation_stream
from .storage.jsonl_process_sensor_records import validate_process_sensor_stream


ProcessSensorRecord = Union[
    ProcessSensorContext, ProcessLifecycleEvent, ProcessSensorHealth
]
_FORK_SEQUENCE = re.compile(r":fork:([1-9][0-9]*)$")


class NetworkProcessBindingError(ValueError):
    """Raised when network and process evidence cannot support a complete join."""


def _clean_process_stream(
    records: Iterable[ProcessSensorRecord],
) -> tuple[ProcessSensorContext, tuple[ProcessLifecycleEvent, ...]]:
    try:
        stream = validate_process_sensor_stream(records, require_terminal=True)
    except ValueError as exc:
        raise NetworkProcessBindingError("process stream is invalid") from exc
    context = stream[0]
    terminal = stream[-1]
    assert isinstance(context, ProcessSensorContext)
    if (
        not isinstance(terminal, ProcessSensorHealth)
        or terminal.status is not ProcessSensorStatus.STOPPED
        or terminal.ring_reservation_failures != 0
        or terminal.abi_records_rejected != 0
        or terminal.userspace_write_failures != 0
        or terminal.kernel_events_observed != terminal.ring_events_submitted
        or terminal.ring_events_submitted != terminal.userspace_events_received
        or terminal.userspace_events_received != terminal.events_written
    ):
        raise NetworkProcessBindingError("binding requires one clean process stream")
    return context, tuple(
        item for item in stream if isinstance(item, ProcessLifecycleEvent)
    )


def _birth(
    identity: str,
    pid: int,
    status: ProjectionIdentityStatus,
    by_sequence: dict[int, ProcessLifecycleEvent],
) -> tuple[int | None, int | None]:
    match = _FORK_SEQUENCE.search(identity)
    sequence = int(match.group(1)) if match is not None else None
    if status is ProjectionIdentityStatus.OBSERVED_BIRTH:
        event = by_sequence.get(sequence) if sequence is not None else None
        if (
            event is None
            or event.event_kind is not ProcessEventKind.FORK
            or not isinstance(event.event, ForkEvent)
            or event.event.child_pid != pid
        ):
            raise NetworkProcessBindingError(
                "observed-birth endpoint disagrees with process evidence"
            )
        return event.common.boot_ns, sequence
    if status is ProjectionIdentityStatus.VERIFIED_START and sequence is None:
        return None, None
    raise NetworkProcessBindingError(
        "provisional endpoint cannot support network binding"
    )


def _alive(
    *,
    identity: str,
    pid: int,
    status: ProjectionIdentityStatus,
    operation_ns: int,
    started_ns: int,
    events: tuple[ProcessLifecycleEvent, ...],
    by_sequence: dict[int, ProcessLifecycleEvent],
    process_group: bool,
) -> tuple[bool, tuple[int, ...]]:
    birth_ns, birth_sequence = _birth(identity, pid, status, by_sequence)
    lower = started_ns if birth_ns is None else birth_ns
    exits = () if process_group else tuple(
        item for item in events
        if item.event_kind is ProcessEventKind.EXIT
        and isinstance(item.event, ExitEvent)
        and item.common.pid == pid
        and item.common.boot_ns >= lower
    )
    exit_event = min(exits, key=lambda item: item.common.boot_ns) if exits else None
    alive = operation_ns >= lower and (
        exit_event is None or operation_ns < exit_event.common.boot_ns
    )
    support = tuple(
        item for item in (
            birth_sequence,
            None if exit_event is None else exit_event.common.sequence,
        ) if item is not None
    )
    return alive, support


def bind_network_operations_to_processes(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
    source_operation_stream_sha256: str,
    source_process_projection_sha256: str,
    source_process_stream_sha256: str,
) -> NetworkProcessBindingSet:
    """Account for the complete operation stream against observed processes."""
    bindings = _bind_operations(
        operations=operations, process_projection=process_projection,
        process_records=process_records, allow_sparse_source_sequences=False,
    )
    return NetworkProcessBindingSet(
        run_id=process_projection.run_id,
        boot_id=process_projection.boot_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_process_projection_sha256=source_process_projection_sha256,
        source_process_stream_sha256=source_process_stream_sha256,
        bindings=bindings,
    )


def bind_selected_network_operations_to_processes(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
) -> tuple[NetworkProcessBinding, ...]:
    """Bind an ordered selection from one sealed artifact with native ordinals."""
    return _bind_operations(
        operations=operations, process_projection=process_projection,
        process_records=process_records, allow_sparse_source_sequences=True,
    )


def _bind_operations(
    *,
    operations: Iterable[NetworkCanonicalOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
    allow_sparse_source_sequences: bool,
) -> tuple[NetworkProcessBinding, ...]:
    if not isinstance(process_projection, PilotTaskProcessProjection):
        raise TypeError("process_projection must be PilotTaskProcessProjection")
    try:
        operation_stream = validate_network_operation_stream(
            operations, expected_run_id=process_projection.run_id,
            allow_sparse_source_sequences=allow_sparse_source_sequences,
        )
    except ValueError as exc:
        raise NetworkProcessBindingError("operation stream is invalid") from exc
    context, process_events = _clean_process_stream(process_records)
    if context.boot_id != process_projection.boot_id:
        raise NetworkProcessBindingError("process boot identities disagree")
    if any(item.initiator.boot_id != context.boot_id for item in operation_stream):
        raise NetworkProcessBindingError("network and process boot identities disagree")
    by_sequence = {item.common.sequence: item for item in process_events}
    if len(by_sequence) != len(process_events):
        raise NetworkProcessBindingError("process event sequence is duplicated")

    strong = set(process_projection.strong_process_candidates)
    processes_by_tgid: dict[int, list[object]] = {}
    for process in process_projection.process_vertices:
        if process.process_vertex_id in strong:
            processes_by_tgid.setdefault(process.tgid, []).append(process)
    memberships = {item.task_vertex_id: item for item in process_projection.memberships}
    tasks_by_key: dict[tuple[int, int], list[object]] = {}
    for task in process_projection.task_vertices:
        if task.tgid is not None:
            tasks_by_key.setdefault((task.tgid, task.pid), []).append(task)

    bindings: list[NetworkProcessBinding] = []
    for operation in operation_stream:
        initiator = operation.initiator
        valid_processes: list[tuple[object, tuple[int, ...]]] = []
        for process in processes_by_tgid.get(initiator.tgid, []):
            alive, support = _alive(
                identity=process.process_vertex_id,
                pid=process.tgid,
                status=process.identity_status,
                operation_ns=operation.envelope.observed_monotonic_time_ns,
                started_ns=context.started_boot_ns,
                events=process_events,
                by_sequence=by_sequence,
                process_group=True,
            )
            if alive:
                valid_processes.append((process, support))
        common = dict(
            operation_record_id=operation.envelope.record_id,
            operation_source_sequence=operation.envelope.source_sequence,
            operation_boot_ns=operation.envelope.observed_monotonic_time_ns,
            initiator_observed_identity=initiator.observed_identity,
            boot_id=initiator.boot_id,
            tgid=initiator.tgid,
            tid=initiator.tid,
        )
        candidates = tuple(sorted(
            item.process_vertex_id for item, _ in valid_processes
        ))
        if not valid_processes:
            bindings.append(NetworkProcessBinding(
                **common, status=NetworkProcessBindingStatus.UNRESOLVED_PROCESS,
                process_vertex_id=None, task_vertex_id=None,
                candidate_process_vertex_ids=(), supporting_process_sequences=(),
                reason="no strong process endpoint is alive at the operation time",
            ))
            continue
        if len(valid_processes) > 1:
            bindings.append(NetworkProcessBinding(
                **common, status=NetworkProcessBindingStatus.AMBIGUOUS_PROCESS,
                process_vertex_id=None, task_vertex_id=None,
                candidate_process_vertex_ids=candidates,
                supporting_process_sequences=tuple(
                    sequence for _, support in valid_processes for sequence in support
                ),
                reason="multiple strong process lifetimes match the operation",
            ))
            continue
        process, process_support = valid_processes[0]
        valid_tasks: list[tuple[object, tuple[int, ...]]] = []
        for task in tasks_by_key.get((initiator.tgid, initiator.tid), []):
            membership = memberships.get(task.task_vertex_id)
            if (
                membership is None
                or membership.process_vertex_id != process.process_vertex_id
                or membership.endpoint_binding_status
                is not ProjectionEndpointBindingStatus.CONFIRMED
            ):
                continue
            alive, support = _alive(
                identity=task.task_vertex_id,
                pid=task.pid,
                status=task.identity_status,
                operation_ns=operation.envelope.observed_monotonic_time_ns,
                started_ns=context.started_boot_ns,
                events=process_events,
                by_sequence=by_sequence,
                process_group=False,
            )
            if alive:
                valid_tasks.append((task, support))
        if len(valid_tasks) == 1:
            task, task_support = valid_tasks[0]
            status = NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
            task_id = task.task_vertex_id
            support = tuple(sorted(set(process_support + task_support)))
            reason = "boot ID, TGID/TID, membership, and lifetime agree"
        else:
            status = NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY
            task_id = None
            support = process_support
            reason = (
                "process lifetime is unique but the initiating thread was not independently observed"
                if not valid_tasks else
                "process lifetime is unique but task identity is ambiguous"
            )
        bindings.append(NetworkProcessBinding(
            **common, status=status,
            process_vertex_id=process.process_vertex_id,
            task_vertex_id=task_id,
            candidate_process_vertex_ids=(process.process_vertex_id,),
            supporting_process_sequences=support,
            reason=reason,
        ))
    return tuple(bindings)
