"""Portable preservation and replay verification for the production process channel."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .process_sensor_boundary_analysis import (
    ProcessSensorBoundaryAnalysisError,
    analyze_process_boundary_campaign,
    read_process_boundary_analysis,
    write_process_boundary_analysis,
)


PROCESS_CHANNEL_PRESERVATION_SCHEMA_V01 = (
    "ambit.process-channel-preservation/v0.1"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SAFE_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MAXIMUM_ARCHIVE_BYTES = 8 * 1024 * 1024 * 1024
_MAXIMUM_EXPANDED_BYTES = 16 * 1024 * 1024 * 1024
_MAXIMUM_MEMBERS = 100_000
_MAXIMUM_MANIFEST_BYTES = 16 * 1024 * 1024


class ProcessChannelPreservationError(ValueError):
    """Raised when process-channel preservation is unsafe or inconsistent."""


@dataclass(frozen=True)
class VerifiedProcessChannelPreservation:
    root: Path
    run_id: str
    node_name: str
    archive_sha256: str
    campaign_manifest_sha256: str
    analysis_sha256: str
    preservation_manifest_sha256: str
    campaign_files: int
    runs: int


def _safe_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or _SAFE_ID.fullmatch(run_id) is None:
        raise ProcessChannelPreservationError("run ID is invalid")
    return run_id


def _read_regular(path: Path, maximum: int) -> bytes:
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
        raise ProcessChannelPreservationError(
            "preservation artifact cannot be read"
        ) from exc
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) or len(payload) != before.st_size:
        raise ProcessChannelPreservationError(
            "preservation artifact changed while reading"
        )
    return payload


def _digest_regular(
    path: Path,
    maximum: int = _MAXIMUM_ARCHIVE_BYTES,
    *,
    allow_empty: bool = False,
) -> str:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or (before.st_size < 1 and not allow_empty)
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
        raise ProcessChannelPreservationError(
            "preservation artifact cannot be hashed"
        ) from exc
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ProcessChannelPreservationError(
            "preservation artifact changed while hashing"
        )
    return digest.hexdigest()


def _parse_manifest(payload: bytes, prefix: str) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ProcessChannelPreservationError(
            f"{prefix} checksum manifest is invalid"
        ) from exc
    entries: dict[str, str] = {}
    for line in lines:
        if len(line) < 68 or line[64:68] != "  ./":
            raise ProcessChannelPreservationError(
                f"{prefix} checksum manifest is invalid"
            )
        digest, name = line[:64], line[68:]
        path = PurePosixPath(name)
        if (
            _SHA256.fullmatch(digest) is None
            or not name
            or name in entries
            or path.is_absolute()
            or str(path) != name
            or any(_SAFE_PART.fullmatch(part) is None for part in path.parts)
        ):
            raise ProcessChannelPreservationError(
                f"{prefix} checksum manifest is invalid"
            )
        entries[name] = digest
    if not entries or list(entries) != sorted(entries):
        raise ProcessChannelPreservationError(
            f"{prefix} checksum manifest is invalid"
        )
    return entries


def _parse_provenance(payload: bytes, run_id: str) -> dict[str, str]:
    try:
        pairs = [
            line.split("=", 1) for line in payload.decode("ascii").splitlines()
        ]
    except UnicodeDecodeError as exc:
        raise ProcessChannelPreservationError(
            "preservation provenance is invalid"
        ) from exc
    values = {pair[0]: pair[1] for pair in pairs if len(pair) == 2}
    digest_fields = (
        "campaign_manifest_sha256",
        "analysis_sha256",
        "archive_sha256",
        "python_sha256",
    )
    if (
        len(values) != len(pairs)
        or any(len(pair) != 2 for pair in pairs)
        or set(values)
        != {"schema", "run_id", "node", *digest_fields}
        or values.get("schema") != PROCESS_CHANNEL_PRESERVATION_SCHEMA_V01
        or values.get("run_id") != run_id
        or not values.get("node")
        or any(_SHA256.fullmatch(values.get(field, "")) is None for field in digest_fields)
    ):
        raise ProcessChannelPreservationError(
            "preservation provenance is invalid"
        )
    return values


def _campaign_files(campaign: Path) -> tuple[Path, ...]:
    if not campaign.is_absolute() or campaign.is_symlink() or not campaign.is_dir():
        raise ProcessChannelPreservationError(
            "campaign must be an absolute real directory"
        )
    result: list[Path] = []
    for root, directories, files in os.walk(campaign, followlinks=False):
        root_path = Path(root)
        for name in (*directories, *files):
            if _SAFE_PART.fullmatch(name) is None:
                raise ProcessChannelPreservationError("campaign path is unsafe")
            path = root_path / name
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode):
                raise ProcessChannelPreservationError("campaign contains a link")
        for name in files:
            path = root_path / name
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ProcessChannelPreservationError(
                    "campaign contains a non-regular artifact"
                )
            result.append(path)
    result.sort(key=lambda path: path.relative_to(campaign).as_posix())
    if not result or len(result) > _MAXIMUM_MEMBERS:
        raise ProcessChannelPreservationError("campaign file count is invalid")
    return tuple(result)


def process_campaign_manifest_bytes(campaign: Path) -> bytes:
    """Return the complete stable SHA-256 inventory for one campaign."""
    source = Path(campaign)
    lines = []
    for path in _campaign_files(source):
        relative = path.relative_to(source).as_posix()
        lines.append(f"{_digest_regular(path, allow_empty=True)}  ./{relative}\n")
    return "".join(lines).encode("ascii")


def write_process_campaign_manifest(campaign: Path, destination: Path) -> Path:
    """Write a complete stable SHA-256 inventory without modifying the campaign."""

    output = Path(destination)
    if not output.is_absolute() or output.exists() or output.is_symlink():
        raise ProcessChannelPreservationError("manifest destination is invalid")
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProcessChannelPreservationError("manifest parent is invalid")
    payload = process_campaign_manifest_bytes(campaign)
    descriptor = os.open(
        output,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return output


def _archive_members(
    archive: tarfile.TarFile, run_id: str
) -> tuple[dict[str, tarfile.TarInfo], int]:
    members = archive.getmembers()
    if not members or len(members) > _MAXIMUM_MEMBERS:
        raise ProcessChannelPreservationError("archive member count is invalid")
    indexed: dict[str, tarfile.TarInfo] = {}
    expanded = 0
    prefix = f"{run_id}/"
    for member in members:
        name = member.name.rstrip("/")
        path = PurePosixPath(name)
        if (
            not name
            or name in indexed
            or path.is_absolute()
            or str(path) != name
            or not (name == run_id or name.startswith(prefix))
            or any(_SAFE_PART.fullmatch(part) is None for part in path.parts)
            or not (member.isdir() or member.isreg())
        ):
            raise ProcessChannelPreservationError(
                "archive contains an unsafe or unsupported member"
            )
        indexed[name] = member
        if member.isreg():
            expanded += member.size
            if member.size < 0 or expanded > _MAXIMUM_EXPANDED_BYTES:
                raise ProcessChannelPreservationError(
                    "archive expanded size is excessive"
                )
    return indexed, expanded


def _verify_and_extract_archive(
    archive_path: Path,
    run_id: str,
    bindings: dict[str, str],
    destination: Path,
    expected_archive_sha256: str,
) -> None:
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            indexed, _ = _archive_members(archive, run_id)
            regular = {
                name.removeprefix(f"{run_id}/")
                for name, member in indexed.items()
                if member.isreg()
            }
            if set(bindings) != regular:
                raise ProcessChannelPreservationError(
                    "campaign checksum manifest does not cover the archive"
                )
            for relative, expected in bindings.items():
                member = indexed[f"{run_id}/{relative}"]
                source = archive.extractfile(member)
                if source is None:
                    raise ProcessChannelPreservationError(
                        "archived campaign artifact cannot be read"
                    )
                target = destination / run_id / Path(relative)
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                descriptor = os.open(
                    target,
                    os.O_WRONLY
                    | os.O_CREAT
                    | os.O_EXCL
                    | getattr(os, "O_NOFOLLOW", 0),
                    0o400,
                )
                digest = hashlib.sha256()
                with source, os.fdopen(descriptor, "wb") as output:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(block)
                        output.write(block)
                if digest.hexdigest() != expected:
                    raise ProcessChannelPreservationError(
                        "archived campaign artifact checksum mismatch"
                    )
    except (OSError, tarfile.TarError) as exc:
        raise ProcessChannelPreservationError(
            "preservation archive cannot be read"
        ) from exc
    if _digest_regular(archive_path) != expected_archive_sha256:
        raise ProcessChannelPreservationError(
            "preservation archive changed during verification"
        )


def verify_process_channel_preservation(
    root: Path, run_id: str
) -> VerifiedProcessChannelPreservation:
    """Verify all package bytes and semantically replay the archived campaign."""

    identifier = _safe_run_id(run_id)
    directory = Path(root)
    if not directory.is_absolute() or directory.is_symlink() or not directory.is_dir():
        raise ProcessChannelPreservationError("preservation root is invalid")
    archive_name = f"{identifier}.tar.gz"
    names = {
        archive_name,
        "boundary-analysis.json",
        "campaign-SHA256SUMS",
        "provenance.txt",
        "SHA256SUMS",
    }
    try:
        entries = {path.name: path for path in directory.iterdir()}
    except OSError as exc:
        raise ProcessChannelPreservationError(
            "preservation directory cannot be read"
        ) from exc
    if set(entries) != names:
        raise ProcessChannelPreservationError("preservation file set is invalid")
    outer_payload = _read_regular(entries["SHA256SUMS"], _MAXIMUM_MANIFEST_BYTES)
    outer = _parse_manifest(outer_payload, "preservation")
    expected_outer = names - {"SHA256SUMS"}
    if set(outer) != expected_outer:
        raise ProcessChannelPreservationError(
            "preservation checksum manifest coverage is invalid"
        )
    observed = {
        name: _digest_regular(entries[name]) for name in sorted(expected_outer)
    }
    if observed != outer:
        raise ProcessChannelPreservationError("preservation checksum mismatch")
    provenance = _parse_provenance(
        _read_regular(entries["provenance.txt"], _MAXIMUM_MANIFEST_BYTES),
        identifier,
    )
    if (
        provenance["archive_sha256"] != observed[archive_name]
        or provenance["analysis_sha256"] != observed["boundary-analysis.json"]
        or provenance["campaign_manifest_sha256"]
        != observed["campaign-SHA256SUMS"]
    ):
        raise ProcessChannelPreservationError(
            "preservation provenance digest disagrees"
        )
    campaign_manifest_payload = _read_regular(
        entries["campaign-SHA256SUMS"], _MAXIMUM_MANIFEST_BYTES
    )
    campaign_bindings = _parse_manifest(campaign_manifest_payload, "campaign")
    temporary = Path(tempfile.mkdtemp(prefix="ambit-process-preservation-"))
    os.chmod(temporary, 0o700)
    try:
        _verify_and_extract_archive(
            entries[archive_name],
            identifier,
            campaign_bindings,
            temporary,
            observed[archive_name],
        )
        try:
            published = read_process_boundary_analysis(
                entries["boundary-analysis.json"]
            )
            replayed = analyze_process_boundary_campaign(temporary / identifier)
        except (OSError, ValueError, ProcessSensorBoundaryAnalysisError) as exc:
            raise ProcessChannelPreservationError(
                "archived campaign analysis cannot be replayed"
            ) from exc
        if published != replayed:
            raise ProcessChannelPreservationError(
                "preserved analysis disagrees with archived campaign"
            )
        canonical_analysis = temporary / "canonical-analysis.json"
        write_process_boundary_analysis(canonical_analysis, replayed)
        if _read_regular(
            entries["boundary-analysis.json"], _MAXIMUM_MANIFEST_BYTES
        ) != canonical_analysis.read_bytes():
            raise ProcessChannelPreservationError(
                "preserved analysis is not canonical"
            )
    finally:
        shutil.rmtree(temporary)
    return VerifiedProcessChannelPreservation(
        root=directory,
        run_id=identifier,
        node_name=provenance["node"],
        archive_sha256=observed[archive_name],
        campaign_manifest_sha256=observed["campaign-SHA256SUMS"],
        analysis_sha256=observed["boundary-analysis.json"],
        preservation_manifest_sha256=hashlib.sha256(outer_payload).hexdigest(),
        campaign_files=len(campaign_bindings),
        runs=len(replayed.runs),
    )
