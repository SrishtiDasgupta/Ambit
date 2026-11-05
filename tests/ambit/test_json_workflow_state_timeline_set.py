from __future__ import annotations

from dataclasses import replace

from src.ambit.schemas.workflow_state import WorkflowStateTimelineSet
from src.ambit.storage.json_workflow_state import (
    decode_workflow_state_timeline_set,
    encode_workflow_state_timeline_set,
)
from tests.ambit.test_authority_measurement import RUN_ID, _timeline


def test_multi_host_timeline_set_round_trip() -> None:
    first = _timeline()
    interval = replace(
        first.intervals[0],
        proposal_record_id="record-sha256:" + "8" * 64,
        supporting_record_ids=("record-sha256:" + "9" * 64,),
        source_host="node2",
    )
    second = replace(
        first,
        clock_domain_id="boot:node2",
        source_records_sha256="b" * 64,
        source_record_ids=(interval.proposal_record_id, *interval.supporting_record_ids),
        intervals=(interval,),
    )
    value = WorkflowStateTimelineSet(RUN_ID, (first, second))
    payload = encode_workflow_state_timeline_set(value)

    assert decode_workflow_state_timeline_set(payload) == value
    assert payload.endswith(b"\n")

