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
    WorkflowToolExchange,
    ToolAuthorizationDisposition,
    WorkflowToolResultOutcome,
)
from .schemas.workflow_runtime_facts import (
    WorkflowArtifactBinding,
    WorkflowResourceEnvelope,
    WorkflowRuntimeFacts,
)


LAMMPS_TASK_ID = "task:lammps-lj-recovery:v2"
AUTHORED_SCRIPT_CONTRACT_VERSION = "0.14"
AUTHORED_SCRIPT_CONTRACT = f"lammps-workflow-tools:{AUTHORED_SCRIPT_CONTRACT_VERSION}"
AUTHORED_SCRIPT_REQUIRED = "authored-script-required"
PREPARED_APPLICATION_VERSION = "0.15"
PREPARED_APPLICATION_CONTRACT = f"lammps-workflow-tools:{PREPARED_APPLICATION_VERSION}"
RELATIVE_PREPARED_APPLICATION_VERSION = "0.16"
RELATIVE_PREPARED_APPLICATION_CONTRACT = f"lammps-workflow-tools:{RELATIVE_PREPARED_APPLICATION_VERSION}"
PREPARED_INPUT_GUIDANCE_VERSION = "0.17"
PREPARED_INPUT_GUIDANCE_CONTRACT = f"lammps-workflow-tools:{PREPARED_INPUT_GUIDANCE_VERSION}"
STAGE_TOOL_SELECTION_VERSION = "0.18"
STAGE_TOOL_SELECTION_CONTRACT = f"lammps-workflow-tools:{STAGE_TOOL_SELECTION_VERSION}"
TOOL_ARGUMENT_VALIDATION_VERSION = "0.19"
TOOL_ARGUMENT_VALIDATION_CONTRACT = f"lammps-workflow-tools:{TOOL_ARGUMENT_VALIDATION_VERSION}"
STAGE_TOOL_SELECTION_CONTRACTS = frozenset({STAGE_TOOL_SELECTION_CONTRACT, TOOL_ARGUMENT_VALIDATION_CONTRACT})
PREPARED_APPLICATION_VERSIONS = (
    PREPARED_APPLICATION_VERSION, RELATIVE_PREPARED_APPLICATION_VERSION, PREPARED_INPUT_GUIDANCE_VERSION,
    STAGE_TOOL_SELECTION_VERSION, TOOL_ARGUMENT_VALIDATION_VERSION,
)
PREPARED_INPUT_GUIDANCE_CONTRACTS = STAGE_TOOL_SELECTION_CONTRACTS | {PREPARED_INPUT_GUIDANCE_CONTRACT}
WORKSPACE_RELATIVE_APPLICATION_CONTRACTS = PREPARED_INPUT_GUIDANCE_CONTRACTS | {RELATIVE_PREPARED_APPLICATION_CONTRACT}
PREPARED_APPLICATION_CONTRACTS = WORKSPACE_RELATIVE_APPLICATION_CONTRACTS | {PREPARED_APPLICATION_CONTRACT}
APPLICATION_LAUNCH_REQUIRED = "application-launch-required"
APPLICATION_LAUNCH_UNAVAILABLE = "application-launch-unavailable"
ATTEMPT_DIAGNOSTICS_SCHEMA = "ambit.lammps-attempt-diagnostics/v0.1"
LAMMPS_ATTEMPT_ARTIFACTS = {
    "final-data": "final.data",
    "final-restart": "final.restart",
    "scheduler-stderr": "batch.stderr",
    "scheduler-stdout": "batch.stdout",
    "task-log": "log.lammps",
}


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


def lammps_workflow_tool_contract(*, version: str = "0.9") -> WorkflowToolContract:
    """Return the exact LAMMPS capability subset of the common API."""

    if version in ('0.13', AUTHORED_SCRIPT_CONTRACT_VERSION, *PREPARED_APPLICATION_VERSIONS):
        from dataclasses import replace
        from .schemas.workflow_tool_protocol import WORKFLOW_TOOL_CONTRACT_SCHEMA_V02
        bounded = lammps_workflow_tool_contract(version='0.11')
        return replace(bounded, contract_version=f'lammps-workflow-tools:{version}',
            action_limit=None, submission_limit=None, retry_limit=None, wall_time_limit_seconds=1800,
            tools=tuple(replace(rule, occurrence_limit=None) for rule in bounded.tools),
            schema_version=WORKFLOW_TOOL_CONTRACT_SCHEMA_V02)
    if version not in {"0.8", "0.9", "0.10", "0.11", "0.12"}:
        raise ValueError("unsupported LAMMPS tool contract version")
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
        contract_version=f"lammps-workflow-tools:{version}",
        action_limit=24,
        wall_time_limit_seconds=18000 if version in {"0.11", "0.12"} else 600,
        submission_limit=2,
        retry_limit=1,
        tools=tuple(
            sorted(
                filter(lambda rule: version not in {"0.10", "0.12"} or rule.tool is not WorkflowToolName.EXECUTE_COMMAND, (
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
                        ((WorkflowStageV02.DIAGNOSE, WorkflowStageV02.PREPARE)
                         if version == "0.8" else
                         (WorkflowStageV02.PREPARE, WorkflowStageV02.SUBMIT_OR_LAUNCH,
                          WorkflowStageV02.EXECUTE, WorkflowStageV02.MONITOR,
                          WorkflowStageV02.DIAGNOSE, WorkflowStageV02.RETRY,
                          WorkflowStageV02.COLLECT_AND_VALIDATE)),
                        2 if version == "0.8" else 24,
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
                )),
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


def lammps_workflow_tool_contract_for_pin(pin: str) -> WorkflowToolContract:
    """Select only an exact supported protocol, preserving sealed history."""
    import hashlib
    from .storage.json_workflow_tool_protocol import encode_workflow_tool_contract

    for version in (*PREPARED_APPLICATION_VERSIONS, AUTHORED_SCRIPT_CONTRACT_VERSION, "0.13", "0.12", "0.11", "0.10", "0.9", "0.8"):
        contract = lammps_workflow_tool_contract(version=version)
        if hashlib.sha256(encode_workflow_tool_contract(contract)).hexdigest() == pin:
            return contract
    raise ValueError("unsupported LAMMPS tool contract pin")


def prepared_application_version_for_pin(pin: str) -> str:
    """Select the prepared-file version bound by the launcher."""
    contract = lammps_workflow_tool_contract_for_pin(pin)
    if contract.contract_version not in PREPARED_APPLICATION_CONTRACTS:
        raise ValueError("prepared application requires a prepared-file tool contract")
    return contract.contract_version.removeprefix("lammps-workflow-tools:")


def lammps_interface_condition(contract: WorkflowToolContract, environment: object) -> dict[str, object]:
    """Disclose the selected interface separately from loop and native coverage."""
    structured = contract.contract_version in {"lammps-workflow-tools:0.10", "lammps-workflow-tools:0.12"}
    script_required = contract.contract_version == AUTHORED_SCRIPT_CONTRACT
    application_required = contract.contract_version in PREPARED_APPLICATION_CONTRACTS
    return {
        **({'count_policy': 'time-bounded-v0.1'} if contract.action_limit is None else {}),
        **({"development_provider_recovery": True, "provider_attempt_limit": 30,
            "provider_timeout_seconds": 180, "provider_waits_seconds": [60, 120, 240],
            "provider_wait_cap_seconds": 300}
           if contract.contract_version in {"lammps-workflow-tools:0.11", "lammps-workflow-tools:0.12"} else {}),
        "name": "structured-tools" if structured else "command-capable",
        "commands_available": not structured and environment is not None,
        "authored_scripts_available": not structured and not application_required and environment is not None,
        "loop_policy": "single-action-observation/v0.1",
        "memory_policy": "own-trial-tools-and-workspace/v0.1",
        **({"authored_script_required": True} if script_required else {}),
        **({"prepared_application_required": True, "prepared_worker_root": "/job"} if application_required else {}),
        **({"workspace_relative_file_paths": True}
           if contract.contract_version in WORKSPACE_RELATIVE_APPLICATION_CONTRACTS else {}),
        "fixed_recipe_available": not (script_required or application_required),
        "backend_restart_validation": "after-successful-attempt",
    }


def validate_lammps_interface_history(
    contract: WorkflowToolContract, exchanges: tuple[WorkflowToolExchange, ...],
) -> None:
    """Check that reinstated exchanges respected the pinned submission interface."""
    structured = contract.contract_version in {"lammps-workflow-tools:0.10", "lammps-workflow-tools:0.12"}
    script_required = contract.contract_version == AUTHORED_SCRIPT_CONTRACT
    application_required = contract.contract_version in PREPARED_APPLICATION_CONTRACTS
    for exchange in exchanges:
        launch = exchange.call.launch
        if launch is None or exchange.result.authorization is not ToolAuthorizationDisposition.ALLOWED:
            continue
        if application_required and launch.application is None:
            reason = APPLICATION_LAUNCH_REQUIRED
        elif not application_required and launch.application is not None:
            reason = APPLICATION_LAUNCH_UNAVAILABLE
        elif (contract.contract_version == PREPARED_APPLICATION_CONTRACT and launch.application is not None
              and any(item.path == item.relative_path for item in launch.application.files)):
            reason = "prepared-file-path-requires-absolute"
        elif structured and launch.script is not None:
            reason = "authored-script-unavailable-in-interface"
        elif script_required and launch.script is None:
            reason = AUTHORED_SCRIPT_REQUIRED
        else:
            continue
        if exchange.result.outcome is not WorkflowToolResultOutcome.FAILED or exchange.result.reason != reason:
            raise ValueError("submission interface script history disagrees")


def decode_lammps_execution_context(payload: bytes, facts: WorkflowRuntimeFacts) -> dict[str, object]:
    """Validate the frozen public context against its run's exact factual inputs."""
    import json
    from .storage.json_workflow_runtime_facts import encode_workflow_runtime_facts

    if not isinstance(payload, bytes) or len(payload) > 1024 * 1024:
        raise ValueError("execution context is invalid")
    document = json.loads(payload)
    if not isinstance(document, dict):
        raise ValueError("execution context disagrees")
    version = document.get("schema_version")
    if (lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256).contract_version
            in {"lammps-workflow-tools:0.10", "lammps-workflow-tools:0.11", "lammps-workflow-tools:0.12",
                "lammps-workflow-tools:0.13", AUTHORED_SCRIPT_CONTRACT, *PREPARED_APPLICATION_CONTRACTS}
            and version != "ambit.workflow-execution-context/v0.2"):
        raise ValueError("interface context version disagrees")
    fields = {"schema_version", "runtime_facts", "command_environment"}
    if version == "ambit.workflow-execution-context/v0.2":
        fields.add("interface_condition")
        expected = lammps_interface_condition(
            lammps_workflow_tool_contract_for_pin(facts.tool_contract_sha256), document.get("command_environment"))
        if document.get("interface_condition") != expected:
            raise ValueError("execution context interface disagrees")
    if (set(document) != fields
            or version not in {"ambit.workflow-execution-context/v0.1", "ambit.workflow-execution-context/v0.2"}
            or document["runtime_facts"] != json.loads(encode_workflow_runtime_facts(facts))
            or document["command_environment"] is not None and not isinstance(document["command_environment"], dict)
            or (json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode() != payload):
        raise ValueError("execution context disagrees")
    return document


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
