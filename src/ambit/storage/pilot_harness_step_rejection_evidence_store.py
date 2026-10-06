"""Immutable evidence for a complete but rejected explicit-step observation."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from ..pilot_harness_deployment_plan import (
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
    PilotHarnessStepVerificationFailure,
    PilotHarnessStepVerificationResult,
    evaluate_pilot_harness_step,
)
from ..pilot_harness_step_verification_linux import (
    PilotHarnessLinuxStepVerificationCapture,
    PilotHarnessStepLinuxObservationError,
    _scheduler_observation,
)
from ..schemas.pilot_barrier import PilotBarrierRecord
from .json_pilot_barrier import decode_pilot_barrier_record, encode_pilot_barrier_record
from .pilot_harness_step_verification_evidence_store import (
    _canonical,
    _exact,
    _publish,
    _read,
    _safe_directory,
    _scontrol_path,
    _sync,
)


SCHEMA_V01 = "ambit.pilot-harness-step-rejection/v0.1"
MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-step-rejection-manifest/v0.1"
_DIRECTORY = "step-rejection"
_JOB_READY = "job-ready.json"
_STEP_READY = "step-ready.json"
_STDOUT = "scontrol.stdout.json"
_STDERR = "scontrol.stderr"
_STATUS = "process-status.txt"
_BEFORE = "process-stat-before.txt"
_CGROUP = "process-cgroup.txt"
_AFTER = "process-stat-after.txt"
_REJECTION = "step-rejection.json"
_MANIFEST = "step-rejection-manifest.json"
_BASE_NAMES = (
    _JOB_READY,
    _STEP_READY,
    _STDOUT,
    _STDERR,
)
_PROCESS_NAMES = (
    _STATUS,
    _BEFORE,
    _CGROUP,
    _AFTER,
)


class PilotHarnessStepRejectionEvidenceStoreError(RuntimeError):
    """Raised when semantic step-rejection evidence is unsafe."""


class PilotHarnessStepRejectionEvidenceAlreadyExistsError(
    PilotHarnessStepRejectionEvidenceStoreError
):
    """Raised when immutable rejection evidence would be replaced."""


@dataclass(frozen=True)
class PilotHarnessStepRejectionEvidenceFiles:
    directory: Path
    rejection: Path
    manifest: Path
    evidence_files: tuple[Path, ...]


@dataclass(frozen=True)
class VerifiedPilotHarnessStepRejectionEvidence:
    capture: PilotHarnessLinuxStepVerificationCapture
    manifest_sha256: str


def _rejection_bytes(
    plan: PilotHarnessDeploymentPlan,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> bytes:
    process = capture.process
    return _canonical(
        {
            "command_argv": list(capture.command_argv),
            "local_boot_id": capture.local_boot_id,
            "local_node_name": capture.local_node_name,
            "nonce": plan.nonce,
            "process": None if process is None else {
                "cgroup_id": process.cgroup_id,
                "cgroup_path": process.cgroup_path,
                "pid": process.pid,
                "process_start_ticks": process.process_start_ticks,
                "user_ids": list(process.user_ids),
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
            "schema_version": SCHEMA_V01,
        }
    )


def _validate(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> None:
    step_id = step_ready.subject.step_id
    if (
        job_ready.run_id != plan.run_id
        or job_ready.nonce != plan.nonce
        or step_ready.run_id != plan.run_id
        or step_ready.nonce != plan.nonce
        or capture.local_node_name not in plan.eligible_nodes
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "rejection is not bound to the deployment plan"
        )
    expected_command = (
        str(_scontrol_path(plan)),
        "--json",
        "show",
        "step",
        step_id,
    )
    raw_process = (
        capture.process_status,
        capture.process_stat_before,
        capture.process_cgroup,
        capture.process_stat_after,
    )
    if (
        step_id is None
        or capture.command_argv != expected_command
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "rejection lacks a complete step observation"
        )
    try:
        scheduler = _scheduler_observation(capture.command_stdout)
    except (
        PilotHarnessStepLinuxObservationError,
        PilotHarnessJobLinuxObservationError,
        ValueError,
    ) as exc:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "raw rejection evidence is invalid"
        ) from exc
    if capture.process is None:
        if any(value is not None for value in raw_process):
            raise PilotHarnessStepRejectionEvidenceStoreError(
                "absent process observation has raw process evidence"
            )
        process = None
    else:
        if any(value is None for value in raw_process):
            raise PilotHarnessStepRejectionEvidenceStoreError(
                "process observation lacks complete raw evidence"
            )
        try:
            process = PilotHarnessStepProcessObservation(
                step_ready.subject.pid,
                _uids(capture.process_status),  # type: ignore[arg-type]
                _start_ticks(capture.process_stat_before),  # type: ignore[arg-type]
                _cgroup_path(capture.process_cgroup),  # type: ignore[arg-type]
                capture.process.cgroup_id,
            )
            final_start = _start_ticks(capture.process_stat_after)  # type: ignore[arg-type]
        except (PilotHarnessJobLinuxObservationError, ValueError) as exc:
            raise PilotHarnessStepRejectionEvidenceStoreError(
                "raw rejection process evidence is invalid"
            ) from exc
        if final_start != process.process_start_ticks:
            raise PilotHarnessStepRejectionEvidenceStoreError(
                "step process changed during rejected observation"
            )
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
        or result != capture.result
        or result.disposition is not PilotHarnessStepDisposition.REJECTED
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "capture is not an internally consistent semantic rejection"
        )


def _payloads(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> dict[str, bytes]:
    payloads = {
        _JOB_READY: encode_pilot_barrier_record(job_ready),
        _STEP_READY: encode_pilot_barrier_record(step_ready),
        _STDOUT: capture.command_stdout,
        _STDERR: capture.command_stderr,
        _REJECTION: _rejection_bytes(plan, capture),
    }
    if capture.process is not None:
        assert capture.process_status is not None
        assert capture.process_stat_before is not None
        assert capture.process_cgroup is not None
        assert capture.process_stat_after is not None
        payloads.update(
            {
                _STATUS: capture.process_status,
                _BEFORE: capture.process_stat_before,
                _CGROUP: capture.process_cgroup,
                _AFTER: capture.process_stat_after,
            }
        )
    return payloads


def _manifest(
    plan: PilotHarnessDeploymentPlan,
    capture: PilotHarnessLinuxStepVerificationCapture,
    payloads: Mapping[str, bytes],
) -> bytes:
    names = (
        *_BASE_NAMES,
        *(_PROCESS_NAMES if capture.process is not None else ()),
        _REJECTION,
    )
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
                for name in names
            ],
            "local_node_name": capture.local_node_name,
            "nonce": plan.nonce,
            "run_id": plan.run_id,
            "schema_version": MANIFEST_SCHEMA_V01,
        }
    )


def materialize_pilot_harness_step_rejection_evidence(
    plan: PilotHarnessDeploymentPlan,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxStepVerificationCapture,
) -> PilotHarnessStepRejectionEvidenceFiles:
    _validate(plan, job_ready, step_ready, capture)
    _safe_directory(plan.evidence_root)
    directory = plan.evidence_root / _DIRECTORY
    if os.path.lexists(directory):
        raise PilotHarnessStepRejectionEvidenceAlreadyExistsError(
            f"step rejection evidence already exists: {directory}"
        )
    try:
        directory.mkdir(mode=0o700)
        os.chmod(directory, 0o700)
        _sync(plan.evidence_root)
    except OSError as exc:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            f"cannot create step rejection evidence: {directory}"
        ) from exc
    payloads = _payloads(plan, job_ready, step_ready, capture)
    names = (
        *_BASE_NAMES,
        *(_PROCESS_NAMES if capture.process is not None else ()),
        _REJECTION,
    )
    for name in names:
        _publish(directory / name, payloads[name])
    manifest = directory / _MANIFEST
    _publish(manifest, _manifest(plan, capture, payloads))
    paths = tuple(directory / name for name in (*names, _MANIFEST))
    return PilotHarnessStepRejectionEvidenceFiles(
        directory, directory / _REJECTION, manifest, paths
    )


def _record(payload: bytes) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection record is invalid"
        ) from exc
    record = _exact(
        value,
        {
            "command_argv",
            "local_boot_id",
            "local_node_name",
            "nonce",
            "process",
            "result",
            "run_id",
            "scheduler",
            "schema_version",
        },
        "step rejection record",
    )
    if _canonical(value) != payload or record["schema_version"] != SCHEMA_V01:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection record is noncanonical"
        )
    return record


def verify_pilot_harness_step_rejection_evidence(
    plan: PilotHarnessDeploymentPlan,
    expected_job_ready: PilotBarrierRecord,
    expected_step_ready: PilotBarrierRecord,
) -> VerifiedPilotHarnessStepRejectionEvidence:
    _safe_directory(plan.evidence_root)
    directory = plan.evidence_root / _DIRECTORY
    _safe_directory(directory)
    manifest_payload = _read(directory / _MANIFEST)
    try:
        manifest_value = json.loads(manifest_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection manifest is invalid"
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
        "step rejection manifest",
    )
    if (
        _canonical(manifest_value) != manifest_payload
        or manifest["schema_version"] != MANIFEST_SCHEMA_V01
        or manifest["deployment_plan_sha256"]
        != pilot_harness_deployment_plan_sha256(plan)
        or manifest["run_id"] != plan.run_id
        or manifest["nonce"] != plan.nonce
        or manifest["disposition"] != PilotHarnessStepDisposition.REJECTED.value
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection manifest does not match the deployment plan"
        )
    entries = manifest["files"]
    if not isinstance(entries, list):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection manifest file list is invalid"
        )
    names = [entry.get("name") if isinstance(entry, Mapping) else None for entry in entries]
    process_present = names == [*_BASE_NAMES, *_PROCESS_NAMES, _REJECTION]
    expected_source_names = [
        *_BASE_NAMES,
        *(_PROCESS_NAMES if process_present else ()),
        _REJECTION,
    ]
    if names != expected_source_names:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection manifest filenames are invalid"
        )
    expected_names = (*expected_source_names, _MANIFEST)
    if {path.name for path in directory.iterdir()} != set(expected_names):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection directory topology is invalid"
        )
    payloads = {_MANIFEST: manifest_payload}
    for entry, name in zip(entries, expected_source_names):
        item = _exact(entry, {"name", "sha256", "size_bytes"}, "manifest file")
        raw = _read(directory / name, allow_empty=name == _STDERR)
        payloads[name] = raw
        if (
            item["name"] != name
            or item["size_bytes"] != len(raw)
            or item["sha256"] != hashlib.sha256(raw).hexdigest()
        ):
            raise PilotHarnessStepRejectionEvidenceStoreError(
                f"step rejection manifest binding failed: {name}"
            )
    if (
        decode_pilot_barrier_record(payloads[_JOB_READY]) != expected_job_ready
        or decode_pilot_barrier_record(payloads[_STEP_READY]) != expected_step_ready
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "stored ready records differ from expected records"
        )
    record = _record(payloads[_REJECTION])
    try:
        scheduler = _scheduler_observation(payloads[_STDOUT])
        if record["process"] is None:
            process = None
        else:
            process_data = _exact(
                record["process"],
                {"cgroup_id", "cgroup_path", "pid", "process_start_ticks", "user_ids"},
                "process",
            )
            process = PilotHarnessStepProcessObservation(
                process_data["pid"],
                tuple(process_data["user_ids"]),
                process_data["process_start_ticks"],
                process_data["cgroup_path"],
                process_data["cgroup_id"],
            )
        result_data = _exact(
            record["result"],
            {"disposition", "failures", "job_id", "step_id", "verified_job_uid"},
            "result",
        )
        result = PilotHarnessStepVerificationResult(
            PilotHarnessStepDisposition(result_data["disposition"]),
            tuple(
                PilotHarnessStepVerificationFailure(item)
                for item in result_data["failures"]
            ),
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
            payloads.get(_STATUS),
            payloads.get(_BEFORE),
            payloads.get(_CGROUP),
            payloads.get(_AFTER),
            result,
        )
    except (TypeError, ValueError) as exc:
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "typed step rejection record is invalid"
        ) from exc
    if (
        record["run_id"] != plan.run_id
        or record["nonce"] != plan.nonce
        or record["scheduler"]
        != {
            "cluster_name": scheduler.cluster_name,
            "job_id": scheduler.job_id,
            "native_states": list(scheduler.native_states),
            "node_names": list(scheduler.node_names),
            "step_id": scheduler.step_id,
        }
        or manifest["local_node_name"] != capture.local_node_name
        or _rejection_bytes(plan, capture) != payloads[_REJECTION]
    ):
        raise PilotHarnessStepRejectionEvidenceStoreError(
            "step rejection summaries disagree"
        )
    _validate(plan, expected_job_ready, expected_step_ready, capture)
    return VerifiedPilotHarnessStepRejectionEvidence(
        capture, hashlib.sha256(manifest_payload).hexdigest()
    )
