"""Canonical JSON storage for network resource and operation graph input."""

from __future__ import annotations

import base64
import binascii
import json
import os
import tempfile
from pathlib import Path

from ..schemas.network_operation_graph import (
    NETWORK_OPERATION_GRAPH_SCHEMA_V01,
    NetworkGraphResourceKind,
    NetworkGraphResourceVertex,
    NetworkOperationAssertion,
    NetworkOperationGraphProjection,
    NetworkSocketGraphResource,
)
from ..schemas.network_operation_records import (
    CanonicalNetworkOperation,
    NetworkEndpointResource,
    NetworkNameResource,
    NetworkResolvedAddressResource,
)
from ..schemas.network_process_bindings import NetworkProcessBindingStatus
from ..schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
)


class NetworkOperationGraphDecodeError(ValueError):
    """Raised when a network graph projection is invalid or noncanonical."""


def _binary(value: bytes) -> dict[str, str]:
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _parse_binary(value: object) -> bytes:
    if not isinstance(value, dict) or set(value) != {"encoding", "data"}:
        raise ValueError("binary")
    if value["encoding"] != "base64" or not isinstance(value["data"], str):
        raise ValueError("binary")
    try:
        decoded = base64.b64decode(value["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("binary") from exc
    if base64.b64encode(decoded).decode("ascii") != value["data"]:
        raise ValueError("binary")
    return decoded


def _resource_data(value: NetworkGraphResourceVertex) -> dict[str, object]:
    resource = value.resource
    if isinstance(resource, NetworkSocketGraphResource):
        detail = {
            "observed_identity": resource.observed_identity,
            "boot_id": resource.boot_id,
            "network_namespace_inode": resource.network_namespace_inode,
            "socket_cookie": resource.socket_cookie,
        }
    elif isinstance(resource, NetworkEndpointResource):
        endpoint = resource.endpoint
        detail = {
            "observed_identity": resource.observed_identity,
            "network_namespace_inode": resource.network_namespace_inode,
            "family": endpoint.family.value,
            "transport": endpoint.transport.value,
            "address": _binary(endpoint.address),
            "port": endpoint.port,
            "unix_address_type": (
                None
                if endpoint.unix_address_type is None
                else endpoint.unix_address_type.value
            ),
            "truncated": endpoint.truncated,
        }
    elif isinstance(resource, NetworkNameResource):
        detail = {
            "observed_identity": resource.observed_identity,
            "name": _binary(resource.name),
        }
    elif isinstance(resource, NetworkResolvedAddressResource):
        detail = {
            "observed_identity": resource.observed_identity,
            "family": resource.address.family.value,
            "address": _binary(resource.address.address),
        }
    else:
        raise TypeError("unsupported network graph resource")
    return {
        "vertex_id": value.vertex_id,
        "kind": value.kind.value,
        "resource": detail,
        "supporting_operation_record_ids": list(value.supporting_operation_record_ids),
    }


def _parse_resource(value: object) -> NetworkGraphResourceVertex:
    if not isinstance(value, dict) or set(value) != {
        "vertex_id", "kind", "resource", "supporting_operation_record_ids"
    }:
        raise ValueError("resource vertex")
    if not isinstance(value["supporting_operation_record_ids"], list):
        raise ValueError("resource support")
    kind = NetworkGraphResourceKind(value["kind"])
    detail = value["resource"]
    if not isinstance(detail, dict):
        raise ValueError("resource")
    if kind is NetworkGraphResourceKind.SOCKET:
        if set(detail) != {
            "observed_identity", "boot_id", "network_namespace_inode", "socket_cookie"
        }:
            raise ValueError("socket resource")
        resource = NetworkSocketGraphResource(
            detail["observed_identity"], detail["boot_id"],
            detail["network_namespace_inode"], detail["socket_cookie"],
        )
    elif kind is NetworkGraphResourceKind.ENDPOINT:
        if set(detail) != {
            "observed_identity", "network_namespace_inode", "family", "transport",
            "address", "port", "unix_address_type", "truncated",
        }:
            raise ValueError("endpoint resource")
        unix_type = detail["unix_address_type"]
        resource = NetworkEndpointResource(
            detail["observed_identity"],
            detail["network_namespace_inode"],
            NetworkSocketEndpoint(
                NetworkAddressFamily(detail["family"]),
                NetworkTransport(detail["transport"]),
                _parse_binary(detail["address"]),
                detail["port"],
                None if unix_type is None else NetworkUnixAddressType(unix_type),
                detail["truncated"],
            ),
        )
    elif kind is NetworkGraphResourceKind.NAME:
        if set(detail) != {"observed_identity", "name"}:
            raise ValueError("name resource")
        resource = NetworkNameResource(
            detail["observed_identity"], _parse_binary(detail["name"])
        )
    else:
        if set(detail) != {"observed_identity", "family", "address"}:
            raise ValueError("address resource")
        resource = NetworkResolvedAddressResource(
            detail["observed_identity"],
            NetworkResolvedAddress(
                NetworkAddressFamily(detail["family"]),
                _parse_binary(detail["address"]),
            ),
        )
    return NetworkGraphResourceVertex(
        value["vertex_id"], kind, resource,
        tuple(value["supporting_operation_record_ids"]),
    )


def _assertion_data(value: NetworkOperationAssertion) -> dict[str, object]:
    return {
        "assertion_id": value.assertion_id,
        "operation_record_id": value.operation_record_id,
        "operation_source_sequence": value.operation_source_sequence,
        "observed_monotonic_time_ns": value.observed_monotonic_time_ns,
        "operation": value.operation.value,
        "outcome": value.outcome.value,
        "result_code": value.result_code,
        "bytes_transferred": value.bytes_transferred,
        "initiator_observed_identity": value.initiator_observed_identity,
        "binding_status": value.binding_status.value,
        "process_vertex_id": value.process_vertex_id,
        "task_vertex_id": value.task_vertex_id,
        "candidate_process_vertex_ids": list(value.candidate_process_vertex_ids),
        "supporting_process_sequences": list(value.supporting_process_sequences),
        "socket_vertex_id": value.socket_vertex_id,
        "local_endpoint_vertex_id": value.local_endpoint_vertex_id,
        "remote_endpoint_vertex_id": value.remote_endpoint_vertex_id,
        "query_vertex_id": value.query_vertex_id,
        "answer_vertex_ids": list(value.answer_vertex_ids),
        "query_truncated": value.query_truncated,
        "answers_truncated": value.answers_truncated,
    }


def _parse_assertion(value: object) -> NetworkOperationAssertion:
    fields = {
        "assertion_id", "operation_record_id", "operation_source_sequence",
        "observed_monotonic_time_ns", "operation", "outcome", "result_code",
        "bytes_transferred", "initiator_observed_identity", "binding_status",
        "process_vertex_id", "task_vertex_id", "candidate_process_vertex_ids",
        "supporting_process_sequences", "socket_vertex_id",
        "local_endpoint_vertex_id", "remote_endpoint_vertex_id", "query_vertex_id",
        "answer_vertex_ids", "query_truncated", "answers_truncated",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("assertion")
    for field in (
        "candidate_process_vertex_ids", "supporting_process_sequences",
        "answer_vertex_ids",
    ):
        if not isinstance(value[field], list):
            raise ValueError("assertion arrays")
    return NetworkOperationAssertion(
        assertion_id=value["assertion_id"],
        operation_record_id=value["operation_record_id"],
        operation_source_sequence=value["operation_source_sequence"],
        observed_monotonic_time_ns=value["observed_monotonic_time_ns"],
        operation=CanonicalNetworkOperation(value["operation"]),
        outcome=NetworkOperationOutcome(value["outcome"]),
        result_code=value["result_code"],
        bytes_transferred=value["bytes_transferred"],
        initiator_observed_identity=value["initiator_observed_identity"],
        binding_status=NetworkProcessBindingStatus(value["binding_status"]),
        process_vertex_id=value["process_vertex_id"],
        task_vertex_id=value["task_vertex_id"],
        candidate_process_vertex_ids=tuple(value["candidate_process_vertex_ids"]),
        supporting_process_sequences=tuple(value["supporting_process_sequences"]),
        socket_vertex_id=value["socket_vertex_id"],
        local_endpoint_vertex_id=value["local_endpoint_vertex_id"],
        remote_endpoint_vertex_id=value["remote_endpoint_vertex_id"],
        query_vertex_id=value["query_vertex_id"],
        answer_vertex_ids=tuple(value["answer_vertex_ids"]),
        query_truncated=value["query_truncated"],
        answers_truncated=value["answers_truncated"],
    )


def encode_network_operation_graph_projection(
    value: NetworkOperationGraphProjection,
) -> bytes:
    if not isinstance(value, NetworkOperationGraphProjection):
        raise TypeError("value must be NetworkOperationGraphProjection")
    data = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "source_operation_stream_sha256": value.source_operation_stream_sha256,
        "source_binding_set_sha256": value.source_binding_set_sha256,
        "resources": [_resource_data(item) for item in value.resources],
        "assertions": [_assertion_data(item) for item in value.assertions],
    }
    return (
        json.dumps(
            data, allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")


def decode_network_operation_graph_projection(
    payload: bytes,
) -> NetworkOperationGraphProjection:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = json.loads(payload)
        if not isinstance(root, dict) or set(root) != {
            "schema_version", "run_id", "source_operation_stream_sha256",
            "source_binding_set_sha256", "resources", "assertions",
        } or root["schema_version"] != NETWORK_OPERATION_GRAPH_SCHEMA_V01:
            raise ValueError("root")
        if not isinstance(root["resources"], list) or not isinstance(
            root["assertions"], list
        ):
            raise ValueError("arrays")
        result = NetworkOperationGraphProjection(
            run_id=root["run_id"],
            source_operation_stream_sha256=root["source_operation_stream_sha256"],
            source_binding_set_sha256=root["source_binding_set_sha256"],
            resources=tuple(_parse_resource(item) for item in root["resources"]),
            assertions=tuple(_parse_assertion(item) for item in root["assertions"]),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise NetworkOperationGraphDecodeError(
            "network operation graph projection is invalid"
        ) from exc
    if encode_network_operation_graph_projection(result) != payload:
        raise NetworkOperationGraphDecodeError(
            "network operation graph projection is not canonical"
        )
    return result


def write_network_operation_graph_projection(
    path: Path, value: NetworkOperationGraphProjection
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_network_operation_graph_projection(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_network_operation_graph_projection(
    path: Path,
) -> NetworkOperationGraphProjection:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkOperationGraphDecodeError(
            "graph projection must be a regular file"
        )
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise NetworkOperationGraphDecodeError("cannot read graph projection") from exc
    return decode_network_operation_graph_projection(payload)
