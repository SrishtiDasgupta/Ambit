"""Topology-generic federation of replayed authority-observation projections."""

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


AUTHORITY_OBSERVATION_FEDERATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.authority-observation-federation-provenance/v0.1"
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
_MODULE_NAME = "src.ambit.authority_observation_federation_package"


class AuthorityObservationFederationPackageError(ValueError):
    """Raised when a topology-generic observation federation is not replayable."""


@dataclass(frozen=True)
class AuthorityObservationFederationPackage:
    directory: Path
    observations: tuple[AuthorityObservation, ...]
    projection_count: int
    channel_counts: tuple[tuple[str, int], ...]
    task_vertex_count: int
    manifest_sha256: str


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(document: object) -> bytes:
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


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise AuthorityObservationFederationPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AuthorityObservationFederationPackageError(
                f"{field} must be a regular file"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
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
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise AuthorityObservationFederationPackageError(f"{field} changed while read")
    return payload


def _write(path: Path, payload: bytes) -> None:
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


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _bound_assembler(path: Path) -> bytes:
    try:
        return require_loaded_module_source(
            module_name=_MODULE_NAME,
            declared_payload=_regular(path, "federation implementation"),
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityObservationFederationPackageError(
            "federation implementation disagrees with loaded implementation"
        ) from exc


def _projection_snapshot(root: Path) -> dict[str, bytes]:
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityObservationFederationPackageError(
            "projection source must be an absolute real directory"
        )
    if {item.name for item in root.iterdir()} != set(_PROJECTION_FILES):
        raise AuthorityObservationFederationPackageError(
            "projection source file set is invalid"
        )
    return {name: _regular(root / name, f"projection {name}") for name in _PROJECTION_FILES}


def _metadata(payload: bytes) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthorityObservationFederationPackageError(
            "projection provenance is invalid"
        ) from exc
    required = {
        "channel",
        "run_id",
        "contract_task_id",
        "task_vertex_id",
        "observation_count",
        "authority_observations_sha256",
    }
    if (
        not isinstance(value, dict)
        or not required.issubset(value)
        or value.get("channel") not in _CHANNELS
        or any(
            not isinstance(value.get(field), str) or not value[field]
            for field in ("run_id", "contract_task_id", "task_vertex_id")
        )
    ):
        raise AuthorityObservationFederationPackageError(
            "projection provenance is invalid"
        )
    return value


def _package_payloads(root: Path, *, manifest: bool) -> dict[str, bytes]:
    expected = {"source", "authority-observations.jsonl", "provenance.json"}
    if manifest:
        expected.add("SHA256SUMS")
    if {item.name for item in root.iterdir()} != expected:
        raise AuthorityObservationFederationPackageError(
            "federation package root file set is invalid"
        )
    source = root / "source"
    if source.is_symlink() or not source.is_dir():
        raise AuthorityObservationFederationPackageError(
            "federation source must be a real directory"
        )
    children = sorted(source.iterdir(), key=lambda item: item.name)
    if not children or [item.name for item in children] != [
        f"{ordinal:06d}" for ordinal in range(1, len(children) + 1)
    ]:
        raise AuthorityObservationFederationPackageError(
            "federation projection ordinals are invalid"
        )
    payloads = {
        name: _regular(root / name, name)
        for name in ("authority-observations.jsonl", "provenance.json")
    }
    for child in children:
        if child.is_symlink() or not child.is_dir():
            raise AuthorityObservationFederationPackageError(
                "packaged projection must be a real directory"
            )
        if {item.name for item in child.iterdir()} != set(_PROJECTION_FILES):
            raise AuthorityObservationFederationPackageError(
                "packaged projection file set is invalid"
            )
        for name in _PROJECTION_FILES:
            relative = f"source/{child.name}/{name}"
            payloads[relative] = _regular(child / name, relative)
    return payloads


def _replay(root: Path, projector_path: Path) -> tuple[
    tuple[AuthorityObservation, ...], dict[str, object]
]:
    observations: list[AuthorityObservation] = []
    entries: list[dict[str, object]] = []
    identities: set[tuple[str, str]] = set()
    channels: dict[str, int] = {channel: 0 for channel in _CHANNELS}
    task_vertices: set[str] = set()
    for child in sorted((root / "source").iterdir(), key=lambda item: item.name):
        try:
            package = verify_authority_observation_projection(
                directory=child, projector_path=projector_path
            )
        except AuthorityObservationProjectionPackageError as exc:
            raise AuthorityObservationFederationPackageError(
                f"projection {child.name} replay failed"
            ) from exc
        metadata = _metadata(
            _regular(
                child / "authority-observation-projection-provenance.json",
                f"projection {child.name} provenance",
            )
        )
        channel = str(metadata["channel"])
        identities.add((str(metadata["run_id"]), str(metadata["contract_task_id"])))
        task_vertices.add(str(metadata["task_vertex_id"]))
        channels[channel] += 1
        observation_payload = _regular(
            child / "authority-observations.jsonl",
            f"projection {child.name} observations",
        )
        if (
            metadata["observation_count"] != len(package.observations)
            or metadata["authority_observations_sha256"] != _sha256(observation_payload)
        ):
            raise AuthorityObservationFederationPackageError(
                "projection observation accounting disagrees"
            )
        observations.extend(package.observations)
        entries.append(
            {
                "ordinal": int(child.name),
                "channel": channel,
                "task_vertex_id": metadata["task_vertex_id"],
                "manifest_sha256": _sha256(_regular(child / "SHA256SUMS", "projection manifest")),
                "observation_count": len(package.observations),
            }
        )
    if len(identities) != 1:
        raise AuthorityObservationFederationPackageError(
            "projection run or contract task disagrees"
        )
    if any(channels[channel] < 1 for channel in _CHANNELS):
        raise AuthorityObservationFederationPackageError(
            "federation requires every authority channel"
        )
    try:
        merged = decode_authority_observations(
            encode_authority_observations(tuple(observations))
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityObservationFederationPackageError(
            "federated observations are invalid or duplicated"
        ) from exc
    run_id, contract_task_id = identities.pop()
    return merged, {
        "run_id": run_id,
        "contract_task_id": contract_task_id,
        "task_vertex_ids": sorted(task_vertices),
        "channel_counts": {channel: channels[channel] for channel in _CHANNELS},
        "projections": entries,
    }


def _provenance(
    observations: tuple[AuthorityObservation, ...],
    metadata: dict[str, object],
    projector_payload: bytes,
    assembler_payload: bytes,
) -> bytes:
    payload = encode_authority_observations(observations)
    return _canonical(
        {
            "schema_version": AUTHORITY_OBSERVATION_FEDERATION_PROVENANCE_SCHEMA_V01,
            **metadata,
            "projection_count": len(metadata["projections"]),  # type: ignore[arg-type]
            "task_vertex_count": len(metadata["task_vertex_ids"]),  # type: ignore[arg-type]
            "observation_count": len(observations),
            "authority_observations_sha256": _sha256(payload),
            "projector_sha256": _sha256(projector_payload),
            "assembler_sha256": _sha256(assembler_payload),
        }
    )


def _result(
    root: Path,
    observations: tuple[AuthorityObservation, ...],
    provenance: dict[str, object],
) -> AuthorityObservationFederationPackage:
    counts = provenance["channel_counts"]
    assert isinstance(counts, dict)
    return AuthorityObservationFederationPackage(
        root,
        observations,
        int(provenance["projection_count"]),
        tuple((channel, int(counts[channel])) for channel in _CHANNELS),
        int(provenance["task_vertex_count"]),
        _sha256(_regular(root / "SHA256SUMS", "SHA256SUMS")),
    )


def materialize_authority_observation_federation(
    *,
    projections: tuple[Path, ...],
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
) -> AuthorityObservationFederationPackage:
    """Snapshot and replay an arbitrary nonempty set of projection packages."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    roots = tuple(Path(item) for item in projections)
    if not roots:
        raise AuthorityObservationFederationPackageError("projections are empty")
    if len({str(item) for item in roots}) != len(roots):
        raise AuthorityObservationFederationPackageError(
            "projection source is duplicated"
        )
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise AuthorityObservationFederationPackageError("destination is invalid")
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise AuthorityObservationFederationPackageError(
            "destination parent must be a real directory"
        )
    snapshots = tuple(_projection_snapshot(item) for item in roots)
    projector_payload = _regular(Path(projector_path), "projector implementation")
    assembler_payload = _bound_assembler(Path(assembler_path))
    try:
        partial.mkdir(mode=0o700)
        for ordinal, snapshot in enumerate(snapshots, 1):
            for name in _PROJECTION_FILES:
                _write(partial / "source" / f"{ordinal:06d}" / name, snapshot[name])
        observations, metadata = _replay(partial, Path(projector_path))
        observation_payload = encode_authority_observations(observations)
        _write(partial / "authority-observations.jsonl", observation_payload)
        _write(
            partial / "provenance.json",
            _provenance(
                observations, metadata, projector_payload, assembler_payload
            ),
        )
        payloads = _package_payloads(partial, manifest=False)
        _write(partial / "SHA256SUMS", _manifest(payloads))
        verified = verify_authority_observation_federation(
            directory=partial,
            projector_path=projector_path,
            assembler_path=assembler_path,
        )
        if verified.observations != observations:
            raise AuthorityObservationFederationPackageError(
                "pre-publication federation replay disagrees"
            )
        os.rename(partial, output)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return verify_authority_observation_federation(
        directory=output,
        projector_path=projector_path,
        assembler_path=assembler_path,
    )


def verify_authority_observation_federation(
    *, directory: Path, projector_path: Path, assembler_path: Path
) -> AuthorityObservationFederationPackage:
    """Replay every packaged projection and the exact federated stream."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityObservationFederationPackageError(
            "federation root must be an absolute real directory"
        )
    payloads = _package_payloads(root, manifest=True)
    if _regular(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise AuthorityObservationFederationPackageError(
            "federation checksum manifest disagrees"
        )
    projector_payload = _regular(Path(projector_path), "projector implementation")
    assembler_payload = _bound_assembler(Path(assembler_path))
    observations, metadata = _replay(root, Path(projector_path))
    expected_observations = encode_authority_observations(observations)
    expected_provenance = _provenance(
        observations, metadata, projector_payload, assembler_payload
    )
    try:
        packaged = decode_authority_observations(
            payloads["authority-observations.jsonl"]
        )
        provenance = json.loads(payloads["provenance.json"])
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AuthorityObservationFederationPackageError(
            "federation outputs are invalid"
        ) from exc
    if (
        packaged != observations
        or payloads["authority-observations.jsonl"] != expected_observations
        or payloads["provenance.json"] != expected_provenance
        or not isinstance(provenance, dict)
    ):
        raise AuthorityObservationFederationPackageError(
            "federation package disagrees with exact source projections"
        )
    return _result(root, observations, provenance)

