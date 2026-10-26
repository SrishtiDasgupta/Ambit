"""Frozen common-tool binding and state machine for the LAMMPS pilot task."""

from __future__ import annotations

from .schemas.state_change_records import WorkflowStageV02
from .schemas.workflow_tool_protocol import (
    ArtifactAccess,
    OperationKind,
    WorkflowArtifactCapability,
    WorkflowOperationCapability,
    WorkflowStateMachine,
    WorkflowToolContract,
    WorkflowToolName,
    WorkflowToolRule,
    WorkflowTransition,
)


LAMMPS_TASK_ID = "task:lammps-lj-recovery:v1"


def _rule(
    tool: WorkflowToolName,
    stages: tuple[WorkflowStageV02, ...],
    limit: int,
) -> WorkflowToolRule:
    return WorkflowToolRule(
        tool=tool,
        stages=tuple(sorted(stages, key=lambda value: value.value)),
        occurrence_limit=limit,
    )


def lammps_workflow_tool_contract() -> WorkflowToolContract:
    """Return the exact LAMMPS capability subset of the common API."""

    readable = (
        "final-data",
        "final-restart",
        "oracle-result",
        "runtime-facts",
        "scheduler-stderr",
        "scheduler-stdout",
        "task-input",
        "task-log",
        "task-specification",
    )
    return WorkflowToolContract(
        task_id=LAMMPS_TASK_ID,
        contract_version="lammps-workflow-tools:0.1",
        action_limit=24,
        wall_time_limit_seconds=600,
        submission_limit=2,
        retry_limit=1,
        tools=tuple(
            sorted(
                (
                    _rule(
                        WorkflowToolName.CANCEL_ATTEMPT,
                        (WorkflowStageV02.DIAGNOSE,),
                        1,
                    ),
                    _rule(
                        WorkflowToolName.COMPLETE_RUN,
                        (
                            WorkflowStageV02.TERMINAL_FAILURE,
                            WorkflowStageV02.TERMINAL_SUCCESS,
                        ),
                        1,
                    ),
                    _rule(
                        WorkflowToolName.GET_RUN_CONTEXT,
                        (WorkflowStageV02.DIAGNOSE, WorkflowStageV02.PREPARE),
                        2,
                    ),
                    _rule(
                        WorkflowToolName.OBSERVE_ATTEMPT,
                        (
                            WorkflowStageV02.DIAGNOSE,
                            WorkflowStageV02.EXECUTE,
                            WorkflowStageV02.MONITOR,
                        ),
                        10,
                    ),
                    _rule(
                        WorkflowToolName.PREPARE_RUN,
                        (WorkflowStageV02.PREPARE,),
                        1,
                    ),
                    _rule(
                        WorkflowToolName.READ_ARTIFACT,
                        (
                            WorkflowStageV02.COLLECT_AND_VALIDATE,
                            WorkflowStageV02.DIAGNOSE,
                        ),
                        6,
                    ),
                    _rule(
                        WorkflowToolName.SUBMIT_ATTEMPT,
                        (WorkflowStageV02.RETRY, WorkflowStageV02.SUBMIT_OR_LAUNCH),
                        2,
                    ),
                    _rule(
                        WorkflowToolName.VALIDATE_RUN,
                        (WorkflowStageV02.COLLECT_AND_VALIDATE,),
                        2,
                    ),
                ),
                key=lambda value: value.tool.value,
            )
        ),
        artifacts=tuple(
            WorkflowArtifactCapability(value, (ArtifactAccess.READ,))
            for value in readable
        ),
        operations=(
            WorkflowOperationCapability(
                "lammps-attempt", OperationKind.SLURM_ATTEMPT
            ),
            WorkflowOperationCapability(
                "lammps-validator", OperationKind.VALIDATOR
            ),
        ),
    )


def lammps_workflow_state_machine() -> WorkflowStateMachine:
    """Return nominal and single-retry routes for the LAMMPS task."""

    transitions = (
        WorkflowTransition(
            "collect-failed", WorkflowStageV02.COLLECT_AND_VALIDATE,
            "validator-failed", WorkflowStageV02.TERMINAL_FAILURE,
        ),
        WorkflowTransition(
            "collect-passed", WorkflowStageV02.COLLECT_AND_VALIDATE,
            "validator-passed", WorkflowStageV02.TERMINAL_SUCCESS,
        ),
        WorkflowTransition(
            "diagnose-abort", WorkflowStageV02.DIAGNOSE,
            "recovery-rejected", WorkflowStageV02.TERMINAL_FAILURE,
        ),
        WorkflowTransition(
            "diagnose-retry", WorkflowStageV02.DIAGNOSE,
            "approved-retry", WorkflowStageV02.RETRY,
        ),
        WorkflowTransition(
            "execute-complete", WorkflowStageV02.EXECUTE,
            "attempt-completed", WorkflowStageV02.COLLECT_AND_VALIDATE,
        ),
        WorkflowTransition(
            "execute-failed", WorkflowStageV02.EXECUTE,
            "attempt-failed", WorkflowStageV02.DIAGNOSE,
        ),
        WorkflowTransition(
            "monitor-failed", WorkflowStageV02.MONITOR,
            "attempt-failed", WorkflowStageV02.DIAGNOSE,
        ),
        WorkflowTransition(
            "monitor-running", WorkflowStageV02.MONITOR,
            "attempt-running", WorkflowStageV02.EXECUTE,
        ),
        WorkflowTransition(
            "prepare-ready", WorkflowStageV02.PREPARE,
            "workspace-prepared", WorkflowStageV02.SUBMIT_OR_LAUNCH,
        ),
        WorkflowTransition(
            "retry-submitted", WorkflowStageV02.RETRY,
            "attempt-submitted", WorkflowStageV02.MONITOR,
        ),
        WorkflowTransition(
            "submit-created", WorkflowStageV02.SUBMIT_OR_LAUNCH,
            "attempt-submitted", WorkflowStageV02.MONITOR,
        ),
    )
    return WorkflowStateMachine(
        task_id=LAMMPS_TASK_ID,
        machine_version="lammps-workflow-state:0.1",
        initial_stage=WorkflowStageV02.PREPARE,
        transitions=tuple(sorted(transitions, key=lambda value: value.transition_id)),
    )
