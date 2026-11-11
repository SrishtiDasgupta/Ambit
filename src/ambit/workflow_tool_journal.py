"""Independent replay of the controller-facing workflow-tool journal."""

from __future__ import annotations

from .schemas.workflow_tool_protocol import (
    WorkflowStateMachine,
    WorkflowToolContract,
    WorkflowToolExchange,
    WorkflowToolProtocolError,
    WorkflowToolRuntimeState,
    initial_workflow_tool_runtime_state,
    record_workflow_tool_result,
)


def replay_workflow_tool_journal(
    *,
    contract: WorkflowToolContract,
    machine: WorkflowStateMachine,
    run_id: str,
    exchanges: tuple[WorkflowToolExchange, ...],
) -> WorkflowToolRuntimeState:
    """Replay every exchange from an empty state and return the derived state."""

    if not isinstance(exchanges, tuple) or any(
        not isinstance(item, WorkflowToolExchange) for item in exchanges
    ):
        raise WorkflowToolProtocolError("tool journal must be a tuple of exchanges")
    state = initial_workflow_tool_runtime_state(run_id, machine)
    for exchange in exchanges:
        state = record_workflow_tool_result(
            contract=contract,
            machine=machine,
            state=state,
            call=exchange.call,
            result=exchange.result,
            elapsed_wall_time_seconds=exchange.elapsed_wall_time_seconds,
            authorization_elapsed_wall_time_seconds=exchange.authorization_elapsed_wall_time_seconds,
        )
    return state
