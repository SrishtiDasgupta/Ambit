from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
    SlurmStepKind,
    SlurmStepObservation,
)
from src.ambit.schemas.slurm_reconciliation import (
    SlurmFinalJobEmptyEvidence,
    SlurmFinalJobEvidenceKind,
    SlurmFinalJobUnusableEvidence,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
)
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind
from src.ambit.slurm_snapshot_reconciler import reconcile_slurm_snapshots


NOW = datetime(2026, 10, 4, 12, tzinfo=timezone.utc)
DIGEST_A = "a" * 64
DIGEST_B = "b" * 64
RUN_ID = "identity-pilot-001"


def job(
    *,
    states: tuple[str, ...],
    node: str = "white-lion-node3",
    submission: int = 1791108470,
    exit_observation: SlurmExitObservation | None = None,
) -> SlurmJobObservation:
    return SlurmJobObservation(
        identity=SlurmJobIdentity(
            SlurmJobLocator("white-lion", 14121),
            submission,
        ),
        name="ambit-identity-pilot",
        native_states=states,
        partition="batch",
        node_expression=node,
        batch_host="white-lion-node3",
        declared_node_count=1,
        task_count=1,
        cpu_count=1,
        start_time_epoch_seconds=1791108471,
        exit_observation=exit_observation,
    )


def step(
    component: str,
    *,
    states: tuple[str, ...],
    node: str = "white-lion-node3",
    exit_observation: SlurmExitObservation | None = None,
) -> SlurmStepObservation:
    return SlurmStepObservation(
        parent_job_locator=SlurmJobLocator("white-lion", 14121),
        step_id=f"14121.{component}",
        step_component=component,
        step_kind=(
            SlurmStepKind.BATCH if component == "batch" else SlurmStepKind.NUMERIC
        ),
        name="batch" if component == "batch" else "sh",
        native_states=states,
        partition=None if component == "batch" else "batch",
        node_expression=node,
        node_names=(node,) if states == ("COMPLETED",) else (),
        task_count=1,
        cpu_count=1 if component != "batch" else None,
        start_time_epoch_seconds=1791108471,
        exit_observation=exit_observation,
        reported_srun_locator=None,
    )


SUCCESS = SlurmExitObservation(("SUCCESS",), 0, None, None)


def snapshot(
    kind: SlurmSnapshotKind,
    snapshot_id: str,
    *,
    observed_job: SlurmJobObservation | None,
    steps: tuple[SlurmStepObservation, ...] = (),
    run_id: str = RUN_ID,
) -> SlurmNormalizedSnapshot:
    return SlurmNormalizedSnapshot(
        snapshot_id=snapshot_id,
        run_id=run_id,
        source_kind=kind,
        source_stdout_sha256=DIGEST_A,
        normalized_at_utc=NOW,
        slurm_release="25.05.3",
        data_parser="data_parser/v0.0.43",
        job=observed_job,
        steps=steps,
        warnings=(),
    )


def live_job() -> SlurmNormalizedSnapshot:
    return snapshot(
        SlurmSnapshotKind.LIVE_JOB,
        "live-job",
        observed_job=job(states=("RUNNING",)),
    )


def live_step() -> SlurmNormalizedSnapshot:
    return snapshot(
        SlurmSnapshotKind.LIVE_STEP,
        "live-step",
        observed_job=None,
        steps=(step("0", states=("RUNNING",)),),
    )


def accounting() -> SlurmNormalizedSnapshot:
    return snapshot(
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        "final-accounting",
        observed_job=job(states=("COMPLETED",), exit_observation=SUCCESS),
        steps=(
            step("batch", states=("COMPLETED",), exit_observation=SUCCESS),
            step("0", states=("COMPLETED",), exit_observation=SUCCESS),
        ),
    )


def final_job() -> SlurmNormalizedSnapshot:
    return snapshot(
        SlurmSnapshotKind.FINAL_JOB,
        "final-job",
        observed_job=job(states=("COMPLETED",)),
    )


def empty_final_job() -> SlurmFinalJobEmptyEvidence:
    return SlurmFinalJobEmptyEvidence(
        run_id=RUN_ID,
        source_snapshot_id="final-job-empty",
        normalization_id="normalize-final-job-empty",
        source_snapshot_sidecar_sha256=DIGEST_A,
        normalization_report_sha256=DIGEST_B,
    )


def unusable_final_job() -> SlurmFinalJobUnusableEvidence:
    return SlurmFinalJobUnusableEvidence(
        run_id=RUN_ID,
        source_snapshot_id="final-job-unusable",
        normalization_id="normalize-final-job-unusable",
        source_snapshot_sidecar_sha256=DIGEST_A,
        normalization_report_sha256=DIGEST_B,
        failure_code="snapshot-not-matched",
    )


def reconcile(
    *,
    live_job_observation: SlurmNormalizedSnapshot | None = None,
    live_step_observation: SlurmNormalizedSnapshot | None = None,
    final_accounting_observation: SlurmNormalizedSnapshot | None = None,
    final_job_observation: SlurmNormalizedSnapshot | None = None,
    final_job_empty_evidence: SlurmFinalJobEmptyEvidence | None = None,
    final_job_unusable_evidence: SlurmFinalJobUnusableEvidence | None = None,
):
    return reconcile_slurm_snapshots(
        run_id=RUN_ID,
        explicit_step_component="0",
        live_job_observation=(
            live_job() if live_job_observation is None else live_job_observation
        ),
        live_step_observation=(
            live_step() if live_step_observation is None else live_step_observation
        ),
        final_accounting_observation=(
            accounting()
            if final_accounting_observation is None
            else final_accounting_observation
        ),
        final_job_observation=final_job_observation,
        final_job_empty_evidence=final_job_empty_evidence,
        final_job_unusable_evidence=final_job_unusable_evidence,
    )


def test_consistent_sources_use_accounting_as_final_authority() -> None:
    result = reconcile(final_job_observation=final_job())

    assert result.disposition is SlurmReconciliationDisposition.CONSISTENT
    assert result.issue_codes == ()
    assert result.job_identity == accounting().job.identity
    assert result.explicit_step_id == "14121.0"
    assert result.node_names == ("white-lion-node3",)
    assert result.authoritative_job_exit == SUCCESS
    assert result.authoritative_step_exit == SUCCESS
    assert result.final_job_evidence is SlurmFinalJobEvidenceKind.OBSERVED
    assert result.source_snapshot_ids == (
        "live-job",
        "live-step",
        "final-accounting",
        "final-job",
    )


def test_explicit_empty_final_job_is_acceptable_but_remains_visible() -> None:
    result = reconcile(final_job_empty_evidence=empty_final_job())

    assert result.disposition is SlurmReconciliationDisposition.CONSISTENT
    assert result.issue_codes == ()
    assert result.final_job_evidence is SlurmFinalJobEvidenceKind.EXPLICIT_EMPTY
    assert result.source_snapshot_ids[-1] == "final-job-empty"


def test_silently_omitting_the_final_job_attempt_is_incomplete() -> None:
    result = reconcile()

    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_MISSING,
    )


def test_unusable_final_job_attempt_is_not_relabelled_as_missing() -> None:
    result = reconcile(final_job_unusable_evidence=unusable_final_job())

    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.final_job_evidence is SlurmFinalJobEvidenceKind.MISSING_OR_INVALID
    assert result.source_snapshot_ids[-1] == "final-job-unusable"
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_UNUSABLE,
    )


@pytest.mark.parametrize(
    ("missing", "expected"),
    (
        ("live-job", SlurmReconciliationIssueCode.LIVE_JOB_MISSING),
        ("live-step", SlurmReconciliationIssueCode.LIVE_STEP_MISSING),
        ("accounting", SlurmReconciliationIssueCode.FINAL_ACCOUNTING_MISSING),
    ),
)
def test_each_required_source_is_reported_as_incomplete(
    missing: str,
    expected: SlurmReconciliationIssueCode,
) -> None:
    values = {
        "live_job_observation": live_job(),
        "live_step_observation": live_step(),
        "final_accounting_observation": accounting(),
    }
    values[
        {
            "live-job": "live_job_observation",
            "live-step": "live_step_observation",
            "accounting": "final_accounting_observation",
        }[missing]
    ] = None

    result = reconcile_slurm_snapshots(
        run_id=RUN_ID,
        explicit_step_component="0",
        final_job_observation=None,
        final_job_empty_evidence=empty_final_job(),
        final_job_unusable_evidence=None,
        **values,
    )

    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert expected in result.issue_codes


def test_job_identity_disagreement_is_a_conflict() -> None:
    changed_job = replace(
        accounting().job,
        identity=SlurmJobIdentity(
            SlurmJobLocator("white-lion", 14121),
            1791108400,
        ),
    )
    changed_accounting = replace(accounting(), job=changed_job)

    result = reconcile(
        final_accounting_observation=changed_accounting,
        final_job_empty_evidence=empty_final_job(),
    )

    assert result.disposition is SlurmReconciliationDisposition.CONFLICT
    assert SlurmReconciliationIssueCode.JOB_IDENTITY_CONFLICT in result.issue_codes


def test_placement_disagreement_is_a_conflict() -> None:
    changed_accounting = replace(
        accounting(),
        job=replace(accounting().job, node_expression="white-lion-node4"),
        steps=(
            accounting().steps[0],
            replace(
                accounting().steps[1],
                node_expression="white-lion-node4",
                node_names=("white-lion-node4",),
            ),
        ),
    )

    result = reconcile(
        final_accounting_observation=changed_accounting,
        final_job_empty_evidence=empty_final_job(),
    )

    assert result.disposition is SlurmReconciliationDisposition.CONFLICT
    assert SlurmReconciliationIssueCode.NODE_CONFLICT in result.issue_codes


def test_live_explicit_step_must_appear_in_final_accounting() -> None:
    without_explicit_step = replace(accounting(), steps=(accounting().steps[0],))

    result = reconcile(
        final_accounting_observation=without_explicit_step,
        final_job_empty_evidence=empty_final_job(),
    )

    assert result.disposition is SlurmReconciliationDisposition.CONFLICT
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.EXPLICIT_STEP_MISSING_FROM_ACCOUNTING,
    )


def test_available_final_job_cannot_conflict_with_accounting_final_state() -> None:
    still_running = replace(
        final_job(),
        job=replace(final_job().job, native_states=("RUNNING",)),
    )

    result = reconcile(final_job_observation=still_running)

    assert result.disposition is SlurmReconciliationDisposition.CONFLICT
    assert SlurmReconciliationIssueCode.FINAL_STATE_CONFLICT in result.issue_codes


def test_sources_from_another_run_are_incomplete_not_relabelled_as_conflict() -> None:
    foreign = replace(live_step(), run_id="another-run")

    result = reconcile(
        live_step_observation=foreign,
        final_job_empty_evidence=empty_final_job(),
    )

    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.issue_codes == (SlurmReconciliationIssueCode.RUN_ID_MISMATCH,)


def test_final_job_observation_and_empty_evidence_are_mutually_exclusive() -> None:
    result = reconcile(
        final_job_observation=final_job(),
        final_job_empty_evidence=empty_final_job(),
    )

    assert result.disposition is SlurmReconciliationDisposition.INCOMPLETE
    assert result.issue_codes == (
        SlurmReconciliationIssueCode.FINAL_JOB_EVIDENCE_AMBIGUOUS,
    )
