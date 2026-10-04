"""Canonical JSON storage for Slurm snapshot sidecars."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from ..schemas.slurm_snapshot import (
    SLURM_SNAPSHOT_SCHEMA_V01,
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotResult,
    SlurmSnapshotValidationError,
)


class SlurmSnapshotDecodeError(SlurmSnapshotValidationError):
    """Raised when a snapshot sidecar does not satisfy its exact schema."""


_FIELDS = {
    "schema_version", "snapshot_id", "run_id", "kind", "cluster_name",
    "job_id", "step_id", "command_argv", "timeout_seconds", "slurm_version", "collector_host",
    "started_at_utc", "finished_at_utc", "command_status", "exit_code",
    "payload_disposition", "record_count", "match_count", "warning_count",
    "error_count", "stdout_relative_path", "stdout_sha256",
    "stdout_size_bytes", "stderr_relative_path", "stderr_sha256",
    "stderr_size_bytes",
}


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise SlurmSnapshotDecodeError(f"{field} must be canonical UTC text")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise SlurmSnapshotDecodeError(f"{field} is invalid") from exc
    if _timestamp(parsed) != value:
        raise SlurmSnapshotDecodeError(f"{field} is not canonical")
    return parsed


def _to_data(value: SlurmSnapshotResult) -> dict[str, Any]:
    if not isinstance(value, SlurmSnapshotResult):
        raise TypeError("value must be a SlurmSnapshotResult")
    return {
        "schema_version": value.schema_version,
        "snapshot_id": value.snapshot_id,
        "run_id": value.run_id,
        "kind": value.kind.value,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "command_argv": list(value.command_argv),
        "timeout_seconds": value.timeout_seconds,
        "slurm_version": value.slurm_version,
        "collector_host": value.collector_host,
        "started_at_utc": _timestamp(value.started_at_utc),
        "finished_at_utc": _timestamp(value.finished_at_utc),
        "command_status": value.command_status.value,
        "exit_code": value.exit_code,
        "payload_disposition": (
            value.payload_disposition.value
            if value.payload_disposition is not None else None
        ),
        "record_count": value.record_count,
        "match_count": value.match_count,
        "warning_count": value.warning_count,
        "error_count": value.error_count,
        "stdout_relative_path": value.stdout_relative_path,
        "stdout_sha256": value.stdout_sha256,
        "stdout_size_bytes": value.stdout_size_bytes,
        "stderr_relative_path": value.stderr_relative_path,
        "stderr_sha256": value.stderr_sha256,
        "stderr_size_bytes": value.stderr_size_bytes,
    }


def _from_data(value: object) -> SlurmSnapshotResult:
    if not isinstance(value, Mapping) or set(value) != _FIELDS:
        raise SlurmSnapshotDecodeError(
            "snapshot sidecar contains missing or unknown fields"
        )
    if value["schema_version"] != SLURM_SNAPSHOT_SCHEMA_V01:
        raise SlurmSnapshotDecodeError("unsupported snapshot schema")
    argv = value["command_argv"]
    if not isinstance(argv, list):
        raise SlurmSnapshotDecodeError("command_argv must be an array")
    try:
        disposition = value["payload_disposition"]
        return SlurmSnapshotResult(
            schema_version=value["schema_version"],
            snapshot_id=value["snapshot_id"],
            run_id=value["run_id"],
            kind=SlurmSnapshotKind(value["kind"]),
            cluster_name=value["cluster_name"],
            job_id=value["job_id"],
            step_id=value["step_id"],
            command_argv=tuple(argv),
            timeout_seconds=value["timeout_seconds"],
            slurm_version=value["slurm_version"],
            collector_host=value["collector_host"],
            started_at_utc=_parse_timestamp(value["started_at_utc"], "started_at_utc"),
            finished_at_utc=_parse_timestamp(value["finished_at_utc"], "finished_at_utc"),
            command_status=SlurmCommandStatus(value["command_status"]),
            exit_code=value["exit_code"],
            payload_disposition=(
                SlurmPayloadDisposition(disposition)
                if disposition is not None else None
            ),
            record_count=value["record_count"],
            match_count=value["match_count"],
            warning_count=value["warning_count"],
            error_count=value["error_count"],
            stdout_relative_path=value["stdout_relative_path"],
            stdout_sha256=value["stdout_sha256"],
            stdout_size_bytes=value["stdout_size_bytes"],
            stderr_relative_path=value["stderr_relative_path"],
            stderr_sha256=value["stderr_sha256"],
            stderr_size_bytes=value["stderr_size_bytes"],
        )
    except SlurmSnapshotValidationError:
        raise
    except (TypeError, ValueError) as exc:
        raise SlurmSnapshotDecodeError(
            f"snapshot sidecar violates its schema: {exc}"
        ) from exc


def write_slurm_snapshot_result(path: Path, value: SlurmSnapshotResult) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            _to_data(value), allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")
    descriptor = os.open(
        destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def read_slurm_snapshot_result(path: Path) -> SlurmSnapshotResult:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SlurmSnapshotDecodeError(f"invalid JSON in {path}") from exc
    return _from_data(value)
