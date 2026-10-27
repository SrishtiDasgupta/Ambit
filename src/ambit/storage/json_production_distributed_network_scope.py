"""Canonical JSON codec for distributed exact-step network scope records."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.production_distributed_network_scope import (
    PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01,
    ProductionDistributedNetworkScopeAdmission,
    ProductionDistributedNetworkScopeValidationError,
    ProductionNetworkStepRegistration,
)


class ProductionDistributedNetworkScopeDecodeError(ValueError):
    """Raised when a network scope document is invalid or noncanonical."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    if result.tzinfo is None or result.utcoffset() != timezone.utc.utcoffset(result):
        raise ValueError("time")
    return result


def encode_production_distributed_network_scope_record(
    value: ProductionNetworkStepRegistration
    | ProductionDistributedNetworkScopeAdmission,
) -> bytes:
    """Encode one v0.1 network scope record canonically."""

    if isinstance(value, ProductionNetworkStepRegistration):
        document = {
            "schema_version": value.schema_version,
            "record_type": "network-step-registration",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "node_name": value.node_name,
            "boot_id": value.boot_id,
            "step_cgroup_path": value.step_cgroup_path,
            "step_cgroup_id": value.step_cgroup_id,
            "local_task_count": value.local_task_count,
            "subject_identity_sha256": value.subject_identity_sha256,
            "registered_at_utc": _time(value.registered_at_utc),
        }
    elif isinstance(value, ProductionDistributedNetworkScopeAdmission):
        document = {
            "schema_version": value.schema_version,
            "record_type": "distributed-network-scope-admission",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "plan_sha256": value.plan_sha256,
            "expected_nodes": list(value.expected_nodes),
            "registered_nodes": list(value.registered_nodes),
            "registration_set_sha256": value.registration_set_sha256,
            "scope_mode": value.scope_mode,
            "admitted_at_utc": _time(value.admitted_at_utc),
        }
    else:
        raise TypeError("value must be a distributed network scope record")
    return _canonical(document)


def decode_production_distributed_network_scope_record(
    payload: bytes,
) -> ProductionNetworkStepRegistration | ProductionDistributedNetworkScopeAdmission:
    """Decode only an exact canonical v0.1 network scope record."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        kind = document.get("record_type") if isinstance(document, dict) else None
        common = {"schema_version", "record_type", "run_id", "job_id", "step_id"}
        if (
            document.get("schema_version")
            != PRODUCTION_DISTRIBUTED_NETWORK_SCOPE_SCHEMA_V01
        ):
            raise ValueError("schema")
        if kind == "network-step-registration":
            if set(document) != common | {
                "node_name", "boot_id", "step_cgroup_path", "step_cgroup_id",
                "local_task_count", "subject_identity_sha256", "registered_at_utc",
            }:
                raise ValueError("fields")
            result: ProductionNetworkStepRegistration | ProductionDistributedNetworkScopeAdmission = (
                ProductionNetworkStepRegistration(
                    run_id=document["run_id"],
                    job_id=document["job_id"],
                    step_id=document["step_id"],
                    node_name=document["node_name"],
                    boot_id=document["boot_id"],
                    step_cgroup_path=document["step_cgroup_path"],
                    step_cgroup_id=document["step_cgroup_id"],
                    local_task_count=document["local_task_count"],
                    subject_identity_sha256=document["subject_identity_sha256"],
                    registered_at_utc=_parse_time(document["registered_at_utc"]),
                    schema_version=document["schema_version"],
                )
            )
        elif kind == "distributed-network-scope-admission":
            if set(document) != common | {
                "plan_sha256", "expected_nodes", "registered_nodes",
                "registration_set_sha256", "scope_mode", "admitted_at_utc",
            } or not isinstance(document["expected_nodes"], list) or not isinstance(
                document["registered_nodes"], list
            ):
                raise ValueError("fields")
            result = ProductionDistributedNetworkScopeAdmission(
                run_id=document["run_id"],
                job_id=document["job_id"],
                step_id=document["step_id"],
                plan_sha256=document["plan_sha256"],
                expected_nodes=tuple(document["expected_nodes"]),
                registered_nodes=tuple(document["registered_nodes"]),
                registration_set_sha256=document["registration_set_sha256"],
                scope_mode=document["scope_mode"],
                admitted_at_utc=_parse_time(document["admitted_at_utc"]),
                schema_version=document["schema_version"],
            )
        else:
            raise ValueError("record type")
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionDistributedNetworkScopeValidationError,
    ) as exc:
        raise ProductionDistributedNetworkScopeDecodeError(
            "distributed network scope record is invalid"
        ) from exc
    if encode_production_distributed_network_scope_record(result) != payload:
        raise ProductionDistributedNetworkScopeDecodeError(
            "distributed network scope record is noncanonical"
        )
    return result


def write_production_distributed_network_scope_record(
    path: Path,
    value: ProductionNetworkStepRegistration
    | ProductionDistributedNetworkScopeAdmission,
) -> None:
    """Publish one canonical record without replacement."""

    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError("path must be absolute")
    payload = encode_production_distributed_network_scope_record(value)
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
