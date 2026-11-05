"""Evidence-bound workflow-state reconstruction outputs."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .state_change_records import WorkflowStageV02


WORKFLOW_STATE_TIMELINE_SCHEMA_V01 = "ambit.workflow-state-timeline/v0.1"
WORKFLOW_STATE_TIMELINE_SET_SCHEMA_V01 = "ambit.workflow-state-timeline-set/v0.1"
WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01 = "ambit-workflow-state-reconstructor:0.1"
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class WorkflowStateValidationError(ValueError):
    """Raised when reconstructed workflow-state evidence is inconsistent."""


class WorkflowStateEvidenceDisposition(str, enum.Enum):
    CORROBORATED = "corroborated"
    PROPOSED_ONLY = "proposed-only"
    INSUFFICIENT = "insufficient"
    CONFLICTING = "conflicting"


class WorkflowStateResolutionDisposition(str, enum.Enum):
    MATCHED = "matched"
    OUTSIDE_TIMELINE = "outside-timeline"
    CLOCK_DOMAIN_MISMATCH = "clock-domain-mismatch"
    UNTRUSTED_INTERVAL = "untrusted-interval"


def _record_id(value: object, field: str) -> None:
    if not isinstance(value, str) or _RECORD_ID.fullmatch(value) is None:
        raise WorkflowStateValidationError(f"{field} is invalid")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise WorkflowStateValidationError(f"{field} must be nonempty text")


@dataclass(frozen=True)
class WorkflowStateInterval:
    """One proposed workflow state and its independent corroboration status."""

    ordinal: int
    stage: WorkflowStageV02
    proposal_record_id: str
    supporting_record_ids: tuple[str, ...]
    source_host: str
    started_monotonic_ns: int
    ended_monotonic_ns: int | None
    disposition: WorkflowStateEvidenceDisposition
    reason_code: str | None

    def __post_init__(self) -> None:
        if (
            isinstance(self.ordinal, bool)
            or not isinstance(self.ordinal, int)
            or self.ordinal < 1
        ):
            raise WorkflowStateValidationError("interval ordinal must be positive")
        if not isinstance(self.stage, WorkflowStageV02):
            raise WorkflowStateValidationError("interval stage is invalid")
        _record_id(self.proposal_record_id, "proposal_record_id")
        if (
            not isinstance(self.supporting_record_ids, tuple)
            or self.supporting_record_ids
            != tuple(sorted(set(self.supporting_record_ids)))
        ):
            raise WorkflowStateValidationError("supporting record IDs are invalid")
        for value in self.supporting_record_ids:
            _record_id(value, "supporting_record_id")
        _text(self.source_host, "source_host")
        if (
            isinstance(self.started_monotonic_ns, bool)
            or not isinstance(self.started_monotonic_ns, int)
            or self.started_monotonic_ns < 0
        ):
            raise WorkflowStateValidationError("interval start is invalid")
        if self.ended_monotonic_ns is not None and (
            isinstance(self.ended_monotonic_ns, bool)
            or not isinstance(self.ended_monotonic_ns, int)
            or self.ended_monotonic_ns <= self.started_monotonic_ns
        ):
            raise WorkflowStateValidationError("interval end is invalid")
        if not isinstance(self.disposition, WorkflowStateEvidenceDisposition):
            raise WorkflowStateValidationError("interval disposition is invalid")
        expected_reason = {
            WorkflowStateEvidenceDisposition.CORROBORATED: None,
            WorkflowStateEvidenceDisposition.PROPOSED_ONLY: (
                "workflow-stage-proposed-only"
            ),
            WorkflowStateEvidenceDisposition.INSUFFICIENT: (
                "workflow-stage-evidence-insufficient"
            ),
            WorkflowStateEvidenceDisposition.CONFLICTING: (
                "workflow-stage-evidence-conflict"
            ),
        }[self.disposition]
        if self.reason_code != expected_reason:
            raise WorkflowStateValidationError(
                "interval reason disagrees with disposition"
            )
        if (
            self.disposition is WorkflowStateEvidenceDisposition.CORROBORATED
            and not self.supporting_record_ids
        ):
            raise WorkflowStateValidationError("corroborated interval requires support")


@dataclass(frozen=True)
class WorkflowStateTimeline:
    """Complete accounting for one run's state-change evidence."""

    run_id: str
    controller_observed_identity: str
    controller_canonical_identity: str | None
    clock_domain_id: str
    source_records_sha256: str
    source_record_ids: tuple[str, ...]
    unassigned_observation_record_ids: tuple[str, ...]
    intervals: tuple[WorkflowStateInterval, ...]
    reconstruction_version: str = WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01
    schema_version: str = WORKFLOW_STATE_TIMELINE_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != WORKFLOW_STATE_TIMELINE_SCHEMA_V01:
            raise WorkflowStateValidationError("unsupported timeline schema")
        if self.reconstruction_version != WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01:
            raise WorkflowStateValidationError("unsupported reconstruction version")
        _text(self.run_id, "run_id")
        _text(self.controller_observed_identity, "controller_observed_identity")
        if self.controller_canonical_identity is not None:
            _text(self.controller_canonical_identity, "controller_canonical_identity")
        _text(self.clock_domain_id, "clock_domain_id")
        if not isinstance(self.source_records_sha256, str) or _SHA256.fullmatch(
            self.source_records_sha256
        ) is None:
            raise WorkflowStateValidationError("source record digest is invalid")
        for field in ("source_record_ids", "unassigned_observation_record_ids"):
            values = getattr(self, field)
            if not isinstance(values, tuple) or values != tuple(sorted(set(values))):
                raise WorkflowStateValidationError(f"{field} is invalid")
            for value in values:
                _record_id(value, field)
        if not set(self.unassigned_observation_record_ids).issubset(
            self.source_record_ids
        ):
            raise WorkflowStateValidationError("unassigned records are not source records")
        if not self.intervals or any(
            not isinstance(item, WorkflowStateInterval) for item in self.intervals
        ):
            raise WorkflowStateValidationError("timeline requires intervals")
        if tuple(item.ordinal for item in self.intervals) != tuple(
            range(1, len(self.intervals) + 1)
        ):
            raise WorkflowStateValidationError("interval ordinals are not contiguous")
        proposal_ids = {item.proposal_record_id for item in self.intervals}
        support_ids = {
            value for item in self.intervals for value in item.supporting_record_ids
        }
        accounted = (
            proposal_ids
            | support_ids
            | set(self.unassigned_observation_record_ids)
        )
        if accounted != set(self.source_record_ids):
            raise WorkflowStateValidationError(
                "timeline does not account for every source record"
            )
        for current, following in zip(self.intervals, self.intervals[1:]):
            if (
                current.source_host != following.source_host
                or current.ended_monotonic_ns != following.started_monotonic_ns
            ):
                raise WorkflowStateValidationError("interval clock boundaries disagree")
        if self.intervals[-1].ended_monotonic_ns is not None:
            raise WorkflowStateValidationError("last interval must be open-ended")


@dataclass(frozen=True)
class WorkflowStateTimelineSet:
    """One run's independently reconstructed host/clock-domain timelines."""

    run_id: str
    timelines: tuple[WorkflowStateTimeline, ...]
    schema_version: str = WORKFLOW_STATE_TIMELINE_SET_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        if self.schema_version != WORKFLOW_STATE_TIMELINE_SET_SCHEMA_V01:
            raise WorkflowStateValidationError("unsupported timeline-set schema")
        if (
            not isinstance(self.timelines, tuple)
            or not self.timelines
            or any(not isinstance(item, WorkflowStateTimeline) for item in self.timelines)
        ):
            raise WorkflowStateValidationError("timeline set requires timelines")
        if any(item.run_id != self.run_id for item in self.timelines):
            raise WorkflowStateValidationError("timeline-set run identity disagrees")
        keys = tuple(
            (item.intervals[0].source_host, item.clock_domain_id)
            for item in self.timelines
        )
        if keys != tuple(sorted(set(keys))):
            raise WorkflowStateValidationError(
                "timeline-set host clock domains must be unique and ordered"
            )


@dataclass(frozen=True)
class WorkflowStateResolution:
    disposition: WorkflowStateResolutionDisposition
    interval: WorkflowStateInterval | None
    reason_code: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, WorkflowStateResolutionDisposition):
            raise WorkflowStateValidationError("resolution disposition is invalid")
        if self.disposition is WorkflowStateResolutionDisposition.MATCHED:
            if self.interval is None or self.reason_code is not None:
                raise WorkflowStateValidationError("matched resolution is invalid")
        elif (
            self.interval is not None
            and self.disposition
            is not WorkflowStateResolutionDisposition.UNTRUSTED_INTERVAL
        ):
            raise WorkflowStateValidationError("unmatched resolution cannot select interval")
        elif not isinstance(self.reason_code, str) or not self.reason_code:
            raise WorkflowStateValidationError("unmatched resolution requires reason")
