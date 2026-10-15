"""Canonical write-once storage for production workload execution evidence."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.production_workload_execution import (
    PRODUCTION_WORKLOAD_EXECUTION_SCHEMA_V01,
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadExecutionValidationError,
    ProductionWorkloadTermination,
)


_FIELDS = {
    "schema_version",
    "run_id",
    "workload_release_sha256",
    "observed_at_utc",
    "termination",
    "exit_code",
    "reason_code",
}


class ProductionWorkloadExecutionDecodeError(ValueError):
    """Raised when execution evidence is invalid or noncanonical."""


class ProductionWorkloadExecutionAlreadyExistsError(FileExistsError):
    """Raised when execution evidence publication would replace a file."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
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


def encode_production_workload_execution_observation(
    value: ProductionWorkloadExecutionObservation,
) -> bytes:
    if not isinstance(value, ProductionWorkloadExecutionObservation):
        raise TypeError("value must be ProductionWorkloadExecutionObservation")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "workload_release_sha256": value.workload_release_sha256,
            "observed_at_utc": _time(value.observed_at_utc),
            "termination": value.termination.value,
            "exit_code": value.exit_code,
            "reason_code": value.reason_code,
        }
    )


def decode_production_workload_execution_observation(
    payload: bytes,
) -> ProductionWorkloadExecutionObservation:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _FIELDS:
            raise ValueError("fields")
        if document["schema_version"] != PRODUCTION_WORKLOAD_EXECUTION_SCHEMA_V01:
            raise ValueError("schema")
        result = ProductionWorkloadExecutionObservation(
            run_id=document["run_id"],
            workload_release_sha256=document["workload_release_sha256"],
            observed_at_utc=_parse_time(document["observed_at_utc"]),
            termination=ProductionWorkloadTermination(document["termination"]),
            exit_code=document["exit_code"],
            reason_code=document["reason_code"],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionWorkloadExecutionValidationError,
    ) as exc:
        raise ProductionWorkloadExecutionDecodeError(
            "production workload execution observation is invalid"
        ) from exc
    if encode_production_workload_execution_observation(result) != payload:
        raise ProductionWorkloadExecutionDecodeError(
            "production workload execution observation is noncanonical"
        )
    return result


def production_workload_execution_observation_sha256(
    value: ProductionWorkloadExecutionObservation,
) -> str:
    return hashlib.sha256(
        encode_production_workload_execution_observation(value)
    ).hexdigest()


def write_production_workload_execution_observation(
    path: Path,
    value: ProductionWorkloadExecutionObservation,
) -> None:
    payload = encode_production_workload_execution_observation(value)
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    except FileExistsError as exc:
        raise ProductionWorkloadExecutionAlreadyExistsError(path) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def read_production_workload_execution_observation(
    path: Path,
) -> ProductionWorkloadExecutionObservation:
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("unsafe")
        payload = path.read_bytes()
    except OSError as exc:
        raise ProductionWorkloadExecutionDecodeError(
            "production workload execution observation is unavailable"
        ) from exc
    return decode_production_workload_execution_observation(payload)
