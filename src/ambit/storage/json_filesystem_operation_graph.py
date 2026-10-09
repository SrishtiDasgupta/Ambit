"""Canonical JSON storage for filesystem resource and operation graph input."""

from __future__ import annotations

import base64
import binascii
import json
import os
import tempfile
from pathlib import Path

from ..schemas.filesystem_operation_graph import (
    FILESYSTEM_OPERATION_GRAPH_SCHEMA_V01,
    FilesystemOperationAssertion,
    FilesystemOperationGraphProjection,
    FilesystemResourceIdentityStrength,
    FilesystemResourceVertex,
)
from ..schemas.filesystem_operation_records import (
    CanonicalFilesystemOperation,
    FilesystemOperationResource,
)
from ..schemas.filesystem_process_bindings import FilesystemProcessBindingStatus
from ..schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemObjectIdentity,
    FilesystemObjectReference,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
)


class FilesystemOperationGraphDecodeError(ValueError):
    """Raised when a graph projection is invalid or noncanonical."""


def _binary(value: bytes | None) -> dict[str, str] | None:
    if value is None:
        return None
    return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}


def _parse_binary(value: object) -> bytes | None:
    if value is None:
        return None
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


def _resource_data(value: FilesystemOperationResource) -> dict[str, object]:
    reference = value.reference
    identity = reference.object_identity
    return {
        "observed_identity": value.observed_identity,
        "canonical_identity": value.canonical_identity,
        "reference": {
            "role": reference.role.value,
            "path": {
                "resolution": reference.path.resolution.value,
                "path": _binary(reference.path.path),
                "dirfd": reference.path.dirfd,
                "truncated": reference.path.truncated,
            },
            "object_identity": (
                {
                    "mount_namespace_inode": identity.mount_namespace_inode,
                    "mount_id": identity.mount_id,
                    "device_major": identity.device_major,
                    "device_minor": identity.device_minor,
                    "inode": identity.inode,
                }
                if identity is not None
                else None
            ),
        },
    }


def _parse_resource(value: object) -> FilesystemOperationResource:
    if not isinstance(value, dict) or set(value) != {
        "observed_identity", "canonical_identity", "reference"
    }:
        raise ValueError("resource")
    reference = value["reference"]
    if not isinstance(reference, dict) or set(reference) != {
        "role", "path", "object_identity"
    }:
        raise ValueError("reference")
    path = reference["path"]
    if not isinstance(path, dict) or set(path) != {
        "resolution", "path", "dirfd", "truncated"
    }:
        raise ValueError("path")
    identity_data = reference["object_identity"]
    identity = None
    if identity_data is not None:
        fields = {
            "mount_namespace_inode", "mount_id", "device_major", "device_minor", "inode"
        }
        if not isinstance(identity_data, dict) or set(identity_data) != fields:
            raise ValueError("object identity")
        identity = FilesystemObjectIdentity(
            identity_data["mount_namespace_inode"],
            identity_data["mount_id"],
            identity_data["device_major"],
            identity_data["device_minor"],
            identity_data["inode"],
        )
    return FilesystemOperationResource(
        observed_identity=value["observed_identity"],
        canonical_identity=value["canonical_identity"],
        reference=FilesystemObjectReference(
            role=FilesystemReferenceRole(reference["role"]),
            path=FilesystemPathObservation(
                resolution=FilesystemPathResolution(path["resolution"]),
                path=_parse_binary(path["path"]),
                dirfd=path["dirfd"],
                truncated=path["truncated"],
            ),
            object_identity=identity,
        ),
    )


def _data(value: FilesystemOperationGraphProjection) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "source_operation_stream_sha256": value.source_operation_stream_sha256,
        "source_binding_set_sha256": value.source_binding_set_sha256,
        "resources": [
            {
                "vertex_id": item.vertex_id,
                "resource": _resource_data(item.resource),
                "identity_strength": item.identity_strength.value,
                "supporting_operation_record_ids": list(
                    item.supporting_operation_record_ids
                ),
            }
            for item in value.resources
        ],
        "assertions": [
            {
                "assertion_id": item.assertion_id,
                "operation_record_id": item.operation_record_id,
                "operation_source_sequence": item.operation_source_sequence,
                "observed_monotonic_time_ns": item.observed_monotonic_time_ns,
                "operation": item.operation.value,
                "outcome": item.outcome.value,
                "native_errno": item.native_errno,
                "access_modes": [mode.value for mode in item.access_modes],
                "binding_status": item.binding_status.value,
                "process_vertex_id": item.process_vertex_id,
                "task_vertex_id": item.task_vertex_id,
                "resource_vertex_id": item.resource_vertex_id,
                "supporting_process_sequences": list(
                    item.supporting_process_sequences
                ),
            }
            for item in value.assertions
        ],
    }


def encode_filesystem_operation_graph_projection(
    value: FilesystemOperationGraphProjection,
) -> bytes:
    if not isinstance(value, FilesystemOperationGraphProjection):
        raise TypeError("value must be FilesystemOperationGraphProjection")
    return (
        json.dumps(
            _data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def decode_filesystem_operation_graph_projection(
    payload: bytes,
) -> FilesystemOperationGraphProjection:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = json.loads(payload)
        if not isinstance(root, dict) or set(root) != {
            "schema_version", "run_id", "source_operation_stream_sha256",
            "source_binding_set_sha256", "resources", "assertions"
        } or root["schema_version"] != FILESYSTEM_OPERATION_GRAPH_SCHEMA_V01:
            raise ValueError("root")
        if not isinstance(root["resources"], list) or not isinstance(root["assertions"], list):
            raise ValueError("arrays")
        resources = []
        for item in root["resources"]:
            if not isinstance(item, dict) or set(item) != {
                "vertex_id", "resource", "identity_strength",
                "supporting_operation_record_ids"
            } or not isinstance(item["supporting_operation_record_ids"], list):
                raise ValueError("resource vertex")
            resources.append(
                FilesystemResourceVertex(
                    item["vertex_id"],
                    _parse_resource(item["resource"]),
                    FilesystemResourceIdentityStrength(item["identity_strength"]),
                    tuple(item["supporting_operation_record_ids"]),
                )
            )
        assertion_fields = {
            "assertion_id", "operation_record_id", "operation_source_sequence",
            "observed_monotonic_time_ns", "operation", "outcome", "native_errno",
            "access_modes", "binding_status", "process_vertex_id", "task_vertex_id",
            "resource_vertex_id", "supporting_process_sequences"
        }
        assertions = []
        for item in root["assertions"]:
            if not isinstance(item, dict) or set(item) != assertion_fields:
                raise ValueError("assertion")
            if not isinstance(item["access_modes"], list) or not isinstance(
                item["supporting_process_sequences"], list
            ):
                raise ValueError("assertion arrays")
            assertions.append(
                FilesystemOperationAssertion(
                    assertion_id=item["assertion_id"],
                    operation_record_id=item["operation_record_id"],
                    operation_source_sequence=item["operation_source_sequence"],
                    observed_monotonic_time_ns=item["observed_monotonic_time_ns"],
                    operation=CanonicalFilesystemOperation(item["operation"]),
                    outcome=FilesystemOperationOutcome(item["outcome"]),
                    native_errno=item["native_errno"],
                    access_modes=tuple(FilesystemAccessMode(x) for x in item["access_modes"]),
                    binding_status=FilesystemProcessBindingStatus(item["binding_status"]),
                    process_vertex_id=item["process_vertex_id"],
                    task_vertex_id=item["task_vertex_id"],
                    resource_vertex_id=item["resource_vertex_id"],
                    supporting_process_sequences=tuple(item["supporting_process_sequences"]),
                )
            )
        result = FilesystemOperationGraphProjection(
            run_id=root["run_id"],
            source_operation_stream_sha256=root["source_operation_stream_sha256"],
            source_binding_set_sha256=root["source_binding_set_sha256"],
            resources=tuple(resources),
            assertions=tuple(assertions),
            schema_version=root["schema_version"],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise FilesystemOperationGraphDecodeError(
            "filesystem operation graph projection is invalid"
        ) from exc
    if encode_filesystem_operation_graph_projection(result) != payload:
        raise FilesystemOperationGraphDecodeError(
            "filesystem operation graph projection is not canonical"
        )
    return result


def write_filesystem_operation_graph_projection(
    path: Path, value: FilesystemOperationGraphProjection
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
            stream.write(encode_filesystem_operation_graph_projection(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_filesystem_operation_graph_projection(
    path: Path,
) -> FilesystemOperationGraphProjection:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise FilesystemOperationGraphDecodeError(
            "graph projection must be a regular file"
        )
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise FilesystemOperationGraphDecodeError("cannot read graph projection") from exc
    return decode_filesystem_operation_graph_projection(payload)
