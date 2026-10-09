"""Canonical write-once JSON for filesystem production qualification."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from ..schemas.filesystem_sensor_qualification import (
    FilesystemQualificationCampaignOutcome,
    FilesystemQualificationCell,
    FilesystemQualificationDisposition,
    FilesystemQualificationProfile,
    FilesystemQualificationResult,
    FilesystemQualificationResultBinding,
    FilesystemQualificationValidationError,
    FilesystemQualificationWorkloadResult,
)
from ..schemas.filesystem_sensor_records import FilesystemSensorScopeMatch


class FilesystemQualificationDecodeError(ValueError):
    """Raised when qualification JSON is invalid or noncanonical."""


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


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification fields are invalid"
        )
    return value


def encode_filesystem_qualification_cell(value: FilesystemQualificationCell) -> bytes:
    if not isinstance(value, FilesystemQualificationCell):
        raise TypeError("value must be FilesystemQualificationCell")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "profile": value.profile.value,
            "repeat": value.repeat,
            "scope_match": value.scope_match.value,
            "expected_attempts": value.expected_attempts,
            "ring_capacity_bytes": value.ring_capacity_bytes,
            "drain_interval_microseconds": value.drain_interval_microseconds,
        }
    )


def encode_filesystem_qualification_workload(
    value: FilesystemQualificationWorkloadResult,
) -> bytes:
    if not isinstance(value, FilesystemQualificationWorkloadResult):
        raise TypeError("value must be FilesystemQualificationWorkloadResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "profile": value.profile.value,
            "attempts": value.attempts,
            "completed": value.completed,
            "succeeded": value.succeeded,
            "denied": value.denied,
            "failed": value.failed,
            "mismatched": value.mismatched,
            "pid": value.pid,
            "started_monotonic_ns": value.started_monotonic_ns,
            "finished_monotonic_ns": value.finished_monotonic_ns,
        }
    )


def encode_filesystem_qualification_result(
    value: FilesystemQualificationResult,
) -> bytes:
    if not isinstance(value, FilesystemQualificationResult):
        raise TypeError("value must be FilesystemQualificationResult")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "profile": value.profile.value,
            "disposition": value.disposition.value,
            "observed_events": value.observed_events,
            "observed_tgids": value.observed_tgids,
            "observed_tids": value.observed_tids,
            "terminal_status": value.terminal_status,
            "failures": list(value.failures),
        }
    )


def encode_filesystem_qualification_campaign_outcome(
    value: FilesystemQualificationCampaignOutcome,
) -> bytes:
    if not isinstance(value, FilesystemQualificationCampaignOutcome):
        raise TypeError("value must be FilesystemQualificationCampaignOutcome")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "campaign_id": value.campaign_id,
            "node_name": value.node_name,
            "matrix_sha256": value.matrix_sha256,
            "result_bindings": [
                {
                    "cell_id": item.cell_id,
                    "result_sha256": item.result_sha256,
                }
                for item in value.result_bindings
            ],
            "disposition": value.disposition.value,
            "failures": list(value.failures),
        }
    )


def _decode(payload: bytes) -> object:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification JSON is invalid"
        ) from exc


def decode_filesystem_qualification_cell(payload: bytes) -> FilesystemQualificationCell:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "cell_id",
                "profile",
                "repeat",
                "scope_match",
                "expected_attempts",
                "ring_capacity_bytes",
                "drain_interval_microseconds",
            },
        )
        result = FilesystemQualificationCell(
            cell_id=data["cell_id"],
            profile=FilesystemQualificationProfile(data["profile"]),
            repeat=data["repeat"],
            scope_match=FilesystemSensorScopeMatch(data["scope_match"]),
            expected_attempts=data["expected_attempts"],
            ring_capacity_bytes=data["ring_capacity_bytes"],
            drain_interval_microseconds=data["drain_interval_microseconds"],
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, FilesystemQualificationValidationError) as exc:
        if isinstance(exc, FilesystemQualificationDecodeError):
            raise
        raise FilesystemQualificationDecodeError(
            "filesystem qualification cell is invalid"
        ) from exc
    if encode_filesystem_qualification_cell(result) != payload:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification cell is noncanonical"
        )
    return result


def decode_filesystem_qualification_workload(
    payload: bytes,
) -> FilesystemQualificationWorkloadResult:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "profile",
                "attempts",
                "completed",
                "succeeded",
                "denied",
                "failed",
                "mismatched",
                "pid",
                "started_monotonic_ns",
                "finished_monotonic_ns",
            },
        )
        result = FilesystemQualificationWorkloadResult(
            profile=FilesystemQualificationProfile(data["profile"]),
            attempts=data["attempts"],
            completed=data["completed"],
            succeeded=data["succeeded"],
            denied=data["denied"],
            failed=data["failed"],
            mismatched=data["mismatched"],
            pid=data["pid"],
            started_monotonic_ns=data["started_monotonic_ns"],
            finished_monotonic_ns=data["finished_monotonic_ns"],
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, FilesystemQualificationValidationError) as exc:
        if isinstance(exc, FilesystemQualificationDecodeError):
            raise
        raise FilesystemQualificationDecodeError(
            "filesystem qualification workload is invalid"
        ) from exc
    if encode_filesystem_qualification_workload(result) != payload:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification workload is noncanonical"
        )
    return result


def decode_filesystem_qualification_result(
    payload: bytes,
) -> FilesystemQualificationResult:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "cell_id",
                "profile",
                "disposition",
                "observed_events",
                "observed_tgids",
                "observed_tids",
                "terminal_status",
                "failures",
            },
        )
        failures = data["failures"]
        if not isinstance(failures, list):
            raise FilesystemQualificationDecodeError(
                "filesystem qualification failures are invalid"
            )
        result = FilesystemQualificationResult(
            cell_id=data["cell_id"],
            profile=FilesystemQualificationProfile(data["profile"]),
            disposition=FilesystemQualificationDisposition(data["disposition"]),
            observed_events=data["observed_events"],
            observed_tgids=data["observed_tgids"],
            observed_tids=data["observed_tids"],
            terminal_status=data["terminal_status"],
            failures=tuple(failures),
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, FilesystemQualificationValidationError) as exc:
        if isinstance(exc, FilesystemQualificationDecodeError):
            raise
        raise FilesystemQualificationDecodeError(
            "filesystem qualification result is invalid"
        ) from exc
    if encode_filesystem_qualification_result(result) != payload:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification result is noncanonical"
        )
    return result


def decode_filesystem_qualification_campaign_outcome(
    payload: bytes,
) -> FilesystemQualificationCampaignOutcome:
    try:
        data = _exact(
            _decode(payload),
            {
                "schema_version",
                "campaign_id",
                "node_name",
                "matrix_sha256",
                "result_bindings",
                "disposition",
                "failures",
            },
        )
        raw_bindings = data["result_bindings"]
        failures = data["failures"]
        if not isinstance(raw_bindings, list) or not isinstance(failures, list):
            raise FilesystemQualificationDecodeError(
                "filesystem qualification campaign lists are invalid"
            )
        bindings = tuple(
            FilesystemQualificationResultBinding(
                cell_id=_exact(item, {"cell_id", "result_sha256"})["cell_id"],
                result_sha256=item["result_sha256"],
            )
            for item in raw_bindings
        )
        result = FilesystemQualificationCampaignOutcome(
            campaign_id=data["campaign_id"],
            node_name=data["node_name"],
            matrix_sha256=data["matrix_sha256"],
            result_bindings=bindings,
            disposition=FilesystemQualificationDisposition(data["disposition"]),
            failures=tuple(failures),
            schema_version=data["schema_version"],
        )
    except (KeyError, TypeError, ValueError, FilesystemQualificationValidationError) as exc:
        if isinstance(exc, FilesystemQualificationDecodeError):
            raise
        raise FilesystemQualificationDecodeError(
            "filesystem qualification campaign outcome is invalid"
        ) from exc
    if encode_filesystem_qualification_campaign_outcome(result) != payload:
        raise FilesystemQualificationDecodeError(
            "filesystem qualification campaign outcome is noncanonical"
        )
    return result


def filesystem_qualification_cell_sha256(value: FilesystemQualificationCell) -> str:
    return hashlib.sha256(encode_filesystem_qualification_cell(value)).hexdigest()


def _write_once(path: Path, payload: bytes) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise FilesystemQualificationDecodeError(
            "qualification parent must be a real directory"
        )
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _read(path: Path) -> bytes:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise FilesystemQualificationDecodeError(
            "qualification artifact must be a regular file"
        )
    try:
        return source.read_bytes()
    except OSError as exc:
        raise FilesystemQualificationDecodeError(
            "qualification artifact cannot be read"
        ) from exc


def write_filesystem_qualification_cell(
    path: Path, value: FilesystemQualificationCell
) -> None:
    _write_once(path, encode_filesystem_qualification_cell(value))


def write_filesystem_qualification_result(
    path: Path, value: FilesystemQualificationResult
) -> None:
    _write_once(path, encode_filesystem_qualification_result(value))


def write_filesystem_qualification_campaign_outcome(
    path: Path, value: FilesystemQualificationCampaignOutcome
) -> None:
    _write_once(path, encode_filesystem_qualification_campaign_outcome(value))


def read_filesystem_qualification_cell(path: Path) -> FilesystemQualificationCell:
    return decode_filesystem_qualification_cell(_read(path))


def read_filesystem_qualification_workload(
    path: Path,
) -> FilesystemQualificationWorkloadResult:
    return decode_filesystem_qualification_workload(_read(path))


def read_filesystem_qualification_result(path: Path) -> FilesystemQualificationResult:
    return decode_filesystem_qualification_result(_read(path))


def read_filesystem_qualification_campaign_outcome(
    path: Path,
) -> FilesystemQualificationCampaignOutcome:
    return decode_filesystem_qualification_campaign_outcome(_read(path))
