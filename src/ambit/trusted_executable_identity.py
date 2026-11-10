"""Fail-closed binding of trusted executable content to lifecycle exec events."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from .pilot_task_process_projection import PilotTaskProcessProjection, HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01
from .schemas.process_sensor_records import (
    ExecEvent,
    ForkEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
)
from .schemas.trusted_executable_identity import (
    TrustedExecutableIdentityObservation,
)
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    validate_process_sensor_stream,
    decode_process_sensor_stream,
)


class TrustedExecutableIdentityBindingError(ValueError):
    """Raised when exact-file-handle evidence cannot bind one exec."""


def _source_namespace(stream: tuple[ProcessSensorRecord, ...], projection: PilotTaskProcessProjection,
                      payload: bytes | None) -> str | None:
    host = projection.schema_version == HOST_TASK_PROCESS_PROJECTION_SCHEMA_V01
    if host and not isinstance(payload, bytes):
        raise TrustedExecutableIdentityBindingError("host executable binding requires exact process source bytes")
    if payload is not None and (not isinstance(payload, bytes) or decode_process_sensor_stream(payload) != stream):
        raise TrustedExecutableIdentityBindingError("executable process source bytes disagree with decoded records")
    return hashlib.sha256(payload).hexdigest() if host else None


def _process_birth(value: str, boot_id: str, pid: int, namespace: str | None,
                   events: dict[int, ProcessLifecycleEvent], execution_sequence: int) -> tuple[int | None, int | None]:
    prefix = f"linux-process:{boot_id}:{pid}:"
    if not value.startswith(prefix):
        raise TrustedExecutableIdentityBindingError("projected executable process source identity disagrees")
    suffix = value[len(prefix):]
    if suffix.startswith("start:"):
        kind, number = "start", suffix[len("start:"):]
    else:
        birth_prefix = "fork:" if namespace is None else f"birth-source:{namespace}:fork:"
        if not suffix.startswith(birth_prefix):
            raise TrustedExecutableIdentityBindingError("projected executable birth source namespace disagrees")
        kind, number = "fork", suffix[len(birth_prefix):]
    try:
        parsed = int(number)
    except ValueError as exc:
        raise TrustedExecutableIdentityBindingError("projected executable process birth is invalid") from exc
    if parsed < 1 or str(parsed) != number:
        raise TrustedExecutableIdentityBindingError("projected executable process birth is noncanonical")
    if kind == "fork" and namespace is not None:
        birth = events.get(parsed)
        if (birth is None or birth.event_kind is not ProcessEventKind.FORK or not isinstance(birth.event, ForkEvent)
                or birth.event.child_pid != pid or birth.common.sequence >= execution_sequence):
            raise TrustedExecutableIdentityBindingError("projected executable birth source lacks the exact prior fork")
    return (parsed, None) if kind == "start" else (None, parsed)


def bind_trusted_executable_identities(
    *,
    run_id: str,
    process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    observations: tuple[TrustedExecutableIdentityObservation, ...],
    process_stream_payload: bytes | None = None,
) -> dict[int, str]:
    """Return exec-sequence digests only after exact multi-source agreement."""

    if (
        not isinstance(run_id, str)
        or not run_id
        or not isinstance(process_projection, PilotTaskProcessProjection)
        or process_projection.run_id != run_id
        or not isinstance(observations, tuple)
        or not observations
        or any(
            not isinstance(item, TrustedExecutableIdentityObservation)
            for item in observations
        )
    ):
        raise TrustedExecutableIdentityBindingError(
            "trusted executable binding request is invalid"
        )
    try:
        stream = validate_process_sensor_stream(process_records)
    except (TypeError, ValueError) as exc:
        raise TrustedExecutableIdentityBindingError(
            "process stream is invalid"
        ) from exc
    context = stream[0]
    assert isinstance(context, ProcessSensorContext)
    namespace = _source_namespace(stream, process_projection, process_stream_payload)
    lifecycle = {item.common.sequence: item for item in stream if isinstance(item, ProcessLifecycleEvent)}
    events = {
        item.common.sequence: item
        for item in stream
        if isinstance(item, ProcessLifecycleEvent)
        and item.event_kind is ProcessEventKind.EXEC
        and isinstance(item.event, ExecEvent)
    }
    projected = {
        item.source_sequence: item
        for item in process_projection.exec_observations
    }
    if len(projected) != len(process_projection.exec_observations):
        raise TrustedExecutableIdentityBindingError(
            "process projection exec sequences are duplicated"
        )
    result: dict[int, str] = {}
    for observation in observations:
        event = events.get(observation.source_sequence)
        projection = projected.get(observation.source_sequence)
        birth_matches = False
        if projection is not None:
            try:
                start, fork = _process_birth(projection.process_vertex_id, context.boot_id, observation.exec_pid,
                                             namespace, lifecycle, observation.source_sequence)
                birth_matches = ((start is not None and start == observation.process_start_ticks)
                                 or (fork is not None and fork == observation.process_fork_sequence))
            except TrustedExecutableIdentityBindingError as exc:
                raise TrustedExecutableIdentityBindingError("trusted executable observation disagrees: " + str(exc)) from exc
        if (
            event is None
            or projection is None
            or not isinstance(event.event, ExecEvent)
            or observation.run_id != run_id
            or observation.source_host != context.node_name
            or observation.boot_id != context.boot_id
            or observation.sensor_instance_id != context.sensor_instance_id
            or observation.exec_pid != projection.resulting_pid
            or not birth_matches
            or observation.observed_filename != event.event.filename
            or event.event.filename_truncated
        ):
            raise TrustedExecutableIdentityBindingError(
                "trusted executable observation disagrees"
            )
        if observation.source_sequence in result:
            raise TrustedExecutableIdentityBindingError(
                "trusted executable exec sequence is duplicated"
            )
        result[observation.source_sequence] = observation.executable_sha256
    return result
