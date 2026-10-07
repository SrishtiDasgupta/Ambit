"""Immutable success evidence for one verified explicit Slurm step."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from ..pilot_harness_job_verification_linux import (
    PilotHarnessJobLinuxObservationError,
    _cgroup_path,
    _start_ticks,
    _uids,
)
from ..pilot_harness_step_verification import (
    PilotHarnessStepDisposition,
    PilotHarnessStepProcessObservation,
    PilotHarnessStepSchedulerObservation,
    PilotHarnessStepVerificationResult,
    evaluate_pilot_harness_step,
)
from ..pilot_harness_step_verification_linux import (
    PilotHarnessLinuxStepVerificationCapture,
    PilotHarnessStepLinuxObservationError,
    _scheduler_observation,
)
from ..pilot_parent_identity_linux import (
    PilotParentIdentityCapture,
    PilotParentIdentityLinuxError,
    PilotParentProcessObservation,
    validate_parent_identity_capture,
)
from ..schemas.pilot_barrier import PilotBarrierRecord
from .json_pilot_barrier import (
    PilotBarrierDecodeError,
    decode_pilot_barrier_record,
    encode_pilot_barrier_record,
)


SCHEMA_V01 = "ambit.pilot-harness-step-verification/v0.1"
MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-step-verification-manifest/v0.1"
SCHEMA_V02 = "ambit.pilot-harness-step-verification/v0.2"
MANIFEST_SCHEMA_V02 = "ambit.pilot-harness-step-verification-manifest/v0.2"
_DIRECTORY = "step-verification"
_JOB_READY = "job-ready.json"
_STEP_READY = "step-ready.json"
_STDOUT = "scontrol.stdout.json"
_STDERR = "scontrol.stderr"
_STATUS = "process-status.txt"
_STAT_BEFORE = "process-stat-before.txt"
_CGROUP = "process-cgroup.txt"
_STAT_AFTER = "process-stat-after.txt"
_PARENT_STATUS = "parent-status.txt"
_PARENT_STAT_BEFORE = "parent-stat-before.txt"
_PARENT_CGROUP = "parent-cgroup.txt"
_PARENT_EXECUTABLE = "parent-executable-target.bin"
_PARENT_STAT_AFTER = "parent-stat-after.txt"
_VERIFICATION = "step-verification.json"
_MANIFEST = "step-verification-manifest.json"
_SOURCE_NAMES = (
    _JOB_READY,
    _STEP_READY,
    _STDOUT,
    _STDERR,
    _STATUS,
    _STAT_BEFORE,
    _CGROUP,
    _STAT_AFTER,
    _PARENT_STATUS,
    _PARENT_STAT_BEFORE,
    _PARENT_CGROUP,
    _PARENT_EXECUTABLE,
    _PARENT_STAT_AFTER,
    _VERIFICATION,
)
_ALL_NAMES = (*_SOURCE_NAMES, _MANIFEST)
_MAX_FILE = 16_777_216


class PilotHarnessStepVerificationEvidenceStoreError(RuntimeError):
    """Raised when verified-step evidence is unsafe or inconsistent."""


class PilotHarnessStepVerificationEvidenceAlreadyExistsError(
    PilotHarnessStepVerificationEvidenceStoreError
):
    """Raised when immutable step evidence would be replaced."""


@dataclass(frozen=True)
class PilotHarnessStepVerificationEvidenceFiles:
    directory: Path
    job_ready: Path
    step_ready: Path
    command_stdout: Path
    command_stderr: Path
    process_status: Path
    process_stat_before: Path
    process_cgroup: Path
    process_stat_after: Path
    parent_status: Path
    parent_stat_before: Path
    parent_cgroup: Path
    parent_executable_target: Path
    parent_stat_after: Path
    verification: Path
    manifest: Path

    @property
    def evidence_files(self) -> tuple[Path, ...]:
        return tuple(self.directory / name for name in _ALL_NAMES)


@dataclass(frozen=True)
class VerifiedPilotHarnessStepVerificationEvidence:
    capture: PilotHarnessLinuxStepVerificationCapture
    manifest_sha256: str


def _files(root: Path) -> PilotHarnessStepVerificationEvidenceFiles:
    directory = root / _DIRECTORY
    return PilotHarnessStepVerificationEvidenceFiles(
        directory,
        directory / _JOB_READY,
        directory / _STEP_READY,
        directory / _STDOUT,
        directory / _STDERR,
        directory / _STATUS,
        directory / _STAT_BEFORE,
        directory / _CGROUP,
        directory / _STAT_AFTER,
        directory / _PARENT_STATUS,
        directory / _PARENT_STAT_BEFORE,
        directory / _PARENT_CGROUP,
        directory / _PARENT_EXECUTABLE,
        directory / _PARENT_STAT_AFTER,
        directory / _VERIFICATION,
        directory / _MANIFEST,
    )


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


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"{name} contains missing or unknown fields"
        )
    return value


def _safe_directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"evidence directory is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"evidence directory is unsafe: {path}"
        )


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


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
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"cannot publish step-verification evidence: {path}"
        ) from exc


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"step-verification evidence is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size > _MAX_FILE
        or (before.st_size == 0 and not allow_empty)
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"step-verification evidence is unsafe: {path}"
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
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"step-verification evidence changed while reading: {path}"
        )
    return payload


def _scontrol_path(plan: PilotHarnessDeploymentPlan) -> Path:
    matches = [
        binding.path
        for binding in plan.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    ]
    if len(matches) != 1:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "deployment plan lacks exactly one scontrol binding"
        )
    return matches[0]


def _verification_bytes(
    plan: PilotHarnessDeploymentPlan,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> bytes:
    process = capture.process
    parent_capture = capture.parent_identity
    assert process is not None
    assert parent_capture is not None
    parent = parent_capture.observation
    return _canonical(
        {
            "command_argv": list(capture.command_argv),
            "local_boot_id": capture.local_boot_id,
            "local_node_name": capture.local_node_name,
            "nonce": plan.nonce,
            "process": {
                "cgroup_id": process.cgroup_id,
                "cgroup_path": process.cgroup_path,
                "pid": process.pid,
                "process_start_ticks": process.process_start_ticks,
                "user_ids": list(process.user_ids),
            },
            "parent_process": {
                "child_pid": parent.child_pid,
                "child_start_ticks": parent.child_start_ticks,
                "parent_cgroup_id": parent.parent_cgroup_id,
                "parent_cgroup_path": parent.parent_cgroup_path,
                "parent_executable_target_hex": parent.parent_executable_target.hex(),
                "parent_parent_pid": parent.parent_parent_pid,
                "parent_pid": parent.parent_pid,
                "parent_start_ticks": parent.parent_start_ticks,
                "parent_user_ids": list(parent.parent_user_ids),
            },
            "result": {
                "disposition": capture.result.disposition.value,
                "failures": [item.value for item in capture.result.failures],
                "job_id": capture.result.job_id,
                "step_id": capture.result.step_id,
                "verified_job_uid": capture.result.verified_job_uid,
            },
            "run_id": plan.run_id,
            "scheduler": {
                "cluster_name": capture.scheduler.cluster_name,
                "job_id": capture.scheduler.job_id,
                "native_states": list(capture.scheduler.native_states),
                "node_names": list(capture.scheduler.node_names),
                "step_id": capture.scheduler.step_id,
            },
            "schema_version": SCHEMA_V02,
        }
    )


def _validate_capture(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> None:
    process_raw = (
        capture.process_status,
        capture.process_stat_before,
        capture.process_cgroup,
        capture.process_stat_after,
    )
    step_id = step_ready.subject.step_id
    expected_argv = (
        str(_scontrol_path(plan)),
        "--json",
        "show",
        "step",
        step_id,
    )
    if (
        step_id is None
        or capture.command_argv != expected_argv
        or capture.process is None
        or capture.parent_identity is None
        or any(value is None for value in process_raw)
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "capture lacks the complete verified-step evidence boundary"
        )
    try:
        scheduler = _scheduler_observation(capture.command_stdout)
        process = PilotHarnessStepProcessObservation(
            pid=step_ready.subject.pid,
            user_ids=_uids(capture.process_status),  # type: ignore[arg-type]
            process_start_ticks=_start_ticks(capture.process_stat_before),  # type: ignore[arg-type]
            cgroup_path=_cgroup_path(capture.process_cgroup),  # type: ignore[arg-type]
            cgroup_id=capture.process.cgroup_id,
        )
        final_start = _start_ticks(capture.process_stat_after)  # type: ignore[arg-type]
        validate_parent_identity_capture(
            capture.parent_identity,
            child_pid=step_ready.subject.pid,
            child_stat=capture.process_stat_before,  # type: ignore[arg-type]
            child_cgroup_path=process.cgroup_path,
            job_id=step_ready.subject.job_id,
        )
    except (
        PilotHarnessStepLinuxObservationError,
        PilotHarnessJobLinuxObservationError,
        PilotParentIdentityLinuxError,
        ValueError,
    ) as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "raw step-verification evidence is invalid"
        ) from exc
    result = evaluate_pilot_harness_step(
        job_ready=job_ready,
        step_ready=step_ready,
        scheduler=scheduler,
        process=process,
        expected_cluster_name=plan.cluster_name,
        verified_job_uid=plan.expected_submitter_uid,
        local_node_name=capture.local_node_name,
        local_boot_id=capture.local_boot_id,
    )
    if (
        scheduler != capture.scheduler
        or process != capture.process
        or final_start != process.process_start_ticks
        or result != capture.result
        or result.disposition is not PilotHarnessStepDisposition.STEP_VERIFIED
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "capture is not an internally consistent verified step"
        )


def _payloads(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> dict[str, bytes]:
    assert capture.process_status is not None
    assert capture.process_stat_before is not None
    assert capture.process_cgroup is not None
    assert capture.process_stat_after is not None
    assert capture.parent_identity is not None
    return {
        _JOB_READY: encode_pilot_barrier_record(job_ready),
        _STEP_READY: encode_pilot_barrier_record(step_ready),
        _STDOUT: capture.command_stdout,
        _STDERR: capture.command_stderr,
        _STATUS: capture.process_status,
        _STAT_BEFORE: capture.process_stat_before,
        _CGROUP: capture.process_cgroup,
        _STAT_AFTER: capture.process_stat_after,
        _PARENT_STATUS: capture.parent_identity.parent_status,
        _PARENT_STAT_BEFORE: capture.parent_identity.parent_stat_before,
        _PARENT_CGROUP: capture.parent_identity.parent_cgroup,
        _PARENT_EXECUTABLE: capture.parent_identity.parent_executable_target,
        _PARENT_STAT_AFTER: capture.parent_identity.parent_stat_after,
        _VERIFICATION: _verification_bytes(plan, capture),
    }


def _manifest(
    plan: PilotHarnessDeploymentPlan,
    capture: PilotHarnessLinuxStepVerificationCapture,
    payloads: Mapping[str, bytes],
) -> bytes:
    return _canonical(
        {
            "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
            "disposition": capture.result.disposition.value,
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                    "size_bytes": len(payloads[name]),
                }
                for name in _SOURCE_NAMES
            ],
            "local_node_name": capture.local_node_name,
            "nonce": plan.nonce,
            "run_id": plan.run_id,
            "schema_version": MANIFEST_SCHEMA_V02,
        }
    )


def materialize_pilot_harness_step_verification_evidence(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> PilotHarnessStepVerificationEvidenceFiles:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(job_ready, PilotBarrierRecord):
        raise TypeError("job_ready must be a PilotBarrierRecord")
    if not isinstance(step_ready, PilotBarrierRecord):
        raise TypeError("step_ready must be a PilotBarrierRecord")
    if not isinstance(capture, PilotHarnessLinuxStepVerificationCapture):
        raise TypeError("capture must be a PilotHarnessLinuxStepVerificationCapture")
    _validate_capture(plan, job_ready, step_ready, capture)
    _safe_directory(plan.evidence_root)
    files = _files(plan.evidence_root)
    if files.directory.exists() or files.directory.is_symlink():
        raise PilotHarnessStepVerificationEvidenceAlreadyExistsError(
            f"step-verification directory already exists: {files.directory}"
        )
    try:
        files.directory.mkdir(mode=0o700)
        os.chmod(files.directory, 0o700)
        _sync(plan.evidence_root)
    except OSError as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            f"cannot create step-verification directory: {files.directory}"
        ) from exc
    payloads = _payloads(plan, job_ready, step_ready, capture)
    for name in _SOURCE_NAMES:
        _publish(files.directory / name, payloads[name])
    _publish(files.manifest, _manifest(plan, capture, payloads))
    return files


def _decode_verification(payload: bytes) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification record is invalid"
        ) from exc
    record = _exact(
        value,
        {
            "command_argv",
            "local_boot_id",
            "local_node_name",
            "nonce",
            "process",
            "parent_process",
            "result",
            "run_id",
            "scheduler",
            "schema_version",
        },
        "step-verification record",
    )
    if _canonical(value) != payload or record["schema_version"] != SCHEMA_V02:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification record is not canonical or supported"
        )
    return record


def verify_pilot_harness_step_verification_evidence(
    plan: PilotHarnessDeploymentPlan,
    expected_job_ready: PilotBarrierRecord,
    expected_step_ready: PilotBarrierRecord,
) -> VerifiedPilotHarnessStepVerificationEvidence:
    _safe_directory(plan.evidence_root)
    files = _files(plan.evidence_root)
    _safe_directory(files.directory)
    observed_names = [path.name for path in files.directory.iterdir()]
    if set(observed_names) != set(_ALL_NAMES):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification directory has missing or unknown entries"
        )
    payloads = {
        name: _read(files.directory / name, allow_empty=name == _STDERR)
        for name in _ALL_NAMES
    }
    try:
        manifest_value = json.loads(payloads[_MANIFEST])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification manifest is invalid"
        ) from exc
    manifest = _exact(
        manifest_value,
        {
            "deployment_plan_sha256",
            "disposition",
            "files",
            "local_node_name",
            "nonce",
            "run_id",
            "schema_version",
        },
        "step-verification manifest",
    )
    if (
        _canonical(manifest_value) != payloads[_MANIFEST]
        or manifest["schema_version"] != MANIFEST_SCHEMA_V02
        or manifest["deployment_plan_sha256"]
        != pilot_harness_deployment_plan_sha256(plan)
        or manifest["run_id"] != plan.run_id
        or manifest["nonce"] != plan.nonce
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification manifest does not match the deployment plan"
        )
    entries = manifest["files"]
    if not isinstance(entries, list) or len(entries) != len(_SOURCE_NAMES):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification manifest file list is invalid"
        )
    for entry, name in zip(entries, _SOURCE_NAMES):
        item = _exact(entry, {"name", "sha256", "size_bytes"}, "manifest file")
        if (
            item["name"] != name
            or item["size_bytes"] != len(payloads[name])
            or item["sha256"] != hashlib.sha256(payloads[name]).hexdigest()
        ):
            raise PilotHarnessStepVerificationEvidenceStoreError(
                f"manifest binding failed for {name}"
            )
    try:
        job_ready = decode_pilot_barrier_record(payloads[_JOB_READY])
        step_ready = decode_pilot_barrier_record(payloads[_STEP_READY])
    except PilotBarrierDecodeError as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "stored ready record is invalid"
        ) from exc
    if job_ready != expected_job_ready or step_ready != expected_step_ready:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "stored ready records do not match the expected records"
        )
    record = _decode_verification(payloads[_VERIFICATION])
    try:
        process_data = _exact(
            record["process"],
            {"cgroup_id", "cgroup_path", "pid", "process_start_ticks", "user_ids"},
            "process",
        )
        scheduler_data = _exact(
            record["scheduler"],
            {"cluster_name", "job_id", "native_states", "node_names", "step_id"},
            "scheduler",
        )
        process = PilotHarnessStepProcessObservation(
            process_data["pid"],
            tuple(process_data["user_ids"]),
            process_data["process_start_ticks"],
            process_data["cgroup_path"],
            process_data["cgroup_id"],
        )
        parent_data = _exact(
            record["parent_process"],
            {
                "child_pid", "child_start_ticks", "parent_cgroup_id",
                "parent_cgroup_path", "parent_executable_target_hex",
                "parent_parent_pid", "parent_pid", "parent_start_ticks",
                "parent_user_ids",
            },
            "parent process",
        )
        parent = PilotParentProcessObservation(
            parent_data["child_pid"],
            parent_data["child_start_ticks"],
            parent_data["parent_pid"],
            parent_data["parent_parent_pid"],
            parent_data["parent_start_ticks"],
            tuple(parent_data["parent_user_ids"]),
            parent_data["parent_cgroup_path"],
            parent_data["parent_cgroup_id"],
            bytes.fromhex(parent_data["parent_executable_target_hex"]),
        )
        parent_capture = PilotParentIdentityCapture(
            parent,
            payloads[_PARENT_STATUS],
            payloads[_PARENT_STAT_BEFORE],
            payloads[_PARENT_CGROUP],
            payloads[_PARENT_EXECUTABLE],
            payloads[_PARENT_STAT_AFTER],
        )
        scheduler = PilotHarnessStepSchedulerObservation(
            scheduler_data["cluster_name"],
            scheduler_data["job_id"],
            scheduler_data["step_id"],
            tuple(scheduler_data["node_names"]),
            tuple(scheduler_data["native_states"]),
        )
        result_data = _exact(
            record["result"],
            {"disposition", "failures", "job_id", "step_id", "verified_job_uid"},
            "result",
        )
        result = PilotHarnessStepVerificationResult(
            PilotHarnessStepDisposition(result_data["disposition"]),
            (),
            result_data["job_id"],
            result_data["step_id"],
            result_data["verified_job_uid"],
        )
        capture = PilotHarnessLinuxStepVerificationCapture(
            record["local_node_name"],
            record["local_boot_id"],
            tuple(record["command_argv"]),
            payloads[_STDOUT],
            payloads[_STDERR],
            scheduler,
            process,
            payloads[_STATUS],
            payloads[_STAT_BEFORE],
            payloads[_CGROUP],
            payloads[_STAT_AFTER],
            result,
            parent_capture,
        )
    except (TypeError, ValueError) as exc:
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification typed record is invalid"
        ) from exc
    if (
        record["run_id"] != plan.run_id
        or record["nonce"] != plan.nonce
        or result_data["failures"] != []
        or manifest["disposition"] != result.disposition.value
        or manifest["local_node_name"] != capture.local_node_name
    ):
        raise PilotHarnessStepVerificationEvidenceStoreError(
            "step-verification summaries disagree"
        )
    _validate_capture(plan, expected_job_ready, expected_step_ready, capture)
    return VerifiedPilotHarnessStepVerificationEvidence(
        capture,
        hashlib.sha256(payloads[_MANIFEST]).hexdigest(),
    )
