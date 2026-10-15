"""Canonical write-once storage for the production workload barrier."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.production_runtime_subject import (
    ProductionRuntimeSubjectValidationError,
)
from ..schemas.production_workload_barrier import (
    PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01,
    ProductionChannelPrecondition,
    ProductionWorkloadBarrierValidationError,
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
)
from ..schemas.sensor_bundle import SensorChannel
from .json_production_runtime_subject import (
    ProductionRuntimeSubjectDecodeError,
    decode_production_runtime_subject,
    encode_production_runtime_subject,
)


class ProductionWorkloadBarrierDecodeError(ValueError):
    """Raised when a barrier document is invalid or noncanonical."""


class ProductionWorkloadBarrierAlreadyExistsError(FileExistsError):
    """Raised when a barrier publication would replace a file."""


_READY_FIELDS = {
    "schema_version",
    "record_type",
    "run_id",
    "nonce",
    "created_at_utc",
    "subject",
    "sif_sha256",
    "command_argv_sha256",
}
_RELEASE_FIELDS = {
    "schema_version",
    "record_type",
    "run_id",
    "nonce",
    "created_at_utc",
    "subject_sha256",
    "compatibility_epoch_id",
    "compatibility_manifest_sha256",
    "sif_sha256",
    "command_argv",
    "command_argv_sha256",
    "channel_preconditions",
}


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
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("time")
    return parsed


def _subject_document(value: object) -> object:
    if not isinstance(value, dict):
        raise ValueError("subject")
    return decode_production_runtime_subject(_canonical(value))


def encode_production_workload_ready(value: ProductionWorkloadReady) -> bytes:
    if not isinstance(value, ProductionWorkloadReady):
        raise TypeError("value must be ProductionWorkloadReady")
    subject = json.loads(encode_production_runtime_subject(value.subject))
    return _canonical(
        {
            "schema_version": value.schema_version,
            "record_type": "workload-ready",
            "run_id": value.run_id,
            "nonce": value.nonce,
            "created_at_utc": _time(value.created_at_utc),
            "subject": subject,
            "sif_sha256": value.sif_sha256,
            "command_argv_sha256": value.command_argv_sha256,
        }
    )


def decode_production_workload_ready(payload: bytes) -> ProductionWorkloadReady:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _READY_FIELDS:
            raise ValueError("fields")
        if (
            document["schema_version"] != PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01
            or document["record_type"] != "workload-ready"
        ):
            raise ValueError("kind")
        result = ProductionWorkloadReady(
            run_id=document["run_id"],
            nonce=document["nonce"],
            created_at_utc=_parse_time(document["created_at_utc"]),
            subject=_subject_document(document["subject"]),
            sif_sha256=document["sif_sha256"],
            command_argv_sha256=document["command_argv_sha256"],
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionRuntimeSubjectDecodeError,
        ProductionRuntimeSubjectValidationError,
        ProductionWorkloadBarrierValidationError,
    ) as exc:
        raise ProductionWorkloadBarrierDecodeError(
            "production workload-ready document is invalid"
        ) from exc
    if encode_production_workload_ready(result) != payload:
        raise ProductionWorkloadBarrierDecodeError(
            "production workload-ready document is noncanonical"
        )
    return result


def encode_production_workload_release(value: ProductionWorkloadRelease) -> bytes:
    if not isinstance(value, ProductionWorkloadRelease):
        raise TypeError("value must be ProductionWorkloadRelease")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "record_type": "workload-release",
            "run_id": value.run_id,
            "nonce": value.nonce,
            "created_at_utc": _time(value.created_at_utc),
            "subject_sha256": value.subject_sha256,
            "compatibility_epoch_id": value.compatibility_epoch_id,
            "compatibility_manifest_sha256": (
                value.compatibility_manifest_sha256
            ),
            "sif_sha256": value.sif_sha256,
            "command_argv": list(value.command_argv),
            "command_argv_sha256": value.command_argv_sha256,
            "channel_preconditions": [
                {
                    "channel": item.channel.value,
                    "evidence_sha256": item.evidence_sha256,
                }
                for item in value.channel_preconditions
            ],
        }
    )


def decode_production_workload_release(payload: bytes) -> ProductionWorkloadRelease:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _RELEASE_FIELDS:
            raise ValueError("fields")
        if (
            document["schema_version"] != PRODUCTION_WORKLOAD_BARRIER_SCHEMA_V01
            or document["record_type"] != "workload-release"
            or not isinstance(document["command_argv"], list)
            or not isinstance(document["channel_preconditions"], list)
        ):
            raise ValueError("kind")
        preconditions = tuple(
            ProductionChannelPrecondition(
                channel=SensorChannel(item["channel"]),
                evidence_sha256=item["evidence_sha256"],
            )
            for item in document["channel_preconditions"]
            if isinstance(item, dict)
            and set(item) == {"channel", "evidence_sha256"}
        )
        if len(preconditions) != len(document["channel_preconditions"]):
            raise ValueError("preconditions")
        result = ProductionWorkloadRelease(
            run_id=document["run_id"],
            nonce=document["nonce"],
            created_at_utc=_parse_time(document["created_at_utc"]),
            subject_sha256=document["subject_sha256"],
            compatibility_epoch_id=document["compatibility_epoch_id"],
            compatibility_manifest_sha256=document[
                "compatibility_manifest_sha256"
            ],
            sif_sha256=document["sif_sha256"],
            command_argv=tuple(document["command_argv"]),
            command_argv_sha256=document["command_argv_sha256"],
            channel_preconditions=preconditions,
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionWorkloadBarrierValidationError,
    ) as exc:
        raise ProductionWorkloadBarrierDecodeError(
            "production workload-release document is invalid"
        ) from exc
    if encode_production_workload_release(result) != payload:
        raise ProductionWorkloadBarrierDecodeError(
            "production workload-release document is noncanonical"
        )
    return result


def _write(path: Path, payload: bytes) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise ProductionWorkloadBarrierAlreadyExistsError(destination)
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
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        os.close(descriptor)


def write_production_workload_ready(path: Path, value: ProductionWorkloadReady) -> None:
    _write(path, encode_production_workload_ready(value))


def write_production_workload_release(
    path: Path, value: ProductionWorkloadRelease
) -> None:
    _write(path, encode_production_workload_release(value))


def _read(path: Path) -> bytes:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise OSError("unsafe")
        return source.read_bytes()
    except OSError as exc:
        raise ProductionWorkloadBarrierDecodeError(
            "cannot read production workload barrier"
        ) from exc


def read_production_workload_ready(path: Path) -> ProductionWorkloadReady:
    return decode_production_workload_ready(_read(path))


def read_production_workload_release(path: Path) -> ProductionWorkloadRelease:
    return decode_production_workload_release(_read(path))
