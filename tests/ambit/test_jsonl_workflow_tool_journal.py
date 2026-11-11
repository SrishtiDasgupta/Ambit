from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

import json

import pytest

from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.workflow_tool_protocol import (
    ToolAuthorizationDisposition,
    WorkflowToolCall,
    WorkflowToolExchange,
    WorkflowToolName,
    WorkflowToolProtocolError,
    WorkflowToolResult,
    WorkflowToolResultOutcome,
)
from src.ambit.storage.jsonl_workflow_tool_journal import (
    WorkflowToolJournalDecodeError,
    decode_workflow_tool_journal,
    encode_workflow_tool_journal,
)
from src.ambit.workflow_tool_journal import replay_workflow_tool_journal


RUN_ID = "lammps-run-001"


def exchanges() -> tuple[WorkflowToolExchange, ...]:
    return (
        WorkflowToolExchange(
            call=WorkflowToolCall(
                RUN_ID,
                1,
                WorkflowStageV02.PREPARE,
                WorkflowToolName.PREPARE_RUN,
            ),
            result=WorkflowToolResult(
                RUN_ID,
                1,
                WorkflowToolName.PREPARE_RUN,
                ToolAuthorizationDisposition.ALLOWED,
                WorkflowToolResultOutcome.SUCCEEDED,
                "workspace-created",
                ("workspace-prepared",),
            ),
            elapsed_wall_time_seconds=1,
            authorization_elapsed_wall_time_seconds=0,
        ),
        WorkflowToolExchange(
            call=WorkflowToolCall(
                RUN_ID,
                2,
                WorkflowStageV02.SUBMIT_OR_LAUNCH,
                WorkflowToolName.SUBMIT_ATTEMPT,
                operation_id="lammps-attempt",
                launch=WorkflowLaunchRequest(nodes=1, tasks=2),
            ),
            result=WorkflowToolResult(
                RUN_ID,
                2,
                WorkflowToolName.SUBMIT_ATTEMPT,
                ToolAuthorizationDisposition.ALLOWED,
                WorkflowToolResultOutcome.SUCCEEDED,
                "attempt-created",
                ("attempt-submitted",),
                attempt_id="attempt-1",
            ),
            elapsed_wall_time_seconds=2,
            authorization_elapsed_wall_time_seconds=1,
        ),
    )


def test_journal_has_canonical_round_trip_and_independent_replay() -> None:
    payload = encode_workflow_tool_journal(exchanges())

    assert decode_workflow_tool_journal(payload) == exchanges()
    assert payload.endswith(b"\n")
    state = replay_workflow_tool_journal(
        contract=lammps_workflow_tool_contract(),
        machine=lammps_workflow_state_machine(),
        run_id=RUN_ID,
        exchanges=decode_workflow_tool_journal(payload),
    )
    assert state.stage is WorkflowStageV02.MONITOR
    assert state.bound_attempt_ids == ("attempt-1",)


def test_journal_rejects_tampering_and_noncanonical_json() -> None:
    payload = encode_workflow_tool_journal(exchanges())
    lines = payload.splitlines()
    record = json.loads(lines[0])
    record["result"]["transition_triggers"] = ["validator-passed"]
    lines[0] = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    changed = b"\n".join(lines) + b"\n"

    decoded = decode_workflow_tool_journal(changed)
    with pytest.raises(WorkflowToolProtocolError, match="transition sequence"):
        replay_workflow_tool_journal(
            contract=lammps_workflow_tool_contract(),
            machine=lammps_workflow_state_machine(),
            run_id=RUN_ID,
            exchanges=decoded,
        )

    pretty = json.dumps(json.loads(payload.splitlines()[0])).encode() + b"\n"
    with pytest.raises(WorkflowToolJournalDecodeError, match="noncanonical"):
        decode_workflow_tool_journal(pretty)
