"""Portable semantic verification of harvested pilot workload completion."""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .pilot_harness_outcome import PilotHarnessOutcome
from .storage.json_pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlanDecodeError,
    decode_pilot_harness_deployment_plan,
)
from .storage.pilot_harness_workload_completion_evidence_store import (
    PilotHarnessWorkloadCompletionEvidenceStoreError,
    VerifiedPilotHarnessWorkloadCompletionEvidence,
    verify_pilot_harness_workload_completion_evidence_at,
)


_MAX_FILE = 16_777_216
_DIRECTORIES = (
    "",
    "raw",
    "raw/final-accounting",
    "normalized",
    "normalized/final-accounting-normalized",
)
_FILES = (
    "step-ready.json",
    "workload-release.json",
    "workload-released-transition.json",
    "task-input.csv",
    "task-output.json",
    "task-validation.json",
    "completion-result.json",
    "raw/final-accounting/snapshot.json",
    "raw/final-accounting/stdout.json",
    "raw/final-accounting/stderr.txt",
    "normalized/final-accounting-normalized/observation.json",
    "normalized/final-accounting-normalized/normalization-report.json",
    "manifest.json",
)


class PilotPortableWorkloadCompletionError(ValueError):
    """Raised when transported completion evidence cannot reproduce its claim."""


@dataclass(frozen=True)
class VerifiedPilotPortableWorkloadCompletion:
    """Original plan and independently reproduced completion evidence."""

    deployment_plan: PilotHarnessDeploymentPlan
    completion: VerifiedPilotHarnessWorkloadCompletionEvidence


def _stable_read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe file")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(_MAX_FILE + 1)
            after = os.fstat(stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or len(payload) != before.st_size
        ):
            raise OSError("file changed")
        return payload
    except OSError as exc:
        raise PilotPortableWorkloadCompletionError(
            f"harvested completion evidence contains an unsafe file: {path}"
        ) from exc


def _require_exact_topology(source: Path) -> None:
    expected_directories = set(_DIRECTORIES)
    expected_files = set(_FILES)
    observed_directories: set[str] = set()
    observed_files: set[str] = set()
    try:
        metadata = source.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError("unsafe root")
        for current, directories, filenames in os.walk(source, followlinks=False):
            current_path = Path(current)
            relative_directory = current_path.relative_to(source).as_posix()
            if relative_directory == ".":
                relative_directory = ""
            current_metadata = current_path.lstat()
            if stat.S_ISLNK(current_metadata.st_mode) or not stat.S_ISDIR(
                current_metadata.st_mode
            ):
                raise OSError("unsafe directory")
            observed_directories.add(relative_directory)
            for name in directories:
                child = current_path / name
                child_metadata = child.lstat()
                if stat.S_ISLNK(child_metadata.st_mode) or not stat.S_ISDIR(
                    child_metadata.st_mode
                ):
                    raise OSError("unsafe directory")
            for name in filenames:
                child = current_path / name
                child_metadata = child.lstat()
                if stat.S_ISLNK(child_metadata.st_mode) or not stat.S_ISREG(
                    child_metadata.st_mode
                ):
                    raise OSError("unsafe file")
                observed_files.add(child.relative_to(source).as_posix())
    except (OSError, ValueError) as exc:
        raise PilotPortableWorkloadCompletionError(
            "harvested completion evidence topology is unsafe"
        ) from exc
    if observed_directories != expected_directories or observed_files != expected_files:
        raise PilotPortableWorkloadCompletionError(
            "harvested completion evidence topology is not exact"
        )


def _private_snapshot(source: Path, destination: Path) -> None:
    _require_exact_topology(source)
    for relative in _DIRECTORIES:
        target = destination if not relative else destination / relative
        target.mkdir(mode=0o700, parents=True, exist_ok=not relative)
        os.chmod(target, 0o700)
    copied: dict[str, tuple[int, str]] = {}
    for relative in _FILES:
        payload = _stable_read(
            source / relative,
            allow_empty=relative.endswith("stderr.txt"),
        )
        copied[relative] = (len(payload), hashlib.sha256(payload).hexdigest())
        target = destination / relative
        descriptor = os.open(
            target,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o400,
        )
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), 0o400)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    _require_exact_topology(source)
    for relative, expected in copied.items():
        payload = _stable_read(
            source / relative,
            allow_empty=relative.endswith("stderr.txt"),
        )
        observed = (len(payload), hashlib.sha256(payload).hexdigest())
        if observed != expected:
            raise PilotPortableWorkloadCompletionError(
                "harvested completion evidence changed during snapshot"
            )


def verify_pilot_portable_workload_completion(
    pilot_evidence_root: Path,
    outcome: PilotHarnessOutcome,
) -> VerifiedPilotPortableWorkloadCompletion:
    """Reproduce completion semantics from a private snapshot of harvested bytes."""

    if not isinstance(outcome, PilotHarnessOutcome):
        raise TypeError("outcome must be a PilotHarnessOutcome")
    root = Path(pilot_evidence_root)
    plan_payload = _stable_read(root / "preflight/deployment-plan.json")
    try:
        plan = decode_pilot_harness_deployment_plan(plan_payload)
    except PilotHarnessDeploymentPlanDecodeError as exc:
        raise PilotPortableWorkloadCompletionError(
            "harvested deployment plan is invalid"
        ) from exc
    plan_sha256 = hashlib.sha256(plan_payload).hexdigest()
    if (
        plan_sha256 != outcome.deployment_plan_sha256
        or plan.run_id != outcome.run_id
        or plan.nonce != outcome.nonce
    ):
        raise PilotPortableWorkloadCompletionError(
            "harvested deployment plan is not bound to the pilot outcome"
        )
    source = root / "workload-completion"
    try:
        with tempfile.TemporaryDirectory(prefix="ambit-portable-completion-") as temporary:
            snapshot = Path(temporary) / "workload-completion"
            _private_snapshot(source, snapshot)
            verified = verify_pilot_harness_workload_completion_evidence_at(
                plan,
                snapshot,
                expected_deployment_plan_sha256=plan_sha256,
            )
    except PilotHarnessWorkloadCompletionEvidenceStoreError as exc:
        raise PilotPortableWorkloadCompletionError(
            "harvested completion semantics did not reproduce"
        ) from exc
    if verified.manifest_sha256 != outcome.workload_completion_sha256:
        raise PilotPortableWorkloadCompletionError(
            "completion manifest is not bound to the pilot outcome"
        )
    return VerifiedPilotPortableWorkloadCompletion(plan, verified)
