"""Canonical write-once JSON for pilot process-parent reconciliation."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..pilot_process_parent_reconciliation import (
    PILOT_PROCESS_PARENT_RECONCILIATION_SCHEMA_V01,
    PilotProcessParentReconciliation,
    PilotProcessParentReconciliationError,
    ProcessParentSupportStatus,
    ReconciledProcessParentRelationship,
    UnresolvedProcessSpawnSource,
)
from ..pilot_task_process_projection import ProjectionEndpointBindingStatus


class PilotProcessParentReconciliationDecodeError(ValueError):
    """Raised when reconciliation JSON is invalid or noncanonical."""


def _data(value: PilotProcessParentReconciliation) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "boot_id": value.boot_id,
        "source_projection_sha256": value.source_projection_sha256,
        "source_process_spawn_count": value.source_process_spawn_count,
        "source_verified_parent_link_count": value.source_verified_parent_link_count,
        "relationships": [{
            "parent_process_vertex_id": item.parent_process_vertex_id,
            "child_process_vertex_id": item.child_process_vertex_id,
            "parent_tgid": item.parent_tgid,
            "child_tgid": item.child_tgid,
            "support_status": item.support_status.value,
            "endpoint_binding_status": item.endpoint_binding_status.value,
            "ebpf_source_sequences": list(item.ebpf_source_sequences),
            "snapshot_relation_roles": list(item.snapshot_relation_roles),
        } for item in value.relationships],
        "unresolved_process_spawns": [{
            "source_sequence": item.source_sequence,
            "child_process_vertex_id": item.child_process_vertex_id,
            "child_tgid": item.child_tgid,
        } for item in value.unresolved_process_spawns],
    }


def encode_pilot_process_parent_reconciliation(
    value: PilotProcessParentReconciliation,
) -> bytes:
    if not isinstance(value, PilotProcessParentReconciliation):
        raise TypeError("value must be PilotProcessParentReconciliation")
    return (
        json.dumps(
            _data(value),
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def decode_pilot_process_parent_reconciliation(
    payload: bytes,
) -> PilotProcessParentReconciliation:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = _exact(json.loads(payload), {
            "schema_version", "run_id", "boot_id", "source_projection_sha256",
            "source_process_spawn_count", "source_verified_parent_link_count",
            "relationships", "unresolved_process_spawns",
        })
        if data["schema_version"] != PILOT_PROCESS_PARENT_RECONCILIATION_SCHEMA_V01:
            raise ValueError("schema")
        relationships = tuple(
            ReconciledProcessParentRelationship(
                item["parent_process_vertex_id"],
                item["child_process_vertex_id"],
                item["parent_tgid"],
                item["child_tgid"],
                ProcessParentSupportStatus(item["support_status"]),
                ProjectionEndpointBindingStatus(item["endpoint_binding_status"]),
                tuple(item["ebpf_source_sequences"]),
                tuple(item["snapshot_relation_roles"]),
            )
            for raw in data["relationships"]
            for item in [_exact(raw, {
                "parent_process_vertex_id", "child_process_vertex_id",
                "parent_tgid", "child_tgid", "support_status",
                "endpoint_binding_status", "ebpf_source_sequences",
                "snapshot_relation_roles",
            })]
        )
        unresolved = tuple(
            UnresolvedProcessSpawnSource(
                item["source_sequence"],
                item["child_process_vertex_id"],
                item["child_tgid"],
            )
            for raw in data["unresolved_process_spawns"]
            for item in [_exact(raw, {
                "source_sequence", "child_process_vertex_id", "child_tgid",
            })]
        )
        value = PilotProcessParentReconciliation(
            data["run_id"],
            data["boot_id"],
            data["source_projection_sha256"],
            relationships,
            unresolved,
            data["source_process_spawn_count"],
            data["source_verified_parent_link_count"],
            data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, PilotProcessParentReconciliationError) as exc:
        raise PilotProcessParentReconciliationDecodeError(
            "process-parent reconciliation is invalid"
        ) from exc
    if encode_pilot_process_parent_reconciliation(value) != payload:
        raise PilotProcessParentReconciliationDecodeError(
            "process-parent reconciliation is not canonical"
        )
    return value


def write_pilot_process_parent_reconciliation(
    path: Path,
    value: PilotProcessParentReconciliation,
) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_pilot_process_parent_reconciliation(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_process_parent_reconciliation(
    path: Path,
) -> PilotProcessParentReconciliation:
    try:
        payload = Path(path).read_bytes()
    except OSError as exc:
        raise PilotProcessParentReconciliationDecodeError(
            "cannot read process-parent reconciliation"
        ) from exc
    return decode_pilot_process_parent_reconciliation(payload)
