from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.pilot_harness_step_verification import (
    PilotHarnessStepDisposition,
    PilotHarnessStepProcessObservation,
    PilotHarnessStepSchedulerObservation,
    PilotHarnessStepVerificationFailure,
    evaluate_pilot_harness_step,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)


RUN_ID = "pilot-step-verification-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB_ID = 14140
STEP_ID = f"{JOB_ID}.0"
UID = 39_200_065
JOB_PID = 17_001
STEP_PID = 17_101
JOB_START = 987_654
STEP_START = 987_777
JOB_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_batch/user/task_0"
STEP_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0/user/task_0"
JOB_CGROUP_ID = 20_273
STEP_CGROUP_ID = 20_301
NOW = datetime(2026, 10, 6, 10, tzinfo=timezone.utc)


def job_ready() -> PilotBarrierRecord:
    identity = BarrierWriterIdentity(
        BarrierWriterRole.BATCH_GATE,
        NODE,
        BOOT,
        JOB_PID,
        JOB_START,
    )
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.JOB_READY,
        NOW,
        identity,
        BarrierSubjectIdentity(
            "white-lion",
            JOB_ID,
            None,
            NODE,
            BOOT,
            JOB_PID,
            JOB_START,
            JOB_CGROUP,
            JOB_CGROUP_ID,
        ),
    )


def step_ready() -> PilotBarrierRecord:
    identity = BarrierWriterIdentity(
        BarrierWriterRole.STEP_GATE,
        NODE,
        BOOT,
        STEP_PID,
        STEP_START,
    )
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.STEP_READY,
        NOW,
        identity,
        BarrierSubjectIdentity(
            "white-lion",
            JOB_ID,
            STEP_ID,
            NODE,
            BOOT,
            STEP_PID,
            STEP_START,
            STEP_CGROUP,
            STEP_CGROUP_ID,
        ),
    )


def scheduler() -> PilotHarnessStepSchedulerObservation:
    return PilotHarnessStepSchedulerObservation(
        cluster_name="white-lion",
        job_id=JOB_ID,
        step_id=STEP_ID,
        node_names=(NODE,),
        native_states=("RUNNING",),
    )


def process() -> PilotHarnessStepProcessObservation:
    return PilotHarnessStepProcessObservation(
        pid=STEP_PID,
        user_ids=(UID,) * 4,
        process_start_ticks=STEP_START,
        cgroup_path=STEP_CGROUP,
        cgroup_id=STEP_CGROUP_ID,
    )


def evaluate(
    *,
    job: PilotBarrierRecord | None = None,
    step: PilotBarrierRecord | None = None,
    scheduler_observation: PilotHarnessStepSchedulerObservation | None = None,
    process_observation: PilotHarnessStepProcessObservation | None = None,
):
    return evaluate_pilot_harness_step(
        job_ready=job_ready() if job is None else job,
        step_ready=step_ready() if step is None else step,
        scheduler=scheduler() if scheduler_observation is None else scheduler_observation,
        process=process() if process_observation is None else process_observation,
        expected_cluster_name="white-lion",
        verified_job_uid=UID,
        local_node_name=NODE,
        local_boot_id=BOOT,
    )


def test_step_requires_scheduler_proc_and_same_job_cgroup_root() -> None:
    result = evaluate()

    assert result.disposition is PilotHarnessStepDisposition.STEP_VERIFIED
    assert result.failures == ()
    assert result.job_id == JOB_ID
    assert result.step_id == STEP_ID
    assert result.verified_job_uid == UID


@pytest.mark.parametrize(
    ("changed", "failure"),
    (
        (
            replace(scheduler(), cluster_name="other"),
            PilotHarnessStepVerificationFailure.SCHEDULER_CLUSTER_MISMATCH,
        ),
        (
            replace(scheduler(), step_id=f"{JOB_ID}.1"),
            PilotHarnessStepVerificationFailure.SCHEDULER_STEP_MISMATCH,
        ),
        (
            replace(scheduler(), node_names=("white-lion-node4",)),
            PilotHarnessStepVerificationFailure.SCHEDULER_NODE_MISMATCH,
        ),
        (
            replace(scheduler(), native_states=("COMPLETED",)),
            PilotHarnessStepVerificationFailure.SCHEDULER_STEP_NOT_RUNNING,
        ),
    ),
)
def test_scheduler_disagreement_is_rejected(changed, failure) -> None:
    result = evaluate(scheduler_observation=changed)

    assert result.disposition is PilotHarnessStepDisposition.REJECTED
    assert failure in result.failures


def test_step_ready_must_remain_bound_to_verified_job_and_local_node() -> None:
    wrong_root = replace(
        step_ready(),
        subject=replace(
            step_ready().subject,
            cgroup_path=f"/system.slice/slurmstepd.scope/job_{JOB_ID + 1}/step_0/user/task_0",
        ),
    )
    result = evaluate(step=wrong_root)

    assert result.disposition is PilotHarnessStepDisposition.REJECTED
    assert result.failures == (
        PilotHarnessStepVerificationFailure.STEP_JOB_CGROUP_ROOT_MISMATCH,
        PilotHarnessStepVerificationFailure.PROCESS_CGROUP_PATH_MISMATCH,
    )


@pytest.mark.parametrize(
    ("changed", "failure"),
    (
        (
            replace(process(), user_ids=(UID, UID, UID + 1, UID)),
            PilotHarnessStepVerificationFailure.PROCESS_UID_MISMATCH,
        ),
        (
            replace(process(), process_start_ticks=STEP_START + 1),
            PilotHarnessStepVerificationFailure.PROCESS_START_MISMATCH,
        ),
        (
            replace(process(), cgroup_path=STEP_CGROUP + "/wrong"),
            PilotHarnessStepVerificationFailure.PROCESS_CGROUP_PATH_MISMATCH,
        ),
        (
            replace(process(), cgroup_id=STEP_CGROUP_ID + 1),
            PilotHarnessStepVerificationFailure.PROCESS_CGROUP_ID_MISMATCH,
        ),
    ),
)
def test_step_process_disagreement_is_rejected(changed, failure) -> None:
    result = evaluate(process_observation=changed)

    assert result.disposition is PilotHarnessStepDisposition.REJECTED
    assert failure in result.failures


def test_failures_are_complete_and_stably_ordered() -> None:
    changed_step = replace(
        step_ready(),
        subject=replace(
            step_ready().subject,
            cluster_name="other",
            node_name="white-lion-node4",
            boot_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        ),
    )
    changed_scheduler = replace(
        scheduler(),
        cluster_name="other",
        job_id=JOB_ID + 1,
        step_id=f"{JOB_ID + 1}.0",
        node_names=("white-lion-node4",),
        native_states=("COMPLETED",),
    )
    first = evaluate(step=changed_step, scheduler_observation=changed_scheduler)
    second = evaluate(step=changed_step, scheduler_observation=changed_scheduler)

    assert first == second
    assert first.disposition is PilotHarnessStepDisposition.REJECTED
    assert first.failures == (
        PilotHarnessStepVerificationFailure.STEP_WRITER_SUBJECT_MISMATCH,
        PilotHarnessStepVerificationFailure.STEP_CLUSTER_MISMATCH,
        PilotHarnessStepVerificationFailure.STEP_NODE_MISMATCH,
        PilotHarnessStepVerificationFailure.STEP_LOCAL_BOOT_MISMATCH,
        PilotHarnessStepVerificationFailure.SCHEDULER_CLUSTER_MISMATCH,
        PilotHarnessStepVerificationFailure.SCHEDULER_JOB_MISMATCH,
        PilotHarnessStepVerificationFailure.SCHEDULER_STEP_MISMATCH,
        PilotHarnessStepVerificationFailure.SCHEDULER_STEP_NOT_RUNNING,
    )


def test_public_package_exports_step_verification_contract() -> None:
    import src.ambit as ambit

    expected = {
        "PilotHarnessStepDisposition",
        "PilotHarnessStepProcessObservation",
        "PilotHarnessStepSchedulerObservation",
        "PilotHarnessStepVerificationError",
        "PilotHarnessStepVerificationFailure",
        "PilotHarnessStepVerificationResult",
        "evaluate_pilot_harness_step",
    }

    assert expected <= set(ambit.__all__)
