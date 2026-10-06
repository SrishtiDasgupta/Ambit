from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionFailure,
    evaluate_pilot_harness_workload_completion,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256,
    PILOT_CSV_SUMMARY_INPUT_SHA256,
    PilotCsvSummaryValidationDisposition,
    PilotCsvSummaryValidationResult,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
    SlurmStepKind,
    SlurmStepObservation,
)
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind


NOW = datetime(2026, 10, 6, 12, tzinfo=timezone.utc)
RUN = "pilot-workload-completion-001"
NONCE = "a" * 64
NODE = "white-lion-node3"
BOOT = "292742ba-1227-4ef5-972e-12856c2032cd"
JOB = 14130
STEP = "14130.0"
UID = 39_200_065
SUCCESS = SlurmExitObservation(("SUCCESS",), 0, None, None)


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    batch = tmp_path / "pilot-batch-plan.json"
    batch.write_bytes(b"{}\n")
    return PilotHarnessDeploymentPlan(
        RUN,
        NONCE,
        "white-lion",
        UID,
        batch,
        "b" * 64,
        tmp_path / "coordination",
        tmp_path / "evidence",
        (NODE,),
        tuple(
            PilotHarnessArtifactBinding(
                role,
                Path("/opt/ambit") / role.value,
                "c" * 64,
                0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
            )
            for role in PilotHarnessArtifactRole
        ),
        100,
        120,
        600,
    )


def subject() -> BarrierSubjectIdentity:
    return BarrierSubjectIdentity(
        "white-lion",
        JOB,
        STEP,
        NODE,
        BOOT,
        52_001,
        88_001,
        f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0",
        44_001,
    )


def step_ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY,
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE, NODE, BOOT, 52_001, 88_001
        ),
        subject(),
    )


def workload_release() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.WORKLOAD_RELEASE,
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.ADMIN_HARNESS, NODE, BOOT, 40_001, 77_001
        ),
        subject(),
        workload_binding=BarrierWorkloadBinding(
            "d" * 64, ("/usr/bin/apptainer", "exec", "/opt/ambit/pilot.sif")
        ),
    )


def released(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        6,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        NOW,
        NODE,
        BOOT,
        40_001,
        77_001,
        "e" * 64,
        job_id=JOB,
        step_id=STEP,
        verified_job_uid=UID,
        publication_fs_uid=UID,
        collector_context_sha256="f" * 64,
        job_verification_sha256="1" * 64,
        step_verification_sha256="2" * 64,
    )


def accounting_step(
    *,
    step_id: str = STEP,
    state: tuple[str, ...] = ("COMPLETED",),
    exit_observation: SlurmExitObservation | None = SUCCESS,
) -> SlurmStepObservation:
    return SlurmStepObservation(
        SlurmJobLocator("white-lion", JOB),
        step_id,
        step_id.split(".", 1)[1],
        SlurmStepKind.NUMERIC,
        "apptainer",
        state,
        "batch",
        NODE,
        (NODE,),
        1,
        1,
        1_791_108_471,
        exit_observation,
        None,
    )


def accounting(
    *,
    run_id: str = RUN,
    job_state: tuple[str, ...] = ("COMPLETED",),
    job_exit: SlurmExitObservation | None = SUCCESS,
    steps: tuple[SlurmStepObservation, ...] | None = None,
) -> SlurmNormalizedSnapshot:
    locator = SlurmJobLocator("white-lion", JOB)
    job = SlurmJobObservation(
        SlurmJobIdentity(locator, 1_791_108_470),
        "ambit-identity-pilot",
        job_state,
        "batch",
        NODE,
        NODE,
        1,
        1,
        2,
        1_791_108_471,
        job_exit,
    )
    return SlurmNormalizedSnapshot(
        "final-accounting",
        run_id,
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        "3" * 64,
        NOW,
        "25.05.3",
        "data_parser/v0.0.43",
        job,
        (accounting_step(),) if steps is None else steps,
        (),
    )


def task_validation(*, passed: bool = True) -> PilotCsvSummaryValidationResult:
    return PilotCsvSummaryValidationResult(
        PilotCsvSummaryValidationDisposition.PASS
        if passed
        else PilotCsvSummaryValidationDisposition.FAIL,
        () if passed else ("output-bytes-mismatch",),
        True,
        passed,
        passed,
        passed,
        PILOT_CSV_SUMMARY_INPUT_SHA256,
        PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256 if passed else "4" * 64,
    )


def evaluate(
    deployment: PilotHarnessDeploymentPlan,
    *,
    final_accounting: SlurmNormalizedSnapshot | None = None,
    validation: PilotCsvSummaryValidationResult | None = None,
):
    return evaluate_pilot_harness_workload_completion(
        deployment,
        step_ready(),
        workload_release(),
        released(deployment),
        accounting() if final_accounting is None else final_accounting,
        task_validation() if validation is None else validation,
    )


def test_exact_successful_accounting_and_task_output_verify_completion(
    tmp_path: Path,
) -> None:
    result = evaluate(plan(tmp_path))

    assert result.disposition is PilotHarnessWorkloadCompletionDisposition.VERIFIED
    assert result.failures == ()
    assert result.job_id == JOB
    assert result.step_id == STEP
    assert result.task_output_sha256 == PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256


@pytest.mark.parametrize(
    ("case", "failure"),
    (
        ("run", PilotHarnessWorkloadCompletionFailure.RUN_ID_MISMATCH),
        ("job-state", PilotHarnessWorkloadCompletionFailure.JOB_NOT_COMPLETED),
        ("job-exit", PilotHarnessWorkloadCompletionFailure.JOB_EXIT_FAILED),
        ("step-missing", PilotHarnessWorkloadCompletionFailure.STEP_MISSING),
        ("step-state", PilotHarnessWorkloadCompletionFailure.STEP_NOT_COMPLETED),
        ("step-exit", PilotHarnessWorkloadCompletionFailure.STEP_EXIT_FAILED),
        ("task", PilotHarnessWorkloadCompletionFailure.TASK_VALIDATION_FAILED),
    ),
)
def test_any_scheduler_or_task_failure_rejects_completion(
    tmp_path: Path, case: str, failure: PilotHarnessWorkloadCompletionFailure
) -> None:
    deployment = plan(tmp_path)
    final_accounting = accounting()
    validation = task_validation()
    if case == "run":
        final_accounting = accounting(run_id="another-run")
    elif case == "job-state":
        final_accounting = accounting(job_state=("FAILED",))
    elif case == "job-exit":
        final_accounting = accounting(
            job_exit=SlurmExitObservation(("ERROR",), 1, None, None)
        )
    elif case == "step-missing":
        final_accounting = accounting(steps=())
    elif case == "step-state":
        final_accounting = accounting(
            steps=(accounting_step(state=("FAILED",)),)
        )
    elif case == "step-exit":
        final_accounting = accounting(
            steps=(
                accounting_step(
                    exit_observation=SlurmExitObservation(
                        ("ERROR",), 1, None, None
                    )
                ),
            )
        )
    else:
        validation = task_validation(passed=False)

    result = evaluate(
        deployment,
        final_accounting=final_accounting,
        validation=validation,
    )

    assert result.disposition is PilotHarnessWorkloadCompletionDisposition.REJECTED
    assert failure in result.failures


def test_wrong_step_cannot_be_substituted_for_released_step(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    wrong = accounting_step(step_id=f"{JOB}.1")

    result = evaluate(deployment, final_accounting=accounting(steps=(wrong,)))

    assert result.disposition is PilotHarnessWorkloadCompletionDisposition.REJECTED
    assert result.failures == (PilotHarnessWorkloadCompletionFailure.STEP_MISSING,)


def test_workload_completion_evaluator_is_public() -> None:
    import src.ambit as ambit

    assert "evaluate_pilot_harness_workload_completion" in ambit.__all__
