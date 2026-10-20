"""Generic, safe preservation verification for sealed production evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01 = (
    "ambit.production-evidence-preservation/v0.1"
)
_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAXIMUM_ARCHIVE_BYTES = 8 * 1024 * 1024 * 1024
_MAXIMUM_EXPANDED_BYTES = 16 * 1024 * 1024 * 1024
_MAXIMUM_MEMBERS = 100_000


class ProductionEvidencePreservationError(ValueError):
    """Raised when a generic preservation package is unsafe or contradictory."""


@dataclass(frozen=True)
class VerifiedProductionEvidencePreservation:
    root: Path
    evidence_kind: str
    run_id: str
    node_name: str
    archive_sha256: str
    source_manifest_sha256: str
    preservation_manifest_sha256: str
    archived_files: int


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


def _read(path: Path, *, maximum: int = _MAXIMUM_ARCHIVE_BYTES) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or not 1 <= before.st_size <= maximum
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
        raise ProductionEvidencePreservationError(
            "preservation artifact cannot be read"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise ProductionEvidencePreservationError(
            "preservation artifact changed while reading"
        )
    return payload


def _digest(path: Path) -> str:
    return hashlib.sha256(_read(path)).hexdigest()


def _bindings(
    payload: bytes,
    label: str,
    *,
    require_sorted: bool = True,
    allow_unprefixed: bool = False,
) -> dict[str, str]:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ProductionEvidencePreservationError(
            f"{label} checksum manifest is invalid"
        ) from exc
    result: dict[str, str] = {}
    path_styles: set[str] = set()
    for line in lines:
        if len(line) >= 68 and line[64:68] == "  ./":
            digest, name = line[:64], line[68:]
            path_styles.add("dot-relative")
        elif allow_unprefixed and len(line) >= 67 and line[64:66] == "  ":
            digest, name = line[:64], line[66:]
            path_styles.add("relative")
        else:
            raise ProductionEvidencePreservationError(
                f"{label} checksum manifest is invalid"
            )
        path = PurePosixPath(name)
        if (
            _SHA256.fullmatch(digest) is None
            or not name
            or name in result
            or path.is_absolute()
            or any(part in {"", ".", ".."} for part in name.split("/"))
        ):
            raise ProductionEvidencePreservationError(
                f"{label} checksum manifest is invalid"
            )
        result[name] = digest
    if (
        not result
        or len(path_styles) != 1
        or (require_sorted and list(result) != sorted(result))
    ):
        raise ProductionEvidencePreservationError(
            f"{label} checksum manifest is invalid"
        )
    return result


def _provenance(payload: bytes, evidence_kind: str, run_id: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionEvidencePreservationError(
            "preservation provenance is invalid"
        ) from exc
    if (
        not isinstance(value, dict)
        or set(value)
        != {
            "schema_version",
            "evidence_kind",
            "run_id",
            "node_name",
            "source_manifest_sha256",
            "archive_sha256",
            "python_sha256",
            "verifier_sha256",
        }
        or value["schema_version"] != PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01
        or value["evidence_kind"] != evidence_kind
        or value["run_id"] != run_id
        or not isinstance(value["node_name"], str)
        or not value["node_name"]
        or any(
            not isinstance(value[field], str)
            or _SHA256.fullmatch(value[field]) is None
            for field in (
                "source_manifest_sha256",
                "archive_sha256",
                "python_sha256",
                "verifier_sha256",
            )
        )
        or _canonical(value) != payload
    ):
        raise ProductionEvidencePreservationError(
            "preservation provenance is invalid"
        )
    return value


def _stream_digest(stream: object, *, capture: bool = False) -> tuple[str, bytes]:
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


def _archive(path: Path, run_id: str, source_manifest_sha256: str) -> int:
    try:
        metadata = path.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or not 1 <= metadata.st_size <= _MAXIMUM_ARCHIVE_BYTES
        ):
            raise OSError("unsafe archive")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        with os.fdopen(descriptor, "rb") as source:
            with tarfile.open(fileobj=source, mode="r:gz") as archive:
                members = archive.getmembers()
                if not members or len(members) > _MAXIMUM_MEMBERS:
                    raise ProductionEvidencePreservationError(
                        "archive member count is invalid"
                    )
                indexed: dict[str, tarfile.TarInfo] = {}
                expanded = 0
                for member in members:
                    name = member.name.rstrip("/")
                    pure = PurePosixPath(name)
                    if (
                        not name
                        or name in indexed
                        or pure.is_absolute()
                        or not pure.parts
                        or pure.parts[0] != run_id
                        or any(part in {"", ".", ".."} for part in name.split("/"))
                        or str(pure) != name
                        or not (member.isdir() or member.isreg())
                    ):
                        raise ProductionEvidencePreservationError(
                            "archive contains an unsafe or unsupported member"
                        )
                    if member.isreg():
                        expanded += member.size
                        if expanded > _MAXIMUM_EXPANDED_BYTES:
                            raise ProductionEvidencePreservationError(
                                "archive expanded size is excessive"
                            )
                    indexed[name] = member
                source_manifest_names = {
                    f"{run_id}/SHA256SUMS",
                    f"{run_id}/SHA256SUMS.root",
                } & set(indexed)
                if len(source_manifest_names) != 1:
                    raise ProductionEvidencePreservationError(
                        "archived source manifest is missing or ambiguous"
                    )
                source_name = next(iter(source_manifest_names))
                source_member = indexed.get(source_name)
                if source_member is None or not source_member.isreg():
                    raise ProductionEvidencePreservationError(
                        "archived source manifest is missing"
                    )
                source_stream = archive.extractfile(source_member)
                if source_stream is None:
                    raise ProductionEvidencePreservationError(
                        "archived source manifest cannot be read"
                    )
                observed, payload = _stream_digest(source_stream, capture=True)
                if observed != source_manifest_sha256:
                    raise ProductionEvidencePreservationError(
                        "archived source manifest identity disagrees"
                    )
                bindings = _bindings(
                    payload,
                    "source",
                    require_sorted=False,
                    allow_unprefixed=True,
                )
                regular = {
                    name.removeprefix(f"{run_id}/")
                    for name, member in indexed.items()
                    if member.isreg() and name != source_name
                }
                if set(bindings) != regular:
                    raise ProductionEvidencePreservationError(
                        "source checksum manifest does not cover the archive"
                    )
                for name, digest in bindings.items():
                    member = indexed.get(f"{run_id}/{name}")
                    stream = archive.extractfile(member) if member is not None else None
                    if (
                        member is None
                        or not member.isreg()
                        or stream is None
                        or _stream_digest(stream)[0] != digest
                    ):
                        raise ProductionEvidencePreservationError(
                            "archived source artifact checksum mismatch"
                        )
    except (OSError, tarfile.TarError) as exc:
        raise ProductionEvidencePreservationError(
            "preservation archive cannot be read"
        ) from exc
    return len(bindings)


def verify_production_evidence_preservation(
    root: Path,
    evidence_kind: str,
    run_id: str,
) -> VerifiedProductionEvidencePreservation:
    """Verify a generic preservation envelope and every archived source byte."""

    directory = Path(root)
    if (
        not directory.is_absolute()
        or directory.is_symlink()
        or not directory.is_dir()
        or _SAFE.fullmatch(evidence_kind) is None
        or _SAFE.fullmatch(run_id) is None
    ):
        raise ProductionEvidencePreservationError("preservation inputs are invalid")
    archive_name = f"{run_id}.tar.gz"
    entries = {path.name: path for path in directory.iterdir()}
    if set(entries) != {archive_name, "provenance.json", "SHA256SUMS"}:
        raise ProductionEvidencePreservationError(
            "preservation file set is invalid"
        )
    manifest_payload = _read(entries["SHA256SUMS"], maximum=1024 * 1024)
    bindings = _bindings(manifest_payload, "preservation")
    if set(bindings) != {archive_name, "provenance.json"}:
        raise ProductionEvidencePreservationError(
            "preservation checksum coverage is invalid"
        )
    provenance_payload = _read(entries["provenance.json"], maximum=1024 * 1024)
    observed = {
        archive_name: _digest(entries[archive_name]),
        "provenance.json": hashlib.sha256(provenance_payload).hexdigest(),
    }
    if observed != bindings:
        raise ProductionEvidencePreservationError(
            "preservation checksum mismatch"
        )
    provenance = _provenance(provenance_payload, evidence_kind, run_id)
    if provenance["archive_sha256"] != observed[archive_name]:
        raise ProductionEvidencePreservationError(
            "archive provenance digest disagrees"
        )
    count = _archive(
        entries[archive_name], run_id, str(provenance["source_manifest_sha256"])
    )
    return VerifiedProductionEvidencePreservation(
        directory,
        evidence_kind,
        run_id,
        str(provenance["node_name"]),
        observed[archive_name],
        str(provenance["source_manifest_sha256"]),
        hashlib.sha256(manifest_payload).hexdigest(),
        count,
    )
