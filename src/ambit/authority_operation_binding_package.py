"""Atomic source-bound package for canonical authority-operation bindings."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .authority_operation_binding import bind_authority_operations
from .pilot_task_process_projection import PilotTaskProcessProjection
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.authority_operation_binding_support import (
    AuthorityOperationBindingSupportSet,
)
from .schemas.authority_operation_bindings import AuthorityOperationBindingSet
from .schemas.operation_records import OperationRecord
from .storage.json_authority_operation_binding_support import (
    decode_authority_operation_binding_support_set,
    encode_authority_operation_binding_support_set,
)
from .storage.json_authority_operation_bindings import (
    decode_authority_operation_binding_set,
    encode_authority_operation_binding_set,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
)
from .storage.jsonl_canonical_records import (
    decode_canonical_record_line,
    encode_canonical_record,
)


AUTHORITY_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.authority-operation-binding-package-provenance/v0.1"
)
_PAYLOAD_NAMES = (
    "authority-operation-binding-support.json",
    "authority-operation-bindings.json",
    "authority-operation-binding-provenance.json",
    "source-operations.jsonl",
    "source-task-process-projection.json",
)


class AuthorityOperationBindingPackageError(ValueError):
    """Raised when a binding package cannot be proven exact."""


@dataclass(frozen=True)
class AuthorityOperationBindingPackage:
    directory: Path
    bindings: AuthorityOperationBindingSet
    support: AuthorityOperationBindingSupportSet


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_binder(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.authority_operation_binding",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityOperationBindingPackageError(
            "binder source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise AuthorityOperationBindingPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AuthorityOperationBindingPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    payload = b"".join(chunks)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise AuthorityOperationBindingPackageError(f"{field} changed while read")
    return payload


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _canonical_json(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _decode_sources(
    operation_payload: bytes, projection_payload: bytes
) -> tuple[tuple[OperationRecord, ...], PilotTaskProcessProjection]:
    try:
        operations: list[OperationRecord] = []
        for line in operation_payload.splitlines(keepends=True):
            record = decode_canonical_record_line(line)
            if not isinstance(record, OperationRecord):
                raise AuthorityOperationBindingPackageError(
                    "operation source contains a non-operation record"
                )
            if encode_canonical_record(record) != line:
                raise AuthorityOperationBindingPackageError(
                    "operation source is noncanonical"
                )
            operations.append(record)
        projection = decode_pilot_task_process_projection(projection_payload)
        if encode_pilot_task_process_projection(projection) != projection_payload:
            raise AuthorityOperationBindingPackageError(
                "task projection source is noncanonical"
            )
    except AuthorityOperationBindingPackageError:
        raise
    except (TypeError, ValueError) as exc:
        raise AuthorityOperationBindingPackageError(
            "authority binding source replay failed"
        ) from exc
    if not operations:
        raise AuthorityOperationBindingPackageError(
            "operation source must not be empty"
        )
    return tuple(operations), projection


def _derive(
    operation_payload: bytes, projection_payload: bytes
) -> tuple[AuthorityOperationBindingSet, AuthorityOperationBindingSupportSet]:
    operations, projection = _decode_sources(operation_payload, projection_payload)
    try:
        return bind_authority_operations(
            operations=operations,
            task_projection=projection,
            source_operation_stream_sha256=_sha256(operation_payload),
            source_task_projection_sha256=_sha256(projection_payload),
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityOperationBindingPackageError(
            "authority operation binding failed"
        ) from exc


def _provenance(
    *,
    operation_payload: bytes,
    projection_payload: bytes,
    binding_payload: bytes,
    support_payload: bytes,
    binder_payload: bytes,
    bindings: AuthorityOperationBindingSet,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                AUTHORITY_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "run_id": bindings.run_id,
            "operation_stream_sha256": _sha256(operation_payload),
            "operation_stream_size_bytes": len(operation_payload),
            "task_projection_sha256": _sha256(projection_payload),
            "task_projection_size_bytes": len(projection_payload),
            "bindings_sha256": _sha256(binding_payload),
            "binding_count": len(bindings.bindings),
            "support_sha256": _sha256(support_payload),
            "confirmed_binding_count": sum(
                bool(item.supporting_record_ids) for item in bindings.bindings
            ),
            "binder_sha256": _sha256(binder_payload),
        }
    )


def materialize_authority_operation_binding_package(
    *,
    operation_stream: Path,
    task_projection: Path,
    expected_operation_stream_sha256: str,
    expected_task_projection_sha256: str,
    binder_path: Path,
    destination: Path,
) -> AuthorityOperationBindingPackage:
    """Derive, seal, and pre-publication replay one complete binding package."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise AuthorityOperationBindingPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise AuthorityOperationBindingPackageError(
            "destination parent must be a real directory"
        )
    operation_payload = _regular_bytes(Path(operation_stream), "operation stream")
    projection_payload = _regular_bytes(Path(task_projection), "task projection")
    if _sha256(operation_payload) != expected_operation_stream_sha256:
        raise AuthorityOperationBindingPackageError(
            "declared operation stream digest disagrees"
        )
    if _sha256(projection_payload) != expected_task_projection_sha256:
        raise AuthorityOperationBindingPackageError(
            "declared task projection digest disagrees"
        )
    binder_payload = _bound_binder(_regular_bytes(Path(binder_path), "binder"))
    bindings, support = _derive(operation_payload, projection_payload)
    binding_payload = encode_authority_operation_binding_set(bindings)
    support_payload = encode_authority_operation_binding_support_set(support)
    provenance_payload = _provenance(
        operation_payload=operation_payload,
        projection_payload=projection_payload,
        binding_payload=binding_payload,
        support_payload=support_payload,
        binder_payload=binder_payload,
        bindings=bindings,
    )
    payloads = {
        "source-operations.jsonl": operation_payload,
        "source-task-process-projection.json": projection_payload,
        "authority-operation-bindings.json": binding_payload,
        "authority-operation-binding-support.json": support_payload,
        "authority-operation-binding-provenance.json": provenance_payload,
    }
    try:
        partial.mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        replayed = verify_authority_operation_binding_package(
            directory=partial, binder_path=binder_path
        )
        if replayed.bindings != bindings or replayed.support != support:
            raise AuthorityOperationBindingPackageError(
                "pre-publication authority binding replay disagrees"
            )
        descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.rename(partial, output)
        parent = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return AuthorityOperationBindingPackage(output, bindings, support)


def verify_authority_operation_binding_package(
    *, directory: Path, binder_path: Path
) -> AuthorityOperationBindingPackage:
    """Recompute every binding and support record from preserved source bytes."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityOperationBindingPackageError(
            "binding package root must be an absolute real directory"
        )
    if {item.name for item in root.iterdir()} != set(_PAYLOAD_NAMES) | {
        "SHA256SUMS"
    }:
        raise AuthorityOperationBindingPackageError(
            "binding package file set is invalid"
        )
    payloads = {name: _regular_bytes(root / name, name) for name in _PAYLOAD_NAMES}
    manifest = _regular_bytes(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(payloads):
        raise AuthorityOperationBindingPackageError(
            "binding package checksum manifest disagrees"
        )
    binder_payload = _bound_binder(_regular_bytes(Path(binder_path), "binder"))
    bindings, support = _derive(
        payloads["source-operations.jsonl"],
        payloads["source-task-process-projection.json"],
    )
    binding_payload = encode_authority_operation_binding_set(bindings)
    support_payload = encode_authority_operation_binding_support_set(support)
    expected_provenance = _provenance(
        operation_payload=payloads["source-operations.jsonl"],
        projection_payload=payloads["source-task-process-projection.json"],
        binding_payload=binding_payload,
        support_payload=support_payload,
        binder_payload=binder_payload,
        bindings=bindings,
    )
    try:
        observed_bindings = decode_authority_operation_binding_set(
            payloads["authority-operation-bindings.json"]
        )
        observed_support = decode_authority_operation_binding_support_set(
            payloads["authority-operation-binding-support.json"]
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityOperationBindingPackageError(
            "binding package derived artifact is invalid"
        ) from exc
    if (
        observed_bindings != bindings
        or observed_support != support
        or payloads["authority-operation-bindings.json"] != binding_payload
        or payloads["authority-operation-binding-support.json"] != support_payload
        or payloads["authority-operation-binding-provenance.json"]
        != expected_provenance
    ):
        raise AuthorityOperationBindingPackageError(
            "binding package replay disagrees with exact sources"
        )
    return AuthorityOperationBindingPackage(root, bindings, support)
