from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_state_machine,
    lammps_workflow_tool_contract,
)


ROOT = Path(__file__).resolve().parents[2]
CONTRACT_SOURCE = ROOT / "deploy/ansible/lammps_workflow_tool_contract_v02.json"
STATE_MACHINE_SOURCE = ROOT / "deploy/ansible/lammps_workflow_state_machine_v02.json"
from src.ambit.storage.json_workflow_tool_protocol import (
    WorkflowToolProtocolDecodeError,
    decode_workflow_state_machine,
    decode_workflow_tool_contract,
    encode_workflow_state_machine,
    encode_workflow_tool_contract,
)


def test_contract_and_state_machine_have_canonical_round_trips() -> None:
    contract = lammps_workflow_tool_contract()
    machine = lammps_workflow_state_machine()
    contract_payload = encode_workflow_tool_contract(contract)
    machine_payload = encode_workflow_state_machine(machine)

    assert decode_workflow_tool_contract(contract_payload) == contract
    assert decode_workflow_state_machine(machine_payload) == machine
    assert contract_payload.endswith(b"\n")
    assert machine_payload.endswith(b"\n")


def test_frozen_lammps_sources_are_canonical_and_match_implementation() -> None:
    contract_payload = CONTRACT_SOURCE.read_bytes()
    machine_payload = STATE_MACHINE_SOURCE.read_bytes()

    assert decode_workflow_tool_contract(contract_payload) == (
        lammps_workflow_tool_contract()
    )
    assert decode_workflow_state_machine(machine_payload) == (
        lammps_workflow_state_machine()
    )
    assert contract_payload == encode_workflow_tool_contract(
        lammps_workflow_tool_contract()
    )
    assert machine_payload == encode_workflow_state_machine(
        lammps_workflow_state_machine()
    )


def test_contract_rejects_unknown_fields_and_noncanonical_encoding() -> None:
    payload = encode_workflow_tool_contract(lammps_workflow_tool_contract())
    document = json.loads(payload)
    document["unknown"] = True
    with pytest.raises(WorkflowToolProtocolDecodeError, match="field set"):
        decode_workflow_tool_contract(
            (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(WorkflowToolProtocolDecodeError, match="noncanonical"):
        decode_workflow_tool_contract(json.dumps(json.loads(payload)).encode())


def test_state_machine_rejects_transition_substitution() -> None:
    payload = encode_workflow_state_machine(lammps_workflow_state_machine())
    document = json.loads(payload)
    document["transitions"][0]["source"] = "terminal-success"
    changed = (
        json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()
    with pytest.raises(WorkflowToolProtocolDecodeError):
        decode_workflow_state_machine(changed)
