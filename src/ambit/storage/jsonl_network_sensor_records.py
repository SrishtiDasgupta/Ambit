"""Strict canonical JSONL for raw AMBIT network-service evidence."""

from __future__ import annotations

import base64
import binascii
from dataclasses import asdict
import enum
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

from ..schemas.network_sensor_records import (
    NETWORK_SENSOR_SCHEMA_V02,
    NETWORK_SENSOR_SCHEMA_V03,
    NETWORK_SENSOR_SCHEMA_V04,
    NETWORK_SENSOR_SCHEMA_V05,
    NETWORK_SENSOR_SCHEMA_V06,
    NetworkAddressFamily,
    NetworkEventCommon,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorRecordValidationError,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NetworkTransport,
    NetworkUnixAddressType,
    UnixSocketPathContext,
)


NETWORK_SENSOR_JSONL_SCHEMA_V01 = "ambit.network-sensor-jsonl/v0.1"
NETWORK_SENSOR_JSONL_SCHEMA_V02 = "ambit.network-sensor-jsonl/v0.2"
NETWORK_SENSOR_JSONL_SCHEMA_V03 = "ambit.network-sensor-jsonl/v0.3"
NETWORK_SENSOR_JSONL_SCHEMA_V04 = "ambit.network-sensor-jsonl/v0.4"
NETWORK_SENSOR_JSONL_SCHEMA_V05 = "ambit.network-sensor-jsonl/v0.5"
NETWORK_SENSOR_JSONL_SCHEMA_V06 = "ambit.network-sensor-jsonl/v0.6"
_EXTENDED_SOCKET_SCHEMAS = {
    NETWORK_SENSOR_JSONL_SCHEMA_V03: NETWORK_SENSOR_SCHEMA_V03,
    NETWORK_SENSOR_JSONL_SCHEMA_V04: NETWORK_SENSOR_SCHEMA_V04,
    NETWORK_SENSOR_JSONL_SCHEMA_V06: NETWORK_SENSOR_SCHEMA_V06,
}
_SOCKET_WIRE_SCHEMAS = {schema: raw for raw, schema in _EXTENDED_SOCKET_SCHEMAS.items()}


class NetworkSensorRecordDecodeError(ValueError):
    """Raised when a JSONL line is invalid, ambiguous, or noncanonical."""


class NetworkSensorStreamValidationError(ValueError):
    """Raised when valid records do not form one valid sensor stream."""


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise NetworkSensorRecordDecodeError(f"{label} must be an object")
    missing = fields - set(value)
    unexpected = set(value) - fields
    if missing:
        raise NetworkSensorRecordDecodeError(
            f"{label} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise NetworkSensorRecordDecodeError(
            f"{label} has unexpected fields: {', '.join(sorted(unexpected))}"
        )
    return value


def _enum(enum_type: type[enum.Enum], value: object, field: str):
    try:
        return enum_type(value)
    except (TypeError, ValueError) as exc:
        raise NetworkSensorRecordDecodeError(f"invalid {field}") from exc


def _binary(value: bytes) -> dict[str, str]:
    return {
        "encoding": "base64",
        "data": base64.b64encode(value).decode("ascii"),
    }


def _parse_binary(value: object, field: str) -> bytes:
    data = _exact(value, {"encoding", "data"}, field)
    if data["encoding"] != "base64" or not isinstance(data["data"], str):
        raise NetworkSensorRecordDecodeError(f"invalid {field} encoding")
    try:
        raw = base64.b64decode(data["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise NetworkSensorRecordDecodeError(f"invalid {field} base64") from exc
    if base64.b64encode(raw).decode("ascii") != data["data"]:
        raise NetworkSensorRecordDecodeError(f"noncanonical {field} base64")
    return raw


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise NetworkSensorRecordDecodeError("invalid UTC timestamp")
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise NetworkSensorRecordDecodeError("invalid UTC timestamp") from exc
    if _timestamp(result) != value:
        raise NetworkSensorRecordDecodeError("noncanonical UTC timestamp")
    return result


_CONTEXT_FIELDS = {
    "schema_version",
    "sensor_instance_id",
    "cluster_name",
    "node_name",
    "collector_pid",
    "collector_euid",
    "boot_id",
    "sensor_name",
    "sensor_version",
    "sensor_binary_sha256",
    "kernel_release",
    "btf_sha256",
    "capture_contract",
    "scope_type",
    "scope_match",
    "ring_buffer_capacity_bytes",
    "drain_interval_microseconds",
    "maximum_name_bytes",
    "maximum_unix_address_bytes",
    "target_cgroup_id",
    "target_cgroup_path",
    "started_at_utc",
    "started_boot_ns",
}


def _context_data(value: NetworkSensorContext) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "sensor_instance_id": value.sensor_instance_id,
        "cluster_name": value.cluster_name,
        "node_name": value.node_name,
        "collector_pid": value.collector_pid,
        "collector_euid": value.collector_euid,
        "boot_id": value.boot_id,
        "sensor_name": value.sensor_name,
        "sensor_version": value.sensor_version,
        "sensor_binary_sha256": value.sensor_binary_sha256,
        "kernel_release": value.kernel_release,
        "btf_sha256": value.btf_sha256,
        "capture_contract": value.capture_contract,
        "scope_type": value.scope_type.value,
        "scope_match": value.scope_match.value,
        "ring_buffer_capacity_bytes": value.ring_buffer_capacity_bytes,
        "drain_interval_microseconds": value.drain_interval_microseconds,
        "maximum_name_bytes": value.maximum_name_bytes,
        "maximum_unix_address_bytes": value.maximum_unix_address_bytes,
        "target_cgroup_id": value.target_cgroup_id,
        "target_cgroup_path": value.target_cgroup_path,
        "started_at_utc": _timestamp(value.started_at_utc),
        "started_boot_ns": value.started_boot_ns,
    }


def _parse_context(value: object) -> NetworkSensorContext:
    data = _exact(value, _CONTEXT_FIELDS, "context payload")
    return NetworkSensorContext(
        sensor_instance_id=data["sensor_instance_id"],
        cluster_name=data["cluster_name"],
        node_name=data["node_name"],
        collector_pid=data["collector_pid"],
        collector_euid=data["collector_euid"],
        boot_id=data["boot_id"],
        sensor_name=data["sensor_name"],
        sensor_version=data["sensor_version"],
        sensor_binary_sha256=data["sensor_binary_sha256"],
        kernel_release=data["kernel_release"],
        btf_sha256=data["btf_sha256"],
        capture_contract=data["capture_contract"],
        scope_type=_enum(NetworkSensorScopeType, data["scope_type"], "scope_type"),
        scope_match=_enum(NetworkSensorScopeMatch, data["scope_match"], "scope_match"),
        ring_buffer_capacity_bytes=data["ring_buffer_capacity_bytes"],
        drain_interval_microseconds=data["drain_interval_microseconds"],
        maximum_name_bytes=data["maximum_name_bytes"],
        maximum_unix_address_bytes=data["maximum_unix_address_bytes"],
        target_cgroup_id=data["target_cgroup_id"],
        target_cgroup_path=data["target_cgroup_path"],
        started_at_utc=_parse_timestamp(data["started_at_utc"]),
        started_boot_ns=data["started_boot_ns"],
        schema_version=data["schema_version"],
    )


_COMMON_FIELDS = {
    "sensor_instance_id",
    "sequence",
    "boot_ns",
    "cpu",
    "cgroup_id",
    "network_namespace_inode",
    "pid",
    "tgid",
    "uid",
    "gid",
    "comm",
}


def _common_data(value: NetworkEventCommon) -> dict[str, object]:
    return {
        "sensor_instance_id": value.sensor_instance_id,
        "sequence": value.sequence,
        "boot_ns": value.boot_ns,
        "cpu": value.cpu,
        "cgroup_id": value.cgroup_id,
        "network_namespace_inode": value.network_namespace_inode,
        "pid": value.pid,
        "tgid": value.tgid,
        "uid": value.uid,
        "gid": value.gid,
        "comm": _binary(value.comm),
    }


def _parse_common(value: object) -> NetworkEventCommon:
    data = _exact(value, _COMMON_FIELDS, "event common")
    return NetworkEventCommon(
        sensor_instance_id=data["sensor_instance_id"],
        sequence=data["sequence"],
        boot_ns=data["boot_ns"],
        cpu=data["cpu"],
        cgroup_id=data["cgroup_id"],
        network_namespace_inode=data["network_namespace_inode"],
        pid=data["pid"],
        tgid=data["tgid"],
        uid=data["uid"],
        gid=data["gid"],
        comm=_parse_binary(data["comm"], "comm"),
    )


_ENDPOINT_FIELDS = {
    "family",
    "transport",
    "address",
    "port",
    "unix_address_type",
    "truncated",
}


def _endpoint_data(value: NetworkSocketEndpoint) -> dict[str, object]:
    data = {
        "family": value.family.value,
        "transport": value.transport.value,
        "address": _binary(value.address),
        "port": value.port,
        "unix_address_type": (
            None if value.unix_address_type is None else value.unix_address_type.value
        ),
        "truncated": value.truncated,
    }
    if value.unix_path_context is not None:
        data["unix_path_context"] = asdict(value.unix_path_context)
    return data


def _parse_endpoint(value: object) -> NetworkSocketEndpoint:
    context_fields = {'unix_path_context'} if isinstance(value, dict) and 'unix_path_context' in value else set()
    data = _exact(value, _ENDPOINT_FIELDS | context_fields, "socket endpoint")
    unix_type = data["unix_address_type"]
    return NetworkSocketEndpoint(
        family=_enum(NetworkAddressFamily, data["family"], "address family"),
        transport=_enum(NetworkTransport, data["transport"], "transport"),
        address=_parse_binary(data["address"], "address"),
        port=data["port"],
        unix_address_type=(
            None
            if unix_type is None
            else _enum(NetworkUnixAddressType, unix_type, "Unix address type")
        ),
        truncated=data["truncated"],
        unix_path_context=UnixSocketPathContext(**data["unix_path_context"]) if context_fields else None,
    )


_SOCKET_FIELDS = {
    "common",
    "socket_fd",
    "socket_cookie",
    "operation",
    "outcome",
    "errno",
    "local_endpoint",
    "remote_endpoint",
    "bytes_transferred",
    "source",
}


def _socket_data(value: NetworkSocketEvent) -> dict[str, object]:
    result = {
        "common": _common_data(value.common),
        "socket_fd": value.socket_fd,
        "socket_cookie": value.socket_cookie,
        "operation": value.operation.value,
        "outcome": value.outcome.value,
        "errno": value.errno,
        "local_endpoint": (
            None
            if value.local_endpoint is None
            else _endpoint_data(value.local_endpoint)
        ),
        "remote_endpoint": (
            None
            if value.remote_endpoint is None
            else _endpoint_data(value.remote_endpoint)
        ),
        "bytes_transferred": value.bytes_transferred,
        "source": value.source,
    }
    if value.schema_version in _SOCKET_WIRE_SCHEMAS:
        result['transport'] = value.transport.value
    return result


def _parse_socket(value: object, *, schema: str = NETWORK_SENSOR_SCHEMA_V02) -> NetworkSocketEvent:
    data = _exact(value, _SOCKET_FIELDS | ({'transport'} if schema in _SOCKET_WIRE_SCHEMAS else set()), "socket-event payload")
    return NetworkSocketEvent(
        common=_parse_common(data["common"]),
        socket_fd=data["socket_fd"],
        socket_cookie=data["socket_cookie"],
        operation=_enum(NetworkOperation, data["operation"], "operation"),
        outcome=_enum(NetworkOperationOutcome, data["outcome"], "outcome"),
        errno=data["errno"],
        local_endpoint=(
            None
            if data["local_endpoint"] is None
            else _parse_endpoint(data["local_endpoint"])
        ),
        remote_endpoint=(
            None
            if data["remote_endpoint"] is None
            else _parse_endpoint(data["remote_endpoint"])
        ),
        bytes_transferred=data["bytes_transferred"],
        source=data["source"],
        schema_version=schema,
        transport=_enum(NetworkTransport, data['transport'], 'transport') if schema in _SOCKET_WIRE_SCHEMAS else None,
    )


_RESOLVED_FIELDS = {"family", "address"}


def _resolved_data(value: NetworkResolvedAddress) -> dict[str, object]:
    return {"family": value.family.value, "address": _binary(value.address)}


def _parse_resolved(value: object) -> NetworkResolvedAddress:
    data = _exact(value, _RESOLVED_FIELDS, "resolved address")
    return NetworkResolvedAddress(
        family=_enum(NetworkAddressFamily, data["family"], "address family"),
        address=_parse_binary(data["address"], "address"),
    )


_RESOLUTION_FIELDS = {
    "common",
    "query_name",
    "outcome",
    "resolver_code",
    "answers",
    "source",
    "query_truncated",
    "answers_truncated",
}


def _resolution_data(value: NetworkNameResolutionEvent) -> dict[str, object]:
    return {
        "common": _common_data(value.common),
        "query_name": _binary(value.query_name),
        "outcome": value.outcome.value,
        "resolver_code": value.resolver_code,
        "answers": [_resolved_data(answer) for answer in value.answers],
        "source": value.source,
        "query_truncated": value.query_truncated,
        "answers_truncated": value.answers_truncated,
    }


def _parse_resolution(value: object) -> NetworkNameResolutionEvent:
    data = _exact(value, _RESOLUTION_FIELDS, "name-resolution payload")
    if not isinstance(data["answers"], list):
        raise NetworkSensorRecordDecodeError("answers must be a list")
    return NetworkNameResolutionEvent(
        common=_parse_common(data["common"]),
        query_name=_parse_binary(data["query_name"], "query_name"),
        outcome=_enum(NetworkOperationOutcome, data["outcome"], "outcome"),
        resolver_code=data["resolver_code"],
        answers=tuple(_parse_resolved(answer) for answer in data["answers"]),
        source=data["source"],
        query_truncated=data["query_truncated"],
        answers_truncated=data["answers_truncated"],
    )


_COUNTERS = (
    "socket_entries_observed",
    "socket_exits_observed",
    "pending_socket_operations",
    "name_queries_observed",
    "events_submitted",
    "ring_reservation_failures",
    "userspace_events_received",
    "abi_records_rejected",
    "events_written",
    "userspace_write_failures",
)
_MONOTONIC_COUNTERS = tuple(
    field for field in _COUNTERS if field != "pending_socket_operations"
) + ("unmatched_socket_exits",)
_HEALTH_FIELDS = {"sensor_instance_id", "status", "boot_ns", "error_code", *_COUNTERS}


def _health_data(value: NetworkSensorHealth) -> dict[str, object]:
    data = {
        "sensor_instance_id": value.sensor_instance_id,
        "status": value.status.value,
        "boot_ns": value.boot_ns,
        **{field: getattr(value, field) for field in _COUNTERS},
        "error_code": value.error_code,
    }
    if value.schema_version == NETWORK_SENSOR_SCHEMA_V05:
        data["unmatched_socket_exits"] = value.unmatched_socket_exits
    return data


def _parse_health(value: object, schema: str = NETWORK_SENSOR_SCHEMA_V02) -> NetworkSensorHealth:
    fields = _HEALTH_FIELDS | {"unmatched_socket_exits"} if schema == NETWORK_SENSOR_SCHEMA_V05 else _HEALTH_FIELDS
    data = _exact(value, fields, "health payload")
    return NetworkSensorHealth(
        sensor_instance_id=data["sensor_instance_id"],
        status=_enum(NetworkSensorStatus, data["status"], "status"),
        boot_ns=data["boot_ns"],
        socket_entries_observed=data["socket_entries_observed"],
        socket_exits_observed=data["socket_exits_observed"],
        pending_socket_operations=data["pending_socket_operations"],
        name_queries_observed=data["name_queries_observed"],
        events_submitted=data["events_submitted"],
        ring_reservation_failures=data["ring_reservation_failures"],
        userspace_events_received=data["userspace_events_received"],
        abi_records_rejected=data["abi_records_rejected"],
        events_written=data["events_written"],
        userspace_write_failures=data["userspace_write_failures"],
        error_code=data["error_code"],
        schema_version=schema,
        unmatched_socket_exits=data.get("unmatched_socket_exits", 0),
    )


def _record_data(record: NetworkSensorRecord) -> dict[str, object]:
    schema = NETWORK_SENSOR_JSONL_SCHEMA_V02
    if isinstance(record, NetworkSensorContext):
        kind, payload = "context", _context_data(record)
    elif isinstance(record, NetworkSocketEvent):
        kind, payload = "socket-event", _socket_data(record)
        schema = _SOCKET_WIRE_SCHEMAS.get(record.schema_version, schema)
    elif isinstance(record, NetworkNameResolutionEvent):
        kind, payload = "name-resolution", _resolution_data(record)
    elif isinstance(record, NetworkSensorHealth):
        kind, payload = "health", _health_data(record)
        if record.schema_version == NETWORK_SENSOR_SCHEMA_V05:
            schema = NETWORK_SENSOR_JSONL_SCHEMA_V05
    else:
        raise NetworkSensorStreamValidationError("unsupported record type")
    return {
        "schema_version": schema,
        "record_kind": kind,
        "payload": payload,
    }


def encode_network_sensor_record(record: NetworkSensorRecord) -> bytes:
    """Encode one validated record into canonical JSONL bytes."""

    try:
        return (
            json.dumps(
                _record_data(record),
                allow_nan=False,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise NetworkSensorStreamValidationError("record is not encodable") from exc


def decode_network_sensor_record(payload: bytes) -> NetworkSensorRecord:
    """Decode exactly one canonical JSONL record."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {"schema_version", "record_kind", "payload"},
            "record",
        )
        if root['schema_version'] in _EXTENDED_SOCKET_SCHEMAS:
            if root['record_kind'] != 'socket-event':
                raise NetworkSensorRecordDecodeError('extended schema admits only its socket events')
            result = _parse_socket(root['payload'], schema=_EXTENDED_SOCKET_SCHEMAS[root['schema_version']])
        elif root['schema_version'] == NETWORK_SENSOR_JSONL_SCHEMA_V05:
            if root['record_kind'] != 'health':
                raise NetworkSensorRecordDecodeError('extended health schema admits only health records')
            result = _parse_health(root['payload'], schema=NETWORK_SENSOR_SCHEMA_V05)
        elif root["schema_version"] != NETWORK_SENSOR_JSONL_SCHEMA_V02:
            raise NetworkSensorRecordDecodeError("unsupported schema")
        elif root["record_kind"] == "context":
            result = _parse_context(root["payload"])
        elif root["record_kind"] == "socket-event":
            result = _parse_socket(root["payload"])
        elif root["record_kind"] == "name-resolution":
            result = _parse_resolution(root["payload"])
        elif root["record_kind"] == "health":
            result = _parse_health(root["payload"])
        else:
            raise NetworkSensorRecordDecodeError("invalid record kind")
    except NetworkSensorRecordDecodeError:
        raise
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        NetworkSensorRecordValidationError,
    ) as exc:
        raise NetworkSensorRecordDecodeError("record violates schema") from exc
    if encode_network_sensor_record(result) != payload:
        raise NetworkSensorRecordDecodeError("record is not canonical")
    return result


def validate_network_sensor_stream(
    records: Iterable[NetworkSensorRecord],
    *,
    require_terminal: bool = True,
) -> tuple[NetworkSensorRecord, ...]:
    """Validate ordering, identity, scope, capacity, and terminal accounting."""

    result = tuple(records)
    if not result or not isinstance(result[0], NetworkSensorContext):
        raise NetworkSensorStreamValidationError("context record must be first")
    if (
        len(result) < 2
        or not isinstance(result[1], NetworkSensorHealth)
        or result[1].status is not NetworkSensorStatus.STARTED
    ):
        raise NetworkSensorStreamValidationError("started health must be second")
    context = result[0]
    event_count = 0
    socket_event_count = 0
    name_event_count = 0
    terminal_index: int | None = None
    prior_counters: tuple[int, ...] | None = None
    for index, record in enumerate(result):
        if isinstance(record, NetworkSensorContext):
            if index:
                raise NetworkSensorStreamValidationError(
                    "context record must be first"
                )
            sensor_id, boot_ns = record.sensor_instance_id, record.started_boot_ns
        elif isinstance(record, (NetworkSocketEvent, NetworkNameResolutionEvent)):
            sensor_id, boot_ns = record.common.sensor_instance_id, record.common.boot_ns
            event_count += 1
            if record.common.sequence != event_count:
                raise NetworkSensorStreamValidationError(
                    "event sequence must be contiguous from one"
                )
            if (
                context.scope_match is NetworkSensorScopeMatch.EXACT
                and record.common.cgroup_id != context.target_cgroup_id
            ):
                raise NetworkSensorStreamValidationError(
                    "exact scope event has the wrong cgroup"
                )
            if isinstance(record, NetworkNameResolutionEvent):
                name_event_count += 1
                if len(record.query_name) > context.maximum_name_bytes:
                    raise NetworkSensorStreamValidationError(
                        "query name exceeds declared maximum"
                    )
            else:
                socket_event_count += 1
                for endpoint in (record.local_endpoint, record.remote_endpoint):
                    if (
                        endpoint is not None
                        and endpoint.family is NetworkAddressFamily.UNIX
                        and len(endpoint.address) > context.maximum_unix_address_bytes
                    ):
                        raise NetworkSensorStreamValidationError(
                            "Unix address exceeds declared maximum"
                        )
        elif isinstance(record, NetworkSensorHealth):
            sensor_id, boot_ns = record.sensor_instance_id, record.boot_ns
            if index != 1 and record.status is NetworkSensorStatus.STARTED:
                raise NetworkSensorStreamValidationError(
                    "started health must be unique"
                )
            counters = tuple(
                getattr(record, field) for field in _MONOTONIC_COUNTERS
            )
            if prior_counters is not None and any(
                current < previous
                for current, previous in zip(counters, prior_counters)
            ):
                raise NetworkSensorStreamValidationError(
                    "health counters must be monotonic"
                )
            prior_counters = counters
            if record.status in (
                NetworkSensorStatus.STOPPED,
                NetworkSensorStatus.FAILED,
            ):
                if terminal_index is not None:
                    raise NetworkSensorStreamValidationError(
                        "terminal health must be unique"
                    )
                terminal_index = index
        else:
            raise NetworkSensorStreamValidationError("unsupported record type")
        if sensor_id != context.sensor_instance_id:
            raise NetworkSensorStreamValidationError(
                "all records must share the sensor instance"
            )
        if boot_ns < context.started_boot_ns:
            raise NetworkSensorStreamValidationError(
                "record boot time cannot predate sensor start"
            )
    if terminal_index is not None and terminal_index != len(result) - 1:
        raise NetworkSensorStreamValidationError("terminal health must be last")
    if require_terminal and terminal_index is None:
        raise NetworkSensorStreamValidationError("terminal health is required")
    if terminal_index is not None:
        terminal = result[terminal_index]
        assert isinstance(terminal, NetworkSensorHealth)
        if terminal.events_written != event_count:
            raise NetworkSensorStreamValidationError(
                "terminal event count disagrees with event lines"
            )
        if terminal.status is NetworkSensorStatus.STOPPED and (
            terminal.socket_exits_observed != socket_event_count
            or terminal.name_queries_observed != name_event_count
        ):
            raise NetworkSensorStreamValidationError(
                "terminal event kinds disagree with event lines"
            )
    return result


def write_network_sensor_stream(
    path: Path,
    records: Iterable[NetworkSensorRecord],
    *,
    require_terminal: bool = True,
) -> None:
    """Publish one private canonical stream without replacing an existing path."""

    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    validated = validate_network_sensor_stream(
        records, require_terminal=require_terminal
    )
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            for record in validated:
                stream.write(encode_network_sensor_record(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def decode_network_sensor_stream(
    payload: bytes,
    *,
    require_terminal: bool = True,
) -> tuple[NetworkSensorRecord, ...]:
    """Decode and validate already-read canonical network JSONL bytes."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    records: list[NetworkSensorRecord] = []
    for number, line in enumerate(payload.splitlines(keepends=True), 1):
        if not line.strip():
            raise NetworkSensorRecordDecodeError(f"blank line at {number}")
        try:
            records.append(decode_network_sensor_record(line))
        except NetworkSensorRecordDecodeError as exc:
            raise NetworkSensorRecordDecodeError(f"{exc} at line {number}") from exc
    return validate_network_sensor_stream(
        records, require_terminal=require_terminal
    )


def read_network_sensor_stream(
    path: Path,
    *,
    require_terminal: bool = True,
) -> tuple[NetworkSensorRecord, ...]:
    """Read one regular file and validate its complete canonical stream."""

    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkSensorRecordDecodeError("stream must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise NetworkSensorRecordDecodeError("cannot read stream") from exc
    return decode_network_sensor_stream(payload, require_terminal=require_terminal)
