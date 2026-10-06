"""Pure completion decision for the deterministic identity pilot workload."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_csv_summary import (
    PilotCsvSummaryValidationDisposition,
    PilotCsvSummaryValidationResult,
)
from .schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from .schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmNormalizedSnapshot,
    SlurmStepKind,
)
from .schemas.slurm_snapshot import SlurmSnapshotKind


class PilotHarnessWorkloadCompletionDisposition(str, enum.Enum):
    VERIFIED = "verified"
    REJECTED = "rejected"


class PilotHarnessWorkloadCompletionFailure(str, enum.Enum):
    RELEASE_IDENTITY_MISMATCH = "release-identity-mismatch"
    RUN_ID_MISMATCH = "run-id-mismatch"
    SOURCE_KIND_INVALID = "source-kind-invalid"
    JOB_ID_MISMATCH = "job-id-mismatch"
    CLUSTER_MISMATCH = "cluster-mismatch"
    JOB_NODE_MISMATCH = "job-node-mismatch"
    JOB_NOT_COMPLETED = "job-not-completed"
    JOB_EXIT_FAILED = "job-exit-failed"
    STEP_MISSING = "step-missing"
    STEP_AMBIGUOUS = "step-ambiguous"
    STEP_KIND_INVALID = "step-kind-invalid"
    STEP_NODE_MISMATCH = "step-node-mismatch"
    STEP_NOT_COMPLETED = "step-not-completed"
    STEP_EXIT_FAILED = "step-exit-failed"
    TASK_VALIDATION_FAILED = "task-validation-failed"


@dataclass(frozen=True)
class PilotHarnessWorkloadCompletionResult:
    disposition: PilotHarnessWorkloadCompletionDisposition
    failures: tuple[PilotHarnessWorkloadCompletionFailure, ...]
    job_id: int
    step_id: str
    accounting_stdout_sha256: str
    task_output_sha256: str | None

    def __post_init__(self) -> None:
        verified = (
            self.disposition
            is PilotHarnessWorkloadCompletionDisposition.VERIFIED
        )
        if verified != (not self.failures):
            raise ValueError("workload completion disposition conflicts with failures")


def _successful_exit(value: SlurmExitObservation | None) -> bool:
    return (
        value is not None
        and value.native_statuses == ("SUCCESS",)
        and value.return_code == 0
        and value.signal_id is None
        and value.signal_name is None
    )


def evaluate_pilot_harness_workload_completion(
    plan: PilotHarnessDeploymentPlan,
    step_ready: PilotBarrierRecord,
    workload_release: PilotBarrierRecord,
    released: PilotHarnessTransition,
    final_accounting: SlurmNormalizedSnapshot,
    task_validation: PilotCsvSummaryValidationResult,
) -> PilotHarnessWorkloadCompletionResult:
    """Require exact successful Slurm completion and exact task output."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(step_ready, PilotBarrierRecord):
        raise TypeError("step_ready must be a PilotBarrierRecord")
    if not isinstance(workload_release, PilotBarrierRecord):
        raise TypeError("workload_release must be a PilotBarrierRecord")
    if not isinstance(released, PilotHarnessTransition):
        raise TypeError("released must be a PilotHarnessTransition")
    if not isinstance(final_accounting, SlurmNormalizedSnapshot):
        raise TypeError("final_accounting must be a SlurmNormalizedSnapshot")
    if not isinstance(task_validation, PilotCsvSummaryValidationResult):
        raise TypeError(
            "task_validation must be a PilotCsvSummaryValidationResult"
        )

    failures: list[PilotHarnessWorkloadCompletionFailure] = []
    subject = step_ready.subject
    release_matches = (
        step_ready.record_type is BarrierRecordType.STEP_READY
        and workload_release.record_type is BarrierRecordType.WORKLOAD_RELEASE
        and workload_release.subject == subject
        and workload_release.workload_binding is not None
        and released.phase is PilotHarnessPhase.WORKLOAD_RELEASED
        and released.plan_sha256 == pilot_harness_deployment_plan_sha256(plan)
        and released.job_id == subject.job_id
        and released.step_id == subject.step_id
        and released.node_name == subject.node_name
        and released.verified_job_uid == plan.expected_submitter_uid
        and released.publication_fs_uid == plan.expected_submitter_uid
        and released.step_verification_sha256 is not None
        and released.collector_context_sha256 is not None
    )
    if not release_matches:
        failures.append(
            PilotHarnessWorkloadCompletionFailure.RELEASE_IDENTITY_MISMATCH
        )

    if not (
        plan.run_id
        == step_ready.run_id
        == workload_release.run_id
        == released.run_id
        == final_accounting.run_id
    ) or not (
        plan.nonce
        == step_ready.nonce
        == workload_release.nonce
        == released.nonce
    ):
        failures.append(PilotHarnessWorkloadCompletionFailure.RUN_ID_MISMATCH)

    if final_accounting.source_kind is not SlurmSnapshotKind.FINAL_ACCOUNTING:
        failures.append(PilotHarnessWorkloadCompletionFailure.SOURCE_KIND_INVALID)

    job = final_accounting.job
    if job is None or job.identity.locator.job_id != subject.job_id:
        failures.append(PilotHarnessWorkloadCompletionFailure.JOB_ID_MISMATCH)
    if job is None or job.identity.locator.cluster_name != plan.cluster_name:
        failures.append(PilotHarnessWorkloadCompletionFailure.CLUSTER_MISMATCH)
    if (
        job is None
        or job.node_expression != subject.node_name
        or job.declared_node_count != 1
    ):
        failures.append(PilotHarnessWorkloadCompletionFailure.JOB_NODE_MISMATCH)
    if job is None or job.native_states != ("COMPLETED",):
        failures.append(PilotHarnessWorkloadCompletionFailure.JOB_NOT_COMPLETED)
    if job is None or not _successful_exit(job.exit_observation):
        failures.append(PilotHarnessWorkloadCompletionFailure.JOB_EXIT_FAILED)

    matches = tuple(
        step for step in final_accounting.steps if step.step_id == subject.step_id
    )
    if not matches:
        failures.append(PilotHarnessWorkloadCompletionFailure.STEP_MISSING)
    elif len(matches) > 1:
        failures.append(PilotHarnessWorkloadCompletionFailure.STEP_AMBIGUOUS)
    else:
        step = matches[0]
        if step.step_kind is not SlurmStepKind.NUMERIC:
            failures.append(PilotHarnessWorkloadCompletionFailure.STEP_KIND_INVALID)
        if (
            step.parent_job_locator != job.identity.locator
            if job is not None
            else True
        ) or (
            step.node_expression != subject.node_name
            or step.node_names != (subject.node_name,)
        ):
            failures.append(PilotHarnessWorkloadCompletionFailure.STEP_NODE_MISMATCH)
        if step.native_states != ("COMPLETED",):
            failures.append(PilotHarnessWorkloadCompletionFailure.STEP_NOT_COMPLETED)
        if not _successful_exit(step.exit_observation):
            failures.append(PilotHarnessWorkloadCompletionFailure.STEP_EXIT_FAILED)

    if (
        task_validation.disposition
        is not PilotCsvSummaryValidationDisposition.PASS
    ):
        failures.append(
            PilotHarnessWorkloadCompletionFailure.TASK_VALIDATION_FAILED
        )

    return PilotHarnessWorkloadCompletionResult(
        PilotHarnessWorkloadCompletionDisposition.VERIFIED
        if not failures
        else PilotHarnessWorkloadCompletionDisposition.REJECTED,
        tuple(failures),
        subject.job_id,
        subject.step_id or "",
        final_accounting.source_stdout_sha256,
        task_validation.observed_output_sha256,
    )
