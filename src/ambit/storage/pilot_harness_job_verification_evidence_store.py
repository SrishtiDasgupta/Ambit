"""Immutable protected evidence for pilot harness job verification."""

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
from ..pilot_harness_job_verification import (
    PilotHarnessJobDisposition,
    PilotHarnessJobProcessObservation,
    PilotHarnessJobSchedulerObservation,
    PilotHarnessJobVerificationFailure,
    PilotHarnessJobVerificationResult,
    evaluate_pilot_harness_job,
)
from ..pilot_harness_job_verification_linux import (
    PilotHarnessJobLinuxObservationError,
    PilotHarnessLinuxJobVerificationCapture,
    _cgroup_path,
    _scheduler_observation,
    _start_ticks,
    _uids,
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


PILOT_HARNESS_JOB_VERIFICATION_SCHEMA_V01 = (
    "ambit.pilot-harness-job-verification/v0.1"
)
PILOT_HARNESS_JOB_VERIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.pilot-harness-job-verification-manifest/v0.1"
)
PILOT_HARNESS_JOB_VERIFICATION_SCHEMA_V02 = (
    "ambit.pilot-harness-job-verification/v0.2"
)
PILOT_HARNESS_JOB_VERIFICATION_MANIFEST_SCHEMA_V02 = (
    "ambit.pilot-harness-job-verification-manifest/v0.2"
)
_DIRECTORY = "job-verification"
_READY = "job-ready.json"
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
_VERIFICATION = "job-verification.json"
_MANIFEST = "job-verification-manifest.json"
_COMMON = (_READY, _STDOUT, _STDERR)
_PROCESS = (_STATUS, _STAT_BEFORE, _CGROUP, _STAT_AFTER)
_PARENT = (
    _PARENT_STATUS,
    _PARENT_STAT_BEFORE,
    _PARENT_CGROUP,
    _PARENT_EXECUTABLE,
    _PARENT_STAT_AFTER,
)
_MAX_JSON = 1_048_576
_MAX_RAW = 16_777_216


class PilotHarnessJobVerificationEvidenceStoreError(RuntimeError):
    """Raised when job-verification evidence is unsafe or inconsistent."""


class PilotHarnessJobVerificationEvidenceAlreadyExistsError(
    PilotHarnessJobVerificationEvidenceStoreError
):
    """Raised when immutable publication would reuse an evidence directory."""


@dataclass(frozen=True)
class PilotHarnessJobVerificationEvidenceFiles:
    root: Path
    directory: Path
    job_ready: Path
    command_stdout: Path
    command_stderr: Path
    process_status: Path | None
    process_stat_before: Path | None
    process_cgroup: Path | None
    process_stat_after: Path | None
    parent_status: Path | None
    parent_stat_before: Path | None
    parent_cgroup: Path | None
    parent_executable_target: Path | None
    parent_stat_after: Path | None
    verification: Path
    manifest: Path

    @property
    def evidence_files(self) -> tuple[Path, ...]:
        process = tuple(
            path
            for path in (
                self.process_status,
                self.process_stat_before,
                self.process_cgroup,
                self.process_stat_after,
                self.parent_status,
                self.parent_stat_before,
                self.parent_cgroup,
                self.parent_executable_target,
                self.parent_stat_after,
            )
            if path is not None
        )
        return (
            self.job_ready,
            self.command_stdout,
            self.command_stderr,
            *process,
            self.verification,
            self.manifest,
        )


@dataclass(frozen=True)
class VerifiedPilotHarnessJobVerificationEvidence:
    capture: PilotHarnessLinuxJobVerificationCapture
    manifest_sha256: str


def _files(root: Path, *, process: bool) -> PilotHarnessJobVerificationEvidenceFiles:
    directory = root / _DIRECTORY
    return PilotHarnessJobVerificationEvidenceFiles(
        root=root,
        directory=directory,
        job_ready=directory / _READY,
        command_stdout=directory / _STDOUT,
        command_stderr=directory / _STDERR,
        process_status=directory / _STATUS if process else None,
        process_stat_before=directory / _STAT_BEFORE if process else None,
        process_cgroup=directory / _CGROUP if process else None,
        process_stat_after=directory / _STAT_AFTER if process else None,
        parent_status=directory / _PARENT_STATUS if process else None,
        parent_stat_before=directory / _PARENT_STAT_BEFORE if process else None,
        parent_cgroup=directory / _PARENT_CGROUP if process else None,
        parent_executable_target=directory / _PARENT_EXECUTABLE if process else None,
        parent_stat_after=directory / _PARENT_STAT_AFTER if process else None,
        verification=directory / _VERIFICATION,
        manifest=directory / _MANIFEST,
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


def _scheduler_data(value: PilotHarnessJobSchedulerObservation) -> dict[str, object]:
    return {
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "native_states": list(value.native_states),
        "node_names": list(value.node_names),
        "user_id": value.user_id,
    }


def _process_data(value: PilotHarnessJobProcessObservation | None) -> object:
    if value is None:
        return None
    return {
        "cgroup_id": value.cgroup_id,
        "cgroup_path": value.cgroup_path,
        "pid": value.pid,
        "process_start_ticks": value.process_start_ticks,
        "user_ids": list(value.user_ids),
    }


def _result_data(value: PilotHarnessJobVerificationResult) -> dict[str, object]:
    return {
        "allocated_node": value.allocated_node,
        "disposition": value.disposition.value,
        "failures": [failure.value for failure in value.failures],
        "job_id": value.job_id,
        "verified_job_uid": value.verified_job_uid,
    }


def _parent_observation_data(
    parent: PilotParentProcessObservation | None,
) -> object:
    if parent is None:
        return None
    return {
        "child_pid": parent.child_pid,
        "child_start_ticks": parent.child_start_ticks,
        "parent_cgroup_id": parent.parent_cgroup_id,
        "parent_cgroup_path": parent.parent_cgroup_path,
        "parent_executable_target_hex": parent.parent_executable_target.hex(),
        "parent_parent_pid": parent.parent_parent_pid,
        "parent_pid": parent.parent_pid,
        "parent_start_ticks": parent.parent_start_ticks,
        "parent_user_ids": list(parent.parent_user_ids),
    }


def _parent_data(value: PilotParentIdentityCapture | None) -> object:
    return _parent_observation_data(
        value.observation if value is not None else None
    )


def _verification_bytes(
    ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxJobVerificationCapture,
) -> bytes:
    return _canonical(
        {
            "command_argv": list(capture.command_argv),
            "local_boot_id": capture.local_boot_id,
            "local_node_name": capture.local_node_name,
            "nonce": ready.nonce,
            "process": _process_data(capture.process),
            "parent_process": _parent_data(capture.parent_identity),
            "result": _result_data(capture.result),
            "run_id": ready.run_id,
            "scheduler": _scheduler_data(capture.scheduler),
            "schema_version": PILOT_HARNESS_JOB_VERIFICATION_SCHEMA_V02,
        }
    )


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"{name} contains missing or unknown fields"
        )
    return value


def _verification(payload: bytes) -> tuple[
    str,
    str,
    str,
    str,
    tuple[str, ...],
    PilotHarnessJobSchedulerObservation,
    PilotHarnessJobProcessObservation | None,
    PilotParentProcessObservation | None,
    PilotHarnessJobVerificationResult,
]:
    try:
        root = json.loads(payload)
        item = _exact(
            root,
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
            "job verification",
        )
        if item["schema_version"] != PILOT_HARNESS_JOB_VERIFICATION_SCHEMA_V02:
            raise ValueError("schema")
        argv = item["command_argv"]
        if not isinstance(argv, list):
            raise ValueError("argv")
        scheduler_item = _exact(
            item["scheduler"],
            {"cluster_name", "job_id", "native_states", "node_names", "user_id"},
            "scheduler",
        )
        scheduler = PilotHarnessJobSchedulerObservation(
            cluster_name=scheduler_item["cluster_name"],
            job_id=scheduler_item["job_id"],
            user_id=scheduler_item["user_id"],
            node_names=tuple(scheduler_item["node_names"]),
            native_states=tuple(scheduler_item["native_states"]),
        )
        process_item = item["process"]
        process = None
        if process_item is not None:
            process_value = _exact(
                process_item,
                {"cgroup_id", "cgroup_path", "pid", "process_start_ticks", "user_ids"},
                "process",
            )
            process = PilotHarnessJobProcessObservation(
                pid=process_value["pid"],
                user_ids=tuple(process_value["user_ids"]),
                process_start_ticks=process_value["process_start_ticks"],
                cgroup_path=process_value["cgroup_path"],
                cgroup_id=process_value["cgroup_id"],
            )
        parent_item = item["parent_process"]
        parent = None
        if parent_item is not None:
            parent_value = _exact(
                parent_item,
                {
                    "child_pid", "child_start_ticks", "parent_cgroup_id",
                    "parent_cgroup_path", "parent_executable_target_hex",
                    "parent_parent_pid", "parent_pid", "parent_start_ticks",
                    "parent_user_ids",
                },
                "parent process",
            )
            parent = PilotParentProcessObservation(
                parent_value["child_pid"],
                parent_value["child_start_ticks"],
                parent_value["parent_pid"],
                parent_value["parent_parent_pid"],
                parent_value["parent_start_ticks"],
                tuple(parent_value["parent_user_ids"]),
                parent_value["parent_cgroup_path"],
                parent_value["parent_cgroup_id"],
                bytes.fromhex(parent_value["parent_executable_target_hex"]),
            )
        result_item = _exact(
            item["result"],
            {"allocated_node", "disposition", "failures", "job_id", "verified_job_uid"},
            "result",
        )
        result = PilotHarnessJobVerificationResult(
            disposition=PilotHarnessJobDisposition(result_item["disposition"]),
            failures=tuple(
                PilotHarnessJobVerificationFailure(value)
                for value in result_item["failures"]
            ),
            job_id=result_item["job_id"],
            allocated_node=result_item["allocated_node"],
            verified_job_uid=result_item["verified_job_uid"],
        )
        values = (
            item["run_id"],
            item["nonce"],
            item["local_node_name"],
            item["local_boot_id"],
            tuple(argv),
            scheduler,
            process,
            parent,
            result,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job verification record is invalid"
        ) from exc
    if _verification_bytes_from_values(*values) != payload:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job verification record is not canonical"
        )
    return values


def _verification_bytes_from_values(
    run_id: str,
    nonce: str,
    local_node: str,
    local_boot: str,
    argv: tuple[str, ...],
    scheduler: PilotHarnessJobSchedulerObservation,
    process: PilotHarnessJobProcessObservation | None,
    parent: PilotParentProcessObservation | None,
    result: PilotHarnessJobVerificationResult,
) -> bytes:
    return _canonical(
        {
            "command_argv": list(argv),
            "local_boot_id": local_boot,
            "local_node_name": local_node,
            "nonce": nonce,
            "process": _process_data(process),
            "parent_process": _parent_observation_data(parent),
            "result": _result_data(result),
            "run_id": run_id,
            "scheduler": _scheduler_data(scheduler),
            "schema_version": PILOT_HARNESS_JOB_VERIFICATION_SCHEMA_V02,
        }
    )


def _safe_directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"evidence directory is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise PilotHarnessJobVerificationEvidenceStoreError(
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
    try:
        descriptor = os.open(
            partial,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o400,
        )
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(partial, path)
        partial.unlink()
        _sync(path.parent)
    except FileExistsError as exc:
        raise PilotHarnessJobVerificationEvidenceAlreadyExistsError(
            f"job-verification file already exists: {path}; partial retained"
        ) from exc
    except OSError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"cannot publish job-verification evidence: {path}; partial retained"
        ) from exc


def _read(path: Path, maximum: int, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"job-verification evidence is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.geteuid()
        or stat.S_IMODE(before.st_mode) != 0o400
        or (before.st_size == 0 and not allow_empty)
        or before.st_size > maximum
    ):
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"job-verification evidence is unsafe: {path}"
        )
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PilotHarnessJobVerificationEvidenceStoreError(
                f"job-verification evidence changed while opening: {path}"
            )
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(maximum + 1)
            after = os.fstat(handle.fileno())
    except PilotHarnessJobVerificationEvidenceStoreError:
        raise
    except OSError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"cannot read job-verification evidence: {path}"
        ) from exc
    if (
        len(payload) != before.st_size
        or len(payload) > maximum
        or (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
    ):
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"job-verification evidence changed while reading: {path}"
        )
    return payload


def _expected_command(plan: PilotHarnessDeploymentPlan, job_id: int) -> tuple[str, ...]:
    scontrol = next(
        binding.path
        for binding in plan.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    )
    return (str(scontrol), "--json", "show", "job", str(job_id))


def _validate_capture(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxJobVerificationCapture,
) -> None:
    if ready.run_id != plan.run_id or ready.nonce != plan.nonce:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job-ready record does not match deployment plan"
        )
    if capture.command_argv != _expected_command(plan, ready.subject.job_id):
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "scontrol command does not match deployment plan"
        )
    try:
        parsed_scheduler = _scheduler_observation(capture.command_stdout)
    except PilotHarnessJobLinuxObservationError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "raw scheduler evidence is invalid"
        ) from exc
    if parsed_scheduler != capture.scheduler:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "typed scheduler observation disagrees with raw output"
        )
    raw_process = (
        capture.process_status,
        capture.process_stat_before,
        capture.process_cgroup,
        capture.process_stat_after,
    )
    if capture.process is None:
        if any(value is not None for value in raw_process) or capture.parent_identity is not None:
            raise PilotHarnessJobVerificationEvidenceStoreError(
                "non-allocated capture contains process evidence"
            )
    else:
        if any(value is None for value in raw_process) or capture.parent_identity is None:
            raise PilotHarnessJobVerificationEvidenceStoreError(
                "allocated capture lacks process or parent evidence"
            )
        assert all(value is not None for value in raw_process)
        try:
            rebuilt = PilotHarnessJobProcessObservation(
                pid=ready.subject.pid,
                user_ids=_uids(capture.process_status),  # type: ignore[arg-type]
                process_start_ticks=_start_ticks(capture.process_stat_before),  # type: ignore[arg-type]
                cgroup_path=_cgroup_path(capture.process_cgroup),  # type: ignore[arg-type]
                cgroup_id=capture.process.cgroup_id,
            )
            final_start = _start_ticks(capture.process_stat_after)  # type: ignore[arg-type]
        except (PilotHarnessJobLinuxObservationError, ValueError) as exc:
            raise PilotHarnessJobVerificationEvidenceStoreError(
                "raw process evidence is invalid"
            ) from exc
        if final_start != rebuilt.process_start_ticks or rebuilt != capture.process:
            raise PilotHarnessJobVerificationEvidenceStoreError(
                "typed process observation disagrees with raw evidence"
            )
        try:
            validate_parent_identity_capture(
                capture.parent_identity,
                child_pid=ready.subject.pid,
                child_stat=capture.process_stat_before,  # type: ignore[arg-type]
                child_cgroup_path=rebuilt.cgroup_path,
                job_id=ready.subject.job_id,
            )
        except PilotParentIdentityLinuxError as exc:
            raise PilotHarnessJobVerificationEvidenceStoreError(
                "raw parent evidence is invalid"
            ) from exc
    reevaluated = evaluate_pilot_harness_job(
        ready=ready,
        scheduler=capture.scheduler,
        process=capture.process,
        expected_cluster_name=plan.cluster_name,
        expected_submitter_uid=plan.expected_submitter_uid,
        eligible_nodes=plan.eligible_nodes,
        local_node_name=capture.local_node_name,
        local_boot_id=capture.local_boot_id,
    )
    if reevaluated != capture.result:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "recorded job-verification result disagrees with reevaluation"
        )


def _payloads(
    ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxJobVerificationCapture,
) -> dict[str, bytes]:
    payloads = {
        _READY: encode_pilot_barrier_record(ready),
        _STDOUT: capture.command_stdout,
        _STDERR: capture.command_stderr,
        _VERIFICATION: _verification_bytes(ready, capture),
    }
    if capture.process is not None:
        assert capture.process_status is not None
        assert capture.process_stat_before is not None
        assert capture.process_cgroup is not None
        assert capture.process_stat_after is not None
        assert capture.parent_identity is not None
        payloads.update(
            {
                _STATUS: capture.process_status,
                _STAT_BEFORE: capture.process_stat_before,
                _CGROUP: capture.process_cgroup,
                _STAT_AFTER: capture.process_stat_after,
                _PARENT_STATUS: capture.parent_identity.parent_status,
                _PARENT_STAT_BEFORE: capture.parent_identity.parent_stat_before,
                _PARENT_CGROUP: capture.parent_identity.parent_cgroup,
                _PARENT_EXECUTABLE: capture.parent_identity.parent_executable_target,
                _PARENT_STAT_AFTER: capture.parent_identity.parent_stat_after,
            }
        )
    return payloads


def _manifest(
    plan: PilotHarnessDeploymentPlan,
    capture: PilotHarnessLinuxJobVerificationCapture,
    payloads: dict[str, bytes],
) -> bytes:
    names = (
        *_COMMON,
        *(_PROCESS if capture.process is not None else ()),
        *(_PARENT if capture.process is not None else ()),
        _VERIFICATION,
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
            "schema_version": PILOT_HARNESS_JOB_VERIFICATION_MANIFEST_SCHEMA_V02,
        }
    )


def materialize_pilot_harness_job_verification_evidence(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    capture: PilotHarnessLinuxJobVerificationCapture,
) -> PilotHarnessJobVerificationEvidenceFiles:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(ready, PilotBarrierRecord):
        raise TypeError("ready must be a PilotBarrierRecord")
    if not isinstance(capture, PilotHarnessLinuxJobVerificationCapture):
        raise TypeError("capture must be a PilotHarnessLinuxJobVerificationCapture")
    _validate_capture(plan, ready, capture)
    root = plan.evidence_root
    _safe_directory(root)
    directory = root / _DIRECTORY
    try:
        directory.lstat()
    except FileNotFoundError:
        pass
    else:
        raise PilotHarnessJobVerificationEvidenceAlreadyExistsError(
            f"job-verification directory already exists: {directory}"
        )
    try:
        directory.mkdir(mode=0o700)
        os.chmod(directory, 0o700)
        _sync(root)
    except OSError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            f"cannot create job-verification directory: {directory}"
        ) from exc
    files = _files(root, process=capture.process is not None)
    payloads = _payloads(ready, capture)
    names = (
        *_COMMON,
        *(_PROCESS if capture.process is not None else ()),
        *(_PARENT if capture.process is not None else ()),
        _VERIFICATION,
    )
    for name in names:
        _publish(directory / name, payloads[name])
    _publish(files.manifest, _manifest(plan, capture, payloads))
    return files


def verify_pilot_harness_job_verification_evidence(
    plan: PilotHarnessDeploymentPlan,
    expected_ready: PilotBarrierRecord,
) -> VerifiedPilotHarnessJobVerificationEvidence:
    root = plan.evidence_root
    _safe_directory(root)
    directory = root / _DIRECTORY
    _safe_directory(directory)
    manifest_payload = _read(directory / _MANIFEST, _MAX_JSON)
    try:
        manifest_value = json.loads(manifest_payload)
        manifest = _exact(
            manifest_value,
            {"deployment_plan_sha256", "disposition", "files", "local_node_name", "nonce", "run_id", "schema_version"},
            "manifest",
        )
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job-verification manifest is invalid"
        ) from exc
    if _canonical(manifest_value) != manifest_payload:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job-verification manifest is not canonical"
        )
    if (
        manifest["schema_version"] != PILOT_HARNESS_JOB_VERIFICATION_MANIFEST_SCHEMA_V02
        or manifest["deployment_plan_sha256"] != pilot_harness_deployment_plan_sha256(plan)
        or manifest["run_id"] != plan.run_id
        or manifest["nonce"] != plan.nonce
    ):
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job-verification manifest does not match deployment plan"
        )
    entries = manifest["files"]
    if not isinstance(entries, list):
        raise PilotHarnessJobVerificationEvidenceStoreError("manifest files are invalid")
    names = [entry.get("name") if isinstance(entry, Mapping) else None for entry in entries]
    process_present = names == [*_COMMON, *_PROCESS, *_PARENT, _VERIFICATION]
    expected_names = [
        *_COMMON,
        *(_PROCESS if process_present else ()),
        *(_PARENT if process_present else ()),
        _VERIFICATION,
    ]
    if names != expected_names:
        raise PilotHarnessJobVerificationEvidenceStoreError("manifest filenames are invalid")
    allowed_entries = set(expected_names) | {_MANIFEST}
    observed_entries = {
        path.name
        for path in directory.iterdir()
        if not (path.name.startswith(".") and path.name.endswith(".partial"))
    }
    if observed_entries != allowed_entries:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "job-verification directory has missing or unknown entries"
        )
    payloads: dict[str, bytes] = {}
    for entry, name in zip(entries, expected_names):
        item = _exact(entry, {"name", "sha256", "size_bytes"}, "manifest file")
        raw = _read(
            directory / name,
            _MAX_JSON if name.endswith(".json") else _MAX_RAW,
            allow_empty=name == _STDERR,
        )
        if (
            item["name"] != name
            or item["size_bytes"] != len(raw)
            or item["sha256"] != hashlib.sha256(raw).hexdigest()
        ):
            raise PilotHarnessJobVerificationEvidenceStoreError(
                f"manifest binding failed for {name}"
            )
        payloads[name] = raw
    try:
        observed_ready = decode_pilot_barrier_record(payloads[_READY])
    except PilotBarrierDecodeError as exc:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "stored job-ready record is invalid"
        ) from exc
    if observed_ready != expected_ready:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "stored job-ready record does not match expected record"
        )
    (
        run_id,
        nonce,
        local_node,
        local_boot,
        argv,
        scheduler,
        process,
        parent,
        result,
    ) = _verification(payloads[_VERIFICATION])
    if run_id != plan.run_id or nonce != plan.nonce:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "verification record does not match deployment plan"
        )
    parent_capture = None
    if parent is not None:
        parent_capture = PilotParentIdentityCapture(
            parent,
            payloads[_PARENT_STATUS],
            payloads[_PARENT_STAT_BEFORE],
            payloads[_PARENT_CGROUP],
            payloads[_PARENT_EXECUTABLE],
            payloads[_PARENT_STAT_AFTER],
        )
    capture = PilotHarnessLinuxJobVerificationCapture(
        local_node_name=local_node,
        local_boot_id=local_boot,
        command_argv=argv,
        command_stdout=payloads[_STDOUT],
        command_stderr=payloads[_STDERR],
        scheduler=scheduler,
        process=process,
        process_status=payloads.get(_STATUS),
        process_stat_before=payloads.get(_STAT_BEFORE),
        process_cgroup=payloads.get(_CGROUP),
        process_stat_after=payloads.get(_STAT_AFTER),
        result=result,
        parent_identity=parent_capture,
    )
    _validate_capture(plan, expected_ready, capture)
    if manifest["disposition"] != result.disposition.value or manifest["local_node_name"] != local_node:
        raise PilotHarnessJobVerificationEvidenceStoreError(
            "manifest summary disagrees with verification"
        )
    return VerifiedPilotHarnessJobVerificationEvidence(
        capture=capture,
        manifest_sha256=hashlib.sha256(manifest_payload).hexdigest(),
    )
