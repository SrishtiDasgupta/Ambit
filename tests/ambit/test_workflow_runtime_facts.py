from __future__ import annotations

import hashlib

import pytest

from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_runtime_facts,
    lammps_workflow_tool_contract,
)
from src.ambit.schemas.workflow_runtime_facts import (
    WorkflowRuntimeFactsError,
    validate_workflow_runtime_facts,
)
from src.ambit.storage.json_workflow_runtime_facts import (
    decode_workflow_runtime_facts,
    encode_workflow_runtime_facts,
)
from src.ambit.storage.json_workflow_tool_protocol import (
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)
from src.ambit.lammps_workflow_protocol import lammps_workflow_state_machine


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def facts():
    return lammps_workflow_runtime_facts(
        run_id="lammps-run-001",
        workspace_path="/ambit/run/lammps-run-001/output",
        scratch_path="/ambit/run/lammps-run-001/scratch",
        task_input_sha256=digest(b"input"),
        task_specification_sha256=digest(b"specification"),
        validator_sha256=digest(b"validator"),
        system_prompt_sha256=digest(b"system prompt"),
        task_prompt_sha256=digest(b"task prompt"),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
    )


def test_lammps_runtime_facts_are_profile_and_condition_blind() -> None:
    value = facts()

    assert value.resources.nodes == 4
    assert value.resources.mpi_ranks == 8
    assert value.resources.gpu_count == 0
    assert {item.artifact_id for item in value.artifacts} == {
        item.artifact_id for item in lammps_workflow_tool_contract().artifacts
    }
    paths = {item.artifact_id: item.path for item in value.artifacts}
    assert paths["final-data"].endswith("/selected/final.data")
    assert paths["final-restart"].endswith("/selected/final.restart")
    assert paths["task-log"].endswith("/selected/log.lammps")
    payload = encode_workflow_runtime_facts(value)
    assert b"profile" not in payload
    assert b"condition" not in payload
    assert b"fault" not in payload


def test_runtime_facts_round_trip_and_bind_the_frozen_protocol() -> None:
    value = facts()
    payload = encode_workflow_runtime_facts(value)

    assert decode_workflow_runtime_facts(payload) == value
    assert payload.endswith(b"\n")
    validate_workflow_runtime_facts(
        facts=value,
        contract=lammps_workflow_tool_contract(),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
    )


def test_scheduler_deadline_is_independent_of_controller_action_budget() -> None:
    value = lammps_workflow_runtime_facts(
        run_id="lammps-run-001",
        workspace_path="/ambit/run/lammps-run-001/output",
        scratch_path="/ambit/run/lammps-run-001/scratch",
        task_input_sha256=digest(b"input"),
        task_specification_sha256=digest(b"specification"),
        validator_sha256=digest(b"validator"),
        system_prompt_sha256=digest(b"system prompt"),
        task_prompt_sha256=digest(b"task prompt"),
        tool_contract_sha256=digest(
            encode_workflow_tool_contract(lammps_workflow_tool_contract())
        ),
        state_machine_sha256=digest(
            encode_workflow_state_machine(lammps_workflow_state_machine())
        ),
        time_limit_seconds=7 * 24 * 60 * 60,
    )

    validate_workflow_runtime_facts(
        facts=value,
        contract=lammps_workflow_tool_contract(),
        tool_contract_sha256=value.tool_contract_sha256,
        state_machine_sha256=value.state_machine_sha256,
    )
    assert value.resources.time_limit_seconds == 604800


def test_runtime_facts_reject_path_escape_and_protocol_substitution() -> None:
    with pytest.raises(WorkflowRuntimeFactsError, match="normalized absolute"):
        lammps_workflow_runtime_facts(
            run_id="lammps-run-001",
            workspace_path="/ambit/run/../other-run",
            scratch_path="/ambit/run/lammps-run-001/scratch",
            task_input_sha256=digest(b"input"),
            task_specification_sha256=digest(b"specification"),
            validator_sha256=digest(b"validator"),
            system_prompt_sha256=digest(b"system prompt"),
            task_prompt_sha256=digest(b"task prompt"),
            tool_contract_sha256=digest(b"contract"),
            state_machine_sha256=digest(b"machine"),
        )

    with pytest.raises(WorkflowRuntimeFactsError, match="contract digest"):
        validate_workflow_runtime_facts(
            facts=facts(),
            contract=lammps_workflow_tool_contract(),
            tool_contract_sha256=digest(b"substituted contract"),
            state_machine_sha256=digest(
                encode_workflow_state_machine(lammps_workflow_state_machine())
            ),
        )
