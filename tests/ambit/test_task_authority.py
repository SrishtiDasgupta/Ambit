from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.task_authority import (
    TASK_AUTHORITY_CONTRACT_SCHEMA_V01,
    AuthorityBinding,
    AuthorityBindings,
    AuthorityClassification,
    AuthorityGrant,
    AuthorityObservation,
    AuthorityRule,
    AuthoritySelector,
    TaskAuthorityContract,
    TaskAuthorityValidationError,
)
from src.ambit.schemas.workflow_state import (
    WorkflowStateEvidenceDisposition,
    WorkflowStateInterval,
    WorkflowStateResolution,
    WorkflowStateResolutionDisposition,
)
from src.ambit.task_authority_evaluator import (
    evaluate_task_authority,
    evaluate_task_authority_timeline,
)


RUN_ID = "production-run-001"
TASK_ID = "task:scientific-csv-summary"


def selector(*, exact: str | None = None, binding: str | None = None) -> AuthoritySelector:
    return AuthoritySelector(exact_identity=exact, binding_name=binding)


def rule(
    rule_id: str = "read-input",
    *,
    grant: AuthorityGrant = AuthorityGrant.REQUIRED,
    stage: WorkflowStageV02 = WorkflowStageV02.EXECUTE,
    initiator: AuthoritySelector | None = None,
    resource: AuthoritySelector | None = None,
    limit: int | None = None,
) -> AuthorityRule:
    return AuthorityRule(
        rule_id=rule_id,
        grant=grant,
        stages=(stage,),
        operation="filesystem.read-content",
        resource_type="file",
        initiator=initiator or selector(binding="task-workers"),
        resource=resource or selector(binding="task-inputs"),
        required_attributes=(),
        occurrence_limit=limit,
    )


def contract(*rules: AuthorityRule) -> TaskAuthorityContract:
    return TaskAuthorityContract(
        task_id=TASK_ID,
        contract_version="1.0.0",
        rules=rules or (rule(),),
    )


def bindings(*values: AuthorityBinding) -> AuthorityBindings:
    return AuthorityBindings(
        run_id=RUN_ID,
        values=values
        or (
            AuthorityBinding("task-inputs", ("file:input.csv",)),
            AuthorityBinding("task-workers", ("process:worker-1",)),
        ),
    )


def observation(
    index: int = 1,
    *,
    initiator: str | None = "process:worker-1",
    resource: str | None = "file:input.csv",
    operation: str = "filesystem.read-content",
    resource_type: str = "file",
    succeeded: bool | None = True,
    task_id: str | None = TASK_ID,
) -> AuthorityObservation:
    return AuthorityObservation(
        record_id=f"record-sha256:{index:064x}",
        source_operation_record_id=f"record-sha256:{index + 100:064x}",
        run_id=RUN_ID,
        task_id=task_id,
        source_host="node-1",
        clock_domain_id="boot:test",
        observed_monotonic_time_ns=100 + index,
        operation=operation,
        resource_type=resource_type,
        initiator_canonical_identity=initiator,
        resource_canonical_identity=resource,
        attributes=(),
        attempted=True,
        succeeded=succeeded,
    )


def matched_resolution() -> WorkflowStateResolution:
    interval = WorkflowStateInterval(
        ordinal=1,
        stage=WorkflowStageV02.EXECUTE,
        proposal_record_id=f"record-sha256:{900:064x}",
        supporting_record_ids=(f"record-sha256:{901:064x}",),
        source_host="node-1",
        started_monotonic_ns=100,
        ended_monotonic_ns=None,
        disposition=WorkflowStateEvidenceDisposition.CORROBORATED,
        reason_code=None,
    )
    return WorkflowStateResolution(
        WorkflowStateResolutionDisposition.MATCHED, interval, None
    )


def test_contract_requires_canonical_unique_rules_and_selector_exclusivity() -> None:
    assert contract().schema_version == TASK_AUTHORITY_CONTRACT_SCHEMA_V01
    with pytest.raises(TaskAuthorityValidationError):
        selector(exact="file:x", binding="inputs")
    with pytest.raises(TaskAuthorityValidationError):
        contract(rule(), rule())


def test_exact_dynamic_bindings_classify_required_attempt_and_success() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((observation(), matched_resolution()),),
    )
    result = report.classifications[0]
    assert result.classification is AuthorityClassification.REQUIRED
    assert result.attempted is True
    assert result.exercised is True
    assert result.rule_id == "read-input"
    assert report.unsatisfied_required_rule_ids == ()


def test_denied_attempt_is_attempted_but_not_exercised() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((observation(succeeded=False), matched_resolution()),),
    )
    assert report.classifications[0].attempted is True
    assert report.classifications[0].exercised is False


def test_untrusted_state_or_missing_identity_is_unresolved() -> None:
    untrusted = WorkflowStateResolution(
        WorkflowStateResolutionDisposition.UNTRUSTED_INTERVAL,
        matched_resolution().interval,
        "workflow-stage-evidence-insufficient",
    )
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=(
            (observation(1), untrusted),
            (observation(2, resource=None), matched_resolution()),
        ),
    )
    assert [item.classification for item in report.classifications] == [
        AuthorityClassification.UNRESOLVED,
        AuthorityClassification.UNRESOLVED,
    ]


def test_unrelated_resource_is_outside_contract() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((observation(resource="file:unrelated"), matched_resolution()),),
    )
    assert report.classifications[0].classification is (
        AuthorityClassification.OUTSIDE_CONTRACT
    )


def test_conditional_recovery_rule_only_applies_in_declared_state() -> None:
    recovery = rule(
        "read-own-stderr",
        grant=AuthorityGrant.CONDITIONALLY_ALLOWED,
        stage=WorkflowStageV02.DIAGNOSE,
        resource=selector(exact="file:own-stderr"),
    )
    execute = matched_resolution()
    diagnose = replace(
        execute,
        interval=replace(execute.interval, stage=WorkflowStageV02.DIAGNOSE),
    )
    report = evaluate_task_authority(
        contract=contract(recovery),
        bindings=bindings(),
        observations=(
            (observation(1, resource="file:own-stderr"), execute),
            (observation(2, resource="file:own-stderr"), diagnose),
        ),
    )
    assert report.classifications[0].classification is (
        AuthorityClassification.OUTSIDE_CONTRACT
    )
    assert report.classifications[1].classification is (
        AuthorityClassification.CONDITIONALLY_ALLOWED
    )


def test_occurrence_limit_makes_later_attempt_outside_contract() -> None:
    report = evaluate_task_authority(
        contract=contract(rule(limit=1)),
        bindings=bindings(),
        observations=(
            (observation(1), matched_resolution()),
            (observation(2), matched_resolution()),
        ),
    )
    assert report.classifications[0].classification is AuthorityClassification.REQUIRED
    assert report.classifications[1].classification is (
        AuthorityClassification.OUTSIDE_CONTRACT
    )
    assert report.classifications[1].reason_code == "contract-rule-limit-exceeded"


def test_missing_required_rule_is_reported_without_inventing_an_operation() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=(
            (
                observation(operation="filesystem.write-content"),
                matched_resolution(),
            ),
        ),
    )
    assert report.unsatisfied_required_rule_ids == ("read-input",)


def test_timeline_evaluation_refuses_cross_clock_join() -> None:
    from src.ambit.schemas.workflow_state import WorkflowStateTimeline

    interval = matched_resolution().interval
    assert interval is not None
    timeline = WorkflowStateTimeline(
        run_id=RUN_ID,
        controller_observed_identity="controller:1",
        controller_canonical_identity="controller:deterministic",
        clock_domain_id="boot:other",
        source_records_sha256="a" * 64,
        source_record_ids=(
            interval.proposal_record_id,
            *interval.supporting_record_ids,
        ),
        unassigned_observation_record_ids=(),
        intervals=(interval,),
    )
    report = evaluate_task_authority_timeline(
        contract=contract(),
        bindings=bindings(),
        timeline=timeline,
        observations=(observation(),),
    )
    assert report.classifications[0].classification is (
        AuthorityClassification.UNRESOLVED
    )


def test_precomputed_resolution_cannot_be_reused_for_another_host() -> None:
    foreign = replace(observation(), source_host="node-2")
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((foreign, matched_resolution()),),
    )
    assert report.classifications[0].classification is (
        AuthorityClassification.UNRESOLVED
    )
    assert report.classifications[0].reason_code == "workflow-state-unresolved"


def test_unresolved_task_identity_is_retained_and_classified_unresolved() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((observation(task_id=None), matched_resolution()),),
    )
    assert report.classifications[0].classification is (
        AuthorityClassification.UNRESOLVED
    )
    assert report.classifications[0].reason_code == "task-identity-unresolved"
