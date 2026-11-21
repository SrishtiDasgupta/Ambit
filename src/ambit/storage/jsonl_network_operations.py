"""Strict canonical JSONL for normalized network operation v0.2 records."""

from __future__ import annotations

import base64
import binascii
from dataclasses import asdict
import enum
import json
import os
import tempfile
from pathlib import Path
from typing import Iterable

from ..identifiers import RawEvidenceReference, canonical_record_id
from ..schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from ..schemas.network_operation_records import (
    NETWORK_OPERATION_SCHEMA_V02,
    NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION,
    NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION,
    CanonicalNetworkOperation,
    NetworkCanonicalOperationRecord,
    NetworkEndpointResource,
    NetworkInitiatorStrength,
    NetworkNameResolutionOperationRecord,
    NetworkNameResource,
    NetworkOperationInitiator,
    NetworkResolvedAddressResource,
    NetworkSocketOperationRecord,
    network_operation_identity_content,
)
from ..schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
    UnixSocketPathContext,
)
from ..schemas.operation_records import CorrelationStatus


class NetworkOperationDecodeError(ValueError):
    """Raised when normalized network JSON is invalid or noncanonical."""


class NetworkOperationStreamError(ValueError):
    """Raised when individually valid network operations do not form one stream."""


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise NetworkOperationDecodeError(f"{label} fields are invalid")
    return value


def _enum(kind: type[enum.Enum], value: object, label: str):
    try:
        return kind(value)
    except (TypeError, ValueError) as exc:
        raise NetworkOperationDecodeError(f"{label} is invalid") from exc


def _binary(value: bytes) -> dict[str, str]:
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _parse_binary(value: object, label: str) -> bytes:
    data = _exact(value, {"encoding", "data"}, label)
    if data["encoding"] != "base64" or not isinstance(data["data"], str):
        raise NetworkOperationDecodeError(f"{label} encoding is invalid")
    try:
        result = base64.b64decode(data["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise NetworkOperationDecodeError(f"{label} base64 is invalid") from exc
    if base64.b64encode(result).decode("ascii") != data["data"]:
        raise NetworkOperationDecodeError(f"{label} base64 is noncanonical")
    return result


def _endpoint_data(value: NetworkEndpointResource | None) -> dict[str, object] | None:
    if value is None:
        return None
    endpoint = value.endpoint
    data = {
        "observed_identity": value.observed_identity,
        "network_namespace_inode": value.network_namespace_inode,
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
        data["unix_path_context"] = asdict(endpoint.unix_path_context)
        data["path_boot_id"] = value.path_boot_id
    return data


def _parse_endpoint(value: object, label: str) -> NetworkEndpointResource | None:
    if value is None:
        return None
    context_fields = {'unix_path_context', 'path_boot_id'} if isinstance(value, dict) and 'unix_path_context' in value else set()
    data = _exact(
        value,
        {
            "observed_identity", "network_namespace_inode", "family", "transport",
            "address", "port", "unix_address_type", "truncated",
        } | context_fields,
        label,
    )
    unix_type = data["unix_address_type"]
    return NetworkEndpointResource(
        data["observed_identity"],
        data["network_namespace_inode"],
        NetworkSocketEndpoint(
            _enum(NetworkAddressFamily, data["family"], "address family"),
            _enum(NetworkTransport, data["transport"], "transport"),
            _parse_binary(data["address"], "endpoint address"),
            data["port"],
            (
                None if unix_type is None
                else _enum(NetworkUnixAddressType, unix_type, "Unix address type")
            ),
            data["truncated"],
            UnixSocketPathContext(**data["unix_path_context"]) if context_fields else None,
        ),
        data.get("path_boot_id"),
    )


def _initiator_data(value: NetworkOperationInitiator) -> dict[str, object]:
    return {
        "boot_id": value.boot_id,
        "tgid": value.tgid,
        "tid": value.tid,
        "cgroup_id": value.cgroup_id,
        "network_namespace_inode": value.network_namespace_inode,
        "uid": value.uid,
        "gid": value.gid,
        "comm": _binary(value.comm),
        "observed_identity": value.observed_identity,
        "process_join_key": value.process_join_key,
        "strength": value.strength.value,
    }


def _parse_initiator(value: object) -> NetworkOperationInitiator:
    data = _exact(
        value,
        {
            "boot_id", "tgid", "tid", "cgroup_id", "network_namespace_inode",
            "uid", "gid", "comm", "observed_identity", "process_join_key",
            "strength",
        },
        "initiator",
    )
    return NetworkOperationInitiator(
        data["boot_id"], data["tgid"], data["tid"], data["cgroup_id"],
        data["network_namespace_inode"], data["uid"], data["gid"],
        _parse_binary(data["comm"], "comm"), data["observed_identity"],
        data["process_join_key"],
        _enum(NetworkInitiatorStrength, data["strength"], "initiator strength"),
    )


def _envelope_data(value: CanonicalRecordEnvelope) -> dict[str, object]:
    return {
        "record_id": value.record_id,
        "run_id": value.run_id,
        "producer_id": value.producer_id,
        "producer_version": value.producer_version,
        "raw_evidence_references": [
            {"artifact_id": item.artifact_id, "record_locator": item.record_locator}
            for item in value.raw_evidence_references
        ],
        "observed_wall_time_utc": None,
        "observed_monotonic_time_ns": value.observed_monotonic_time_ns,
        "source_host": value.source_host,
        "source_sequence": value.source_sequence,
        "clock_uncertainty_ns": value.clock_uncertainty_ns,
        "cause_record_ids": list(value.cause_record_ids),
    }


def _parse_envelope(value: object) -> CanonicalRecordEnvelope:
    data = _exact(
        value,
        {
            "record_id", "run_id", "producer_id", "producer_version",
            "raw_evidence_references", "observed_wall_time_utc",
            "observed_monotonic_time_ns", "source_host", "source_sequence",
            "clock_uncertainty_ns", "cause_record_ids",
        },
        "envelope",
    )
    if data["observed_wall_time_utc"] is not None:
        raise NetworkOperationDecodeError("wall time must be null")
    references = data["raw_evidence_references"]
    causes = data["cause_record_ids"]
    if not isinstance(references, list) or not isinstance(causes, list):
        raise NetworkOperationDecodeError("envelope arrays are invalid")
    return CanonicalRecordEnvelope(
        NETWORK_OPERATION_SCHEMA_V02,
        RecordType.OPERATION,
        data["record_id"], data["run_id"], data["producer_id"],
        data["producer_version"],
        tuple(
            RawEvidenceReference(
                **_exact(item, {"artifact_id", "record_locator"}, "raw evidence")
            )
            for item in references
        ),
        observed_wall_time_utc=None,
        observed_monotonic_time_ns=data["observed_monotonic_time_ns"],
        source_host=data["source_host"],
        source_sequence=data["source_sequence"],
        clock_uncertainty_ns=data["clock_uncertainty_ns"],
        cause_record_ids=tuple(causes),
    )


def _record_data(value: NetworkCanonicalOperationRecord) -> dict[str, object]:
    common = {
        "initiator": _initiator_data(value.initiator),
        "operation": value.operation.value,
        "outcome": value.outcome.value,
        "source_observation": value.source_observation,
        "correlation_status": value.correlation_status.value,
    }
    if isinstance(value, NetworkSocketOperationRecord):
        payload = {
            **common,
            "kind": "socket-operation",
            "socket_fd": value.socket_fd,
            "socket_cookie": value.socket_cookie,
            "socket_identity": value.socket_identity,
            "local_endpoint": _endpoint_data(value.local_endpoint),
            "remote_endpoint": _endpoint_data(value.remote_endpoint),
            "native_errno": value.native_errno,
            "bytes_transferred": value.bytes_transferred,
        }
        if value.transport is not None:
            payload['transport'] = value.transport.value
    else:
        payload = {
            **common,
            "kind": "name-resolution",
            "query": {
                "observed_identity": value.query.observed_identity,
                "name": _binary(value.query.name),
            },
            "resolver_code": value.resolver_code,
            "answers": [
                {
                    "observed_identity": item.observed_identity,
                    "family": item.address.family.value,
                    "address": _binary(item.address.address),
                }
                for item in value.answers
            ],
            "query_truncated": value.query_truncated,
            "answers_truncated": value.answers_truncated,
        }
    return {
        "schema_version": NETWORK_OPERATION_SCHEMA_V02,
        "record_type": "operation",
        "envelope": _envelope_data(value.envelope),
        "payload": payload,
    }


def encode_network_operation_record(value: NetworkCanonicalOperationRecord) -> bytes:
    if not isinstance(
        value, (NetworkSocketOperationRecord, NetworkNameResolutionOperationRecord)
    ):
        raise TypeError("value must be a network operation record")
    return (
        json.dumps(
            _record_data(value), allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")


def _decode_socket(
    envelope: CanonicalRecordEnvelope, body: dict[str, object]
) -> NetworkSocketOperationRecord:
    expected = {
        "kind", "initiator", "operation", "outcome", "source_observation",
        "correlation_status", "socket_fd", "socket_cookie", "socket_identity",
        "local_endpoint", "remote_endpoint", "native_errno", "bytes_transferred",
    }
    if body.get('operation') == CanonicalNetworkOperation.DISCONNECT.value or envelope.producer_version in (
        NETWORK_PEERLESS_FAILURE_NORMALIZER_VERSION, NETWORK_LISTENER_SHUTDOWN_NORMALIZER_VERSION,
    ):
        expected.add('transport')
    _exact(body, expected, "socket payload")
    if body["kind"] != "socket-operation":
        raise NetworkOperationDecodeError("socket payload kind is invalid")
    return NetworkSocketOperationRecord(
        envelope, _parse_initiator(body["initiator"]),
        _enum(CanonicalNetworkOperation, body["operation"], "operation"),
        body["socket_fd"], body["socket_cookie"], body["socket_identity"],
        _parse_endpoint(body["local_endpoint"], "local endpoint"),
        _parse_endpoint(body["remote_endpoint"], "remote endpoint"),
        _enum(NetworkOperationOutcome, body["outcome"], "outcome"),
        body["native_errno"], body["bytes_transferred"],
        body["source_observation"],
        _enum(CorrelationStatus, body["correlation_status"], "correlation status"),
        transport=_enum(NetworkTransport, body['transport'], 'transport') if 'transport' in body else None,
    )


def _decode_resolution(
    envelope: CanonicalRecordEnvelope, body: dict[str, object]
) -> NetworkNameResolutionOperationRecord:
    expected = {
        "kind", "initiator", "operation", "outcome", "source_observation",
        "correlation_status", "query", "resolver_code", "answers",
        "query_truncated", "answers_truncated",
    }
    _exact(body, expected, "resolution payload")
    if body["kind"] != "name-resolution":
        raise NetworkOperationDecodeError("resolution payload kind is invalid")
    query = _exact(body["query"], {"observed_identity", "name"}, "query")
    answers = body["answers"]
    if not isinstance(answers, list):
        raise NetworkOperationDecodeError("answers are invalid")
    return NetworkNameResolutionOperationRecord(
        envelope, _parse_initiator(body["initiator"]),
        _enum(CanonicalNetworkOperation, body["operation"], "operation"),
        NetworkNameResource(
            query["observed_identity"], _parse_binary(query["name"], "query name")
        ),
        _enum(NetworkOperationOutcome, body["outcome"], "outcome"),
        body["resolver_code"],
        tuple(
            NetworkResolvedAddressResource(
                item_data["observed_identity"],
                NetworkResolvedAddress(
                    _enum(NetworkAddressFamily, item_data["family"], "answer family"),
                    _parse_binary(item_data["address"], "answer address"),
                ),
            )
            for item_data in (
                _exact(item, {"observed_identity", "family", "address"}, "answer")
                for item in answers
            )
        ),
        body["query_truncated"], body["answers_truncated"],
        body["source_observation"],
        _enum(CorrelationStatus, body["correlation_status"], "correlation status"),
    )


def decode_network_operation_record(payload: bytes) -> NetworkCanonicalOperationRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {"schema_version", "record_type", "envelope", "payload"},
            "record",
        )
        if (
            root["schema_version"] != NETWORK_OPERATION_SCHEMA_V02
            or root["record_type"] != "operation"
        ):
            raise NetworkOperationDecodeError("record schema is unsupported")
        envelope = _parse_envelope(root["envelope"])
        body = root["payload"]
        if not isinstance(body, dict):
            raise NetworkOperationDecodeError("payload fields are invalid")
        if body.get("kind") == "socket-operation":
            record = _decode_socket(envelope, body)
        elif body.get("kind") == "name-resolution":
            record = _decode_resolution(envelope, body)
        else:
            raise NetworkOperationDecodeError("payload kind is invalid")
        expected_id = canonical_record_id(
            schema_version=NETWORK_OPERATION_SCHEMA_V02,
            producer_version=record.envelope.producer_version,
            content=network_operation_identity_content(record),
            evidence=record.envelope.raw_evidence_references,
        )
        if record.envelope.record_id != expected_id:
            raise NetworkOperationDecodeError("record identity disagrees")
    except NetworkOperationDecodeError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise NetworkOperationDecodeError("record violates schema") from exc
    if encode_network_operation_record(record) != payload:
        raise NetworkOperationDecodeError("record is not canonical")
    return record


def validate_network_operation_stream(
    records: Iterable[NetworkCanonicalOperationRecord], *, expected_run_id: str,
    allow_sparse_source_sequences: bool = False,
) -> tuple[NetworkCanonicalOperationRecord, ...]:
    result = tuple(records)
    if not isinstance(expected_run_id, str) or not expected_run_id.strip():
        raise NetworkOperationStreamError("expected_run_id must be non-empty")
    identities: set[str] = set()
    previous_sequence = 0
    for expected_sequence, record in enumerate(result, 1):
        if not isinstance(
            record, (NetworkSocketOperationRecord, NetworkNameResolutionOperationRecord)
        ):
            raise NetworkOperationStreamError("stream record type is invalid")
        if record.envelope.run_id != expected_run_id:
            raise NetworkOperationStreamError("run identity disagrees")
        sequence = record.envelope.source_sequence
        if allow_sparse_source_sequences:
            if sequence is None or sequence <= previous_sequence:
                raise NetworkOperationStreamError("selected source sequences must strictly increase")
            previous_sequence = sequence
        elif sequence != expected_sequence:
            raise NetworkOperationStreamError("source sequence must be contiguous")
        if record.envelope.record_id in identities:
            raise NetworkOperationStreamError("record identity is duplicated")
        identities.add(record.envelope.record_id)
    return result


def write_network_operation_stream(
    path: Path,
    records: Iterable[NetworkCanonicalOperationRecord],
    *,
    expected_run_id: str,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    validated = validate_network_operation_stream(records, expected_run_id=expected_run_id)
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            for record in validated:
                stream.write(encode_network_operation_record(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def decode_network_operation_stream(
    payload: bytes, *, expected_run_id: str
) -> tuple[NetworkCanonicalOperationRecord, ...]:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    records: list[NetworkCanonicalOperationRecord] = []
    for number, line in enumerate(payload.splitlines(keepends=True), 1):
        if not line.strip():
            raise NetworkOperationDecodeError(f"blank line at {number}")
        try:
            records.append(decode_network_operation_record(line))
        except NetworkOperationDecodeError as exc:
            raise NetworkOperationDecodeError(f"{exc} at line {number}") from exc
    try:
        return validate_network_operation_stream(records, expected_run_id=expected_run_id)
    except NetworkOperationStreamError as exc:
        raise NetworkOperationDecodeError(str(exc)) from exc


def read_network_operation_stream(
    path: Path, *, expected_run_id: str
) -> tuple[NetworkCanonicalOperationRecord, ...]:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkOperationDecodeError("stream must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise NetworkOperationDecodeError("cannot read stream") from exc
    return decode_network_operation_stream(payload, expected_run_id=expected_run_id)
