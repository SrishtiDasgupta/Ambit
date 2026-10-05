"""Immutable raw evidence for failed pilot job-observation attempts."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from ..pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from ..pilot_harness_job_verification_linux import (
    PilotHarnessJobObservationFailureAttempt,
    PilotHarnessJobObservationFailureCode,
)
from ..schemas.pilot_barrier import PilotBarrierRecord
from .json_pilot_barrier import decode_pilot_barrier_record, encode_pilot_barrier_record
from .pilot_harness_job_verification_evidence_store import (
    _canonical,
    _exact,
    _publish,
    _read,
    _safe_directory,
    _sync,
)


PILOT_HARNESS_JOB_FAILURE_SCHEMA_V01 = "ambit.pilot-harness-job-observation-failure/v0.1"
PILOT_HARNESS_JOB_FAILURE_MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-job-observation-failure-manifest/v0.1"
_DIRECTORY = "job-observation-failure"
_READY = "job-ready.json"
_STDOUT = "scontrol.stdout"
_STDERR = "scontrol.stderr"
_STATUS = "process-status.txt"
_BEFORE = "process-stat-before.txt"
_CGROUP = "process-cgroup.txt"
_AFTER = "process-stat-after.txt"
_FAILURE = "job-observation-failure.json"
_MANIFEST = "job-observation-failure-manifest.json"
_PROCESS_NAMES = (_STATUS, _BEFORE, _CGROUP, _AFTER)
_MAX = 16_777_216


class PilotHarnessJobFailureEvidenceStoreError(RuntimeError):
    pass


class PilotHarnessJobFailureEvidenceAlreadyExistsError(
    PilotHarnessJobFailureEvidenceStoreError
):
    pass


@dataclass(frozen=True)
class PilotHarnessJobFailureEvidenceFiles:
    directory: Path
    command_stderr: Path
    manifest: Path
    evidence_files: tuple[Path, ...]


@dataclass(frozen=True)
class VerifiedPilotHarnessJobFailureEvidence:
    attempt: PilotHarnessJobObservationFailureAttempt
    manifest_sha256: str


def _expected_command(plan: PilotHarnessDeploymentPlan, job_id: int) -> tuple[str, ...]:
    path = next(item.path for item in plan.artifacts if item.role is PilotHarnessArtifactRole.SCONTROL)
    return (str(path), "--json", "show", "job", str(job_id))


def _process_payloads(attempt: PilotHarnessJobObservationFailureAttempt) -> dict[str, bytes]:
    values = (
        attempt.process_status,
        attempt.process_stat_before,
        attempt.process_cgroup,
        attempt.process_stat_after,
    )
    return {name: value for name, value in zip(_PROCESS_NAMES, values) if value is not None}


def _failure_bytes(plan: PilotHarnessDeploymentPlan, ready: PilotBarrierRecord, attempt: PilotHarnessJobObservationFailureAttempt) -> bytes:
    return _canonical({
        "command_argv": list(attempt.command_argv),
        "command_exit_code": attempt.command_exit_code,
        "failure_code": attempt.failure_code.value,
        "local_boot_id": attempt.local_boot_id,
        "local_node_name": attempt.local_node_name,
        "nonce": ready.nonce,
        "process_files": list(_process_payloads(attempt)),
        "run_id": ready.run_id,
        "schema_version": PILOT_HARNESS_JOB_FAILURE_SCHEMA_V01,
    })


def _validate(plan: PilotHarnessDeploymentPlan, ready: PilotBarrierRecord, attempt: PilotHarnessJobObservationFailureAttempt) -> None:
    if ready.run_id != plan.run_id or ready.nonce != plan.nonce:
        raise PilotHarnessJobFailureEvidenceStoreError("job-ready does not match plan")
    if attempt.local_node_name not in plan.eligible_nodes or not attempt.local_boot_id:
        raise PilotHarnessJobFailureEvidenceStoreError("failure attempt host is invalid")
    if attempt.command_argv != _expected_command(plan, ready.subject.job_id):
        raise PilotHarnessJobFailureEvidenceStoreError("failure command is invalid")
    if attempt.failure_code is PilotHarnessJobObservationFailureCode.SCONTROL_EXIT_NONZERO:
        if attempt.command_exit_code is None or attempt.command_exit_code == 0:
            raise PilotHarnessJobFailureEvidenceStoreError("nonzero failure lacks exit status")
    elif attempt.failure_code is PilotHarnessJobObservationFailureCode.SCONTROL_PAYLOAD_INVALID:
        if attempt.command_exit_code != 0:
            raise PilotHarnessJobFailureEvidenceStoreError("payload failure has wrong exit status")
    elif attempt.failure_code is PilotHarnessJobObservationFailureCode.SCONTROL_EXECUTION_FAILED:
        if attempt.command_exit_code is not None:
            raise PilotHarnessJobFailureEvidenceStoreError("execution failure has exit status")
    if attempt.failure_code is PilotHarnessJobObservationFailureCode.PROCESS_CHANGED:
        if len(_process_payloads(attempt)) != 4:
            raise PilotHarnessJobFailureEvidenceStoreError("changed process lacks raw evidence")


def _manifest(plan: PilotHarnessDeploymentPlan, ready: PilotBarrierRecord, attempt: PilotHarnessJobObservationFailureAttempt, payloads: dict[str, bytes]) -> bytes:
    names = [_READY, _STDOUT, _STDERR, *_process_payloads(attempt), _FAILURE]
    return _canonical({
        "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
        "failure_code": attempt.failure_code.value,
        "files": [{"name": name, "sha256": hashlib.sha256(payloads[name]).hexdigest(), "size_bytes": len(payloads[name])} for name in names],
        "nonce": ready.nonce,
        "run_id": ready.run_id,
        "schema_version": PILOT_HARNESS_JOB_FAILURE_MANIFEST_SCHEMA_V01,
    })


def materialize_pilot_harness_job_failure_evidence(plan: PilotHarnessDeploymentPlan, ready: PilotBarrierRecord, attempt: PilotHarnessJobObservationFailureAttempt) -> PilotHarnessJobFailureEvidenceFiles:
    _validate(plan, ready, attempt)
    root = plan.evidence_root
    _safe_directory(root)
    directory = root / _DIRECTORY
    if os.path.lexists(directory):
        raise PilotHarnessJobFailureEvidenceAlreadyExistsError(f"failure evidence already exists: {directory}")
    directory.mkdir(mode=0o700)
    os.chmod(directory, 0o700)
    _sync(root)
    payloads = {
        _READY: encode_pilot_barrier_record(ready),
        _STDOUT: attempt.command_stdout,
        _STDERR: attempt.command_stderr,
        **_process_payloads(attempt),
        _FAILURE: _failure_bytes(plan, ready, attempt),
    }
    names = [_READY, _STDOUT, _STDERR, *_process_payloads(attempt), _FAILURE]
    for name in names:
        _publish(directory / name, payloads[name])
    manifest = directory / _MANIFEST
    _publish(manifest, _manifest(plan, ready, attempt, payloads))
    paths = tuple(directory / name for name in [*names, _MANIFEST])
    return PilotHarnessJobFailureEvidenceFiles(directory, directory / _STDERR, manifest, paths)


def verify_pilot_harness_job_failure_evidence(plan: PilotHarnessDeploymentPlan, ready: PilotBarrierRecord) -> VerifiedPilotHarnessJobFailureEvidence:
    directory = plan.evidence_root / _DIRECTORY
    _safe_directory(plan.evidence_root)
    _safe_directory(directory)
    manifest_raw = _read(directory / _MANIFEST, _MAX)
    try:
        manifest_value = json.loads(manifest_raw)
        manifest = _exact(manifest_value, {"deployment_plan_sha256", "failure_code", "files", "nonce", "run_id", "schema_version"}, "failure manifest")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PilotHarnessJobFailureEvidenceStoreError("failure manifest is invalid") from exc
    if _canonical(manifest_value) != manifest_raw or manifest["schema_version"] != PILOT_HARNESS_JOB_FAILURE_MANIFEST_SCHEMA_V01:
        raise PilotHarnessJobFailureEvidenceStoreError("failure manifest is noncanonical")
    if manifest["deployment_plan_sha256"] != pilot_harness_deployment_plan_sha256(plan) or manifest["run_id"] != plan.run_id or manifest["nonce"] != plan.nonce:
        raise PilotHarnessJobFailureEvidenceStoreError("failure manifest does not match plan")
    entries = manifest["files"]
    if not isinstance(entries, list):
        raise PilotHarnessJobFailureEvidenceStoreError("failure file list is invalid")
    names = [entry.get("name") if isinstance(entry, Mapping) else None for entry in entries]
    process_names = [name for name in _PROCESS_NAMES if name in names]
    expected_names = [_READY, _STDOUT, _STDERR, *process_names, _FAILURE]
    if names != expected_names:
        raise PilotHarnessJobFailureEvidenceStoreError("failure filenames are invalid")
    observed = {path.name for path in directory.iterdir() if not path.name.startswith(".")}
    if observed != set([*expected_names, _MANIFEST]):
        raise PilotHarnessJobFailureEvidenceStoreError("failure directory topology is invalid")
    payloads: dict[str, bytes] = {}
    for raw_entry, name in zip(entries, expected_names):
        entry = _exact(raw_entry, {"name", "sha256", "size_bytes"}, "failure file")
        raw = _read(directory / name, _MAX, allow_empty=name in (_STDOUT, _STDERR))
        if entry["name"] != name or entry["size_bytes"] != len(raw) or entry["sha256"] != hashlib.sha256(raw).hexdigest():
            raise PilotHarnessJobFailureEvidenceStoreError(f"failure manifest binding failed: {name}")
        payloads[name] = raw
    if decode_pilot_barrier_record(payloads[_READY]) != ready:
        raise PilotHarnessJobFailureEvidenceStoreError("stored ready record differs")
    try:
        value = json.loads(payloads[_FAILURE])
        record = _exact(value, {"command_argv", "command_exit_code", "failure_code", "local_boot_id", "local_node_name", "nonce", "process_files", "run_id", "schema_version"}, "failure record")
        attempt = PilotHarnessJobObservationFailureAttempt(
            local_node_name=record["local_node_name"],
            local_boot_id=record["local_boot_id"],
            command_argv=tuple(record["command_argv"]),
            command_exit_code=record["command_exit_code"],
            command_stdout=payloads[_STDOUT],
            command_stderr=payloads[_STDERR],
            process_status=payloads.get(_STATUS),
            process_stat_before=payloads.get(_BEFORE),
            process_cgroup=payloads.get(_CGROUP),
            process_stat_after=payloads.get(_AFTER),
            failure_code=PilotHarnessJobObservationFailureCode(record["failure_code"]),
        )
    except (TypeError, ValueError, KeyError) as exc:
        raise PilotHarnessJobFailureEvidenceStoreError("failure record is invalid") from exc
    if _failure_bytes(plan, ready, attempt) != payloads[_FAILURE] or record["process_files"] != process_names:
        raise PilotHarnessJobFailureEvidenceStoreError("failure record is noncanonical")
    _validate(plan, ready, attempt)
    if manifest["failure_code"] != attempt.failure_code.value:
        raise PilotHarnessJobFailureEvidenceStoreError("failure summary disagrees")
    return VerifiedPilotHarnessJobFailureEvidence(attempt, hashlib.sha256(manifest_raw).hexdigest())
