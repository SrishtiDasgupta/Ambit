"""Fail-closed restoration of the accepted Phase-B process evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO


PROCESS_CHANNEL_EVIDENCE_IMPORT_SCHEMA_V01 = (
    "ambit.process-channel-evidence-import/v0.1"
)
_MAX_MANIFEST_BYTES = 1024 * 1024
_MAX_ARCHIVE_MEMBERS = 10_000
_MAX_ARCHIVE_CONTENT_BYTES = 2 * 1024 * 1024 * 1024


class ProcessChannelEvidenceImportError(ValueError):
    """Raised when preserved process evidence cannot be restored safely."""


@dataclass(frozen=True)
class ProcessChannelPreservationIdentity:
    campaign_id: str
    archive_name: str
    analysis_directory: str
    preservation_manifest_sha256: str
    analysis_manifest_sha256: str
    analysis_sha256: str


@dataclass(frozen=True)
class ProcessChannelEvidenceImportResult:
    destination: Path
    campaign_root: Path
    analysis_path: Path
    package_manifest_path: Path


PROCESS_CHANNEL_PHASE_B_IDENTITY_V01 = ProcessChannelPreservationIdentity(
    campaign_id="white-lion-boundary-phase-b-20261003",
    archive_name="phase-b-campaign.tar.gz",
    analysis_directory="derived-analysis-45a2777",
    preservation_manifest_sha256=(
        "870e33a8489c375d932e2634c54132725a67fc9e9e1f72acae03577a0f2cc4e3"
    ),
    analysis_manifest_sha256=(
        "3e9c81b23d2c212caca745cae3a7e3aa83b62c9f11e612d26f7336a1262b71f0"
    ),
    analysis_sha256=(
        "5e92c18be04c3c778f9c56f29d714b9791e97ab2a7e6c09fc4f8f6db238a6c87"
    ),
)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    descriptor = os.open(
        path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ProcessChannelEvidenceImportError("artifact is not a regular file")
        while True:
            payload = os.read(descriptor, 1024 * 1024)
            if not payload:
                break
            digest.update(payload)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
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
        raise ProcessChannelEvidenceImportError("artifact changed while being read")
    return digest.hexdigest()


def _read_regular(path: Path, *, maximum: int = _MAX_MANIFEST_BYTES) -> bytes:
    if path.is_symlink():
        raise ProcessChannelEvidenceImportError("preservation contains a symbolic link")
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ProcessChannelEvidenceImportError("preservation artifact is unreadable") from exc
    if not path.is_file() or len(payload) == 0 or len(payload) > maximum:
        raise ProcessChannelEvidenceImportError("preservation artifact is invalid")
    return payload


def _safe_leaf(value: str, field: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
        raise ProcessChannelEvidenceImportError(f"{field} is unsafe")
    return value


def _manifest_entries(payload: bytes) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ProcessChannelEvidenceImportError("checksum manifest is not ASCII") from exc
    entries: dict[str, str] = {}
    for line in lines:
        if len(line) < 67 or line[64:66] != "  ":
            raise ProcessChannelEvidenceImportError("checksum manifest is malformed")
        digest, name = line[:64], line[66:]
        if (
            len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            or _safe_leaf(name, "checksum manifest entry") != name
            or name in entries
        ):
            raise ProcessChannelEvidenceImportError("checksum manifest is malformed")
        entries[name] = digest
    if not entries:
        raise ProcessChannelEvidenceImportError("checksum manifest is empty")
    return entries


def _verify_manifest(
    directory: Path,
    manifest_name: str,
    expected_names: set[str],
    trusted_manifest_sha256: str,
) -> bytes:
    manifest = _read_regular(directory / manifest_name)
    if _sha256_bytes(manifest) != trusted_manifest_sha256:
        raise ProcessChannelEvidenceImportError(
            "checksum manifest disagrees with its trusted digest"
        )
    entries = _manifest_entries(manifest)
    if set(entries) != expected_names:
        raise ProcessChannelEvidenceImportError(
            "checksum manifest does not cover the expected artifacts"
        )
    for name, expected in entries.items():
        if _sha256_file(directory / name) != expected:
            raise ProcessChannelEvidenceImportError(
                f"preserved artifact disagrees with checksum manifest: {name}"
            )
    return manifest


def _archive_members(
    archive: tarfile.TarFile, campaign_id: str
) -> tuple[tarfile.TarInfo, ...]:
    members = archive.getmembers()
    if not members or len(members) > _MAX_ARCHIVE_MEMBERS:
        raise ProcessChannelEvidenceImportError("campaign archive member count is invalid")
    prefix = f"{campaign_id}/"
    seen: set[str] = set()
    content_bytes = 0
    for member in members:
        name = member.name.rstrip("/")
        path = PurePosixPath(name)
        if (
            not name
            or name.startswith("/")
            or name != str(path)
            or ".." in path.parts
            or any(
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part)
                for part in path.parts
            )
            or not (name == campaign_id or name.startswith(prefix))
            or name in seen
            or not (member.isdir() or member.isreg())
        ):
            raise ProcessChannelEvidenceImportError(
                f"campaign contains an unsafe archive member: {member.name}"
            )
        seen.add(name)
        if member.isreg():
            content_bytes += member.size
            if member.size < 0 or content_bytes > _MAX_ARCHIVE_CONTENT_BYTES:
                raise ProcessChannelEvidenceImportError(
                    "campaign archive expands beyond the accepted limit"
                )
    return tuple(members)


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _copy_member(path: Path, source: BinaryIO, expected_size: int) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    written = 0
    try:
        with os.fdopen(descriptor, "wb") as stream:
            while True:
                payload = source.read(1024 * 1024)
                if not payload:
                    break
                written += len(payload)
                if written > expected_size:
                    raise ProcessChannelEvidenceImportError(
                        "campaign member exceeds its declared size"
                    )
                stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    if written != expected_size:
        path.unlink(missing_ok=True)
        raise ProcessChannelEvidenceImportError(
            "campaign member disagrees with its declared size"
        )


def _extract(archive_path: Path, staging: Path, campaign_id: str) -> None:
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            members = _archive_members(archive, campaign_id)
            for member in members:
                relative = PurePosixPath(member.name)
                destination = staging.joinpath(*relative.parts)
                if member.isdir():
                    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ProcessChannelEvidenceImportError(
                        f"campaign member cannot be read: {member.name}"
                    )
                with source:
                    _copy_member(destination, source, member.size)
    except (OSError, tarfile.TarError) as exc:
        raise ProcessChannelEvidenceImportError("campaign archive is invalid") from exc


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
    ).encode("utf-8")


def _seal(staging: Path) -> Path:
    files = sorted(
        path for path in staging.rglob("*") if path.is_file() and not path.is_symlink()
    )
    manifest = b"".join(
        f"{_sha256_file(path)}  {path.relative_to(staging).as_posix()}\n".encode(
            "ascii"
        )
        for path in files
        if path.name != "SHA256SUMS"
    )
    manifest_path = staging / "SHA256SUMS"
    _write_once(manifest_path, manifest)
    for path in staging.rglob("*"):
        os.chmod(path, 0o500 if path.is_dir() else 0o400)
    os.chmod(staging, 0o500)
    return manifest_path


def restore_process_channel_evidence(
    *,
    preservation_root: Path,
    destination: Path,
    identity: ProcessChannelPreservationIdentity = PROCESS_CHANNEL_PHASE_B_IDENTITY_V01,
) -> ProcessChannelEvidenceImportResult:
    """Verify trusted preservation anchors and atomically restore a new evidence tree."""

    source = Path(preservation_root)
    output = Path(destination)
    if not source.is_absolute() or source.is_symlink() or not source.is_dir():
        raise ProcessChannelEvidenceImportError(
            "preservation_root must be an absolute real directory"
        )
    if not output.is_absolute():
        raise ProcessChannelEvidenceImportError("destination must be an absolute path")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProcessChannelEvidenceImportError(
            "destination parent must be a real directory"
        )
    campaign_id = _safe_leaf(identity.campaign_id, "campaign_id")
    archive_name = _safe_leaf(identity.archive_name, "archive_name")
    analysis_directory = _safe_leaf(
        identity.analysis_directory, "analysis_directory"
    )
    _verify_manifest(
        source,
        "SHA256SUMS",
        {archive_name, "provenance.txt"},
        identity.preservation_manifest_sha256,
    )
    analysis_source = source / analysis_directory
    if analysis_source.is_symlink() or not analysis_source.is_dir():
        raise ProcessChannelEvidenceImportError("analysis directory is invalid")
    _verify_manifest(
        analysis_source,
        "ANALYSIS_SHA256SUMS",
        {"phase-b-analysis.json", "analysis-provenance.txt"},
        identity.analysis_manifest_sha256,
    )
    if _sha256_file(analysis_source / "phase-b-analysis.json") != identity.analysis_sha256:
        raise ProcessChannelEvidenceImportError(
            "boundary analysis disagrees with its trusted digest"
        )

    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.", dir=output.parent))
    try:
        _extract(source / archive_name, staging, campaign_id)
        analysis_output = staging / analysis_directory
        analysis_output.mkdir(mode=0o700)
        for name in (
            "ANALYSIS_SHA256SUMS",
            "analysis-provenance.txt",
            "phase-b-analysis.json",
        ):
            _write_once(analysis_output / name, _read_regular(analysis_source / name))
        _write_once(
            staging / "restoration-provenance.json",
            _canonical(
                {
                    "schema_version": PROCESS_CHANNEL_EVIDENCE_IMPORT_SCHEMA_V01,
                    "campaign_id": campaign_id,
                    "archive_sha256": _sha256_file(source / archive_name),
                    "preservation_manifest_sha256": identity.preservation_manifest_sha256,
                    "analysis_manifest_sha256": identity.analysis_manifest_sha256,
                    "analysis_sha256": identity.analysis_sha256,
                }
            ),
        )
        _seal(staging)
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return ProcessChannelEvidenceImportResult(
        destination=output,
        campaign_root=output / campaign_id,
        analysis_path=output / analysis_directory / "phase-b-analysis.json",
        package_manifest_path=output / "SHA256SUMS",
    )
