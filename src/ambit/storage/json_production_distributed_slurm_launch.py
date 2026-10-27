"""Canonical JSON for Slurm task-fork and launch-authorization records."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.production_distributed_slurm_launch import (
    PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01,
    ProductionDistributedSlurmLaunchValidationError,
    ProductionSlurmNodeTaskAuthorization,
    ProductionSlurmTaskForkObservation,
)


class ProductionDistributedSlurmLaunchDecodeError(ValueError):
    """Raised for invalid or noncanonical launch records."""


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    if result.tzinfo is None or result.utcoffset() != timezone.utc.utcoffset(result):
        raise ValueError("time")
    return result


def encode_production_distributed_slurm_launch_record(
    value: ProductionSlurmTaskForkObservation
    | ProductionSlurmNodeTaskAuthorization,
) -> bytes:
    """Encode one exact canonical launch record."""

    if isinstance(value, ProductionSlurmTaskForkObservation):
        document = {
            "schema_version": value.schema_version,
            "record_type": "task-fork-observation",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "node_name": value.node_name,
            "local_task_id": value.local_task_id,
            "task_pid": value.task_pid,
            "boot_id": value.boot_id,
            "process_start_ticks": value.process_start_ticks,
            "step_cgroup_path": value.step_cgroup_path,
            "step_cgroup_id": value.step_cgroup_id,
            "process_lifetime_identity_sha256": (
                value.process_lifetime_identity_sha256
            ),
            "observed_at_utc": _time(value.observed_at_utc),
        }
    elif isinstance(value, ProductionSlurmNodeTaskAuthorization):
        document = {
            "schema_version": value.schema_version,
            "record_type": "node-task-authorization",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "node_name": value.node_name,
            "local_task_id": value.local_task_id,
            "task_pid": value.task_pid,
            "step_cgroup_id": value.step_cgroup_id,
            "process_lifetime_identity_sha256": (
                value.process_lifetime_identity_sha256
            ),
            "plan_sha256": value.plan_sha256,
            "allocation_authorization_sha256": (
                value.allocation_authorization_sha256
            ),
            "network_scope_admission_sha256": (
                value.network_scope_admission_sha256
            ),
            "task_fork_set_sha256": value.task_fork_set_sha256,
            "authorized_at_utc": _time(value.authorized_at_utc),
        }
    else:
        raise TypeError("value must be a Slurm launch record")
    return _canonical(document)


def decode_production_distributed_slurm_launch_record(
    payload: bytes,
) -> ProductionSlurmTaskForkObservation | ProductionSlurmNodeTaskAuthorization:
    """Decode only an exact canonical v0.1 launch record."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or document.get("schema_version")
            != PRODUCTION_DISTRIBUTED_SLURM_LAUNCH_SCHEMA_V01
        ):
            raise ValueError("schema")
        common = {
            "schema_version", "record_type", "run_id", "job_id", "step_id",
            "node_name", "local_task_id", "task_pid", "step_cgroup_id",
            "process_lifetime_identity_sha256",
        }
        kind = document.get("record_type")
        if kind == "task-fork-observation":
            if set(document) != common | {
                "boot_id", "process_start_ticks", "step_cgroup_path",
                "observed_at_utc",
            }:
                raise ValueError("fields")
            result: ProductionSlurmTaskForkObservation | ProductionSlurmNodeTaskAuthorization = ProductionSlurmTaskForkObservation(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                local_task_id=document["local_task_id"], task_pid=document["task_pid"],
                boot_id=document["boot_id"],
                process_start_ticks=document["process_start_ticks"],
                step_cgroup_path=document["step_cgroup_path"],
                step_cgroup_id=document["step_cgroup_id"],
                process_lifetime_identity_sha256=document["process_lifetime_identity_sha256"],
                observed_at_utc=_parse_time(document["observed_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "node-task-authorization":
            if set(document) != common | {
                "plan_sha256", "allocation_authorization_sha256",
                "network_scope_admission_sha256", "task_fork_set_sha256",
                "authorized_at_utc",
            }:
                raise ValueError("fields")
            result = ProductionSlurmNodeTaskAuthorization(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                local_task_id=document["local_task_id"], task_pid=document["task_pid"],
                step_cgroup_id=document["step_cgroup_id"],
                process_lifetime_identity_sha256=document["process_lifetime_identity_sha256"],
                plan_sha256=document["plan_sha256"],
                allocation_authorization_sha256=document["allocation_authorization_sha256"],
                network_scope_admission_sha256=document["network_scope_admission_sha256"],
                task_fork_set_sha256=document["task_fork_set_sha256"],
                authorized_at_utc=_parse_time(document["authorized_at_utc"]),
                schema_version=document["schema_version"],
            )
        else:
            raise ValueError("record type")
    except (
        AttributeError, KeyError, TypeError, ValueError, UnicodeDecodeError,
        json.JSONDecodeError, ProductionDistributedSlurmLaunchValidationError,
    ) as exc:
        raise ProductionDistributedSlurmLaunchDecodeError(
            "distributed Slurm launch record is invalid"
        ) from exc
    if encode_production_distributed_slurm_launch_record(result) != payload:
        raise ProductionDistributedSlurmLaunchDecodeError(
            "distributed Slurm launch record is noncanonical"
        )
    return result


def write_production_distributed_slurm_launch_record(
    path: Path,
    value: ProductionSlurmTaskForkObservation
    | ProductionSlurmNodeTaskAuthorization,
) -> None:
    """Publish one root-owned hook record without replacement."""

    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError("path must be absolute")
    payload = encode_production_distributed_slurm_launch_record(value)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
