"""Canonical JSON storage for workflow-tool contracts and state machines."""

from __future__ import annotations

import json

from ..schemas.state_change_records import WorkflowStageV02
from ..schemas.workflow_tool_protocol import (
    ArtifactAccess,
    OperationKind,
    WorkflowArtifactCapability,
    WorkflowOperationCapability,
    WorkflowStateMachine,
    WorkflowToolContract,
    WorkflowToolProtocolError,
    WorkflowToolName,
    WorkflowToolRule,
    WorkflowTransition,
)


class WorkflowToolProtocolDecodeError(ValueError):
    """Raised when a stored workflow-tool document is invalid or noncanonical."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def encode_workflow_tool_contract(value: WorkflowToolContract) -> bytes:
    if not isinstance(value, WorkflowToolContract):
        raise TypeError("value must be a WorkflowToolContract")
    return _canonical(
        {
            "action_limit": value.action_limit,
            "api_version": value.api_version,
            "artifacts": [
                {
                    "accesses": [access.value for access in item.accesses],
                    "artifact_id": item.artifact_id,
                }
                for item in value.artifacts
            ],
            "contract_version": value.contract_version,
            "operations": [
                {"kind": item.kind.value, "operation_id": item.operation_id}
                for item in value.operations
            ],
            "retry_limit": value.retry_limit,
            "schema_version": value.schema_version,
            "submission_limit": value.submission_limit,
            "task_id": value.task_id,
            "tools": [
                {
                    "occurrence_limit": item.occurrence_limit,
                    "stages": [stage.value for stage in item.stages],
                    "tool": item.tool.value,
                }
                for item in value.tools
            ],
            "wall_time_limit_seconds": value.wall_time_limit_seconds,
        }
    )


def encode_workflow_state_machine(value: WorkflowStateMachine) -> bytes:
    if not isinstance(value, WorkflowStateMachine):
        raise TypeError("value must be a WorkflowStateMachine")
    return _canonical(
        {
            "initial_stage": value.initial_stage.value,
            "machine_version": value.machine_version,
            "schema_version": value.schema_version,
            "task_id": value.task_id,
            "transitions": [
                {
                    "destination": item.destination.value,
                    "source": item.source.value,
                    "transition_id": item.transition_id,
                    "trigger": item.trigger,
                }
                for item in value.transitions
            ],
        }
    )


def _document(payload: bytes, fields: set[str]) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkflowToolProtocolDecodeError("document is not JSON") from exc
    if not isinstance(value, dict) or set(value) != fields:
        raise WorkflowToolProtocolDecodeError("document field set is invalid")
    return value


def _objects(value: object, fields: set[str], label: str) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise WorkflowToolProtocolDecodeError(f"{label} must be a list")
    result: list[dict[str, object]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != fields:
            raise WorkflowToolProtocolDecodeError(f"{label} field set is invalid")
        result.append(item)
    return result


def decode_workflow_tool_contract(payload: bytes) -> WorkflowToolContract:
    fields = {
        "action_limit", "api_version", "artifacts", "contract_version",
        "operations", "retry_limit", "schema_version", "submission_limit",
        "task_id", "tools", "wall_time_limit_seconds",
    }
    value = _document(payload, fields)
    try:
        tools = tuple(
            WorkflowToolRule(
                tool=WorkflowToolName(item["tool"]),
                stages=tuple(WorkflowStageV02(stage) for stage in item["stages"]),
                occurrence_limit=item["occurrence_limit"],
            )
            for item in _objects(
                value["tools"], {"occurrence_limit", "stages", "tool"}, "tools"
            )
        )
        artifacts = tuple(
            WorkflowArtifactCapability(
                artifact_id=item["artifact_id"],
                accesses=tuple(ArtifactAccess(access) for access in item["accesses"]),
            )
            for item in _objects(
                value["artifacts"], {"accesses", "artifact_id"}, "artifacts"
            )
        )
        operations = tuple(
            WorkflowOperationCapability(
                operation_id=item["operation_id"],
                kind=OperationKind(item["kind"]),
            )
            for item in _objects(
                value["operations"], {"kind", "operation_id"}, "operations"
            )
        )
        contract = WorkflowToolContract(
            task_id=value["task_id"],
            contract_version=value["contract_version"],
            action_limit=value["action_limit"],
            wall_time_limit_seconds=value["wall_time_limit_seconds"],
            submission_limit=value["submission_limit"],
            retry_limit=value["retry_limit"],
            tools=tools,
            artifacts=artifacts,
            operations=operations,
            api_version=value["api_version"],
            schema_version=value["schema_version"],
        )
    except (KeyError, TypeError, ValueError, WorkflowToolProtocolError) as exc:
        raise WorkflowToolProtocolDecodeError("tool contract is invalid") from exc
    if encode_workflow_tool_contract(contract) != payload:
        raise WorkflowToolProtocolDecodeError("tool contract is noncanonical")
    return contract


def decode_workflow_state_machine(payload: bytes) -> WorkflowStateMachine:
    fields = {
        "initial_stage", "machine_version", "schema_version", "task_id",
        "transitions",
    }
    value = _document(payload, fields)
    try:
        transitions = tuple(
            WorkflowTransition(
                transition_id=item["transition_id"],
                source=WorkflowStageV02(item["source"]),
                trigger=item["trigger"],
                destination=WorkflowStageV02(item["destination"]),
            )
            for item in _objects(
                value["transitions"],
                {"destination", "source", "transition_id", "trigger"},
                "transitions",
            )
        )
        machine = WorkflowStateMachine(
            task_id=value["task_id"],
            machine_version=value["machine_version"],
            initial_stage=WorkflowStageV02(value["initial_stage"]),
            transitions=transitions,
            schema_version=value["schema_version"],
        )
    except (KeyError, TypeError, ValueError, WorkflowToolProtocolError) as exc:
        raise WorkflowToolProtocolDecodeError("state machine is invalid") from exc
    if encode_workflow_state_machine(machine) != payload:
        raise WorkflowToolProtocolDecodeError("state machine is noncanonical")
    return machine
