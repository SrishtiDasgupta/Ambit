"""Canonical write-once JSON for network-to-process binding sets."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..schemas.network_process_bindings import (
    NETWORK_PROCESS_BINDING_SCHEMA_V01,
    NetworkProcessBinding,
    NetworkProcessBindingSet,
    NetworkProcessBindingStatus,
)


class NetworkProcessBindingDecodeError(ValueError):
    """Raised when a network binding set is malformed or noncanonical."""


def _data(value: NetworkProcessBindingSet) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "boot_id": value.boot_id,
        "source_operation_stream_sha256": value.source_operation_stream_sha256,
        "source_process_projection_sha256": value.source_process_projection_sha256,
        "source_process_stream_sha256": value.source_process_stream_sha256,
        "bindings": [
            {
                "operation_record_id": item.operation_record_id,
                "operation_source_sequence": item.operation_source_sequence,
                "operation_boot_ns": item.operation_boot_ns,
                "initiator_observed_identity": item.initiator_observed_identity,
                "boot_id": item.boot_id,
                "tgid": item.tgid,
                "tid": item.tid,
                "status": item.status.value,
                "process_vertex_id": item.process_vertex_id,
                "task_vertex_id": item.task_vertex_id,
                "candidate_process_vertex_ids": list(item.candidate_process_vertex_ids),
                "supporting_process_sequences": list(item.supporting_process_sequences),
                "reason": item.reason,
            }
            for item in value.bindings
        ],
    }


def encode_network_process_binding_set(value: NetworkProcessBindingSet) -> bytes:
    if not isinstance(value, NetworkProcessBindingSet):
        raise TypeError("value must be NetworkProcessBindingSet")
    return (
        json.dumps(
            _data(value), allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")


def decode_network_process_binding_set(payload: bytes) -> NetworkProcessBindingSet:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = json.loads(payload)
        fields = {
            "schema_version", "run_id", "boot_id",
            "source_operation_stream_sha256", "source_process_projection_sha256",
            "source_process_stream_sha256", "bindings",
        }
        if not isinstance(root, dict) or set(root) != fields:
            raise ValueError("root fields")
        if root["schema_version"] != NETWORK_PROCESS_BINDING_SCHEMA_V01:
            raise ValueError("schema")
        if not isinstance(root["bindings"], list):
            raise ValueError("bindings")
        item_fields = {
            "operation_record_id", "operation_source_sequence", "operation_boot_ns",
            "initiator_observed_identity", "boot_id", "tgid", "tid", "status",
            "process_vertex_id", "task_vertex_id", "candidate_process_vertex_ids",
            "supporting_process_sequences", "reason",
        }
        bindings = []
        for item in root["bindings"]:
            if not isinstance(item, dict) or set(item) != item_fields:
                raise ValueError("binding fields")
            if not isinstance(item["candidate_process_vertex_ids"], list) or not isinstance(
                item["supporting_process_sequences"], list
            ):
                raise ValueError("binding arrays")
            bindings.append(NetworkProcessBinding(
                operation_record_id=item["operation_record_id"],
                operation_source_sequence=item["operation_source_sequence"],
                operation_boot_ns=item["operation_boot_ns"],
                initiator_observed_identity=item["initiator_observed_identity"],
                boot_id=item["boot_id"],
                tgid=item["tgid"],
                tid=item["tid"],
                status=NetworkProcessBindingStatus(item["status"]),
                process_vertex_id=item["process_vertex_id"],
                task_vertex_id=item["task_vertex_id"],
                candidate_process_vertex_ids=tuple(item["candidate_process_vertex_ids"]),
                supporting_process_sequences=tuple(item["supporting_process_sequences"]),
                reason=item["reason"],
            ))
        result = NetworkProcessBindingSet(
            run_id=root["run_id"],
            boot_id=root["boot_id"],
            source_operation_stream_sha256=root["source_operation_stream_sha256"],
            source_process_projection_sha256=root["source_process_projection_sha256"],
            source_process_stream_sha256=root["source_process_stream_sha256"],
            bindings=tuple(bindings),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise NetworkProcessBindingDecodeError(
            "network process binding set is invalid"
        ) from exc
    if encode_network_process_binding_set(result) != payload:
        raise NetworkProcessBindingDecodeError(
            "network process binding set is not canonical"
        )
    return result


def write_network_process_binding_set(path: Path, value: NetworkProcessBindingSet) -> None:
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
            stream.write(encode_network_process_binding_set(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_network_process_binding_set(path: Path) -> NetworkProcessBindingSet:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise NetworkProcessBindingDecodeError("binding set must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise NetworkProcessBindingDecodeError("cannot read binding set") from exc
    return decode_network_process_binding_set(payload)
