"""Canonical JSONL for live executable descriptor handoff evidence."""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Iterable
from typing import Union

from ..schemas.trusted_executable_handoff import (
    TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01,
    TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02,
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
    TrustedExecutableHandoffValidationError,
)


class TrustedExecutableHandoffCodecError(ValueError):
    """Raised when handoff JSONL is noncanonical or incomplete."""


TrustedExecutableHandoffRecord = Union[
    TrustedExecutableHandoffContext,
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffTerminal,
]


def _bytes(value: bytes) -> dict[str, str]:
    return {
        "data": base64.b64encode(value).decode("ascii"),
        "encoding": "base64",
    }


def _decode_bytes(value: object) -> bytes:
    if (
        not isinstance(value, dict)
        or set(value) != {"data", "encoding"}
        or value.get("encoding") != "base64"
        or not isinstance(value.get("data"), str)
    ):
        raise TrustedExecutableHandoffCodecError(
            "descriptor path encoding is invalid"
        )
    try:
        result = base64.b64decode(value["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TrustedExecutableHandoffCodecError(
            "descriptor path encoding is invalid"
        ) from exc
    if base64.b64encode(result).decode("ascii") != value["data"]:
        raise TrustedExecutableHandoffCodecError(
            "descriptor path encoding is noncanonical"
        )
    return result


def _record(value: TrustedExecutableHandoffRecord) -> dict[str, object]:
    if isinstance(value, TrustedExecutableHandoffContext):
        kind = "context"
        payload = {
            "boot_id": value.boot_id,
            "producer_instance_id": value.producer_instance_id,
            "run_id": value.run_id,
            "scope_match": value.scope_match,
            "source_host": value.source_host,
            "target_cgroup_path": value.target_cgroup_path,
            "trust_domain": value.trust_domain,
            "watched_mounts": list(value.watched_mounts),
        }
        if value.schema_version == TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02:
            payload["mark_scope"] = value.mark_scope
    elif isinstance(value, TrustedExecutableHandleObservation):
        kind = "observation"
        payload = {
            "caller_cgroup_id": value.caller_cgroup_id,
            "caller_cgroup_path": value.caller_cgroup_path,
            "caller_tgid": value.caller_tgid,
            "caller_start_ticks": value.caller_start_ticks,
            "ctime_ns": value.ctime_ns,
            "device_major": value.device_major,
            "device_minor": value.device_minor,
            "event_sequence": value.event_sequence,
            "executable_sha256": value.executable_sha256,
            "file_size": value.file_size,
            "inode": value.inode,
            "inode_generation": value.inode_generation,
            "mount_id": value.mount_id,
            "mount_namespace_inode": value.mount_namespace_inode,
            "observed_boot_ns": value.observed_boot_ns,
            "observed_descriptor_path": _bytes(
                value.observed_descriptor_path
            ),
            "producer_instance_id": value.producer_instance_id,
            "response": value.response,
        }
    elif isinstance(value, TrustedExecutableHandoffTerminal):
        kind = "terminal"
        payload = {
            field: (
                getattr(value, field).value
                if field == "status"
                else getattr(value, field)
            )
            for field in (
                "allow_responses",
                "deny_responses",
                "digests_succeeded",
                "error_code",
                "events_received",
                "observation_failures",
                "observations_written",
                "permission_events",
                "producer_instance_id",
                "queue_overflows",
                "response_failures",
                "runtime_failures",
                "scope_failures",
                "scope_matched",
                "scope_unmatched",
                "status",
                "unexpected_events",
            )
        }
    else:
        raise TrustedExecutableHandoffCodecError(
            "executable handoff record type is invalid"
        )
    return {
        "payload": payload,
        "record_kind": kind,
        "schema_version": value.schema_version,
    }


def encode_trusted_executable_handoff_record(
    value: TrustedExecutableHandoffRecord,
) -> bytes:
    try:
        return (
            json.dumps(
                _record(value),
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode()
    except (TypeError, ValueError) as exc:
        raise TrustedExecutableHandoffCodecError(
            "executable handoff record is not encodable"
        ) from exc


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise TrustedExecutableHandoffCodecError(f"{label} fields are invalid")
    return value


def decode_trusted_executable_handoff_record(
    line: bytes,
) -> TrustedExecutableHandoffRecord:
    try:
        if not isinstance(line, bytes) or not line.endswith(b"\n"):
            raise ValueError("line")
        outer = json.loads(line)
        outer = _exact(
            outer,
            {"payload", "record_kind", "schema_version"},
            "handoff record",
        )
        schema = outer["schema_version"]
        if schema not in (TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01, TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02):
            raise ValueError("schema")
        kind = outer["record_kind"]
        payload = outer["payload"]
        if kind == "context":
            data = _exact(
                payload,
                {
                    "boot_id",
                    "producer_instance_id",
                    "run_id",
                    "scope_match",
                    "source_host",
                    "target_cgroup_path",
                    "trust_domain",
                    "watched_mounts",
                } | ({"mark_scope"} if schema == TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02 else set()),
                "handoff context",
            )
            value: TrustedExecutableHandoffRecord = (
                TrustedExecutableHandoffContext(
                    schema_version=schema,
                    mark_scope=data.get("mark_scope", "mount"),
                    run_id=data["run_id"],
                    source_host=data["source_host"],
                    boot_id=data["boot_id"],
                    producer_instance_id=data["producer_instance_id"],
                    target_cgroup_path=data["target_cgroup_path"],
                    scope_match=data["scope_match"],
                    watched_mounts=tuple(data["watched_mounts"]),
                    trust_domain=data["trust_domain"],
                )
            )
        elif kind == "observation":
            fields = {
                "caller_cgroup_id",
                "caller_cgroup_path",
                "caller_tgid",
                "caller_start_ticks",
                "ctime_ns",
                "device_major",
                "device_minor",
                "event_sequence",
                "executable_sha256",
                "file_size",
                "inode",
                "inode_generation",
                "mount_id",
                "mount_namespace_inode",
                "observed_boot_ns",
                "observed_descriptor_path",
                "producer_instance_id",
                "response",
            }
            data = _exact(payload, fields, "handoff observation")
            value = TrustedExecutableHandleObservation(
                schema_version=schema,
                producer_instance_id=data["producer_instance_id"],
                event_sequence=data["event_sequence"],
                observed_boot_ns=data["observed_boot_ns"],
                caller_tgid=data["caller_tgid"],
                caller_start_ticks=data["caller_start_ticks"],
                caller_cgroup_path=data["caller_cgroup_path"],
                caller_cgroup_id=data["caller_cgroup_id"],
                mount_namespace_inode=data["mount_namespace_inode"],
                mount_id=data["mount_id"],
                device_major=data["device_major"],
                device_minor=data["device_minor"],
                inode=data["inode"],
                inode_generation=data["inode_generation"],
                file_size=data["file_size"],
                ctime_ns=data["ctime_ns"],
                observed_descriptor_path=_decode_bytes(
                    data["observed_descriptor_path"]
                ),
                executable_sha256=data["executable_sha256"],
                response=data["response"],
            )
        elif kind == "terminal":
            fields = {
                "allow_responses",
                "deny_responses",
                "digests_succeeded",
                "error_code",
                "events_received",
                "observation_failures",
                "observations_written",
                "permission_events",
                "producer_instance_id",
                "queue_overflows",
                "response_failures",
                "runtime_failures",
                "scope_failures",
                "scope_matched",
                "scope_unmatched",
                "status",
                "unexpected_events",
            }
            data = _exact(payload, fields, "handoff terminal")
            value = TrustedExecutableHandoffTerminal(
                schema_version=schema,
                producer_instance_id=data["producer_instance_id"],
                status=TrustedExecutableHandoffStatus(data["status"]),
                events_received=data["events_received"],
                permission_events=data["permission_events"],
                queue_overflows=data["queue_overflows"],
                unexpected_events=data["unexpected_events"],
                scope_matched=data["scope_matched"],
                scope_unmatched=data["scope_unmatched"],
                scope_failures=data["scope_failures"],
                digests_succeeded=data["digests_succeeded"],
                observations_written=data["observations_written"],
                observation_failures=data["observation_failures"],
                allow_responses=data["allow_responses"],
                deny_responses=data["deny_responses"],
                response_failures=data["response_failures"],
                runtime_failures=data["runtime_failures"],
                error_code=data["error_code"],
            )
        else:
            raise ValueError("kind")
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        TrustedExecutableHandoffValidationError,
    ) as exc:
        raise TrustedExecutableHandoffCodecError(
            "executable handoff record is invalid"
        ) from exc
    if encode_trusted_executable_handoff_record(value) != line:
        raise TrustedExecutableHandoffCodecError(
            "executable handoff record is noncanonical"
        )
    return value


def encode_trusted_executable_handoff_stream(
    records: Iterable[TrustedExecutableHandoffRecord],
) -> bytes:
    return b"".join(encode_trusted_executable_handoff_record(item) for item in records)


def decode_trusted_executable_handoff_stream(
    payload: bytes,
) -> tuple[TrustedExecutableHandoffRecord, ...]:
    if not isinstance(payload, bytes) or not payload:
        raise TrustedExecutableHandoffCodecError(
            "executable handoff stream is empty"
        )
    records = tuple(
        decode_trusted_executable_handoff_record(line)
        for line in payload.splitlines(keepends=True)
    )
    if (
        len(records) < 2
        or not isinstance(records[0], TrustedExecutableHandoffContext)
        or not isinstance(records[-1], TrustedExecutableHandoffTerminal)
        or any(
            not isinstance(item, TrustedExecutableHandleObservation)
            for item in records[1:-1]
        )
    ):
        raise TrustedExecutableHandoffCodecError(
            "executable handoff stream ordering is invalid"
        )
    context = records[0]
    terminal = records[-1]
    assert isinstance(context, TrustedExecutableHandoffContext)
    assert isinstance(terminal, TrustedExecutableHandoffTerminal)
    observations = records[1:-1]
    def in_scope(item: TrustedExecutableHandleObservation) -> bool:
        return item.caller_cgroup_path == context.target_cgroup_path or (
            context.scope_match == "target_and_descendants"
            and item.caller_cgroup_path.startswith(
                context.target_cgroup_path + "/"
            )
        )

    if (
        any(item.schema_version != context.schema_version for item in records)
        or terminal.producer_instance_id != context.producer_instance_id
        or terminal.observations_written != len(observations)
        or any(
            item.producer_instance_id != context.producer_instance_id
            for item in observations
            if isinstance(item, TrustedExecutableHandleObservation)
        )
        or any(
            item.event_sequence > terminal.events_received or not in_scope(item)
            for item in observations
            if isinstance(item, TrustedExecutableHandleObservation)
        )
        or tuple(
            item.event_sequence
            for item in observations
            if isinstance(item, TrustedExecutableHandleObservation)
        )
        != tuple(
            sorted(
                {
                    item.event_sequence
                    for item in observations
                    if isinstance(item, TrustedExecutableHandleObservation)
                }
            )
        )
    ):
        raise TrustedExecutableHandoffCodecError(
            "executable handoff stream accounting disagrees"
        )
    return records
