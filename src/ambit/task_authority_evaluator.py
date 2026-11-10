"""Fail-closed evaluation of observed authority against a frozen task contract."""

from __future__ import annotations

from .schemas.task_authority import (
    AuthorityBindings,
    AuthorityClassification,
    AuthorityClassificationRecord,
    AuthorityGrant,
    AuthorityObservation,
    AuthorityRule,
    AuthoritySelector,
    TaskAuthorityContract,
    TaskAuthorityReport,
    TaskAuthorityValidationError,
)
from .schemas.workflow_state import (
    WorkflowStateResolution,
    WorkflowStateResolutionDisposition,
    WorkflowStateTimeline,
    WorkflowStateTimelineSet,
)
from .workflow_state_reconstruction import resolve_workflow_state


class TaskAuthorityEvaluationError(ValueError):
    """Raised when evaluation inputs do not form one deterministic run."""


def _selector_match(
    selector: AuthoritySelector,
    identity: str | None,
    binding_values: dict[str, tuple[str, ...]],
) -> bool | None:
    if identity is None:
        return None
    if selector.exact_identity is not None:
        return identity == selector.exact_identity
    assert selector.binding_name is not None
    admitted = binding_values.get(selector.binding_name)
    if admitted is None:
        return None
    return identity in admitted


def _structural_match(
    rule: AuthorityRule,
    observation: AuthorityObservation,
    stage: object,
) -> bool:
    return (
        stage in rule.stages
        and observation.operation == rule.operation
        and observation.resource_type == rule.resource_type
        and set(rule.required_attributes).issubset(observation.attributes)
    )


class _AuthorityClassifier:
    """Shared classification kernel; callers enforce global input uniqueness/order.

    Mutable state grows only with contract rules. Both batch and disk-spooled
    evaluation use this kernel so occurrence limits never reset at file boundaries.
    """

    def __init__(self, contract: TaskAuthorityContract, bindings: AuthorityBindings) -> None:
        if not isinstance(contract, TaskAuthorityContract) or not isinstance(bindings, AuthorityBindings):
            raise TaskAuthorityEvaluationError("contract or bindings are invalid")
        self.contract, self.bindings = contract, bindings
        self.binding_values = {item.binding_name: item.canonical_identities for item in bindings.values}
        self.counts: dict[str, int] = {}
        self.satisfied: set[str] = set()

    @property
    def unsatisfied_required_rule_ids(self) -> tuple[str, ...]:
        required = {rule.rule_id for rule in self.contract.rules if rule.grant is AuthorityGrant.REQUIRED}
        return tuple(sorted(required - self.satisfied))

    def matching_rules(self, observation: AuthorityObservation, stage: object) -> tuple[list[AuthorityRule], bool]:
        candidates = tuple(rule for rule in self.contract.rules if _structural_match(rule, observation, stage))
        matches: list[AuthorityRule] = []
        indeterminate = False
        for candidate in candidates:
            initiator = _selector_match(candidate.initiator, observation.initiator_canonical_identity, self.binding_values)
            resource = _selector_match(candidate.resource, observation.resource_canonical_identity, self.binding_values)
            if initiator is None or resource is None:
                indeterminate = True
            elif initiator and resource:
                matches.append(candidate)
        return matches, indeterminate

    def classify(self, observation: AuthorityObservation, resolution: WorkflowStateResolution) -> AuthorityClassificationRecord:
        if not isinstance(observation, AuthorityObservation) or not isinstance(resolution, WorkflowStateResolution):
            raise TaskAuthorityEvaluationError("observations are invalid")
        if observation.run_id != self.bindings.run_id or observation.task_id not in {None, self.contract.task_id}:
            raise TaskAuthorityEvaluationError("run or task identity disagrees")
        if observation.task_id is None:
            return AuthorityClassificationRecord(observation.record_id, None, AuthorityClassification.UNRESOLVED,
                None, True, observation.succeeded is True, "task-identity-unresolved")
        interval = resolution.interval
        if (resolution.disposition is not WorkflowStateResolutionDisposition.MATCHED
                or interval is None or interval.source_host != observation.source_host):
            return AuthorityClassificationRecord(observation.record_id,
                None if interval is None else interval.proposal_record_id, AuthorityClassification.UNRESOLVED,
                None, True, observation.succeeded is True, "workflow-state-unresolved")
        matches, indeterminate = self.matching_rules(observation, interval.stage)
        selected = None
        if len(matches) > 1:
            classification, reason = AuthorityClassification.UNRESOLVED, "contract-rule-ambiguous"
        elif not matches and indeterminate:
            classification, reason = AuthorityClassification.UNRESOLVED, "contract-identity-unresolved"
        elif not matches:
            classification, reason = AuthorityClassification.OUTSIDE_CONTRACT, "no-applicable-contract-rule"
        else:
            selected = matches[0]
            count = self.counts.get(selected.rule_id, 0) + 1
            self.counts[selected.rule_id] = count
            if selected.occurrence_limit is not None and count > selected.occurrence_limit:
                classification, reason = AuthorityClassification.OUTSIDE_CONTRACT, "contract-rule-limit-exceeded"
            else:
                classification = (AuthorityClassification.REQUIRED if selected.grant is AuthorityGrant.REQUIRED
                                  else AuthorityClassification.CONDITIONALLY_ALLOWED)
                reason = None
                if selected.grant is AuthorityGrant.REQUIRED:
                    self.satisfied.add(selected.rule_id)
        return AuthorityClassificationRecord(observation.record_id, interval.proposal_record_id, classification,
            None if selected is None else selected.rule_id, True, observation.succeeded is True, reason)


def _timeline_index(timeline: WorkflowStateTimeline | WorkflowStateTimelineSet) -> dict[tuple[str, str], WorkflowStateTimeline]:
    timelines = timeline.timelines if isinstance(timeline, WorkflowStateTimelineSet) else (timeline,)
    return {(item.intervals[0].source_host, item.clock_domain_id): item for item in timelines}


def _resolve_observation(
    by_clock: dict[tuple[str, str], WorkflowStateTimeline], observation: AuthorityObservation,
) -> WorkflowStateResolution:
    selected = by_clock.get((observation.source_host, observation.clock_domain_id))
    if selected is None:
        return WorkflowStateResolution(WorkflowStateResolutionDisposition.CLOCK_DOMAIN_MISMATCH, None,
                                       "workflow-clock-domain-mismatch")
    return resolve_workflow_state(selected, source_host=observation.source_host,
        clock_domain_id=observation.clock_domain_id, observed_monotonic_time_ns=observation.observed_monotonic_time_ns)


def evaluate_task_authority(
    *,
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
    observations: tuple[tuple[AuthorityObservation, WorkflowStateResolution], ...],
) -> TaskAuthorityReport:
    """Classify every observed attempt without treating missing identity as denial."""

    if not isinstance(contract, TaskAuthorityContract) or not isinstance(
        bindings, AuthorityBindings
    ):
        raise TaskAuthorityEvaluationError("contract or bindings are invalid")
    if not isinstance(observations, tuple) or any(
        not isinstance(item, tuple)
        or len(item) != 2
        or not isinstance(item[0], AuthorityObservation)
        or not isinstance(item[1], WorkflowStateResolution)
        for item in observations
    ):
        raise TaskAuthorityEvaluationError("observations are invalid")
    ordered = tuple(
        sorted(observations, key=lambda item: (item[0].observed_monotonic_time_ns, item[0].record_id))
    )
    records = [item[0] for item in ordered]
    if len({item.record_id for item in records}) != len(records):
        raise TaskAuthorityEvaluationError("observation record IDs are not unique")
    if len({item.source_operation_record_id for item in records}) != len(records):
        raise TaskAuthorityEvaluationError(
            "observation source operation IDs are not unique"
        )
    if any(item.run_id != bindings.run_id for item in records):
        raise TaskAuthorityEvaluationError("run or task identity disagrees")
    if any(
        item.task_id is not None and item.task_id != contract.task_id
        for item in records
    ):
        raise TaskAuthorityEvaluationError("run or task identity disagrees")
    classifier = _AuthorityClassifier(contract, bindings)
    classifications = tuple(classifier.classify(observation, resolution) for observation, resolution in ordered)
    try:
        return TaskAuthorityReport(
            run_id=bindings.run_id,
            task_id=contract.task_id,
            contract_version=contract.contract_version,
            classifications=classifications,
            unsatisfied_required_rule_ids=classifier.unsatisfied_required_rule_ids,
        )
    except TaskAuthorityValidationError as exc:
        raise TaskAuthorityEvaluationError("authority report is invalid") from exc


def evaluate_task_authority_timeline(
    *,
    contract: TaskAuthorityContract,
    bindings: AuthorityBindings,
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    observations: tuple[AuthorityObservation, ...],
) -> TaskAuthorityReport:
    """Resolve every observation against the exact host/clock timeline, then evaluate."""

    if not isinstance(timeline, (WorkflowStateTimeline, WorkflowStateTimelineSet)):
        raise TaskAuthorityEvaluationError("workflow timeline is invalid")
    if timeline.run_id != bindings.run_id:
        raise TaskAuthorityEvaluationError("timeline run identity disagrees")
    by_clock = _timeline_index(timeline)
    return evaluate_task_authority(
        contract=contract,
        bindings=bindings,
        observations=tuple(
            (
                item,
                _resolve_observation(by_clock, item),
            )
            for item in observations
        ),
    )
