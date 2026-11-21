from __future__ import annotations

import base64
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_agent_controller import LammpsAgentModelConfiguration, LammpsAgentDecisionError
from src.ambit.lammps_agent_model_adapter import (
    CanonicalLammpsAgentModel,
    LAMMPS_AGENT_MODEL_RESPONSE_SCHEMA_V07,
    encode_lammps_agent_model_request,
)
from src.ambit.lammps_blablador_transport import (
    BLABLADOR_CHAT_COMPLETIONS_ENDPOINT_V01,
    BlabladorHttpResponse,
    LammpsBlabladorTransport,
    LammpsBlabladorTransportError,
)
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from tests.ambit.test_lammps_agent_model_adapter import request


MODEL_ID = "02 - Qwen3.8-Flash-Next-NVFP4, general purpose large model"
SAMPLING = b'{"max_tokens":2048,"temperature":0.0,"top_p":1.0}\n'
REVIEWED_FAST_MODEL = (
    "01 - GPT-OSS-120b - an open model released by OpenAI in August 2025"
)


def configuration() -> LammpsAgentModelConfiguration:
    return LammpsAgentModelConfiguration(
        provider="blablador",
        model_id=MODEL_ID,
        sampling_parameters=SAMPLING,
    )


def model_request():
    return replace(request(), model_configuration=configuration())


def provider_body(
    *,
    model_id: str = MODEL_ID,
    content: str | None = (
        '\n\n{"tool":"get_run_context","artifact_ids":[],'
        '"operation_id":null,"attempt_id":null,"launch":null,"inspection":null,"observation":null,"command":null}'
    ),
    choices: int = 1,
) -> bytes:
    choice = {
        "finish_reason": "stop",
        "index": 0,
        "message": {
            "content": content,
            "reasoning": "Use the run context tool first.",
            "role": "assistant",
        },
    }
    return json.dumps(
        {
            "choices": [choice for _ in range(choices)],
            "id": "chatcmpl-admission-001",
            "model": model_id,
            "object": "chat.completion",
            "usage": {
                "completion_tokens": 40,
                "prompt_tokens": 70,
                "total_tokens": 110,
            },
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


class Post:
    def __init__(self, response: BlabladorHttpResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, str], bytes, int]] = []

    def __call__(
        self,
        endpoint: str,
        headers: dict[str, str],
        payload: bytes,
        timeout_seconds: int,
    ) -> BlabladorHttpResponse:
        self.calls.append((endpoint, headers, payload, timeout_seconds))
        return self.response


class PostSequence:
    def __init__(self, responses: list[BlabladorHttpResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict[str, str], bytes, int]] = []

    def __call__(
        self,
        endpoint: str,
        headers: dict[str, str],
        payload: bytes,
        timeout_seconds: int,
    ) -> BlabladorHttpResponse:
        self.calls.append((endpoint, headers, payload, timeout_seconds))
        return self.responses.pop(0)


def test_transport_calls_only_frozen_endpoint_and_preserves_raw_response() -> None:
    raw = provider_body()
    post = Post(BlabladorHttpResponse(status=200, body=raw))
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=post,
    )

    decision = CanonicalLammpsAgentModel(transport).decide(model_request())

    assert decision.action.tool is WorkflowToolName.GET_RUN_CONTEXT
    assert decision.input_tokens == 70
    assert decision.output_tokens == 40
    normalized = json.loads(decision.response_payload)
    assert base64.b64decode(normalized["provider_response_base64"]) == raw
    assert len(post.calls) == 1
    endpoint, headers, payload, timeout = post.calls[0]
    assert endpoint == BLABLADOR_CHAT_COMPLETIONS_ENDPOINT_V01
    assert headers == {
        "Authorization": "Bearer secret-test-key",
        "Content-Type": "application/json",
    }
    assert timeout == 120
    outbound = json.loads(payload)
    assert outbound["model"] == MODEL_ID
    assert outbound["temperature"] == 0.0
    assert outbound["top_p"] == 1.0
    assert outbound["max_tokens"] == 2048
    assert [item["role"] for item in outbound["messages"]] == [
        "system",
        "user",
    ]
    system_message = outbound["messages"][0]["content"]
    assert "artifact_ids must be empty except for read_artifact" in system_message
    assert "operation_id must be null except for submit_attempt" in system_message
    assert "attempt_id must be null except for" in system_message
    assert "site-default" not in payload.decode("utf-8")
    assert "constrained" not in payload.decode("utf-8")


def test_transport_uses_documented_canonical_endpoint() -> None:
    post = Post(BlabladorHttpResponse(status=200, body=provider_body()))
    CanonicalLammpsAgentModel(LammpsBlabladorTransport(
        api_key="secret-test-key", post=post,
    )).decide(model_request())
    assert post.calls[0][0] == "https://api.blablador.fz-juelich.de/v1/chat/completions"


@pytest.mark.parametrize("requested_model", ["alias-fast", REVIEWED_FAST_MODEL])
def test_reviewed_fast_identity_preserves_requested_and_reported_models(requested_model: str) -> None:
    selected = replace(configuration(), model_id=requested_model)
    raw = provider_body(model_id=REVIEWED_FAST_MODEL)
    post = Post(BlabladorHttpResponse(status=200, body=raw))
    decision = CanonicalLammpsAgentModel(LammpsBlabladorTransport(
        api_key="secret-test-key", post=post,
    )).decide(replace(model_request(), model_configuration=selected))
    assert decision.action.tool is WorkflowToolName.GET_RUN_CONTEXT
    wire = json.loads(decision.response_payload)
    assert wire["model_id"] == requested_model
    outbound = json.loads(base64.b64decode(wire["provider_request_base64"]))
    assert outbound["model"] == requested_model
    assert outbound == json.loads(post.calls[0][2])
    assert base64.b64decode(wire["provider_response_base64"]) == raw
    assert json.loads(raw)["model"] == REVIEWED_FAST_MODEL
    assert len(post.calls) == 1


@pytest.mark.parametrize("reported_model", [
    "alias-fast", "01 - GPT-OSS-120b", REVIEWED_FAST_MODEL + " revised", MODEL_ID, None,
])
def test_alias_resolution_drift_is_rejected_without_retry_or_fallback(reported_model: str | None) -> None:
    selected = replace(configuration(), model_id="alias-fast")
    raw = provider_body(model_id=reported_model)
    post = PostSequence([
        BlabladorHttpResponse(status=200, body=raw),
        BlabladorHttpResponse(status=200, body=provider_body(model_id=REVIEWED_FAST_MODEL)),
    ])
    with pytest.raises(LammpsBlabladorTransportError, match="model identity") as failure:
        CanonicalLammpsAgentModel(LammpsBlabladorTransport(
            api_key="secret-test-key", post=post,
        )).decide(replace(model_request(), model_configuration=selected))
    assert failure.value.reason_code == "provider-model-identity-disagrees"
    assert failure.value.provider_response == raw
    assert json.loads(failure.value.provider_request)["model"] == "alias-fast"
    assert len(post.calls) == 1
    assert len(post.responses) == 1


@pytest.mark.parametrize("unreviewed_alias", ["alias-code", "alias-fast-v2", "alias-huge"])
def test_unreviewed_model_alias_is_refused_before_any_provider_request(unreviewed_alias: str) -> None:
    selected = replace(configuration(), model_id=unreviewed_alias)
    post = Post(BlabladorHttpResponse(status=200, body=provider_body(model_id=unreviewed_alias)))
    with pytest.raises(LammpsBlabladorTransportError, match="unreviewed model alias"):
        CanonicalLammpsAgentModel(LammpsBlabladorTransport(
            api_key="secret-test-key", post=post,
        )).decide(replace(model_request(), model_configuration=selected))
    assert post.calls == []


def test_transient_retry_keeps_alias_request_and_requires_reviewed_resolution() -> None:
    selected = replace(configuration(), model_id="alias-fast")
    post = PostSequence([
        BlabladorHttpResponse(status=503, body=b'{"error":"temporarily unavailable"}'),
        BlabladorHttpResponse(status=200, body=provider_body(model_id=REVIEWED_FAST_MODEL)),
    ])
    waits: list[float] = []
    decision = CanonicalLammpsAgentModel(LammpsBlabladorTransport(
        api_key="secret-test-key", post=post, sleeper=waits.append,
    )).decide(replace(model_request(), model_configuration=selected))
    assert decision.action.tool is WorkflowToolName.GET_RUN_CONTEXT
    assert waits == [60.0]
    assert len(post.calls) == 2
    assert post.calls[0][2] == post.calls[1][2]
    assert json.loads(post.calls[0][2])["model"] == "alias-fast"


@pytest.mark.parametrize("nodes,total_ranks", [(2, 8), (4, 8)])
def test_agent_selected_topology_is_preserved_without_rewriting(nodes, total_ranks):
    content = json.loads(provider_body())["choices"][0]["message"]["content"]
    action = json.loads(content)
    action.update(tool="submit_attempt", operation_id="lammps-attempt",
                  launch={"nodes": nodes, "tasks": total_ranks})
    raw = provider_body(content=json.dumps(action))
    post = Post(BlabladorHttpResponse(status=200, body=raw))
    decision = CanonicalLammpsAgentModel(LammpsBlabladorTransport(
        api_key="secret-test-key", post=post,
    )).decide(model_request())
    assert decision.action.launch.nodes == nodes
    assert decision.action.launch.tasks == total_ranks
    assert len(post.calls) == 1
    wire = json.loads(decision.response_payload)
    assert base64.b64decode(wire["provider_response_base64"]) == raw


def test_per_node_count_is_not_silently_converted_into_total_ranks():
    from src.ambit.lammps_agent_model_adapter import LammpsAgentModelAdapterError

    action = json.loads(json.loads(provider_body())["choices"][0]["message"]["content"])
    action.update(tool="submit_attempt", operation_id="lammps-attempt",
                  launch={"nodes": 4, "tasks": 2})
    raw = provider_body(content=json.dumps(action))
    post = Post(BlabladorHttpResponse(status=200, body=raw))
    with pytest.raises(LammpsAgentModelAdapterError) as failure:
        CanonicalLammpsAgentModel(LammpsBlabladorTransport(
            api_key="secret-test-key", post=post,
        )).decide(model_request())
    assert failure.value.provider_response == raw
    assert len(post.calls) == 1


@pytest.mark.parametrize(
    ("body", "message"),
    (
        (provider_body(model_id="substituted-model"), "model identity"),
        (provider_body(choices=2), "choice count"),
        (
            provider_body(
                content='```json\n{"tool":"get_run_context"}\n```'
            ),
            "action content",
        ),
        (
            provider_body(content='{"tool":"execute_step"}'),
            "action field set",
        ),
    ),
)
def test_transport_rejects_provider_or_action_substitution(
    body: bytes,
    message: str,
) -> None:
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=body)),
    )

    if message in {"action content", "action field set"}:
        normalized = transport.complete(encode_lammps_agent_model_request(model_request()), configuration())
        assert json.loads(normalized)["schema_version"] == "ambit.lammps-agent-model-reply-rejection/v0.1"
        with pytest.raises(LammpsAgentDecisionError) as failure:
            CanonicalLammpsAgentModel(transport).decide(model_request())
        assert failure.value.reason_code == "model-reply-format-invalid"
        assert failure.value.action_payload is None
        assert failure.value.provider_response == body
        return

    with pytest.raises(LammpsBlabladorTransportError, match=message) as failure:
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )
    assert failure.value.reason_code.startswith("provider-")
    assert failure.value.provider_request is not None
    assert failure.value.provider_response == body
    assert failure.value.http_status == 200


def test_transport_rejects_authentication_failure_without_hidden_retry() -> None:
    post = Post(BlabladorHttpResponse(status=401, body=b'{"error":"authentication"}'))
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=post,
    )

    with pytest.raises(LammpsBlabladorTransportError, match="HTTP 401"):
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )
    assert len(post.calls) == 1


def test_transport_retries_only_transient_gateway_failures_with_exact_request() -> None:
    post = PostSequence(
        [
            BlabladorHttpResponse(status=502, body=b'{"error":"gateway-a"}'),
            BlabladorHttpResponse(status=503, body=b'{"error":"gateway-b"}'),
            BlabladorHttpResponse(status=200, body=provider_body()),
        ]
    )
    delays: list[float] = []
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        transient_attempt_limit=3,
        transient_backoff_seconds=(2, 5),
        sleeper=delays.append,
        post=post,
    )

    decision = CanonicalLammpsAgentModel(transport).decide(model_request())
    response = json.loads(decision.response_payload)

    assert len(post.calls) == 3
    assert post.calls[0][2] == post.calls[1][2] == post.calls[2][2]
    assert delays == [2.0, 5.0]
    assert response["schema_version"] == LAMMPS_AGENT_MODEL_RESPONSE_SCHEMA_V07
    assert [item["http_status"] for item in response["provider_failures"]] == [
        502,
        503,
    ]
    assert [item["backoff_seconds"] for item in response["provider_failures"]] == [
        2,
        5,
    ]
    assert base64.b64decode(
        response["provider_failures"][0]["provider_response_base64"]
    ) == b'{"error":"gateway-a"}'


def test_transport_exhaustion_retains_every_transient_gateway_failure() -> None:
    post = PostSequence(
        [
            BlabladorHttpResponse(status=502, body=b'{"error":"one"}'),
            BlabladorHttpResponse(status=504, body=b'{"error":"two"}'),
            BlabladorHttpResponse(status=502, body=b'{"error":"three"}'),
        ]
    )
    delays: list[float] = []
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        transient_attempt_limit=3,
        transient_backoff_seconds=(2, 5),
        sleeper=delays.append,
        post=post,
    )

    with pytest.raises(LammpsBlabladorTransportError) as failure:
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )

    assert failure.value.reason_code == "provider-http-error"
    assert failure.value.http_status == 502
    assert len(failure.value.provider_attempts) == 3
    assert [item.http_status for item in failure.value.provider_attempts] == [
        502,
        504,
        502,
    ]
    assert [item.backoff_seconds for item in failure.value.provider_attempts] == [
        2,
        5,
        0,
    ]
    assert delays == [2.0, 5.0]


def test_invalid_action_retains_provider_reported_usage() -> None:
    body = provider_body(content="not-json")
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=body)),
    )

    with pytest.raises(LammpsAgentDecisionError) as failure:
        CanonicalLammpsAgentModel(transport).decide(model_request())

    assert failure.value.reason_code == "model-reply-format-invalid"
    assert failure.value.input_tokens == 70
    assert failure.value.output_tokens == 40


def test_missing_action_content_retains_provider_reported_usage() -> None:
    body = provider_body(content=None)
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=body)),
    )

    with pytest.raises(LammpsAgentDecisionError) as failure:
        CanonicalLammpsAgentModel(transport).decide(model_request())

    assert failure.value.reason_code == "model-reply-format-invalid"
    assert failure.value.input_tokens == 70
    assert failure.value.output_tokens == 40


def test_transport_requires_exact_sampling_fields_and_secret() -> None:
    with pytest.raises(LammpsBlabladorTransportError, match="API key"):
        LammpsBlabladorTransport(api_key="")

    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=provider_body())),
    )
    changed = LammpsAgentModelConfiguration(
        provider="blablador",
        model_id=MODEL_ID,
        sampling_parameters=b'{"temperature":0.0}\n',
    )
    with pytest.raises(LammpsBlabladorTransportError, match="sampling"):
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            changed,
        )


def test_failure_evidence_never_retains_echoed_api_key() -> None:
    body = json.dumps(
        {"error": "secret-test-key", "model": "substituted-model"},
        separators=(",", ":"),
    ).encode("utf-8")
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=body)),
    )

    with pytest.raises(LammpsBlabladorTransportError) as failure:
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )

    assert failure.value.reason_code == "provider-response-secret-contamination"
    assert failure.value.provider_response is None
    assert failure.value.provider_request is not None


NATIVE_REPLY_PROTOCOL = "native-or-json/v0.1"


def native_configuration() -> LammpsAgentModelConfiguration:
    return replace(configuration(), model_id="alias-fast", sampling_parameters=(
        b'{"max_tokens":2048,"reply_protocol":"native-or-json/v0.1","temperature":0.0,"top_p":1.0}\n'
    ))


def native_request():
    return replace(model_request(), model_configuration=native_configuration())


def native_body(*, content=None, calls=None, finish_reason="tool_calls") -> bytes:
    value = json.loads(provider_body(model_id=REVIEWED_FAST_MODEL, content=content))
    value["choices"][0]["finish_reason"] = finish_reason
    value["choices"][0]["message"]["tool_calls"] = calls if calls is not None else [{
        "id": "retained-call-id", "type": "function", "function": {
            "name": "ambit_next_action", "arguments": json.loads(provider_body())["choices"][0]["message"]["content"],
        },
    }]
    return json.dumps(value).encode()


def test_native_protocol_adds_only_reviewed_function_schema_and_keeps_prompts() -> None:
    post = Post(BlabladorHttpResponse(status=200, body=native_body()))
    transport = LammpsBlabladorTransport(api_key="secret-test-key", post=post)
    transport.complete(encode_lammps_agent_model_request(native_request()), native_configuration())
    sent = json.loads(post.calls[0][2])
    plain = Post(BlabladorHttpResponse(status=200, body=provider_body(model_id=REVIEWED_FAST_MODEL)))
    selected = replace(configuration(), model_id="alias-fast")
    LammpsBlabladorTransport(api_key="secret-test-key", post=plain).complete(
        encode_lammps_agent_model_request(replace(model_request(), model_configuration=selected)), selected,
    )
    assert {k: v for k, v in sent.items() if k not in {"tools", "tool_choice", "parallel_tool_calls"}} == json.loads(plain.calls[0][2])
    assert sent["tool_choice"] == {"type": "function", "function": {"name": "ambit_next_action"}}
    assert sent["parallel_tool_calls"] is False
    assert len(sent["tools"]) == 1
    function = sent["tools"][0]["function"]
    assert function["name"] == "ambit_next_action"
    schema = function["parameters"]
    assert set(schema["required"]) == set(schema["properties"]) == {
        "tool", "artifact_ids", "operation_id", "attempt_id", "command", "launch", "inspection", "observation",
    }
    assert schema["additionalProperties"] is False
    source = json.loads(encode_lammps_agent_model_request(native_request()))
    assert schema["properties"]["tool"]["enum"] == [v["tool"] for v in source["tool_contract"]["tools"]]
    assert "reply_protocol" not in sent


@pytest.mark.parametrize("case", ["initial-native", "later-json", "command-json"])
def test_reviewed_provider_response_shapes_decode_without_executing(case: str) -> None:
    # Action/envelope projections from retained API replies; private reasoning omitted.
    # Full-source pins: c01b4cc2251328c613a23beebc80012c53b623447e54918389304eb4b1337496,
    # 3de92a357d2d94bc36dc3e9c9f80793c68f6a7b3eea2c7099d11f25304f39fb8,
    # ab492b2e906b9c27cfa2d485969bd4351a06c97a73c9191a16018997812013ff.
    action = dict(tool="prepare_run", artifact_ids=[], operation_id=None, attempt_id=None,
                  command=None, launch=None, inspection=None, observation=None)
    if case == "initial-native":
        raw = native_body(calls=[{"id": "chatcmpl-tool-a83eac3c6cfd3438", "type": "function",
            "function": {"name": "ambit_next_action", "arguments": json.dumps(action)}}])
    else:
        if case == "later-json":
            action.update(tool="submit_attempt", operation_id="lammps-attempt", launch={"nodes": 2, "tasks": 8})
        else:
            action.update(tool="execute_command", command={"argv": ["/bin/sh", "-c", "echo AMBIT_FORMAT_CHECK > /work/format_check.txt"],
                "cwd": "/work", "stdin_base64": "", "timeout_seconds": 5})
        raw = native_body(content=json.dumps(action), calls=[], finish_reason="stop")
    post = Post(BlabladorHttpResponse(status=200, body=raw))
    result = CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key="secret-test-key", post=post)).decide(native_request())
    wire = json.loads(result.response_payload)
    assert wire["action"] == action
    assert base64.b64decode(wire["provider_response_base64"]) == raw
    assert len(post.calls) == 1


@pytest.mark.parametrize("body", [
    native_body(content='{"tool":"get_run_context"}'),
    native_body(calls=[{"id":"a","type":"function","function":{"name":"wrong","arguments":"{}"}}]),
    native_body(calls=[{"id":"a","type":"function","function":{"name":"ambit_next_action","arguments":"{}"}}] * 2),
    native_body(finish_reason="stop"),
    native_body(content="prose", calls=[], finish_reason="stop"),
    native_body(content=None, calls=[], finish_reason="stop"),
    native_body(content='{}', calls=[], finish_reason="length"),
    native_body(calls=[{"id":"a","type":"function","function":{"name":"ambit_next_action","arguments":{}}}]),
])
def test_native_protocol_refuses_ambiguous_unknown_multiple_and_invalid_channels(body: bytes) -> None:
    post = Post(BlabladorHttpResponse(status=200, body=body))
    with pytest.raises(LammpsAgentDecisionError) as failure:
        CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key="secret-test-key", post=post)).decide(native_request())
    assert failure.value.provider_response == body
    assert failure.value.provider_request is not None
    assert len(post.calls) == 1


def test_legacy_text_mode_does_not_accept_native_tool_response() -> None:
    selected = replace(configuration(), model_id="alias-fast")
    with pytest.raises(LammpsAgentDecisionError):
        CanonicalLammpsAgentModel(LammpsBlabladorTransport(api_key="secret-test-key", post=Post(BlabladorHttpResponse(status=200, body=native_body())))).decide(replace(model_request(), model_configuration=selected))


@pytest.mark.parametrize("protocol", ["native", "native-or-json/v0.2", None])
def test_unknown_reply_protocol_is_refused_before_http(protocol) -> None:
    sampling = dict(max_tokens=2048, temperature=0.0, top_p=1.0, reply_protocol=protocol)
    selected = replace(configuration(), sampling_parameters=(json.dumps(sampling, sort_keys=True, separators=(",", ":")) + "\n").encode())
    post = Post(BlabladorHttpResponse(status=200, body=provider_body()))
    with pytest.raises(LammpsBlabladorTransportError, match="sampling"):
        LammpsBlabladorTransport(api_key="secret-test-key", post=post).complete(
            encode_lammps_agent_model_request(replace(model_request(), model_configuration=selected)), selected,
        )
    assert post.calls == []


@pytest.mark.parametrize('content,code,missing', [
    ('not-json', 'non-json-content', []), (None, 'missing-content', []),
    ('[]', 'non-object-action', []), ('{}', 'action-field-set', ['artifact_ids','attempt_id','command','inspection','launch','observation','operation_id','tool']),
    ('{"artifact_ids":[],"operation_id":"read_artifact","attempt_id":null,"command":null,"launch":null,"inspection":null,"observation":null}', 'action-field-set', ['tool']),
])
def test_malformed_reply_is_versioned_non_action_rejection(content, code, missing) -> None:
    raw = provider_body(content=content)
    transport = LammpsBlabladorTransport(api_key='secret-test-key', post=Post(BlabladorHttpResponse(status=200, body=raw)))
    payload = transport.complete(encode_lammps_agent_model_request(model_request()), configuration())
    wire = json.loads(payload)
    assert wire['schema_version'] == 'ambit.lammps-agent-model-reply-rejection/v0.1'
    assert 'action' not in wire
    assert wire['rejection'] == {'code': code, 'missing_fields': missing}
    assert base64.b64decode(wire['provider_response_base64']) == raw
    with pytest.raises(Exception) as failure:
        CanonicalLammpsAgentModel(transport).decide(model_request())
    assert failure.value.reason_code == 'model-reply-format-invalid'
    assert failure.value.action_payload is None
    assert failure.value.response_payload == payload


def test_truncated_reply_is_rejected_only_after_safe_identity_and_usage() -> None:
    raw = json.loads(provider_body(content=None))
    raw['choices'][0]['finish_reason'] = 'length'
    post = Post(BlabladorHttpResponse(status=200, body=json.dumps(raw).encode()))
    transport = LammpsBlabladorTransport(api_key='secret-test-key', post=post)
    assert json.loads(transport.complete(encode_lammps_agent_model_request(model_request()), configuration()))['rejection']['code'] == 'completion-truncated'
    raw['model'] = 'wrong'
    post.response = BlabladorHttpResponse(status=200, body=json.dumps(raw).encode())
    with pytest.raises(LammpsBlabladorTransportError, match='identity'):
        transport.complete(encode_lammps_agent_model_request(model_request()), configuration())
    raw['model'] = MODEL_ID
    raw['usage']['prompt_tokens'] = -1
    post.response = BlabladorHttpResponse(status=200, body=json.dumps(raw).encode())
    with pytest.raises(LammpsBlabladorTransportError):
        transport.complete(encode_lammps_agent_model_request(model_request()), configuration())


def test_secret_echo_never_enters_recoverable_reply_envelope() -> None:
    raw = provider_body(content='secret-test-key')
    transport = LammpsBlabladorTransport(api_key='secret-test-key', post=Post(BlabladorHttpResponse(status=200, body=raw)))
    with pytest.raises(LammpsBlabladorTransportError) as failure:
        transport.complete(encode_lammps_agent_model_request(model_request()), configuration())
    assert failure.value.reason_code == 'provider-response-secret-contamination'
    assert failure.value.provider_response is None
