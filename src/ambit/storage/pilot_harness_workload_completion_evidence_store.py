"""Manifest-last evidence for one verified deterministic workload completion."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..pilot_csv_summary import validate_pilot_csv_summary
from ..pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from ..pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionResult,
    evaluate_pilot_harness_workload_completion,
)
from ..pilot_harness_workload_completion_linux import (
    PilotHarnessLinuxWorkloadCompletionCapture,
)
from ..schemas.slurm_normalized_snapshot import SlurmNormalizedSnapshot
from ..slurm_snapshot_normalizer import normalize_slurm_snapshot
from .json_pilot_barrier import (
    decode_pilot_barrier_record,
    encode_pilot_barrier_record,
)
from .json_pilot_harness import (
    decode_pilot_harness_transition,
    encode_pilot_harness_transition,
)
from .json_slurm_normalization import read_slurm_normalized_snapshot


SCHEMA_V01 = "ambit.pilot-harness-workload-completion-manifest/v0.1"
_DIRECTORY = "workload-completion"
_MANIFEST = "manifest.json"
_STEP_READY = "step-ready.json"
_WORKLOAD_RELEASE = "workload-release.json"
_RELEASED_TRANSITION = "workload-released-transition.json"
_TASK_INPUT = "task-input.csv"
_TASK_OUTPUT = "task-output.json"
_TASK_VALIDATION = "task-validation.json"
_COMPLETION_RESULT = "completion-result.json"
_ROOT_FILES = (
    _STEP_READY,
    _WORKLOAD_RELEASE,
    _RELEASED_TRANSITION,
    _TASK_INPUT,
    _TASK_OUTPUT,
    _TASK_VALIDATION,
    _COMPLETION_RESULT,
)
_NESTED_FILES = (
    "raw/final-accounting/snapshot.json",
    "raw/final-accounting/stdout.json",
    "raw/final-accounting/stderr.txt",
    "normalized/final-accounting-normalized/observation.json",
    "normalized/final-accounting-normalized/normalization-report.json",
)
_EVIDENCE_FILES = (*_ROOT_FILES, *_NESTED_FILES)
_MAX_FILE = 16_777_216


class PilotHarnessWorkloadCompletionEvidenceStoreError(RuntimeError):
    """Raised when completion evidence is unsafe or inconsistent."""


@dataclass(frozen=True)
class VerifiedPilotHarnessWorkloadCompletionEvidence:
    accounting: SlurmNormalizedSnapshot
    result: PilotHarnessWorkloadCompletionResult
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    descriptor = os.open(
        partial,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(partial, path)
        partial.unlink()
        _sync(path.parent)
    except BaseException as exc:
        partial.unlink(missing_ok=True)
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"cannot publish completion evidence: {path}"
        ) from exc


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _safe_directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"completion evidence directory is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"completion evidence directory is unsafe: {path}"
        )


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"completion evidence is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size > _MAX_FILE
        or (before.st_size == 0 and not allow_empty)
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"completion evidence is unsafe: {path}"
        )
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as handle:
        payload = handle.read(_MAX_FILE + 1)
        after = os.fstat(handle.fileno())
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"completion evidence changed while reading: {path}"
        )
    return payload


def _task_validation_data(value) -> dict[str, object]:
    return {
        "disposition": value.disposition.value,
        "failures": list(value.failures),
        "input_exact": value.input_exact,
        "observed_input_sha256": value.observed_input_sha256,
        "observed_output_sha256": value.observed_output_sha256,
        "output_exact": value.output_exact,
        "schema_valid": value.schema_valid,
        "values_valid": value.values_valid,
    }


def _completion_data(value: PilotHarnessWorkloadCompletionResult) -> dict[str, object]:
    return {
        "accounting_stdout_sha256": value.accounting_stdout_sha256,
        "disposition": value.disposition.value,
        "failures": [item.value for item in value.failures],
        "job_id": value.job_id,
        "step_id": value.step_id,
        "task_output_sha256": value.task_output_sha256,
    }


def _stable_source(path: Path) -> bytes:
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("not regular")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(_MAX_FILE + 1)
            after = os.fstat(handle.fileno())
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"task evidence is unsafe: {path}"
        ) from exc
    if (
        len(payload) > _MAX_FILE
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            f"task evidence changed while reading: {path}"
        )
    return payload


def _chmod_sources(directory: Path) -> None:
    for relative in _NESTED_FILES:
        path = directory / relative
        try:
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                raise OSError("not regular")
            os.chmod(path, 0o400)
        except OSError as exc:
            raise PilotHarnessWorkloadCompletionEvidenceStoreError(
                f"captured completion source is unsafe: {path}"
            ) from exc


def _prepare_canonical_sources(
    directory: Path,
    capture: PilotHarnessLinuxWorkloadCompletionCapture,
) -> None:
    canonical_raw = directory / "raw/final-accounting"
    canonical_normalized = directory / "normalized/final-accounting-normalized"
    if (
        capture.raw_snapshot_directory == canonical_raw
        and capture.normalization_directory == canonical_normalized
    ):
        for path in (
            directory,
            directory / "raw",
            canonical_raw,
            directory / "normalized",
            canonical_normalized,
        ):
            _safe_directory(path)
        _chmod_sources(directory)
        return

    if directory.exists() or directory.is_symlink():
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "canonical completion evidence already exists"
        )
    try:
        for path in (
            directory,
            directory / "raw",
            canonical_raw,
            directory / "normalized",
            canonical_normalized,
        ):
            path.mkdir(mode=0o700)
            os.chmod(path, 0o700)
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "cannot create canonical completion evidence directories"
        ) from exc
    source_files = {
        canonical_raw / "snapshot.json": capture.raw_snapshot_directory
        / "snapshot.json",
        canonical_raw / "stdout.json": capture.raw_snapshot_directory
        / "stdout.json",
        canonical_raw / "stderr.txt": capture.raw_snapshot_directory
        / "stderr.txt",
        canonical_normalized
        / "observation.json": capture.normalization_directory / "observation.json",
        canonical_normalized
        / "normalization-report.json": capture.normalization_directory
        / "normalization-report.json",
    }
    try:
        for target, source in source_files.items():
            _publish(target, _stable_source(source))
    except Exception:
        raise
    for path in (
        directory,
        directory / "raw",
        canonical_raw,
        directory / "normalized",
        canonical_normalized,
    ):
        _safe_directory(path)


def _manifest_bytes(
    plan: PilotHarnessDeploymentPlan,
    directory: Path,
) -> bytes:
    entries = []
    for relative in _EVIDENCE_FILES:
        payload = _read(
            directory / relative,
            allow_empty=relative.endswith("stderr.txt"),
        )
        entries.append(
            {
                "name": relative,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
        )
    return _canonical(
        {
            "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
            "files": entries,
            "nonce": plan.nonce,
            "run_id": plan.run_id,
            "schema_version": SCHEMA_V01,
        }
    )


def materialize_pilot_harness_workload_completion_evidence(
    plan: PilotHarnessDeploymentPlan,
    step_ready,
    workload_release,
    released,
    capture: PilotHarnessLinuxWorkloadCompletionCapture,
    *,
    input_path: Path,
    output_path: Path,
) -> str:
    """Seal verified raw, normalized, and task evidence with a final manifest."""

    if capture.result.disposition is not PilotHarnessWorkloadCompletionDisposition.VERIFIED:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "rejected completion cannot be sealed as verified evidence"
        )
    directory = plan.evidence_root / _DIRECTORY
    if (directory / _MANIFEST).exists() or (directory / _MANIFEST).is_symlink():
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion evidence is already sealed"
        )
    input_bytes = _stable_source(input_path)
    output_bytes = _stable_source(output_path)
    observed_validation = validate_pilot_csv_summary(input_path, output_path)
    observed_result = evaluate_pilot_harness_workload_completion(
        plan,
        step_ready,
        workload_release,
        released,
        capture.accounting,
        observed_validation,
    )
    normalized_again = normalize_slurm_snapshot(
        capture.raw_snapshot_directory,
        normalized_at_utc=capture.accounting.normalized_at_utc,
    )
    if (
        observed_validation != capture.task_validation
        or observed_result != capture.result
        or normalized_again != capture.accounting
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion capture is internally inconsistent"
        )
    _prepare_canonical_sources(directory, capture)
    payloads = {
        _STEP_READY: encode_pilot_barrier_record(step_ready),
        _WORKLOAD_RELEASE: encode_pilot_barrier_record(workload_release),
        _RELEASED_TRANSITION: encode_pilot_harness_transition(released),
        _TASK_INPUT: input_bytes,
        _TASK_OUTPUT: output_bytes,
        _TASK_VALIDATION: _canonical(_task_validation_data(observed_validation)),
        _COMPLETION_RESULT: _canonical(_completion_data(observed_result)),
    }
    for name in _ROOT_FILES:
        _publish(directory / name, payloads[name])
    manifest = _manifest_bytes(plan, directory)
    _publish(directory / _MANIFEST, manifest)
    return hashlib.sha256(manifest).hexdigest()


def _manifest_data(payload: bytes) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion manifest is not JSON"
        ) from exc
    fields = {"deployment_plan_sha256", "files", "nonce", "run_id", "schema_version"}
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion manifest has missing or unknown fields"
        )
    if _canonical(value) != payload:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion manifest is not canonical"
        )
    return value


def verify_pilot_harness_workload_completion_evidence(
    plan: PilotHarnessDeploymentPlan,
) -> VerifiedPilotHarnessWorkloadCompletionEvidence:
    return verify_pilot_harness_workload_completion_evidence_at(
        plan,
        plan.evidence_root / _DIRECTORY,
        expected_deployment_plan_sha256=pilot_harness_deployment_plan_sha256(plan),
    )


def verify_pilot_harness_workload_completion_evidence_at(
    plan: PilotHarnessDeploymentPlan,
    directory: Path,
    *,
    expected_deployment_plan_sha256: str,
) -> VerifiedPilotHarnessWorkloadCompletionEvidence:
    """Verify one private canonical completion directory at an explicit path.

    The explicit path supports verification of a private transported snapshot while
    retaining the digest of the original deployment plan. The ordinary live-store
    verifier delegates here with the plan's runtime evidence directory.
    """

    directory = Path(directory)
    for path in (
        directory,
        directory / "raw",
        directory / "raw/final-accounting",
        directory / "normalized",
        directory / "normalized/final-accounting-normalized",
    ):
        _safe_directory(path)
    manifest_payload = _read(directory / _MANIFEST)
    manifest = _manifest_data(manifest_payload)
    if (
        manifest["schema_version"] != SCHEMA_V01
        or manifest["run_id"] != plan.run_id
        or manifest["nonce"] != plan.nonce
        or manifest["deployment_plan_sha256"]
        != expected_deployment_plan_sha256
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion manifest is not bound to the deployment plan"
        )
    declared = manifest["files"]
    if not isinstance(declared, list) or len(declared) != len(_EVIDENCE_FILES):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion manifest file index is invalid"
        )
    try:
        actual = {
            path.relative_to(directory).as_posix()
            for path in directory.rglob("*")
            if path.is_file() or path.is_symlink()
        }
    except OSError as exc:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "cannot enumerate completion evidence"
        ) from exc
    if actual != {*_EVIDENCE_FILES, _MANIFEST}:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion evidence topology is not exact"
        )
    for relative, entry in zip(_EVIDENCE_FILES, declared):
        if (
            not isinstance(entry, Mapping)
            or set(entry) != {"name", "sha256", "size_bytes"}
            or entry["name"] != relative
        ):
            raise PilotHarnessWorkloadCompletionEvidenceStoreError(
                "completion manifest file entry is invalid"
            )
        payload = _read(
            directory / relative,
            allow_empty=relative.endswith("stderr.txt"),
        )
        if (
            entry["size_bytes"] != len(payload)
            or entry["sha256"] != hashlib.sha256(payload).hexdigest()
        ):
            raise PilotHarnessWorkloadCompletionEvidenceStoreError(
                f"completion evidence digest mismatch: {relative}"
            )

    step_ready = decode_pilot_barrier_record(_read(directory / _STEP_READY))
    workload_release = decode_pilot_barrier_record(
        _read(directory / _WORKLOAD_RELEASE)
    )
    released = decode_pilot_harness_transition(
        _read(directory / _RELEASED_TRANSITION)
    )
    accounting = read_slurm_normalized_snapshot(
        directory / "normalized/final-accounting-normalized/observation.json"
    )
    rebuilt = normalize_slurm_snapshot(
        directory / "raw/final-accounting",
        normalized_at_utc=accounting.normalized_at_utc,
    )
    if rebuilt != accounting:
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "normalized accounting does not reproduce from raw evidence"
        )
    validation = validate_pilot_csv_summary(
        directory / _TASK_INPUT,
        directory / _TASK_OUTPUT,
    )
    result = evaluate_pilot_harness_workload_completion(
        plan,
        step_ready,
        workload_release,
        released,
        accounting,
        validation,
    )
    if (
        result.disposition is not PilotHarnessWorkloadCompletionDisposition.VERIFIED
        or _read(directory / _TASK_VALIDATION)
        != _canonical(_task_validation_data(validation))
        or _read(directory / _COMPLETION_RESULT)
        != _canonical(_completion_data(result))
    ):
        raise PilotHarnessWorkloadCompletionEvidenceStoreError(
            "completion decision does not reproduce from sealed evidence"
        )
    return VerifiedPilotHarnessWorkloadCompletionEvidence(
        accounting,
        result,
        hashlib.sha256(manifest_payload).hexdigest(),
    )
