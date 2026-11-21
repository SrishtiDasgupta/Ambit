"""Conservative normalization of clean network-service observations."""

from __future__ import annotations

from collections.abc import Iterable

from .identifiers import RawEvidenceReference, canonical_record_id
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.network_operation_records import (
    NETWORK_OPERATION_NORMALIZER_ID,
    NETWORK_OPERATION_NORMALIZER_VERSION,
    NETWORK_DISCONNECT_NORMALIZER_VERSION,
    NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION,
    NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION,
    NETWORK_OPERATION_SCHEMA_V02,
    CanonicalNetworkOperation,
    NetworkCanonicalOperationRecord,
    NetworkEndpointResource,
    NetworkNameResolutionOperationRecord,
    NetworkNameResource,
    NetworkOperationInitiator,
    NetworkResolvedAddressResource,
    NetworkSocketOperationRecord,
    derive_network_address_identity,
    derive_network_endpoint_identity,
    derive_network_name_identity,
    derive_network_socket_identity,
    derive_network_task_observed_identity,
    network_resolution_operation_identity_content,
    network_socket_operation_identity_content,
)
from .schemas.network_sensor_records import (
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NETWORK_SENSOR_SCHEMA_V04,
    NETWORK_SENSOR_SCHEMA_V06,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream


class NetworkOperationNormalizationError(ValueError):
    """Raised when raw network evidence cannot support canonical operations."""


_OPERATIONS = {
    NetworkOperation.BIND: CanonicalNetworkOperation.BIND,
    NetworkOperation.LISTEN: CanonicalNetworkOperation.LISTEN,
    NetworkOperation.CONNECT: CanonicalNetworkOperation.CONNECT,
    NetworkOperation.DISCONNECT: CanonicalNetworkOperation.DISCONNECT,
    NetworkOperation.ACCEPT: CanonicalNetworkOperation.ACCEPT,
    NetworkOperation.SEND: CanonicalNetworkOperation.SEND,
    NetworkOperation.RECEIVE: CanonicalNetworkOperation.RECEIVE,
    NetworkOperation.SHUTDOWN: CanonicalNetworkOperation.SHUTDOWN,
}


def _initiator(
    context: NetworkSensorContext,
    event: NetworkSocketEvent | NetworkNameResolutionEvent,
) -> NetworkOperationInitiator:
    common = event.common
    return NetworkOperationInitiator(
        context.boot_id, common.tgid, common.pid, common.cgroup_id,
        common.network_namespace_inode, common.uid, common.gid, common.comm,
        derive_network_task_observed_identity(
            boot_id=context.boot_id, tgid=common.tgid, tid=common.pid,
            cgroup_id=common.cgroup_id,
            network_namespace_inode=common.network_namespace_inode,
            uid=common.uid, gid=common.gid, comm=common.comm,
        ),
        f"linux-process-join:{context.boot_id}:{common.tgid}",
    )


def _endpoint(
    boot_id: str, namespace: int, value: NetworkSocketEndpoint | None
) -> NetworkEndpointResource | None:
    if value is None:
        return None
    path_boot_id = boot_id if value.unix_path_context is not None else None
    return NetworkEndpointResource(derive_network_endpoint_identity(namespace, value,
        path_boot_id=path_boot_id), namespace, value, path_boot_id)


def _socket_producer_version(event: NetworkSocketEvent) -> str:
    if event.schema_version == NETWORK_SENSOR_SCHEMA_V04:
        return NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION
    if event.schema_version == NETWORK_SENSOR_SCHEMA_V06:
        return NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION
    return NETWORK_DISCONNECT_NORMALIZER_VERSION if event.operation is NetworkOperation.DISCONNECT else NETWORK_OPERATION_NORMALIZER_VERSION


def _envelope(
    *, run_id: str, record_id: str, evidence: tuple[RawEvidenceReference, ...],
    context: NetworkSensorContext,
    event: NetworkSocketEvent | NetworkNameResolutionEvent,
) -> CanonicalRecordEnvelope:
    return CanonicalRecordEnvelope(
        NETWORK_OPERATION_SCHEMA_V02, RecordType.OPERATION, record_id, run_id,
        NETWORK_OPERATION_NORMALIZER_ID, (_socket_producer_version(event)
            if isinstance(event, NetworkSocketEvent) else NETWORK_OPERATION_NORMALIZER_VERSION),
        evidence, observed_monotonic_time_ns=event.common.boot_ns,
        source_host=context.node_name, source_sequence=event.common.sequence,
    )


def _socket(
    *, run_id: str, artifact_id: str, context: NetworkSensorContext,
    event: NetworkSocketEvent,
) -> NetworkSocketOperationRecord:
    evidence = (RawEvidenceReference(
        artifact_id, f"event-sequence:{event.common.sequence}"
    ),)
    initiator = _initiator(context, event)
    operation = _OPERATIONS[event.operation]
    namespace = event.common.network_namespace_inode
    local = _endpoint(context.boot_id, namespace, event.local_endpoint)
    remote = _endpoint(context.boot_id, namespace, event.remote_endpoint)
    socket_identity = derive_network_socket_identity(
        context.boot_id, namespace, event.socket_cookie
    )
    content = network_socket_operation_identity_content(
        initiator=initiator, operation=operation, socket_fd=event.socket_fd,
        socket_cookie=event.socket_cookie, socket_identity=socket_identity,
        local_endpoint=local, remote_endpoint=remote, outcome=event.outcome,
        native_errno=event.errno, bytes_transferred=event.bytes_transferred, transport=event.transport,
        source_observation=event.source, boot_ns=event.common.boot_ns,
        source_host=context.node_name, source_sequence=event.common.sequence,
    )
    record_id = canonical_record_id(
        schema_version=NETWORK_OPERATION_SCHEMA_V02,
        producer_version=_socket_producer_version(event),
        content=content, evidence=evidence,
    )
    return NetworkSocketOperationRecord(
        _envelope(run_id=run_id, record_id=record_id, evidence=evidence,
                  context=context, event=event),
        initiator, operation, event.socket_fd, event.socket_cookie,
        socket_identity, local, remote, event.outcome, event.errno,
        event.bytes_transferred, event.source, transport=event.transport,
    )


def _resolution(
    *, run_id: str, artifact_id: str, context: NetworkSensorContext,
    event: NetworkNameResolutionEvent,
) -> NetworkNameResolutionOperationRecord:
    evidence = (RawEvidenceReference(
        artifact_id, f"event-sequence:{event.common.sequence}"
    ),)
    initiator = _initiator(context, event)
    query = NetworkNameResource(
        derive_network_name_identity(event.query_name), event.query_name
    )
    answers = tuple(
        NetworkResolvedAddressResource(derive_network_address_identity(item), item)
        for item in event.answers
    )
    content = network_resolution_operation_identity_content(
        initiator=initiator, query=query, outcome=event.outcome,
        resolver_code=event.resolver_code, answers=answers,
        query_truncated=event.query_truncated,
        answers_truncated=event.answers_truncated,
        source_observation=event.source, boot_ns=event.common.boot_ns,
        source_host=context.node_name, source_sequence=event.common.sequence,
    )
    record_id = canonical_record_id(
        schema_version=NETWORK_OPERATION_SCHEMA_V02,
        producer_version=NETWORK_OPERATION_NORMALIZER_VERSION,
        content=content, evidence=evidence,
    )
    return NetworkNameResolutionOperationRecord(
        _envelope(run_id=run_id, record_id=record_id, evidence=evidence,
                  context=context, event=event),
        initiator, CanonicalNetworkOperation.RESOLVE, query, event.outcome,
        event.resolver_code, answers, event.query_truncated,
        event.answers_truncated, event.source,
    )


def normalize_network_event(
    *,
    run_id: str,
    artifact_id: str,
    context: NetworkSensorContext,
    event: NetworkSocketEvent | NetworkNameResolutionEvent,
) -> NetworkCanonicalOperationRecord:
    """Project one retained observation without making a coverage claim."""
    if isinstance(event, NetworkSocketEvent):
        return _socket(run_id=run_id, artifact_id=artifact_id, context=context, event=event)
    if isinstance(event, NetworkNameResolutionEvent):
        return _resolution(run_id=run_id, artifact_id=artifact_id, context=context, event=event)
    raise NetworkOperationNormalizationError("expected a network operation event")


def normalize_network_operations(
    *, run_id: str, artifact_id: str, records: Iterable[NetworkSensorRecord],
) -> tuple[NetworkCanonicalOperationRecord, ...]:
    """Normalize every event in a clean stream without strengthening identity."""

    if not isinstance(run_id, str) or not run_id.strip():
        raise NetworkOperationNormalizationError("run_id must be non-empty")
    if not isinstance(artifact_id, str) or not artifact_id.strip():
        raise NetworkOperationNormalizationError("artifact_id must be non-empty")
    try:
        stream = validate_network_sensor_stream(records, require_terminal=True)
    except ValueError as exc:
        raise NetworkOperationNormalizationError("network stream is invalid") from exc
    context = stream[0]
    terminal = stream[-1]
    assert isinstance(context, NetworkSensorContext)
    if (
        not isinstance(terminal, NetworkSensorHealth)
        or terminal.status is not NetworkSensorStatus.STOPPED
    ):
        raise NetworkOperationNormalizationError(
            "normalization requires clean stopped health"
        )
    result: list[NetworkCanonicalOperationRecord] = []
    for record in stream:
        if isinstance(record, (NetworkSocketEvent, NetworkNameResolutionEvent)):
            result.append(normalize_network_event(
                run_id=run_id, artifact_id=artifact_id,
                context=context, event=record,
            ))
    if len(result) != terminal.events_written:
        raise NetworkOperationNormalizationError(
            "normalized count disagrees with terminal health"
        )
    return tuple(result)
