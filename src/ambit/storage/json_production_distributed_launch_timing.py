"""Canonical write-once storage for distributed launch timing evidence."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from datetime import datetime
from pathlib import Path

from ..schemas.production_distributed_launch_timing import (
    PRODUCTION_DISTRIBUTED_LAUNCH_TIMING_SCHEMA_V01,
    ProductionDistributedLaunchTiming,
    ProductionDistributedLaunchTimingMilestone,
    ProductionDistributedLaunchTimingValidationError,
)


class ProductionDistributedLaunchTimingDecodeError(ValueError):
    """Raised when timing evidence is unsafe, changed, or noncanonical."""


_MAX_TIMING_BYTES = 1024 * 1024


def _sha256(value: object) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ProductionDistributedLaunchTimingDecodeError(
            "expected timing digest is invalid"
        )
    return value


_FIELDS = {
    "schema_version", "run_id", "job_id", "step_id", "role", "node_name",
    "expected_nodes", "readiness_delivered_nodes",
    "authorization_delivered_nodes", "readiness_timeout_seconds",
    "authorization_timeout_seconds", "milestones", "disposition",
    "terminal_stage", "reason_code", "started_at_utc", "completed_at_utc",
}


def _document(value: ProductionDistributedLaunchTiming) -> dict:
    return {
        "authorization_delivered_nodes": list(
            value.authorization_delivered_nodes
        ),
        "authorization_timeout_seconds": value.authorization_timeout_seconds,
        "completed_at_utc": value.completed_at_utc.isoformat().replace(
            "+00:00", "Z"
        ),
        "disposition": value.disposition,
        "expected_nodes": list(value.expected_nodes),
        "job_id": value.job_id,
        "milestones": [
            {
                "elapsed_monotonic_ns": item.elapsed_monotonic_ns,
                "name": item.name,
            }
            for item in value.milestones
        ],
        "node_name": value.node_name,
        "readiness_delivered_nodes": list(value.readiness_delivered_nodes),
        "readiness_timeout_seconds": value.readiness_timeout_seconds,
        "reason_code": value.reason_code,
        "role": value.role,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "started_at_utc": value.started_at_utc.isoformat().replace(
            "+00:00", "Z"
        ),
        "step_id": value.step_id,
        "terminal_stage": value.terminal_stage,
    }


def encode_production_distributed_launch_timing(
    value: ProductionDistributedLaunchTiming,
) -> bytes:
    if not isinstance(value, ProductionDistributedLaunchTiming):
        raise TypeError("value must be distributed launch timing evidence")
    return (
        json.dumps(_document(value), sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def decode_production_distributed_launch_timing(
    payload: bytes,
) -> ProductionDistributedLaunchTiming:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document) != _FIELDS
            or document["schema_version"]
            != PRODUCTION_DISTRIBUTED_LAUNCH_TIMING_SCHEMA_V01
            or not isinstance(document["milestones"], list)
        ):
            raise ValueError("fields")
        milestones = tuple(
            ProductionDistributedLaunchTimingMilestone(**item)
            for item in document["milestones"]
            if isinstance(item, dict)
            and set(item) == {"name", "elapsed_monotonic_ns"}
        )
        if len(milestones) != len(document["milestones"]):
            raise ValueError("milestones")
        result = ProductionDistributedLaunchTiming(
            **{
                **document,
                "expected_nodes": tuple(document["expected_nodes"]),
                "readiness_delivered_nodes": tuple(
                    document["readiness_delivered_nodes"]
                ),
                "authorization_delivered_nodes": tuple(
                    document["authorization_delivered_nodes"]
                ),
                "milestones": milestones,
                "started_at_utc": datetime.fromisoformat(
                    document["started_at_utc"].replace("Z", "+00:00")
                ),
                "completed_at_utc": datetime.fromisoformat(
                    document["completed_at_utc"].replace("Z", "+00:00")
                ),
            }
        )
    except (
        KeyError, TypeError, ValueError, UnicodeDecodeError,
        ProductionDistributedLaunchTimingValidationError,
    ) as exc:
        raise ProductionDistributedLaunchTimingDecodeError(
            "distributed launch timing evidence is invalid"
        ) from exc
    if encode_production_distributed_launch_timing(result) != payload:
        raise ProductionDistributedLaunchTimingDecodeError(
            "distributed launch timing evidence is noncanonical"
        )
    return result


def write_production_distributed_launch_timing(
    path: Path, value: ProductionDistributedLaunchTiming
) -> str:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
    ):
        raise ValueError("timing destination is invalid")
    payload = encode_production_distributed_launch_timing(value)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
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
    return hashlib.sha256(payload).hexdigest()


def load_production_distributed_launch_timing(
    path: Path, *, expected_sha256: str, trusted_uid: int
) -> ProductionDistributedLaunchTiming:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or isinstance(trusted_uid, bool)
        or not isinstance(trusted_uid, int)
        or trusted_uid < 0
    ):
        raise ProductionDistributedLaunchTimingDecodeError(
            "timing evidence request is invalid"
        )
    expected = _sha256(expected_sha256)
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if before.st_size < 1 or before.st_size > _MAX_TIMING_BYTES:
            raise OSError("unsafe size")
        payload = b"".join(iter(lambda: os.read(descriptor, 65536), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedLaunchTimingDecodeError(
            "timing evidence is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_mode, value.st_uid,
        value.st_size, value.st_mtime_ns, value.st_ctime_ns,
    )
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_uid != trusted_uid
        or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        or identity(before) != identity(after)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected
    ):
        raise ProductionDistributedLaunchTimingDecodeError(
            "timing evidence identity disagrees"
        )
    return decode_production_distributed_launch_timing(payload)
