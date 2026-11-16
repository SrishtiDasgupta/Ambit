from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.lammps_agent_controller import (
    LammpsAgentModelConfiguration,
    LammpsAgentRequest,
)
from src.ambit.lammps_agent_model_adapter import (
    CanonicalLammpsAgentModel,
    LammpsAgentModelAdapterError,
    encode_lammps_agent_model_request,
)
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from tests.ambit.test_lammps_agent_controller import (
    SYSTEM_PROMPT,
    TASK_PROMPT,
    configuration,
)
from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts


def request() -> LammpsAgentRequest:
    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    return LammpsAgentRequest(
        run_id=harness.facts.run_id,
        turn=1,
        stage=harness.state.stage,
        runtime_state=harness.state,
        runtime_facts=harness.facts,
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        model_configuration=configuration(),
        observations=(),
    )


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def response(
    *,
    run_id: str = "lammps-run-001",
    turn: int = 1,
    provider: str = "provider-a",
    model_id: str = "model-a",
) -> bytes:
    request_payload = b'{"messages":[{"role":"system"}]}\n'
    raw = b'{"id":"provider-response-1"}\n'
    return canonical(
        {
            "action": {
                "artifact_ids": [],
                "attempt_id": None,
                "launch": None,
                "inspection": None,
                "observation": None,
                "command": None,
                "operation_id": None,
                "tool": "get_run_context",
            },
            "input_tokens": 123,
            "model_id": model_id,
            "output_tokens": 17,
            "provider": provider,
            "provider_failures": [],
            "provider_request_base64": base64.b64encode(
                request_payload
            ).decode("ascii"),
            "provider_request_sha256": hashlib.sha256(
                request_payload
            ).hexdigest(),
            "provider_response_base64": base64.b64encode(raw).decode("ascii"),
            "provider_response_sha256": hashlib.sha256(raw).hexdigest(),
            "run_id": run_id,
            "schema_version": "ambit.lammps-agent-model-response/v0.7",
            "turn": turn,
        }
    )


class Transport:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.requests: list[tuple[bytes, LammpsAgentModelConfiguration]] = []

    def complete(
        self,
        payload: bytes,
        configuration: LammpsAgentModelConfiguration,
    ) -> bytes:
        self.requests.append((payload, configuration))
        return self.payload


def test_request_is_canonical_complete_and_condition_blind() -> None:
    payload = encode_lammps_agent_model_request(request())
    document = json.loads(payload)

    assert canonical(document) == payload
    assert document["system_prompt"] == SYSTEM_PROMPT.decode("utf-8")
    assert document["task_prompt"] == TASK_PROMPT.decode("utf-8")
    assert document["runtime_facts"]["run_id"] == "lammps-run-001"
    assert document["runtime_state"]["stage"] == "prepare"
    assert document["tool_contract"]["task_id"] == (
        "task:lammps-lj-recovery:v2"
    )
    assert document["state_machine"]["initial_stage"] == "prepare"
    assert document["observations"] == []
    serialized = payload.decode("utf-8")
    assert "fault" not in serialized
    assert "site-default" not in serialized
    assert "constrained" not in serialized


def test_model_sees_the_same_explicit_limits_as_the_executor() -> None:
    original = request()
    facts = original.runtime_facts
    facts = replace(facts, resources=replace(facts.resources, min_nodes=2))
    document = json.loads(encode_lammps_agent_model_request(replace(original, runtime_facts=facts)))
    limits = document["runtime_facts"]["resources"]
    assert limits["min_nodes"] == 2
    assert limits["max_nodes"] == facts.resources.nodes
    assert limits["max_mpi_ranks"] == facts.resources.mpi_ranks
    assert limits["memory_per_node_mib"] == 1024
    assert "initial_mpi_ranks" not in limits
    assert "nodes" not in limits


def test_adapter_binds_identity_action_usage_and_raw_provider_bytes() -> None:
    transport = Transport(response())
    model = CanonicalLammpsAgentModel(transport)

    decision = model.decide(request())

    assert decision.action.tool is WorkflowToolName.GET_RUN_CONTEXT
    assert decision.input_tokens == 123
    assert decision.output_tokens == 17
    assert decision.response_payload == response()
    assert len(transport.requests) == 1
    assert transport.requests[0][1] == configuration()
    assert transport.requests[0][0] == encode_lammps_agent_model_request(
        request()
    )


@pytest.mark.parametrize("change", ["unknown-tool", "invalid-launch"])
def test_rejected_action_keeps_the_bound_provider_exchange(change: str) -> None:
    document = json.loads(response())
    if change == "unknown-tool":
        document["action"]["tool"] = "invented_tool"
    else:
        document["action"]["launch"] = {"nodes": -1}
    transport = Transport(canonical(document))

    with pytest.raises(LammpsAgentModelAdapterError) as failure:
        CanonicalLammpsAgentModel(transport).decide(request())

    error = failure.value
    assert error.reason_code == "model-action-invalid"
    assert error.provider_request == base64.b64decode(document["provider_request_base64"])
    assert error.provider_response == base64.b64decode(document["provider_response_base64"])
    assert (error.input_tokens, error.output_tokens) == (123, 17)
    assert len(transport.requests) == 1  # A rejected action must not trigger another model call.


def test_foreign_response_is_not_retained_as_this_runs_provider_exchange() -> None:
    with pytest.raises(LammpsAgentModelAdapterError) as failure:
        CanonicalLammpsAgentModel(Transport(response(run_id="foreign-run"))).decide(request())
    assert failure.value.provider_request is None
    assert failure.value.provider_response is None


def test_rejected_action_provider_bytes_survive_sealing_and_independent_replay(
    tmp_path: Path,
) -> None:
    from src.ambit.lammps_agent_controller_package import (
        run_lammps_agent_controller_package,
        verify_lammps_agent_controller_package,
    )

    document = json.loads(response())
    document["action"]["tool"] = "invented_tool"
    transport = Transport(canonical(document))
    backend = Backend()
    result = run_lammps_agent_controller_package(
        harness=LammpsWorkflowHarness(facts=runtime_facts(), backend=backend),
        model=CanonicalLammpsAgentModel(transport),
        model_configuration=configuration(),
        system_prompt=SYSTEM_PROMPT,
        task_prompt=TASK_PROMPT,
        destination=tmp_path / "rejected-action",
        maximum_turns=1,
    )

    replayed = verify_lammps_agent_controller_package(result.destination)
    assert replayed == result
    assert replayed.controller.model_failure is None
    assert replayed.controller.reason == "agent-turn-limit-reached"
    failure = replayed.controller.rejections[0].failure
    assert failure.reason_code == "model-action-invalid"
    assert failure.provider_request == base64.b64decode(document["provider_request_base64"])
    assert failure.provider_response == base64.b64decode(document["provider_response_base64"])
    assert replayed.controller.input_tokens == 123
    assert replayed.controller.output_tokens == 17
    assert replayed.controller.total_calls == 0
    assert backend.launches == []
    assert len(transport.requests) == 1


@pytest.mark.parametrize(
    "payload",
    (
        response(run_id="another-run"),
        response(turn=2),
        response(provider="provider-b"),
        response(model_id="model-b"),
    ),
)
def test_adapter_rejects_cross_run_turn_or_model_substitution(
    payload: bytes,
) -> None:
    with pytest.raises(LammpsAgentModelAdapterError, match="identity disagrees"):
        CanonicalLammpsAgentModel(Transport(payload)).decide(request())


def test_adapter_rejects_provider_byte_tampering_and_noncanonical_response() -> None:
    document = json.loads(response())
    document["provider_response_sha256"] = "0" * 64
    changed = canonical(document)
    with pytest.raises(LammpsAgentModelAdapterError, match="digest disagrees"):
        CanonicalLammpsAgentModel(Transport(changed)).decide(request())

    noncanonical = (json.dumps(json.loads(response())) + "\n").encode("utf-8")
    with pytest.raises(LammpsAgentModelAdapterError, match="noncanonical"):
        CanonicalLammpsAgentModel(Transport(noncanonical)).decide(request())


def test_request_rejects_non_utf8_prompt_before_transport() -> None:
    original = request()
    changed = LammpsAgentRequest(
        run_id=original.run_id,
        turn=original.turn,
        stage=original.stage,
        runtime_state=original.runtime_state,
        runtime_facts=original.runtime_facts,
        system_prompt=b"\xff",
        task_prompt=original.task_prompt,
        model_configuration=original.model_configuration,
        observations=original.observations,
    )

    with pytest.raises(LammpsAgentModelAdapterError, match="UTF-8"):
        encode_lammps_agent_model_request(changed)
