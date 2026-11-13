"""Canonical byte-complete storage for LAMMPS agent turns."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json

from ..schemas.workflow_launch_request import decode_launch, launch_document
from ..schemas.workflow_inspection_request import decode_inspection, inspection_document
from ..schemas.workflow_observation_request import decode_observation, observation_document
from ..schemas.workflow_command_request import decode_command, command_document
from ..lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerError,
    LammpsAgentDecision,
    LammpsAgentTurn,
)
from ..schemas.workflow_tool_protocol import (
    WorkflowToolExchange,
    WorkflowToolName,
)


LAMMPS_AGENT_TRANSCRIPT_SCHEMA_V05 = "ambit.lammps-agent-turn/v0.5"
_FIELDS = {
    "action",
    "input_tokens",
    "output_tokens",
    "response_base64",
    "response_sha256",
    "schema_version",
    "sequence",
    "tool_payload_base64",
    "tool_payload_sha256",
}
_ACTION_FIELDS = {"artifact_ids", "attempt_id", "command", "inspection", "launch", "observation", "operation_id", "tool"}


class LammpsAgentTranscriptDecodeError(ValueError):
    """Raised when an agent transcript is malformed or disagrees with tools."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _encoded(payload: bytes | None) -> str | None:
    if payload is None:
        return None
    return base64.b64encode(payload).decode("ascii")


def _digest(payload: bytes | None) -> str | None:
    if payload is None:
        return None
    return hashlib.sha256(payload).hexdigest()


def _record(turn: LammpsAgentTurn) -> dict[str, object]:
    action = turn.decision.action
    return {
        "action": {
            "artifact_ids": list(action.artifact_ids),
            "attempt_id": action.attempt_id,
            "launch": launch_document(action.launch),
            "inspection": inspection_document(action.inspection),
            "observation": observation_document(action.observation),
            "command": command_document(action.command),
            "operation_id": action.operation_id,
            "tool": action.tool.value,
        },
        "input_tokens": turn.decision.input_tokens,
        "output_tokens": turn.decision.output_tokens,
        "response_base64": _encoded(turn.decision.response_payload),
        "response_sha256": _digest(turn.decision.response_payload),
        "schema_version": LAMMPS_AGENT_TRANSCRIPT_SCHEMA_V05,
        "sequence": turn.exchange.call.sequence,
        "tool_payload_base64": _encoded(turn.payload),
        "tool_payload_sha256": _digest(turn.payload),
    }


def encode_lammps_agent_transcript(
    turns: tuple[LammpsAgentTurn, ...],
) -> bytes:
    if not isinstance(turns, tuple) or any(
        not isinstance(item, LammpsAgentTurn) for item in turns
    ):
        raise TypeError("turns must be a tuple of LammpsAgentTurn")
    return b"".join(_canonical(_record(item)) for item in turns)


def _payload(value: object, field: str) -> bytes | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise LammpsAgentTranscriptDecodeError(f"{field} is invalid")
    try:
        decoded = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LammpsAgentTranscriptDecodeError(f"{field} is invalid") from exc
    if _encoded(decoded) != value:
        raise LammpsAgentTranscriptDecodeError(f"{field} is noncanonical")
    return decoded


def _decode_line(
    line: bytes,
    *,
    exchange: WorkflowToolExchange,
) -> LammpsAgentTurn:
    try:
        document = json.loads(line)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript record is invalid"
        ) from exc
    if not isinstance(document, dict) or set(document) != _FIELDS:
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript record field set is invalid"
        )
    action_value = document["action"]
    if not isinstance(action_value, dict) or set(action_value) != _ACTION_FIELDS:
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript action field set is invalid"
        )
    artifacts = action_value["artifact_ids"]
    if not isinstance(artifacts, list) or any(
        not isinstance(item, str) for item in artifacts
    ):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript artifacts are invalid"
        )
    response = _payload(document["response_base64"], "response payload")
    tool_payload = _payload(
        document["tool_payload_base64"], "tool result payload"
    )
    if response is None:
        raise LammpsAgentTranscriptDecodeError("response payload is invalid")
    if (
        document["response_sha256"] != _digest(response)
        or document["tool_payload_sha256"] != _digest(tool_payload)
    ):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript payload digest disagrees"
        )
    try:
        action = LammpsAgentAction(
            tool=WorkflowToolName(action_value["tool"]),
            artifact_ids=tuple(artifacts),
            operation_id=action_value["operation_id"],
            attempt_id=action_value["attempt_id"],
            launch=decode_launch(action_value["launch"]),
            inspection=decode_inspection(action_value["inspection"]),
            observation=decode_observation(action_value["observation"]),
            command=decode_command(action_value["command"]),
        )
        decision = LammpsAgentDecision(
            action=action,
            response_payload=response,
            input_tokens=document["input_tokens"],
            output_tokens=document["output_tokens"],
        )
        turn = LammpsAgentTurn(
            decision=decision,
            exchange=exchange,
            payload=tool_payload,
        )
    except (TypeError, ValueError, LammpsAgentControllerError) as exc:
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript record is invalid"
        ) from exc
    call = exchange.call
    if (
        document["schema_version"] != LAMMPS_AGENT_TRANSCRIPT_SCHEMA_V05
        or document["sequence"] != call.sequence
    ):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript sequence or schema disagrees"
        )
    if (
        action.tool is not call.tool
        or action.artifact_ids != call.artifact_ids
        or action.operation_id != call.operation_id
        or action.attempt_id != call.attempt_id
        or action.launch != call.launch
        or action.inspection != call.inspection
        or action.observation != call.observation
        or action.command != call.command
    ):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript action disagrees with trusted exchange"
        )
    if exchange.result.payload_sha256 != _digest(tool_payload):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript tool payload digest disagrees"
        )
    if _canonical(_record(turn)).rstrip(b"\n") != line:
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript record is noncanonical"
        )
    return turn


def decode_lammps_agent_transcript(
    payload: bytes,
    *,
    exchanges: tuple[WorkflowToolExchange, ...],
) -> tuple[LammpsAgentTurn, ...]:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if not isinstance(exchanges, tuple) or any(
        not isinstance(item, WorkflowToolExchange) for item in exchanges
    ):
        raise TypeError("exchanges must be a tuple of WorkflowToolExchange")
    if payload and not payload.endswith(b"\n"):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript is noncanonical"
        )
    lines = payload.splitlines()
    if len(lines) != len(exchanges):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript and exchange count disagree"
        )
    if any(not line for line in lines):
        raise LammpsAgentTranscriptDecodeError(
            "agent transcript contains an empty record"
        )
    return tuple(
        _decode_line(line, exchange=exchange)
        for line, exchange in zip(lines, exchanges)
    )
