"""Pure verification of one explicit Slurm step in the identity pilot."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import PurePosixPath

from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord


class PilotHarnessStepVerificationError(ValueError):
    """Raised when a step-verification input is structurally invalid."""


class PilotHarnessStepDisposition(str, enum.Enum):
    STEP_VERIFIED = "step-verified"
    REJECTED = "rejected"


class PilotHarnessStepVerificationFailure(str, enum.Enum):
    JOB_RECORD_TYPE_MISMATCH = "job-record-type-mismatch"
    STEP_RECORD_TYPE_MISMATCH = "step-record-type-mismatch"
    STEP_RUN_MISMATCH = "step-run-mismatch"
    STEP_WRITER_SUBJECT_MISMATCH = "step-writer-subject-mismatch"
    STEP_JOB_MISMATCH = "step-job-mismatch"
    STEP_CLUSTER_MISMATCH = "step-cluster-mismatch"
    STEP_NODE_MISMATCH = "step-node-mismatch"
    STEP_LOCAL_BOOT_MISMATCH = "step-local-boot-mismatch"
    STEP_JOB_CGROUP_ROOT_MISMATCH = "step-job-cgroup-root-mismatch"
    SCHEDULER_CLUSTER_MISMATCH = "scheduler-cluster-mismatch"
    SCHEDULER_JOB_MISMATCH = "scheduler-job-mismatch"
    SCHEDULER_STEP_MISMATCH = "scheduler-step-mismatch"
    SCHEDULER_NODE_MISMATCH = "scheduler-node-mismatch"
    SCHEDULER_STEP_NOT_RUNNING = "scheduler-step-not-running"
    PROCESS_NOT_OBSERVED = "process-not-observed"
    PROCESS_PID_MISMATCH = "process-pid-mismatch"
    PROCESS_UID_MISMATCH = "process-uid-mismatch"
    PROCESS_START_MISMATCH = "process-start-mismatch"
    PROCESS_CGROUP_PATH_MISMATCH = "process-cgroup-path-mismatch"
    PROCESS_CGROUP_ID_MISMATCH = "process-cgroup-id-mismatch"


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotHarnessStepVerificationError(
            f"{field} must be a positive integer"
        )


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise PilotHarnessStepVerificationError(f"{field} must be non-empty text")


def _tokens(value: object, field: str) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or any(not isinstance(item, str) or not item for item in value)
    ):
        raise PilotHarnessStepVerificationError(
            f"{field} must be a non-empty tuple of non-empty text"
        )


@dataclass(frozen=True)
class PilotHarnessStepSchedulerObservation:
    cluster_name: str
    job_id: int
    step_id: str
    node_names: tuple[str, ...]
    native_states: tuple[str, ...]

    def __post_init__(self) -> None:
        _text(self.cluster_name, "cluster_name")
        _positive(self.job_id, "job_id")
        _text(self.step_id, "step_id")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise PilotHarnessStepVerificationError(
                "step_id must belong to job_id"
            )
        _tokens(self.node_names, "node_names")
        if self.node_names != tuple(sorted(set(self.node_names))):
            raise PilotHarnessStepVerificationError(
                "node_names must be sorted and unique"
            )
        _tokens(self.native_states, "native_states")


@dataclass(frozen=True)
class PilotHarnessStepProcessObservation:
    pid: int
    user_ids: tuple[int, int, int, int]
    process_start_ticks: int
    cgroup_path: str
    cgroup_id: int

    def __post_init__(self) -> None:
        _positive(self.pid, "pid")
        if not isinstance(self.user_ids, tuple) or len(self.user_ids) != 4:
            raise PilotHarnessStepVerificationError(
                "user_ids must contain real, effective, saved, and filesystem UIDs"
            )
        for user_id in self.user_ids:
            _positive(user_id, "user_ids")
        _positive(self.process_start_ticks, "process_start_ticks")
        _text(self.cgroup_path, "cgroup_path")
        if not self.cgroup_path.startswith("/") or ".." in PurePosixPath(
            self.cgroup_path
        ).parts:
            raise PilotHarnessStepVerificationError(
                "cgroup_path must be an absolute canonical path"
            )
        _positive(self.cgroup_id, "cgroup_id")


@dataclass(frozen=True)
class PilotHarnessStepVerificationResult:
    disposition: PilotHarnessStepDisposition
    failures: tuple[PilotHarnessStepVerificationFailure, ...]
    job_id: int
    step_id: str
    verified_job_uid: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, PilotHarnessStepDisposition):
            raise PilotHarnessStepVerificationError("disposition is invalid")
        if not isinstance(self.failures, tuple) or any(
            not isinstance(item, PilotHarnessStepVerificationFailure)
            for item in self.failures
        ):
            raise PilotHarnessStepVerificationError("failures are invalid")
        rejected = self.disposition is PilotHarnessStepDisposition.REJECTED
        if rejected != bool(self.failures):
            raise PilotHarnessStepVerificationError(
                "only rejected results may contain failures"
            )
        _positive(self.job_id, "job_id")
        _text(self.step_id, "step_id")
        if self.verified_job_uid is not None:
            _positive(self.verified_job_uid, "verified_job_uid")
        if not rejected and self.verified_job_uid is None:
            raise PilotHarnessStepVerificationError(
                "verified result requires the job UID"
            )


def _job_cgroup_root(path: str, job_id: int) -> PurePosixPath | None:
    parsed = PurePosixPath(path)
    marker = f"job_{job_id}"
    indices = [index for index, value in enumerate(parsed.parts) if value == marker]
    if len(indices) != 1:
        return None
    return PurePosixPath(*parsed.parts[: indices[0] + 1])


def evaluate_pilot_harness_step(
    *,
    job_ready: PilotBarrierRecord,
    step_ready: PilotBarrierRecord,
    scheduler: PilotHarnessStepSchedulerObservation,
    process: PilotHarnessStepProcessObservation | None,
    expected_cluster_name: str,
    verified_job_uid: int,
    local_node_name: str,
    local_boot_id: str,
) -> PilotHarnessStepVerificationResult:
    """Compare the step claim with scheduler, process, and verified-job facts."""

    if not isinstance(job_ready, PilotBarrierRecord):
        raise TypeError("job_ready must be a PilotBarrierRecord")
    if not isinstance(step_ready, PilotBarrierRecord):
        raise TypeError("step_ready must be a PilotBarrierRecord")
    if not isinstance(scheduler, PilotHarnessStepSchedulerObservation):
        raise TypeError("scheduler must be a step scheduler observation")
    if process is not None and not isinstance(
        process, PilotHarnessStepProcessObservation
    ):
        raise TypeError("process must be a step process observation or None")
    _text(expected_cluster_name, "expected_cluster_name")
    _positive(verified_job_uid, "verified_job_uid")
    _text(local_node_name, "local_node_name")
    _text(local_boot_id, "local_boot_id")

    job_subject = job_ready.subject
    step_subject = step_ready.subject
    writer = step_ready.writer
    step_id = step_subject.step_id or f"{step_subject.job_id}.invalid"
    failures: list[PilotHarnessStepVerificationFailure] = []

    if job_ready.record_type is not BarrierRecordType.JOB_READY:
        failures.append(PilotHarnessStepVerificationFailure.JOB_RECORD_TYPE_MISMATCH)
    if step_ready.record_type is not BarrierRecordType.STEP_READY:
        failures.append(PilotHarnessStepVerificationFailure.STEP_RECORD_TYPE_MISMATCH)
    if (
        step_ready.run_id != job_ready.run_id
        or step_ready.nonce != job_ready.nonce
    ):
        failures.append(PilotHarnessStepVerificationFailure.STEP_RUN_MISMATCH)
    if (
        writer.host_name != step_subject.node_name
        or writer.boot_id != step_subject.boot_id
        or writer.pid != step_subject.pid
        or writer.process_start_ticks != step_subject.process_start_ticks
    ):
        failures.append(
            PilotHarnessStepVerificationFailure.STEP_WRITER_SUBJECT_MISMATCH
        )
    if step_subject.job_id != job_subject.job_id:
        failures.append(PilotHarnessStepVerificationFailure.STEP_JOB_MISMATCH)
    if (
        job_subject.cluster_name != expected_cluster_name
        or step_subject.cluster_name != expected_cluster_name
    ):
        failures.append(PilotHarnessStepVerificationFailure.STEP_CLUSTER_MISMATCH)
    if (
        step_subject.node_name != job_subject.node_name
        or step_subject.node_name != local_node_name
    ):
        failures.append(PilotHarnessStepVerificationFailure.STEP_NODE_MISMATCH)
    if step_subject.boot_id != local_boot_id:
        failures.append(
            PilotHarnessStepVerificationFailure.STEP_LOCAL_BOOT_MISMATCH
        )
    job_root = _job_cgroup_root(job_subject.cgroup_path, job_subject.job_id)
    step_root = _job_cgroup_root(step_subject.cgroup_path, step_subject.job_id)
    if job_root is None or step_root is None or job_root != step_root:
        failures.append(
            PilotHarnessStepVerificationFailure.STEP_JOB_CGROUP_ROOT_MISMATCH
        )

    if scheduler.cluster_name != expected_cluster_name:
        failures.append(
            PilotHarnessStepVerificationFailure.SCHEDULER_CLUSTER_MISMATCH
        )
    if scheduler.job_id != job_subject.job_id:
        failures.append(PilotHarnessStepVerificationFailure.SCHEDULER_JOB_MISMATCH)
    if scheduler.step_id != step_id:
        failures.append(PilotHarnessStepVerificationFailure.SCHEDULER_STEP_MISMATCH)
    if scheduler.node_names != (step_subject.node_name,):
        failures.append(PilotHarnessStepVerificationFailure.SCHEDULER_NODE_MISMATCH)
    if "RUNNING" not in scheduler.native_states:
        failures.append(
            PilotHarnessStepVerificationFailure.SCHEDULER_STEP_NOT_RUNNING
        )

    if process is None:
        failures.append(PilotHarnessStepVerificationFailure.PROCESS_NOT_OBSERVED)
    else:
        if process.pid != step_subject.pid:
            failures.append(PilotHarnessStepVerificationFailure.PROCESS_PID_MISMATCH)
        if process.user_ids != (verified_job_uid,) * 4:
            failures.append(PilotHarnessStepVerificationFailure.PROCESS_UID_MISMATCH)
        if process.process_start_ticks != step_subject.process_start_ticks:
            failures.append(PilotHarnessStepVerificationFailure.PROCESS_START_MISMATCH)
        if process.cgroup_path != step_subject.cgroup_path:
            failures.append(
                PilotHarnessStepVerificationFailure.PROCESS_CGROUP_PATH_MISMATCH
            )
        if process.cgroup_id != step_subject.cgroup_id:
            failures.append(
                PilotHarnessStepVerificationFailure.PROCESS_CGROUP_ID_MISMATCH
            )

    if failures:
        return PilotHarnessStepVerificationResult(
            PilotHarnessStepDisposition.REJECTED,
            tuple(failures),
            step_subject.job_id,
            step_id,
            None,
        )
    return PilotHarnessStepVerificationResult(
        PilotHarnessStepDisposition.STEP_VERIFIED,
        (),
        step_subject.job_id,
        step_id,
        verified_job_uid,
    )
