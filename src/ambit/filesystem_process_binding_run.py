"""Source-bound materialization of filesystem-to-process joins."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .filesystem_process_binding import (
    FilesystemProcessBindingError,
    bind_filesystem_operations_to_processes,
)
from .schemas.filesystem_process_bindings import FilesystemProcessBindingStatus
from .storage.json_filesystem_process_bindings import (
    encode_filesystem_process_binding_set,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
)
from .storage.jsonl_filesystem_operations import (
    decode_filesystem_operation_stream,
)
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


FILESYSTEM_PROCESS_BINDING_REPORT_SCHEMA_V01 = (
    "ambit.filesystem-process-binding-report/v0.1"
)
FILESYSTEM_PROCESS_BINDING_MANIFEST_SCHEMA_V01 = (
    "ambit.filesystem-process-binding-manifest/v0.1"
)
_MAXIMUM_FILE_BYTES = 268_435_456
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class FilesystemProcessBindingRunError(RuntimeError):
    """Raised when sealed sources cannot produce a complete binding package."""


@dataclass(frozen=True)
class FilesystemProcessBindingRun:
    output_directory: Path
    operation_count: int
    confirmed_process_count: int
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


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _real_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise FilesystemProcessBindingRunError(f"{label} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise FilesystemProcessBindingRunError(
                f"{label} contains an unsafe directory"
            )
        if current.parent == current:
            return
        current = current.parent


def _read(path: Path, label: str, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise FilesystemProcessBindingRunError(f"cannot read {label}") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise FilesystemProcessBindingRunError(f"{label} changed while reading")
    return payload


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        result = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FilesystemProcessBindingRunError(f"{label} is not JSON") from exc
    if not isinstance(result, dict) or _canonical(result) != payload:
        raise FilesystemProcessBindingRunError(f"{label} is not canonical JSON")
    return result


def _file_bindings(
    value: object,
    label: str,
) -> dict[str, tuple[str, int]]:
    if not isinstance(value, list):
        raise FilesystemProcessBindingRunError(f"{label} files are invalid")
    result: dict[str, tuple[str, int]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "sha256",
            "size_bytes",
        }:
            raise FilesystemProcessBindingRunError(f"{label} file binding is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if (
            not isinstance(name, str)
            or not name
            or "/" in name
            or name in result
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
            or isinstance(size, bool)
            or not isinstance(size, int)
            or size < 0
        ):
            raise FilesystemProcessBindingRunError(f"{label} file binding is invalid")
        result[name] = (digest, size)
    return result


def _bound_file(
    directory: Path,
    bindings: dict[str, tuple[str, int]],
    name: str,
    label: str,
) -> bytes:
    if name not in bindings:
        raise FilesystemProcessBindingRunError(f"{label} does not bind {name}")
    payload = _read(directory / name, f"{label} {name}")
    digest, size = bindings[name]
    if _sha256(payload) != digest or len(payload) != size:
        raise FilesystemProcessBindingRunError(f"{label} {name} disagrees")
    return payload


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


def materialize_filesystem_process_bindings(
    operation_package_directory: Path,
    process_derivation_directory: Path,
    source_run_directory: Path,
    output_directory: Path,
) -> FilesystemProcessBindingRun:
    """Verify all three source packages and publish their conservative join."""

    operation_root = Path(operation_package_directory)
    process_root = Path(process_derivation_directory)
    source_root = Path(source_run_directory)
    destination = Path(output_directory)
    for path in (operation_root, process_root, source_root, destination):
        if not path.is_absolute():
            raise FilesystemProcessBindingRunError("all paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _real_directory_chain(operation_root, "operation package")
    _real_directory_chain(process_root, "process derivation")
    _real_directory_chain(source_root, "source run")
    _real_directory_chain(destination.parent, "output parent")

    operation_manifest_bytes = _read(
        operation_root / "manifest.json", "operation manifest"
    )
    operation_manifest = _mapping(operation_manifest_bytes, "operation manifest")
    if (
        operation_manifest.get("schema_version")
        != "ambit.filesystem-operation-normalization-manifest/v0.1"
    ):
        raise FilesystemProcessBindingRunError("operation manifest schema is invalid")
    run_id = operation_manifest.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise FilesystemProcessBindingRunError("operation run identity is invalid")
    operation_bindings = _file_bindings(
        operation_manifest.get("files"), "operation manifest"
    )
    if set(operation_bindings) != {
        "filesystem-operations.jsonl",
        "normalization-report.json",
    }:
        raise FilesystemProcessBindingRunError(
            "operation manifest file set is incomplete"
        )
    operation_stream_bytes = _bound_file(
        operation_root,
        operation_bindings,
        "filesystem-operations.jsonl",
        "operation manifest",
    )
    source_completed_bytes = _read(
        source_root / "journal/000010-completed.json",
        "source completed transition",
    )
    source_outcome_bytes = _read(source_root / "run-outcome.json", "source outcome")
    source_terminal_set_bytes = _read(
        source_root / "collector-terminal-set.json", "source terminal set"
    )
    if (
        _sha256(source_completed_bytes)
        != operation_manifest.get("source_completed_transition_sha256")
        or _sha256(source_outcome_bytes)
        != operation_manifest.get("source_run_outcome_sha256")
        or _sha256(source_terminal_set_bytes)
        != operation_manifest.get("source_terminal_set_sha256")
    ):
        raise FilesystemProcessBindingRunError(
            "operation package disagrees with the sealed source run"
        )

    process_manifest_bytes = _read(
        process_root / "identity-derivation-manifest.json",
        "process derivation manifest",
    )
    process_manifest = _mapping(
        process_manifest_bytes, "process derivation manifest"
    )
    if (
        process_manifest.get("schema_version")
        != "ambit.pilot-identity-derivation-manifest/v0.3"
        or process_manifest.get("run_id") != run_id
        or process_manifest.get("source_run_outcome_sha256")
        != operation_manifest.get("source_run_outcome_sha256")
    ):
        raise FilesystemProcessBindingRunError(
            "operation and process source identities disagree"
        )
    process_bindings = _file_bindings(
        process_manifest.get("artifacts"), "process derivation manifest"
    )
    projection_bytes = _bound_file(
        process_root,
        process_bindings,
        "task-process-projection.json",
        "process derivation manifest",
    )
    process_stream_bytes = _read(
        source_root / "collector-terminal/process.jsonl",
        "source process stream",
    )
    if _sha256(process_stream_bytes) != process_manifest.get(
        "source_process_stream_sha256"
    ) or _sha256(source_outcome_bytes) != process_manifest.get(
        "source_run_outcome_sha256"
    ):
        raise FilesystemProcessBindingRunError(
            "sealed source run disagrees with process derivation"
        )
    try:
        operations = decode_filesystem_operation_stream(
            operation_stream_bytes, expected_run_id=run_id
        )
        projection = decode_pilot_task_process_projection(projection_bytes)
        process_records = decode_process_sensor_stream(process_stream_bytes)
        binding_set = bind_filesystem_operations_to_processes(
            operations=operations,
            process_projection=projection,
            process_records=process_records,
            source_operation_stream_sha256=_sha256(operation_stream_bytes),
            source_process_projection_sha256=_sha256(projection_bytes),
            source_process_stream_sha256=_sha256(process_stream_bytes),
        )
    except (ValueError, FilesystemProcessBindingError) as exc:
        raise FilesystemProcessBindingRunError(
            "verified sources cannot produce filesystem process bindings"
        ) from exc

    binding_bytes = encode_filesystem_process_binding_set(binding_set)
    counts = {
        status.value: sum(item.status is status for item in binding_set.bindings)
        for status in FilesystemProcessBindingStatus
    }
    confirmed = counts[
        FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS.value
    ] + counts[FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY.value]
    report_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_PROCESS_BINDING_REPORT_SCHEMA_V01,
            "run_id": run_id,
            "operation_count": len(binding_set.bindings),
            "confirmed_process_count": confirmed,
            "status_counts": counts,
            "source_operation_manifest_sha256": _sha256(
                operation_manifest_bytes
            ),
            "source_process_derivation_manifest_sha256": _sha256(
                process_manifest_bytes
            ),
            "binding_set_sha256": _sha256(binding_bytes),
            "disposition": (
                "complete" if confirmed == len(binding_set.bindings) else "incomplete"
            ),
        }
    )
    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    _publish(partial / "filesystem-process-bindings.json", binding_bytes, 0o600)
    _publish(partial / "binding-report.json", report_bytes, 0o600)
    manifest_bytes = _canonical(
        {
            "schema_version": FILESYSTEM_PROCESS_BINDING_MANIFEST_SCHEMA_V01,
            "run_id": run_id,
            "source_operation_manifest_sha256": _sha256(
                operation_manifest_bytes
            ),
            "source_process_derivation_manifest_sha256": _sha256(
                process_manifest_bytes
            ),
            "source_run_outcome_sha256": operation_manifest.get(
                "source_run_outcome_sha256"
            ),
            "files": [
                {
                    "name": "filesystem-process-bindings.json",
                    "sha256": _sha256(binding_bytes),
                    "size_bytes": len(binding_bytes),
                },
                {
                    "name": "binding-report.json",
                    "sha256": _sha256(report_bytes),
                    "size_bytes": len(report_bytes),
                },
            ],
        }
    )
    _publish(partial / "manifest.json", manifest_bytes, 0o400)
    os.rename(partial, destination)
    return FilesystemProcessBindingRun(
        destination,
        len(binding_set.bindings),
        confirmed,
        _sha256(manifest_bytes),
    )
