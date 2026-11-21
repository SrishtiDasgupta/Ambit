"""Canonical v0.2 operations derived from network-service observations."""

from __future__ import annotations

import base64
import enum
import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass
from typing import Union

from .canonical_records import CanonicalRecordEnvelope, RecordType
from .network_sensor_records import (
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSocketEndpoint,
    NetworkAddressFamily,
    NetworkUnixAddressType,
    NetworkTransport,
    is_tcp_listener_binding,
)
from .operation_records import CorrelationStatus


NETWORK_OPERATION_SCHEMA_V02 = "ambit.operation/v0.2"
NETWORK_OPERATION_NORMALIZER_ID = "network-service-normalizer"
NETWORK_OPERATION_NORMALIZER_VERSION = "0.1"
NETWORK_DISCONNECT_NORMALIZER_VERSION = "0.2"
NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION = "0.3"
NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION = "0.4"
_PROCESS_JOIN_KEY = re.compile(r"^linux-process-join:[0-9a-f-]{36}:[1-9][0-9]*$")
_TASK_ID = re.compile(r"^linux-task-observation-sha256:[0-9a-f]{64}$")
_SOCKET_ID = re.compile(r"^linux-socket-sha256:[0-9a-f]{64}$")
_ENDPOINT_ID = re.compile(r"^network-endpoint-sha256:[0-9a-f]{64}$")
_NAME_ID = re.compile(r"^network-name-sha256:[0-9a-f]{64}$")
_ADDRESS_ID = re.compile(r"^network-address-sha256:[0-9a-f]{64}$")


class NetworkOperationRecordValidationError(ValueError):
    """Raised when a normalized network operation is inconsistent."""


class CanonicalNetworkOperation(str, enum.Enum):
    BIND = "network.bind"
    LISTEN = "network.listen"
    CONNECT = "network.connect"
    DISCONNECT = "network.disconnect"
    ACCEPT = "network.accept"
    SEND = "network.send"
    RECEIVE = "network.receive"
    SHUTDOWN = "network.shutdown"
    RESOLVE = "network.resolve"


class NetworkInitiatorStrength(str, enum.Enum):
    TRACE_LOCAL_TASK = "trace-local-task"


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise NetworkOperationRecordValidationError(f"{field} must be positive")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise NetworkOperationRecordValidationError(f"{field} must be non-negative")


def _binary(value: bytes) -> dict[str, str]:
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _identity(prefix: str, value: object) -> str:
    payload = json.dumps(
        value, allow_nan=False, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"{prefix}-sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True)
class NetworkOperationInitiator:
    boot_id: str
    tgid: int
    tid: int
    cgroup_id: int
    network_namespace_inode: int
    uid: int
    gid: int
    comm: bytes
    observed_identity: str
    process_join_key: str
    strength: NetworkInitiatorStrength = NetworkInitiatorStrength.TRACE_LOCAL_TASK

    def __post_init__(self) -> None:
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise NetworkOperationRecordValidationError(
                "boot_id must be a canonical UUID"
            ) from exc
        if str(parsed) != self.boot_id:
            raise NetworkOperationRecordValidationError(
                "boot_id must be a canonical UUID"
            )
        for field in ("tgid", "tid", "cgroup_id", "network_namespace_inode"):
            _positive(getattr(self, field), field)
        for field in ("uid", "gid"):
            _nonnegative(getattr(self, field), field)
        if not isinstance(self.comm, bytes) or not self.comm or len(self.comm) > 16:
            raise NetworkOperationRecordValidationError("comm is invalid")
        if not isinstance(self.observed_identity, str) or _TASK_ID.fullmatch(
            self.observed_identity
        ) is None:
            raise NetworkOperationRecordValidationError("observed identity is invalid")
        if not isinstance(self.process_join_key, str) or _PROCESS_JOIN_KEY.fullmatch(
            self.process_join_key
        ) is None or self.process_join_key != (
            f"linux-process-join:{self.boot_id}:{self.tgid}"
        ):
            raise NetworkOperationRecordValidationError("process join key is invalid")
        if self.strength is not NetworkInitiatorStrength.TRACE_LOCAL_TASK:
            raise NetworkOperationRecordValidationError("initiator strength is invalid")
        expected = derive_network_task_observed_identity(
            boot_id=self.boot_id, tgid=self.tgid, tid=self.tid,
            cgroup_id=self.cgroup_id,
            network_namespace_inode=self.network_namespace_inode,
            uid=self.uid, gid=self.gid, comm=self.comm,
        )
        if self.observed_identity != expected:
            raise NetworkOperationRecordValidationError(
                "initiator identity disagrees with observed fields"
            )


@dataclass(frozen=True)
class NetworkEndpointResource:
    observed_identity: str
    network_namespace_inode: int
    endpoint: NetworkSocketEndpoint
    path_boot_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.observed_identity, str) or _ENDPOINT_ID.fullmatch(
            self.observed_identity
        ) is None:
            raise NetworkOperationRecordValidationError("endpoint identity is invalid")
        _positive(self.network_namespace_inode, "network_namespace_inode")
        if not isinstance(self.endpoint, NetworkSocketEndpoint):
            raise NetworkOperationRecordValidationError("endpoint is invalid")
        if self.observed_identity != derive_network_endpoint_identity(
            self.network_namespace_inode, self.endpoint, path_boot_id=self.path_boot_id
        ):
            raise NetworkOperationRecordValidationError(
                "endpoint identity disagrees with observed fields"
            )


@dataclass(frozen=True)
class NetworkNameResource:
    observed_identity: str
    name: bytes

    def __post_init__(self) -> None:
        if (
            not isinstance(self.name, bytes) or not self.name
            or len(self.name) > 253 or b"\0" in self.name
        ):
            raise NetworkOperationRecordValidationError("network name is invalid")
        if not isinstance(self.observed_identity, str) or _NAME_ID.fullmatch(
            self.observed_identity
        ) is None or self.observed_identity != derive_network_name_identity(self.name):
            raise NetworkOperationRecordValidationError("network name identity is invalid")


@dataclass(frozen=True)
class NetworkResolvedAddressResource:
    observed_identity: str
    address: NetworkResolvedAddress

    def __post_init__(self) -> None:
        if not isinstance(self.address, NetworkResolvedAddress):
            raise NetworkOperationRecordValidationError("resolved address is invalid")
        if not isinstance(self.observed_identity, str) or _ADDRESS_ID.fullmatch(
            self.observed_identity
        ) is None or self.observed_identity != derive_network_address_identity(
            self.address
        ):
            raise NetworkOperationRecordValidationError(
                "resolved address identity is invalid"
            )


def _envelope(value: CanonicalRecordEnvelope, *, disconnect: bool = False, peerless_failure: bool = False,
              listener_shutdown: bool = False) -> None:
    if not isinstance(value, CanonicalRecordEnvelope):
        raise NetworkOperationRecordValidationError("envelope is invalid")
    if (
        value.record_type is not RecordType.OPERATION
        or value.schema_version != NETWORK_OPERATION_SCHEMA_V02
        or value.producer_id != NETWORK_OPERATION_NORMALIZER_ID
        or value.producer_version != (NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION if listener_shutdown
            else NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION if peerless_failure
            else NETWORK_DISCONNECT_NORMALIZER_VERSION if disconnect else NETWORK_OPERATION_NORMALIZER_VERSION)
        or value.observed_wall_time_utc is not None
        or value.clock_uncertainty_ns is not None
        or value.cause_record_ids
        or len(value.raw_evidence_references) != 1
        or value.observed_monotonic_time_ns is None
        or value.source_sequence is None
        or value.source_host is None
    ):
        raise NetworkOperationRecordValidationError("envelope provenance is invalid")
    _nonnegative(value.observed_monotonic_time_ns, "observed_monotonic_time_ns")
    _positive(value.source_sequence, "source_sequence")
    if value.raw_evidence_references[0].record_locator != (
        f"event-sequence:{value.source_sequence}"
    ):
        raise NetworkOperationRecordValidationError(
            "evidence locator disagrees with source sequence"
        )


@dataclass(frozen=True)
class NetworkSocketOperationRecord:
    envelope: CanonicalRecordEnvelope
    initiator: NetworkOperationInitiator
    operation: CanonicalNetworkOperation
    socket_fd: int
    socket_cookie: int
    socket_identity: str
    local_endpoint: NetworkEndpointResource | None
    remote_endpoint: NetworkEndpointResource | None
    outcome: NetworkOperationOutcome
    native_errno: int
    bytes_transferred: int | None
    source_observation: str
    correlation_status: CorrelationStatus = CorrelationStatus.SINGLE_SOURCE
    transport: NetworkTransport | None = None

    def __post_init__(self) -> None:
        listener_shutdown = (self.operation is CanonicalNetworkOperation.SHUTDOWN and self.remote_endpoint is None
                             and self.transport is NetworkTransport.TCP and self.native_errno == 0)
        peerless_failure=(self.operation in (CanonicalNetworkOperation.SEND,CanonicalNetworkOperation.SHUTDOWN)
                          and self.remote_endpoint is None and self.transport is not None and not listener_shutdown)
        _envelope(self.envelope, disconnect=self.operation is CanonicalNetworkOperation.DISCONNECT,
                  peerless_failure=peerless_failure, listener_shutdown=listener_shutdown)
        if peerless_failure and (self.native_errno == 0 or self.outcome not in (NetworkOperationOutcome.FAILED,NetworkOperationOutcome.DENIED)):
            raise NetworkOperationRecordValidationError('peerless socket operation must retain failure')
        if self.operation is CanonicalNetworkOperation.DISCONNECT or peerless_failure or listener_shutdown:
            if not isinstance(self.transport, NetworkTransport) or self.remote_endpoint is not None:
                raise NetworkOperationRecordValidationError('extended socket operation requires explicit transport and no peer')
        elif self.transport is not None:
            raise NetworkOperationRecordValidationError('legacy transport is endpoint-derived')
        if not isinstance(self.initiator, NetworkOperationInitiator):
            raise NetworkOperationRecordValidationError("initiator is invalid")
        socket_operations = set(CanonicalNetworkOperation) - {
            CanonicalNetworkOperation.RESOLVE
        }
        if self.operation not in socket_operations:
            raise NetworkOperationRecordValidationError("socket operation is invalid")
        _nonnegative(self.socket_fd, "socket_fd")
        _positive(self.socket_cookie, "socket_cookie")
        if not isinstance(self.socket_identity, str) or _SOCKET_ID.fullmatch(
            self.socket_identity
        ) is None or self.socket_identity != derive_network_socket_identity(
            self.initiator.boot_id,
            self.initiator.network_namespace_inode,
            self.socket_cookie,
        ):
            raise NetworkOperationRecordValidationError("socket identity is invalid")
        for value in (self.local_endpoint, self.remote_endpoint):
            if value is not None and not isinstance(value, NetworkEndpointResource):
                raise NetworkOperationRecordValidationError("endpoint resource is invalid")
            if value is not None and self.transport is not None and value.endpoint.transport is not self.transport:
                raise NetworkOperationRecordValidationError('endpoint transport disagrees')
            if value is not None and value.path_boot_id is not None and value.path_boot_id != self.initiator.boot_id:
                raise NetworkOperationRecordValidationError('Unix pathname witness boot disagrees with initiator')
        if self.local_endpoint is not None and self.local_endpoint.path_boot_id is not None:
            raise NetworkOperationRecordValidationError('Unix pathname witness is for the connected peer')
        if self.remote_endpoint is not None and self.remote_endpoint.path_boot_id is not None:
            witness = self.remote_endpoint.endpoint.unix_path_context
            if (self.operation not in (CanonicalNetworkOperation.CONNECT, CanonicalNetworkOperation.SEND,
                                      CanonicalNetworkOperation.RECEIVE)
                    or witness.lookup_boot_ns > self.envelope.observed_monotonic_time_ns
                    or (self.operation is CanonicalNetworkOperation.CONNECT and self.native_errno != 0)):
                raise NetworkOperationRecordValidationError('Unix pathname witness disagrees with operation')
        if listener_shutdown and (self.local_endpoint is None or not is_tcp_listener_binding(self.local_endpoint.endpoint)):
            raise NetworkOperationRecordValidationError('listener shutdown requires a local TCP binding')
        if self.local_endpoint is not None and self.remote_endpoint is not None:
            if (
                self.local_endpoint.endpoint.family
                is not self.remote_endpoint.endpoint.family
                or self.local_endpoint.endpoint.transport
                is not self.remote_endpoint.endpoint.transport
            ):
                raise NetworkOperationRecordValidationError(
                    "local and remote endpoint protocols disagree"
                )
        if self.operation in (
            CanonicalNetworkOperation.BIND, CanonicalNetworkOperation.LISTEN
        ):
            if self.local_endpoint is None or self.remote_endpoint is not None:
                raise NetworkOperationRecordValidationError(
                    "bind/listen requires only a local endpoint"
                )
        elif (
            self.operation not in (CanonicalNetworkOperation.RECEIVE, CanonicalNetworkOperation.DISCONNECT)
            and self.remote_endpoint is None and not peerless_failure and not listener_shutdown
        ):
            raise NetworkOperationRecordValidationError(
                "socket operation requires a remote endpoint"
            )
        if not isinstance(self.outcome, NetworkOperationOutcome):
            raise NetworkOperationRecordValidationError("outcome is invalid")
        _nonnegative(self.native_errno, "native_errno")
        if (self.outcome is NetworkOperationOutcome.SUCCEEDED) != (
            self.native_errno == 0
        ):
            raise NetworkOperationRecordValidationError(
                "outcome and native errno disagree"
            )
        if (
            self.outcome is NetworkOperationOutcome.DENIED
            and self.native_errno not in (1, 13)
        ):
            raise NetworkOperationRecordValidationError(
                "denied socket operation requires a permission errno"
            )
        transfer = self.operation in (
            CanonicalNetworkOperation.SEND, CanonicalNetworkOperation.RECEIVE
        )
        if transfer and self.outcome is NetworkOperationOutcome.SUCCEEDED:
            _nonnegative(self.bytes_transferred, "bytes_transferred")
        elif self.bytes_transferred is not None:
            raise NetworkOperationRecordValidationError("byte count is not applicable")
        if not isinstance(self.source_observation, str) or not self.source_observation:
            raise NetworkOperationRecordValidationError("source observation is invalid")
        if self.correlation_status is not CorrelationStatus.SINGLE_SOURCE:
            raise NetworkOperationRecordValidationError(
                "network v0.1 normalization is single-source"
            )


@dataclass(frozen=True)
class NetworkNameResolutionOperationRecord:
    envelope: CanonicalRecordEnvelope
    initiator: NetworkOperationInitiator
    operation: CanonicalNetworkOperation
    query: NetworkNameResource
    outcome: NetworkOperationOutcome
    resolver_code: int
    answers: tuple[NetworkResolvedAddressResource, ...]
    query_truncated: bool
    answers_truncated: bool
    source_observation: str
    correlation_status: CorrelationStatus = CorrelationStatus.SINGLE_SOURCE

    def __post_init__(self) -> None:
        _envelope(self.envelope)
        if not isinstance(self.initiator, NetworkOperationInitiator):
            raise NetworkOperationRecordValidationError("initiator is invalid")
        if self.operation is not CanonicalNetworkOperation.RESOLVE:
            raise NetworkOperationRecordValidationError("resolution operation is invalid")
        if not isinstance(self.query, NetworkNameResource):
            raise NetworkOperationRecordValidationError("query resource is invalid")
        if not isinstance(self.outcome, NetworkOperationOutcome):
            raise NetworkOperationRecordValidationError("outcome is invalid")
        _nonnegative(self.resolver_code, "resolver_code")
        if (self.outcome is NetworkOperationOutcome.SUCCEEDED) != (
            self.resolver_code == 0
        ):
            raise NetworkOperationRecordValidationError(
                "outcome and resolver code disagree"
            )
        if not isinstance(self.answers, tuple) or any(
            not isinstance(item, NetworkResolvedAddressResource)
            for item in self.answers
        ):
            raise NetworkOperationRecordValidationError("answers are invalid")
        if self.outcome is not NetworkOperationOutcome.SUCCEEDED and self.answers:
            raise NetworkOperationRecordValidationError(
                "failed resolution cannot contain answers"
            )
        if len({item.observed_identity for item in self.answers}) != len(self.answers):
            raise NetworkOperationRecordValidationError("answers are duplicated")
        if not isinstance(self.query_truncated, bool) or not isinstance(
            self.answers_truncated, bool
        ):
            raise NetworkOperationRecordValidationError("truncation state is invalid")
        if not isinstance(self.source_observation, str) or not self.source_observation:
            raise NetworkOperationRecordValidationError("source observation is invalid")
        if self.correlation_status is not CorrelationStatus.SINGLE_SOURCE:
            raise NetworkOperationRecordValidationError(
                "network v0.1 normalization is single-source"
            )


NetworkCanonicalOperationRecord = Union[
    NetworkSocketOperationRecord, NetworkNameResolutionOperationRecord
]


def derive_network_task_observed_identity(
    *, boot_id: str, tgid: int, tid: int, cgroup_id: int,
    network_namespace_inode: int, uid: int, gid: int, comm: bytes,
) -> str:
    return _identity(
        "linux-task-observation",
        {"boot_id": boot_id, "tgid": tgid, "tid": tid, "cgroup_id": cgroup_id,
         "network_namespace_inode": network_namespace_inode, "uid": uid,
         "gid": gid, "comm": _binary(comm)},
    )


def derive_network_socket_identity(
    boot_id: str, network_namespace_inode: int, socket_cookie: int
) -> str:
    return _identity(
        "linux-socket",
        {"boot_id": boot_id, "network_namespace_inode": network_namespace_inode,
         "socket_cookie": socket_cookie},
    )


def _endpoint_data(endpoint: NetworkSocketEndpoint) -> dict[str, object]:
    value = {
        "family": endpoint.family.value,
        "transport": endpoint.transport.value,
        "address": _binary(endpoint.address),
        "port": endpoint.port,
        "unix_address_type": (
            endpoint.unix_address_type.value
            if endpoint.unix_address_type is not None else None
        ),
        "truncated": endpoint.truncated,
    }
    if endpoint.unix_path_context is not None:
        value["unix_path_context"] = asdict(endpoint.unix_path_context)
    return value


def derive_network_endpoint_identity(
    network_namespace_inode: int, endpoint: NetworkSocketEndpoint, *,
    path_boot_id: str | None = None,
) -> str:
    witness = endpoint.unix_path_context
    if witness is not None:
        try:
            if str(uuid.UUID(path_boot_id)) != path_boot_id:
                raise ValueError
        except (TypeError, ValueError, AttributeError) as error:
            raise NetworkOperationRecordValidationError('pathname identity requires a canonical boot ID') from error
        return _identity("network-endpoint", {
            "socket_path_boot_id": path_boot_id,
            "mount_namespace_inode": witness.mount_namespace_inode,
            "mount_id": witness.socket_mount_id,
            "device": witness.socket_device,
            "inode": witness.socket_inode,
        })
    if path_boot_id is not None:
        raise NetworkOperationRecordValidationError('pathname boot ID has no socket object witness')
    if (endpoint.family is NetworkAddressFamily.UNIX
            and endpoint.unix_address_type is NetworkUnixAddressType.PATHNAME
            and not endpoint.address.startswith(b'/')):
        raise NetworkOperationRecordValidationError(
            'relative Unix endpoint requires path context before canonical identity')
    return _identity(
        "network-endpoint",
        {"network_namespace_inode": network_namespace_inode,
         "endpoint": _endpoint_data(endpoint)},
    )


def derive_network_name_identity(name: bytes) -> str:
    return _identity("network-name", {"name": _binary(name)})


def derive_network_address_identity(address: NetworkResolvedAddress) -> str:
    return _identity(
        "network-address",
        {"family": address.family.value, "address": _binary(address.address)},
    )


def _initiator_data(value: NetworkOperationInitiator) -> dict[str, object]:
    return {
        "boot_id": value.boot_id, "tgid": value.tgid, "tid": value.tid,
        "cgroup_id": value.cgroup_id,
        "network_namespace_inode": value.network_namespace_inode,
        "uid": value.uid, "gid": value.gid, "comm": _binary(value.comm),
        "observed_identity": value.observed_identity,
        "process_join_key": value.process_join_key, "strength": value.strength.value,
    }


def _endpoint_resource_data(
    value: NetworkEndpointResource | None,
) -> dict[str, object] | None:
    if value is None:
        return None
    fields = {
        "observed_identity": value.observed_identity,
        "network_namespace_inode": value.network_namespace_inode,
        "endpoint": _endpoint_data(value.endpoint),
    }
    if value.path_boot_id is not None:
        fields["path_boot_id"] = value.path_boot_id
    return fields


def network_socket_operation_identity_content(
    *, initiator: NetworkOperationInitiator, operation: CanonicalNetworkOperation,
    socket_fd: int, socket_cookie: int, socket_identity: str,
    local_endpoint: NetworkEndpointResource | None,
    remote_endpoint: NetworkEndpointResource | None,
    outcome: NetworkOperationOutcome, native_errno: int,
    bytes_transferred: int | None, source_observation: str,
    boot_ns: int, source_host: str, source_sequence: int,
    transport: NetworkTransport | None = None,
) -> dict[str, object]:
    result = {
        "initiator": _initiator_data(initiator), "operation": operation.value,
        "socket_fd": socket_fd, "socket_cookie": socket_cookie,
        "socket_identity": socket_identity,
        "local_endpoint": _endpoint_resource_data(local_endpoint),
        "remote_endpoint": _endpoint_resource_data(remote_endpoint),
        "outcome": outcome.value, "native_errno": native_errno,
        "bytes_transferred": bytes_transferred,
        "source_observation": source_observation,
        "observed_monotonic_time_ns": boot_ns, "source_host": source_host,
        "source_sequence": source_sequence,
    }
    if transport is not None:
        result['transport'] = transport.value
    return result


def network_resolution_operation_identity_content(
    *, initiator: NetworkOperationInitiator, query: NetworkNameResource,
    outcome: NetworkOperationOutcome, resolver_code: int,
    answers: tuple[NetworkResolvedAddressResource, ...],
    query_truncated: bool, answers_truncated: bool, source_observation: str,
    boot_ns: int, source_host: str, source_sequence: int,
) -> dict[str, object]:
    return {
        "initiator": _initiator_data(initiator),
        "operation": CanonicalNetworkOperation.RESOLVE.value,
        "query": {"observed_identity": query.observed_identity,
                  "name": _binary(query.name)},
        "outcome": outcome.value, "resolver_code": resolver_code,
        "answers": [
            {"observed_identity": item.observed_identity,
             "family": item.address.family.value,
             "address": _binary(item.address.address)} for item in answers
        ],
        "query_truncated": query_truncated,
        "answers_truncated": answers_truncated,
        "source_observation": source_observation,
        "observed_monotonic_time_ns": boot_ns, "source_host": source_host,
        "source_sequence": source_sequence,
    }


def network_operation_identity_content(
    record: NetworkCanonicalOperationRecord,
) -> dict[str, object]:
    """Return the semantic payload committed by a canonical record identity."""

    common: dict[str, object] = {
        "boot_ns": record.envelope.observed_monotonic_time_ns,
        "source_host": record.envelope.source_host,
        "source_sequence": record.envelope.source_sequence,
    }
    if isinstance(record, NetworkSocketOperationRecord):
        return network_socket_operation_identity_content(
            initiator=record.initiator, operation=record.operation,
            socket_fd=record.socket_fd, socket_cookie=record.socket_cookie, transport=record.transport,
            socket_identity=record.socket_identity,
            local_endpoint=record.local_endpoint, remote_endpoint=record.remote_endpoint,
            outcome=record.outcome, native_errno=record.native_errno,
            bytes_transferred=record.bytes_transferred,
            source_observation=record.source_observation,
            **common,
        )
    return network_resolution_operation_identity_content(
        initiator=record.initiator, query=record.query, outcome=record.outcome,
        resolver_code=record.resolver_code, answers=record.answers,
        query_truncated=record.query_truncated,
        answers_truncated=record.answers_truncated,
        source_observation=record.source_observation, **common,
    )
