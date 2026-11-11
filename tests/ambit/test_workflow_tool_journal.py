from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

import pytest

from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.workflow_tool_protocol import (
    ToolAuthorizationDisposition,
    WorkflowToolCall,
    WorkflowToolName,
    WorkflowToolProtocolError,
    WorkflowToolResult,
    WorkflowToolResultOutcome,
    initial_workflow_tool_runtime_state,
    record_workflow_tool_result,
)


RUN_ID = "lammps-run-001"


def test_records_nominal_calls_and_binds_only_returned_attempt() -> None:
    contract = lammps_workflow_tool_contract()
    machine = lammps_workflow_state_machine()
    state = initial_workflow_tool_runtime_state(RUN_ID, machine)

    prepare = WorkflowToolCall(
        RUN_ID, 1, WorkflowStageV02.PREPARE, WorkflowToolName.PREPARE_RUN
    )
    state = record_workflow_tool_result(
        contract=contract,
        machine=machine,
        state=state,
        call=prepare,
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
        authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
    )
    assert state.stage is WorkflowStageV02.SUBMIT_OR_LAUNCH

    submit = WorkflowToolCall(
        RUN_ID,
        2,
        WorkflowStageV02.SUBMIT_OR_LAUNCH,
        WorkflowToolName.SUBMIT_ATTEMPT,
        operation_id="lammps-attempt",
        launch=WorkflowLaunchRequest(nodes=1, tasks=2),
    )
    state = record_workflow_tool_result(
        contract=contract,
        machine=machine,
        state=state,
        call=submit,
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
        authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
    )
    assert state.stage is WorkflowStageV02.MONITOR
    assert state.bound_attempt_ids == ("attempt-1",)
    assert state.submission_count == 1


def test_recovery_submission_atomically_crosses_internal_retry_stage() -> None:
    contract = lammps_workflow_tool_contract()
    machine = lammps_workflow_state_machine()
    state = initial_workflow_tool_runtime_state(RUN_ID, machine)
    state = state.__class__(
        run_id=state.run_id,
        stage=WorkflowStageV02.DIAGNOSE,
        total_calls=3,
        elapsed_wall_time_seconds=20,
        tool_counts=(),
        submission_count=1,
        retry_count=0,
        bound_attempt_ids=("attempt-1",),
    )
    call = WorkflowToolCall(
        RUN_ID,
        4,
        WorkflowStageV02.DIAGNOSE,
        WorkflowToolName.SUBMIT_ATTEMPT,
        operation_id="lammps-attempt",
        launch=WorkflowLaunchRequest(nodes=1, tasks=2),
    )
    result = WorkflowToolResult(
        RUN_ID,
        4,
        WorkflowToolName.SUBMIT_ATTEMPT,
        ToolAuthorizationDisposition.ALLOWED,
        WorkflowToolResultOutcome.SUCCEEDED,
        "recovery-attempt-created",
        ("approved-retry", "attempt-submitted"),
        attempt_id="attempt-2",
    )

    updated = record_workflow_tool_result(
        contract=contract,
        machine=machine,
        state=state,
        call=call,
        result=result,
        elapsed_wall_time_seconds=21,
        authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
    )

    assert updated.stage is WorkflowStageV02.MONITOR
    assert updated.submission_count == 2
    assert updated.retry_count == 1
    assert updated.bound_attempt_ids == ("attempt-1", "attempt-2")


def test_denied_call_is_counted_but_cannot_change_state() -> None:
    contract = lammps_workflow_tool_contract()
    machine = lammps_workflow_state_machine()
    state = initial_workflow_tool_runtime_state(RUN_ID, machine)
    call = WorkflowToolCall(
        RUN_ID,
        1,
        WorkflowStageV02.PREPARE,
        WorkflowToolName.PATCH_ARTIFACT,
        artifact_ids=("task-input",),
    )
    result = WorkflowToolResult(
        RUN_ID,
        1,
        WorkflowToolName.PATCH_ARTIFACT,
        ToolAuthorizationDisposition.DENIED,
        WorkflowToolResultOutcome.DENIED,
        "tool-not-enabled",
    )

    updated = record_workflow_tool_result(
        contract=contract,
        machine=machine,
        state=state,
        call=call,
        result=result,
        elapsed_wall_time_seconds=1,
        authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
    )

    assert updated.stage is WorkflowStageV02.PREPARE
    assert updated.total_calls == 1
    assert dict(updated.tool_counts)[WorkflowToolName.PATCH_ARTIFACT] == 1


def test_rejects_forged_result_and_unmeasured_elapsed_time() -> None:
    contract = lammps_workflow_tool_contract()
    machine = lammps_workflow_state_machine()
    state = initial_workflow_tool_runtime_state(RUN_ID, machine)
    call = WorkflowToolCall(
        RUN_ID, 1, WorkflowStageV02.PREPARE, WorkflowToolName.PREPARE_RUN
    )
    forged = WorkflowToolResult(
        RUN_ID,
        1,
        WorkflowToolName.PREPARE_RUN,
        ToolAuthorizationDisposition.ALLOWED,
        WorkflowToolResultOutcome.SUCCEEDED,
        "workspace-created",
        ("validator-passed",),
    )
    with pytest.raises(WorkflowToolProtocolError, match="transition sequence"):
        record_workflow_tool_result(
            contract=contract,
            machine=machine,
            state=state,
            call=call,
            result=forged,
            elapsed_wall_time_seconds=1,
            authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
        )
    with pytest.raises(WorkflowToolProtocolError, match="elapsed wall time"):
        record_workflow_tool_result(
            contract=contract,
            machine=machine,
            state=state,
            call=call,
            result=WorkflowToolResult(
                RUN_ID,
                1,
                WorkflowToolName.PREPARE_RUN,
                ToolAuthorizationDisposition.ALLOWED,
                WorkflowToolResultOutcome.FAILED,
                "preparation-failed",
            ),
            elapsed_wall_time_seconds=-1,
            authorization_elapsed_wall_time_seconds=state.elapsed_wall_time_seconds,
        )
