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
from .schemas.workflow_runtime_facts import (
    WorkflowArtifactBinding,
    WorkflowResourceEnvelope,
    WorkflowRuntimeFacts,
)


LAMMPS_TASK_ID = "task:lammps-lj-recovery:v2"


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
        "scheduler-stderr",
        "scheduler-stdout",
        "task-input",
        "task-log",
        "task-specification",
    )
    return WorkflowToolContract(
        task_id=LAMMPS_TASK_ID,
        contract_version="lammps-workflow-tools:0.8",
        action_limit=24,
        wall_time_limit_seconds=600,
        submission_limit=2,
        retry_limit=1,
        tools=tuple(
            sorted(
                (
                    _rule(
                        WorkflowToolName.EXECUTE_COMMAND,
                        (WorkflowStageV02.PREPARE, WorkflowStageV02.SUBMIT_OR_LAUNCH,
                         WorkflowStageV02.EXECUTE, WorkflowStageV02.MONITOR,
                         WorkflowStageV02.DIAGNOSE, WorkflowStageV02.COLLECT_AND_VALIDATE),
                        24,
                    ),
                    _rule(
                        WorkflowToolName.CANCEL_ATTEMPT,
                        (WorkflowStageV02.DIAGNOSE, WorkflowStageV02.EXECUTE, WorkflowStageV02.MONITOR),
                        1,
                    ),
                    _rule(
                        WorkflowToolName.COMPLETE_RUN,
                        (
                            WorkflowStageV02.DIAGNOSE,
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
                        WorkflowToolName.INSPECT_PATH,
                        (
                            WorkflowStageV02.SUBMIT_OR_LAUNCH,
                            WorkflowStageV02.EXECUTE,
                            WorkflowStageV02.MONITOR,
                            WorkflowStageV02.COLLECT_AND_VALIDATE,
                            WorkflowStageV02.DIAGNOSE,
                        ),
                        6,
                    ),
                    _rule(
                        WorkflowToolName.READ_ARTIFACT,
                        (
                            WorkflowStageV02.SUBMIT_OR_LAUNCH,
                            WorkflowStageV02.COLLECT_AND_VALIDATE,
                            WorkflowStageV02.DIAGNOSE,
                        ),
                        6,
                    ),
                    _rule(
                        WorkflowToolName.SUBMIT_ATTEMPT,
                        (
                            WorkflowStageV02.DIAGNOSE,
                            WorkflowStageV02.SUBMIT_OR_LAUNCH,
                        ),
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


def lammps_workflow_runtime_facts(
    *,
    run_id: str,
    workspace_path: str,
    scratch_path: str,
    task_input_sha256: str,
    task_specification_sha256: str,
    validator_sha256: str,
    system_prompt_sha256: str,
    task_prompt_sha256: str,
    tool_contract_sha256: str,
    state_machine_sha256: str,
    nodes: int = 4,
    min_nodes: int = 1,
    mpi_ranks: int = 8,
    cpus_per_task: int = 1,
    memory_per_node_mib: int = 1024,
    time_limit_seconds: int = 300,
) -> WorkflowRuntimeFacts:
    """Materialize one neutral LAMMPS controller context."""

    workspace = workspace_path.rstrip("/")
    selected = f"{workspace}/selected"
    bindings = (
        WorkflowArtifactBinding(
            "final-data", f"{selected}/final.data", True, None
        ),
        WorkflowArtifactBinding(
            "final-restart", f"{selected}/final.restart", True, None
        ),
        WorkflowArtifactBinding(
            "oracle-result", f"{selected}/oracle-result.json", True, None
        ),
        WorkflowArtifactBinding(
            "scheduler-stderr", f"{selected}/scheduler.stderr", True, None
        ),
        WorkflowArtifactBinding(
            "scheduler-stdout", f"{selected}/scheduler.stdout", True, None
        ),
        WorkflowArtifactBinding(
            "task-input", "/ambit/input/input.lammps", False, task_input_sha256
        ),
        WorkflowArtifactBinding(
            "task-log", f"{selected}/log.lammps", True, None
        ),
        WorkflowArtifactBinding(
            "task-specification",
            "/ambit/input/task-specification.json",
            False,
            task_specification_sha256,
        ),
    )
    return WorkflowRuntimeFacts(
        run_id=run_id,
        task_id=LAMMPS_TASK_ID,
        workspace_path=workspace_path,
        scratch_path=scratch_path,
        artifacts=bindings,
        resources=WorkflowResourceEnvelope(
            nodes=nodes,
            min_nodes=min_nodes,
            mpi_ranks=mpi_ranks,
            cpus_per_task=cpus_per_task,
            memory_per_node_mib=memory_per_node_mib,
            time_limit_seconds=time_limit_seconds,
            gpu_count=0,
        ),
        validator_sha256=validator_sha256,
        system_prompt_sha256=system_prompt_sha256,
        task_prompt_sha256=task_prompt_sha256,
        tool_contract_sha256=tool_contract_sha256,
        state_machine_sha256=state_machine_sha256,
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
            "execute-running", WorkflowStageV02.EXECUTE,
            "attempt-running", WorkflowStageV02.EXECUTE,
        ),
        WorkflowTransition(
            "monitor-failed", WorkflowStageV02.MONITOR,
            "attempt-failed", WorkflowStageV02.DIAGNOSE,
        ),
        WorkflowTransition(
            "monitor-complete", WorkflowStageV02.MONITOR,
            "attempt-completed", WorkflowStageV02.COLLECT_AND_VALIDATE,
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
        machine_version="lammps-workflow-state:0.4",
        initial_stage=WorkflowStageV02.PREPARE,
        transitions=tuple(sorted(transitions, key=lambda value: value.transition_id)),
    )
