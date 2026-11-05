from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.dynamic_authority_binding_profile import (
    DynamicAuthorityBindingProfileError,
    validate_dynamic_authority_binding_profile,
)


ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "deploy/ansible/lammps_dynamic_authority_binding_plan_v01.json"
POLICY = ROOT / "deploy/ansible/lammps_authority_resource_policy_v01.json"
CONTRACT = ROOT / "deploy/ansible/lammps_task_authority_contract_v01.json"


def _payloads() -> tuple[bytes, bytes, bytes]:
    return PLAN.read_bytes(), POLICY.read_bytes(), CONTRACT.read_bytes()


def test_lammps_profile_covers_every_contract_binding_before_execution() -> None:
    plan, policy, contract = _payloads()

    result = validate_dynamic_authority_binding_profile(
        binding_plan_payload=plan,
        resource_policy_payload=policy,
        task_contract_payload=contract,
    )

    assert result["status"] == "dynamic-authority-binding-profile-qualified"
    assert result["verification"] == "pass"
    assert result["binding_plan_sha256"] == hashlib.sha256(plan).hexdigest()
    assert result["resource_policy_sha256"] == hashlib.sha256(policy).hexdigest()
    assert result["contract_binding_names"] == [
        "allocated-node-names",
        "controller",
        "mpi-network-resources",
        "run-jobs",
        "scheduler",
        "task-container-images",
        "task-executables",
        "task-files",
        "task-processes",
    ]
    assert result["supplemental_binding_names"] == ["allocated-node-addresses"]


def test_profile_refuses_retrospective_contract_substitution() -> None:
    plan, policy, contract = _payloads()
    document = json.loads(contract)
    document["task_id"] = "task:substituted:v1"
    changed = (
        json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")

    with pytest.raises(DynamicAuthorityBindingProfileError, match="identities"):
        validate_dynamic_authority_binding_profile(
            binding_plan_payload=plan,
            resource_policy_payload=policy,
            task_contract_payload=changed,
        )
