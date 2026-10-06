"""Pure job identity verification for the temporary pilot harness."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord


class PilotHarnessJobVerificationError(ValueError):
    """Raised when a job-verification input is structurally invalid."""


class PilotHarnessJobDisposition(str, enum.Enum):
    JOB_VERIFIED = "job-verified"
    NOT_ALLOCATED = "not-allocated"
    REJECTED = "rejected"


class PilotHarnessJobVerificationFailure(str, enum.Enum):
    READY_RECORD_TYPE_MISMATCH = "ready-record-type-mismatch"
    READY_WRITER_SUBJECT_MISMATCH = "ready-writer-subject-mismatch"
    READY_CLUSTER_MISMATCH = "ready-cluster-mismatch"
    READY_NODE_NOT_ELIGIBLE = "ready-node-not-eligible"
    READY_LOCAL_BOOT_MISMATCH = "ready-local-boot-mismatch"
    SCHEDULER_CLUSTER_MISMATCH = "scheduler-cluster-mismatch"
    SCHEDULER_JOB_MISMATCH = "scheduler-job-mismatch"
    SCHEDULER_UID_MISMATCH = "scheduler-uid-mismatch"
    SCHEDULER_NODE_MISMATCH = "scheduler-node-mismatch"
    SCHEDULER_JOB_NOT_RUNNING = "scheduler-job-not-running"
    PROCESS_NOT_OBSERVED = "process-not-observed"
    PROCESS_PID_MISMATCH = "process-pid-mismatch"
    PROCESS_UID_MISMATCH = "process-uid-mismatch"
    PROCESS_START_MISMATCH = "process-start-mismatch"
    PROCESS_CGROUP_PATH_MISMATCH = "process-cgroup-path-mismatch"
    PROCESS_CGROUP_ID_MISMATCH = "process-cgroup-id-mismatch"


_REMOTE_PLACEMENT_STATES = frozenset(("RUNNING", "COMPLETING", "COMPLETED"))


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotHarnessJobVerificationError(f"{field} must be a positive integer")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise PilotHarnessJobVerificationError(f"{field} must be non-empty text")


def _tokens(value: object, field: str) -> None:
    if (
        not isinstance(value, tuple)
        or not value
        or any(not isinstance(item, str) or not item for item in value)
    ):
        raise PilotHarnessJobVerificationError(
            f"{field} must be a non-empty tuple of non-empty text"
        )


@dataclass(frozen=True)
class PilotHarnessJobSchedulerObservation:
    cluster_name: str
    job_id: int
    user_id: int
    node_names: tuple[str, ...]
    native_states: tuple[str, ...]

    def __post_init__(self) -> None:
        _text(self.cluster_name, "cluster_name")
        _positive(self.job_id, "job_id")
        _positive(self.user_id, "user_id")
        _tokens(self.node_names, "node_names")
        if self.node_names != tuple(sorted(set(self.node_names))):
            raise PilotHarnessJobVerificationError(
                "node_names must be sorted and unique"
            )
        _tokens(self.native_states, "native_states")


@dataclass(frozen=True)
class PilotHarnessJobProcessObservation:
    pid: int
    user_ids: tuple[int, int, int, int]
    process_start_ticks: int
    cgroup_path: str
    cgroup_id: int

    def __post_init__(self) -> None:
        _positive(self.pid, "pid")
        if not isinstance(self.user_ids, tuple) or len(self.user_ids) != 4:
            raise PilotHarnessJobVerificationError(
                "user_ids must contain real, effective, saved, and filesystem UIDs"
            )
        for user_id in self.user_ids:
            _positive(user_id, "user_ids")
        _positive(self.process_start_ticks, "process_start_ticks")
        _text(self.cgroup_path, "cgroup_path")
        if not self.cgroup_path.startswith("/"):
            raise PilotHarnessJobVerificationError(
                "cgroup_path must be absolute"
            )
        _positive(self.cgroup_id, "cgroup_id")


@dataclass(frozen=True)
class PilotHarnessJobVerificationResult:
    disposition: PilotHarnessJobDisposition
    failures: tuple[PilotHarnessJobVerificationFailure, ...]
    job_id: int
    allocated_node: str
    verified_job_uid: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, PilotHarnessJobDisposition):
            raise PilotHarnessJobVerificationError("disposition is invalid")
        if not isinstance(self.failures, tuple) or any(
            not isinstance(item, PilotHarnessJobVerificationFailure)
            for item in self.failures
        ):
            raise PilotHarnessJobVerificationError("failures are invalid")
        rejected = self.disposition is PilotHarnessJobDisposition.REJECTED
        if rejected != bool(self.failures):
            raise PilotHarnessJobVerificationError(
                "only rejected results may contain failures"
            )
        _positive(self.job_id, "job_id")
        _text(self.allocated_node, "allocated_node")
        if self.verified_job_uid is not None:
            _positive(self.verified_job_uid, "verified_job_uid")
        if not rejected and self.verified_job_uid is None:
            raise PilotHarnessJobVerificationError(
                "successful results require a verified job UID"
            )


def evaluate_pilot_harness_job(
    *,
    ready: PilotBarrierRecord,
    scheduler: PilotHarnessJobSchedulerObservation,
    process: PilotHarnessJobProcessObservation | None,
    expected_cluster_name: str,
    expected_submitter_uid: int,
    eligible_nodes: tuple[str, ...],
    local_node_name: str,
    local_boot_id: str,
) -> PilotHarnessJobVerificationResult:
    """Compare independent scheduler and process facts with one job-ready claim."""

    if not isinstance(ready, PilotBarrierRecord):
        raise TypeError("ready must be a PilotBarrierRecord")
    if not isinstance(scheduler, PilotHarnessJobSchedulerObservation):
        raise TypeError("scheduler must be a PilotHarnessJobSchedulerObservation")
    if process is not None and not isinstance(
        process, PilotHarnessJobProcessObservation
    ):
        raise TypeError("process must be a process observation or None")
    _text(expected_cluster_name, "expected_cluster_name")
    _positive(expected_submitter_uid, "expected_submitter_uid")
    _tokens(eligible_nodes, "eligible_nodes")
    if eligible_nodes != tuple(sorted(set(eligible_nodes))):
        raise PilotHarnessJobVerificationError(
            "eligible_nodes must be sorted and unique"
        )
    _text(local_node_name, "local_node_name")
    _text(local_boot_id, "local_boot_id")
    if local_node_name not in eligible_nodes:
        raise PilotHarnessJobVerificationError("local node is not eligible")

    subject = ready.subject
    writer = ready.writer
    failures: list[PilotHarnessJobVerificationFailure] = []

    if ready.record_type is not BarrierRecordType.JOB_READY:
        failures.append(
            PilotHarnessJobVerificationFailure.READY_RECORD_TYPE_MISMATCH
        )
    if (
        writer.host_name != subject.node_name
        or writer.boot_id != subject.boot_id
        or writer.pid != subject.pid
        or writer.process_start_ticks != subject.process_start_ticks
    ):
        failures.append(
            PilotHarnessJobVerificationFailure.READY_WRITER_SUBJECT_MISMATCH
        )
    if subject.cluster_name != expected_cluster_name:
        failures.append(PilotHarnessJobVerificationFailure.READY_CLUSTER_MISMATCH)
    if subject.node_name not in eligible_nodes:
        failures.append(PilotHarnessJobVerificationFailure.READY_NODE_NOT_ELIGIBLE)
    allocated_here = subject.node_name == local_node_name
    if allocated_here and subject.boot_id != local_boot_id:
        failures.append(
            PilotHarnessJobVerificationFailure.READY_LOCAL_BOOT_MISMATCH
        )

    if scheduler.cluster_name != expected_cluster_name:
        failures.append(
            PilotHarnessJobVerificationFailure.SCHEDULER_CLUSTER_MISMATCH
        )
    if scheduler.job_id != subject.job_id:
        failures.append(PilotHarnessJobVerificationFailure.SCHEDULER_JOB_MISMATCH)
    if scheduler.user_id != expected_submitter_uid:
        failures.append(PilotHarnessJobVerificationFailure.SCHEDULER_UID_MISMATCH)
    if scheduler.node_names != (subject.node_name,):
        failures.append(PilotHarnessJobVerificationFailure.SCHEDULER_NODE_MISMATCH)
    scheduler_state_is_usable = (
        "RUNNING" in scheduler.native_states
        if allocated_here
        else bool(_REMOTE_PLACEMENT_STATES.intersection(scheduler.native_states))
    )
    if not scheduler_state_is_usable:
        failures.append(
            PilotHarnessJobVerificationFailure.SCHEDULER_JOB_NOT_RUNNING
        )

    if allocated_here:
        if process is None:
            failures.append(PilotHarnessJobVerificationFailure.PROCESS_NOT_OBSERVED)
        else:
            if process.pid != subject.pid:
                failures.append(
                    PilotHarnessJobVerificationFailure.PROCESS_PID_MISMATCH
                )
            if process.user_ids != (expected_submitter_uid,) * 4:
                failures.append(
                    PilotHarnessJobVerificationFailure.PROCESS_UID_MISMATCH
                )
            if process.process_start_ticks != subject.process_start_ticks:
                failures.append(
                    PilotHarnessJobVerificationFailure.PROCESS_START_MISMATCH
                )
            if process.cgroup_path != subject.cgroup_path:
                failures.append(
                    PilotHarnessJobVerificationFailure.PROCESS_CGROUP_PATH_MISMATCH
                )
            if process.cgroup_id != subject.cgroup_id:
                failures.append(
                    PilotHarnessJobVerificationFailure.PROCESS_CGROUP_ID_MISMATCH
                )

    if failures:
        return PilotHarnessJobVerificationResult(
            disposition=PilotHarnessJobDisposition.REJECTED,
            failures=tuple(failures),
            job_id=subject.job_id,
            allocated_node=subject.node_name,
            verified_job_uid=None,
        )
    return PilotHarnessJobVerificationResult(
        disposition=(
            PilotHarnessJobDisposition.JOB_VERIFIED
            if allocated_here
            else PilotHarnessJobDisposition.NOT_ALLOCATED
        ),
        failures=(),
        job_id=subject.job_id,
        allocated_node=subject.node_name,
        verified_job_uid=expected_submitter_uid,
    )
