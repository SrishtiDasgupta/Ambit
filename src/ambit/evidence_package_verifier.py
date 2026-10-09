"""Independent, fail-closed verification of a sealed AMBIT evidence package."""

from __future__ import annotations

import hashlib
import os
import stat
from datetime import datetime
from pathlib import Path, PurePosixPath

from .schemas.evidence_verification import (
    EvidenceVerificationReport,
    VerificationDisposition,
    VerifiedFile,
)
from .schemas.run_artifacts import (
    CollectionStatus,
    EvidenceArtifact,
    RunArtifactValidationError,
    validate_run_artifact_set,
)
from .storage.json_compatibility_manifest import read_compatibility_manifest
from .storage.json_run_artifacts import (
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
)


class EvidencePackageVerificationError(ValueError):
    """Raised when the package root or verifier invocation is unsafe."""


_CONTROL_FILES = (
    ("compatibility-manifest", "compatibility-manifest.json"),
    ("evidence-manifest", "evidence-manifest.json"),
    ("run-outcome", "run-outcome.json"),
    ("run-plan", "run-plan.json"),
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_regular(root: Path, relative_path: str) -> Path | None:
    relative = PurePosixPath(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    candidate = root
    try:
        for part in relative.parts:
            candidate = candidate / part
            metadata = candidate.lstat()
            if stat.S_ISLNK(metadata.st_mode):
                return None
        if not stat.S_ISREG(candidate.lstat().st_mode):
            return None
    except OSError:
        return None
    return candidate


def _observed_file(logical_id: str, relative_path: str, path: Path) -> VerifiedFile:
    return VerifiedFile(
        logical_id=logical_id,
        relative_path=relative_path,
        size_bytes=path.stat().st_size,
        sha256=_sha256(path),
    )


def _verify_declared_artifact(
    root: Path,
    artifact: EvidenceArtifact,
    failures: set[str],
) -> VerifiedFile | None:
    path = _safe_regular(root, artifact.relative_path)
    if artifact.collection_status is CollectionStatus.MISSING:
        declared_path = root.joinpath(*PurePosixPath(artifact.relative_path).parts)
        if declared_path.exists() or declared_path.is_symlink():
            failures.add("missing-evidence-unexpectedly-present")
        return None
    if path is None:
        if artifact.collection_status is CollectionStatus.COLLECTED:
            failures.add("evidence-not-regular")
        elif artifact.collection_status is CollectionStatus.PARTIAL:
            failures.add("partial-evidence-not-regular")
        return None
    observed = _observed_file(
        artifact.artifact_id,
        artifact.relative_path,
        path,
    )
    if artifact.size_bytes is None or artifact.sha256 is None:
        failures.add("evidence-identity-not-declared")
        return observed
    if observed.size_bytes != artifact.size_bytes:
        failures.add("evidence-size-mismatch")
    if observed.sha256 != artifact.sha256:
        failures.add("evidence-digest-mismatch")
    return observed


def verify_evidence_package(
    run_root: Path,
    *,
    verification_id: str,
    verified_at_utc: datetime,
) -> EvidenceVerificationReport:
    """Verify fixed control artifacts plus every declared input/evidence file.

    The verifier does not modify the package and shares no trusted state with its
    collectors.  Content failures produce a terminal rejected report; an unsafe
    invocation root raises before any report can be claimed.
    """

    root = Path(run_root)
    if not root.is_absolute():
        raise EvidencePackageVerificationError("run_root must be absolute")
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise EvidencePackageVerificationError("run_root is unavailable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise EvidencePackageVerificationError(
            "run_root must be a real directory, not a symlink"
        )

    control_paths: dict[str, Path] = {}
    control_artifacts: list[VerifiedFile] = []
    for logical_id, relative_path in _CONTROL_FILES:
        path = _safe_regular(root, relative_path)
        if path is None:
            raise EvidencePackageVerificationError(
                f"required control artifact is not a regular file: {relative_path}"
            )
        control_paths[logical_id] = path
        control_artifacts.append(_observed_file(logical_id, relative_path, path))

    try:
        plan = read_run_plan(control_paths["run-plan"])
        evidence = read_evidence_manifest(control_paths["evidence-manifest"])
        outcome = read_run_outcome(control_paths["run-outcome"])
        compatibility = read_compatibility_manifest(
            control_paths["compatibility-manifest"]
        )
    except (OSError, TypeError, ValueError) as exc:
        raise EvidencePackageVerificationError(
            "a required control artifact cannot be decoded"
        ) from exc

    failures: set[str] = set()
    try:
        validate_run_artifact_set(plan, evidence, outcome)
    except RunArtifactValidationError:
        failures.add("run-artifact-set-invalid")
    if compatibility.run_id != plan.run_id:
        failures.add("compatibility-run-id-mismatch")
    manifest_digest = next(
        item.sha256
        for item in control_artifacts
        if item.logical_id == "evidence-manifest"
    )
    if manifest_digest != outcome.evidence_manifest_sha256:
        failures.add("evidence-manifest-digest-mismatch")

    verified_inputs: list[VerifiedFile] = []
    for frozen_input in plan.inputs:
        path = _safe_regular(root, frozen_input.relative_path)
        if path is None:
            failures.add("input-not-regular")
            continue
        observed = _observed_file(
            frozen_input.logical_name,
            frozen_input.relative_path,
            path,
        )
        verified_inputs.append(observed)
        if observed.sha256 != frozen_input.sha256:
            failures.add("input-digest-mismatch")

    verified_evidence: list[VerifiedFile] = []
    for artifact in evidence.artifacts:
        observed = _verify_declared_artifact(root, artifact, failures)
        if observed is not None:
            verified_evidence.append(observed)
    if outcome.result_validation_report is not None:
        observed = _verify_declared_artifact(
            root,
            outcome.result_validation_report,
            failures,
        )
        if observed is not None:
            verified_evidence.append(observed)

    return EvidenceVerificationReport(
        verification_id=verification_id,
        run_id=plan.run_id,
        verified_at_utc=verified_at_utc,
        disposition=(
            VerificationDisposition.REJECTED
            if failures
            else VerificationDisposition.VERIFIED
        ),
        failure_codes=tuple(failures),
        compatibility_epoch_id=compatibility.compatibility_epoch_id,
        control_artifacts=tuple(control_artifacts),
        verified_inputs=tuple(verified_inputs),
        verified_evidence=tuple(verified_evidence),
    )
