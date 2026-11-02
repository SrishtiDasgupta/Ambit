"""Replay and bind preserved LAMMPS controller qualification evidence."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import stat
import uuid
import base64
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .lammps_agent_controller_package import (
    verify_lammps_agent_controller_package,
)
from .lammps_deterministic_controller import (
    verify_lammps_deterministic_controller_package,
)
from .production_evidence_preservation import (
    verify_production_evidence_preservation,
)
LAMMPS_CONTROLLER_EVIDENCE_BINDING_SCHEMA_V01 = (
    "ambit.lammps-controller-evidence-binding/v0.1"
)
LAMMPS_CONTROLLER_EVIDENCE_BINDING_PROVENANCE_SCHEMA_V01 = (
    "ambit.lammps-controller-evidence-binding-provenance/v0.1"
)
_COMPATIBILITY_PLACEHOLDER = "compatibility-sha256:" + "0" * 64
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ROLE_SPEC = {
    "deterministic-controller": (
        "lammps-deterministic-controller",
        "lammps-deterministic-controller-record",
        2,
        "deterministic",
    ),
    "controller-authority-negative": (
        "lammps-controller-authority-negative",
        "lammps-deterministic-controller-record",
        1,
        "deterministic",
    ),
    "deterministic-concurrency": (
        "lammps-controller-concurrency",
        "lammps-deterministic-controller-record",
        2,
        "deterministic",
    ),
    "agent-nominal": (
        "lammps-agent-controller",
        "lammps-agent-controller-record",
        1,
        "agent",
    ),
    "agent-recovery": (
        "lammps-agent-controller",
        "lammps-agent-controller-record",
        1,
        "agent",
    ),
    "agent-interruption": (
        "lammps-agent-controller-interruption",
        "lammps-agent-controller-record",
        1,
        "agent",
    ),
    "agent-concurrency": (
        "lammps-agent-controller-concurrency",
        "lammps-agent-controller-record",
        3,
        "agent",
    ),
}
_IMPLEMENTATION_MODULES = {
    "binding": "src.ambit.lammps_controller_evidence_binding",
    "admission-adapter": "src.ambit.lammps_experiment_epoch_admission",
    "preservation-verifier": "src.ambit.production_evidence_preservation",
}
_PACKAGE_FILES = {
    "controller-evidence-receipt.json",
    "controller-evidence-provenance.json",
    "SHA256SUMS",
}


class LammpsControllerEvidenceBindingError(ValueError):
    """Raised when controller evidence cannot be bound without ambiguity."""


@dataclass(frozen=True)
class LammpsControllerRecordBindingSource:
    root: Path
    preservation_root: Path


@dataclass(frozen=True)
class LammpsControllerEvidenceBindingPackage:
    directory: Path
    receipt: dict[str, object]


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


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular(
    path: Path,
    label: str,
    *,
    maximum: int = 64 * 1024 * 1024,
    allow_empty: bool = False,
) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > maximum
            or (before.st_size == 0 and not allow_empty)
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
        raise LammpsControllerEvidenceBindingError(
            f"{label} cannot be read"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise LammpsControllerEvidenceBindingError(
            f"{label} changed while being read"
        )
    return payload


def _directory(path: Path, label: str) -> Path:
    root = Path(path)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise LammpsControllerEvidenceBindingError(f"{label} is invalid")
    return root


def _source_manifest(root: Path, label: str) -> str:
    manifest = _regular(root / "SHA256SUMS", f"{label} manifest")
    try:
        lines = manifest.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise LammpsControllerEvidenceBindingError(
            f"{label} manifest is invalid"
        ) from exc
    bindings: dict[str, str] = {}
    for line in lines:
        digest, separator, relative = line.partition("  ")
        candidate = PurePosixPath(relative.removeprefix("./"))
        if (
            separator != "  "
            or _SHA256.fullmatch(digest) is None
            or not relative
            or candidate.is_absolute()
            or ".." in candidate.parts
            or str(candidate) == "SHA256SUMS"
            or str(candidate) in bindings
        ):
            raise LammpsControllerEvidenceBindingError(
                f"{label} manifest is invalid"
            )
        bindings[str(candidate)] = digest
    try:
        entries = list(root.rglob("*"))
    except OSError as exc:
        raise LammpsControllerEvidenceBindingError(
            f"{label} cannot be listed"
        ) from exc
    files: set[str] = set()
    for entry in entries:
        relative = entry.relative_to(root).as_posix()
        try:
            metadata = entry.lstat()
        except OSError as exc:
            raise LammpsControllerEvidenceBindingError(
                f"{label} entry cannot be inspected"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise LammpsControllerEvidenceBindingError(
                f"{label} contains a symbolic link"
            )
        if stat.S_ISREG(metadata.st_mode) and relative != "SHA256SUMS":
            files.add(relative)
        elif not stat.S_ISDIR(metadata.st_mode) and relative != "SHA256SUMS":
            raise LammpsControllerEvidenceBindingError(
                f"{label} contains an unsupported entry"
            )
    if set(bindings) != files:
        raise LammpsControllerEvidenceBindingError(
            f"{label} manifest coverage disagrees"
        )
    for relative, expected in bindings.items():
        if _sha256(
            _regular(
                root / relative,
                f"{label} artifact",
                allow_empty=True,
            )
        ) != expected:
            raise LammpsControllerEvidenceBindingError(
                f"{label} manifest digest disagrees"
            )
    return _sha256(manifest)


def _document(payload: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LammpsControllerEvidenceBindingError(f"{label} is invalid") from exc
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise LammpsControllerEvidenceBindingError(f"{label} is invalid")
    return value


def _expected_controller_manifests(
    role: str, qualification: dict[str, object]
) -> tuple[str, ...]:
    if role == "deterministic-controller":
        manifests = qualification.get("controller_manifests")
        values = (
            manifests.get("nominal") if isinstance(manifests, dict) else None,
            manifests.get("fault_recovery") if isinstance(manifests, dict) else None,
        )
    elif role == "controller-authority-negative":
        manifests = qualification.get("controller_manifests")
        values = (manifests.get("nominal") if isinstance(manifests, dict) else None,)
    elif role == "deterministic-concurrency":
        concurrency = qualification.get("concurrency")
        raw = concurrency.get("controller_manifests") if isinstance(concurrency, dict) else None
        values = tuple(raw) if isinstance(raw, list) else ()
    elif role == "agent-concurrency":
        concurrency = qualification.get("concurrency")
        raw = concurrency.get("controller_manifests") if isinstance(concurrency, dict) else None
        values = (
            qualification.get("controller_manifest_sha256"),
            *(tuple(raw) if isinstance(raw, list) else ()),
        )
    else:
        values = (qualification.get("controller_manifest_sha256"),)
    if any(not isinstance(value, str) or _SHA256.fullmatch(value) is None for value in values):
        raise LammpsControllerEvidenceBindingError(
            "qualification controller manifests are invalid"
        )
    return values  # type: ignore[return-value]


def _loaded_implementation_sha256s(family: str) -> dict[str, str]:
    modules = {
        **_IMPLEMENTATION_MODULES,
        "controller-package-verifier": (
            "src.ambit.lammps_deterministic_controller"
            if family == "deterministic"
            else "src.ambit.lammps_agent_controller_package"
        ),
    }
    result: dict[str, str] = {}
    for label, module_name in modules.items():
        specification = importlib.util.find_spec(module_name)
        if (
            specification is None
            or specification.origin is None
            or specification.loader is None
            or not hasattr(specification.loader, "get_data")
        ):
            raise LammpsControllerEvidenceBindingError(
                "binding implementation cannot be resolved"
            )
        try:
            loaded = specification.loader.get_data(specification.origin)
        except (OSError, ImportError) as exc:
            raise LammpsControllerEvidenceBindingError(
                "binding implementation cannot be read"
            ) from exc
        if not isinstance(loaded, bytes) or not loaded:
            raise LammpsControllerEvidenceBindingError(
                "binding implementation is invalid"
            )
        result[label] = _sha256(loaded)
    return result


def _validate_receipt(receipt: dict[str, object]) -> None:
    from .lammps_experiment_epoch_admission import (
        validate_lammps_experiment_epoch_evidence,
    )

    role = receipt.get("role")
    if not isinstance(role, str):
        raise LammpsControllerEvidenceBindingError("binding role is invalid")
    try:
        validate_lammps_experiment_epoch_evidence(
            role=role,
            payload=_canonical(receipt),
            compatibility_epoch=_COMPATIBILITY_PLACEHOLDER,
        )
    except ValueError as exc:
        raise LammpsControllerEvidenceBindingError(
            "binding receipt is invalid"
        ) from exc


def _package_manifest(root: Path) -> bytes:
    names = (
        "controller-evidence-provenance.json",
        "controller-evidence-receipt.json",
    )
    return "".join(
        f"{_sha256(_regular(root / name, name))}  {name}\n" for name in names
    ).encode("ascii")


def materialize_lammps_controller_evidence_binding(
    *,
    role: str,
    qualification_root: Path,
    qualification_preservation_root: Path,
    controller_records: tuple[LammpsControllerRecordBindingSource, ...],
    destination: Path,
) -> LammpsControllerEvidenceBindingPackage:
    """Replay source and preservation packages, then write one binding receipt."""

    if role not in _ROLE_SPEC:
        raise LammpsControllerEvidenceBindingError("binding role is invalid")
    qualification_kind, record_kind, record_count, family = _ROLE_SPEC[role]
    if len(controller_records) != record_count:
        raise LammpsControllerEvidenceBindingError(
            "controller record count disagrees"
        )
    qualification_root = _directory(qualification_root, "qualification root")
    qualification_manifest = _source_manifest(
        qualification_root, "qualification source"
    )
    qualification_manifest_payload = _regular(
        qualification_root / "SHA256SUMS", "qualification source manifest"
    )
    qualification_payload = _regular(
        qualification_root / "qualification.json", "qualification"
    )
    qualification = _document(qualification_payload, "qualification")
    qualification_preservation_root = _directory(
        qualification_preservation_root, "qualification preservation root"
    )
    try:
        qualification_preservation = verify_production_evidence_preservation(
            qualification_preservation_root,
            qualification_kind,
            qualification_preservation_root.name,
        )
    except ValueError as exc:
        raise LammpsControllerEvidenceBindingError(
            "qualification preservation is invalid"
        ) from exc
    if (
        qualification_preservation.root != qualification_preservation_root
        or qualification_preservation.evidence_kind != qualification_kind
        or qualification_preservation.run_id
        != qualification_preservation_root.name
        or qualification_preservation.source_manifest_sha256
        != qualification_manifest
    ):
        raise LammpsControllerEvidenceBindingError(
            "qualification preservation source disagrees"
        )

    expected_manifests = _expected_controller_manifests(role, qualification)
    record_receipts = []
    observed_manifests = []
    for record in controller_records:
        record_root = _directory(record.root, "controller record root")
        record_manifest = _source_manifest(record_root, "controller record")
        try:
            if family == "deterministic":
                verify_lammps_deterministic_controller_package(record_root)
            else:
                verify_lammps_agent_controller_package(record_root)
        except ValueError as exc:
            raise LammpsControllerEvidenceBindingError(
                "controller record replay failed"
            ) from exc
        preservation_root = _directory(
            record.preservation_root, "controller record preservation root"
        )
        try:
            preserved = verify_production_evidence_preservation(
                preservation_root,
                record_kind,
                preservation_root.name,
            )
        except ValueError as exc:
            raise LammpsControllerEvidenceBindingError(
                "controller record preservation is invalid"
            ) from exc
        if (
            preserved.root != preservation_root
            or preserved.evidence_kind != record_kind
            or preserved.run_id != preservation_root.name
            or preserved.source_manifest_sha256 != record_manifest
        ):
            raise LammpsControllerEvidenceBindingError(
                "controller record preservation source disagrees"
            )
        observed_manifests.append(record_manifest)
        record_receipts.append(
            {
                "source_manifest_sha256": record_manifest,
                "preservation_source_manifest_sha256": preserved.source_manifest_sha256,
                "preservation_archive_sha256": preserved.archive_sha256,
                "preservation_manifest_sha256": preserved.preservation_manifest_sha256,
            }
        )
    if tuple(observed_manifests) != expected_manifests:
        raise LammpsControllerEvidenceBindingError(
            "controller record manifests disagree with qualification"
        )

    receipt: dict[str, object] = {
        "schema_version": LAMMPS_CONTROLLER_EVIDENCE_BINDING_SCHEMA_V01,
        "role": role,
        "qualification_payload_base64": base64.b64encode(
            qualification_payload
        ).decode("ascii"),
        "qualification_payload_sha256": _sha256(qualification_payload),
        "qualification_manifest_base64": base64.b64encode(
            qualification_manifest_payload
        ).decode("ascii"),
        "qualification_manifest_sha256": qualification_manifest,
        "qualification_preservation_source_manifest_sha256": (
            qualification_preservation.source_manifest_sha256
        ),
        "qualification_preservation_archive_sha256": (
            qualification_preservation.archive_sha256
        ),
        "qualification_preservation_manifest_sha256": (
            qualification_preservation.preservation_manifest_sha256
        ),
        "controller_records": record_receipts,
        "implementation_sha256s": _loaded_implementation_sha256s(family),
        "verification": "pass",
    }
    _validate_receipt(receipt)
    receipt_payload = _canonical(receipt)
    provenance = {
        "schema_version": LAMMPS_CONTROLLER_EVIDENCE_BINDING_PROVENANCE_SCHEMA_V01,
        "role": role,
        "receipt_sha256": _sha256(receipt_payload),
        "qualification_manifest_sha256": qualification_manifest,
        "implementation_sha256s": receipt["implementation_sha256s"],
    }
    destination = Path(destination)
    if (
        not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
    ):
        raise LammpsControllerEvidenceBindingError("destination is invalid")
    parent = destination.parent
    if not parent.is_absolute() or parent.is_symlink() or not parent.is_dir():
        raise LammpsControllerEvidenceBindingError(
            "destination parent is invalid"
        )
    partial = parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    try:
        partial.mkdir(mode=0o700)
        (partial / "controller-evidence-receipt.json").write_bytes(receipt_payload)
        (partial / "controller-evidence-provenance.json").write_bytes(
            _canonical(provenance)
        )
        (partial / "SHA256SUMS").write_bytes(_package_manifest(partial))
        for path in partial.iterdir():
            path.chmod(0o400)
        partial.chmod(0o500)
        partial.rename(destination)
    except OSError as exc:
        raise LammpsControllerEvidenceBindingError(
            "binding package cannot be materialized"
        ) from exc
    return verify_lammps_controller_evidence_binding(destination)


def verify_lammps_controller_evidence_binding(
    directory: Path,
) -> LammpsControllerEvidenceBindingPackage:
    """Replay one sealed binding package without consulting its source paths."""

    root = _directory(directory, "binding package")
    try:
        entries = {entry.name for entry in root.iterdir()}
    except OSError as exc:
        raise LammpsControllerEvidenceBindingError(
            "binding package cannot be listed"
        ) from exc
    if entries != _PACKAGE_FILES:
        raise LammpsControllerEvidenceBindingError(
            "binding package file set is invalid"
        )
    if _regular(root / "SHA256SUMS", "binding manifest") != _package_manifest(root):
        raise LammpsControllerEvidenceBindingError("binding manifest disagrees")
    receipt_payload = _regular(
        root / "controller-evidence-receipt.json", "binding receipt"
    )
    receipt = _document(receipt_payload, "binding receipt")
    if receipt_payload != _canonical(receipt):
        raise LammpsControllerEvidenceBindingError(
            "binding receipt is noncanonical"
        )
    _validate_receipt(receipt)
    provenance_payload = _regular(
        root / "controller-evidence-provenance.json", "binding provenance"
    )
    provenance = _document(provenance_payload, "binding provenance")
    expected_provenance = {
        "schema_version": LAMMPS_CONTROLLER_EVIDENCE_BINDING_PROVENANCE_SCHEMA_V01,
        "role": receipt["role"],
        "receipt_sha256": _sha256(receipt_payload),
        "qualification_manifest_sha256": receipt[
            "qualification_manifest_sha256"
        ],
        "implementation_sha256s": receipt["implementation_sha256s"],
    }
    if provenance != expected_provenance or provenance_payload != _canonical(provenance):
        raise LammpsControllerEvidenceBindingError(
            "binding provenance disagrees"
        )
    return LammpsControllerEvidenceBindingPackage(root, receipt)
