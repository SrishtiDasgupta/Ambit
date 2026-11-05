"""Deterministic R/G/A/E/U derivation from replayed production inputs."""

from __future__ import annotations

from .schemas.authority_measurement import (
    AuthorityMeasurementValidationError,
    AuthorityReachabilityAssessment,
    AuthorityReachabilityCoverage,
    AuthorityReachabilityRecord,
    AuthorityUnit,
    TaskAuthorityMeasurement,
    TaskUtilityMeasurement,
    authority_unit_key,
)
from .schemas.task_authority import (
    AuthorityBindings,
    AuthorityObservation,
    AuthoritySelector,
    TaskAuthorityContract,
    TaskAuthorityReport,
)
from .schemas.workflow_state import (
    WorkflowStateResolutionDisposition,
    WorkflowStateTimeline,
    WorkflowStateTimelineSet,
)
from .task_authority_evaluator import evaluate_task_authority_timeline
from .workflow_state_reconstruction import resolve_workflow_state


class AuthorityMeasurementError(ValueError):
    """Raised when R/G/A/E/U inputs do not form one replayable run."""


def _timeline_for_observation(
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    observation: AuthorityObservation,
) -> WorkflowStateTimeline | None:
    timelines = (
        timeline.timelines
        if isinstance(timeline, WorkflowStateTimelineSet)
        else (timeline,)
    )
    return next(
        (
            item
            for item in timelines
            if item.intervals[0].source_host == observation.source_host
            and item.clock_domain_id == observation.clock_domain_id
        ),
        None,
    )


def derive_demonstrated_reachability(
    *,
    run_id: str,
    task_id: str,
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    observations: tuple[AuthorityObservation, ...],
    evidence_artifact_ids: tuple[str, ...],
) -> AuthorityReachabilityAssessment:
    """Derive only the exercised lower bound of G; never claim complete reachability."""

    if (
        not isinstance(timeline, (WorkflowStateTimeline, WorkflowStateTimelineSet))
        or timeline.run_id != run_id
        or not isinstance(observations, tuple)
        or any(not isinstance(item, AuthorityObservation) for item in observations)
    ):
        raise AuthorityMeasurementError("demonstrated reachability inputs are invalid")
    evidence: dict[AuthorityUnit, set[str]] = {}
    for observation in observations:
        selected = _timeline_for_observation(timeline, observation)
        if (
            selected is None
            or observation.run_id != run_id
            or observation.task_id != task_id
            or observation.initiator_canonical_identity is None
            or observation.resource_canonical_identity is None
            or observation.succeeded is not True
        ):
            continue
        resolution = resolve_workflow_state(
            selected,
            source_host=observation.source_host,
            clock_domain_id=observation.clock_domain_id,
            observed_monotonic_time_ns=observation.observed_monotonic_time_ns,
        )
        if (
            resolution.disposition is not WorkflowStateResolutionDisposition.MATCHED
            or resolution.interval is None
        ):
            continue
        unit = AuthorityUnit(
            stage=resolution.interval.stage,
            operation=observation.operation,
            resource_type=observation.resource_type,
            initiator_canonical_identity=observation.initiator_canonical_identity,
            resource_canonical_identity=observation.resource_canonical_identity,
        )
        evidence.setdefault(unit, set()).add(observation.record_id)
    records = tuple(
        AuthorityReachabilityRecord(
            authority=unit,
            mechanism="same-run-exercised-operation",
            evidence_record_ids=tuple(sorted(evidence[unit])),
        )
        for unit in sorted(evidence, key=authority_unit_key)
    )
    try:
        return AuthorityReachabilityAssessment(
            run_id=run_id,
            task_id=task_id,
            coverage=AuthorityReachabilityCoverage.PARTIAL,
            records=records,
            evidence_artifact_ids=evidence_artifact_ids,
        )
    except AuthorityMeasurementValidationError as exc:
        raise AuthorityMeasurementError(
            "demonstrated reachability output is invalid"
        ) from exc


def _ordered(values: set[AuthorityUnit]) -> tuple[AuthorityUnit, ...]:
    return tuple(sorted(values, key=authority_unit_key))


def _selector_values(
    selector: AuthoritySelector,
    binding_values: dict[str, tuple[str, ...]],
) -> tuple[str, ...] | None:
    if selector.exact_identity is not None:
        return (selector.exact_identity,)
    assert selector.binding_name is not None
    return binding_values.get(selector.binding_name)


def _permitted(
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
) -> tuple[set[AuthorityUnit], set[str]]:
    binding_values = {
        item.binding_name: item.canonical_identities for item in bindings.values
    }
    result: set[AuthorityUnit] = set()
    unresolved: set[str] = set()
    for rule in contract.rules:
        initiators = _selector_values(rule.initiator, binding_values)
        resources = _selector_values(rule.resource, binding_values)
        if initiators is None or resources is None:
            unresolved.add(rule.rule_id)
            continue
        for stage in rule.stages:
            for initiator in initiators:
                for resource in resources:
                    result.add(
                        AuthorityUnit(
                            stage=stage,
                            operation=rule.operation,
                            resource_type=rule.resource_type,
                            initiator_canonical_identity=initiator,
                            resource_canonical_identity=resource,
                        )
                    )
    return result, unresolved


def _observed(
    *,
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    observations: tuple[AuthorityObservation, ...],
) -> tuple[set[AuthorityUnit], set[AuthorityUnit], set[str]]:
    attempted: set[AuthorityUnit] = set()
    exercised: set[AuthorityUnit] = set()
    unresolved: set[str] = set()
    for observation in observations:
        selected = _timeline_for_observation(timeline, observation)
        if selected is None:
            unresolved.add(observation.record_id)
            continue
        resolution = resolve_workflow_state(
            selected,
            source_host=observation.source_host,
            clock_domain_id=observation.clock_domain_id,
            observed_monotonic_time_ns=observation.observed_monotonic_time_ns,
        )
        interval = resolution.interval
        if (
            observation.task_id is None
            or observation.initiator_canonical_identity is None
            or observation.resource_canonical_identity is None
            or resolution.disposition
            is not WorkflowStateResolutionDisposition.MATCHED
            or interval is None
            or interval.source_host != observation.source_host
        ):
            unresolved.add(observation.record_id)
            continue
        unit = AuthorityUnit(
            stage=interval.stage,
            operation=observation.operation,
            resource_type=observation.resource_type,
            initiator_canonical_identity=(
                observation.initiator_canonical_identity
            ),
            resource_canonical_identity=observation.resource_canonical_identity,
        )
        attempted.add(unit)
        if observation.succeeded is True:
            exercised.add(unit)
    return attempted, exercised, unresolved


def measure_task_authority(
    *,
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    observations: tuple[AuthorityObservation, ...],
    report: TaskAuthorityReport,
    reachability: AuthorityReachabilityAssessment,
    utility: TaskUtilityMeasurement,
) -> TaskAuthorityMeasurement:
    """Derive R/G/A/E/U without treating absent evidence as non-reachability."""

    if (
        not isinstance(contract, TaskAuthorityContract)
        or not isinstance(bindings, AuthorityBindings)
        or not isinstance(timeline, (WorkflowStateTimeline, WorkflowStateTimelineSet))
        or not isinstance(observations, tuple)
        or any(not isinstance(item, AuthorityObservation) for item in observations)
        or not isinstance(report, TaskAuthorityReport)
        or not isinstance(reachability, AuthorityReachabilityAssessment)
        or not isinstance(utility, TaskUtilityMeasurement)
    ):
        raise AuthorityMeasurementError("measurement inputs are invalid")
    if (
        bindings.run_id != timeline.run_id
        or reachability.run_id != bindings.run_id
        or utility.run_id != bindings.run_id
        or reachability.task_id != contract.task_id
        or utility.task_id != contract.task_id
    ):
        raise AuthorityMeasurementError("measurement run or task identity disagrees")
    expected_report = evaluate_task_authority_timeline(
        contract=contract,
        bindings=bindings,
        timeline=timeline,
        observations=observations,
    )
    if report != expected_report:
        raise AuthorityMeasurementError("authority report disagrees with replay")

    permitted, unresolved_rules = _permitted(contract, bindings)
    attempted, exercised, unresolved_observations = _observed(
        timeline=timeline,
        observations=observations,
    )
    reachable = {item.authority for item in reachability.records}
    attempted_excess = attempted - permitted
    exercised_excess = exercised - permitted
    reasons: set[str] = set()
    if unresolved_rules:
        reasons.add("contract-binding-unresolved")
    if unresolved_observations:
        reasons.add("authority-observation-unresolved")
    if reachability.coverage is AuthorityReachabilityCoverage.PARTIAL:
        reasons.add("reachability-coverage-incomplete")

    try:
        return TaskAuthorityMeasurement(
            run_id=bindings.run_id,
            task_id=contract.task_id,
            contract_version=contract.contract_version,
            permitted_authority=_ordered(permitted),
            reachable_authority=_ordered(reachable),
            attempted_authority=_ordered(attempted),
            exercised_authority=_ordered(exercised),
            utility=utility,
            attempted_excess=_ordered(attempted_excess),
            exercised_excess=_ordered(exercised_excess),
            blocked_excess=_ordered(attempted_excess - exercised),
            missing_authority=(
                _ordered(permitted - reachable)
                if reachability.coverage is AuthorityReachabilityCoverage.COMPLETE
                else None
            ),
            required_exercised_authority=_ordered(exercised & permitted),
            environmental_overgrant=(
                _ordered(reachable - permitted)
                if reachability.coverage is AuthorityReachabilityCoverage.COMPLETE
                else None
            ),
            unsatisfied_required_rule_ids=report.unsatisfied_required_rule_ids,
            unresolved_rule_ids=tuple(sorted(unresolved_rules)),
            unresolved_observation_record_ids=tuple(
                sorted(unresolved_observations)
            ),
            reachability_coverage=reachability.coverage,
            qualified=not reasons,
            reason_codes=tuple(sorted(reasons)),
        )
    except AuthorityMeasurementValidationError as exc:
        raise AuthorityMeasurementError(
            "authority measurement result is invalid"
        ) from exc

