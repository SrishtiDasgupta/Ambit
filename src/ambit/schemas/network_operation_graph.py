"""Network resources and operation assertions for graph-v0.2 input."""

from __future__ import annotations

import enum
import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Union

from .network_operation_records import (
    CanonicalNetworkOperation,
    NetworkEndpointResource,
    NetworkNameResource,
    NetworkResolvedAddressResource,
    derive_network_socket_identity,
)
from .network_process_bindings import NetworkProcessBindingStatus
from .network_sensor_records import NetworkOperationOutcome


NETWORK_OPERATION_GRAPH_SCHEMA_V01 = "ambit.job-graph-network-projection/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_RESOURCE_ID = re.compile(r"^network-resource-vertex-sha256:[0-9a-f]{64}$")
_ASSERTION_ID = re.compile(r"^network-operation-assertion-sha256:[0-9a-f]{64}$")
_SOCKET_ID = re.compile(r"^linux-socket-sha256:[0-9a-f]{64}$")
_TASK_OBSERVATION_ID = re.compile(r"^linux-task-observation-sha256:[0-9a-f]{64}$")


class NetworkOperationGraphValidationError(ValueError):
    """Raised when a network graph projection loses or strengthens evidence."""


class NetworkGraphResourceKind(str, enum.Enum):
    SOCKET = "socket"
    ENDPOINT = "endpoint"
    NAME = "name"
    ADDRESS = "address"


@dataclass(frozen=True)
class NetworkSocketGraphResource:
    observed_identity: str
    boot_id: str
    network_namespace_inode: int
    socket_cookie: int

    def __post_init__(self) -> None:
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise NetworkOperationGraphValidationError("socket boot ID is invalid") from exc
        if str(parsed) != self.boot_id:
            raise NetworkOperationGraphValidationError("socket boot ID is invalid")
        for value in (self.network_namespace_inode, self.socket_cookie):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise NetworkOperationGraphValidationError(
                    "socket identity component is invalid"
                )
        if (
            not isinstance(self.observed_identity, str)
            or _SOCKET_ID.fullmatch(self.observed_identity) is None
            or self.observed_identity
            != derive_network_socket_identity(
                self.boot_id, self.network_namespace_inode, self.socket_cookie
            )
        ):
            raise NetworkOperationGraphValidationError("socket identity is invalid")


NetworkGraphResource = Union[
    NetworkSocketGraphResource,
    NetworkEndpointResource,
    NetworkNameResource,
    NetworkResolvedAddressResource,
]


def _resource_kind(value: NetworkGraphResource) -> NetworkGraphResourceKind:
    if isinstance(value, NetworkSocketGraphResource):
        return NetworkGraphResourceKind.SOCKET
    if isinstance(value, NetworkEndpointResource):
        return NetworkGraphResourceKind.ENDPOINT
    if isinstance(value, NetworkNameResource):
        return NetworkGraphResourceKind.NAME
    if isinstance(value, NetworkResolvedAddressResource):
        return NetworkGraphResourceKind.ADDRESS
    raise NetworkOperationGraphValidationError("network resource is invalid")


def _identity(prefix: str, value: object) -> str:
    payload = json.dumps(
        value, allow_nan=False, ensure_ascii=False,
        separators=(",", ":"), sort_keys=True,
    ).encode("utf-8")
    return f"{prefix}-sha256:{hashlib.sha256(payload).hexdigest()}"


def derive_network_resource_vertex_id(
    run_id: str, kind: NetworkGraphResourceKind, observed_identity: str
) -> str:
    """Derive a run-scoped network resource vertex identity."""

    return _identity(
        "network-resource-vertex",
        {
            "run_id": run_id,
            "kind": kind.value,
            "observed_identity": observed_identity,
        },
    )


def derive_network_operation_assertion_id(
    *,
    run_id: str,
    operation_record_id: str,
    binding_status: NetworkProcessBindingStatus,
    process_vertex_id: str | None,
    task_vertex_id: str | None,
    candidate_process_vertex_ids: tuple[str, ...],
    socket_vertex_id: str | None,
    local_endpoint_vertex_id: str | None,
    remote_endpoint_vertex_id: str | None,
    query_vertex_id: str | None,
    answer_vertex_ids: tuple[str, ...],
) -> str:
    """Derive an assertion identity from its evidence-significant endpoints."""

    return _identity(
        "network-operation-assertion",
        {
            "run_id": run_id,
            "operation_record_id": operation_record_id,
            "binding_status": binding_status.value,
            "process_vertex_id": process_vertex_id,
            "task_vertex_id": task_vertex_id,
            "candidate_process_vertex_ids": candidate_process_vertex_ids,
            "resources": {
                "socket": socket_vertex_id,
                "local": local_endpoint_vertex_id,
                "remote": remote_endpoint_vertex_id,
                "query": query_vertex_id,
                "answers": answer_vertex_ids,
            },
        },
    )


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise NetworkOperationGraphValidationError(f"{field} must be non-empty")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise NetworkOperationGraphValidationError(f"{field} must be SHA-256")


def _resource_identifier(value: object, field: str, *, optional: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, str) or _RESOURCE_ID.fullmatch(value) is None:
        raise NetworkOperationGraphValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class NetworkGraphResourceVertex:
    vertex_id: str
    kind: NetworkGraphResourceKind
    resource: NetworkGraphResource
    supporting_operation_record_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        _resource_identifier(self.vertex_id, "resource vertex ID")
        if not isinstance(self.kind, NetworkGraphResourceKind):
            raise NetworkOperationGraphValidationError("resource kind is invalid")
        if _resource_kind(self.resource) is not self.kind:
            raise NetworkOperationGraphValidationError(
                "resource kind disagrees with resource"
            )
        if (
            not isinstance(self.supporting_operation_record_ids, tuple)
            or not self.supporting_operation_record_ids
            or len(self.supporting_operation_record_ids)
            != len(set(self.supporting_operation_record_ids))
            or not all(
                isinstance(item, str) and _RECORD_ID.fullmatch(item)
                for item in self.supporting_operation_record_ids
            )
        ):
            raise NetworkOperationGraphValidationError(
                "resource support records are invalid"
            )
        object.__setattr__(
            self,
            "supporting_operation_record_ids",
            tuple(sorted(self.supporting_operation_record_ids)),
        )


@dataclass(frozen=True)
class NetworkOperationAssertion:
    assertion_id: str
    operation_record_id: str
    operation_source_sequence: int
    observed_monotonic_time_ns: int
    operation: CanonicalNetworkOperation
    outcome: NetworkOperationOutcome
    result_code: int
    bytes_transferred: int | None
    initiator_observed_identity: str
    binding_status: NetworkProcessBindingStatus
    process_vertex_id: str | None
    task_vertex_id: str | None
    candidate_process_vertex_ids: tuple[str, ...]
    supporting_process_sequences: tuple[int, ...]
    socket_vertex_id: str | None
    local_endpoint_vertex_id: str | None
    remote_endpoint_vertex_id: str | None
    query_vertex_id: str | None
    answer_vertex_ids: tuple[str, ...]
    query_truncated: bool | None
    answers_truncated: bool | None

    def __post_init__(self) -> None:
        if not isinstance(self.assertion_id, str) or _ASSERTION_ID.fullmatch(
            self.assertion_id
        ) is None:
            raise NetworkOperationGraphValidationError("assertion ID is invalid")
        if not isinstance(self.operation_record_id, str) or _RECORD_ID.fullmatch(
            self.operation_record_id
        ) is None:
            raise NetworkOperationGraphValidationError("operation record ID is invalid")
        if (
            isinstance(self.operation_source_sequence, bool)
            or not isinstance(self.operation_source_sequence, int)
            or self.operation_source_sequence < 1
        ):
            raise NetworkOperationGraphValidationError("operation sequence is invalid")
        if (
            isinstance(self.observed_monotonic_time_ns, bool)
            or not isinstance(self.observed_monotonic_time_ns, int)
            or self.observed_monotonic_time_ns < 0
        ):
            raise NetworkOperationGraphValidationError("operation time is invalid")
        if not isinstance(self.operation, CanonicalNetworkOperation):
            raise NetworkOperationGraphValidationError("operation is invalid")
        if not isinstance(self.outcome, NetworkOperationOutcome):
            raise NetworkOperationGraphValidationError("outcome is invalid")
        if (
            isinstance(self.result_code, bool)
            or not isinstance(self.result_code, int)
            or self.result_code < 0
            or (self.outcome is NetworkOperationOutcome.SUCCEEDED)
            != (self.result_code == 0)
        ):
            raise NetworkOperationGraphValidationError("operation result is invalid")
        if self.bytes_transferred is not None and (
            isinstance(self.bytes_transferred, bool)
            or not isinstance(self.bytes_transferred, int)
            or self.bytes_transferred < 0
        ):
            raise NetworkOperationGraphValidationError("byte count is invalid")
        if (
            not isinstance(self.initiator_observed_identity, str)
            or _TASK_OBSERVATION_ID.fullmatch(self.initiator_observed_identity) is None
        ):
            raise NetworkOperationGraphValidationError(
                "observed initiator is invalid"
            )
        if not isinstance(self.binding_status, NetworkProcessBindingStatus):
            raise NetworkOperationGraphValidationError("binding status is invalid")
        for name, values in (
            ("candidate processes", self.candidate_process_vertex_ids),
            ("supporting sequences", self.supporting_process_sequences),
            ("answer vertices", self.answer_vertex_ids),
        ):
            if not isinstance(values, tuple) or len(values) != len(set(values)):
                raise NetworkOperationGraphValidationError(f"{name} are invalid")
        if not all(isinstance(item, str) and item for item in self.candidate_process_vertex_ids):
            raise NetworkOperationGraphValidationError("candidate process is invalid")
        if not all(
            isinstance(item, int) and not isinstance(item, bool) and item > 0
            for item in self.supporting_process_sequences
        ):
            raise NetworkOperationGraphValidationError("process support is invalid")
        confirmed = self.binding_status in (
            NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
            NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
        )
        if confirmed:
            _text(self.process_vertex_id, "process_vertex_id")
            if self.candidate_process_vertex_ids != (self.process_vertex_id,):
                raise NetworkOperationGraphValidationError(
                    "confirmed assertion candidate disagrees"
                )
        elif self.process_vertex_id is not None or self.task_vertex_id is not None:
            raise NetworkOperationGraphValidationError(
                "unconfirmed assertion cannot select an initiator"
            )
        if self.binding_status is NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS:
            _text(self.task_vertex_id, "task_vertex_id")
        elif self.task_vertex_id is not None:
            raise NetworkOperationGraphValidationError(
                "only exact binding may name a task"
            )
        if (
            self.binding_status is NetworkProcessBindingStatus.UNRESOLVED_PROCESS
            and self.candidate_process_vertex_ids
        ) or (
            self.binding_status is NetworkProcessBindingStatus.AMBIGUOUS_PROCESS
            and len(self.candidate_process_vertex_ids) < 2
        ):
            raise NetworkOperationGraphValidationError(
                "binding candidates disagree with status"
            )

        for field in (
            "socket_vertex_id",
            "local_endpoint_vertex_id",
            "remote_endpoint_vertex_id",
            "query_vertex_id",
        ):
            _resource_identifier(getattr(self, field), field, optional=True)
        if not all(
            isinstance(item, str) and _RESOURCE_ID.fullmatch(item)
            for item in self.answer_vertex_ids
        ):
            raise NetworkOperationGraphValidationError("answer endpoint is invalid")
        if self.operation is CanonicalNetworkOperation.RESOLVE:
            if (
                self.socket_vertex_id is not None
                or self.local_endpoint_vertex_id is not None
                or self.remote_endpoint_vertex_id is not None
                or self.query_vertex_id is None
                or not isinstance(self.query_truncated, bool)
                or not isinstance(self.answers_truncated, bool)
                or self.bytes_transferred is not None
            ):
                raise NetworkOperationGraphValidationError(
                    "resolution resource topology is invalid"
                )
            if (
                self.outcome is not NetworkOperationOutcome.SUCCEEDED
                and self.answer_vertex_ids
            ):
                raise NetworkOperationGraphValidationError(
                    "failed resolution cannot retain answers"
                )
        else:
            if (
                self.socket_vertex_id is None
                or self.query_vertex_id is not None
                or self.answer_vertex_ids
                or self.query_truncated is not None
                or self.answers_truncated is not None
            ):
                raise NetworkOperationGraphValidationError(
                    "socket resource topology is invalid"
                )
            if self.operation in (
                CanonicalNetworkOperation.BIND,
                CanonicalNetworkOperation.LISTEN,
            ):
                if self.local_endpoint_vertex_id is None or self.remote_endpoint_vertex_id is not None:
                    raise NetworkOperationGraphValidationError(
                        "bind/listen endpoint topology is invalid"
                    )
            elif (
                self.operation is not CanonicalNetworkOperation.RECEIVE
                and self.remote_endpoint_vertex_id is None
            ):
                raise NetworkOperationGraphValidationError(
                    "socket operation remote endpoint is missing"
                )
            transfer = self.operation in (
                CanonicalNetworkOperation.SEND,
                CanonicalNetworkOperation.RECEIVE,
            )
            if (
                transfer and self.outcome is NetworkOperationOutcome.SUCCEEDED
            ) != (self.bytes_transferred is not None):
                raise NetworkOperationGraphValidationError(
                    "byte count disagrees with operation"
                )
            if (
                self.outcome is NetworkOperationOutcome.DENIED
                and self.result_code not in (1, 13)
            ):
                raise NetworkOperationGraphValidationError(
                    "denied socket operation requires a permission errno"
                )
        object.__setattr__(
            self, "candidate_process_vertex_ids",
            tuple(sorted(self.candidate_process_vertex_ids)),
        )
        object.__setattr__(
            self, "supporting_process_sequences",
            tuple(sorted(self.supporting_process_sequences)),
        )

    @property
    def referenced_resource_vertex_ids(self) -> tuple[str, ...]:
        return tuple(
            item
            for item in (
                self.socket_vertex_id,
                self.local_endpoint_vertex_id,
                self.remote_endpoint_vertex_id,
                self.query_vertex_id,
                *self.answer_vertex_ids,
            )
            if item is not None
        )


@dataclass(frozen=True)
class NetworkOperationGraphProjection:
    run_id: str
    source_operation_stream_sha256: str
    source_binding_set_sha256: str
    resources: tuple[NetworkGraphResourceVertex, ...]
    assertions: tuple[NetworkOperationAssertion, ...]
    schema_version: str = NETWORK_OPERATION_GRAPH_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NETWORK_OPERATION_GRAPH_SCHEMA_V01:
            raise NetworkOperationGraphValidationError("projection schema is unsupported")
        _text(self.run_id, "run_id")
        _digest(self.source_operation_stream_sha256, "source_operation_stream_sha256")
        _digest(self.source_binding_set_sha256, "source_binding_set_sha256")
        if not isinstance(self.resources, tuple) or not all(
            isinstance(item, NetworkGraphResourceVertex) for item in self.resources
        ):
            raise NetworkOperationGraphValidationError("resources are invalid")
        if not isinstance(self.assertions, tuple) or not all(
            isinstance(item, NetworkOperationAssertion) for item in self.assertions
        ):
            raise NetworkOperationGraphValidationError("assertions are invalid")
        vertex_ids = [item.vertex_id for item in self.resources]
        assertion_ids = [item.assertion_id for item in self.assertions]
        operation_ids = [item.operation_record_id for item in self.assertions]
        sequences = [item.operation_source_sequence for item in self.assertions]
        if len(vertex_ids) != len(set(vertex_ids)):
            raise NetworkOperationGraphValidationError("resource vertex is duplicated")
        if len(assertion_ids) != len(set(assertion_ids)) or len(operation_ids) != len(
            set(operation_ids)
        ):
            raise NetworkOperationGraphValidationError("assertion is duplicated")
        if sequences != list(range(1, len(sequences) + 1)):
            raise NetworkOperationGraphValidationError("operation accounting is incomplete")
        resources = {item.vertex_id: item for item in self.resources}
        if any(
            item.vertex_id
            != derive_network_resource_vertex_id(
                self.run_id, item.kind, item.resource.observed_identity
            )
            for item in self.resources
        ):
            raise NetworkOperationGraphValidationError(
                "resource vertex identity disagrees"
            )
        expected_support: dict[str, set[str]] = {key: set() for key in resources}
        for assertion in self.assertions:
            if assertion.assertion_id != derive_network_operation_assertion_id(
                run_id=self.run_id,
                operation_record_id=assertion.operation_record_id,
                binding_status=assertion.binding_status,
                process_vertex_id=assertion.process_vertex_id,
                task_vertex_id=assertion.task_vertex_id,
                candidate_process_vertex_ids=assertion.candidate_process_vertex_ids,
                socket_vertex_id=assertion.socket_vertex_id,
                local_endpoint_vertex_id=assertion.local_endpoint_vertex_id,
                remote_endpoint_vertex_id=assertion.remote_endpoint_vertex_id,
                query_vertex_id=assertion.query_vertex_id,
                answer_vertex_ids=assertion.answer_vertex_ids,
            ):
                raise NetworkOperationGraphValidationError(
                    "operation assertion identity disagrees"
                )
            for vertex_id in assertion.referenced_resource_vertex_ids:
                if vertex_id not in resources:
                    raise NetworkOperationGraphValidationError(
                        "assertion resource is missing"
                    )
                expected_support[vertex_id].add(assertion.operation_record_id)
            expected_kinds = (
                (assertion.socket_vertex_id, NetworkGraphResourceKind.SOCKET),
                (assertion.local_endpoint_vertex_id, NetworkGraphResourceKind.ENDPOINT),
                (assertion.remote_endpoint_vertex_id, NetworkGraphResourceKind.ENDPOINT),
                (assertion.query_vertex_id, NetworkGraphResourceKind.NAME),
                *((item, NetworkGraphResourceKind.ADDRESS) for item in assertion.answer_vertex_ids),
            )
            if any(
                vertex_id is not None and resources[vertex_id].kind is not kind
                for vertex_id, kind in expected_kinds
            ):
                raise NetworkOperationGraphValidationError(
                    "assertion resource kind disagrees"
                )
        if any(
            set(resources[key].supporting_operation_record_ids) != support
            for key, support in expected_support.items()
        ):
            raise NetworkOperationGraphValidationError(
                "resource support accounting disagrees"
            )
        object.__setattr__(
            self, "resources", tuple(sorted(self.resources, key=lambda item: item.vertex_id))
        )
