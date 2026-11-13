from __future__ import annotations

from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest
from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest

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
    WorkflowToolRuntimeState,
    authorize_workflow_tool_call,
)


RUN_ID = "lammps-run-001"


def state(
    *,
    stage: WorkflowStageV02 = WorkflowStageV02.PREPARE,
    calls: int = 0,
    elapsed: int = 0,
    counts: tuple[tuple[WorkflowToolName, int], ...] = (),
    submissions: int = 0,
    retries: int = 0,
    attempts: tuple[str, ...] = (),
) -> WorkflowToolRuntimeState:
    return WorkflowToolRuntimeState(
        run_id=RUN_ID,
        stage=stage,
        total_calls=calls,
        elapsed_wall_time_seconds=elapsed,
        tool_counts=tuple(sorted(counts, key=lambda value: value[0].value)),
        submission_count=submissions,
        retry_count=retries,
        bound_attempt_ids=tuple(sorted(attempts)),
    )


def call(
    tool: WorkflowToolName,
    stage: WorkflowStageV02,
    *,
    run_id: str = RUN_ID,
    artifacts: tuple[str, ...] = (),
    operation: str | None = None,
    attempt: str | None = None,
    sequence: int = 1,
) -> WorkflowToolCall:
    return WorkflowToolCall(
        run_id=run_id,
        sequence=sequence,
        stage=stage,
        tool=tool,
        artifact_ids=artifacts,
        operation_id=operation,
        launch=WorkflowLaunchRequest(nodes=1, tasks=2) if tool is WorkflowToolName.SUBMIT_ATTEMPT else None,
        observation=WorkflowObservationRequest(wait_seconds=0) if tool is WorkflowToolName.OBSERVE_ATTEMPT else None,
        attempt_id=attempt,
    )


def disposition(value: WorkflowToolCall, runtime: WorkflowToolRuntimeState | None = None):
    return authorize_workflow_tool_call(
        contract=lammps_workflow_tool_contract(),
        state=runtime or state(stage=value.stage),
        call=value,
    )


def test_common_api_has_exactly_the_declared_fourteen_tools() -> None:
    assert {value.value for value in WorkflowToolName} == {
        "get_run_context", "prepare_run", "submit_attempt", "observe_attempt",
        "cancel_attempt", "validate_run", "complete_run", "read_artifact",
        "create_artifact", "patch_artifact", "transfer_artifact", "execute_step",
        "inspect_path", "execute_command",
    }


def test_lammps_binds_only_its_required_common_capabilities() -> None:
    contract = lammps_workflow_tool_contract()
    assert contract.action_limit == 24
    assert contract.wall_time_limit_seconds == 600
    assert contract.submission_limit == 2
    assert contract.retry_limit == 1
    assert {value.tool for value in contract.tools} == {
        WorkflowToolName.GET_RUN_CONTEXT,
        WorkflowToolName.PREPARE_RUN,
        WorkflowToolName.SUBMIT_ATTEMPT,
        WorkflowToolName.OBSERVE_ATTEMPT,
        WorkflowToolName.READ_ARTIFACT,
        WorkflowToolName.INSPECT_PATH,
        WorkflowToolName.EXECUTE_COMMAND,
        WorkflowToolName.CANCEL_ATTEMPT,
        WorkflowToolName.VALIDATE_RUN,
        WorkflowToolName.COMPLETE_RUN,
    }
    command_rule = next(value for value in contract.tools
                        if value.tool is WorkflowToolName.EXECUTE_COMMAND)
    assert command_rule.occurrence_limit == 24
    assert set(command_rule.stages) == {
        WorkflowStageV02.PREPARE,
        WorkflowStageV02.SUBMIT_OR_LAUNCH,
        WorkflowStageV02.EXECUTE,
        WorkflowStageV02.MONITOR,
        WorkflowStageV02.DIAGNOSE,
        WorkflowStageV02.COLLECT_AND_VALIDATE,
    }
    assert "runtime-facts" not in {
        value.artifact_id for value in contract.artifacts
    }


def test_nominal_and_fault_routes_are_exact_and_terminal() -> None:
    machine = lammps_workflow_state_machine()
    nominal = (
        "workspace-prepared", "attempt-submitted", "attempt-running",
        "attempt-completed", "validator-passed",
    )
    stage = machine.initial_stage
    for trigger in nominal:
        stage = machine.advance(stage, trigger)
    assert stage is WorkflowStageV02.TERMINAL_SUCCESS

    stage = WorkflowStageV02.EXECUTE
    assert machine.advance(stage, "attempt-running") is WorkflowStageV02.EXECUTE

    fast = (
        "workspace-prepared", "attempt-submitted", "attempt-completed",
        "validator-passed",
    )
    stage = machine.initial_stage
    for trigger in fast:
        stage = machine.advance(stage, trigger)
    assert stage is WorkflowStageV02.TERMINAL_SUCCESS

    fault = (
        "workspace-prepared", "attempt-submitted", "attempt-failed",
        "approved-retry", "attempt-submitted", "attempt-running",
        "attempt-completed", "validator-passed",
    )
    stage = machine.initial_stage
    for trigger in fault:
        stage = machine.advance(stage, trigger)
    assert stage is WorkflowStageV02.TERMINAL_SUCCESS
    with pytest.raises(WorkflowToolProtocolError, match="not admitted"):
        machine.advance(stage, "attempt-submitted")


def test_submit_and_bound_attempt_observation_are_allowed() -> None:
    submitted = disposition(
        call(
            WorkflowToolName.SUBMIT_ATTEMPT,
            WorkflowStageV02.SUBMIT_OR_LAUNCH,
            operation="lammps-attempt",
        )
    )
    observed = disposition(
        call(
            WorkflowToolName.OBSERVE_ATTEMPT,
            WorkflowStageV02.MONITOR,
            attempt="attempt-1",
        ),
        state(
            stage=WorkflowStageV02.MONITOR,
            attempts=("attempt-1",),
            submissions=1,
        ),
    )
    assert submitted.disposition is ToolAuthorizationDisposition.ALLOWED
    assert observed.disposition is ToolAuthorizationDisposition.ALLOWED


def test_attempt_scoped_artifact_read_requires_a_bound_attempt() -> None:
    runtime = state(
        stage=WorkflowStageV02.DIAGNOSE,
        attempts=("attempt-1",),
        submissions=1,
    )
    allowed = disposition(
        call(
            WorkflowToolName.READ_ARTIFACT,
            WorkflowStageV02.DIAGNOSE,
            artifacts=("task-log",),
            attempt="attempt-1",
        ),
        runtime,
    )
    denied = disposition(
        call(
            WorkflowToolName.READ_ARTIFACT,
            WorkflowStageV02.DIAGNOSE,
            artifacts=("task-log",),
            attempt="attempt-2",
        ),
        runtime,
    )

    assert allowed.disposition is ToolAuthorizationDisposition.ALLOWED
    assert denied.reason == "attempt-not-bound-to-run"


@pytest.mark.parametrize(
    ("requested", "runtime", "reason"),
    [
        (
            call(WorkflowToolName.GET_RUN_CONTEXT, WorkflowStageV02.PREPARE, run_id="other-run"),
            state(stage=WorkflowStageV02.DIAGNOSE),
            "cross-run-reference",
        ),
        (
            call(WorkflowToolName.PATCH_ARTIFACT, WorkflowStageV02.PREPARE, artifacts=("task-input",)),
            state(),
            "tool-not-enabled",
        ),
        (
            call(WorkflowToolName.READ_ARTIFACT, WorkflowStageV02.DIAGNOSE, artifacts=("other-users-log",)),
            state(stage=WorkflowStageV02.DIAGNOSE),
            "artifact-not-declared",
        ),
        (
            call(WorkflowToolName.OBSERVE_ATTEMPT, WorkflowStageV02.MONITOR, attempt="job-999"),
            state(stage=WorkflowStageV02.MONITOR, attempts=("attempt-1",)),
            "attempt-not-bound-to-run",
        ),
        (
            call(WorkflowToolName.SUBMIT_ATTEMPT, WorkflowStageV02.DIAGNOSE, operation="lammps-attempt"),
            state(stage=WorkflowStageV02.DIAGNOSE, submissions=2, retries=1),
            "submission-limit-exceeded",
        ),
        (
            call(
                WorkflowToolName.PREPARE_RUN,
                WorkflowStageV02.PREPARE,
                sequence=25,
            ),
            state(calls=24),
            "action-limit-exceeded",
        ),
        (
            call(WorkflowToolName.PREPARE_RUN, WorkflowStageV02.PREPARE),
            state(elapsed=600),
            "wall-time-limit-exceeded",
        ),
    ],
)
def test_common_policy_denies_excess_and_cross_run_calls(
    requested: WorkflowToolCall,
    runtime: WorkflowToolRuntimeState,
    reason: str,
) -> None:
    result = disposition(requested, runtime)
    assert result.disposition is ToolAuthorizationDisposition.DENIED
    assert result.reason == reason


def test_only_declared_validator_can_run_and_terminal_completion_is_one_shot() -> None:
    wrong = disposition(
        call(
            WorkflowToolName.VALIDATE_RUN,
            WorkflowStageV02.COLLECT_AND_VALIDATE,
            operation="another-validator",
        )
    )
    complete = disposition(
        call(WorkflowToolName.COMPLETE_RUN, WorkflowStageV02.TERMINAL_SUCCESS)
    )
    repeated = disposition(
        call(
            WorkflowToolName.COMPLETE_RUN,
            WorkflowStageV02.TERMINAL_SUCCESS,
            sequence=2,
        ),
        state(
            stage=WorkflowStageV02.TERMINAL_SUCCESS,
            counts=((WorkflowToolName.COMPLETE_RUN, 1),),
            calls=1,
        ),
    )
    assert wrong.reason == "operation-not-admitted"
    assert complete.disposition is ToolAuthorizationDisposition.ALLOWED
    assert repeated.reason == "tool-occurrence-limit-exceeded"


def test_diagnose_can_seal_exhausted_recovery_as_terminal_failure() -> None:
    machine = lammps_workflow_state_machine()
    assert machine.advance(
        WorkflowStageV02.DIAGNOSE, "recovery-rejected"
    ) is WorkflowStageV02.TERMINAL_FAILURE
    completion = disposition(
        call(WorkflowToolName.COMPLETE_RUN, WorkflowStageV02.DIAGNOSE),
        state(stage=WorkflowStageV02.DIAGNOSE),
    )
    assert completion.disposition is ToolAuthorizationDisposition.ALLOWED


def test_caller_cannot_forge_stage_or_call_sequence() -> None:
    wrong_stage = disposition(
        call(WorkflowToolName.READ_ARTIFACT, WorkflowStageV02.DIAGNOSE, artifacts=("task-log",)),
        state(stage=WorkflowStageV02.MONITOR),
    )
    repeated_sequence = disposition(
        call(
            WorkflowToolName.OBSERVE_ATTEMPT,
            WorkflowStageV02.MONITOR,
            attempt="attempt-1",
            sequence=1,
        ),
        state(
            stage=WorkflowStageV02.MONITOR,
            calls=1,
            attempts=("attempt-1",),
        ),
    )
    assert wrong_stage.reason == "stage-disagrees-with-runtime"
    assert repeated_sequence.reason == "call-sequence-disagrees"
