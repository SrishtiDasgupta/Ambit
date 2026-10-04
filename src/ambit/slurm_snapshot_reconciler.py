"""Pure reconciliation of normalized Slurm snapshots."""

from __future__ import annotations

from .schemas.slurm_normalized_snapshot import (
    SlurmNormalizedSnapshot,
    SlurmStepObservation,
)
from .schemas.slurm_reconciliation import (
    SlurmFinalJobEmptyEvidence,
    SlurmFinalJobEvidenceKind,
    SlurmFinalJobUnusableEvidence,
    SlurmReconciliationDisposition,
    SlurmReconciliationIssueCode,
    SlurmReconciliationResult,
)
from .schemas.slurm_snapshot import SlurmSnapshotKind


def _source_ids(
    live_job: SlurmNormalizedSnapshot | None,
    live_step: SlurmNormalizedSnapshot | None,
    accounting: SlurmNormalizedSnapshot | None,
    final_job: SlurmNormalizedSnapshot | None,
    empty: SlurmFinalJobEmptyEvidence | None,
    unusable: SlurmFinalJobUnusableEvidence | None,
) -> tuple[str, ...]:
    values = tuple(
        value.snapshot_id
        for value in (live_job, live_step, accounting, final_job)
        if value is not None
    )
    if empty is not None:
        values += (empty.source_snapshot_id,)
    if unusable is not None:
        values += (unusable.source_snapshot_id,)
    return values


def _result(
    *,
    run_id: str,
    disposition: SlurmReconciliationDisposition,
    evidence: SlurmFinalJobEvidenceKind,
    sources: tuple[str, ...],
    issues: tuple[SlurmReconciliationIssueCode, ...],
    accounting: SlurmNormalizedSnapshot | None = None,
    explicit_step: SlurmStepObservation | None = None,
) -> SlurmReconciliationResult:
    job = accounting.job if accounting is not None else None
    return SlurmReconciliationResult(
        run_id=run_id,
        disposition=disposition,
        job_identity=job.identity if job is not None else None,
        explicit_step_id=(
            explicit_step.step_id if explicit_step is not None else None
        ),
        node_names=(
            explicit_step.node_names if explicit_step is not None else ()
        ),
        authoritative_job_exit=(
            job.exit_observation if job is not None else None
        ),
        authoritative_step_exit=(
            explicit_step.exit_observation
            if explicit_step is not None
            else None
        ),
        final_job_evidence=evidence,
        source_snapshot_ids=sources,
        issue_codes=issues,
    )


def reconcile_slurm_snapshots(
    *,
    run_id: str,
    explicit_step_component: str,
    live_job_observation: SlurmNormalizedSnapshot | None,
    live_step_observation: SlurmNormalizedSnapshot | None,
    final_accounting_observation: SlurmNormalizedSnapshot | None,
    final_job_observation: SlurmNormalizedSnapshot | None,
    final_job_empty_evidence: SlurmFinalJobEmptyEvidence | None,
    final_job_unusable_evidence: SlurmFinalJobUnusableEvidence | None = None,
) -> SlurmReconciliationResult:
    """Compare one single-node pilot's normalized scheduler observations."""

    sources = _source_ids(
        live_job_observation,
        live_step_observation,
        final_accounting_observation,
        final_job_observation,
        final_job_empty_evidence,
        final_job_unusable_evidence,
    )
    evidence = (
        SlurmFinalJobEvidenceKind.OBSERVED
        if final_job_observation is not None
        else (
            SlurmFinalJobEvidenceKind.EXPLICIT_EMPTY
            if final_job_empty_evidence is not None
            else SlurmFinalJobEvidenceKind.MISSING_OR_INVALID
        )
    )

    final_evidence_count = sum(
        value is not None
        for value in (
            final_job_observation,
            final_job_empty_evidence,
            final_job_unusable_evidence,
        )
    )
    if final_evidence_count > 1:
        return _result(
            run_id=run_id,
            disposition=SlurmReconciliationDisposition.INCOMPLETE,
            evidence=SlurmFinalJobEvidenceKind.MISSING_OR_INVALID,
            sources=sources,
            issues=(
                SlurmReconciliationIssueCode.FINAL_JOB_EVIDENCE_AMBIGUOUS,
            ),
        )

    missing = []
    if live_job_observation is None:
        missing.append(SlurmReconciliationIssueCode.LIVE_JOB_MISSING)
    if live_step_observation is None:
        missing.append(SlurmReconciliationIssueCode.LIVE_STEP_MISSING)
    if final_accounting_observation is None:
        missing.append(SlurmReconciliationIssueCode.FINAL_ACCOUNTING_MISSING)
    if final_job_observation is None and final_job_empty_evidence is None:
        if final_job_unusable_evidence is None:
            missing.append(SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_MISSING)
        else:
            missing.append(SlurmReconciliationIssueCode.FINAL_JOB_ATTEMPT_UNUSABLE)
    if missing:
        return _result(
            run_id=run_id,
            disposition=SlurmReconciliationDisposition.INCOMPLETE,
            evidence=evidence,
            sources=sources,
            issues=tuple(missing),
        )

    assert live_job_observation is not None
    assert live_step_observation is not None
    assert final_accounting_observation is not None

    run_ids = {
        live_job_observation.run_id,
        live_step_observation.run_id,
        final_accounting_observation.run_id,
    }
    if final_job_observation is not None:
        run_ids.add(final_job_observation.run_id)
    if final_job_empty_evidence is not None:
        run_ids.add(final_job_empty_evidence.run_id)
    if final_job_unusable_evidence is not None:
        run_ids.add(final_job_unusable_evidence.run_id)
    if run_ids != {run_id}:
        return _result(
            run_id=run_id,
            disposition=SlurmReconciliationDisposition.INCOMPLETE,
            evidence=evidence,
            sources=sources,
            issues=(SlurmReconciliationIssueCode.RUN_ID_MISMATCH,),
        )

    expected_kinds = (
        (live_job_observation, SlurmSnapshotKind.LIVE_JOB),
        (live_step_observation, SlurmSnapshotKind.LIVE_STEP),
        (final_accounting_observation, SlurmSnapshotKind.FINAL_ACCOUNTING),
    )
    if final_job_observation is not None:
        expected_kinds += (
            (final_job_observation, SlurmSnapshotKind.FINAL_JOB),
        )
    if any(value.source_kind is not kind for value, kind in expected_kinds):
        return _result(
            run_id=run_id,
            disposition=SlurmReconciliationDisposition.INCOMPLETE,
            evidence=evidence,
            sources=sources,
            issues=(SlurmReconciliationIssueCode.SOURCE_KIND_MISMATCH,),
        )

    live_job = live_job_observation.job
    accounting_job = final_accounting_observation.job
    assert live_job is not None and accounting_job is not None
    final_job = (
        final_job_observation.job
        if final_job_observation is not None
        else None
    )
    live_step = live_step_observation.steps[0]

    accounting_steps = tuple(
        value
        for value in final_accounting_observation.steps
        if value.step_component == explicit_step_component
    )
    if not accounting_steps:
        return _result(
            run_id=run_id,
            disposition=SlurmReconciliationDisposition.CONFLICT,
            evidence=evidence,
            sources=sources,
            issues=(
                SlurmReconciliationIssueCode.EXPLICIT_STEP_MISSING_FROM_ACCOUNTING,
            ),
            accounting=final_accounting_observation,
        )

    issues: list[SlurmReconciliationIssueCode] = []

    def issue(value: SlurmReconciliationIssueCode) -> None:
        if value not in issues:
            issues.append(value)

    if len(accounting_steps) != 1:
        issue(SlurmReconciliationIssueCode.EXPLICIT_STEP_CONFLICT)
    accounting_step = accounting_steps[0]

    jobs = (live_job, accounting_job) + ((final_job,) if final_job else ())
    if any(value.identity != live_job.identity for value in jobs[1:]):
        issue(SlurmReconciliationIssueCode.JOB_IDENTITY_CONFLICT)
    if live_step.parent_job_locator != live_job.identity.locator or (
        accounting_step.parent_job_locator != live_job.identity.locator
    ):
        issue(SlurmReconciliationIssueCode.JOB_IDENTITY_CONFLICT)
    if any(value.name != live_job.name for value in jobs[1:]):
        issue(SlurmReconciliationIssueCode.JOB_NAME_CONFLICT)
    if any(value.partition != live_job.partition for value in jobs[1:]):
        issue(SlurmReconciliationIssueCode.PARTITION_CONFLICT)

    if (
        live_step.step_component != explicit_step_component
        or live_step.step_id != accounting_step.step_id
        or live_step.name != accounting_step.name
    ):
        issue(SlurmReconciliationIssueCode.EXPLICIT_STEP_CONFLICT)

    node_expressions = {
        live_job.node_expression,
        live_step.node_expression,
        accounting_job.node_expression,
        accounting_step.node_expression,
    }
    if final_job is not None:
        node_expressions.add(final_job.node_expression)
    if (
        len(node_expressions) != 1
        or accounting_step.node_names != (accounting_step.node_expression,)
    ):
        issue(SlurmReconciliationIssueCode.NODE_CONFLICT)

    if final_job is not None and (
        final_job.native_states != accounting_job.native_states
    ):
        issue(SlurmReconciliationIssueCode.FINAL_STATE_CONFLICT)

    disposition = (
        SlurmReconciliationDisposition.CONFLICT
        if issues
        else SlurmReconciliationDisposition.CONSISTENT
    )
    return _result(
        run_id=run_id,
        disposition=disposition,
        evidence=evidence,
        sources=sources,
        issues=tuple(issues),
        accounting=final_accounting_observation,
        explicit_step=accounting_step,
    )
