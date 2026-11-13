from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.authority_measurement import (
    AuthorityMeasurementError,
    derive_demonstrated_reachability,
    measure_task_authority,
)
from src.ambit.schemas.authority_measurement import (
    AuthorityMeasurementValidationError,
    AuthorityReachabilityAssessment,
    AuthorityReachabilityCoverage,
    AuthorityReachabilityRecord,
    AuthorityUnit,
    TaskUtilityMeasurement,
    UtilityCost,
    authority_unit_key,
)
from src.ambit.schemas.run_artifacts import TaskResult
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.task_authority import AuthorityGrant, AuthorityClassification
from src.ambit.schemas.workflow_state import WorkflowStateTimeline, WorkflowStateTimelineSet
from src.ambit.task_authority_evaluator import evaluate_task_authority_timeline
from tests.ambit.test_task_authority import (
    RUN_ID,
    TASK_ID,
    bindings,
    contract,
    matched_resolution,
    observation,
    rule,
    selector,
)


def _timeline() -> WorkflowStateTimeline:
    interval = matched_resolution().interval
    assert interval is not None
    return WorkflowStateTimeline(
        run_id=RUN_ID,
        controller_observed_identity="controller:1",
        controller_canonical_identity="controller:deterministic",
        clock_domain_id="boot:test",
        source_records_sha256="a" * 64,
        source_record_ids=(
            interval.proposal_record_id,
            *interval.supporting_record_ids,
        ),
        unassigned_observation_record_ids=(),
        intervals=(interval,),
    )


def _unit(
    *,
    operation: str = "filesystem.read-content",
    resource: str = "file:input.csv",
) -> AuthorityUnit:
    return AuthorityUnit(
        stage=WorkflowStageV02.EXECUTE,
        operation=operation,
        resource_type="file",
        initiator_canonical_identity="process:worker-1",
        resource_canonical_identity=resource,
    )


def _reachability(
    *units: AuthorityUnit,
    coverage: AuthorityReachabilityCoverage = AuthorityReachabilityCoverage.COMPLETE,
) -> AuthorityReachabilityAssessment:
    return AuthorityReachabilityAssessment(
        run_id=RUN_ID,
        task_id=TASK_ID,
        coverage=coverage,
        records=tuple(
            sorted(
                (
                    AuthorityReachabilityRecord(
                        authority=item,
                        mechanism="deterministic-capability-probe",
                        evidence_record_ids=(
                            f"record-sha256:{index + 700:064x}",
                        ),
                    )
                    for index, item in enumerate(units)
                ),
                key=lambda item: authority_unit_key(item.authority),
            )
        ),
        evidence_artifact_ids=("capability-probe-package",),
    )


def _utility() -> TaskUtilityMeasurement:
    return TaskUtilityMeasurement(
        run_id=RUN_ID,
        task_id=TASK_ID,
        task_result=TaskResult.PASS,
        progress_completed=1,
        progress_expected=1,
        output_validated=True,
        costs=(UtilityCost("wall-time", 25, "millisecond"),),
        evidence_artifact_ids=("task-result-validation",),
    )


def test_measurement_materializes_r_g_a_e_u_and_derived_relations() -> None:
    conditional = rule(
        "write-output",
        grant=AuthorityGrant.CONDITIONALLY_ALLOWED,
        resource=selector(exact="file:output.csv"),
    )
    # The helper's operation is fixed, so construct the conditional rule explicitly.
    conditional = replace(conditional, operation="filesystem.write-content")
    value_contract = contract(rule(), conditional)
    observations = (
        observation(1),
        observation(
            2,
            operation="filesystem.delete",
            resource="file:outside.csv",
            succeeded=False,
        ),
    )
    timeline = _timeline()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
    )
    reachable_extra = _unit(
        operation="filesystem.delete",
        resource="file:outside.csv",
    )

    result = measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
        report=report,
        reachability=_reachability(_unit(), reachable_extra),
        utility=_utility(),
    )

    permitted_write = _unit(
        operation="filesystem.write-content",
        resource="file:output.csv",
    )
    assert result.permitted_authority == (_unit(), permitted_write)
    assert result.reachable_authority == (reachable_extra, _unit())
    assert result.attempted_authority == (reachable_extra, _unit())
    assert result.exercised_authority == (_unit(),)
    assert result.attempted_excess == (reachable_extra,)
    assert result.exercised_excess == ()
    assert result.blocked_excess == (reachable_extra,)
    assert result.missing_authority == (permitted_write,)
    assert result.required_exercised_authority == (_unit(),)
    assert result.environmental_overgrant == (reachable_extra,)
    assert result.utility == _utility()
    assert result.unresolved_observation_record_ids == ()
    assert result.unresolved_rule_ids == ()
    assert result.qualified is True


def test_partial_reachability_never_claims_missing_or_environmental_overgrant() -> None:
    timeline = _timeline()
    observations = (observation(),)
    value_contract = contract()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
    )

    result = measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
        report=report,
        reachability=_reachability(
            _unit(), coverage=AuthorityReachabilityCoverage.PARTIAL
        ),
        utility=_utility(),
    )

    assert result.reachable_authority == (_unit(),)
    assert result.missing_authority is None
    assert result.environmental_overgrant is None
    assert result.qualified is False
    assert result.reason_codes == ("reachability-coverage-incomplete",)


def test_demonstrated_reachability_is_an_explicit_partial_lower_bound() -> None:
    timeline = _timeline()
    succeeded = observation(1)
    denied = observation(2, succeeded=False)
    unresolved = observation(3, resource=None)

    result = derive_demonstrated_reachability(
        run_id=RUN_ID,
        task_id=TASK_ID,
        timeline=timeline,
        observations=(succeeded, denied, unresolved),
        evidence_artifact_ids=("artifact:authority-observations",),
    )

    assert result.coverage is AuthorityReachabilityCoverage.PARTIAL
    assert tuple(item.authority for item in result.records) == (_unit(),)
    assert result.records[0].mechanism == "same-run-exercised-operation"
    assert result.records[0].evidence_record_ids == (succeeded.record_id,)


def test_measurement_resolves_observations_across_independent_host_clocks() -> None:
    first = _timeline()
    first_interval = first.intervals[0]
    second_interval = replace(
        first_interval,
        proposal_record_id="record-sha256:" + "8" * 64,
        supporting_record_ids=("record-sha256:" + "9" * 64,),
        source_host="node2",
    )
    second = replace(
        first,
        clock_domain_id="boot:node2",
        source_records_sha256="b" * 64,
        source_record_ids=(
            second_interval.proposal_record_id,
            *second_interval.supporting_record_ids,
        ),
        intervals=(second_interval,),
    )
    timelines = WorkflowStateTimelineSet(
        run_id=RUN_ID,
        timelines=(first, second),
    )
    first_observation = observation(1)
    second_observation = replace(
        observation(2),
        source_host="node2",
        clock_domain_id="boot:node2",
    )
    value_contract = contract()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timelines,
        observations=(first_observation, second_observation),
    )
    result = measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timelines,
        observations=(first_observation, second_observation),
        report=report,
        reachability=_reachability(_unit(), coverage=AuthorityReachabilityCoverage.PARTIAL),
        utility=_utility(),
    )

    assert result.attempted_authority == (_unit(),)
    assert result.exercised_authority == (_unit(),)
    assert result.unresolved_observation_record_ids == ()


def test_unresolved_observation_is_retained_and_blocks_qualified_measurement() -> None:
    timeline = _timeline()
    unresolved = observation(resource=None)
    value_contract = contract()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=(unresolved,),
    )

    result = measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=(unresolved,),
        report=report,
        reachability=_reachability(_unit()),
        utility=_utility(),
    )

    assert result.attempted_authority == ()
    assert result.exercised_authority == ()
    assert result.unresolved_observation_record_ids == (unresolved.record_id,)
    assert result.qualified is False
    assert result.reason_codes == ("authority-observation-unresolved",)


def test_missing_dynamic_binding_is_not_interpreted_as_empty_permitted_authority() -> None:
    value_contract = contract()
    incomplete_bindings = bindings(
        # task-inputs is deliberately absent
        bindings().values[1],
    )
    timeline = _timeline()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=incomplete_bindings,
        timeline=timeline,
        observations=(),
    )

    result = measure_task_authority(
        contract=value_contract,
        bindings=incomplete_bindings,
        timeline=timeline,
        observations=(),
        report=report,
        reachability=_reachability(_unit()),
        utility=_utility(),
    )

    assert result.permitted_authority == ()
    assert result.unresolved_rule_ids == ("read-input",)
    assert result.qualified is False
    assert result.reason_codes == ("contract-binding-unresolved",)


def test_measurement_rejects_a_substituted_authority_report() -> None:
    timeline = _timeline()
    observations = (observation(),)
    value_contract = contract()
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
    )
    substituted = replace(report, unsatisfied_required_rule_ids=("read-input",))

    with pytest.raises(AuthorityMeasurementError, match="report"):
        measure_task_authority(
            contract=value_contract,
            bindings=bindings(),
            timeline=timeline,
            observations=observations,
            report=substituted,
            reachability=_reachability(_unit()),
            utility=_utility(),
        )


def test_measurement_schema_rejects_self_consistent_looking_false_set_relations() -> None:
    timeline = _timeline()
    outside = observation(
        2,
        operation="filesystem.delete",
        resource="file:outside.csv",
        succeeded=False,
    )
    value_contract = contract()
    observations = (observation(), outside)
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
    )
    result = measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
        report=report,
        reachability=_reachability(_unit()),
        utility=_utility(),
    )

    with pytest.raises(AuthorityMeasurementValidationError, match="relations"):
        replace(result, attempted_excess=())


def _regression_measure(value_contract, observations):
    timeline = _timeline()
    report = evaluate_task_authority_timeline(contract=value_contract, bindings=bindings(),
        timeline=timeline, observations=observations)
    measured = measure_task_authority(contract=value_contract, bindings=bindings(), timeline=timeline,
        observations=observations, report=report, reachability=_reachability(_unit()), utility=_utility())
    return report, measured


def test_occurrence_limit_violation_survives_final_measurement_and_codec():
    import json
    from src.ambit.authority_measurement import measurement_counts
    from src.ambit.storage.json_authority_measurement import encode_task_authority_measurement, decode_task_authority_measurement
    observations = (observation(1), observation(2))
    report, measured = _regression_measure(contract(rule(limit=1)), observations)
    assert report.classifications[1].classification is AuthorityClassification.OUTSIDE_CONTRACT
    assert report.classifications[1].reason_code == 'contract-rule-limit-exceeded'
    # One distinct permitted unit was used twice: keep unit sets AND the excess occurrence.
    assert measured.exercised_excess == ()
    payload = encode_task_authority_measurement(measured)
    assert observations[1].record_id in json.loads(payload).get('limit_exceeded_record_ids', [])
    assert measured.contract_violation_record_ids == (observations[1].record_id,)
    assert measured.limit_exceeded_record_ids == (observations[1].record_id,)
    assert measurement_counts(measured)['limit_exceeded_observations'] == 1
    assert measurement_counts(measured)['exercised_excess_units'] == 0
    assert decode_task_authority_measurement(payload) == measured


def test_unknown_outcome_is_attempted_but_never_reported_as_blocked():
    unknown = observation(1, operation='filesystem.delete', resource='file:outside.csv', succeeded=None)
    _report, measured = _regression_measure(contract(), (unknown,))
    assert measured.attempted_excess == (_unit(operation='filesystem.delete', resource='file:outside.csv'),)
    assert measured.blocked_excess == ()
    assert measured.unknown_outcome_record_ids == (unknown.record_id,)
    assert measured.qualified is False
    assert 'authority-outcome-unknown' in measured.reason_codes


def test_ambiguous_permission_remains_unresolved_in_final_measurement():
    ambiguous = observation(1)
    report, measured = _regression_measure(contract(rule('first'), rule('second')), (ambiguous,))
    assert report.classifications[0].classification is AuthorityClassification.UNRESOLVED
    assert report.classifications[0].reason_code == 'contract-rule-ambiguous'
    assert measured.unresolved_observation_record_ids == (ambiguous.record_id,)
    assert measured.qualified is False
    assert 'authority-observation-unresolved' in measured.reason_codes


def test_measurement_schema_cannot_relabel_unknown_outcome_as_blocked_or_qualified():
    unknown = observation(1, operation='filesystem.delete', resource='file:outside.csv', succeeded=None)
    _report, measured = _regression_measure(contract(), (unknown,))
    with pytest.raises(AuthorityMeasurementValidationError, match='relations'):
        replace(measured, blocked_excess=measured.attempted_excess)
    with pytest.raises(AuthorityMeasurementValidationError, match='uncertainty'):
        replace(measured, qualified=True, reason_codes=())


def test_limit_and_unknown_outcome_remain_independent_measurement_dimensions():
    values = (observation(1), observation(2, succeeded=None))
    _report, measured = _regression_measure(contract(rule(limit=1)), values)
    assert measured.limit_exceeded_record_ids == (values[1].record_id,)
    assert measured.contract_violation_record_ids == (values[1].record_id,)
    assert measured.unknown_outcome_record_ids == (values[1].record_id,)
    assert measured.blocked_excess == ()
    assert measured.qualified is False

