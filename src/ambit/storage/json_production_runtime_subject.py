"""Canonical write-once JSON for a production runtime subject."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from ..schemas.production_runtime_subject import (
    PRODUCTION_RUNTIME_SUBJECT_SCHEMA_V01,
    ProductionRuntimeSubject,
    ProductionRuntimeSubjectValidationError,
)


class ProductionRuntimeSubjectDecodeError(ValueError):
    """Raised when runtime-subject JSON is invalid or noncanonical."""


class ProductionRuntimeSubjectAlreadyExistsError(FileExistsError):
    """Raised when publication would replace an existing path."""


_FIELDS = {
    "schema_version",
    "run_id",
    "cluster_name",
    "job_id",
    "step_id",
    "node_name",
    "boot_id",
    "pid",
    "tgid",
    "process_start_ticks",
    "cgroup_path",
    "cgroup_id",
    "executable_sha256",
    "process_lifetime_identity",
}


def encode_production_runtime_subject(value: ProductionRuntimeSubject) -> bytes:
    if not isinstance(value, ProductionRuntimeSubject):
        raise TypeError("value must be a ProductionRuntimeSubject")
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "run_id": value.run_id,
                "cluster_name": value.cluster_name,
                "job_id": value.job_id,
                "step_id": value.step_id,
                "node_name": value.node_name,
                "boot_id": value.boot_id,
                "pid": value.pid,
                "tgid": value.tgid,
                "process_start_ticks": value.process_start_ticks,
                "cgroup_path": value.cgroup_path,
                "cgroup_id": value.cgroup_id,
                "executable_sha256": value.executable_sha256,
                "process_lifetime_identity": value.process_lifetime_identity,
            },
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def production_runtime_subject_sha256(value: ProductionRuntimeSubject) -> str:
    return hashlib.sha256(encode_production_runtime_subject(value)).hexdigest()


def decode_production_runtime_subject(payload: bytes) -> ProductionRuntimeSubject:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _FIELDS:
            raise ValueError("fields")
        if document["schema_version"] != PRODUCTION_RUNTIME_SUBJECT_SCHEMA_V01:
            raise ValueError("schema")
        result = ProductionRuntimeSubject(
            run_id=document["run_id"],
            cluster_name=document["cluster_name"],
            job_id=document["job_id"],
            step_id=document["step_id"],
            node_name=document["node_name"],
            boot_id=document["boot_id"],
            pid=document["pid"],
            tgid=document["tgid"],
            process_start_ticks=document["process_start_ticks"],
            cgroup_path=document["cgroup_path"],
            cgroup_id=document["cgroup_id"],
            executable_sha256=document["executable_sha256"],
            process_lifetime_identity=document["process_lifetime_identity"],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionRuntimeSubjectValidationError,
    ) as exc:
        raise ProductionRuntimeSubjectDecodeError(
            "production runtime subject is invalid"
        ) from exc
    if encode_production_runtime_subject(result) != payload:
        raise ProductionRuntimeSubjectDecodeError(
            "production runtime subject is noncanonical"
        )
    return result


def write_production_runtime_subject(
    path: Path, value: ProductionRuntimeSubject
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise ProductionRuntimeSubjectAlreadyExistsError(destination)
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
            stream.write(encode_production_runtime_subject(value))
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        os.close(descriptor)


def read_production_runtime_subject(path: Path) -> ProductionRuntimeSubject:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise OSError("unsafe")
        payload = source.read_bytes()
    except OSError as exc:
        raise ProductionRuntimeSubjectDecodeError(
            "cannot read production runtime subject"
        ) from exc
    return decode_production_runtime_subject(payload)
