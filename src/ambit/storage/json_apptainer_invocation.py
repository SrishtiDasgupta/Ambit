"""Canonical JSON storage for production Apptainer invocation observations."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..schemas.apptainer_invocation import (
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
    APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
    ApptainerInvocationObservation,
    ApptainerInvocationObservationError,
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)


class ApptainerInvocationObservationDecodeError(ValueError):
    """Raised when invocation observation JSON is invalid or noncanonical."""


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
    "worker_process_identity",
    "worker_task_identity",
    "worker_exec_sequence",
    "worker_executable_path",
    "process_identity_strength",
    "worker_binding",
    "source_invocation_manifest_sha256",
    "source_process_projection_sha256",
    "source_evidence_schema",
    "source_process_projection_schema",
}


def encode_apptainer_invocation_observation(
    value: ApptainerInvocationObservation,
) -> bytes:
    if not isinstance(value, ApptainerInvocationObservation):
        raise TypeError("value must be an ApptainerInvocationObservation")
    return (
        json.dumps(
            {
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
                "worker_process_identity": value.worker_process_identity,
                "worker_task_identity": value.worker_task_identity,
                "worker_exec_sequence": value.worker_exec_sequence,
                "worker_executable_path": value.worker_executable_path,
                "process_identity_strength": value.process_identity_strength.value,
                "worker_binding": value.worker_binding.value,
                "source_invocation_manifest_sha256": (
                    value.source_invocation_manifest_sha256
                ),
                "source_process_projection_sha256": (
                    value.source_process_projection_sha256
                ),
                "source_evidence_schema": value.source_evidence_schema,
                "source_process_projection_schema": (
                    value.source_process_projection_schema
                ),
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_apptainer_invocation_observation(
    payload: bytes,
) -> ApptainerInvocationObservation:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        value = json.loads(payload)
        if not isinstance(value, dict) or set(value) != _FIELDS:
            raise ValueError("fields")
        if value["schema_version"] not in {
            APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V01,
            APPTAINER_INVOCATION_OBSERVATION_SCHEMA_V02,
        }:
            raise ValueError("schema")
        result = ApptainerInvocationObservation(
            run_id=value["run_id"],
            cluster_name=value["cluster_name"],
            job_id=value["job_id"],
            step_id=value["step_id"],
            node_name=value["node_name"],
            invocation_ordinal=value["invocation_ordinal"],
            invocation_identity=value["invocation_identity"],
            sif_sha256=value["sif_sha256"],
            command_argv_sha256=value["command_argv_sha256"],
            witness_process_identity=value["witness_process_identity"],
            worker_process_identity=value["worker_process_identity"],
            worker_task_identity=value["worker_task_identity"],
            worker_exec_sequence=value["worker_exec_sequence"],
            worker_executable_path=value["worker_executable_path"],
            process_identity_strength=ApptainerProcessIdentityStrength(
                value["process_identity_strength"]
            ),
            worker_binding=ApptainerWorkerBindingKind(value["worker_binding"]),
            source_invocation_manifest_sha256=value[
                "source_invocation_manifest_sha256"
            ],
            source_process_projection_sha256=value[
                "source_process_projection_sha256"
            ],
            source_evidence_schema=value["source_evidence_schema"],
            source_process_projection_schema=value[
                "source_process_projection_schema"
            ],
            schema_version=value["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        UnicodeDecodeError,
        ApptainerInvocationObservationError,
    ) as exc:
        raise ApptainerInvocationObservationDecodeError(
            "Apptainer invocation observation is invalid"
        ) from exc
    if encode_apptainer_invocation_observation(result) != payload:
        raise ApptainerInvocationObservationDecodeError(
            "Apptainer invocation observation is noncanonical"
        )
    return result


def write_apptainer_invocation_observation(
    path: Path, value: ApptainerInvocationObservation
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor = os.open(
        destination,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(encode_apptainer_invocation_observation(value))
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        os.close(descriptor)


def read_apptainer_invocation_observation(
    path: Path,
) -> ApptainerInvocationObservation:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise OSError("unsafe")
        payload = source.read_bytes()
    except OSError as exc:
        raise ApptainerInvocationObservationDecodeError(
            "cannot read Apptainer invocation observation"
        ) from exc
    return decode_apptainer_invocation_observation(payload)
