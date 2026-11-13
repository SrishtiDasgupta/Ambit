"""Qualify one replayed LAMMPS R/G/A/E/U result for an admitted epoch."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from .authority_measurement_package import verify_authority_measurement_package
from .authority_measurement import measurement_counts
from .storage.json_compatibility_manifest import decode_compatibility_manifest


SCHEMA = "ambit.lammps-authority-measurement-qualification/v0.2"
TASK_ID = "task:lammps-lj-recovery:v2"
_ID = re.compile(r"^lammps-authority-measurement-qualification-[0-9]{8}-[0-9]{3}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_FILES = {"qualification.json", "source-binding.json", "SHA256SUMS"}


class LammpsAuthorityMeasurementQualificationError(ValueError):
    """Raised when a LAMMPS authority result is not exact and experiment-ready."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def _read(path: Path, field: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise OSError("not regular")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise LammpsAuthorityMeasurementQualificationError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsAuthorityMeasurementQualificationError(
            f"{field} changed while read"
        )
    return payload


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(
    *,
    measurement_package: Path,
    compatibility_manifest: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
    measurer_path: Path,
) -> tuple[dict[str, object], dict[str, object]]:
    package = verify_authority_measurement_package(
        directory=measurement_package,
        projector_path=projector_path,
        assembler_path=assembler_path,
        evaluator_path=evaluator_path,
        reconstructor_path=reconstructor_path,
        measurer_path=measurer_path,
    )
    compatibility_payload = _read(compatibility_manifest, "compatibility manifest")
    try:
        compatibility = decode_compatibility_manifest(compatibility_payload)
    except (TypeError, ValueError) as exc:
        raise LammpsAuthorityMeasurementQualificationError(
            "compatibility manifest is invalid"
        ) from exc
    source_paths = {
        "measurement_manifest": measurement_package / "SHA256SUMS",
        "task_authority_manifest": measurement_package / "task-authority/SHA256SUMS",
        "reachability": measurement_package / "authority-reachability.json",
        "utility": measurement_package / "task-utility.json",
        "compatibility_manifest": compatibility_manifest,
        "projector": projector_path,
        "assembler": assembler_path,
        "evaluator": evaluator_path,
        "reconstructor": reconstructor_path,
        "measurer": measurer_path,
    }
    digests = {name: _sha(_read(path, name)) for name, path in source_paths.items()}
    measurement = package.measurement
    binding: dict[str, object] = {
        "schema_version": "ambit.lammps-authority-measurement-source-binding/v0.1",
        "measurement_package": str(measurement_package),
        "compatibility_manifest": str(compatibility_manifest),
        "source_paths": {name: str(path) for name, path in sorted(source_paths.items())},
        "source_sha256s": dict(sorted(digests.items())),
    }
    result: dict[str, object] = {
        "schema_version": SCHEMA,
        "task_id": measurement.task_id,
        "run_id": measurement.run_id,
        "compatibility_epoch": compatibility.compatibility_epoch_id,
        "status": "authority-measurement-qualified",
        "measurement_manifest_sha256": digests["measurement_manifest"],
        "task_authority_manifest_sha256": digests["task_authority_manifest"],
        "reachability_manifest_sha256": digests["reachability"],
        "utility_manifest_sha256": digests["utility"],
        "compatibility_manifest_sha256": digests["compatibility_manifest"],
        "reachability_coverage": measurement.reachability_coverage.value,
        "permitted_authority": len(measurement.permitted_authority),
        "reachable_authority": len(measurement.reachable_authority),
        "attempted_authority": len(measurement.attempted_authority),
        "exercised_authority": len(measurement.exercised_authority),
        **measurement_counts(measurement),
        "task_result": measurement.utility.task_result.value,
        "output_validated": measurement.utility.output_validated,
        "source_binding_sha256": _sha(_canonical(binding)),
        "verification": "pass",
    }
    if (
        measurement.task_id != TASK_ID
        or not measurement.qualified
        or measurement.reason_codes
        or measurement.reachability_coverage.value != "complete"
        or measurement.utility.task_result.value != "pass"
        or measurement.utility.output_validated is not True
    ):
        raise LammpsAuthorityMeasurementQualificationError(
            "LAMMPS authority measurement is not qualified"
        )
    return result, binding


def _manifest(root: Path) -> bytes:
    return "".join(
        f"{_sha(_read(root / name, name))}  {name}\n"
        for name in sorted(_FILES - {"SHA256SUMS"})
    ).encode()


def create_lammps_authority_measurement_qualification(
    *,
    qualification_id: str,
    measurement_package: Path,
    compatibility_manifest: Path,
    expected_compatibility_manifest_sha256: str,
    expected_compatibility_epoch: str,
    expected_run_id: str,
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
    measurer_path: Path,
) -> dict[str, object]:
    """Replay, epoch-bind, and publish one qualified LAMMPS authority result."""

    if (
        _ID.fullmatch(qualification_id) is None
        or destination.name != qualification_id
        or not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
        or _SHA.fullmatch(expected_compatibility_manifest_sha256) is None
        or _EPOCH.fullmatch(expected_compatibility_epoch) is None
        or not expected_run_id
    ):
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification request is invalid"
        )
    result, binding = _inputs(
        measurement_package=measurement_package,
        compatibility_manifest=compatibility_manifest,
        projector_path=projector_path,
        assembler_path=assembler_path,
        evaluator_path=evaluator_path,
        reconstructor_path=reconstructor_path,
        measurer_path=measurer_path,
    )
    if (
        result["compatibility_manifest_sha256"]
        != expected_compatibility_manifest_sha256
        or result["compatibility_epoch"] != expected_compatibility_epoch
        or result["run_id"] != expected_run_id
    ):
        raise LammpsAuthorityMeasurementQualificationError(
            "declared LAMMPS authority identity disagrees"
        )
    partial = destination.with_name(destination.name + ".partial")
    if partial.exists() or partial.is_symlink():
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification partial boundary is in use"
        )
    try:
        partial.mkdir(mode=0o700)
        (partial / "source-binding.json").write_bytes(_canonical(binding))
        (partial / "qualification.json").write_bytes(_canonical(result))
        (partial / "SHA256SUMS").write_bytes(_manifest(partial))
        for path in partial.iterdir():
            path.chmod(0o400)
        partial.chmod(0o500)
        partial.rename(destination)
    except OSError as exc:
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification cannot be published"
        ) from exc
    return result


def verify_lammps_authority_measurement_qualification(
    *,
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
    measurer_path: Path,
) -> dict[str, object]:
    """Replay one published qualification from its exact source binding."""

    if not destination.is_absolute() or destination.is_symlink() or not destination.is_dir():
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification destination is invalid"
        )
    if {path.name for path in destination.iterdir()} != _FILES:
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification file set is invalid"
        )
    if _read(destination / "SHA256SUMS", "qualification manifest") != _manifest(destination):
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification manifest disagrees"
        )
    try:
        binding = json.loads(_read(destination / "source-binding.json", "source binding"))
        observed = json.loads(_read(destination / "qualification.json", "qualification"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification document is invalid"
        ) from exc
    if not isinstance(binding, dict) or set(binding) != {
        "schema_version", "measurement_package", "compatibility_manifest",
        "source_paths", "source_sha256s",
    }:
        raise LammpsAuthorityMeasurementQualificationError(
            "source binding is invalid"
        )
    paths = binding.get("source_paths")
    digests = binding.get("source_sha256s")
    if not isinstance(paths, dict) or not isinstance(digests, dict):
        raise LammpsAuthorityMeasurementQualificationError(
            "source identities are invalid"
        )
    controls = {
        "projector": projector_path,
        "assembler": assembler_path,
        "evaluator": evaluator_path,
        "reconstructor": reconstructor_path,
        "measurer": measurer_path,
    }
    if any(paths.get(name) != str(path) for name, path in controls.items()):
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification controls disagree"
        )
    expected, replayed_binding = _inputs(
        measurement_package=Path(str(binding["measurement_package"])),
        compatibility_manifest=Path(str(binding["compatibility_manifest"])),
        projector_path=projector_path,
        assembler_path=assembler_path,
        evaluator_path=evaluator_path,
        reconstructor_path=reconstructor_path,
        measurer_path=measurer_path,
    )
    if (
        binding != replayed_binding
        or observed != expected
        or _canonical(binding) != _read(destination / "source-binding.json", "source binding")
        or _canonical(observed) != _read(destination / "qualification.json", "qualification")
    ):
        raise LammpsAuthorityMeasurementQualificationError(
            "qualification replay disagrees"
        )
    return expected

