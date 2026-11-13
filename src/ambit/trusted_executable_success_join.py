"""Join exact permission handles to successful kernel exec observations."""

from __future__ import annotations

import stat
from dataclasses import dataclass
from collections import defaultdict
from collections.abc import Iterable

from .pilot_task_process_projection import PilotTaskProcessProjection
from .trusted_executable_identity import bind_trusted_executable_identities, _source_namespace, _process_birth
from .schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from .schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from .schemas.trusted_executable_identity import (
    TrustedExecutableIdentityObservation,
)
from .schemas.trusted_successful_exec import (
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus,
    TrustedSuccessfulExecTerminal,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
)
from .storage.json_trusted_executable_handoff import (
    TrustedExecutableHandoffRecord,
    decode_trusted_executable_handoff_stream,
    encode_trusted_executable_handoff_stream,
)
from .storage.json_trusted_successful_exec import (
    TrustedSuccessfulExecRecord,
    decode_trusted_successful_exec_stream,
    encode_trusted_successful_exec_stream,
)


class TrustedExecutableSuccessJoinError(ValueError):
    """Raised when permission and successful-exec evidence cannot agree."""


@dataclass(frozen=True)
class TrustedExecutableAssociation:
    """Native argument record and digest identity from one validated exec join."""
    identity: TrustedExecutableIdentityObservation
    successful_exec: TrustedSuccessfulExecObservation


def derive_trusted_executable_bindings(
    *, run_id: str, process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    handoff_records: tuple[TrustedExecutableHandoffRecord, ...],
    successful_exec_records: tuple[TrustedSuccessfulExecRecord, ...],
    process_stream_payload: bytes | None = None,
) -> dict[int, str]:
    """Join qualified permission/success/lifecycle evidence for any workload.

    Materialize an input iterator once, then use the same validated lifecycle
    stream for the file-identity join and the exact process/task binding.
    """
    try:
        stream = validate_process_sensor_stream(process_records)
        observations = derive_trusted_executable_identities(
            run_id=run_id, process_records=stream, process_projection=process_projection,
            handoff_records=handoff_records, successful_exec_records=successful_exec_records,
            process_stream_payload=process_stream_payload,
        )
        if not observations:
            return {}
        return bind_trusted_executable_identities(
            run_id=run_id, process_records=stream, process_projection=process_projection,
            observations=observations,
            process_stream_payload=process_stream_payload,
        )
    except (TypeError, ValueError) as exc:
        raise TrustedExecutableSuccessJoinError(f"executable authority binding failed: {type(exc).__name__}: {exc}") from exc


def _lifecycle_key(
    event: ProcessLifecycleEvent,
) -> tuple[int, int, int, int, bytes]:
    assert isinstance(event.event, ExecEvent)
    return (
        event.common.tgid,
        event.event.pid,
        event.event.old_pid,
        event.common.cgroup_id,
        event.event.filename,
    )


def _success_key(
    event: TrustedSuccessfulExecObservation,
) -> tuple[int, int, int, int, bytes]:
    return (
        event.tgid,
        event.exec_pid,
        event.old_pid,
        event.cgroup_id,
        event.filename,
    )


def derive_trusted_executable_identities(
    *, run_id: str, process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    handoff_records: tuple[TrustedExecutableHandoffRecord, ...],
    successful_exec_records: tuple[TrustedSuccessfulExecRecord, ...],
    process_stream_payload: bytes | None = None,
) -> tuple[TrustedExecutableIdentityObservation, ...]:
    """Project identities from the same validated join used for native arguments."""
    return tuple(row.identity for row in derive_trusted_executable_associations(
        run_id=run_id, process_records=process_records, process_projection=process_projection,
        handoff_records=handoff_records, successful_exec_records=successful_exec_records,
        process_stream_payload=process_stream_payload))


def derive_trusted_executable_associations(
    *,
    run_id: str,
    process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    handoff_records: tuple[TrustedExecutableHandoffRecord, ...],
    successful_exec_records: tuple[TrustedSuccessfulExecRecord, ...],
    process_stream_payload: bytes | None = None,
) -> tuple[TrustedExecutableAssociation, ...]:
    """Promote digests only through complete successful-exec file identity."""

    if (
        not isinstance(run_id, str)
        or not run_id
        or not isinstance(process_projection, PilotTaskProcessProjection)
        or process_projection.run_id != run_id
        or not isinstance(handoff_records, tuple)
        or len(handoff_records) < 2
        or not isinstance(successful_exec_records, tuple)
        or len(successful_exec_records) < 2
    ):
        raise TrustedExecutableSuccessJoinError(
            "successful executable join request is invalid"
        )
    try:
        process_stream = validate_process_sensor_stream(process_records)
        handoff_records = decode_trusted_executable_handoff_stream(
            encode_trusted_executable_handoff_stream(handoff_records)
        )
        successful_exec_records = decode_trusted_successful_exec_stream(
            encode_trusted_successful_exec_stream(successful_exec_records)
        )
    except (TypeError, ValueError) as exc:
        raise TrustedExecutableSuccessJoinError(
            "successful executable source stream is invalid"
        ) from exc
    process_context = process_stream[0]
    handoff_context = handoff_records[0]
    handoff_terminal = handoff_records[-1]
    success_context = successful_exec_records[0]
    success_terminal = successful_exec_records[-1]
    process_terminal = process_stream[-1]
    try:
        namespace = _source_namespace(process_stream, process_projection, process_stream_payload)
    except ValueError as exc:
        raise TrustedExecutableSuccessJoinError("executable process source namespace is invalid: " + str(exc)) from exc
    events_by_sequence = {item.common.sequence: item for item in process_stream if isinstance(item, ProcessLifecycleEvent)}
    if (
        not isinstance(process_context, ProcessSensorContext)
        or not isinstance(handoff_context, TrustedExecutableHandoffContext)
        or not isinstance(handoff_terminal, TrustedExecutableHandoffTerminal)
        or not isinstance(success_context, TrustedSuccessfulExecContext)
        or not isinstance(success_terminal, TrustedSuccessfulExecTerminal)
        or not isinstance(process_terminal, ProcessSensorHealth)
        or process_terminal.status is not ProcessSensorStatus.STOPPED
        or handoff_terminal.status is not TrustedExecutableHandoffStatus.STOPPED
        or success_terminal.status is not TrustedSuccessfulExecStatus.STOPPED
        or handoff_context.run_id != run_id
        or success_context.run_id != run_id
        or handoff_context.source_host != process_context.node_name
        or success_context.source_host != process_context.node_name
        or handoff_context.boot_id != process_context.boot_id
        or success_context.boot_id != process_context.boot_id
        or handoff_context.target_cgroup_path
        != process_context.target_cgroup_path
        or success_context.target_cgroup_path
        != process_context.target_cgroup_path
        or success_context.target_cgroup_id
        != process_context.target_cgroup_id
        or handoff_context.scope_match != process_context.scope_match.value
        or success_context.scope_match != process_context.scope_match.value
    ):
        raise TrustedExecutableSuccessJoinError(
            "successful executable source contexts disagree"
        )
    lifecycle = [
        item
        for item in process_stream
        if isinstance(item, ProcessLifecycleEvent)
        and item.event_kind is ProcessEventKind.EXEC
        and isinstance(item.event, ExecEvent)
    ]
    successes = [
        item
        for item in successful_exec_records[1:-1]
        if isinstance(item, TrustedSuccessfulExecObservation)
    ]
    handles = [
        item
        for item in handoff_records[1:-1]
        if isinstance(item, TrustedExecutableHandleObservation)
    ]
    if (
        len(successes) != len(successful_exec_records) - 2
        or len(handles) != len(handoff_records) - 2
        or len(lifecycle) != len(successes)
    ):
        raise TrustedExecutableSuccessJoinError(
            "successful exec coverage is incomplete"
        )
    lifecycle_by_key: dict[
        tuple[int, int, int, int, bytes], list[ProcessLifecycleEvent]
    ] = defaultdict(list)
    success_by_key: dict[
        tuple[int, int, int, int, bytes], list[TrustedSuccessfulExecObservation]
    ] = defaultdict(list)
    for item in lifecycle:
        if item.event.filename_truncated:
            raise TrustedExecutableSuccessJoinError(
                "lifecycle exec filename is truncated"
            )
        lifecycle_by_key[_lifecycle_key(item)].append(item)
    for item in successes:
        if item.filename_truncated or not stat.S_ISREG(item.file_mode):
            raise TrustedExecutableSuccessJoinError(
                "successful exec identity is incomplete"
            )
        success_by_key[_success_key(item)].append(item)
    if set(lifecycle_by_key) != set(success_by_key) or any(
        len(lifecycle_by_key[key]) != len(success_by_key[key])
        for key in lifecycle_by_key
    ):
        raise TrustedExecutableSuccessJoinError(
            "successful exec and lifecycle multiplicities disagree"
        )
    matched: list[
        tuple[ProcessLifecycleEvent, TrustedSuccessfulExecObservation]
    ] = []
    for key in sorted(lifecycle_by_key):
        left = sorted(lifecycle_by_key[key], key=lambda item: item.common.sequence)
        right = sorted(success_by_key[key], key=lambda item: item.sequence)
        matched.extend(zip(left, right))
    projected = {
        item.source_sequence: item
        for item in process_projection.exec_observations
    }
    if len(projected) != len(process_projection.exec_observations):
        raise TrustedExecutableSuccessJoinError(
            "projected exec sequences are duplicated"
        )
    result: list[TrustedExecutableAssociation] = []
    consumed_handles: set[int] = set()
    previous_success_by_subject: dict[tuple[int, int], int] = {}
    for lifecycle_event, successful in sorted(
        matched, key=lambda item: item[0].common.sequence
    ):
        projection = projected.get(lifecycle_event.common.sequence)
        if (
            projection is None
            or projection.calling_task_pid != successful.old_pid
            or projection.resulting_pid != successful.exec_pid
            or projection.observed_filename != successful.filename
        ):
            raise TrustedExecutableSuccessJoinError(
                "successful exec and process projection disagree"
            )
        subject = (successful.tgid, successful.cgroup_id)
        lower_bound = previous_success_by_subject.get(subject, -1)
        candidates = [
            item
            for item in handles
            if item.event_sequence not in consumed_handles
            if item.caller_tgid == successful.tgid
            and item.caller_cgroup_id == successful.cgroup_id
            and item.device_major == successful.device_major
            and item.device_minor == successful.device_minor
            and item.inode == successful.inode
            and item.file_size == successful.file_size
            and item.ctime_ns == successful.ctime_ns
            and lower_bound < item.observed_boot_ns < successful.boot_ns
        ]
        if not candidates:
            raise TrustedExecutableSuccessJoinError(
                "successful exec has no exact permission handle"
            )
        if len(candidates) != 1:
            raise TrustedExecutableSuccessJoinError(
                "successful exec permission handles are ambiguous"
            )
        selected = candidates[0]
        consumed_handles.add(selected.event_sequence)
        previous_success_by_subject[subject] = successful.boot_ns
        try:
            start_ticks, fork_sequence = _process_birth(projection.process_vertex_id, process_context.boot_id, successful.exec_pid,
                                                       namespace, events_by_sequence, lifecycle_event.common.sequence)
        except ValueError as exc:
            raise TrustedExecutableSuccessJoinError(str(exc)) from exc
        if (
            start_ticks is not None
            and selected.caller_start_ticks != start_ticks
        ):
            raise TrustedExecutableSuccessJoinError(
                "permission handle process birth disagrees"
            )
        identity = TrustedExecutableIdentityObservation(
            run_id=run_id,
            source_host=process_context.node_name,
            boot_id=process_context.boot_id,
            sensor_instance_id=process_context.sensor_instance_id,
            source_sequence=lifecycle_event.common.sequence,
            exec_pid=successful.exec_pid,
            process_start_ticks=selected.caller_start_ticks,
            process_fork_sequence=fork_sequence,
            observed_filename=successful.filename,
            mount_namespace_inode=selected.mount_namespace_inode,
            mount_id=selected.mount_id,
            device_major=successful.device_major,
            device_minor=successful.device_minor,
            inode=successful.inode,
            inode_generation=selected.inode_generation,
            file_size=successful.file_size,
            ctime_ns=successful.ctime_ns,
            executable_sha256=selected.executable_sha256,
            trust_domain=handoff_context.trust_domain,
        )
        result.append(TrustedExecutableAssociation(identity, successful))
    if len(result) != len(lifecycle):
        raise TrustedExecutableSuccessJoinError(
            "successful executable result coverage disagrees"
        )
    return tuple(result)
