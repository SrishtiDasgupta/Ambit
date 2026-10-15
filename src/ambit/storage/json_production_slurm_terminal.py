"""Canonical JSON storage for the production Slurm terminal handoff."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from ..schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def encode_production_slurm_terminal_handoff(
    value: ProductionSlurmTerminalHandoff,
) -> bytes:
    if not isinstance(value, ProductionSlurmTerminalHandoff):
        raise TypeError("value must be a ProductionSlurmTerminalHandoff")
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "created_at_utc": _timestamp(value.created_at_utc),
        "job_id": value.job_id,
        "step_id": value.step_id,
        "subject_sha256": value.subject_sha256,
        "workload_release_sha256": value.workload_release_sha256,
        "workload_execution_sha256": value.workload_execution_sha256,
        "slurm_precondition_sha256": value.slurm_precondition_sha256,
        "compatibility_manifest_sha256": value.compatibility_manifest_sha256,
    }
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_production_slurm_terminal_handoff(
    payload: bytes,
) -> ProductionSlurmTerminalHandoff:
    try:
        document = json.loads(payload)
        expected = {
            "schema_version",
            "run_id",
            "created_at_utc",
            "job_id",
            "step_id",
            "subject_sha256",
            "workload_release_sha256",
            "workload_execution_sha256",
            "slurm_precondition_sha256",
            "compatibility_manifest_sha256",
        }
        if not isinstance(document, dict) or set(document) != expected:
            raise ValueError("field set disagrees")
        created = document["created_at_utc"]
        if not isinstance(created, str) or not created.endswith("Z"):
            raise ValueError("created_at_utc is invalid")
        value = ProductionSlurmTerminalHandoff(
            schema_version=document["schema_version"],
            run_id=document["run_id"],
            created_at_utc=datetime.fromisoformat(created[:-1] + "+00:00"),
            job_id=document["job_id"],
            step_id=document["step_id"],
            subject_sha256=document["subject_sha256"],
            workload_release_sha256=document["workload_release_sha256"],
            workload_execution_sha256=document["workload_execution_sha256"],
            slurm_precondition_sha256=document["slurm_precondition_sha256"],
            compatibility_manifest_sha256=document[
                "compatibility_manifest_sha256"
            ],
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("production Slurm terminal handoff is invalid") from exc
    if encode_production_slurm_terminal_handoff(value) != payload:
        raise ValueError("production Slurm terminal handoff is noncanonical")
    return value


def write_production_slurm_terminal_handoff(
    path: Path,
    value: ProductionSlurmTerminalHandoff,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    descriptor = os.open(
        destination,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        payload = encode_production_slurm_terminal_handoff(value)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def read_production_slurm_terminal_handoff(
    path: Path,
) -> ProductionSlurmTerminalHandoff:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("production Slurm terminal handoff is unavailable")
    return decode_production_slurm_terminal_handoff(source.read_bytes())
