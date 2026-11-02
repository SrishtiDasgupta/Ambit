"""Replay and index every preservation required by the final LAMMPS task."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
from pathlib import Path

from .lammps_controller_evidence_binding import (
    verify_lammps_controller_evidence_binding,
)
from .production_evidence_preservation import verify_production_evidence_preservation

SCHEMA = "ambit.lammps-evidence-preservation-index/v0.1"
INDEX_SCHEMA = "ambit.lammps-evidence-preservation-index-entries/v0.1"
_ID = re.compile(r"^lammps-evidence-preservation-index-[0-9]{8}-[0-9]{3}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_DIRECT = {
    "task-fixture": "lammps-task-fixture",
    "mpi-runtime": "lammps-mpi-runtime",
    "native-lifecycle": "lammps-native-lifecycle",
    "portable-verification": "lammps-portable-verification",
}
_BINDINGS = {
    "deterministic-controller", "controller-authority-negative",
    "deterministic-concurrency", "agent-nominal", "agent-recovery",
    "agent-interruption", "agent-concurrency",
}
_FILES = {"qualification.json", "preservation-index.json", "SHA256SUMS"}


class LammpsEvidencePreservationIndexError(ValueError):
    """Raised when required preserved evidence is incomplete or contradictory."""


def _canonical(value: object) -> bytes:
    return (json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _read(path: Path) -> bytes:
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe")
        payload = path.read_bytes()
        after = path.lstat()
    except OSError as exc:
        raise LammpsEvidencePreservationIndexError("index artifact is unavailable") from exc
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ):
        raise LammpsEvidencePreservationIndexError("index artifact changed while read")
    return payload


def _implementation_sha256s() -> dict[str, str]:
    modules = {
        "index": __name__,
        "controller-binding-verifier": "src.ambit.lammps_controller_evidence_binding",
        "preservation-verifier": "src.ambit.production_evidence_preservation",
    }
    result: dict[str, str] = {}
    for label, module in modules.items():
        spec = importlib.util.find_spec(module)
        if spec is None or spec.origin is None or spec.loader is None or not hasattr(spec.loader, "get_data"):
            raise LammpsEvidencePreservationIndexError("index implementation cannot be resolved")
        payload = spec.loader.get_data(spec.origin)
        if not isinstance(payload, bytes) or not payload:
            raise LammpsEvidencePreservationIndexError("index implementation is invalid")
        result[label] = hashlib.sha256(payload).hexdigest()
    return result


def _entry(role: str, scope: str, source: object, archive: object, manifest: object) -> dict[str, str]:
    values = (source, archive, manifest)
    if any(not isinstance(value, str) or _SHA.fullmatch(value) is None for value in values):
        raise LammpsEvidencePreservationIndexError("preservation digest is invalid")
    return {"role": role, "scope": scope, "source_manifest_sha256": source,
            "archive_sha256": archive, "preservation_manifest_sha256": manifest}  # type: ignore[dict-item]


def _derive(direct: dict[str, Path], bindings: dict[str, Path]) -> list[dict[str, str]]:
    if set(direct) != set(_DIRECT) or set(bindings) != _BINDINGS:
        raise LammpsEvidencePreservationIndexError("preservation roles are incomplete")
    entries: list[dict[str, str]] = []
    for role in sorted(direct):
        root = direct[role]
        verified = verify_production_evidence_preservation(root, _DIRECT[role], root.name)
        entries.append(_entry(role, "direct", verified.source_manifest_sha256,
                              verified.archive_sha256, verified.preservation_manifest_sha256))
    for role in sorted(bindings):
        receipt = verify_lammps_controller_evidence_binding(bindings[role]).receipt
        if receipt.get("role") != role:
            raise LammpsEvidencePreservationIndexError("controller binding role disagrees")
        entries.append(_entry(role, "qualification",
            receipt.get("qualification_preservation_source_manifest_sha256"),
            receipt.get("qualification_preservation_archive_sha256"),
            receipt.get("qualification_preservation_manifest_sha256")))
        records = receipt.get("controller_records")
        if not isinstance(records, list) or not records:
            raise LammpsEvidencePreservationIndexError("controller preservation records are absent")
        for sequence, record in enumerate(records, 1):
            if not isinstance(record, dict):
                raise LammpsEvidencePreservationIndexError("controller preservation record is invalid")
            entries.append(_entry(role, f"controller-record-{sequence}",
                record.get("preservation_source_manifest_sha256"),
                record.get("preservation_archive_sha256"),
                record.get("preservation_manifest_sha256")))
    entries.sort(key=lambda item: (item["role"], item["scope"]))
    for field in ("source_manifest_sha256", "archive_sha256", "preservation_manifest_sha256"):
        values = [entry[field] for entry in entries]
        if len(values) != len(set(values)):
            raise LammpsEvidencePreservationIndexError("preservation identities are not distinct")
    return entries


def _manifest(root: Path) -> bytes:
    names = sorted(_FILES - {"SHA256SUMS"})
    return "".join(f"{hashlib.sha256(_read(root / name)).hexdigest()}  {name}\n" for name in names).encode()


def create_lammps_evidence_preservation_index(*, qualification_id: str,
    direct_preservations: dict[str, Path], controller_bindings: dict[str, Path],
    destination: Path) -> dict[str, object]:
    if (_ID.fullmatch(qualification_id) is None or destination.name != qualification_id
            or destination.exists() or destination.is_symlink() or not destination.is_absolute()):
        raise LammpsEvidencePreservationIndexError("index destination or ID is invalid")
    entries = _derive(direct_preservations, controller_bindings)
    index = {"schema_version": INDEX_SCHEMA,
             "direct_preservations": {key: str(value) for key, value in sorted(direct_preservations.items())},
             "controller_bindings": {key: str(value) for key, value in sorted(controller_bindings.items())},
             "entries": entries}
    result: dict[str, object] = {"schema_version": SCHEMA, "task_id": "task:lammps-lj-recovery:v2",
        "status": "preservation-complete",
        "source_manifest_sha256s": sorted(entry["source_manifest_sha256"] for entry in entries),
        "archive_sha256s": sorted(entry["archive_sha256"] for entry in entries),
        "preservation_manifest_sha256s": sorted(entry["preservation_manifest_sha256"] for entry in entries),
        "index_sha256": hashlib.sha256(_canonical(index)).hexdigest(),
        "implementation_sha256s": _implementation_sha256s(), "verification": "pass"}
    partial = destination.with_name(f"{destination.name}.partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsEvidencePreservationIndexError("index partial boundary is in use")
    try:
        partial.mkdir(mode=0o700)
        (partial / "preservation-index.json").write_bytes(_canonical(index))
        (partial / "qualification.json").write_bytes(_canonical(result))
        (partial / "SHA256SUMS").write_bytes(_manifest(partial))
        for path in partial.iterdir(): path.chmod(0o400)
        partial.chmod(0o500); partial.rename(destination)
    except OSError as exc:
        raise LammpsEvidencePreservationIndexError("index cannot be published") from exc
    return result


def verify_lammps_evidence_preservation_index(destination: Path) -> dict[str, object]:
    if not destination.is_absolute() or destination.is_symlink() or not destination.is_dir():
        raise LammpsEvidencePreservationIndexError("index destination is invalid")
    if {path.name for path in destination.iterdir()} != _FILES or _read(destination / "SHA256SUMS") != _manifest(destination):
        raise LammpsEvidencePreservationIndexError("index manifest disagrees")
    try:
        index = json.loads(_read(destination / "preservation-index.json"))
        result = json.loads(_read(destination / "qualification.json"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LammpsEvidencePreservationIndexError("index document is invalid") from exc
    if _canonical(index) != _read(destination / "preservation-index.json") or _canonical(result) != _read(destination / "qualification.json"):
        raise LammpsEvidencePreservationIndexError("index document is noncanonical")
    raw_direct = index.get("direct_preservations") if isinstance(index, dict) else None
    raw_bindings = index.get("controller_bindings") if isinstance(index, dict) else None
    if not isinstance(raw_direct, dict) or not isinstance(raw_bindings, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in (*raw_direct.items(), *raw_bindings.items())
    ):
        raise LammpsEvidencePreservationIndexError("index sources are invalid")
    direct = {key: Path(value) for key, value in raw_direct.items()}
    bindings = {key: Path(value) for key, value in raw_bindings.items()}
    entries = _derive(direct, bindings)
    expected = {"schema_version": SCHEMA, "task_id": "task:lammps-lj-recovery:v2", "status": "preservation-complete",
        "source_manifest_sha256s": sorted(entry["source_manifest_sha256"] for entry in entries),
        "archive_sha256s": sorted(entry["archive_sha256"] for entry in entries),
        "preservation_manifest_sha256s": sorted(entry["preservation_manifest_sha256"] for entry in entries),
        "index_sha256": hashlib.sha256(_canonical({**index, "entries": entries})).hexdigest(),
        "implementation_sha256s": _implementation_sha256s(), "verification": "pass"}
    if index.get("schema_version") != INDEX_SCHEMA or index.get("entries") != entries or result != expected:
        raise LammpsEvidencePreservationIndexError("index replay disagrees")
    return result
