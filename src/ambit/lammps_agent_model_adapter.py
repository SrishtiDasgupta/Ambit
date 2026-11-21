"""Canonical provider-neutral wire adapter for the LAMMPS agent controller."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from functools import partial
from typing import Protocol

from .schemas.workflow_launch_request import WorkflowLaunchRequest, decode_launch
from .schemas.workflow_inspection_request import decode_inspection
from .schemas.workflow_observation_request import decode_observation
from .schemas.workflow_command_request import decode_command
from .schemas.workflow_input_error import WorkflowInputError, WorkflowInputIssue, decode_at
from .lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentControllerError,
    LammpsAgentDecision,
    LammpsAgentDecisionError,
    LammpsAgentModelConfiguration,
    LammpsAgentProviderAttempt,
    LammpsAgentObservation,
    LammpsAgentRequest,
    retryable_provider_failure,
)
from .lammps_workflow_protocol import (
    LAMMPS_ATTEMPT_ARTIFACTS,
    PREPARED_APPLICATION_CONTRACTS,
    PREPARED_INPUT_GUIDANCE_CONTRACTS,
    TOOL_ARGUMENT_VALIDATION_CONTRACT,
    WORKSPACE_RELATIVE_APPLICATION_CONTRACTS,
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
    lammps_workflow_tool_contract_for_pin,
)
from .schemas.workflow_tool_protocol import (
    WORKFLOW_PAYLOAD_FIELDS, ToolAuthorizationDisposition, WorkflowToolContract,
    WorkflowToolName, authorize_workflow_tool_call, is_workflow_token,
)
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

LAMMPS_AGENT_MODEL_REPLY_REJECTION_SCHEMA_V01 = "ambit.lammps-agent-model-reply-rejection/v0.1"
_REPLY_FORMAT_CODES = frozenset({"completion-truncated", "missing-content", "non-json-content", "non-object-action", "action-field-set", "native-call-shape", "ambiguous-action-channels"})


def classify_lammps_reply_format(choice: dict[str, object], *, native_reply: bool) -> tuple[dict[str, object] | None, dict[str, object] | None]:
    """Classify syntax only; never reconstruct an action or authorise a tool."""
    def rejected(code: str, missing: list[str] | None = None):
        return None, {"code": code, "missing_fields": [] if missing is None else missing}
    message = choice.get("message")
    if not isinstance(message, dict):
        raise ValueError("provider message schema is invalid")
    finish = choice.get("finish_reason")
    if finish == "length":
        return rejected("completion-truncated")
    if finish not in {"stop", "tool_calls"}:
        raise ValueError("provider finish reason is invalid")
    content = message.get("content")
    if native_reply:
        if message.get("function_call") is not None:
            return rejected("ambiguous-action-channels")
        calls = message.get("tool_calls")
        if calls is None:
            calls = []
        if not isinstance(calls, list):
            return rejected("native-call-shape")
        if calls:
            if content is not None and (not isinstance(content, str) or content.strip()):
                return rejected("ambiguous-action-channels")
            if len(calls) != 1 or finish != "tool_calls":
                return rejected("native-call-shape")
            call = calls[0]
            function = call.get("function") if isinstance(call, dict) else None
            if (not isinstance(call, dict) or call.get("type") != "function"
                or not isinstance(call.get("id"), str) or not call["id"]
                or not isinstance(function, dict) or function.get("name") != "ambit_next_action"
                or not isinstance(function.get("arguments"), str)):
                return rejected("native-call-shape")
            content = function["arguments"]
        elif finish != "stop":
            return rejected("native-call-shape")
    elif finish != "stop":
        return rejected("native-call-shape")
    if content is None or isinstance(content, str) and not content.strip():
        return rejected("missing-content")
    if not isinstance(content, str):
        return rejected("non-json-content")
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate action field")
        return result
    try:
        action = json.loads(content, object_pairs_hook=unique)
    except ValueError:
        return rejected("non-json-content")
    if not isinstance(action, dict):
        return rejected("non-object-action")
    if set(action) != _ACTION_FIELDS:
        return rejected("action-field-set", sorted(_ACTION_FIELDS - set(action)))
    return action, None


def _raise_bound_reply_rejection(document: dict[str, object], payload: bytes, request: LammpsAgentRequest) -> None:
    if set(document) != (_RESPONSE_FIELDS - {"action"}) | {"rejection"} or _canonical(document) != payload:
        raise LammpsAgentModelAdapterError("reply rejection field set or encoding is invalid")
    config = request.model_configuration
    if (document["run_id"] != request.run_id or type(document["turn"]) is not int or document["turn"] != request.turn
        or document["provider"] != config.provider or document["model_id"] != config.model_id):
        raise LammpsAgentModelAdapterError("reply rejection identity disagrees")
    if any(type(document[k]) is not int or document[k] < 0 for k in ("input_tokens", "output_tokens")):
        raise LammpsAgentModelAdapterError("reply rejection usage is invalid")
    raw_request = _provider_payload(document["provider_request_base64"], "request")
    raw_response = _provider_payload(document["provider_response_base64"], "response")
    if (hashlib.sha256(raw_request).hexdigest() != document["provider_request_sha256"]
        or hashlib.sha256(raw_response).hexdigest() != document["provider_response_sha256"]):
        raise LammpsAgentModelAdapterError("provider request or response digest disagrees")
    _provider_failures(document["provider_failures"])
    rejection = document["rejection"]
    if (not isinstance(rejection, dict) or set(rejection) != {"code", "missing_fields"}
        or not isinstance(rejection["code"], str) or rejection["code"] not in _REPLY_FORMAT_CODES or not isinstance(rejection["missing_fields"], list)
        or any(not isinstance(v, str) or v not in _ACTION_FIELDS for v in rejection["missing_fields"])
        or rejection["missing_fields"] != sorted(set(rejection["missing_fields"]))
        or rejection["code"] != "action-field-set" and rejection["missing_fields"]):
        raise LammpsAgentModelAdapterError("reply rejection category is invalid")
    raw_in = _document(raw_request, "provider request")
    raw_out = _document(raw_response, "provider response")
    expected = config.model_id
    if config.provider == "blablador":
        from .lammps_blablador_transport import _expected_response_model_id, _provider_request, _sampling
        expected = _expected_response_model_id(expected)
        canonical_request = _document(encode_lammps_agent_model_request(request), "canonical model request")
        expected_request = _provider_request(canonical_request, config, _sampling(canonical_request, config))
        if raw_request != expected_request:
            raise LammpsAgentModelAdapterError("reply rejection provider request differs from current canonical request")
    if (not isinstance(raw_in, dict) or raw_in.get("model") != config.model_id
        or not isinstance(raw_out, dict) or raw_out.get("model") != expected):
        raise LammpsAgentModelAdapterError("reply rejection provider identity disagrees")
    usage = raw_out.get("usage")
    if (not isinstance(usage, dict) or type(usage.get("prompt_tokens")) is not int
        or type(usage.get("completion_tokens")) is not int
        or usage["prompt_tokens"] != document["input_tokens"] or usage["completion_tokens"] != document["output_tokens"]):
        raise LammpsAgentModelAdapterError("reply rejection provider usage disagrees")
    choices = raw_out.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise LammpsAgentModelAdapterError("reply rejection provider choices disagree")
    native = json.loads(config.sampling_parameters).get("reply_protocol") == "native-or-json/v0.1"
    try:
        _, actual = classify_lammps_reply_format(choices[0], native_reply=native)
    except ValueError as exc:
        raise LammpsAgentModelAdapterError("reply rejection provider schema disagrees") from exc
    if actual != rejection:
        raise LammpsAgentModelAdapterError("reply rejection category disagrees with retained provider bytes")
    attempts = tuple(LammpsAgentProviderAttempt(sequence=v["sequence"], reason_code=v["reason_code"],
        provider_request=raw_request, provider_response=(base64.b64decode(v["provider_response_base64"]) if v["provider_response_base64"] is not None else None),
        http_status=v["http_status"], backoff_seconds=v["backoff_seconds"]) for v in document["provider_failures"])
    raise LammpsAgentDecisionError("model-reply-format-invalid", provider_request=raw_request,
        provider_response=raw_response, http_status=200, input_tokens=document["input_tokens"], output_tokens=document["output_tokens"],
        provider_attempts=attempts, action_payload=None, response_payload=payload)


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
        validation_issue: WorkflowInputIssue | None = None,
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
            validation_issue=validation_issue,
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


def _decode_launch_with_worker_inputs(
    value: object, *, execution_context: bytes | None,
) -> WorkflowLaunchRequest | None:
    try:
        return decode_launch(value)
    except WorkflowInputError as error:
        location = error.issue.location
        if (execution_context is None or len(location) != 4
                or location[:2] != ("application", "files")
                or type(location[2]) is not int or location[3] != "path"):
            raise
        # The file path validator has already checked the enclosing objects.
        path = value["application"]["files"][location[2]]["path"]
        if not isinstance(path, str):
            raise
        command = json.loads(execution_context)["command_environment"]
        environment = command.get("environment") if isinstance(command, dict) else None
        files = environment.get("read_only_files") if isinstance(environment, dict) else None
        if isinstance(files, list) and any(
            isinstance(file, dict) and file.get("destination") == path for file in files
        ):
            raise WorkflowInputError(
                "This supplied read-only input is already available to the workers at this path. "
                "Remove it from files and reference it directly in the application input or arguments. "
                "No job was submitted.",
                *location,
                legacy_message=str(error),
            ) from error
        raise


_AUTHORIZATION_FEEDBACK = {
    "artifact-reference-count-invalid": ("artifact_ids", "Supply the artifact IDs required by this tool."),
    "artifact-reference-not-admitted": ("artifact_ids", "Use an empty artifact list for this tool."),
    "artifact-not-declared": ("artifact_ids", "Select a declared artifact ID."),
    "artifact-access-not-admitted": ("artifact_ids", "Select an artifact this tool may access."),
    "operation-not-admitted": ("operation_id", "Select the declared operation ID for this tool."),
    "operation-reference-not-admitted": ("operation_id", "Use null for this tool's operation_id."),
    "attempt-not-bound-to-run": ("attempt_id", "Use an attempt ID returned for this run."),
    "caller-cannot-bind-attempt": ("attempt_id", "Use null. The scheduler assigns the new attempt ID."),
    "attempt-reference-not-admitted": ("attempt_id", "Use null for this tool's attempt_id."),
    **{reason + "-required": (field, f"Supply the {field} object for this tool.")
       for _, field, reason in WORKFLOW_PAYLOAD_FIELDS},
    **{reason + "-not-admitted": (field, f"Use null for this tool's {field} field.")
       for _, field, reason in WORKFLOW_PAYLOAD_FIELDS},
}


def _validate_model_action(
    action: LammpsAgentAction, request: LammpsAgentRequest, contract: WorkflowToolContract,
) -> None:
    for index, artifact in enumerate(action.artifact_ids):
        if not is_workflow_token(artifact):
            raise WorkflowInputError("Use a declared artifact ID.", "artifact_ids", index)
    for field in ("operation_id", "attempt_id"):
        identifier = getattr(action, field)
        if identifier is not None and not is_workflow_token(identifier):
            raise WorkflowInputError("Use a declared ID or null as required by this tool.", field)
    state = request.runtime_state
    result = authorize_workflow_tool_call(contract=contract, state=state, call=action.to_call(state))
    if result.disposition is ToolAuthorizationDisposition.DENIED:
        field, message = _AUTHORIZATION_FEEDBACK.get(result.reason, (
            "tool", f"Choose a tool available at the current stage. Refusal: {result.reason}.",
        ))
        raise WorkflowInputError(message, field)
    if action.tool is WorkflowToolName.READ_ARTIFACT:
        attempt_artifact = action.artifact_ids[0] in LAMMPS_ATTEMPT_ARTIFACTS
        if attempt_artifact and action.attempt_id is None:
            raise WorkflowInputError("Supply the bound attempt ID for this artifact.", "attempt_id")
        if not attempt_artifact and action.attempt_id is not None:
            raise WorkflowInputError("Use null to read this run-level artifact.", "attempt_id")
    if action.tool is WorkflowToolName.SUBMIT_ATTEMPT:
        launch = action.launch
        assert launch is not None
        limits = request.runtime_facts.resources
        if not limits.min_nodes <= launch.nodes <= limits.nodes:
            raise WorkflowInputError(
                f"Request between {limits.min_nodes} and {limits.nodes} nodes for this run.", "launch", "nodes",
            )
        if launch.tasks > limits.mpi_ranks:
            raise WorkflowInputError(
                f"Request at most {limits.mpi_ranks} total MPI ranks for this run.", "launch", "tasks",
            )
    if action.tool is WorkflowToolName.SUBMIT_ATTEMPT and any(
        value.exchange.result.reason == "attempt-submission-unknown" for value in request.observations
    ):
        raise WorkflowInputError("Submission outcome is unknown. Use the available diagnostic tools.", "tool")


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
                "limit": request.decision_limit if request.decision_limit is not None else contract.action_limit,
                "used": request.turn - 1,
                "remaining_including_this_turn": (None if contract.action_limit is None else
                    (request.decision_limit if request.decision_limit is not None else contract.action_limit) - request.turn + 1),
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
        if schema_version == LAMMPS_AGENT_MODEL_REPLY_REJECTION_SCHEMA_V01:
            _raise_bound_reply_rejection(document, response_payload, request)
            raise AssertionError("unreachable")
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
        if any(type(document[field]) is not int or document[field] < 0
               for field in ("input_tokens", "output_tokens")):
            raise LammpsAgentModelAdapterError("model response usage is invalid")
        try:
            if not isinstance(artifacts, list):
                raise WorkflowInputError("Provide an array of artifact ID strings.", "artifact_ids")
            try:
                tool = WorkflowToolName(action_value["tool"])
            except ValueError as exc:
                raise WorkflowInputError("Choose a declared workflow tool.", "tool") from exc
            contract = lammps_workflow_tool_contract_for_pin(request.runtime_facts.tool_contract_sha256)
            command = action_value["command"]
            if (isinstance(command, dict) and "stdin_base64" in command and command["stdin_base64"] is None
                    and contract.contract_version in PREPARED_APPLICATION_CONTRACTS):
                command = dict(command, stdin_base64="")
            if contract.contract_version in PREPARED_INPUT_GUIDANCE_CONTRACTS:
                parse_launch = partial(_decode_launch_with_worker_inputs, execution_context=request.execution_context)
            else:
                parse_launch = partial(decode_launch,
                    require_absolute_files=contract.contract_version not in WORKSPACE_RELATIVE_APPLICATION_CONTRACTS)
            action = LammpsAgentAction(
                tool=tool,
                artifact_ids=tuple(artifacts),
                operation_id=action_value["operation_id"],
                attempt_id=action_value["attempt_id"],
                launch=decode_at("launch", parse_launch, action_value["launch"]),
                inspection=decode_at("inspection", decode_inspection, action_value["inspection"]),
                observation=decode_at("observation", decode_observation, action_value["observation"]),
                command=decode_at("command", decode_command, command),
            )
            if contract.contract_version == TOOL_ARGUMENT_VALIDATION_CONTRACT:
                _validate_model_action(action, request, contract)
            return LammpsAgentDecision(
                action=action,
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
                validation_issue=exc.issue if isinstance(exc, WorkflowInputError) else None,
            ) from exc
