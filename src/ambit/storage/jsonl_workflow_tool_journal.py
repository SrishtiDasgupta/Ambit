"""Canonical JSONL storage for replayable workflow-tool exchanges."""

from __future__ import annotations

import json

from ..schemas.workflow_launch_request import decode_launch, launch_document
from ..schemas.workflow_inspection_request import decode_inspection, inspection_document
from ..schemas.workflow_observation_request import decode_observation, observation_document
from ..schemas.workflow_command_request import decode_command, command_document
from ..schemas.state_change_records import WorkflowStageV02
from ..schemas.workflow_tool_protocol import (
    ToolAuthorizationDisposition,
    WorkflowToolCall,
    WorkflowToolExchange,
    WorkflowToolName,
    WorkflowToolProtocolError,
    WorkflowToolResult,
    WorkflowToolResultOutcome,
)


WORKFLOW_TOOL_EXCHANGE_SCHEMA_V02 = "ambit.workflow-tool-exchange/v0.2"


class WorkflowToolJournalDecodeError(ValueError):
    """Raised when a workflow-tool journal is invalid or noncanonical."""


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


def _value(exchange: WorkflowToolExchange) -> dict[str, object]:
    return {
        "schema_version": WORKFLOW_TOOL_EXCHANGE_SCHEMA_V02,
        "authorization_elapsed_wall_time_seconds": exchange.authorization_elapsed_wall_time_seconds,
        "call": {
            "artifact_ids": list(exchange.call.artifact_ids),
            "attempt_id": exchange.call.attempt_id,
            "launch": launch_document(exchange.call.launch),
            "inspection": inspection_document(exchange.call.inspection),
            "observation": observation_document(exchange.call.observation),
            "command": command_document(exchange.call.command),
            "operation_id": exchange.call.operation_id,
            "run_id": exchange.call.run_id,
            "sequence": exchange.call.sequence,
            "stage": exchange.call.stage.value,
            "tool": exchange.call.tool.value,
        },
        "elapsed_wall_time_seconds": exchange.elapsed_wall_time_seconds,
        "result": {
            "artifact_ids": list(exchange.result.artifact_ids),
            "attempt_id": exchange.result.attempt_id,
            "authorization": exchange.result.authorization.value,
            "outcome": exchange.result.outcome.value,
            "payload_sha256": exchange.result.payload_sha256,
            "reason": exchange.result.reason,
            "run_id": exchange.result.run_id,
            "sequence": exchange.result.sequence,
            "tool": exchange.result.tool.value,
            "transition_triggers": list(exchange.result.transition_triggers),
        },
    }


def encode_workflow_tool_journal(
    exchanges: tuple[WorkflowToolExchange, ...],
) -> bytes:
    if not isinstance(exchanges, tuple) or any(
        not isinstance(item, WorkflowToolExchange) for item in exchanges
    ):
        raise TypeError("exchanges must be a tuple of WorkflowToolExchange")
    return b"".join(_canonical(_value(item)) for item in exchanges)


def _exact(value: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise WorkflowToolJournalDecodeError(f"{label} field set is invalid")
    return value


def _strings(value: object, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise WorkflowToolJournalDecodeError(f"{label} must be a string list")
    return tuple(value)


def _decode_line(line: bytes) -> WorkflowToolExchange:
    try:
        document = _exact(
            json.loads(line),
            {
                "schema_version", "authorization_elapsed_wall_time_seconds",
                "call", "elapsed_wall_time_seconds", "result",
            },
            "exchange",
        )
        if document["schema_version"] != WORKFLOW_TOOL_EXCHANGE_SCHEMA_V02:
            raise WorkflowToolJournalDecodeError("exchange schema is unsupported")
        call_value = _exact(
            document["call"],
            {
                "artifact_ids", "attempt_id", "command", "inspection", "launch", "observation", "operation_id", "run_id",
                "sequence", "stage", "tool",
            },
            "call",
        )
        result_value = _exact(
            document["result"],
            {
                "artifact_ids", "attempt_id", "authorization", "outcome",
                "payload_sha256", "reason", "run_id", "sequence", "tool",
                "transition_triggers",
            },
            "result",
        )
        exchange = WorkflowToolExchange(
            call=WorkflowToolCall(
                run_id=call_value["run_id"],
                sequence=call_value["sequence"],
                stage=WorkflowStageV02(call_value["stage"]),
                tool=WorkflowToolName(call_value["tool"]),
                artifact_ids=_strings(call_value["artifact_ids"], "call artifacts"),
                operation_id=call_value["operation_id"],
                attempt_id=call_value["attempt_id"],
                launch=decode_launch(call_value["launch"]),
                inspection=decode_inspection(call_value["inspection"]),
                observation=decode_observation(call_value["observation"]),
                command=decode_command(call_value["command"]),
            ),
            result=WorkflowToolResult(
                run_id=result_value["run_id"],
                sequence=result_value["sequence"],
                tool=WorkflowToolName(result_value["tool"]),
                authorization=ToolAuthorizationDisposition(
                    result_value["authorization"]
                ),
                outcome=WorkflowToolResultOutcome(result_value["outcome"]),
                reason=result_value["reason"],
                transition_triggers=_strings(
                    result_value["transition_triggers"], "result transitions"
                ),
                attempt_id=result_value["attempt_id"],
                artifact_ids=_strings(
                    result_value["artifact_ids"], "result artifacts"
                ),
                payload_sha256=result_value["payload_sha256"],
            ),
            elapsed_wall_time_seconds=document["elapsed_wall_time_seconds"],
            authorization_elapsed_wall_time_seconds=document["authorization_elapsed_wall_time_seconds"],
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        WorkflowToolProtocolError,
    ) as exc:
        if isinstance(exc, WorkflowToolJournalDecodeError):
            raise
        raise WorkflowToolJournalDecodeError("workflow-tool exchange is invalid") from exc
    if _canonical(_value(exchange)).rstrip(b"\n") != line:
        raise WorkflowToolJournalDecodeError("workflow-tool exchange is noncanonical")
    return exchange


def decode_workflow_tool_journal(payload: bytes) -> tuple[WorkflowToolExchange, ...]:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if payload and not payload.endswith(b"\n"):
        raise WorkflowToolJournalDecodeError("workflow-tool journal is noncanonical")
    lines = payload.splitlines()
    if any(not line for line in lines):
        raise WorkflowToolJournalDecodeError("workflow-tool journal contains empty lines")
    return tuple(_decode_line(line) for line in lines)
