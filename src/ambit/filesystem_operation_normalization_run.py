"""Source-bound materialization of normalized filesystem open operations."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .filesystem_operation_normalizer import normalize_filesystem_open_operations
from .storage.jsonl_filesystem_operations import (
    write_filesystem_operation_stream,
)
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_stream


FILESYSTEM_NORMALIZATION_REPORT_SCHEMA_V01 = (
    "ambit.filesystem-operation-normalization-report/v0.1"
)
FILESYSTEM_NORMALIZATION_MANIFEST_SCHEMA_V01 = (
    "ambit.filesystem-operation-normalization-manifest/v0.1"
)
_SOURCE_FILES = frozenset(
    {
        "active-context.jsonl",
        "active-context-manifest.json",
        "filesystem.raw",
        "collector-terminal.json",
        "filesystem.jsonl",
        "collector.stderr",
        "workload-finished-transition.json",
        "terminal-result.json",
    }
)
_MAX_FILE = 268_435_456
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class FilesystemOperationNormalizationRunError(RuntimeError):
    """Raised when sealed pilot evidence cannot produce a normalized package."""


@dataclass(frozen=True)
class FilesystemOperationNormalizationRun:
    output_directory: Path
    operation_count: int
    manifest_sha256: str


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


def _read(path: Path, label: str, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE
            or (before.st_size == 0 and not allow_empty)
        ):
            raise FilesystemOperationNormalizationRunError(
                f"{label} is not a safe regular file"
            )
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except FilesystemOperationNormalizationRunError:
        raise
    except OSError as exc:
        raise FilesystemOperationNormalizationRunError(f"cannot read {label}") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise FilesystemOperationNormalizationRunError(
            f"{label} changed while reading"
        )
    return payload


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        result = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemOperationNormalizationRunError(f"{label} is not JSON") from exc
    if not isinstance(result, dict):
        raise FilesystemOperationNormalizationRunError(f"{label} must be an object")
    if _canonical(result) != payload:
        raise FilesystemOperationNormalizationRunError(
            f"{label} is not canonical JSON"
        )
    return result


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _require_real_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise FilesystemOperationNormalizationRunError(
                f"{label} is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise FilesystemOperationNormalizationRunError(
                f"{label} contains an unsafe directory"
            )
        if current.parent == current:
            return
        current = current.parent


def _manifest_bindings(manifest: dict[str, object]) -> dict[str, tuple[str, int]]:
    files = manifest.get("files")
    if not isinstance(files, list):
        raise FilesystemOperationNormalizationRunError("terminal manifest files are invalid")
    result: dict[str, tuple[str, int]] = {}
    for item in files:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise FilesystemOperationNormalizationRunError(
                "terminal manifest file binding is invalid"
            )
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or "/" in name
            or name in result
            or not isinstance(digest, str)
            or len(digest) != 64
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise FilesystemOperationNormalizationRunError(
                "terminal manifest file binding is invalid"
            )
        result[name] = (digest, size)
    if set(result) != _SOURCE_FILES:
        raise FilesystemOperationNormalizationRunError(
            "terminal manifest does not bind the complete filesystem source"
        )
    return result


def _publish(path: Path, payload: bytes, mode: int) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def materialize_filesystem_operation_normalization(
    source_run_directory: Path,
    output_directory: Path,
) -> FilesystemOperationNormalizationRun:
    """Verify one completed dual-sensor run and atomically publish derived records."""

    source = Path(source_run_directory)
    destination = Path(output_directory)
    if not source.is_absolute() or not destination.is_absolute():
        raise FilesystemOperationNormalizationRunError(
            "source and output paths must be absolute"
        )
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    _require_real_directory_chain(source, "source run directory")
    _require_real_directory_chain(destination.parent, "output parent directory")
    filesystem = source / "filesystem-collector"
    completed_path = source / "journal/000010-completed.json"
    outcome_path = source / "run-outcome.json"
    terminal_set_path = source / "collector-terminal-set.json"
    filesystem_manifest_path = filesystem / "terminal-manifest.json"

    completed_bytes = _read(completed_path, "completed transition")
    outcome_bytes = _read(outcome_path, "run outcome")
    terminal_set_bytes = _read(terminal_set_path, "terminal set")
    filesystem_manifest_bytes = _read(
        filesystem_manifest_path, "filesystem terminal manifest"
    )
    completed = _mapping(completed_bytes, "completed transition")
    outcome = _mapping(outcome_bytes, "run outcome")
    terminal_set = _mapping(terminal_set_bytes, "terminal set")
    filesystem_manifest = _mapping(
        filesystem_manifest_bytes, "filesystem terminal manifest"
    )
    run_id = completed.get("run_id")
    deployment_plan_sha256 = completed.get("plan_sha256")
    job_id = completed.get("job_id")
    step_id = completed.get("step_id")
    node_name = completed.get("node_name")
    if (
        not isinstance(run_id, str)
        or not isinstance(deployment_plan_sha256, str)
        or _SHA256.fullmatch(deployment_plan_sha256) is None
        or isinstance(job_id, bool)
        or not isinstance(job_id, int)
        or job_id < 1
        or not isinstance(step_id, str)
        or not step_id.startswith(f"{job_id}.")
        or not isinstance(node_name, str)
        or not node_name
        or completed.get("schema_version") != "ambit.pilot-harness-transition/v0.2"
        or completed.get("phase") != "completed"
        or completed.get("sequence_number") != 10
        or completed.get("failure_code") is not None
        or completed.get("collector_terminal_sha256") != _digest(terminal_set_bytes)
        or completed.get("run_outcome_sha256") != _digest(outcome_bytes)
        or outcome.get("schema_version") != "ambit.pilot-harness-outcome/v0.2"
        or outcome.get("run_id") != run_id
        or outcome.get("deployment_plan_sha256") != deployment_plan_sha256
        or outcome.get("job_id") != job_id
        or outcome.get("step_id") != step_id
        or outcome.get("node_name") != node_name
        or outcome.get("collector_terminal_sha256") != _digest(terminal_set_bytes)
        or terminal_set.get("schema_version")
        != "ambit.pilot-harness-dual-collector-terminal/v0.1"
        or terminal_set.get("run_id") != run_id
        or terminal_set.get("deployment_plan_sha256") != deployment_plan_sha256
        or terminal_set.get("filesystem_terminal_sha256")
        != _digest(filesystem_manifest_bytes)
        or filesystem_manifest.get("schema_version")
        != "ambit.pilot-filesystem-collector-terminal-manifest/v0.1"
        or filesystem_manifest.get("run_id") != run_id
        or filesystem_manifest.get("job_id") != job_id
        or filesystem_manifest.get("deployment_plan_sha256")
        != deployment_plan_sha256
        or not isinstance(filesystem_manifest.get("channel_plan_sha256"), str)
        or _SHA256.fullmatch(filesystem_manifest["channel_plan_sha256"]) is None
    ):
        raise FilesystemOperationNormalizationRunError(
            "pilot completion chain does not bind filesystem evidence"
        )

    bindings = _manifest_bindings(filesystem_manifest)
    source_payloads: dict[str, bytes] = {}
    for name, (declared_digest, declared_size) in bindings.items():
        payload = _read(
            filesystem / name,
            f"filesystem source {name}",
            allow_empty=name in {"filesystem.raw", "collector.stderr"},
        )
        if _digest(payload) != declared_digest or len(payload) != declared_size:
            raise FilesystemOperationNormalizationRunError(
                f"filesystem source {name} disagrees with terminal manifest"
            )
        source_payloads[name] = payload

    terminal_result = _mapping(
        source_payloads["terminal-result.json"], "filesystem terminal result"
    )
    stream_bytes = source_payloads["filesystem.jsonl"]
    if (
        terminal_result.get("disposition") != "sealed"
        or terminal_result.get("collector_returncode") != 0
        or terminal_result.get("failures") != []
        or terminal_result.get("filesystem_stream_sha256") != _digest(stream_bytes)
        or terminal_result.get("filesystem_stream_size_bytes") != len(stream_bytes)
    ):
        raise FilesystemOperationNormalizationRunError(
            "filesystem terminal result is not clean or does not bind the stream"
        )
    try:
        raw_records = decode_filesystem_sensor_stream(stream_bytes)
        operations = normalize_filesystem_open_operations(
            run_id=run_id,
            artifact_id="filesystem-collector/filesystem.jsonl",
            records=raw_records,
        )
    except ValueError as exc:
        raise FilesystemOperationNormalizationRunError(
            "filesystem stream cannot be normalized"
        ) from exc
    if terminal_result.get("event_count") != len(operations):
        raise FilesystemOperationNormalizationRunError(
            "terminal event count disagrees with normalized operations"
        )

    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    operation_path = partial / "filesystem-operations.jsonl"
    write_filesystem_operation_stream(
        operation_path, operations, expected_run_id=run_id
    )
    operation_bytes = operation_path.read_bytes()
    object_backed = sum(
        item.resource.reference.object_identity is not None for item in operations
    )
    outcomes: dict[str, int] = {}
    resolutions: dict[str, int] = {}
    for item in operations:
        outcomes[item.outcome.value] = outcomes.get(item.outcome.value, 0) + 1
        resolution = item.resource.reference.path.resolution.value
        resolutions[resolution] = resolutions.get(resolution, 0) + 1
    report_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_NORMALIZATION_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "job_id": completed["job_id"],
            "node_name": completed["node_name"],
            "source_terminal_set_sha256": _digest(terminal_set_bytes),
            "source_filesystem_manifest_sha256": _digest(filesystem_manifest_bytes),
            "source_filesystem_stream_sha256": _digest(stream_bytes),
            "normalizer_identifier": "filesystem-open-normalizer",
            "normalizer_version": "0.1",
            "operation_count": len(operations),
            "object_backed_count": object_backed,
            "path_only_count": len(operations) - object_backed,
            "outcome_counts": dict(sorted(outcomes.items())),
            "resolution_counts": dict(sorted(resolutions.items())),
            "operation_stream_sha256": _digest(operation_bytes),
            "operation_stream_size_bytes": len(operation_bytes),
            "disposition": "normalized",
            "failures": [],
        }
    )
    _publish(partial / "normalization-report.json", report_bytes, 0o600)
    manifest_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_NORMALIZATION_MANIFEST_SCHEMA_V01,
            "run_id": run_id,
            "source_completed_transition_sha256": _digest(completed_bytes),
            "source_run_outcome_sha256": _digest(outcome_bytes),
            "source_terminal_set_sha256": _digest(terminal_set_bytes),
            "files": [
                {
                    "name": "filesystem-operations.jsonl",
                    "sha256": _digest(operation_bytes),
                    "size_bytes": len(operation_bytes),
                },
                {
                    "name": "normalization-report.json",
                    "sha256": _digest(report_bytes),
                    "size_bytes": len(report_bytes),
                },
            ],
        }
    )
    _publish(partial / "manifest.json", manifest_bytes, 0o400)
    os.rename(partial, destination)
    return FilesystemOperationNormalizationRun(
        destination, len(operations), _digest(manifest_bytes)
    )
