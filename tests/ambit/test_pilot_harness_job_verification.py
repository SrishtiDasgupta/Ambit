from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_harness_job_verification import (
    PilotHarnessJobDisposition,
    PilotHarnessJobProcessObservation,
    PilotHarnessJobSchedulerObservation,
    PilotHarnessJobVerificationFailure,
    evaluate_pilot_harness_job,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)


RUN_ID = "pilot-job-verification-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
JOB_ID = 14130
SUBMITTER_UID = 39_200_065
ALLOCATED_NODE = "white-lion-node3"
REMOTE_NODE = "white-lion-node4"
PID = 17_001
START_TICKS = 987_654
CGROUP_PATH = "/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0"
CGROUP_ID = 20_273
_DEFAULT_PROCESS = object()


def job_ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(
        role=BarrierWriterRole.BATCH_GATE,
        host_name=ALLOCATED_NODE,
        boot_id=BOOT,
        pid=PID,
        process_start_ticks=START_TICKS,
    )
    subject = BarrierSubjectIdentity(
        cluster_name="white-lion",
        job_id=JOB_ID,
        step_id=None,
        node_name=ALLOCATED_NODE,
        boot_id=BOOT,
        pid=PID,
        process_start_ticks=START_TICKS,
        cgroup_path=CGROUP_PATH,
        cgroup_id=CGROUP_ID,
    )
    return PilotBarrierRecord(
        run_id=RUN_ID,
        nonce=NONCE,
        record_type=BarrierRecordType.JOB_READY,
        created_at_utc=datetime(2026, 10, 5, 15, 0, tzinfo=timezone.utc),
        writer=writer,
        subject=subject,
    )


def scheduler() -> PilotHarnessJobSchedulerObservation:
    return PilotHarnessJobSchedulerObservation(
        cluster_name="white-lion",
        job_id=JOB_ID,
        user_id=SUBMITTER_UID,
        node_names=(ALLOCATED_NODE,),
        native_states=("RUNNING",),
    )


def process() -> PilotHarnessJobProcessObservation:
    return PilotHarnessJobProcessObservation(
        pid=PID,
        user_ids=(SUBMITTER_UID,) * 4,
        process_start_ticks=START_TICKS,
        cgroup_path=CGROUP_PATH,
        cgroup_id=CGROUP_ID,
    )


def evaluate(
    *,
    local_node_name: str = ALLOCATED_NODE,
    local_boot_id: str = BOOT,
    ready: PilotBarrierRecord | None = None,
    scheduler_observation: PilotHarnessJobSchedulerObservation | None = None,
    process_observation: PilotHarnessJobProcessObservation | None | object = _DEFAULT_PROCESS,
):
    return evaluate_pilot_harness_job(
        ready=job_ready() if ready is None else ready,
        scheduler=scheduler() if scheduler_observation is None else scheduler_observation,
        process=(
            process()
            if process_observation is _DEFAULT_PROCESS
            else process_observation
        ),
        expected_cluster_name="white-lion",
        expected_submitter_uid=SUBMITTER_UID,
        eligible_nodes=(ALLOCATED_NODE, REMOTE_NODE),
        local_node_name=local_node_name,
        local_boot_id=local_boot_id,
    )


def test_allocated_node_requires_scheduler_and_proc_agreement() -> None:
    result = evaluate()

    assert result.disposition is PilotHarnessJobDisposition.JOB_VERIFIED
    assert result.failures == ()
    assert result.job_id == JOB_ID
    assert result.allocated_node == ALLOCATED_NODE
    assert result.verified_job_uid == SUBMITTER_UID


def test_other_eligible_node_exits_only_after_scheduler_confirms_placement() -> None:
    result = evaluate(local_node_name=REMOTE_NODE, process_observation=None)

    assert result.disposition is PilotHarnessJobDisposition.NOT_ALLOCATED
    assert result.failures == ()
    assert result.job_id == JOB_ID
    assert result.allocated_node == ALLOCATED_NODE
    assert result.verified_job_uid == SUBMITTER_UID


@pytest.mark.parametrize("terminal_state", ("COMPLETING", "COMPLETED"))
def test_other_node_accepts_verified_placement_after_a_short_job_finishes(
    terminal_state: str,
) -> None:
    result = evaluate(
        local_node_name=REMOTE_NODE,
        scheduler_observation=replace(
            scheduler(), native_states=(terminal_state,)
        ),
        process_observation=None,
    )

    assert result.disposition is PilotHarnessJobDisposition.NOT_ALLOCATED
    assert result.failures == ()
    assert result.verified_job_uid == SUBMITTER_UID


def test_allocated_node_still_requires_a_running_scheduler_state() -> None:
    result = evaluate(
        scheduler_observation=replace(
            scheduler(), native_states=("COMPLETED",)
        )
    )

    assert result.disposition is PilotHarnessJobDisposition.REJECTED
    assert result.failures == (
        PilotHarnessJobVerificationFailure.SCHEDULER_JOB_NOT_RUNNING,
    )


@pytest.mark.parametrize(
    ("changed_scheduler", "failure"),
    (
        (
            replace(scheduler(), cluster_name="other-cluster"),
            PilotHarnessJobVerificationFailure.SCHEDULER_CLUSTER_MISMATCH,
        ),
        (
            replace(scheduler(), job_id=JOB_ID + 1),
            PilotHarnessJobVerificationFailure.SCHEDULER_JOB_MISMATCH,
        ),
        (
            replace(scheduler(), user_id=SUBMITTER_UID + 1),
            PilotHarnessJobVerificationFailure.SCHEDULER_UID_MISMATCH,
        ),
        (
            replace(scheduler(), node_names=(REMOTE_NODE,)),
            PilotHarnessJobVerificationFailure.SCHEDULER_NODE_MISMATCH,
        ),
        (
            replace(scheduler(), native_states=("PENDING",)),
            PilotHarnessJobVerificationFailure.SCHEDULER_JOB_NOT_RUNNING,
        ),
    ),
)
def test_scheduler_disagreement_fails_on_every_node(
    changed_scheduler: PilotHarnessJobSchedulerObservation,
    failure: PilotHarnessJobVerificationFailure,
) -> None:
    allocated = evaluate(scheduler_observation=changed_scheduler)
    remote = evaluate(
        local_node_name=REMOTE_NODE,
        scheduler_observation=changed_scheduler,
        process_observation=None,
    )

    assert allocated.disposition is PilotHarnessJobDisposition.REJECTED
    assert remote.disposition is PilotHarnessJobDisposition.REJECTED
    assert failure in allocated.failures
    assert failure in remote.failures


@pytest.mark.parametrize(
    ("changed_process", "failure"),
    (
        (
            replace(process(), pid=PID + 1),
            PilotHarnessJobVerificationFailure.PROCESS_PID_MISMATCH,
        ),
        (
            replace(
                process(),
                user_ids=(
                    SUBMITTER_UID,
                    SUBMITTER_UID,
                    SUBMITTER_UID + 1,
                    SUBMITTER_UID,
                ),
            ),
            PilotHarnessJobVerificationFailure.PROCESS_UID_MISMATCH,
        ),
        (
            replace(process(), process_start_ticks=START_TICKS + 1),
            PilotHarnessJobVerificationFailure.PROCESS_START_MISMATCH,
        ),
        (
            replace(process(), cgroup_path=CGROUP_PATH + "/wrong"),
            PilotHarnessJobVerificationFailure.PROCESS_CGROUP_PATH_MISMATCH,
        ),
        (
            replace(process(), cgroup_id=CGROUP_ID + 1),
            PilotHarnessJobVerificationFailure.PROCESS_CGROUP_ID_MISMATCH,
        ),
    ),
)
def test_allocated_node_rejects_process_identity_disagreement(
    changed_process: PilotHarnessJobProcessObservation,
    failure: PilotHarnessJobVerificationFailure,
) -> None:
    result = evaluate(process_observation=changed_process)

    assert result.disposition is PilotHarnessJobDisposition.REJECTED
    assert failure in result.failures


def test_allocated_node_requires_process_observation() -> None:
    result = evaluate_pilot_harness_job(
        ready=job_ready(),
        scheduler=scheduler(),
        process=None,
        expected_cluster_name="white-lion",
        expected_submitter_uid=SUBMITTER_UID,
        eligible_nodes=(ALLOCATED_NODE, REMOTE_NODE),
        local_node_name=ALLOCATED_NODE,
        local_boot_id=BOOT,
    )

    assert result.disposition is PilotHarnessJobDisposition.REJECTED
    assert result.failures == (
        PilotHarnessJobVerificationFailure.PROCESS_NOT_OBSERVED,
    )


def test_ready_record_identity_must_be_self_consistent_and_expected() -> None:
    inconsistent = replace(
        job_ready(),
        writer=replace(job_ready().writer, host_name=REMOTE_NODE),
        subject=replace(job_ready().subject, boot_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"),
    )
    result = evaluate(ready=inconsistent)

    assert result.disposition is PilotHarnessJobDisposition.REJECTED
    assert result.failures == (
        PilotHarnessJobVerificationFailure.READY_WRITER_SUBJECT_MISMATCH,
        PilotHarnessJobVerificationFailure.READY_LOCAL_BOOT_MISMATCH,
    )


def test_failures_are_complete_and_stably_ordered() -> None:
    changed_ready = replace(
        job_ready(),
        subject=replace(
            job_ready().subject,
            cluster_name="wrong-cluster",
            boot_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        ),
    )
    changed_scheduler = replace(
        scheduler(),
        cluster_name="wrong-cluster",
        job_id=JOB_ID + 1,
        user_id=SUBMITTER_UID + 1,
        node_names=(REMOTE_NODE,),
        native_states=("COMPLETED",),
    )

    first = evaluate(
        ready=changed_ready,
        scheduler_observation=changed_scheduler,
        process_observation=None,
    )
    second = evaluate(
        ready=changed_ready,
        scheduler_observation=changed_scheduler,
        process_observation=None,
    )

    assert first == second
    assert first.disposition is PilotHarnessJobDisposition.REJECTED
    assert first.failures == (
        PilotHarnessJobVerificationFailure.READY_WRITER_SUBJECT_MISMATCH,
        PilotHarnessJobVerificationFailure.READY_CLUSTER_MISMATCH,
        PilotHarnessJobVerificationFailure.READY_LOCAL_BOOT_MISMATCH,
        PilotHarnessJobVerificationFailure.SCHEDULER_CLUSTER_MISMATCH,
        PilotHarnessJobVerificationFailure.SCHEDULER_JOB_MISMATCH,
        PilotHarnessJobVerificationFailure.SCHEDULER_UID_MISMATCH,
        PilotHarnessJobVerificationFailure.SCHEDULER_NODE_MISMATCH,
        PilotHarnessJobVerificationFailure.SCHEDULER_JOB_NOT_RUNNING,
        PilotHarnessJobVerificationFailure.PROCESS_NOT_OBSERVED,
    )


def test_job_verification_contract_is_public() -> None:
    import src.ambit as ambit

    assert ambit.evaluate_pilot_harness_job is evaluate_pilot_harness_job
    assert ambit.PilotHarnessJobDisposition is PilotHarnessJobDisposition
    assert "evaluate_pilot_harness_job" in ambit.__all__
