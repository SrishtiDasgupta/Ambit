"""Canonical JSON for a source-bound Apptainer invocation projection."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..pilot_apptainer_invocation_projection import (
    PILOT_APPTAINER_INVOCATION_PROJECTION_SCHEMA_V01,
    PilotApptainerInvocationProjection,
    PilotApptainerInvocationProjectionError,
)
from ..pilot_task_process_projection import (
    ProjectionEndpointBindingStatus,
    ProjectionIdentityStatus,
)


class PilotApptainerInvocationProjectionDecodeError(ValueError):
    """Raised when invocation-projection JSON is invalid or noncanonical."""


_FIELDS = {
    "schema_version",
    "run_id",
    "cluster_name",
    "job_id",
    "step_id",
    "node_name",
    "invocation_ordinal",
    "invocation_identity",
    "sif_sha256",
    "command_argv_sha256",
    "witness_process_identity",
    "worker_process_vertex_id",
    "worker_task_vertex_id",
    "worker_exec_sequence",
    "worker_executable_path",
    "process_identity_status",
    "endpoint_binding_status",
    "binding_status",
    "source_invocation_manifest_sha256",
    "source_process_projection_sha256",
}


def encode_pilot_apptainer_invocation_projection(
    value: PilotApptainerInvocationProjection,
) -> bytes:
    if not isinstance(value, PilotApptainerInvocationProjection):
        raise TypeError("value must be PilotApptainerInvocationProjection")
    data = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "node_name": value.node_name,
        "invocation_ordinal": value.invocation_ordinal,
        "invocation_identity": value.invocation_identity,
        "sif_sha256": value.sif_sha256,
        "command_argv_sha256": value.command_argv_sha256,
        "witness_process_identity": value.witness_process_identity,
        "worker_process_vertex_id": value.worker_process_vertex_id,
        "worker_task_vertex_id": value.worker_task_vertex_id,
        "worker_exec_sequence": value.worker_exec_sequence,
        "worker_executable_path": value.worker_executable_path,
        "process_identity_status": value.process_identity_status.value,
        "endpoint_binding_status": value.endpoint_binding_status.value,
        "binding_status": value.binding_status,
        "source_invocation_manifest_sha256": (
            value.source_invocation_manifest_sha256
        ),
        "source_process_projection_sha256": (
            value.source_process_projection_sha256
        ),
    }
    return (
        json.dumps(
            data,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def decode_pilot_apptainer_invocation_projection(
    payload: bytes,
) -> PilotApptainerInvocationProjection:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = json.loads(payload)
        if not isinstance(data, dict) or set(data) != _FIELDS:
            raise ValueError("fields")
        if data["schema_version"] != (
            PILOT_APPTAINER_INVOCATION_PROJECTION_SCHEMA_V01
        ):
            raise ValueError("schema")
        result = PilotApptainerInvocationProjection(
            run_id=data["run_id"],
            cluster_name=data["cluster_name"],
            job_id=data["job_id"],
            step_id=data["step_id"],
            node_name=data["node_name"],
            invocation_ordinal=data["invocation_ordinal"],
            invocation_identity=data["invocation_identity"],
            sif_sha256=data["sif_sha256"],
            command_argv_sha256=data["command_argv_sha256"],
            witness_process_identity=data["witness_process_identity"],
            worker_process_vertex_id=data["worker_process_vertex_id"],
            worker_task_vertex_id=data["worker_task_vertex_id"],
            worker_exec_sequence=data["worker_exec_sequence"],
            worker_executable_path=data["worker_executable_path"],
            process_identity_status=ProjectionIdentityStatus(
                data["process_identity_status"]
            ),
            endpoint_binding_status=ProjectionEndpointBindingStatus(
                data["endpoint_binding_status"]
            ),
            binding_status=data["binding_status"],
            source_invocation_manifest_sha256=data[
                "source_invocation_manifest_sha256"
            ],
            source_process_projection_sha256=data[
                "source_process_projection_sha256"
            ],
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, PilotApptainerInvocationProjectionError) as exc:
        raise PilotApptainerInvocationProjectionDecodeError(
            "invocation projection is invalid"
        ) from exc
    if encode_pilot_apptainer_invocation_projection(result) != payload:
        raise PilotApptainerInvocationProjectionDecodeError(
            "invocation projection is not canonical"
        )
    return result


def write_pilot_apptainer_invocation_projection(
    path: Path, value: PilotApptainerInvocationProjection
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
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
            stream.write(encode_pilot_apptainer_invocation_projection(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_apptainer_invocation_projection(
    path: Path,
) -> PilotApptainerInvocationProjection:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise PilotApptainerInvocationProjectionDecodeError(
                "projection must be a regular file"
            )
        payload = source.read_bytes()
    except OSError as exc:
        raise PilotApptainerInvocationProjectionDecodeError(
            "cannot read invocation projection"
        ) from exc
    return decode_pilot_apptainer_invocation_projection(payload)
