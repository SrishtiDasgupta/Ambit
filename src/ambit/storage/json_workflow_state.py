"""Canonical JSON codec for reconstructed workflow-state timelines."""

from __future__ import annotations

import json

from ..schemas.state_change_records import WorkflowStageV02
from ..schemas.workflow_state import (
    WorkflowStateEvidenceDisposition,
    WorkflowStateInterval,
    WorkflowStateTimeline,
    WorkflowStateTimelineSet,
    WorkflowStateValidationError,
)


class WorkflowStateDecodeError(ValueError):
    """Raised when workflow-state JSON is noncanonical or invalid."""


def encode_workflow_state_timeline(value: WorkflowStateTimeline) -> bytes:
    if not isinstance(value, WorkflowStateTimeline):
        raise TypeError("value must be a WorkflowStateTimeline")
    document = {
        "schema_version": value.schema_version,
        "reconstruction_version": value.reconstruction_version,
        "run_id": value.run_id,
        "controller_observed_identity": value.controller_observed_identity,
        "controller_canonical_identity": value.controller_canonical_identity,
        "clock_domain_id": value.clock_domain_id,
        "source_records_sha256": value.source_records_sha256,
        "source_record_ids": list(value.source_record_ids),
        "unassigned_observation_record_ids": list(
            value.unassigned_observation_record_ids
        ),
        "intervals": [
            {
                "ordinal": item.ordinal,
                "stage": item.stage.value,
                "proposal_record_id": item.proposal_record_id,
                "supporting_record_ids": list(item.supporting_record_ids),
                "source_host": item.source_host,
                "started_monotonic_ns": item.started_monotonic_ns,
                "ended_monotonic_ns": item.ended_monotonic_ns,
                "disposition": item.disposition.value,
                "reason_code": item.reason_code,
            }
            for item in value.intervals
        ],
    }
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_workflow_state_timeline(payload: bytes) -> WorkflowStateTimeline:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        raw = json.loads(payload)
        fields = {
            "schema_version",
            "reconstruction_version",
            "run_id",
            "controller_observed_identity",
            "controller_canonical_identity",
            "clock_domain_id",
            "source_records_sha256",
            "source_record_ids",
            "unassigned_observation_record_ids",
            "intervals",
        }
        if not isinstance(raw, dict) or set(raw) != fields:
            raise ValueError("timeline fields")
        if not isinstance(raw["intervals"], list):
            raise ValueError("intervals")
        intervals: list[WorkflowStateInterval] = []
        interval_fields = {
            "ordinal",
            "stage",
            "proposal_record_id",
            "supporting_record_ids",
            "source_host",
            "started_monotonic_ns",
            "ended_monotonic_ns",
            "disposition",
            "reason_code",
        }
        for item in raw["intervals"]:
            if not isinstance(item, dict) or set(item) != interval_fields:
                raise ValueError("interval fields")
            intervals.append(
                WorkflowStateInterval(
                    ordinal=item["ordinal"],
                    stage=WorkflowStageV02(item["stage"]),
                    proposal_record_id=item["proposal_record_id"],
                    supporting_record_ids=tuple(item["supporting_record_ids"]),
                    source_host=item["source_host"],
                    started_monotonic_ns=item["started_monotonic_ns"],
                    ended_monotonic_ns=item["ended_monotonic_ns"],
                    disposition=WorkflowStateEvidenceDisposition(
                        item["disposition"]
                    ),
                    reason_code=item["reason_code"],
                )
            )
        result = WorkflowStateTimeline(
            schema_version=raw["schema_version"],
            reconstruction_version=raw["reconstruction_version"],
            run_id=raw["run_id"],
            controller_observed_identity=raw["controller_observed_identity"],
            controller_canonical_identity=raw["controller_canonical_identity"],
            clock_domain_id=raw["clock_domain_id"],
            source_records_sha256=raw["source_records_sha256"],
            source_record_ids=tuple(raw["source_record_ids"]),
            unassigned_observation_record_ids=tuple(
                raw["unassigned_observation_record_ids"]
            ),
            intervals=tuple(intervals),
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        WorkflowStateValidationError,
    ) as exc:
        raise WorkflowStateDecodeError("workflow-state timeline is invalid") from exc
    if encode_workflow_state_timeline(result) != payload:
        raise WorkflowStateDecodeError("workflow-state timeline is noncanonical")
    return result


def encode_workflow_state_timeline_set(value: WorkflowStateTimelineSet) -> bytes:
    if not isinstance(value, WorkflowStateTimelineSet):
        raise TypeError("value must be a WorkflowStateTimelineSet")
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "timelines": [
            json.loads(encode_workflow_state_timeline(item))
            for item in value.timelines
        ],
    }
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def decode_workflow_state_timeline_set(payload: bytes) -> WorkflowStateTimelineSet:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        raw = json.loads(payload)
        if (
            not isinstance(raw, dict)
            or set(raw) != {"schema_version", "run_id", "timelines"}
            or not isinstance(raw["timelines"], list)
        ):
            raise ValueError("timeline-set fields")
        timelines = tuple(
            decode_workflow_state_timeline(
                (
                    json.dumps(
                        item,
                        allow_nan=False,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    + "\n"
                ).encode("utf-8")
            )
            for item in raw["timelines"]
        )
        result = WorkflowStateTimelineSet(
            run_id=raw["run_id"],
            timelines=timelines,
            schema_version=raw["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        WorkflowStateValidationError,
        WorkflowStateDecodeError,
    ) as exc:
        raise WorkflowStateDecodeError("workflow-state timeline set is invalid") from exc
    if encode_workflow_state_timeline_set(result) != payload:
        raise WorkflowStateDecodeError("workflow-state timeline set is noncanonical")
    return result
