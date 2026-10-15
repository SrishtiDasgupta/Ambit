"""Atomic assembly of independently replayed authority-observation projections."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .authority_observation_projection_package import (
    AuthorityObservationProjectionPackageError,
    verify_authority_observation_projection,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.task_authority import AuthorityObservation
from .storage.json_task_authority import (
    decode_authority_observations,
    encode_authority_observations,
)


AUTHORITY_OBSERVATION_ASSEMBLY_PROVENANCE_SCHEMA_V01 = (
    "ambit.authority-observation-assembly-provenance/v0.1"
)
_CHANNELS = ("canonical", "filesystem", "network")
_PROJECTION_FILES = (
    "SHA256SUMS",
    "authority-observation-projection-provenance.json",
    "authority-observations.jsonl",
    "source-bindings.json",
    "source-operations.jsonl",
)
_ROOT_FILES = ("SHA256SUMS", "authority-observations.jsonl", "provenance.json")
_MODULE_NAME = "src.ambit.authority_observation_assembly_package"


class AuthorityObservationAssemblyPackageError(ValueError):
    """Raised when projected authority evidence cannot be assembled exactly."""


@dataclass(frozen=True)
class AuthorityObservationAssemblyPackage:
    directory: Path
    observations: tuple[AuthorityObservation, ...]
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise AuthorityObservationAssemblyPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AuthorityObservationAssemblyPackageError(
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
        raise AuthorityObservationAssemblyPackageError(f"{field} changed while read")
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


def _bound_assembler(path: Path) -> bytes:
    payload = _regular_bytes(path, "assembler implementation")
    try:
        return require_loaded_module_source(
            module_name=_MODULE_NAME,
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityObservationAssemblyPackageError(
            "assembler source disagrees with loaded implementation"
        ) from exc


def _projection_payloads(root: Path, channel: str) -> dict[str, bytes]:
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityObservationAssemblyPackageError(
            f"{channel} projection must be an absolute real directory"
        )
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise AuthorityObservationAssemblyPackageError(
            f"{channel} projection cannot be listed"
        ) from exc
    if names != set(_PROJECTION_FILES):
        raise AuthorityObservationAssemblyPackageError(
            f"{channel} projection file set is invalid"
        )
    return {
        name: _regular_bytes(root / name, f"{channel} projection {name}")
        for name in _PROJECTION_FILES
    }


def _package_payloads(
    root: Path, *, require_manifest: bool = True
) -> dict[str, bytes]:
    try:
        root_names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise AuthorityObservationAssemblyPackageError(
            "assembly package cannot be listed"
        ) from exc
    expected_root_names = set(_ROOT_FILES) | {"source"}
    if not require_manifest:
        expected_root_names.remove("SHA256SUMS")
    if root_names != expected_root_names:
        raise AuthorityObservationAssemblyPackageError(
            "assembly package root file set is invalid"
        )
    source = root / "source"
    if source.is_symlink() or not source.is_dir():
        raise AuthorityObservationAssemblyPackageError(
            "assembly source root must be a real directory"
        )
    if {item.name for item in source.iterdir()} != set(_CHANNELS):
        raise AuthorityObservationAssemblyPackageError(
            "assembly source channel set is invalid"
        )
    payloads = {
        name: _regular_bytes(root / name, name)
        for name in _ROOT_FILES
        if name != "SHA256SUMS"
    }
    for channel in _CHANNELS:
        channel_root = source / channel
        if channel_root.is_symlink() or not channel_root.is_dir():
            raise AuthorityObservationAssemblyPackageError(
                f"{channel} packaged projection must be a real directory"
            )
        if {item.name for item in channel_root.iterdir()} != set(_PROJECTION_FILES):
            raise AuthorityObservationAssemblyPackageError(
                f"{channel} packaged projection file set is invalid"
            )
        for name in _PROJECTION_FILES:
            relative = f"source/{channel}/{name}"
            payloads[relative] = _regular_bytes(channel_root / name, relative)
    return payloads


def _projection_metadata(root: Path, expected_channel: str) -> dict[str, object]:
    payload = _regular_bytes(
        root / "authority-observation-projection-provenance.json",
        f"{expected_channel} projection provenance",
    )
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthorityObservationAssemblyPackageError(
            f"{expected_channel} projection provenance is invalid"
        ) from exc
    required = {
        "channel",
        "run_id",
        "contract_task_id",
        "task_vertex_id",
        "authority_observations_sha256",
        "observation_count",
    }
    if (
        not isinstance(value, dict)
        or not required.issubset(value)
        or value["channel"] != expected_channel
    ):
        raise AuthorityObservationAssemblyPackageError(
            f"{expected_channel} projection provenance is invalid"
        )
    return value


def _assemble(
    *,
    root: Path,
    projector_path: Path,
) -> tuple[
    tuple[AuthorityObservation, ...],
    str,
    str,
    str,
    dict[str, dict[str, object]],
]:
    observations: list[AuthorityObservation] = []
    metadata: dict[str, dict[str, object]] = {}
    for channel in _CHANNELS:
        channel_root = root / "source" / channel
        try:
            package = verify_authority_observation_projection(
                directory=channel_root,
                projector_path=projector_path,
            )
        except AuthorityObservationProjectionPackageError as exc:
            raise AuthorityObservationAssemblyPackageError(
                f"{channel} projection replay failed"
            ) from exc
        values = _projection_metadata(channel_root, channel)
        packaged_observations = _regular_bytes(
            channel_root / "authority-observations.jsonl",
            f"{channel} observations",
        )
        if (
            values["observation_count"] != len(package.observations)
            or values["authority_observations_sha256"]
            != _sha256(packaged_observations)
        ):
            raise AuthorityObservationAssemblyPackageError(
                f"{channel} projection accounting disagrees"
            )
        metadata[channel] = {
            "manifest_sha256": _sha256(
                _regular_bytes(channel_root / "SHA256SUMS", f"{channel} manifest")
            ),
            "observations_sha256": values["authority_observations_sha256"],
            "observation_count": values["observation_count"],
        }
        observations.extend(package.observations)
    identities = {
        (
            values["run_id"],
            values["contract_task_id"],
            values["task_vertex_id"],
        )
        for channel in _CHANNELS
        for values in [_projection_metadata(root / "source" / channel, channel)]
    }
    if len(identities) != 1:
        raise AuthorityObservationAssemblyPackageError(
            "projection run, contract task, or task vertex disagrees"
        )
    run_id, contract_task_id, task_vertex_id = identities.pop()
    try:
        merged = decode_authority_observations(
            encode_authority_observations(tuple(observations))
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityObservationAssemblyPackageError(
            "cross-channel authority observations are invalid or duplicated"
        ) from exc
    return (
        merged,
        str(run_id),
        str(contract_task_id),
        str(task_vertex_id),
        metadata,
    )


def _provenance(
    *,
    observations: tuple[AuthorityObservation, ...],
    run_id: str,
    contract_task_id: str,
    task_vertex_id: str,
    source_packages: dict[str, dict[str, object]],
    projector_payload: bytes,
    assembler_payload: bytes,
) -> bytes:
    observation_payload = encode_authority_observations(observations)
    return _canonical_json(
        {
            "schema_version": AUTHORITY_OBSERVATION_ASSEMBLY_PROVENANCE_SCHEMA_V01,
            "run_id": run_id,
            "contract_task_id": contract_task_id,
            "task_vertex_id": task_vertex_id,
            "channels": list(_CHANNELS),
            "source_packages": source_packages,
            "projector_sha256": _sha256(projector_payload),
            "assembler_sha256": _sha256(assembler_payload),
            "observation_count": len(observations),
            "authority_observations_sha256": _sha256(observation_payload),
        }
    )


def materialize_authority_observation_assembly(
    *,
    canonical_projection: Path,
    filesystem_projection: Path,
    network_projection: Path,
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
) -> AuthorityObservationAssemblyPackage:
    """Snapshot, replay, and atomically merge three projection packages."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise AuthorityObservationAssemblyPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise AuthorityObservationAssemblyPackageError(
            "destination parent must be a real directory"
        )
    source_roots = {
        "canonical": Path(canonical_projection),
        "filesystem": Path(filesystem_projection),
        "network": Path(network_projection),
    }
    snapshots = {
        channel: _projection_payloads(source_roots[channel], channel)
        for channel in _CHANNELS
    }
    projector_payload = _regular_bytes(Path(projector_path), "projector implementation")
    assembler_payload = _bound_assembler(Path(assembler_path))
    try:
        partial.mkdir(mode=0o700)
        for channel in _CHANNELS:
            for name in _PROJECTION_FILES:
                _write_once(partial / "source" / channel / name, snapshots[channel][name])
        observations, run_id, contract_task_id, task_vertex_id, metadata = _assemble(
            root=partial,
            projector_path=projector_path,
        )
        observation_payload = encode_authority_observations(observations)
        _write_once(partial / "authority-observations.jsonl", observation_payload)
        _write_once(
            partial / "provenance.json",
            _provenance(
                observations=observations,
                run_id=run_id,
                contract_task_id=contract_task_id,
                task_vertex_id=task_vertex_id,
                source_packages=metadata,
                projector_payload=projector_payload,
                assembler_payload=assembler_payload,
            ),
        )
        payloads = _package_payloads(partial, require_manifest=False)
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        verified = verify_authority_observation_assembly(
            directory=partial,
            projector_path=projector_path,
            assembler_path=assembler_path,
        )
        if verified.observations != observations:
            raise AuthorityObservationAssemblyPackageError(
                "pre-publication assembly replay disagrees"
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
    return AuthorityObservationAssemblyPackage(
        output,
        observations,
        _sha256(_regular_bytes(output / "SHA256SUMS", "SHA256SUMS")),
    )


def verify_authority_observation_assembly(
    *,
    directory: Path,
    projector_path: Path,
    assembler_path: Path,
) -> AuthorityObservationAssemblyPackage:
    """Replay every nested projection and recompute the merged stream."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityObservationAssemblyPackageError(
            "assembly root must be an absolute real directory"
        )
    payloads = _package_payloads(root)
    manifest_payload = _regular_bytes(root / "SHA256SUMS", "SHA256SUMS")
    if manifest_payload != _manifest(payloads):
        raise AuthorityObservationAssemblyPackageError(
            "assembly checksum manifest disagrees"
        )
    projector_payload = _regular_bytes(Path(projector_path), "projector implementation")
    assembler_payload = _bound_assembler(Path(assembler_path))
    observations, run_id, contract_task_id, task_vertex_id, metadata = _assemble(
        root=root,
        projector_path=projector_path,
    )
    expected_observations = encode_authority_observations(observations)
    expected_provenance = _provenance(
        observations=observations,
        run_id=run_id,
        contract_task_id=contract_task_id,
        task_vertex_id=task_vertex_id,
        source_packages=metadata,
        projector_payload=projector_payload,
        assembler_payload=assembler_payload,
    )
    try:
        packaged_observations = decode_authority_observations(
            payloads["authority-observations.jsonl"]
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityObservationAssemblyPackageError(
            "assembled authority observations are invalid"
        ) from exc
    if (
        packaged_observations != observations
        or payloads["authority-observations.jsonl"] != expected_observations
        or payloads["provenance.json"] != expected_provenance
    ):
        raise AuthorityObservationAssemblyPackageError(
            "assembly package disagrees with exact source projections"
        )
    return AuthorityObservationAssemblyPackage(
        root,
        observations,
        _sha256(manifest_payload),
    )
