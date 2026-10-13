"""Source-bound materialization of canonical network operations."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .network_operation_normalizer import normalize_network_operations
from .schemas.network_operation_records import (
    NETWORK_OPERATION_NORMALIZER_ID,
    NETWORK_OPERATION_NORMALIZER_VERSION,
    NetworkNameResolutionOperationRecord,
    NetworkSocketOperationRecord,
)
from .storage.jsonl_network_operations import write_network_operation_stream
from .storage.jsonl_network_sensor_records import decode_network_sensor_stream


NETWORK_NORMALIZATION_REPORT_SCHEMA_V01 = (
    "ambit.network-operation-normalization-report/v0.1"
)
NETWORK_NORMALIZATION_MANIFEST_SCHEMA_V01 = (
    "ambit.network-operation-normalization-manifest/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_SOURCE_BYTES = 268_435_456
_ARTIFACT_PREFIX = "network-stream-sha256:"


class NetworkOperationNormalizationRunError(RuntimeError):
    """Raised when a digest-bound network stream cannot be normalized."""


@dataclass(frozen=True)
class NetworkOperationNormalizationRun:
    output_directory: Path
    operation_count: int
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _safe_read(path: Path) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_SOURCE_BYTES
        ):
            raise NetworkOperationNormalizationRunError(
                "source stream is not a safe regular file"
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
    except NetworkOperationNormalizationRunError:
        raise
    except OSError as exc:
        raise NetworkOperationNormalizationRunError("cannot read source stream") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkOperationNormalizationRunError(
            "source stream changed while reading"
        )
    return payload


def _safe_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise NetworkOperationNormalizationRunError(
                f"{label} is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise NetworkOperationNormalizationRunError(
                f"{label} contains an unsafe directory"
            )
        if current.parent == current:
            return
        current = current.parent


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


def materialize_network_operation_normalization(
    source_stream: Path,
    output_directory: Path,
    *,
    run_id: str,
    source_sha256: str,
) -> NetworkOperationNormalizationRun:
    """Verify one immutable raw stream and atomically publish normalized output."""

    source = Path(source_stream)
    destination = Path(output_directory)
    if not source.is_absolute() or not destination.is_absolute():
        raise NetworkOperationNormalizationRunError(
            "source and output paths must be absolute"
        )
    if not isinstance(source_sha256, str) or _SHA256.fullmatch(source_sha256) is None:
        raise NetworkOperationNormalizationRunError("source digest is invalid")
    if not isinstance(run_id, str) or not run_id.strip():
        raise NetworkOperationNormalizationRunError("run_id is invalid")
    artifact_id = _ARTIFACT_PREFIX + source_sha256
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    _safe_directory_chain(source.parent, "source path")
    _safe_directory_chain(destination.parent, "output path")
    payload = _safe_read(source)
    if _digest(payload) != source_sha256:
        raise NetworkOperationNormalizationRunError("source stream digest disagrees")
    try:
        raw_records = decode_network_sensor_stream(payload)
        operations = normalize_network_operations(
            run_id=run_id, artifact_id=artifact_id, records=raw_records
        )
    except ValueError as exc:
        raise NetworkOperationNormalizationRunError(
            "source stream cannot be normalized"
        ) from exc

    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    try:
        operation_path = partial / "network-operations.jsonl"
        if operations:
            write_network_operation_stream(
                operation_path, operations, expected_run_id=run_id
            )
        else:
            _publish(operation_path, b"", 0o600)
        operation_bytes = operation_path.read_bytes()
        operation_counts: dict[str, int] = {}
        outcome_counts: dict[str, int] = {}
        socket_count = 0
        resolution_count = 0
        for item in operations:
            operation_counts[item.operation.value] = (
                operation_counts.get(item.operation.value, 0) + 1
            )
            outcome_counts[item.outcome.value] = (
                outcome_counts.get(item.outcome.value, 0) + 1
            )
            if isinstance(item, NetworkSocketOperationRecord):
                socket_count += 1
            elif isinstance(item, NetworkNameResolutionOperationRecord):
                resolution_count += 1
        report_bytes = _canonical(
            {
                "schema_version": NETWORK_NORMALIZATION_REPORT_SCHEMA_V01,
                "run_id": run_id,
                "source_artifact_id": artifact_id,
                "source_stream_sha256": source_sha256,
                "source_stream_size_bytes": len(payload),
                "normalizer_identifier": NETWORK_OPERATION_NORMALIZER_ID,
                "normalizer_version": NETWORK_OPERATION_NORMALIZER_VERSION,
                "operation_count": len(operations),
                "socket_operation_count": socket_count,
                "name_resolution_count": resolution_count,
                "operation_counts": dict(sorted(operation_counts.items())),
                "outcome_counts": dict(sorted(outcome_counts.items())),
                "operation_stream_sha256": _digest(operation_bytes),
                "operation_stream_size_bytes": len(operation_bytes),
                "disposition": "normalized",
                "failures": [],
            }
        )
        _publish(partial / "normalization-report.json", report_bytes, 0o600)
        manifest_bytes = _canonical(
            {
                "schema_version": NETWORK_NORMALIZATION_MANIFEST_SCHEMA_V01,
                "run_id": run_id,
                "source_artifact_id": artifact_id,
                "source_stream_sha256": source_sha256,
                "source_stream_size_bytes": len(payload),
                "files": [
                    {
                        "name": "network-operations.jsonl",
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
    except Exception:
        for child in partial.iterdir() if partial.exists() else ():
            child.unlink(missing_ok=True)
        if partial.exists():
            partial.rmdir()
        raise
    return NetworkOperationNormalizationRun(
        destination, len(operations), _digest(manifest_bytes)
    )
