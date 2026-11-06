"""Atomic source-bound packages for production operation normalization."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_operation_normalizer import normalize_production_operations
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.operation_records import OperationRecord
from .storage.json_apptainer_invocation import (
    decode_apptainer_invocation_observation,
    encode_apptainer_invocation_observation,
)
from .storage.json_pilot_task_process_projection import (
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
)
from .storage.jsonl_canonical_records import (
    decode_canonical_record_line,
    encode_canonical_record,
)
from .storage.jsonl_process_sensor_records import (
    decode_process_sensor_stream,
    encode_process_sensor_record,
)


PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-operation-normalization-provenance/v0.1"
)
PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V02 = (
    "ambit.production-operation-normalization-provenance/v0.2"
)
_BASE_FILES = {
    "operations.jsonl",
    "provenance.json",
    "source/process.jsonl",
    "source/task-process-projection.json",
}
_APPTAINER_FILE = "source/apptainer-invocation.json"
_EXECUTABLE_BINDINGS_FILE = "source/trusted-executable-bindings.json"
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionOperationNormalizationPackageError(ValueError):
    """Raised when a normalization package is unsafe or cannot be replayed."""


@dataclass(frozen=True)
class ProductionOperationNormalizationPackage:
    directory: Path
    operations: tuple[OperationRecord, ...]
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_normalizer(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_operation_normalizer",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionOperationNormalizationPackageError(
            "normalizer source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionOperationNormalizationPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_FILE_BYTES
        ):
            raise ProductionOperationNormalizationPackageError(
                f"{field} must be a nonempty bounded regular file"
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
        raise ProductionOperationNormalizationPackageError(
            f"{field} changed while being read"
        )
    return payload


def _write_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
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


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ProductionOperationNormalizationPackageError(
            f"{field} must be canonical text"
        )
    return value


def _executable_bindings(payload: bytes | None, run_id: str) -> dict[int, str]:
    if payload is None:
        return {}
    try:
        document = json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProductionOperationNormalizationPackageError(
            "trusted executable bindings are invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or set(document) != {"schema_version", "run_id", "bindings"}
        or document.get("schema_version")
        != "ambit.trusted-executable-bindings/v0.1"
        or document.get("run_id") != run_id
        or _canonical_json(document) != payload
        or not isinstance(document.get("bindings"), list)
        or not document["bindings"]
    ):
        raise ProductionOperationNormalizationPackageError(
            "trusted executable bindings are invalid"
        )
    result: dict[int, str] = {}
    for item in document["bindings"]:
        if (
            not isinstance(item, dict)
            or set(item) != {"source_sequence", "executable_sha256"}
            or item.get("source_sequence") in result
        ):
            raise ProductionOperationNormalizationPackageError(
                "trusted executable bindings are invalid"
            )
        result[item["source_sequence"]] = item["executable_sha256"]
    if tuple(result) != tuple(sorted(result)):
        raise ProductionOperationNormalizationPackageError(
            "trusted executable bindings are invalid"
        )
    return result


def _decode_sources(
    *,
    run_id: str,
    process_payload: bytes,
    projection_payload: bytes,
    apptainer_payload: bytes | None,
    executable_bindings_payload: bytes | None,
) -> tuple[OperationRecord, ...]:
    try:
        records = decode_process_sensor_stream(process_payload)
        if (
            b"".join(encode_process_sensor_record(item) for item in records)
            != process_payload
        ):
            raise ProductionOperationNormalizationPackageError(
                "process source is noncanonical"
            )
        projection = decode_pilot_task_process_projection(projection_payload)
        if encode_pilot_task_process_projection(projection) != projection_payload:
            raise ProductionOperationNormalizationPackageError(
                "process projection source is noncanonical"
            )
        if apptainer_payload is None:
            invocations = ()
        else:
            invocation = decode_apptainer_invocation_observation(apptainer_payload)
            if (
                encode_apptainer_invocation_observation(invocation)
                != apptainer_payload
            ):
                raise ProductionOperationNormalizationPackageError(
                    "Apptainer source is noncanonical"
                )
            invocations = (invocation,)
        executable_bindings = _executable_bindings(
            executable_bindings_payload, run_id
        )
        return normalize_production_operations(
            run_id=run_id,
            process_records=records,
            process_projection=projection,
            apptainer_invocations=invocations,
            trusted_executable_sha256s=executable_bindings,
            trusted_executable_artifact_id=(
                "trusted-executable-identity-package"
                if executable_bindings_payload is not None
                else None
            ),
            process_artifact_id="process-lifecycle-stream",
            projection_artifact_id="task-process-projection",
            apptainer_artifact_id="apptainer-invocation-observation",
        )
    except ProductionOperationNormalizationPackageError:
        raise
    except (TypeError, ValueError) as exc:
        raise ProductionOperationNormalizationPackageError(
            "production operation source replay failed"
        ) from exc


def _operations_payload(operations: tuple[OperationRecord, ...]) -> bytes:
    return b"".join(encode_canonical_record(item) for item in operations)


def _decode_operations(payload: bytes) -> tuple[OperationRecord, ...]:
    result: list[OperationRecord] = []
    try:
        for line in payload.splitlines(keepends=True):
            value = decode_canonical_record_line(line)
            if not isinstance(value, OperationRecord):
                raise ProductionOperationNormalizationPackageError(
                    "operation output contains a non-operation record"
                )
            if encode_canonical_record(value) != line:
                raise ProductionOperationNormalizationPackageError(
                    "operation output is noncanonical"
                )
            result.append(value)
    except ProductionOperationNormalizationPackageError:
        raise
    except (TypeError, ValueError) as exc:
        raise ProductionOperationNormalizationPackageError(
            "operation output is invalid"
        ) from exc
    if not result:
        raise ProductionOperationNormalizationPackageError(
            "operation output must not be empty"
        )
    return tuple(result)


def _provenance(
    *,
    run_id: str,
    process_payload: bytes,
    projection_payload: bytes,
    apptainer_payload: bytes | None,
    executable_bindings_payload: bytes | None,
    normalizer_payload: bytes,
    operation_payload: bytes,
    operation_count: int,
) -> bytes:
    document: dict[str, object] = {
        "schema_version": (
            PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V02
            if executable_bindings_payload is not None
            else PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V01
        ),
        "run_id": run_id,
        "process_stream_sha256": _sha256(process_payload),
        "process_stream_size_bytes": len(process_payload),
        "process_projection_sha256": _sha256(projection_payload),
        "process_projection_size_bytes": len(projection_payload),
        "apptainer_observation_sha256": (
            _sha256(apptainer_payload)
            if apptainer_payload is not None
            else None
        ),
        "apptainer_observation_size_bytes": (
            len(apptainer_payload) if apptainer_payload is not None else None
        ),
        "normalizer_sha256": _sha256(normalizer_payload),
        "operation_count": operation_count,
        "operations_sha256": _sha256(operation_payload),
        "operations_size_bytes": len(operation_payload),
        "scheduler_operations_derived": False,
    }
    if executable_bindings_payload is not None:
        document["trusted_executable_bindings_sha256"] = _sha256(
            executable_bindings_payload
        )
        document["trusted_executable_bindings_size_bytes"] = len(
            executable_bindings_payload
        )
    return _canonical_json(document)


def _provenance_values(payload: bytes) -> dict[str, object]:
    common_fields = {
        "schema_version",
        "run_id",
        "process_stream_sha256",
        "process_stream_size_bytes",
        "process_projection_sha256",
        "process_projection_size_bytes",
        "apptainer_observation_sha256",
        "apptainer_observation_size_bytes",
        "normalizer_sha256",
        "operation_count",
        "operations_sha256",
        "operations_size_bytes",
        "scheduler_operations_derived",
    }
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionOperationNormalizationPackageError(
            "normalization provenance is invalid"
        ) from exc
    schema = document.get("schema_version") if isinstance(document, dict) else None
    fields = set(common_fields)
    if schema == PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V02:
        fields.update(
            {
                "trusted_executable_bindings_sha256",
                "trusted_executable_bindings_size_bytes",
            }
        )
    if (
        not isinstance(document, dict)
        or set(document) != fields
        or _canonical_json(document) != payload
        or schema
        not in {
            PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V01,
            PRODUCTION_OPERATION_NORMALIZATION_PROVENANCE_SCHEMA_V02,
        }
        or document["scheduler_operations_derived"] is not False
    ):
        raise ProductionOperationNormalizationPackageError(
            "normalization provenance is invalid"
        )
    _text(document["run_id"], "run_id")
    return document


def materialize_production_operation_normalization_package(
    *,
    run_id: str,
    process_stream_path: Path,
    process_projection_path: Path,
    apptainer_observation_path: Path | None,
    expected_process_stream_sha256: str,
    expected_process_projection_sha256: str,
    expected_apptainer_observation_sha256: str | None,
    normalizer_path: Path,
    destination: Path,
    trusted_executable_bindings_path: Path | None = None,
    expected_trusted_executable_bindings_sha256: str | None = None,
) -> ProductionOperationNormalizationPackage:
    """Publish one exact normalization and independently replay it first."""

    run = _text(run_id, "run_id")
    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise ProductionOperationNormalizationPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionOperationNormalizationPackageError(
            "destination parent must be a real directory"
        )
    process_payload = _regular_bytes(Path(process_stream_path), "process stream")
    projection_payload = _regular_bytes(
        Path(process_projection_path), "process projection"
    )
    if _sha256(process_payload) != expected_process_stream_sha256:
        raise ProductionOperationNormalizationPackageError(
            "process stream digest disagrees"
        )
    if _sha256(projection_payload) != expected_process_projection_sha256:
        raise ProductionOperationNormalizationPackageError(
            "process projection digest disagrees"
        )
    if (apptainer_observation_path is None) != (
        expected_apptainer_observation_sha256 is None
    ):
        raise ProductionOperationNormalizationPackageError(
            "Apptainer observation digest declaration disagrees"
        )
    apptainer_payload = (
        _regular_bytes(Path(apptainer_observation_path), "Apptainer observation")
        if apptainer_observation_path is not None
        else None
    )
    if (
        apptainer_payload is not None
        and _sha256(apptainer_payload) != expected_apptainer_observation_sha256
    ):
        raise ProductionOperationNormalizationPackageError(
            "Apptainer observation digest disagrees"
        )
    if (trusted_executable_bindings_path is None) != (
        expected_trusted_executable_bindings_sha256 is None
    ):
        raise ProductionOperationNormalizationPackageError(
            "trusted executable binding digest declaration disagrees"
        )
    executable_bindings_payload = (
        _regular_bytes(
            Path(trusted_executable_bindings_path),
            "trusted executable bindings",
        )
        if trusted_executable_bindings_path is not None
        else None
    )
    if (
        executable_bindings_payload is not None
        and _sha256(executable_bindings_payload)
        != expected_trusted_executable_bindings_sha256
    ):
        raise ProductionOperationNormalizationPackageError(
            "trusted executable binding digest disagrees"
        )
    normalizer_payload = _bound_normalizer(
        _regular_bytes(Path(normalizer_path), "normalizer")
    )
    operations = _decode_sources(
        run_id=run,
        process_payload=process_payload,
        projection_payload=projection_payload,
        apptainer_payload=apptainer_payload,
        executable_bindings_payload=executable_bindings_payload,
    )
    operation_payload = _operations_payload(operations)
    provenance_payload = _provenance(
        run_id=run,
        process_payload=process_payload,
        projection_payload=projection_payload,
        apptainer_payload=apptainer_payload,
        executable_bindings_payload=executable_bindings_payload,
        normalizer_payload=normalizer_payload,
        operation_payload=operation_payload,
        operation_count=len(operations),
    )
    payloads = {
        "operations.jsonl": operation_payload,
        "provenance.json": provenance_payload,
        "source/process.jsonl": process_payload,
        "source/task-process-projection.json": projection_payload,
    }
    if apptainer_payload is not None:
        payloads[_APPTAINER_FILE] = apptainer_payload
    if executable_bindings_payload is not None:
        payloads[_EXECUTABLE_BINDINGS_FILE] = executable_bindings_payload
    manifest_payload = _manifest(payloads)
    try:
        partial.mkdir(mode=0o700)
        for name in sorted(payloads):
            _write_once(partial / name, payloads[name])
        _write_once(partial / "SHA256SUMS", manifest_payload)
        verified = verify_production_operation_normalization_package(
            partial, normalizer_path=normalizer_path
        )
        if verified.operations != operations:
            raise ProductionOperationNormalizationPackageError(
                "pre-publication normalization replay disagrees"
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
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionOperationNormalizationPackage(
        output, operations, _sha256(manifest_payload)
    )


def verify_production_operation_normalization_package(
    directory: Path, *, normalizer_path: Path
) -> ProductionOperationNormalizationPackage:
    """Recompute canonical operations from every packaged source byte."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionOperationNormalizationPackageError(
            "normalization root must be an absolute real directory"
        )
    try:
        actual_files = {
            item.relative_to(root).as_posix()
            for item in root.rglob("*")
            if item.is_file() or item.is_symlink()
        }
    except OSError as exc:
        raise ProductionOperationNormalizationPackageError(
            "normalization package cannot be listed"
        ) from exc
    optional_files = actual_files - _BASE_FILES - {"SHA256SUMS"}
    if (
        not (_BASE_FILES | {"SHA256SUMS"}).issubset(actual_files)
        or optional_files
        - {_APPTAINER_FILE, _EXECUTABLE_BINDINGS_FILE}
    ):
        raise ProductionOperationNormalizationPackageError(
            "normalization package file set is invalid"
        )
    payload_names = actual_files - {"SHA256SUMS"}
    payloads = {
        name: _regular_bytes(root / name, name) for name in sorted(payload_names)
    }
    manifest_payload = _regular_bytes(root / "SHA256SUMS", "SHA256SUMS")
    if manifest_payload != _manifest(payloads):
        raise ProductionOperationNormalizationPackageError(
            "normalization checksum manifest disagrees"
        )
    provenance = _provenance_values(payloads["provenance.json"])
    has_apptainer = _APPTAINER_FILE in payloads
    if has_apptainer != (provenance["apptainer_observation_sha256"] is not None):
        raise ProductionOperationNormalizationPackageError(
            "normalization Apptainer source presence disagrees"
        )
    has_executable_bindings = _EXECUTABLE_BINDINGS_FILE in payloads
    if has_executable_bindings != (
        provenance.get("trusted_executable_bindings_sha256") is not None
    ):
        raise ProductionOperationNormalizationPackageError(
            "normalization trusted executable source presence disagrees"
        )
    normalizer_payload = _bound_normalizer(
        _regular_bytes(Path(normalizer_path), "normalizer")
    )
    operations = _decode_sources(
        run_id=provenance["run_id"],  # type: ignore[arg-type]
        process_payload=payloads["source/process.jsonl"],
        projection_payload=payloads["source/task-process-projection.json"],
        apptainer_payload=payloads.get(_APPTAINER_FILE),
        executable_bindings_payload=payloads.get(_EXECUTABLE_BINDINGS_FILE),
    )
    expected_operation_payload = _operations_payload(operations)
    expected_provenance = _provenance(
        run_id=provenance["run_id"],  # type: ignore[arg-type]
        process_payload=payloads["source/process.jsonl"],
        projection_payload=payloads["source/task-process-projection.json"],
        apptainer_payload=payloads.get(_APPTAINER_FILE),
        executable_bindings_payload=payloads.get(_EXECUTABLE_BINDINGS_FILE),
        normalizer_payload=normalizer_payload,
        operation_payload=expected_operation_payload,
        operation_count=len(operations),
    )
    observed_operations = _decode_operations(payloads["operations.jsonl"])
    if (
        observed_operations != operations
        or payloads["operations.jsonl"] != expected_operation_payload
        or payloads["provenance.json"] != expected_provenance
    ):
        raise ProductionOperationNormalizationPackageError(
            "normalization package replay disagrees with exact sources"
        )
    return ProductionOperationNormalizationPackage(
        root, operations, _sha256(manifest_payload)
    )
