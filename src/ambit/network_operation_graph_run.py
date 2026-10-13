"""Source-bound materialization of network graph-v0.2 input projections."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .network_operation_graph import (
    NetworkOperationGraphProjectionError,
    project_network_operation_graph,
)
from .schemas.network_operation_graph import NetworkGraphResourceKind
from .schemas.network_process_bindings import NetworkProcessBindingStatus
from .storage.json_network_operation_graph import (
    encode_network_operation_graph_projection,
)
from .storage.json_network_process_bindings import (
    decode_network_process_binding_set,
)
from .storage.jsonl_network_operations import decode_network_operation_stream


NETWORK_OPERATION_GRAPH_REPORT_SCHEMA_V01 = (
    "ambit.job-graph-network-projection-report/v0.1"
)
NETWORK_OPERATION_GRAPH_MANIFEST_SCHEMA_V01 = (
    "ambit.job-graph-network-projection-manifest/v0.1"
)
_MAXIMUM_FILE_BYTES = 268_435_456
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class NetworkOperationGraphRunError(RuntimeError):
    """Raised when verified derived sources cannot form a network projection."""


@dataclass(frozen=True)
class NetworkOperationGraphRun:
    output_directory: Path
    operation_assertion_count: int
    resource_vertex_count: int
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value, allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        ) + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _real_directory_chain(path: Path, label: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise NetworkOperationGraphRunError(f"{label} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise NetworkOperationGraphRunError(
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
        raise NetworkOperationGraphRunError(f"cannot read {label}") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkOperationGraphRunError(f"{label} changed while reading")
    return payload


def _mapping(payload: bytes, label: str) -> dict[str, object]:
    try:
        result = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NetworkOperationGraphRunError(f"{label} is not JSON") from exc
    if not isinstance(result, dict) or _canonical(result) != payload:
        raise NetworkOperationGraphRunError(f"{label} is not canonical JSON")
    return result


def _file_bindings(
    value: object, label: str, expected: set[str]
) -> dict[str, tuple[str, int]]:
    if not isinstance(value, list):
        raise NetworkOperationGraphRunError(f"{label} files are invalid")
    result: dict[str, tuple[str, int]] = {}
    for item in value:
        if not isinstance(item, dict) or set(item) != {
            "name", "sha256", "size_bytes"
        }:
            raise NetworkOperationGraphRunError(f"{label} file binding is invalid")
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
            raise NetworkOperationGraphRunError(f"{label} file binding is invalid")
        result[name] = (digest, size)
    if set(result) != expected:
        raise NetworkOperationGraphRunError(f"{label} file set is incomplete")
    return result


def _bound_file(
    directory: Path,
    bindings: dict[str, tuple[str, int]],
    name: str,
    label: str,
    *,
    allow_empty: bool = False,
) -> bytes:
    payload = _read(directory / name, f"{label} {name}", allow_empty=allow_empty)
    digest, size = bindings[name]
    if _sha256(payload) != digest or len(payload) != size:
        raise NetworkOperationGraphRunError(f"{label} {name} disagrees")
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


def materialize_network_operation_graph(
    operation_package_directory: Path,
    binding_package_directory: Path,
    output_directory: Path,
) -> NetworkOperationGraphRun:
    """Verify the derived chain and atomically publish network graph input."""

    operation_root = Path(operation_package_directory)
    binding_root = Path(binding_package_directory)
    destination = Path(output_directory)
    for path in (operation_root, binding_root, destination):
        if not path.is_absolute():
            raise NetworkOperationGraphRunError("all paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _real_directory_chain(operation_root, "operation package")
    _real_directory_chain(binding_root, "binding package")
    _real_directory_chain(destination.parent, "output parent")

    operation_manifest_bytes = _read(
        operation_root / "manifest.json", "operation manifest"
    )
    operation_manifest = _mapping(operation_manifest_bytes, "operation manifest")
    if operation_manifest.get("schema_version") != (
        "ambit.network-operation-normalization-manifest/v0.1"
    ):
        raise NetworkOperationGraphRunError("operation manifest schema is invalid")
    run_id = operation_manifest.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise NetworkOperationGraphRunError("operation run identity is invalid")
    operation_files = _file_bindings(
        operation_manifest.get("files"),
        "operation manifest",
        {"network-operations.jsonl", "normalization-report.json"},
    )
    operation_stream_bytes = _bound_file(
        operation_root,
        operation_files,
        "network-operations.jsonl",
        "operation manifest",
        allow_empty=True,
    )
    _bound_file(
        operation_root, operation_files, "normalization-report.json", "operation manifest"
    )

    binding_manifest_bytes = _read(binding_root / "manifest.json", "binding manifest")
    binding_manifest = _mapping(binding_manifest_bytes, "binding manifest")
    if (
        binding_manifest.get("schema_version")
        != "ambit.network-process-binding-manifest/v0.1"
        or binding_manifest.get("run_id") != run_id
        or binding_manifest.get("source_operation_manifest_sha256")
        != _sha256(operation_manifest_bytes)
    ):
        raise NetworkOperationGraphRunError(
            "operation and binding package identities disagree"
        )
    binding_files = _file_bindings(
        binding_manifest.get("files"),
        "binding manifest",
        {"network-process-bindings.json", "binding-report.json"},
    )
    binding_set_bytes = _bound_file(
        binding_root,
        binding_files,
        "network-process-bindings.json",
        "binding manifest",
    )
    _bound_file(binding_root, binding_files, "binding-report.json", "binding manifest")
    try:
        operations = decode_network_operation_stream(
            operation_stream_bytes, expected_run_id=run_id
        )
        bindings = decode_network_process_binding_set(binding_set_bytes)
        if bindings.source_operation_stream_sha256 != _sha256(operation_stream_bytes):
            raise NetworkOperationGraphProjectionError(
                "binding set names a different operation stream"
            )
        projection = project_network_operation_graph(
            operations=operations,
            bindings=bindings,
            source_binding_set_sha256=_sha256(binding_set_bytes),
        )
    except ValueError as exc:
        raise NetworkOperationGraphRunError(
            "verified sources cannot produce a network graph projection"
        ) from exc

    projection_bytes = encode_network_operation_graph_projection(projection)
    resource_counts = {
        kind.value: sum(item.kind is kind for item in projection.resources)
        for kind in NetworkGraphResourceKind
    }
    binding_counts = {
        status.value: sum(
            item.binding_status is status for item in projection.assertions
        )
        for status in NetworkProcessBindingStatus
    }
    report_bytes = _canonical({
        "schema_version": NETWORK_OPERATION_GRAPH_REPORT_SCHEMA_V01,
        "run_id": run_id,
        "operation_assertion_count": len(projection.assertions),
        "resource_vertex_count": len(projection.resources),
        "resource_kind_counts": resource_counts,
        "initiator_binding_status_counts": binding_counts,
        "source_operation_manifest_sha256": _sha256(operation_manifest_bytes),
        "source_binding_manifest_sha256": _sha256(binding_manifest_bytes),
        "projection_sha256": _sha256(projection_bytes),
        "disposition": "projected",
        "failures": [],
    })
    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    partial.mkdir(mode=0o700)
    try:
        _publish(partial / "network-operation-graph.json", projection_bytes, 0o600)
        _publish(partial / "projection-report.json", report_bytes, 0o600)
        manifest_bytes = _canonical({
            "schema_version": NETWORK_OPERATION_GRAPH_MANIFEST_SCHEMA_V01,
            "run_id": run_id,
            "source_operation_manifest_sha256": _sha256(operation_manifest_bytes),
            "source_binding_manifest_sha256": _sha256(binding_manifest_bytes),
            "files": [
                {
                    "name": "network-operation-graph.json",
                    "sha256": _sha256(projection_bytes),
                    "size_bytes": len(projection_bytes),
                },
                {
                    "name": "projection-report.json",
                    "sha256": _sha256(report_bytes),
                    "size_bytes": len(report_bytes),
                },
            ],
        })
        _publish(partial / "manifest.json", manifest_bytes, 0o400)
        os.rename(partial, destination)
    except Exception:
        for child in partial.iterdir() if partial.exists() else ():
            child.unlink(missing_ok=True)
        if partial.exists():
            partial.rmdir()
        raise
    return NetworkOperationGraphRun(
        destination,
        len(projection.assertions),
        len(projection.resources),
        _sha256(manifest_bytes),
    )
