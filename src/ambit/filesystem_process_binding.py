"""Conservative temporal joins between filesystem operations and process evidence."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Union

from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
)
from .schemas.filesystem_operation_records import FilesystemOpenOperationRecord
from .schemas.filesystem_process_bindings import (
    FilesystemProcessBinding,
    FilesystemProcessBindingSet,
    FilesystemProcessBindingStatus,
)
from .schemas.process_sensor_records import (
    ForkEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .storage.jsonl_filesystem_operations import (
    validate_filesystem_operation_stream,
)
from .storage.jsonl_process_sensor_records import validate_process_sensor_stream


ProcessSensorRecord = Union[
    ProcessSensorContext,
    ProcessLifecycleEvent,
    ProcessSensorHealth,
]


class FilesystemProcessBindingError(ValueError):
    """Raised when the source sets cannot support complete conservative joins."""


_FORK_SEQUENCE = re.compile(r":fork:([1-9][0-9]*)$")


def _fork_sequence(identity: str) -> int | None:
    match = _FORK_SEQUENCE.search(identity)
    return int(match.group(1)) if match is not None else None


def _clean_process_stream(
    records: Iterable[ProcessSensorRecord],
) -> tuple[
    tuple[ProcessSensorRecord, ...],
    ProcessSensorContext,
    tuple[ProcessLifecycleEvent, ...],
]:
    try:
        stream = validate_process_sensor_stream(records, require_terminal=True)
    except ValueError as exc:
        raise FilesystemProcessBindingError("process stream is invalid") from exc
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
        raise FilesystemProcessBindingError(
            "process binding requires one clean stopped stream"
        )
    events = tuple(
        item for item in stream if isinstance(item, ProcessLifecycleEvent)
    )
    return stream, context, events


def _birth(
    *,
    vertex_identity: str,
    expected_pid: int,
    identity_status: ProjectionIdentityStatus,
    events_by_sequence: dict[int, ProcessLifecycleEvent],
) -> tuple[int | None, int | None]:
    sequence = _fork_sequence(vertex_identity)
    if identity_status is ProjectionIdentityStatus.OBSERVED_BIRTH:
        if sequence is None:
            raise FilesystemProcessBindingError(
                "observed-birth vertex lacks a fork sequence"
            )
        event = events_by_sequence.get(sequence)
        if (
            event is None
            or event.event_kind is not ProcessEventKind.FORK
            or not isinstance(event.event, ForkEvent)
            or event.event.child_pid != expected_pid
        ):
            raise FilesystemProcessBindingError(
                "observed-birth vertex disagrees with process evidence"
            )
        return event.common.boot_ns, sequence
    if identity_status is ProjectionIdentityStatus.VERIFIED_START:
        if sequence is not None:
            raise FilesystemProcessBindingError(
                "verified-start vertex cannot claim a fork birth"
            )
        return None, None
    raise FilesystemProcessBindingError(
        "provisional process or task cannot support filesystem binding"
    )


def _interval_support(
    *,
    vertex_identity: str,
    expected_pid: int,
    identity_status: ProjectionIdentityStatus,
    operation_boot_ns: int,
    sensor_started_boot_ns: int,
    events: tuple[ProcessLifecycleEvent, ...],
    events_by_sequence: dict[int, ProcessLifecycleEvent],
    process_group: bool,
) -> tuple[bool, tuple[int, ...]]:
    birth_ns, birth_sequence = _birth(
        vertex_identity=vertex_identity,
        expected_pid=expected_pid,
        identity_status=identity_status,
        events_by_sequence=events_by_sequence,
    )
    lower = sensor_started_boot_ns if birth_ns is None else birth_ns
    exits = (
        ()
        if process_group
        else tuple(
            item
            for item in events
            if item.event_kind is ProcessEventKind.EXIT
            and item.common.pid == expected_pid
            and item.common.boot_ns >= lower
        )
    )
    # A nonleader exec can retire the old leader task while the thread group
    # continues under the same TGID.  Therefore sched_process_exit is a task-end
    # observation, not a safe process-end observation.  A clean stream would expose
    # a later fork if the TGID were reused; the current projection rejects PID reuse.
    exit_event = min(exits, key=lambda item: item.common.boot_ns) if exits else None
    alive = operation_boot_ns >= lower and (
        exit_event is None or operation_boot_ns < exit_event.common.boot_ns
    )
    support = tuple(
        value
        for value in (
            birth_sequence,
            None if exit_event is None else exit_event.common.sequence,
        )
        if value is not None
    )
    return alive, support


def bind_filesystem_operations_to_processes(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
    source_operation_stream_sha256: str,
    source_process_projection_sha256: str,
    source_process_stream_sha256: str,
) -> FilesystemProcessBindingSet:
    """Account for the complete operation stream against observed processes."""
    bindings = _bind_operations(
        operations=operations, process_projection=process_projection,
        process_records=process_records, allow_sparse_source_sequences=False,
    )
    return FilesystemProcessBindingSet(
        run_id=process_projection.run_id,
        boot_id=process_projection.boot_id,
        source_operation_stream_sha256=source_operation_stream_sha256,
        source_process_projection_sha256=source_process_projection_sha256,
        source_process_stream_sha256=source_process_stream_sha256,
        bindings=bindings,
    )


def bind_selected_filesystem_operations_to_processes(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
) -> tuple[FilesystemProcessBinding, ...]:
    """Bind an ordered selection from one sealed artifact with native ordinals."""
    return _bind_operations(
        operations=operations, process_projection=process_projection,
        process_records=process_records, allow_sparse_source_sequences=True,
    )


def _bind_operations(
    *,
    operations: Iterable[FilesystemOpenOperationRecord],
    process_projection: PilotTaskProcessProjection,
    process_records: Iterable[ProcessSensorRecord],
    allow_sparse_source_sequences: bool,
) -> tuple[FilesystemProcessBinding, ...]:
    if not isinstance(process_projection, PilotTaskProcessProjection):
        raise TypeError("process_projection must be PilotTaskProcessProjection")
    try:
        operation_stream = validate_filesystem_operation_stream(
            operations, expected_run_id=process_projection.run_id,
            allow_sparse_source_sequences=allow_sparse_source_sequences,
        )
    except ValueError as exc:
        raise FilesystemProcessBindingError("operation stream is invalid") from exc
    _, context, process_events = _clean_process_stream(process_records)
    if context.boot_id != process_projection.boot_id:
        raise FilesystemProcessBindingError(
            "process stream and projection boot identities disagree"
        )
    if any(item.initiator.boot_id != context.boot_id for item in operation_stream):
        raise FilesystemProcessBindingError(
            "filesystem and process boot identities disagree"
        )
    events_by_sequence = {item.common.sequence: item for item in process_events}
    if len(events_by_sequence) != len(process_events):
        raise FilesystemProcessBindingError("process event sequence is duplicated")

    strong = set(process_projection.strong_process_candidates)
    processes_by_tgid: dict[int, list] = {}
    for process in process_projection.process_vertices:
        if process.process_vertex_id in strong:
            processes_by_tgid.setdefault(process.tgid, []).append(process)
    memberships = {
        item.task_vertex_id: item for item in process_projection.memberships
    }
    tasks_by_key: dict[tuple[int, int], list] = {}
    for task in process_projection.task_vertices:
        if task.tgid is not None:
            tasks_by_key.setdefault((task.tgid, task.pid), []).append(task)

    bindings: list[FilesystemProcessBinding] = []
    for operation in operation_stream:
        initiator = operation.initiator
        valid_processes: list[tuple[object, tuple[int, ...]]] = []
        for process in processes_by_tgid.get(initiator.tgid, []):
            alive, support = _interval_support(
                vertex_identity=process.process_vertex_id,
                expected_pid=process.tgid,
                identity_status=process.identity_status,
                operation_boot_ns=operation.envelope.observed_monotonic_time_ns,
                sensor_started_boot_ns=context.started_boot_ns,
                events=process_events,
                events_by_sequence=events_by_sequence,
                process_group=True,
            )
            if alive:
                valid_processes.append((process, support))
        candidate_ids = tuple(
            sorted(item.process_vertex_id for item, _ in valid_processes)
        )
        common = dict(
            operation_record_id=operation.envelope.record_id,
            operation_source_sequence=operation.envelope.source_sequence,
            operation_boot_ns=operation.envelope.observed_monotonic_time_ns,
            initiator_observed_identity=initiator.observed_identity,
            boot_id=initiator.boot_id,
            tgid=initiator.tgid,
            tid=initiator.tid,
        )
        if not valid_processes:
            bindings.append(
                FilesystemProcessBinding(
                    **common,
                    status=FilesystemProcessBindingStatus.UNRESOLVED_PROCESS,
                    process_vertex_id=None,
                    task_vertex_id=None,
                    candidate_process_vertex_ids=(),
                    supporting_process_sequences=(),
                    reason="no strong process endpoint is alive at the operation time",
                )
            )
            continue
        if len(valid_processes) > 1:
            bindings.append(
                FilesystemProcessBinding(
                    **common,
                    status=FilesystemProcessBindingStatus.AMBIGUOUS_PROCESS,
                    process_vertex_id=None,
                    task_vertex_id=None,
                    candidate_process_vertex_ids=candidate_ids,
                    supporting_process_sequences=tuple(
                        sequence
                        for _, support in valid_processes
                        for sequence in support
                    ),
                    reason="multiple strong process lifetimes match the operation",
                )
            )
            continue
        process, process_support = valid_processes[0]
        valid_tasks: list[tuple[object, tuple[int, ...]]] = []
        for task in tasks_by_key.get((initiator.tgid, initiator.tid), []):
            membership = memberships[task.task_vertex_id]
            if (
                membership.process_vertex_id != process.process_vertex_id
                or membership.endpoint_binding_status
                is not ProjectionEndpointBindingStatus.CONFIRMED
            ):
                continue
            alive, support = _interval_support(
                vertex_identity=task.task_vertex_id,
                expected_pid=task.pid,
                identity_status=task.identity_status,
                operation_boot_ns=operation.envelope.observed_monotonic_time_ns,
                sensor_started_boot_ns=context.started_boot_ns,
                events=process_events,
                events_by_sequence=events_by_sequence,
                process_group=False,
            )
            if alive:
                valid_tasks.append((task, support))
        if len(valid_tasks) == 1:
            task, task_support = valid_tasks[0]
            status = FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS
            task_vertex_id = task.task_vertex_id
            support = tuple(sorted(set(process_support + task_support)))
            reason = (
                "boot identity, TGID/TID, projection membership, and observed "
                "lifetime agree"
            )
        else:
            status = FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY
            task_vertex_id = None
            support = process_support
            reason = (
                "process lifetime is unique but the initiating thread was not "
                "independently observed"
                if not valid_tasks
                else "process lifetime is unique but task identity is ambiguous"
            )
        bindings.append(
            FilesystemProcessBinding(
                **common,
                status=status,
                process_vertex_id=process.process_vertex_id,
                task_vertex_id=task_vertex_id,
                candidate_process_vertex_ids=(process.process_vertex_id,),
                supporting_process_sequences=support,
                reason=reason,
            )
        )

    return tuple(bindings)
