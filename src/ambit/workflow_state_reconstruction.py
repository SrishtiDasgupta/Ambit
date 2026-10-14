"""Fail-closed reconstruction of workflow states from canonical transitions."""

from __future__ import annotations

import hashlib

from .schemas.state_change_records import (
    ContainerState,
    ProcessState,
    SlurmJobState,
    StateChangeRecord,
    StateEvidenceKind,
    StateFamily,
    TaskResultState,
    WorkflowStageV02,
)
from .schemas.workflow_state import (
    WorkflowStateEvidenceDisposition,
    WorkflowStateInterval,
    WorkflowStateResolution,
    WorkflowStateResolutionDisposition,
    WorkflowStateTimeline,
    WorkflowStateValidationError,
)
from .storage.jsonl_canonical_records import encode_canonical_record


class WorkflowStateReconstructionError(RuntimeError):
    """Raised when source transitions cannot form an accountable timeline."""


_FAILURE_STATES = {
    SlurmJobState.FAILED,
    SlurmJobState.CANCELLED,
    SlurmJobState.TIMED_OUT,
    SlurmJobState.NODE_FAILURE,
    SlurmJobState.OUT_OF_MEMORY,
}
_TERMINAL_STATES = _FAILURE_STATES | {SlurmJobState.COMPLETED}
_ALLOWED_TRANSITIONS: dict[WorkflowStageV02 | None, set[WorkflowStageV02]] = {
    None: {WorkflowStageV02.PREPARE},
    WorkflowStageV02.PREPARE: {WorkflowStageV02.SUBMIT_OR_LAUNCH},
    WorkflowStageV02.SUBMIT_OR_LAUNCH: {WorkflowStageV02.MONITOR},
    WorkflowStageV02.MONITOR: {
        WorkflowStageV02.EXECUTE,
        WorkflowStageV02.DIAGNOSE,
        WorkflowStageV02.TERMINAL_FAILURE,
    },
    WorkflowStageV02.EXECUTE: {
        WorkflowStageV02.COLLECT_AND_VALIDATE,
        WorkflowStageV02.DIAGNOSE,
        WorkflowStageV02.TERMINAL_FAILURE,
    },
    WorkflowStageV02.COLLECT_AND_VALIDATE: {
        WorkflowStageV02.TERMINAL_SUCCESS,
        WorkflowStageV02.DIAGNOSE,
        WorkflowStageV02.TERMINAL_FAILURE,
    },
    WorkflowStageV02.DIAGNOSE: {
        WorkflowStageV02.RETRY,
        WorkflowStageV02.TERMINAL_FAILURE,
    },
    WorkflowStageV02.RETRY: {WorkflowStageV02.SUBMIT_OR_LAUNCH},
    WorkflowStageV02.TERMINAL_SUCCESS: set(),
    WorkflowStageV02.TERMINAL_FAILURE: set(),
}


def _is_slurm(value: object, states: set[SlurmJobState]) -> bool:
    return type(value) is SlurmJobState and value in states


def _corroboration(
    stage: WorkflowStageV02,
    supporting: tuple[StateChangeRecord, ...],
) -> WorkflowStateEvidenceDisposition:
    states = tuple(item.new_state for item in supporting)
    if stage is WorkflowStageV02.PREPARE:
        return (
            WorkflowStateEvidenceDisposition.PROPOSED_ONLY
            if not supporting
            else WorkflowStateEvidenceDisposition.INSUFFICIENT
        )
    if not supporting:
        return WorkflowStateEvidenceDisposition.PROPOSED_ONLY
    if stage is WorkflowStageV02.TERMINAL_SUCCESS and any(
        _is_slurm(value, _FAILURE_STATES)
        or type(value) is TaskResultState
        and value is TaskResultState.VALIDATED_FAILURE
        for value in states
    ):
        return WorkflowStateEvidenceDisposition.CONFLICTING
    if stage is WorkflowStageV02.TERMINAL_FAILURE and any(
        type(value) is TaskResultState
        and value is TaskResultState.VALIDATED_SUCCESS
        for value in states
    ):
        return WorkflowStateEvidenceDisposition.CONFLICTING
    predicates = {
        WorkflowStageV02.SUBMIT_OR_LAUNCH: lambda value: _is_slurm(
            value, {SlurmJobState.PENDING, SlurmJobState.RUNNING}
        ),
        WorkflowStageV02.MONITOR: lambda value: _is_slurm(
            value, {SlurmJobState.PENDING, SlurmJobState.RUNNING}
        ),
        WorkflowStageV02.EXECUTE: lambda value: _is_slurm(
            value, {SlurmJobState.RUNNING}
        )
        or type(value) is ContainerState
        and value is ContainerState.STARTED
        or type(value) is ProcessState
        and value is ProcessState.STARTED,
        WorkflowStageV02.COLLECT_AND_VALIDATE: lambda value: (
            _is_slurm(value, _TERMINAL_STATES)
            or type(value) is ContainerState
            and value in {ContainerState.EXITED, ContainerState.FAILED}
            or type(value) is ProcessState
            and value in {ProcessState.EXITED, ProcessState.FAILED}
        ),
        WorkflowStageV02.DIAGNOSE: lambda value: _is_slurm(
            value, _FAILURE_STATES
        ),
        WorkflowStageV02.TERMINAL_SUCCESS: lambda value: type(value)
        is TaskResultState
        and value is TaskResultState.VALIDATED_SUCCESS,
        WorkflowStageV02.TERMINAL_FAILURE: lambda value: _is_slurm(
            value, _FAILURE_STATES
        )
        or type(value) is TaskResultState
        and value is TaskResultState.VALIDATED_FAILURE,
    }
    if stage is WorkflowStageV02.RETRY:
        has_failure = any(_is_slurm(value, _FAILURE_STATES) for value in states)
        has_new_attempt = any(
            _is_slurm(value, {SlurmJobState.PENDING, SlurmJobState.RUNNING})
            for value in states
        )
        matched = has_failure and has_new_attempt
    else:
        matched = any(predicates[stage](value) for value in states)
    return (
        WorkflowStateEvidenceDisposition.CORROBORATED
        if matched
        else WorkflowStateEvidenceDisposition.INSUFFICIENT
    )


def _reason(disposition: WorkflowStateEvidenceDisposition) -> str | None:
    return {
        WorkflowStateEvidenceDisposition.CORROBORATED: None,
        WorkflowStateEvidenceDisposition.PROPOSED_ONLY: "workflow-stage-proposed-only",
        WorkflowStateEvidenceDisposition.INSUFFICIENT: "workflow-stage-evidence-insufficient",
        WorkflowStateEvidenceDisposition.CONFLICTING: "workflow-stage-evidence-conflict",
    }[disposition]


def reconstruct_workflow_state(
    records: tuple[StateChangeRecord, ...],
    *,
    clock_domain_id: str,
) -> WorkflowStateTimeline:
    """Build a complete timeline without treating controller proposals as truth."""

    if not isinstance(records, tuple) or not records or any(
        not isinstance(item, StateChangeRecord) for item in records
    ):
        raise WorkflowStateReconstructionError("state source must be a nonempty tuple")
    if not isinstance(clock_domain_id, str) or not clock_domain_id.strip():
        raise WorkflowStateReconstructionError("clock domain identity is required")
    by_id = {item.envelope.record_id: item for item in records}
    if len(by_id) != len(records):
        raise WorkflowStateReconstructionError(
            "state source contains duplicate records"
        )
    run_ids = {item.envelope.run_id for item in records}
    if len(run_ids) != 1:
        raise WorkflowStateReconstructionError("state source spans multiple runs")
    proposals = tuple(
        item
        for item in records
        if item.state_family is StateFamily.WORKFLOW
        and item.evidence_kind is StateEvidenceKind.PROPOSED
    )
    observations = tuple(
        item for item in records if item.evidence_kind is StateEvidenceKind.OBSERVED
    )
    if not proposals:
        raise WorkflowStateReconstructionError("workflow proposals are absent")
    if any(not isinstance(item.new_state, WorkflowStageV02) for item in proposals):
        raise WorkflowStateReconstructionError("workflow proposal is not schema v0.2")
    if any(
        item.envelope.observed_monotonic_time_ns is None
        or item.envelope.source_host is None
        or item.proposer is None
        for item in proposals
    ):
        raise WorkflowStateReconstructionError(
            "workflow proposal lacks time, host, or proposer identity"
        )
    controller_keys = {
        (
            item.proposer.observed_identity,
            item.proposer.canonical_identity,
            item.subject.observed_identity,
            item.subject.canonical_identity,
            item.envelope.source_host,
        )
        for item in proposals
        if item.proposer is not None
    }
    if len(controller_keys) != 1:
        raise WorkflowStateReconstructionError(
            "workflow proposals disagree on controller, run, or clock host"
        )
    proposals = tuple(
        sorted(
            proposals,
            key=lambda item: (
                item.envelope.observed_monotonic_time_ns,
                item.envelope.record_id,
            ),
        )
    )
    times = tuple(item.envelope.observed_monotonic_time_ns for item in proposals)
    if len(set(times)) != len(times):
        raise WorkflowStateReconstructionError("workflow proposal times are ambiguous")
    terminal_seen = False
    used_observations: set[str] = set()
    intervals: list[WorkflowStateInterval] = []
    previous_stage: WorkflowStageV02 | None = None
    for index, proposal in enumerate(proposals):
        stage = proposal.new_state
        assert isinstance(stage, WorkflowStageV02)
        if terminal_seen:
            raise WorkflowStateReconstructionError("workflow continues after terminal state")
        if stage in {
            WorkflowStageV02.TERMINAL_SUCCESS,
            WorkflowStageV02.TERMINAL_FAILURE,
        }:
            terminal_seen = True
        missing = tuple(
            value for value in proposal.envelope.cause_record_ids if value not in by_id
        )
        if missing:
            raise WorkflowStateReconstructionError(
                "workflow proposal names unavailable supporting evidence"
            )
        supporting = tuple(
            by_id[value] for value in proposal.envelope.cause_record_ids
        )
        if any(
            item.evidence_kind is not StateEvidenceKind.OBSERVED
            for item in supporting
        ):
            raise WorkflowStateReconstructionError(
                "workflow support must be independently observed"
            )
        disposition = _corroboration(stage, supporting)
        if (
            proposal.previous_state is not previous_stage
            or stage not in _ALLOWED_TRANSITIONS[previous_stage]
        ):
            disposition = WorkflowStateEvidenceDisposition.CONFLICTING
        previous_stage = stage
        support_ids = tuple(sorted(item.envelope.record_id for item in supporting))
        used_observations.update(support_ids)
        started = proposal.envelope.observed_monotonic_time_ns
        assert started is not None
        ended = (
            proposals[index + 1].envelope.observed_monotonic_time_ns
            if index + 1 < len(proposals)
            else None
        )
        intervals.append(
            WorkflowStateInterval(
                ordinal=index + 1,
                stage=stage,
                proposal_record_id=proposal.envelope.record_id,
                supporting_record_ids=support_ids,
                source_host=proposal.envelope.source_host or "",
                started_monotonic_ns=started,
                ended_monotonic_ns=ended,
                disposition=disposition,
                reason_code=_reason(disposition),
            )
        )
    ordered = tuple(sorted(records, key=lambda item: item.envelope.record_id))
    digest = hashlib.sha256(
        b"".join(encode_canonical_record(item) for item in ordered)
    ).hexdigest()
    controller = proposals[0].proposer
    assert controller is not None
    return WorkflowStateTimeline(
        run_id=next(iter(run_ids)),
        controller_observed_identity=controller.observed_identity,
        controller_canonical_identity=controller.canonical_identity,
        clock_domain_id=clock_domain_id,
        source_records_sha256=digest,
        source_record_ids=tuple(sorted(by_id)),
        unassigned_observation_record_ids=tuple(
            sorted(
                item.envelope.record_id
                for item in observations
                if item.envelope.record_id not in used_observations
            )
        ),
        intervals=tuple(intervals),
    )


def resolve_workflow_state(
    timeline: WorkflowStateTimeline,
    *,
    source_host: str,
    clock_domain_id: str,
    observed_monotonic_time_ns: int,
) -> WorkflowStateResolution:
    """Resolve one operation time, returning uncertainty instead of guessing."""

    if not isinstance(timeline, WorkflowStateTimeline):
        raise WorkflowStateValidationError("timeline is invalid")
    if (
        source_host != timeline.intervals[0].source_host
        or clock_domain_id != timeline.clock_domain_id
    ):
        return WorkflowStateResolution(
            WorkflowStateResolutionDisposition.CLOCK_DOMAIN_MISMATCH,
            None,
            "workflow-state-clock-domain-mismatch",
        )
    if (
        isinstance(observed_monotonic_time_ns, bool)
        or not isinstance(observed_monotonic_time_ns, int)
        or observed_monotonic_time_ns < 0
    ):
        raise WorkflowStateValidationError("operation time is invalid")
    selected = next(
        (
            item
            for item in timeline.intervals
            if item.started_monotonic_ns <= observed_monotonic_time_ns
            and (
                item.ended_monotonic_ns is None
                or observed_monotonic_time_ns < item.ended_monotonic_ns
            )
        ),
        None,
    )
    if selected is None:
        return WorkflowStateResolution(
            WorkflowStateResolutionDisposition.OUTSIDE_TIMELINE,
            None,
            "operation-outside-workflow-state-timeline",
        )
    if selected.disposition is not WorkflowStateEvidenceDisposition.CORROBORATED:
        return WorkflowStateResolution(
            WorkflowStateResolutionDisposition.UNTRUSTED_INTERVAL,
            selected,
            selected.reason_code,
        )
    return WorkflowStateResolution(
        WorkflowStateResolutionDisposition.MATCHED,
        selected,
        None,
    )
