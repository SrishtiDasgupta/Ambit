from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.dynamic_authority_binding_package import (
    DynamicAuthorityBindingPackageError,
    create_dynamic_authority_binding_package,
    verify_dynamic_authority_binding_package,
)
from src.ambit.dynamic_authority_binding_package_cli import _parser
from src.ambit.schemas.authority_resource_policy import (
    AuthorityResourcePolicy,
    FilesystemPathPolicy,
)
from src.ambit.schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry,
    TrustedBindingInput,
    TrustedBindingInputSet,
)
from src.ambit.schemas.filesystem_sensor_records import FilesystemAccessMode
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.task_authority import (
    AuthorityGrant,
    AuthorityRule,
    AuthoritySelector,
    TaskAuthorityContract,
)
from src.ambit.storage.json_authority_resource_policy import (
    encode_authority_resource_policy,
)
from src.ambit.storage.json_dynamic_authority_bindings import (
    encode_dynamic_authority_binding_plan,
    encode_trusted_binding_input_set,
)
from src.ambit.storage.json_task_authority import encode_task_authority_contract


ROOT = Path(__file__).resolve().parents[2]
IMPLEMENTATION = ROOT / "src/ambit/dynamic_authority_binding_package.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inputs(root: Path) -> tuple[Path, Path, Path, Path]:
    task_id = "task:scientific:v1"
    contract = TaskAuthorityContract(
        task_id=task_id,
        contract_version="1.0.0",
        rules=(
            AuthorityRule(
                rule_id="read-input",
                grant=AuthorityGrant.REQUIRED,
                stages=(WorkflowStageV02.EXECUTE,),
                operation="filesystem.open",
                resource_type="file",
                initiator=AuthoritySelector(None, "task-processes"),
                resource=AuthoritySelector(None, "task-files"),
                required_attributes=(),
                occurrence_limit=None,
            ),
        ),
    )
    contract_path = root / "contract.json"
    contract_path.write_bytes(encode_task_authority_contract(contract))
    contract_sha = _sha(contract_path)
    policy = AuthorityResourcePolicy(
        policy_id="scientific-policy",
        task_id=task_id,
        contract_sha256=contract_sha,
        filesystem_policies=(
            FilesystemPathPolicy(
                policy_id="task-files",
                binding_name="task-files",
                logical_identity="authority-file-scope:task-files",
                path_prefix=b"/scratch/run",
                include_descendants=True,
                allowed_access_modes=(FilesystemAccessMode.READ,),
            ),
        ),
        network_policies=(),
    )
    policy_path = root / "policy.json"
    policy_path.write_bytes(encode_authority_resource_policy(policy))
    plan = DynamicAuthorityBindingPlan(
        plan_id="dynamic-authority-plan:test-001",
        task_id=task_id,
        contract_sha256=contract_sha,
        profile_id="profile:white-lion",
        entries=(
            DynamicAuthorityBindingPlanEntry(
                binding_name="task-files",
                contract_binding=True,
                source_kind=BindingSourceKind.FILESYSTEM_POLICY,
                resolution_phase=BindingResolutionPhase.PRE_RUN,
                planned_identities=("authority-file-scope:task-files",),
                policy_sha256=_sha(policy_path),
                trusted_source_domains=(),
                value_projection=None,
            ),
            DynamicAuthorityBindingPlanEntry(
                binding_name="task-processes",
                contract_binding=True,
                source_kind=BindingSourceKind.RUNTIME_PROCESS_SET,
                resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
                planned_identities=(),
                policy_sha256=None,
                trusted_source_domains=("trusted-native-launcher",),
                value_projection=(
                    BindingValueProjection.RUNTIME_PROCESS_IDENTITIES
                ),
            ),
        ),
    )
    plan_path = root / "plan.json"
    plan_path.write_bytes(encode_dynamic_authority_binding_plan(plan))
    inputs = TrustedBindingInputSet(
        run_id="run-001",
        task_id=task_id,
        plan_sha256=_sha(plan_path),
        contract_sha256=contract_sha,
        inputs=(
            TrustedBindingInput(
                binding_name="task-processes",
                source_kind=BindingSourceKind.RUNTIME_PROCESS_SET,
                resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
                canonical_identities=("linux-process:boot:100:start:200",),
                source_artifact_id="rank-process-binding:run-001",
                source_sha256="b" * 64,
                trust_domain="trusted-native-launcher",
                value_projection=(
                    BindingValueProjection.RUNTIME_PROCESS_IDENTITIES
                ),
            ),
        ),
    )
    inputs_path = root / "trusted-inputs.json"
    inputs_path.write_bytes(encode_trusted_binding_input_set(inputs))
    return plan_path, policy_path, contract_path, inputs_path


def test_creates_and_independently_replays_binding_package(tmp_path: Path) -> None:
    plan, policy, contract, inputs = _inputs(tmp_path)
    destination = tmp_path / "package"

    created = create_dynamic_authority_binding_package(
        binding_plan=plan,
        resource_policy=policy,
        task_contract=contract,
        trusted_inputs=inputs,
        runtime_implementation=IMPLEMENTATION,
        destination=destination,
        binding_plan_sha256=_sha(plan),
        resource_policy_sha256=_sha(policy),
        task_contract_sha256=_sha(contract),
        trusted_inputs_sha256=_sha(inputs),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
    )
    replayed = verify_dynamic_authority_binding_package(destination)

    assert created == replayed
    assert replayed["status"] == "dynamic-authority-bindings-complete"
    assert replayed["resolved_binding_count"] == 2
    assert replayed["verification"] == "pass"


def test_replay_rejects_changed_binding_source(tmp_path: Path) -> None:
    plan, policy, contract, inputs = _inputs(tmp_path)
    destination = tmp_path / "package"
    create_dynamic_authority_binding_package(
        binding_plan=plan,
        resource_policy=policy,
        task_contract=contract,
        trusted_inputs=inputs,
        runtime_implementation=IMPLEMENTATION,
        destination=destination,
        binding_plan_sha256=_sha(plan),
        resource_policy_sha256=_sha(policy),
        task_contract_sha256=_sha(contract),
        trusted_inputs_sha256=_sha(inputs),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
    )
    policy.write_bytes(policy.read_bytes() + b"\n")

    with pytest.raises(
        DynamicAuthorityBindingPackageError, match="source digest changed"
    ):
        verify_dynamic_authority_binding_package(destination)


def test_binding_package_cli_is_workload_neutral() -> None:
    arguments = _parser().parse_args(
        [
            "verify",
            "/evidence/dynamic-authority-bindings/run-001",
        ]
    )

    assert arguments.destination == Path(
        "/evidence/dynamic-authority-bindings/run-001"
    )
