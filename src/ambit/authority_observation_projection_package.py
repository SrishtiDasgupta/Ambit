"""Atomic, source-bound authority-observation projection packages."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .authority_observation_projection import (
    AuthorityObservationProjectionError,
    project_filesystem_authority_observations,
    project_network_authority_observations,
)
from .schemas.task_authority import AuthorityObservation
from .storage.json_filesystem_process_bindings import (
    decode_filesystem_process_binding_set,
)
from .storage.json_network_process_bindings import (
    decode_network_process_binding_set,
)
from .storage.json_task_authority import (
    decode_authority_observations,
    encode_authority_observations,
)
from .storage.jsonl_filesystem_operations import (
    decode_filesystem_operation_stream,
)
from .storage.jsonl_network_operations import decode_network_operation_stream


AUTHORITY_OBSERVATION_PROJECTION_PROVENANCE_SCHEMA_V01 = (
    "ambit.authority-observation-projection-provenance/v0.1"
)
_PAYLOAD_NAMES = (
    "authority-observation-projection-provenance.json",
    "authority-observations.jsonl",
    "source-operations.jsonl",
    "source-process-bindings.json",
)
_CHANNELS = {"filesystem", "network"}


class AuthorityObservationProjectionPackageError(ValueError):
    """Raised when a projection package cannot be proven exact."""


@dataclass(frozen=True)
class AuthorityObservationProjectionPackage:
    directory: Path
    observations: tuple[AuthorityObservation, ...]


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise AuthorityObservationProjectionPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AuthorityObservationProjectionPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (  # noqa: E731 - compact immutable identity tuple
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after):
        raise AuthorityObservationProjectionPackageError(f"{field} changed while read")
    return b"".join(chunks)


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


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise AuthorityObservationProjectionPackageError(
            f"{field} must be canonical text"
        )
    return value


def _project(
    *,
    channel: str,
    operation_payload: bytes,
    binding_payload: bytes,
    contract_task_id: str,
    task_vertex_id: str,
) -> tuple[tuple[AuthorityObservation, ...], object]:
    try:
        if channel == "filesystem":
            bindings = decode_filesystem_process_binding_set(binding_payload)
            operations = decode_filesystem_operation_stream(
                operation_payload, expected_run_id=bindings.run_id
            )
            observations = project_filesystem_authority_observations(
                operations=operations,
                bindings=bindings,
                contract_task_id=contract_task_id,
                task_vertex_id=task_vertex_id,
            )
        elif channel == "network":
            bindings = decode_network_process_binding_set(binding_payload)
            operations = decode_network_operation_stream(
                operation_payload, expected_run_id=bindings.run_id
            )
            observations = project_network_authority_observations(
                operations=operations,
                bindings=bindings,
                contract_task_id=contract_task_id,
                task_vertex_id=task_vertex_id,
            )
        else:
            raise AuthorityObservationProjectionPackageError(
                "channel must be filesystem or network"
            )
    except AuthorityObservationProjectionPackageError:
        raise
    except (TypeError, ValueError, AuthorityObservationProjectionError) as exc:
        raise AuthorityObservationProjectionPackageError(
            "authority-observation projection failed"
        ) from exc
    if _sha256(operation_payload) != bindings.source_operation_stream_sha256:
        raise AuthorityObservationProjectionPackageError(
            "operation source digest disagrees with process bindings"
        )
    if len(observations) != len(operations):
        raise AuthorityObservationProjectionPackageError(
            "authority-observation projection accounting is incomplete"
        )
    return observations, bindings


def _provenance(
    *,
    channel: str,
    run_id: str,
    contract_task_id: str,
    task_vertex_id: str,
    operation_payload: bytes,
    binding_payload: bytes,
    process_projection_sha256: str,
    process_stream_sha256: str,
    projector_payload: bytes,
    operation_count: int,
    observation_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                AUTHORITY_OBSERVATION_PROJECTION_PROVENANCE_SCHEMA_V01
            ),
            "channel": channel,
            "run_id": run_id,
            "contract_task_id": contract_task_id,
            "task_vertex_id": task_vertex_id,
            "source_operation_stream_sha256": _sha256(operation_payload),
            "source_operation_stream_size_bytes": len(operation_payload),
            "source_process_bindings_sha256": _sha256(binding_payload),
            "source_process_bindings_size_bytes": len(binding_payload),
            "source_process_projection_sha256": process_projection_sha256,
            "source_process_stream_sha256": process_stream_sha256,
            "projector_sha256": _sha256(projector_payload),
            "operation_count": operation_count,
            "observation_count": len(
                decode_authority_observations(observation_payload)
            ),
            "authority_observations_sha256": _sha256(observation_payload),
        }
    )


def _provenance_values(payload: bytes) -> dict[str, object]:
    fields = {
        "schema_version",
        "channel",
        "run_id",
        "contract_task_id",
        "task_vertex_id",
        "source_operation_stream_sha256",
        "source_operation_stream_size_bytes",
        "source_process_bindings_sha256",
        "source_process_bindings_size_bytes",
        "source_process_projection_sha256",
        "source_process_stream_sha256",
        "projector_sha256",
        "operation_count",
        "observation_count",
        "authority_observations_sha256",
    }
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthorityObservationProjectionPackageError(
            "projection provenance is invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or set(document) != fields
        or _canonical_json(document) != payload
        or document["schema_version"]
        != AUTHORITY_OBSERVATION_PROJECTION_PROVENANCE_SCHEMA_V01
        or document["channel"] not in _CHANNELS
    ):
        raise AuthorityObservationProjectionPackageError(
            "projection provenance is invalid"
        )
    for field in ("run_id", "contract_task_id", "task_vertex_id"):
        _text(document[field], field)
    return document


def materialize_authority_observation_projection(
    *,
    channel: str,
    operation_stream: Path,
    process_bindings: Path,
    destination: Path,
    contract_task_id: str,
    task_vertex_id: str,
    projector_path: Path,
) -> AuthorityObservationProjectionPackage:
    """Publish a complete projection only after source-bound semantic replay."""

    channel_value = _text(channel, "channel")
    contract_task = _text(contract_task_id, "contract_task_id")
    task_vertex = _text(task_vertex_id, "task_vertex_id")
    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise AuthorityObservationProjectionPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise AuthorityObservationProjectionPackageError(
            "destination parent must be a real directory"
        )
    operation_payload = _regular_bytes(Path(operation_stream), "operation stream")
    binding_payload = _regular_bytes(Path(process_bindings), "process bindings")
    projector_payload = _regular_bytes(Path(projector_path), "projector implementation")
    observations, bindings = _project(
        channel=channel_value,
        operation_payload=operation_payload,
        binding_payload=binding_payload,
        contract_task_id=contract_task,
        task_vertex_id=task_vertex,
    )
    observation_payload = encode_authority_observations(observations)
    provenance_payload = _provenance(
        channel=channel_value,
        run_id=bindings.run_id,
        contract_task_id=contract_task,
        task_vertex_id=task_vertex,
        operation_payload=operation_payload,
        binding_payload=binding_payload,
        process_projection_sha256=bindings.source_process_projection_sha256,
        process_stream_sha256=bindings.source_process_stream_sha256,
        projector_payload=projector_payload,
        operation_count=len(bindings.bindings),
        observation_payload=observation_payload,
    )
    payloads = {
        "authority-observation-projection-provenance.json": provenance_payload,
        "authority-observations.jsonl": observation_payload,
        "source-operations.jsonl": operation_payload,
        "source-process-bindings.json": binding_payload,
    }
    try:
        partial.mkdir(mode=0o700)
        for name in _PAYLOAD_NAMES:
            _write_once(partial / name, payloads[name])
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        verified = verify_authority_observation_projection(
            directory=partial, projector_path=projector_path
        )
        if verified.observations != observations:
            raise AuthorityObservationProjectionPackageError(
                "pre-publication projection replay disagrees"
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
    return AuthorityObservationProjectionPackage(output, observations)


def verify_authority_observation_projection(
    *, directory: Path, projector_path: Path
) -> AuthorityObservationProjectionPackage:
    """Replay an exact packaged projection with the supplied implementation."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityObservationProjectionPackageError(
            "projection root must be an absolute real directory"
        )
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise AuthorityObservationProjectionPackageError(
            "projection package cannot be listed"
        ) from exc
    if names != set(_PAYLOAD_NAMES) | {"SHA256SUMS"}:
        raise AuthorityObservationProjectionPackageError(
            "projection package file set is invalid"
        )
    payloads = {name: _regular_bytes(root / name, name) for name in _PAYLOAD_NAMES}
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise AuthorityObservationProjectionPackageError(
            "projection checksum manifest disagrees"
        )
    provenance = _provenance_values(
        payloads["authority-observation-projection-provenance.json"]
    )
    projector_payload = _regular_bytes(
        Path(projector_path), "projector implementation"
    )
    observations, bindings = _project(
        channel=provenance["channel"],  # type: ignore[arg-type]
        operation_payload=payloads["source-operations.jsonl"],
        binding_payload=payloads["source-process-bindings.json"],
        contract_task_id=provenance["contract_task_id"],  # type: ignore[arg-type]
        task_vertex_id=provenance["task_vertex_id"],  # type: ignore[arg-type]
    )
    expected_observations = encode_authority_observations(observations)
    expected_provenance = _provenance(
        channel=provenance["channel"],  # type: ignore[arg-type]
        run_id=bindings.run_id,
        contract_task_id=provenance["contract_task_id"],  # type: ignore[arg-type]
        task_vertex_id=provenance["task_vertex_id"],  # type: ignore[arg-type]
        operation_payload=payloads["source-operations.jsonl"],
        binding_payload=payloads["source-process-bindings.json"],
        process_projection_sha256=bindings.source_process_projection_sha256,
        process_stream_sha256=bindings.source_process_stream_sha256,
        projector_payload=projector_payload,
        operation_count=len(bindings.bindings),
        observation_payload=expected_observations,
    )
    try:
        observed = decode_authority_observations(
            payloads["authority-observations.jsonl"]
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityObservationProjectionPackageError(
            "packaged authority observations are invalid"
        ) from exc
    if (
        observed != observations
        or payloads["authority-observations.jsonl"] != expected_observations
        or payloads["authority-observation-projection-provenance.json"]
        != expected_provenance
    ):
        raise AuthorityObservationProjectionPackageError(
            "projection package disagrees with exact sources and implementation"
        )
    return AuthorityObservationProjectionPackage(root, observed)
