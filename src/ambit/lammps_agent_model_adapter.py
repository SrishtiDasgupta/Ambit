"""Canonical provider-neutral wire adapter for the LAMMPS agent controller."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from typing import Protocol

from .schemas.workflow_launch_request import decode_launch
from .schemas.workflow_inspection_request import decode_inspection
from .schemas.workflow_observation_request import decode_observation
from .schemas.workflow_command_request import decode_command
from .lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerError,
    LammpsAgentDecision,
    LammpsAgentDecisionError,
    LammpsAgentModelConfiguration,
    LammpsAgentObservation,
    LammpsAgentRequest,
    retryable_provider_failure,
)
from .lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
    lammps_workflow_tool_contract_for_pin,
)
from .schemas.workflow_tool_protocol import WorkflowToolName
from .storage.json_workflow_runtime_facts import encode_workflow_runtime_facts
from .storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from .storage.jsonl_workflow_tool_journal import encode_workflow_tool_journal


LAMMPS_AGENT_MODEL_REQUEST_SCHEMA_V06 = (
    "ambit.lammps-agent-model-request/v0.6"
)
LAMMPS_AGENT_MODEL_REQUEST_SCHEMA_V07 = "ambit.lammps-agent-model-request/v0.7"
LAMMPS_AGENT_MODEL_RESPONSE_SCHEMA_V07 = (
    "ambit.lammps-agent-model-response/v0.7"
)
_MAX_WIRE_BYTES = 32 * 1024 * 1024
_MAX_PROVIDER_PAYLOAD_BYTES = 8 * 1024 * 1024
_RESPONSE_FIELDS = {
    "action",
    "input_tokens",
    "model_id",
    "output_tokens",
    "provider",
    "provider_failures",
    "provider_request_base64",
    "provider_request_sha256",
    "provider_response_base64",
    "provider_response_sha256",
    "run_id",
    "schema_version",
    "turn",
}
_PROVIDER_FAILURE_FIELDS = {
    "backoff_seconds",
    "http_status",
    "provider_response_base64",
    "provider_response_sha256",
    "reason_code",
    "sequence",
}
_ACTION_FIELDS = {"artifact_ids", "attempt_id", "command", "inspection", "launch", "observation", "operation_id", "tool"}


class LammpsAgentModelAdapterError(LammpsAgentDecisionError):
    """Raised when the provider-neutral model boundary disagrees."""

    def __init__(
        self,
        message: str,
        *,
        reason_code: str = "model-adapter-invalid",
        provider_request: bytes | None = None,
        provider_response: bytes | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        action_payload: bytes | None = None,
        response_payload: bytes | None = None,
    ) -> None:
        super().__init__(
            reason_code,
            message=message,
            provider_request=provider_request,
            provider_response=provider_response,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            action_payload=action_payload,
            response_payload=response_payload,
        )


class LammpsAgentModelTransport(Protocol):
    """Narrow transport implemented by one concrete model provider."""

    def complete(
        self,
        payload: bytes,
        configuration: LammpsAgentModelConfiguration,
    ) -> bytes: ...


def _canonical(document: object) -> bytes:
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _document(payload: bytes, field: str) -> object:
    try:
        return json.loads(payload)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise LammpsAgentModelAdapterError(f"{field} is invalid") from exc


def _text(payload: bytes, field: str) -> str:
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LammpsAgentModelAdapterError(
            f"{field} must be exact UTF-8"
        ) from exc


def _runtime_state(request: LammpsAgentRequest) -> dict[str, object]:
    state = request.runtime_state
    return {
        "bound_attempt_ids": list(state.bound_attempt_ids),
        "elapsed_wall_time_seconds": state.elapsed_wall_time_seconds,
        "retry_count": state.retry_count,
        "run_id": state.run_id,
        "stage": state.stage.value,
        "submission_count": state.submission_count,
        "tool_counts": [
            {"count": count, "tool": tool.value}
            for tool, count in state.tool_counts
        ],
        "total_calls": state.total_calls,
    }


def _observation(value: LammpsAgentObservation) -> dict[str, object]:
    exchange_payload = encode_workflow_tool_journal((value.exchange,))
    exchange = _document(exchange_payload, "tool exchange")
    encoded = (
        base64.b64encode(value.payload).decode("ascii")
        if value.payload is not None
        else None
    )
    digest = (
        hashlib.sha256(value.payload).hexdigest()
        if value.payload is not None
        else None
    )
    if value.exchange.result.payload_sha256 != digest:
        raise LammpsAgentModelAdapterError(
            "tool observation payload digest disagrees"
        )
    return {
        "exchange": exchange,
        "tool_payload_base64": encoded,
        "tool_payload_sha256": digest,
    }


def encode_lammps_agent_model_request(request: LammpsAgentRequest) -> bytes:
    """Encode one complete, condition-blind model decision request."""

    if not isinstance(request, LammpsAgentRequest):
        raise TypeError("request must be a LammpsAgentRequest")
    configuration = request.model_configuration
    contract = lammps_workflow_tool_contract_for_pin(request.runtime_facts.tool_contract_sha256)
    payload = _canonical(
        {
            **({"execution_context": _document(request.execution_context, "execution context")}
               if request.execution_context is not None else {}),
            "model_configuration": {
                "model_id": configuration.model_id,
                "provider": configuration.provider,
                "sampling_parameters": _document(
                    configuration.sampling_parameters,
                    "sampling parameters",
                ),
                "sampling_parameters_sha256": (
                    configuration.sampling_parameters_sha256
                ),
            },
            "observations": [
                _observation(value) for value in request.observations
            ],
            "validation_feedback": list(request.validation_feedback),
            "decision_budget": {
                "limit": request.decision_limit if request.decision_limit is not None else lammps_workflow_tool_contract().action_limit,
                "used": request.turn - 1,
                "remaining_including_this_turn": (request.decision_limit if request.decision_limit is not None
                                                   else lammps_workflow_tool_contract().action_limit) - request.turn + 1,
            },
            "run_id": request.run_id,
            "runtime_facts": _document(
                encode_workflow_runtime_facts(request.runtime_facts),
                "runtime facts",
            ),
            "runtime_state": _runtime_state(request),
            "schema_version": (LAMMPS_AGENT_MODEL_REQUEST_SCHEMA_V07
                               if request.execution_context is not None
                               else LAMMPS_AGENT_MODEL_REQUEST_SCHEMA_V06),
            "state_machine": _document(
                encode_workflow_state_machine(lammps_workflow_state_machine()),
                "state machine",
            ),
            "system_prompt": _text(request.system_prompt, "system prompt"),
            "task_prompt": _text(request.task_prompt, "task prompt"),
            "tool_contract": _document(
                encode_workflow_tool_contract(contract),
                "tool contract",
            ),
            "turn": request.turn,
        }
    )
    if len(payload) > _MAX_WIRE_BYTES:
        raise LammpsAgentModelAdapterError("model request is excessive")
    return payload


def _provider_payload(value: object, field: str) -> bytes:
    if not isinstance(value, str):
        raise LammpsAgentModelAdapterError(
            f"provider {field} payload is invalid"
        )
    try:
        payload = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LammpsAgentModelAdapterError(
            f"provider {field} payload is invalid"
        ) from exc
    if (
        not payload
        or len(payload) > _MAX_PROVIDER_PAYLOAD_BYTES
        or base64.b64encode(payload).decode("ascii") != value
    ):
        raise LammpsAgentModelAdapterError(
            f"provider {field} payload is invalid"
        )
    return payload


def _provider_failures(value: object) -> None:
    if not isinstance(value, list) or len(value) > 29:
        raise LammpsAgentModelAdapterError("provider failures are invalid")
    for sequence, item in enumerate(value, start=1):
        if (
            not isinstance(item, dict)
            or set(item) != _PROVIDER_FAILURE_FIELDS
            or item["sequence"] != sequence
            or not retryable_provider_failure(item['reason_code'], item['http_status'])
            or isinstance(item["backoff_seconds"], bool)
            or not isinstance(item["backoff_seconds"], int)
            or item["backoff_seconds"] < 0
            or item["backoff_seconds"] > 300
            or (sequence < len(value) and item["backoff_seconds"] == 0)
        ):
            raise LammpsAgentModelAdapterError(
                "provider failure identity is invalid"
            )
        encoded = item["provider_response_base64"]
        digest = item["provider_response_sha256"]
        if item['reason_code'] != 'provider-http-error':
            if encoded is not None or digest is not None:
                raise LammpsAgentModelAdapterError('network failure cannot claim an HTTP response')
            continue
        if not isinstance(encoded, str) or not isinstance(digest, str):
            raise LammpsAgentModelAdapterError(
                "provider failure payload is invalid"
            )
        try:
            payload = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise LammpsAgentModelAdapterError(
                "provider failure payload is invalid"
            ) from exc
        if (
            len(payload) > _MAX_PROVIDER_PAYLOAD_BYTES
            or base64.b64encode(payload).decode("ascii") != encoded
            or hashlib.sha256(payload).hexdigest() != digest
        ):
            raise LammpsAgentModelAdapterError(
                "provider failure payload disagrees"
            )


class CanonicalLammpsAgentModel:
    """Translate canonical transport responses into untrusted agent actions."""

    def __init__(self, transport: LammpsAgentModelTransport) -> None:
        if not callable(getattr(transport, "complete", None)):
            raise LammpsAgentModelAdapterError("model transport is invalid")
        self._transport = transport

    def decide(self, request: LammpsAgentRequest) -> LammpsAgentDecision:
        request_payload = encode_lammps_agent_model_request(request)
        response_payload = self._transport.complete(
            request_payload, request.model_configuration
        )
        if (
            not isinstance(response_payload, bytes)
            or not response_payload
            or len(response_payload) > _MAX_WIRE_BYTES
        ):
            raise LammpsAgentModelAdapterError("model response is invalid")
        document = _document(response_payload, "model response")
        if not isinstance(document, dict):
            raise LammpsAgentModelAdapterError(
                "model response field set is invalid"
            )
        schema_version = document.get("schema_version")
        if set(document) != _RESPONSE_FIELDS:
            raise LammpsAgentModelAdapterError(
                "model response field set is invalid"
            )
        if _canonical(document) != response_payload:
            raise LammpsAgentModelAdapterError("model response is noncanonical")
        action_value = document["action"]
        if (
            not isinstance(action_value, dict)
            or set(action_value) != _ACTION_FIELDS
        ):
            raise LammpsAgentModelAdapterError(
                "model action field set is invalid"
            )
        artifacts = action_value["artifact_ids"]
        if not isinstance(artifacts, list) or any(
            not isinstance(item, str) for item in artifacts
        ):
            raise LammpsAgentModelAdapterError("model action is invalid")
        provider_request = _provider_payload(
            document["provider_request_base64"], "request"
        )
        provider_response = _provider_payload(
            document["provider_response_base64"], "response"
        )
        if schema_version == LAMMPS_AGENT_MODEL_RESPONSE_SCHEMA_V07:
            _provider_failures(document["provider_failures"])
        if (
            document["provider_request_sha256"]
            != hashlib.sha256(provider_request).hexdigest()
            or document["provider_response_sha256"]
            != hashlib.sha256(provider_response).hexdigest()
        ):
            raise LammpsAgentModelAdapterError(
                "provider request or response digest disagrees"
            )
        configuration = request.model_configuration
        if (
            schema_version != LAMMPS_AGENT_MODEL_RESPONSE_SCHEMA_V07
            or document["run_id"] != request.run_id
            or document["turn"] != request.turn
            or document["provider"] != configuration.provider
            or document["model_id"] != configuration.model_id
        ):
            raise LammpsAgentModelAdapterError(
                "model response identity disagrees"
            )
        try:
            return LammpsAgentDecision(
                action=LammpsAgentAction(
                    tool=WorkflowToolName(action_value["tool"]),
                    artifact_ids=tuple(artifacts),
                    operation_id=action_value["operation_id"],
                    attempt_id=action_value["attempt_id"],
                    launch=decode_launch(action_value["launch"]),
                    inspection=decode_inspection(action_value["inspection"]),
                    observation=decode_observation(action_value["observation"]),
                    command=decode_command(action_value["command"]),
                ),
                response_payload=response_payload,
                input_tokens=document["input_tokens"],
                output_tokens=document["output_tokens"],
            )
        except (TypeError, ValueError, LammpsAgentControllerError) as exc:
            # Identity and provider-byte digests have passed above. Preserve the
            # exact bound exchange even when its proposed action cannot decode.
            # Invalid usage values remain in the raw reply, not token totals.
            def usage(field: str) -> int:
                value = document[field]
                return value if type(value) is int and value >= 0 else 0

            raise LammpsAgentModelAdapterError(
                "model action is invalid",
                reason_code="model-action-invalid",
                provider_request=provider_request,
                provider_response=provider_response,
                input_tokens=usage("input_tokens"),
                output_tokens=usage("output_tokens"),
                action_payload=(
                    _canonical(action_value)
                    if type(document["input_tokens"]) is int and document["input_tokens"] >= 0
                    and type(document["output_tokens"]) is int and document["output_tokens"] >= 0
                    else None
                ),
                response_payload=response_payload,
            ) from exc
