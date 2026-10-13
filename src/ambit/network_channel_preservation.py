"""Portable verifier for preserved production-network qualification evidence."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


NETWORK_CHANNEL_PRESERVATION_SCHEMA_V01 = "ambit.network-channel-preservation/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_ARCHIVE_BYTES = 8 * 1024 * 1024 * 1024
_MAXIMUM_EXPANDED_BYTES = 16 * 1024 * 1024 * 1024
_MAXIMUM_MEMBERS = 100_000


class NetworkChannelPreservationError(ValueError):
    """Raised when a preservation package is unsafe or not self-consistent."""


@dataclass(frozen=True)
class VerifiedNetworkChannelPreservation:
    root: Path
    kind: str
    run_id: str
    node_name: str
    archive_sha256: str
    source_manifest_sha256: str
    preservation_manifest_sha256: str
    archived_files: int


def _read_regular(path: Path, *, maximum: int = _MAXIMUM_ARCHIVE_BYTES) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > maximum
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelPreservationError("preservation artifact cannot be read") from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise NetworkChannelPreservationError(
            "preservation artifact changed while reading"
        )
    return payload


def _digest_regular(path: Path, *, maximum: int = _MAXIMUM_ARCHIVE_BYTES) -> str:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > maximum
        ):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        digest = hashlib.sha256()
        try:
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelPreservationError("preservation artifact cannot be hashed") from exc
    if (before.st_dev, before.st_ino, before.st_size) != (
        after.st_dev, after.st_ino, after.st_size
    ):
        raise NetworkChannelPreservationError(
            "preservation artifact changed while hashing"
        )
    return digest.hexdigest()


def _parse_sha256sums(payload: bytes, prefix: str) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelPreservationError(f"{prefix} checksum manifest is invalid") from exc
    result: dict[str, str] = {}
    for line in lines:
        if len(line) < 68 or line[64:68] != "  ./":
            raise NetworkChannelPreservationError(f"{prefix} checksum manifest is invalid")
        digest, name = line[:64], line[68:]
        if (
            _SHA256.fullmatch(digest) is None
            or not name
            or name in result
            or "\n" in name
            or "\r" in name
            or PurePosixPath(name).is_absolute()
            or any(part in {"", ".", ".."} for part in name.split("/"))
        ):
            raise NetworkChannelPreservationError(f"{prefix} checksum manifest is invalid")
        result[name] = digest
    if not result or list(result) != sorted(result):
        raise NetworkChannelPreservationError(f"{prefix} checksum manifest is invalid")
    return result


def _parse_provenance(payload: bytes, kind: str, run_id: str) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise NetworkChannelPreservationError("preservation provenance is invalid") from exc
    pairs = [line.split("=", 1) for line in lines]
    if any(len(pair) != 2 for pair in pairs):
        raise NetworkChannelPreservationError("preservation provenance is invalid")
    values = {key: value for key, value in pairs}
    if (
        len(values) != len(pairs)
        or set(values)
        != {
            "schema", "kind", "run_id", "node", "source_sha256sums_sha256",
            "archive_sha256", "python_sha256",
        }
        or values["schema"] != NETWORK_CHANNEL_PRESERVATION_SCHEMA_V01
        or values["kind"] != kind
        or values["run_id"] != run_id
        or not values["node"]
        or any(
            _SHA256.fullmatch(values[field]) is None
            for field in (
                "source_sha256sums_sha256", "archive_sha256", "python_sha256"
            )
        )
    ):
        raise NetworkChannelPreservationError("preservation provenance is invalid")
    return values


def _digest_stream(stream: object, *, capture: bool = False) -> tuple[str, bytes]:
    digest = hashlib.sha256()
    payload = bytearray()
    while True:
        block = stream.read(1024 * 1024)  # type: ignore[attr-defined]
        if not block:
            break
        digest.update(block)
        if capture:
            payload.extend(block)
    return digest.hexdigest(), bytes(payload)


def _verify_archive(
    archive_path: Path, run_id: str, expected_source_manifest: str
) -> int:
    try:
        before = archive_path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAXIMUM_ARCHIVE_BYTES
        ):
            raise OSError("unsafe archive")
        descriptor = os.open(
            archive_path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        with os.fdopen(descriptor, "rb") as source:
            with tarfile.open(fileobj=source, mode="r:gz") as archive:
                members = archive.getmembers()
                if not members or len(members) > _MAXIMUM_MEMBERS:
                    raise NetworkChannelPreservationError("archive member count is invalid")
                indexed: dict[str, tarfile.TarInfo] = {}
                expanded = 0
                for member in members:
                    path = PurePosixPath(member.name)
                    canonical_name = str(path)
                    if (
                        member.name in indexed
                        or path.is_absolute()
                        or not path.parts
                        or path.parts[0] != run_id
                        or any(part in {"", ".", ".."} for part in member.name.rstrip("/").split("/"))
                        or member.name.rstrip("/") != canonical_name
                        or not (member.isdir() or member.isreg())
                    ):
                        raise NetworkChannelPreservationError(
                            "archive contains an unsafe or unsupported member"
                        )
                    if member.isreg():
                        expanded += member.size
                        if expanded > _MAXIMUM_EXPANDED_BYTES:
                            raise NetworkChannelPreservationError(
                                "archive expanded size is excessive"
                            )
                    indexed[member.name] = member
                source_manifest_name = f"{run_id}/SHA256SUMS"
                source_manifest_member = indexed.get(source_manifest_name)
                if (
                    source_manifest_member is None
                    or not source_manifest_member.isreg()
                    or source_manifest_member.size > 16 * 1024 * 1024
                ):
                    raise NetworkChannelPreservationError(
                        "archive source checksum manifest is missing"
                    )
                source_stream = archive.extractfile(source_manifest_member)
                if source_stream is None:
                    raise NetworkChannelPreservationError(
                        "archive source checksum manifest cannot be read"
                    )
                source_digest, source_payload = _digest_stream(source_stream, capture=True)
                if source_digest != expected_source_manifest:
                    raise NetworkChannelPreservationError(
                        "archived source checksum identity disagrees"
                    )
                bindings = _parse_sha256sums(source_payload, "source")
                regular = {
                    name.removeprefix(f"{run_id}/")
                    for name, member in indexed.items()
                    if member.isreg() and name != source_manifest_name
                }
                if set(bindings) != regular:
                    raise NetworkChannelPreservationError(
                        "source checksum manifest does not cover the archive"
                    )
                for name, expected in bindings.items():
                    member = indexed.get(f"{run_id}/{name}")
                    if member is None or not member.isreg():
                        raise NetworkChannelPreservationError(
                            "source checksum manifest names a missing member"
                        )
                    stream = archive.extractfile(member)
                    if stream is None or _digest_stream(stream)[0] != expected:
                        raise NetworkChannelPreservationError(
                            "archived source artifact checksum mismatch"
                        )
            after = os.fstat(source.fileno())
    except (OSError, tarfile.TarError) as exc:
        raise NetworkChannelPreservationError("preservation archive cannot be read") from exc
    if (before.st_dev, before.st_ino, before.st_size) != (
        after.st_dev, after.st_ino, after.st_size
    ):
        raise NetworkChannelPreservationError(
            "preservation archive changed while reading"
        )
    return len(bindings)


def verify_network_channel_preservation(
    root: Path, kind: str, run_id: str
) -> VerifiedNetworkChannelPreservation:
    """Verify outer preservation and every source artifact inside its safe archive."""

    directory = Path(root)
    if (
        not directory.is_absolute()
        or directory.is_symlink()
        or not directory.is_dir()
        or kind not in {"clean", "lifecycle"}
        or not isinstance(run_id, str)
        or not run_id
        or run_id != run_id.strip()
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", run_id) is None
    ):
        raise NetworkChannelPreservationError("preservation inputs are invalid")
    archive_name = f"{run_id}.tar.gz"
    try:
        entries = {path.name: path for path in directory.iterdir()}
    except OSError as exc:
        raise NetworkChannelPreservationError("preservation directory cannot be read") from exc
    if set(entries) != {archive_name, "provenance.txt", "SHA256SUMS"}:
        raise NetworkChannelPreservationError("preservation file set is invalid")
    manifest_payload = _read_regular(entries["SHA256SUMS"], maximum=1024 * 1024)
    bindings = _parse_sha256sums(manifest_payload, "preservation")
    if set(bindings) != {archive_name, "provenance.txt"}:
        raise NetworkChannelPreservationError(
            "preservation checksum manifest coverage is invalid"
        )
    provenance_payload = _read_regular(entries["provenance.txt"], maximum=1024 * 1024)
    observed = {
        archive_name: _digest_regular(entries[archive_name]),
        "provenance.txt": hashlib.sha256(provenance_payload).hexdigest(),
    }
    if observed != bindings:
        raise NetworkChannelPreservationError("preservation checksum mismatch")
    provenance = _parse_provenance(provenance_payload, kind, run_id)
    if provenance["archive_sha256"] != observed[archive_name]:
        raise NetworkChannelPreservationError("archive provenance digest disagrees")
    archived_files = _verify_archive(
        entries[archive_name], run_id, provenance["source_sha256sums_sha256"]
    )
    return VerifiedNetworkChannelPreservation(
        directory,
        kind,
        run_id,
        provenance["node"],
        observed[archive_name],
        provenance["source_sha256sums_sha256"],
        hashlib.sha256(manifest_payload).hexdigest(),
        archived_files,
    )
