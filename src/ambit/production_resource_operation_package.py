"""Replayable production filesystem/network operations and process bindings."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

from .filesystem_operation_normalizer import normalize_filesystem_open_operations
from .filesystem_process_binding import bind_filesystem_operations_to_processes
from .network_operation_normalizer import normalize_network_operations
from .network_process_binding import bind_network_operations_to_processes
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.filesystem_process_bindings import FilesystemProcessBindingStatus
from .schemas.network_process_bindings import NetworkProcessBindingStatus
from .storage.json_filesystem_process_bindings import (
    encode_filesystem_process_binding_set,
)
from .storage.json_network_process_bindings import encode_network_process_binding_set
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
)
from .storage.jsonl_filesystem_operations import (
    encode_filesystem_operation_record,
)
from .storage.jsonl_filesystem_sensor_records import (
    decode_filesystem_sensor_stream,
    encode_filesystem_sensor_record,
)
from .storage.jsonl_network_operations import encode_network_operation_record
from .storage.jsonl_network_sensor_records import (
    decode_network_sensor_stream,
    encode_network_sensor_record,
)
from .storage.jsonl_process_sensor_records import (
    decode_process_sensor_stream,
    encode_process_sensor_record,
)


PRODUCTION_RESOURCE_OPERATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-resource-operation-provenance/v0.1"
)
_MAXIMUM_FILE_BYTES = 2 * 1024 * 1024 * 1024
_SOURCE_NAMES = {
    "source/channel-manifest.json",
    "source/channel.jsonl",
    "source/process-manifest.json",
    "source/process.jsonl",
    "source/runtime-identity-SHA256SUMS",
    "source/task-process-projection.json",
}
_OUTPUT_NAMES = {"operations.jsonl", "process-bindings.json", "provenance.json"}


class ProductionResourceChannel(str, Enum):
    FILESYSTEM = "filesystem"
    NETWORK_SERVICE = "network-service"


class ProductionResourceOperationPackageError(ValueError):
    """Raised when resource operations cannot be reproduced exactly."""


@dataclass(frozen=True)
class ProductionResourceOperationPackage:
    directory: Path
    channel: ProductionResourceChannel
    run_id: str
    operation_count: int
    binding_count: int
    confirmed_process_count: int
    unresolved_process_count: int
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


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
    ).encode()


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionResourceOperationPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAXIMUM_FILE_BYTES
        ):
            raise ProductionResourceOperationPackageError(
                f"{field} must be a nonempty bounded regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionResourceOperationPackageError(f"{field} changed while read")
    return payload


def _write_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _json_manifest_binding(
    payload: bytes, *, stream_name: str, stream_payload: bytes, field: str
) -> str:
    try:
        document = json.loads(payload)
        files = document["files"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ProductionResourceOperationPackageError(f"{field} is invalid") from exc
    if (
        not isinstance(document, dict)
        or _canonical(document) != payload
        or not isinstance(document.get("run_id"), str)
        or not isinstance(files, list)
    ):
        raise ProductionResourceOperationPackageError(f"{field} is invalid")
    matches = [
        item
        for item in files
        if isinstance(item, dict) and item.get("name") == stream_name
    ]
    if len(matches) != 1 or matches[0] != {
        "name": stream_name,
        "sha256": _sha256(stream_payload),
        "size_bytes": len(stream_payload),
    }:
        raise ProductionResourceOperationPackageError(
            f"{field} does not bind {stream_name}"
        )
    return document["run_id"]


def _checksum_binding(payload: bytes, name: str, target: bytes) -> None:
    bindings: dict[str, str] = {}
    try:
        for line in payload.decode("ascii").splitlines():
            digest, item_name = line.split("  ", 1)
            path = PurePosixPath(item_name)
            if (
                len(digest) != 64
                or any(value not in "0123456789abcdef" for value in digest)
                or path.is_absolute()
                or ".." in path.parts
                or path.as_posix() != item_name
                or item_name in bindings
            ):
                raise ValueError
            bindings[item_name] = digest
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProductionResourceOperationPackageError(
            "runtime identity manifest is invalid"
        ) from exc
    if bindings.get(name) != _sha256(target):
        raise ProductionResourceOperationPackageError(
            "runtime identity manifest does not bind task projection"
        )


def _bound_source(path: Path, module_name: str, field: str) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=_regular_bytes(path, field),
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionResourceOperationPackageError(
            f"{field} disagrees with loaded implementation"
        ) from exc


def _derive(
    *,
    channel: ProductionResourceChannel,
    run_id: str,
    channel_payload: bytes,
    process_payload: bytes,
    projection_payload: bytes,
) -> tuple[bytes, bytes, int, int, int, int]:
    try:
        process_records = decode_process_sensor_stream(process_payload)
        if b"".join(
            encode_process_sensor_record(item) for item in process_records
        ) != process_payload:
            raise ValueError("process stream is noncanonical")
        projection = decode_pilot_task_process_projection(projection_payload)
        if encode_pilot_task_process_projection(projection) != projection_payload:
            raise ValueError("task projection is noncanonical")
        if projection.run_id != run_id:
            raise ProductionResourceOperationPackageError(
                "source run identities disagree"
            )
        if channel is ProductionResourceChannel.FILESYSTEM:
            channel_records = decode_filesystem_sensor_stream(channel_payload)
            if b"".join(
                encode_filesystem_sensor_record(item) for item in channel_records
            ) != channel_payload:
                raise ValueError("filesystem stream is noncanonical")
            operations = normalize_filesystem_open_operations(
                run_id=run_id,
                artifact_id="filesystem-jsonl",
                records=channel_records,
            )
            operations_payload = b"".join(
                encode_filesystem_operation_record(item) for item in operations
            )
            bindings = bind_filesystem_operations_to_processes(
                operations=operations,
                process_projection=projection,
                process_records=process_records,
                source_operation_stream_sha256=_sha256(operations_payload),
                source_process_projection_sha256=_sha256(projection_payload),
                source_process_stream_sha256=_sha256(process_payload),
            )
            binding_payload = encode_filesystem_process_binding_set(bindings)
            confirmed_statuses = {
                FilesystemProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
                FilesystemProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
            }
        else:
            channel_records = decode_network_sensor_stream(channel_payload)
            if b"".join(
                encode_network_sensor_record(item) for item in channel_records
            ) != channel_payload:
                raise ValueError("network stream is noncanonical")
            operations = normalize_network_operations(
                run_id=run_id,
                artifact_id="network-jsonl",
                records=channel_records,
            )
            operations_payload = b"".join(
                encode_network_operation_record(item) for item in operations
            )
            bindings = bind_network_operations_to_processes(
                operations=operations,
                process_projection=projection,
                process_records=process_records,
                source_operation_stream_sha256=_sha256(operations_payload),
                source_process_projection_sha256=_sha256(projection_payload),
                source_process_stream_sha256=_sha256(process_payload),
            )
            binding_payload = encode_network_process_binding_set(bindings)
            confirmed_statuses = {
                NetworkProcessBindingStatus.CONFIRMED_TASK_AND_PROCESS,
                NetworkProcessBindingStatus.CONFIRMED_PROCESS_ONLY,
            }
    except ProductionResourceOperationPackageError:
        raise
    except (TypeError, ValueError) as exc:
        raise ProductionResourceOperationPackageError(
            "production resource operation replay failed"
        ) from exc
    confirmed = sum(item.status in confirmed_statuses for item in bindings.bindings)
    total = len(bindings.bindings)
    return (
        operations_payload,
        binding_payload,
        len(operations),
        total,
        confirmed,
        total - confirmed,
    )


def _provenance(
    *,
    channel: ProductionResourceChannel,
    run_id: str,
    payloads: dict[str, bytes],
    normalizer_payload: bytes,
    binder_payload: bytes,
    operation_count: int,
    binding_count: int,
    confirmed: int,
    unresolved: int,
) -> bytes:
    return _canonical(
        {
            "schema_version": PRODUCTION_RESOURCE_OPERATION_PROVENANCE_SCHEMA_V01,
            "channel": channel.value,
            "run_id": run_id,
            "channel_manifest_sha256": _sha256(
                payloads["source/channel-manifest.json"]
            ),
            "channel_stream_sha256": _sha256(payloads["source/channel.jsonl"]),
            "process_manifest_sha256": _sha256(
                payloads["source/process-manifest.json"]
            ),
            "process_stream_sha256": _sha256(payloads["source/process.jsonl"]),
            "runtime_identity_manifest_sha256": _sha256(
                payloads["source/runtime-identity-SHA256SUMS"]
            ),
            "task_process_projection_sha256": _sha256(
                payloads["source/task-process-projection.json"]
            ),
            "normalizer_sha256": _sha256(normalizer_payload),
            "binder_sha256": _sha256(binder_payload),
            "operations_sha256": _sha256(payloads["operations.jsonl"]),
            "process_bindings_sha256": _sha256(
                payloads["process-bindings.json"]
            ),
            "operation_count": operation_count,
            "binding_count": binding_count,
            "confirmed_process_count": confirmed,
            "unresolved_process_count": unresolved,
        }
    )


def _replay(
    payloads: dict[str, bytes],
    *,
    normalizer_path: Path,
    binder_path: Path,
) -> ProductionResourceOperationPackage:
    try:
        provenance = json.loads(payloads["provenance.json"])
        if _canonical(provenance) != payloads["provenance.json"]:
            raise ValueError
        channel = ProductionResourceChannel(provenance["channel"])
        run_id = provenance["run_id"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionResourceOperationPackageError(
            "resource operation provenance is invalid"
        ) from exc
    stream_name = (
        "filesystem.jsonl"
        if channel is ProductionResourceChannel.FILESYSTEM
        else "network.jsonl"
    )
    channel_run = _json_manifest_binding(
        payloads["source/channel-manifest.json"],
        stream_name=stream_name,
        stream_payload=payloads["source/channel.jsonl"],
        field="channel manifest",
    )
    process_run = _json_manifest_binding(
        payloads["source/process-manifest.json"],
        stream_name="process.jsonl",
        stream_payload=payloads["source/process.jsonl"],
        field="process manifest",
    )
    if channel_run != run_id or process_run != run_id:
        raise ProductionResourceOperationPackageError(
            "source run identities disagree"
        )
    _checksum_binding(
        payloads["source/runtime-identity-SHA256SUMS"],
        "task-process-projection.json",
        payloads["source/task-process-projection.json"],
    )
    normalizer_module = (
        "src.ambit.filesystem_operation_normalizer"
        if channel is ProductionResourceChannel.FILESYSTEM
        else "src.ambit.network_operation_normalizer"
    )
    binder_module = (
        "src.ambit.filesystem_process_binding"
        if channel is ProductionResourceChannel.FILESYSTEM
        else "src.ambit.network_process_binding"
    )
    normalizer_payload = _bound_source(
        normalizer_path, normalizer_module, "normalizer"
    )
    binder_payload = _bound_source(binder_path, binder_module, "binder")
    operations, bindings, operation_count, binding_count, confirmed, unresolved = (
        _derive(
            channel=channel,
            run_id=run_id,
            channel_payload=payloads["source/channel.jsonl"],
            process_payload=payloads["source/process.jsonl"],
            projection_payload=payloads["source/task-process-projection.json"],
        )
    )
    derived = {**payloads, "operations.jsonl": operations, "process-bindings.json": bindings}
    expected_provenance = _provenance(
        channel=channel,
        run_id=run_id,
        payloads=derived,
        normalizer_payload=normalizer_payload,
        binder_payload=binder_payload,
        operation_count=operation_count,
        binding_count=binding_count,
        confirmed=confirmed,
        unresolved=unresolved,
    )
    if (
        payloads["operations.jsonl"] != operations
        or payloads["process-bindings.json"] != bindings
        or payloads["provenance.json"] != expected_provenance
    ):
        raise ProductionResourceOperationPackageError(
            "production resource operation replay disagrees"
        )
    return ProductionResourceOperationPackage(
        Path("."), channel, run_id, operation_count, binding_count,
        confirmed, unresolved, "",
    )


def materialize_production_resource_operation_package(
    *,
    channel: ProductionResourceChannel,
    run_id: str,
    channel_stream_path: Path,
    channel_manifest_path: Path,
    process_stream_path: Path,
    process_manifest_path: Path,
    process_projection_path: Path,
    runtime_identity_manifest_path: Path,
    expected_channel_manifest_sha256: str,
    expected_process_manifest_sha256: str,
    expected_runtime_identity_manifest_sha256: str,
    normalizer_path: Path,
    binder_path: Path,
    destination: Path,
) -> ProductionResourceOperationPackage:
    """Derive, replay, and atomically publish one resource channel package."""

    if not isinstance(channel, ProductionResourceChannel):
        raise TypeError("channel must be ProductionResourceChannel")
    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise ProductionResourceOperationPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionResourceOperationPackageError("destination parent is unsafe")
    payloads = {
        "source/channel-manifest.json": _regular_bytes(
            Path(channel_manifest_path), "channel manifest"
        ),
        "source/channel.jsonl": _regular_bytes(
            Path(channel_stream_path), "channel stream"
        ),
        "source/process-manifest.json": _regular_bytes(
            Path(process_manifest_path), "process manifest"
        ),
        "source/process.jsonl": _regular_bytes(
            Path(process_stream_path), "process stream"
        ),
        "source/runtime-identity-SHA256SUMS": _regular_bytes(
            Path(runtime_identity_manifest_path), "runtime identity manifest"
        ),
        "source/task-process-projection.json": _regular_bytes(
            Path(process_projection_path), "task process projection"
        ),
    }
    declared = (
        ("source/channel-manifest.json", expected_channel_manifest_sha256),
        ("source/process-manifest.json", expected_process_manifest_sha256),
        (
            "source/runtime-identity-SHA256SUMS",
            expected_runtime_identity_manifest_sha256,
        ),
    )
    if any(_sha256(payloads[name]) != digest for name, digest in declared):
        raise ProductionResourceOperationPackageError(
            "declared source manifest digest disagrees"
        )
    normalizer_module = (
        "src.ambit.filesystem_operation_normalizer"
        if channel is ProductionResourceChannel.FILESYSTEM
        else "src.ambit.network_operation_normalizer"
    )
    binder_module = (
        "src.ambit.filesystem_process_binding"
        if channel is ProductionResourceChannel.FILESYSTEM
        else "src.ambit.network_process_binding"
    )
    normalizer_payload = _bound_source(
        Path(normalizer_path), normalizer_module, "normalizer"
    )
    binder_payload = _bound_source(Path(binder_path), binder_module, "binder")
    operations, bindings, operation_count, binding_count, confirmed, unresolved = (
        _derive(
            channel=channel,
            run_id=run_id,
            channel_payload=payloads["source/channel.jsonl"],
            process_payload=payloads["source/process.jsonl"],
            projection_payload=payloads["source/task-process-projection.json"],
        )
    )
    payloads["operations.jsonl"] = operations
    payloads["process-bindings.json"] = bindings
    payloads["provenance.json"] = _provenance(
        channel=channel,
        run_id=run_id,
        payloads=payloads,
        normalizer_payload=normalizer_payload,
        binder_payload=binder_payload,
        operation_count=operation_count,
        binding_count=binding_count,
        confirmed=confirmed,
        unresolved=unresolved,
    )
    manifest_payload = _manifest(payloads)
    try:
        partial.mkdir(mode=0o700)
        for name, payload in sorted(payloads.items()):
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", manifest_payload)
        verified = verify_production_resource_operation_package(
            partial, normalizer_path=normalizer_path, binder_path=binder_path
        )
        directory_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
        return ProductionResourceOperationPackage(
            output,
            verified.channel,
            verified.run_id,
            verified.operation_count,
            verified.binding_count,
            verified.confirmed_process_count,
            verified.unresolved_process_count,
            verified.manifest_sha256,
        )
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def verify_production_resource_operation_package(
    directory: Path, *, normalizer_path: Path, binder_path: Path
) -> ProductionResourceOperationPackage:
    """Replay every derived byte from the exact packaged source bytes."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionResourceOperationPackageError("package root is unsafe")
    actual: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionResourceOperationPackageError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            actual[path.relative_to(root).as_posix()] = _regular_bytes(
                path, path.as_posix()
            )
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionResourceOperationPackageError(
                "package contains an unsupported entry"
            )
    manifest_payload = actual.pop("SHA256SUMS", None)
    if (
        set(actual) != _SOURCE_NAMES | _OUTPUT_NAMES
        or manifest_payload is None
        or manifest_payload != _manifest(actual)
    ):
        raise ProductionResourceOperationPackageError(
            "package checksum manifest disagrees"
        )
    result = _replay(
        actual, normalizer_path=Path(normalizer_path), binder_path=Path(binder_path)
    )
    return ProductionResourceOperationPackage(
        root,
        result.channel,
        result.run_id,
        result.operation_count,
        result.binding_count,
        result.confirmed_process_count,
        result.unresolved_process_count,
        _sha256(manifest_payload),
    )
