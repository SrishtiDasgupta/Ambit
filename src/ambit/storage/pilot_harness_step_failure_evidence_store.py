"""Immutable raw evidence for failed explicit-step observation attempts."""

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
from ..pilot_harness_step_verification_linux import (
    PilotHarnessStepObservationFailureAttempt,
    PilotHarnessStepObservationFailureCode,
)
from ..schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .json_pilot_barrier import decode_pilot_barrier_record, encode_pilot_barrier_record
from .pilot_harness_step_verification_evidence_store import (
    _canonical,
    _exact,
    _publish,
    _read,
    _safe_directory,
    _sync,
)


SCHEMA_V01 = "ambit.pilot-harness-step-observation-failure/v0.1"
MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-step-observation-failure-manifest/v0.1"
_DIRECTORY = "step-observation-failure"
_READY = "step-ready.json"
_STDOUT = "scontrol.stdout"
_STDERR = "scontrol.stderr"
_STATUS = "process-status.txt"
_BEFORE = "process-stat-before.txt"
_CGROUP = "process-cgroup.txt"
_AFTER = "process-stat-after.txt"
_FAILURE = "step-observation-failure.json"
_MANIFEST = "step-observation-failure-manifest.json"
_PROCESS_NAMES = (_STATUS, _BEFORE, _CGROUP, _AFTER)


class PilotHarnessStepFailureEvidenceStoreError(RuntimeError):
    """Raised when step failure evidence is unsafe or inconsistent."""


class PilotHarnessStepFailureEvidenceAlreadyExistsError(
    PilotHarnessStepFailureEvidenceStoreError
):
    """Raised when immutable step failure evidence would be replaced."""


@dataclass(frozen=True)
class PilotHarnessStepFailureEvidenceFiles:
    directory: Path
    command_stderr: Path
    manifest: Path
    evidence_files: tuple[Path, ...]


@dataclass(frozen=True)
class VerifiedPilotHarnessStepFailureEvidence:
    attempt: PilotHarnessStepObservationFailureAttempt
    manifest_sha256: str


def _expected_command(
    plan: PilotHarnessDeploymentPlan, step_id: str
) -> tuple[str, ...]:
    paths = [
        item.path
        for item in plan.artifacts
        if item.role is PilotHarnessArtifactRole.SCONTROL
    ]
    if len(paths) != 1:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "deployment plan lacks exactly one scontrol binding"
        )
    return (str(paths[0]), "--json", "show", "step", step_id)


def _process_payloads(
    attempt: PilotHarnessStepObservationFailureAttempt,
) -> dict[str, bytes]:
    values = (
        attempt.process_status,
        attempt.process_stat_before,
        attempt.process_cgroup,
        attempt.process_stat_after,
    )
    return {
        name: value
        for name, value in zip(_PROCESS_NAMES, values)
        if value is not None
    }


def _validate(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    attempt: PilotHarnessStepObservationFailureAttempt,
) -> None:
    step_id = ready.subject.step_id
    if (
        ready.record_type is not BarrierRecordType.STEP_READY
        or ready.run_id != plan.run_id
        or ready.nonce != plan.nonce
        or step_id is None
    ):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step-ready does not match the deployment plan"
        )
    if (
        attempt.local_node_name not in plan.eligible_nodes
        or not attempt.local_boot_id
        or attempt.command_argv != _expected_command(plan, step_id)
    ):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "failure attempt identity or command is invalid"
        )
    code = attempt.failure_code
    if code is PilotHarnessStepObservationFailureCode.SCONTROL_EXECUTION_FAILED:
        valid_status = attempt.command_exit_code is None
    elif code is PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO:
        valid_status = (
            attempt.command_exit_code is not None
            and attempt.command_exit_code != 0
        )
    else:
        valid_status = attempt.command_exit_code == 0
    if not valid_status:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "failure code disagrees with command exit status"
        )
    process_count = len(_process_payloads(attempt))
    if code is PilotHarnessStepObservationFailureCode.PROCESS_CHANGED:
        if process_count != 4:
            raise PilotHarnessStepFailureEvidenceStoreError(
                "changed process failure lacks complete raw evidence"
            )
    elif code in (
        PilotHarnessStepObservationFailureCode.SCONTROL_EXECUTION_FAILED,
        PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO,
        PilotHarnessStepObservationFailureCode.SCONTROL_PAYLOAD_INVALID,
    ) and process_count:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "scheduler failure unexpectedly contains process evidence"
        )


def _failure_bytes(
    ready: PilotBarrierRecord,
    attempt: PilotHarnessStepObservationFailureAttempt,
) -> bytes:
    return _canonical(
        {
            "command_argv": list(attempt.command_argv),
            "command_exit_code": attempt.command_exit_code,
            "failure_code": attempt.failure_code.value,
            "local_boot_id": attempt.local_boot_id,
            "local_node_name": attempt.local_node_name,
            "nonce": ready.nonce,
            "process_files": list(_process_payloads(attempt)),
            "run_id": ready.run_id,
            "schema_version": SCHEMA_V01,
            "step_id": ready.subject.step_id,
        }
    )


def _manifest(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    attempt: PilotHarnessStepObservationFailureAttempt,
    payloads: Mapping[str, bytes],
    names: tuple[str, ...],
) -> bytes:
    return _canonical(
        {
            "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
            "failure_code": attempt.failure_code.value,
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                    "size_bytes": len(payloads[name]),
                }
                for name in names
            ],
            "nonce": ready.nonce,
            "run_id": ready.run_id,
            "schema_version": MANIFEST_SCHEMA_V01,
        }
    )


def materialize_pilot_harness_step_failure_evidence(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    attempt: PilotHarnessStepObservationFailureAttempt,
) -> PilotHarnessStepFailureEvidenceFiles:
    _validate(plan, ready, attempt)
    _safe_directory(plan.evidence_root)
    directory = plan.evidence_root / _DIRECTORY
    if os.path.lexists(directory):
        raise PilotHarnessStepFailureEvidenceAlreadyExistsError(
            f"step failure evidence already exists: {directory}"
        )
    try:
        directory.mkdir(mode=0o700)
        os.chmod(directory, 0o700)
        _sync(plan.evidence_root)
    except OSError as exc:
        raise PilotHarnessStepFailureEvidenceStoreError(
            f"cannot create step failure evidence: {directory}"
        ) from exc
    process = _process_payloads(attempt)
    payloads = {
        _READY: encode_pilot_barrier_record(ready),
        _STDOUT: attempt.command_stdout,
        _STDERR: attempt.command_stderr,
        **process,
        _FAILURE: _failure_bytes(ready, attempt),
    }
    names = (_READY, _STDOUT, _STDERR, *process, _FAILURE)
    for name in names:
        _publish(directory / name, payloads[name])
    manifest = directory / _MANIFEST
    _publish(manifest, _manifest(plan, ready, attempt, payloads, names))
    paths = tuple(directory / name for name in (*names, _MANIFEST))
    return PilotHarnessStepFailureEvidenceFiles(
        directory, directory / _STDERR, manifest, paths
    )


def verify_pilot_harness_step_failure_evidence(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
) -> VerifiedPilotHarnessStepFailureEvidence:
    _safe_directory(plan.evidence_root)
    directory = plan.evidence_root / _DIRECTORY
    _safe_directory(directory)
    manifest_raw = _read(directory / _MANIFEST)
    try:
        manifest_value = json.loads(manifest_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure manifest is invalid"
        ) from exc
    manifest = _exact(
        manifest_value,
        {
            "deployment_plan_sha256",
            "failure_code",
            "files",
            "nonce",
            "run_id",
            "schema_version",
        },
        "step failure manifest",
    )
    if (
        _canonical(manifest_value) != manifest_raw
        or manifest["schema_version"] != MANIFEST_SCHEMA_V01
        or manifest["deployment_plan_sha256"]
        != pilot_harness_deployment_plan_sha256(plan)
        or manifest["run_id"] != plan.run_id
        or manifest["nonce"] != plan.nonce
    ):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure manifest does not match the deployment plan"
        )
    entries = manifest["files"]
    if not isinstance(entries, list):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure manifest file list is invalid"
        )
    names = [
        entry.get("name") if isinstance(entry, Mapping) else None
        for entry in entries
    ]
    process_names = [name for name in _PROCESS_NAMES if name in names]
    expected_names = [_READY, _STDOUT, _STDERR, *process_names, _FAILURE]
    if names != expected_names:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure filenames are invalid"
        )
    if {path.name for path in directory.iterdir()} != set(
        [*expected_names, _MANIFEST]
    ):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure directory topology is invalid"
        )
    payloads: dict[str, bytes] = {}
    for raw_entry, name in zip(entries, expected_names):
        entry = _exact(
            raw_entry, {"name", "sha256", "size_bytes"}, "step failure file"
        )
        raw = _read(directory / name, allow_empty=name in (_STDOUT, _STDERR))
        if (
            entry["name"] != name
            or entry["size_bytes"] != len(raw)
            or entry["sha256"] != hashlib.sha256(raw).hexdigest()
        ):
            raise PilotHarnessStepFailureEvidenceStoreError(
                f"step failure manifest binding failed: {name}"
            )
        payloads[name] = raw
    if decode_pilot_barrier_record(payloads[_READY]) != ready:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "stored step-ready record differs"
        )
    try:
        value = json.loads(payloads[_FAILURE])
        record = _exact(
            value,
            {
                "command_argv",
                "command_exit_code",
                "failure_code",
                "local_boot_id",
                "local_node_name",
                "nonce",
                "process_files",
                "run_id",
                "schema_version",
                "step_id",
            },
            "step failure record",
        )
        attempt = PilotHarnessStepObservationFailureAttempt(
            record["local_node_name"],
            record["local_boot_id"],
            tuple(record["command_argv"]),
            record["command_exit_code"],
            payloads[_STDOUT],
            payloads[_STDERR],
            payloads.get(_STATUS),
            payloads.get(_BEFORE),
            payloads.get(_CGROUP),
            payloads.get(_AFTER),
            PilotHarnessStepObservationFailureCode(record["failure_code"]),
        )
    except (TypeError, ValueError, KeyError) as exc:
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure record is invalid"
        ) from exc
    if (
        record["schema_version"] != SCHEMA_V01
        or record["run_id"] != ready.run_id
        or record["nonce"] != ready.nonce
        or record["step_id"] != ready.subject.step_id
        or record["process_files"] != process_names
        or _failure_bytes(ready, attempt) != payloads[_FAILURE]
        or manifest["failure_code"] != attempt.failure_code.value
    ):
        raise PilotHarnessStepFailureEvidenceStoreError(
            "step failure record is noncanonical or inconsistent"
        )
    _validate(plan, ready, attempt)
    return VerifiedPilotHarnessStepFailureEvidence(
        attempt, hashlib.sha256(manifest_raw).hexdigest()
    )
