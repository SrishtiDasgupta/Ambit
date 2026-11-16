from __future__ import annotations

import base64
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_agent_controller import LammpsAgentModelConfiguration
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

    with pytest.raises(LammpsBlabladorTransportError) as failure:
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )

    assert failure.value.reason_code == "provider-action-content-invalid"
    assert failure.value.input_tokens == 70
    assert failure.value.output_tokens == 40


def test_missing_action_content_retains_provider_reported_usage() -> None:
    body = provider_body(content=None)
    transport = LammpsBlabladorTransport(
        api_key="secret-test-key",
        post=Post(BlabladorHttpResponse(status=200, body=body)),
    )

    with pytest.raises(LammpsBlabladorTransportError) as failure:
        transport.complete(
            encode_lammps_agent_model_request(model_request()),
            configuration(),
        )

    assert failure.value.reason_code == "provider-message-content-invalid"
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
