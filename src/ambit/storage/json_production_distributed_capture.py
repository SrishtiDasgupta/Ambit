"""Canonical write-once JSON storage for distributed capture contracts."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Union

from ..schemas.production_distributed_capture import (
    PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01,
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedCaptureOutcome,
    ProductionDistributedCaptureValidationError,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
    ProductionDistributedReadiness,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from ..schemas.sensor_bundle import SensorChannel


class ProductionDistributedCaptureDecodeError(ValueError):
    """Raised when a distributed capture document is invalid or noncanonical."""


_PLAN_FIELDS = {
    "schema_version",
    "record_type",
    "run_id",
    "nonce",
    "cluster_name",
    "job_id",
    "expected_nodes",
    "release_sha256",
    "compatibility_manifest_sha256",
    "sensor_bundle_plan_sha256",
    "channel_scopes",
    "created_at_utc",
}

_RECORD_FIELDS = {
    "node-capture-ready": {
        "schema_version", "record_type", "run_id", "nonce", "cluster_name",
        "job_id", "node_name", "boot_id", "job_cgroup_path", "job_cgroup_id",
        "activation_implementation_sha256", "channel_precondition_sha256",
        "ready_at_utc",
    },
    "node-capture-failure": {
        "schema_version", "record_type", "run_id", "nonce", "cluster_name",
        "job_id", "node_name", "boot_id", "reason_code", "evidence_sha256",
        "failed_at_utc",
    },
    "distributed-readiness": {
        "schema_version", "record_type", "run_id", "job_id", "plan_sha256",
        "registration_set_sha256", "expected_nodes", "ready_nodes",
        "missing_nodes", "failed_nodes", "authorized", "failure_codes",
        "assessed_at_utc",
    },
    "distributed-launch-authorization": {
        "schema_version", "record_type", "run_id", "job_id", "plan_sha256",
        "registration_set_sha256", "expected_nodes", "authorized_at_utc",
    },
    "node-capture-terminal": {
        "schema_version", "record_type", "run_id", "job_id", "node_name",
        "boot_id", "evidence_manifest_sha256", "sensor_bundle_outcome_sha256",
        "qualified", "failure_codes", "finished_at_utc",
    },
    "distributed-capture-outcome": {
        "schema_version", "record_type", "run_id", "job_id", "plan_sha256",
        "authorization_sha256", "expected_nodes", "terminal_nodes",
        "missing_nodes", "failed_nodes", "qualified", "failure_codes",
        "finished_at_utc",
    },
}

ProductionDistributedCaptureRecord = Union[
    ProductionNodeCaptureReady,
    ProductionNodeCaptureFailure,
    ProductionDistributedReadiness,
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureTerminal,
    ProductionDistributedCaptureOutcome,
]


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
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


def encode_production_distributed_capture_plan(
    value: ProductionDistributedCapturePlan,
) -> bytes:
    """Encode one exact allocation plan."""

    if not isinstance(value, ProductionDistributedCapturePlan):
        raise TypeError("value must be ProductionDistributedCapturePlan")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "record_type": "distributed-capture-plan",
            "run_id": value.run_id,
            "nonce": value.nonce,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "expected_nodes": list(value.expected_nodes),
            "release_sha256": value.release_sha256,
            "compatibility_manifest_sha256": (
                value.compatibility_manifest_sha256
            ),
            "sensor_bundle_plan_sha256": value.sensor_bundle_plan_sha256,
            "channel_scopes": [
                {"channel": item.channel.value, "scope": item.scope.value}
                for item in value.channel_scopes
            ],
            "created_at_utc": _time(value.created_at_utc),
        }
    )


def decode_production_distributed_capture_plan(
    payload: bytes,
) -> ProductionDistributedCapturePlan:
    """Decode only the canonical v0.1 allocation plan representation."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _PLAN_FIELDS:
            raise ValueError("fields")
        if (
            document["schema_version"]
            != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01
            or document["record_type"] != "distributed-capture-plan"
            or not isinstance(document["expected_nodes"], list)
            or not isinstance(document["channel_scopes"], list)
        ):
            raise ValueError("kind")
        scopes = tuple(
            ProductionDistributedChannelScope(
                channel=SensorChannel(item["channel"]),
                scope=ProductionChannelCaptureScope(item["scope"]),
            )
            for item in document["channel_scopes"]
            if isinstance(item, dict) and set(item) == {"channel", "scope"}
        )
        if len(scopes) != len(document["channel_scopes"]):
            raise ValueError("channel scopes")
        result = ProductionDistributedCapturePlan(
            run_id=document["run_id"],
            nonce=document["nonce"],
            cluster_name=document["cluster_name"],
            job_id=document["job_id"],
            expected_nodes=tuple(document["expected_nodes"]),
            release_sha256=document["release_sha256"],
            compatibility_manifest_sha256=document[
                "compatibility_manifest_sha256"
            ],
            sensor_bundle_plan_sha256=document["sensor_bundle_plan_sha256"],
            channel_scopes=scopes,
            created_at_utc=_parse_time(document["created_at_utc"]),
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionDistributedCaptureValidationError,
    ) as exc:
        raise ProductionDistributedCaptureDecodeError(
            "distributed capture plan is invalid"
        ) from exc
    if encode_production_distributed_capture_plan(result) != payload:
        raise ProductionDistributedCaptureDecodeError(
            "distributed capture plan is noncanonical"
        )
    return result


def production_distributed_capture_sha256(
    value: ProductionDistributedCapturePlan,
) -> str:
    """Return the canonical digest of one distributed capture plan."""

    return hashlib.sha256(
        encode_production_distributed_capture_plan(value)
    ).hexdigest()


def encode_production_distributed_capture_record(
    value: ProductionDistributedCaptureRecord,
) -> bytes:
    """Encode one non-plan distributed lifecycle record canonically."""

    if isinstance(value, ProductionNodeCaptureReady):
        document = {
            "schema_version": value.schema_version,
            "record_type": "node-capture-ready",
            "run_id": value.run_id,
            "nonce": value.nonce,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "node_name": value.node_name,
            "boot_id": value.boot_id,
            "job_cgroup_path": value.job_cgroup_path,
            "job_cgroup_id": value.job_cgroup_id,
            "activation_implementation_sha256": (
                value.activation_implementation_sha256
            ),
            "channel_precondition_sha256": [
                {"channel": channel.value, "sha256": digest}
                for channel, digest in value.channel_precondition_sha256
            ],
            "ready_at_utc": _time(value.ready_at_utc),
        }
    elif isinstance(value, ProductionNodeCaptureFailure):
        document = {
            "schema_version": value.schema_version,
            "record_type": "node-capture-failure",
            "run_id": value.run_id,
            "nonce": value.nonce,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "node_name": value.node_name,
            "boot_id": value.boot_id,
            "reason_code": value.reason_code,
            "evidence_sha256": value.evidence_sha256,
            "failed_at_utc": _time(value.failed_at_utc),
        }
    elif isinstance(value, ProductionDistributedReadiness):
        document = {
            "schema_version": value.schema_version,
            "record_type": "distributed-readiness",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "plan_sha256": value.plan_sha256,
            "registration_set_sha256": value.registration_set_sha256,
            "expected_nodes": list(value.expected_nodes),
            "ready_nodes": list(value.ready_nodes),
            "missing_nodes": list(value.missing_nodes),
            "failed_nodes": list(value.failed_nodes),
            "authorized": value.authorized,
            "failure_codes": list(value.failure_codes),
            "assessed_at_utc": _time(value.assessed_at_utc),
        }
    elif isinstance(value, ProductionDistributedLaunchAuthorization):
        document = {
            "schema_version": value.schema_version,
            "record_type": "distributed-launch-authorization",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "plan_sha256": value.plan_sha256,
            "registration_set_sha256": value.registration_set_sha256,
            "expected_nodes": list(value.expected_nodes),
            "authorized_at_utc": _time(value.authorized_at_utc),
        }
    elif isinstance(value, ProductionNodeCaptureTerminal):
        document = {
            "schema_version": value.schema_version,
            "record_type": "node-capture-terminal",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "node_name": value.node_name,
            "boot_id": value.boot_id,
            "evidence_manifest_sha256": value.evidence_manifest_sha256,
            "sensor_bundle_outcome_sha256": value.sensor_bundle_outcome_sha256,
            "qualified": value.qualified,
            "failure_codes": list(value.failure_codes),
            "finished_at_utc": _time(value.finished_at_utc),
        }
    elif isinstance(value, ProductionDistributedCaptureOutcome):
        document = {
            "schema_version": value.schema_version,
            "record_type": "distributed-capture-outcome",
            "run_id": value.run_id,
            "job_id": value.job_id,
            "plan_sha256": value.plan_sha256,
            "authorization_sha256": value.authorization_sha256,
            "expected_nodes": list(value.expected_nodes),
            "terminal_nodes": list(value.terminal_nodes),
            "missing_nodes": list(value.missing_nodes),
            "failed_nodes": list(value.failed_nodes),
            "qualified": value.qualified,
            "failure_codes": list(value.failure_codes),
            "finished_at_utc": _time(value.finished_at_utc),
        }
    else:
        raise TypeError("value must be a distributed capture record")
    return _canonical(document)


def decode_production_distributed_capture_record(
    payload: bytes,
) -> ProductionDistributedCaptureRecord:
    """Decode one canonical non-plan distributed lifecycle record."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        kind = document.get("record_type") if isinstance(document, dict) else None
        if (
            not isinstance(kind, str)
            or kind not in _RECORD_FIELDS
            or set(document) != _RECORD_FIELDS[kind]
            or document["schema_version"]
            != PRODUCTION_DISTRIBUTED_CAPTURE_SCHEMA_V01
        ):
            raise ValueError("fields")
        if kind == "node-capture-ready":
            preconditions = document["channel_precondition_sha256"]
            if not isinstance(preconditions, list):
                raise ValueError("preconditions")
            parsed = tuple(
                (SensorChannel(item["channel"]), item["sha256"])
                for item in preconditions
                if isinstance(item, dict) and set(item) == {"channel", "sha256"}
            )
            if len(parsed) != len(preconditions):
                raise ValueError("preconditions")
            result: ProductionDistributedCaptureRecord = ProductionNodeCaptureReady(
                run_id=document["run_id"], nonce=document["nonce"],
                cluster_name=document["cluster_name"], job_id=document["job_id"],
                node_name=document["node_name"], boot_id=document["boot_id"],
                job_cgroup_path=document["job_cgroup_path"],
                job_cgroup_id=document["job_cgroup_id"],
                activation_implementation_sha256=document[
                    "activation_implementation_sha256"
                ],
                channel_precondition_sha256=parsed,
                ready_at_utc=_parse_time(document["ready_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "node-capture-failure":
            result = ProductionNodeCaptureFailure(
                run_id=document["run_id"], nonce=document["nonce"],
                cluster_name=document["cluster_name"], job_id=document["job_id"],
                node_name=document["node_name"], boot_id=document["boot_id"],
                reason_code=document["reason_code"],
                evidence_sha256=document["evidence_sha256"],
                failed_at_utc=_parse_time(document["failed_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "distributed-readiness":
            result = ProductionDistributedReadiness(
                run_id=document["run_id"], job_id=document["job_id"],
                plan_sha256=document["plan_sha256"],
                registration_set_sha256=document["registration_set_sha256"],
                expected_nodes=tuple(document["expected_nodes"]),
                ready_nodes=tuple(document["ready_nodes"]),
                missing_nodes=tuple(document["missing_nodes"]),
                failed_nodes=tuple(document["failed_nodes"]),
                authorized=document["authorized"],
                failure_codes=tuple(document["failure_codes"]),
                assessed_at_utc=_parse_time(document["assessed_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "distributed-launch-authorization":
            result = ProductionDistributedLaunchAuthorization(
                run_id=document["run_id"], job_id=document["job_id"],
                plan_sha256=document["plan_sha256"],
                registration_set_sha256=document["registration_set_sha256"],
                expected_nodes=tuple(document["expected_nodes"]),
                authorized_at_utc=_parse_time(document["authorized_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "node-capture-terminal":
            result = ProductionNodeCaptureTerminal(
                run_id=document["run_id"], job_id=document["job_id"],
                node_name=document["node_name"], boot_id=document["boot_id"],
                evidence_manifest_sha256=document["evidence_manifest_sha256"],
                sensor_bundle_outcome_sha256=document[
                    "sensor_bundle_outcome_sha256"
                ],
                qualified=document["qualified"],
                failure_codes=tuple(document["failure_codes"]),
                finished_at_utc=_parse_time(document["finished_at_utc"]),
                schema_version=document["schema_version"],
            )
        else:
            result = ProductionDistributedCaptureOutcome(
                run_id=document["run_id"], job_id=document["job_id"],
                plan_sha256=document["plan_sha256"],
                authorization_sha256=document["authorization_sha256"],
                expected_nodes=tuple(document["expected_nodes"]),
                terminal_nodes=tuple(document["terminal_nodes"]),
                missing_nodes=tuple(document["missing_nodes"]),
                failed_nodes=tuple(document["failed_nodes"]),
                qualified=document["qualified"],
                failure_codes=tuple(document["failure_codes"]),
                finished_at_utc=_parse_time(document["finished_at_utc"]),
                schema_version=document["schema_version"],
            )
    except (
        KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError,
        ProductionDistributedCaptureValidationError,
    ) as exc:
        raise ProductionDistributedCaptureDecodeError(
            "distributed capture record is invalid"
        ) from exc
    if encode_production_distributed_capture_record(result) != payload:
        raise ProductionDistributedCaptureDecodeError(
            "distributed capture record is noncanonical"
        )
    return result


def production_distributed_capture_record_sha256(
    value: ProductionDistributedCaptureRecord,
) -> str:
    return hashlib.sha256(
        encode_production_distributed_capture_record(value)
    ).hexdigest()


def _write(path: Path, payload: bytes) -> None:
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


def write_production_distributed_capture_plan(
    path: Path, value: ProductionDistributedCapturePlan
) -> None:
    """Publish one allocation plan without replacement."""

    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError("path must be absolute")
    _write(path, encode_production_distributed_capture_plan(value))


def write_production_distributed_capture_record(
    path: Path, value: ProductionDistributedCaptureRecord
) -> None:
    """Publish one lifecycle record without replacement."""

    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError("path must be absolute")
    _write(path, encode_production_distributed_capture_record(value))
