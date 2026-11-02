"""Atomic package and semantic replay for one LAMMPS experiment epoch."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .experiment_readiness_package import (
    ExperimentReadinessArtifactSource,
    ExperimentReadinessPackage,
    ExperimentReadinessPackageError,
    materialize_experiment_readiness_package,
    verify_experiment_readiness_package,
)
from .lammps_experiment_epoch_admission import (
    LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES,
    LammpsExperimentEpochAdmissionError,
    adapt_lammps_experiment_epoch,
)
from .storage.json_experiment_readiness import (
    decode_experiment_readiness_input,
    encode_experiment_readiness_input,
)


class LammpsExperimentEpochAdmissionPackageError(ValueError):
    """Raised when a LAMMPS epoch package cannot be created or replayed."""


@dataclass(frozen=True)
class LammpsExperimentEpochEvidenceSource:
    role: str
    path: Path


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise LammpsExperimentEpochAdmissionPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise LammpsExperimentEpochAdmissionPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    payload = b"".join(chunks)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsExperimentEpochAdmissionPackageError(
            f"{field} changed while read"
        )
    return payload


def _sources(
    *,
    evidence_sources: tuple[LammpsExperimentEpochEvidenceSource, ...],
    adapter_path: Path,
    package_path: Path,
    cli_path: Path,
    readiness_package_path: Path,
) -> tuple[dict[str, bytes], tuple[ExperimentReadinessArtifactSource, ...]]:
    if not isinstance(evidence_sources, tuple) or not all(
        isinstance(item, LammpsExperimentEpochEvidenceSource)
        for item in evidence_sources
    ):
        raise LammpsExperimentEpochAdmissionPackageError(
            "evidence sources are invalid"
        )
    roles = tuple(item.role for item in evidence_sources)
    reserved = {
        "admission-adapter",
        "admission-package",
        "admission-cli",
        "readiness-package",
    }
    if (
        any(not isinstance(role, str) for role in roles)
        or reserved.intersection(roles)
        or len(roles) != len(set(roles))
    ):
        raise LammpsExperimentEpochAdmissionPackageError(
            "evidence source roles are duplicated or reserved"
        )
    unknown = set(roles) - set(LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES)
    if unknown:
        raise LammpsExperimentEpochAdmissionPackageError(
            "evidence source role is unsupported"
        )
    adapter = Path(adapter_path)
    package = Path(package_path)
    cli = Path(cli_path)
    readiness_package = Path(readiness_package_path)
    source_paths = tuple(Path(item.path) for item in evidence_sources) + (
        adapter,
        package,
        cli,
        readiness_package,
    )
    if any(not path.is_absolute() for path in source_paths):
        raise LammpsExperimentEpochAdmissionPackageError(
            "all evidence and implementation sources must be absolute"
        )
    payloads = {
        item.role: _regular_bytes(Path(item.path), item.role)
        for item in evidence_sources
    }
    payloads["admission-adapter"] = _regular_bytes(adapter, "admission-adapter")
    payloads["admission-package"] = _regular_bytes(package, "admission-package")
    payloads["admission-cli"] = _regular_bytes(cli, "admission-cli")
    payloads["readiness-package"] = _regular_bytes(
        readiness_package,
        "readiness-package",
    )
    generic_sources = tuple(
        ExperimentReadinessArtifactSource(item.role, Path(item.path))
        for item in evidence_sources
    ) + (
        ExperimentReadinessArtifactSource("admission-adapter", adapter),
        ExperimentReadinessArtifactSource("admission-package", package),
        ExperimentReadinessArtifactSource("admission-cli", cli),
        ExperimentReadinessArtifactSource(
            "readiness-package",
            readiness_package,
        ),
    )
    return payloads, generic_sources


def materialize_lammps_experiment_epoch_admission(
    *,
    epoch_id: str,
    compatibility_epoch: str,
    evidence_sources: tuple[LammpsExperimentEpochEvidenceSource, ...],
    adapter_path: Path,
    package_path: Path,
    cli_path: Path,
    readiness_package_path: Path,
    evaluator_path: Path,
    destination: Path,
) -> ExperimentReadinessPackage:
    """Create a generic readiness package only through the LAMMPS adapter."""

    payloads, generic_sources = _sources(
        evidence_sources=evidence_sources,
        adapter_path=adapter_path,
        package_path=package_path,
        cli_path=cli_path,
        readiness_package_path=readiness_package_path,
    )
    try:
        readiness_input = adapt_lammps_experiment_epoch(
            epoch_id=epoch_id,
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=payloads,
        )
        return materialize_experiment_readiness_package(
            readiness_input=readiness_input,
            artifact_sources=generic_sources,
            evaluator_path=evaluator_path,
            destination=destination,
        )
    except (
        ExperimentReadinessPackageError,
        LammpsExperimentEpochAdmissionError,
    ) as exc:
        raise LammpsExperimentEpochAdmissionPackageError(str(exc)) from exc


def verify_lammps_experiment_epoch_admission(
    *,
    directory: Path,
    adapter_path: Path,
    package_path: Path,
    cli_path: Path,
    readiness_package_path: Path,
    evaluator_path: Path,
) -> ExperimentReadinessPackage:
    """Replay generic integrity and independently re-run LAMMPS semantics."""

    try:
        result = verify_experiment_readiness_package(
            directory=directory,
            evaluator_path=evaluator_path,
        )
        root = result.directory
        input_payload = _regular_bytes(
            root / "experiment-readiness-input.json",
            "experiment-readiness-input",
        )
        observed = decode_experiment_readiness_input(input_payload)
        evidence_root = root / "evidence"
        payloads = {
            artifact.artifact_id: _regular_bytes(
                evidence_root / artifact.artifact_id,
                artifact.artifact_id,
            )
            for artifact in observed.artifacts
        }
        declared_adapter = _regular_bytes(Path(adapter_path), "admission-adapter")
        declared_package = _regular_bytes(Path(package_path), "admission-package")
        declared_cli = _regular_bytes(Path(cli_path), "admission-cli")
        declared_readiness_package = _regular_bytes(
            Path(readiness_package_path),
            "readiness-package",
        )
        if (
            payloads.get("admission-adapter") != declared_adapter
            or payloads.get("admission-package") != declared_package
            or payloads.get("admission-cli") != declared_cli
            or payloads.get("readiness-package") != declared_readiness_package
        ):
            raise LammpsExperimentEpochAdmissionPackageError(
                "preserved admission implementation disagrees"
            )
        expected = adapt_lammps_experiment_epoch(
            epoch_id=observed.epoch_id,
            compatibility_epoch=observed.compatibility_epoch,
            evidence_payloads=payloads,
        )
        if (
            expected != observed
            or encode_experiment_readiness_input(expected) != input_payload
        ):
            raise LammpsExperimentEpochAdmissionPackageError(
                "LAMMPS readiness semantics disagree"
            )
        return result
    except LammpsExperimentEpochAdmissionPackageError:
        raise
    except (OSError, TypeError, ValueError, ExperimentReadinessPackageError) as exc:
        raise LammpsExperimentEpochAdmissionPackageError(str(exc)) from exc
