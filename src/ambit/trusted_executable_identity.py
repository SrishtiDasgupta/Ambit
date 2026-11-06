"""Fail-closed binding of trusted executable content to lifecycle exec events."""

from __future__ import annotations

from collections.abc import Iterable

from .pilot_task_process_projection import PilotTaskProcessProjection
from .schemas.process_sensor_records import (
    ExecEvent,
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
)


class TrustedExecutableIdentityBindingError(ValueError):
    """Raised when exact-file-handle evidence cannot bind one exec."""


def bind_trusted_executable_identities(
    *,
    run_id: str,
    process_records: Iterable[ProcessSensorRecord],
    process_projection: PilotTaskProcessProjection,
    observations: tuple[TrustedExecutableIdentityObservation, ...],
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
        process_identities = {
            *(
                (
                    f"linux-process:{observation.boot_id}:{observation.exec_pid}:"
                    f"start:{observation.process_start_ticks}",
                )
                if observation.process_start_ticks is not None
                else ()
            ),
            *(
                (
                    f"linux-process:{observation.boot_id}:{observation.exec_pid}:"
                    f"fork:{observation.process_fork_sequence}",
                )
                if observation.process_fork_sequence is not None
                else ()
            ),
        }
        if (
            event is None
            or projection is None
            or not isinstance(event.event, ExecEvent)
            or observation.run_id != run_id
            or observation.source_host != context.node_name
            or observation.boot_id != context.boot_id
            or observation.sensor_instance_id != context.sensor_instance_id
            or observation.exec_pid != projection.resulting_pid
            or projection.process_vertex_id not in process_identities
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
