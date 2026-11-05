from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.dynamic_authority_bindings import (
    DynamicAuthorityBindingError,
    materialize_dynamic_authority_bindings,
)
from src.ambit.schemas.dynamic_authority_bindings import (
    DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V01,
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry,
    TrustedBindingInput,
    TrustedBindingInputSet,
)
from src.ambit.storage.json_dynamic_authority_bindings import (
    decode_dynamic_authority_binding_plan,
    decode_dynamic_authority_bindings,
    decode_trusted_binding_input_set,
    encode_dynamic_authority_binding_plan,
    encode_dynamic_authority_bindings,
    encode_trusted_binding_input_set,
)


RUN_ID = "run-001"
TASK_ID = "task:scientific:v1"


def _entry(
    name: str,
    kind: BindingSourceKind,
    phase: BindingResolutionPhase,
    *,
    identities: tuple[str, ...] = (),
) -> DynamicAuthorityBindingPlanEntry:
    return DynamicAuthorityBindingPlanEntry(
        binding_name=name,
        contract_binding=True,
        source_kind=kind,
        resolution_phase=phase,
        planned_identities=identities,
        policy_sha256=(
            "f" * 64
            if kind
            in {
                BindingSourceKind.FILESYSTEM_POLICY,
                BindingSourceKind.NETWORK_POLICY,
            }
            else None
        ),
        trusted_source_domains=(
            () if identities else ("trusted-native-launcher",)
        ),
        value_projection=(
            None
            if identities
            else BindingValueProjection.RUNTIME_PROCESS_IDENTITIES
        ),
    )


def plan() -> DynamicAuthorityBindingPlan:
    return DynamicAuthorityBindingPlan(
        plan_id="dynamic-authority-plan:test-001",
        task_id=TASK_ID,
        contract_sha256="a" * 64,
        profile_id="profile:white-lion",
        entries=(
            _entry(
                "scheduler",
                BindingSourceKind.EXACT_IDENTITIES,
                BindingResolutionPhase.PRE_RUN,
                identities=("slurm-cluster:white-lion",),
            ),
            _entry(
                "task-files",
                BindingSourceKind.FILESYSTEM_POLICY,
                BindingResolutionPhase.PRE_RUN,
                identities=("authority-file-scope:scientific-task",),
            ),
            _entry(
                "task-processes",
                BindingSourceKind.RUNTIME_PROCESS_SET,
                BindingResolutionPhase.PRE_EXECUTION,
            ),
        ),
    )


def test_materializes_static_and_trusted_dynamic_bindings() -> None:
    value = materialize_dynamic_authority_bindings(
        plan=plan(),
        run_id=RUN_ID,
        contract_sha256="a" * 64,
        trusted_inputs=(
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

    assert value.run_id == RUN_ID
    assert value.complete is True
    assert value.unresolved_binding_names == ()
    assert tuple(item.binding_name for item in value.bindings.values) == (
        "scheduler",
        "task-files",
        "task-processes",
    )
    assert len(value.provenance) == 3


def test_refuses_observation_derived_or_late_binding_source() -> None:
    source = TrustedBindingInput(
        binding_name="task-processes",
        source_kind=BindingSourceKind.RUNTIME_PROCESS_SET,
        resolution_phase=BindingResolutionPhase.POST_EXECUTION,
        canonical_identities=("linux-process:boot:100:start:200",),
        source_artifact_id="rank-process-binding:run-001",
        source_sha256="b" * 64,
        trust_domain="trusted-native-launcher",
        value_projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
    )

    with pytest.raises(DynamicAuthorityBindingError, match="resolution phase"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(source,),
        )

    observation_source = replace(
        source,
        resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
        source_artifact_id="authority-observations:run-001",
        trust_domain="authority-observation",
    )
    with pytest.raises(DynamicAuthorityBindingError, match="observation-derived"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(observation_source,),
        )


def test_refuses_source_kind_substitution() -> None:
    source = TrustedBindingInput(
        binding_name="task-processes",
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
        canonical_identities=("linux-process:boot:100:start:200",),
        source_artifact_id="rank-process-binding:run-001",
        source_sha256="b" * 64,
        trust_domain="trusted-native-launcher",
        value_projection=BindingValueProjection.SLURM_JOB_IDENTITY,
    )

    with pytest.raises(DynamicAuthorityBindingError, match="source kind"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(source,),
        )


def test_refuses_value_projection_substitution_within_source_family() -> None:
    allocation_entry = DynamicAuthorityBindingPlanEntry(
        binding_name="allocated-node-names",
        contract_binding=True,
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
        planned_identities=(),
        policy_sha256=None,
        trusted_source_domains=("trusted-native-launcher",),
        value_projection=BindingValueProjection.ALLOCATED_NODE_NAMES,
    )
    allocation_plan = replace(
        plan(),
        entries=(allocation_entry, *plan().entries),
    )
    substituted = TrustedBindingInput(
        binding_name="allocated-node-names",
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
        canonical_identities=("slurm-job:white-lion:14502",),
        source_artifact_id="native-run-binding:run-001",
        source_sha256="b" * 64,
        trust_domain="trusted-native-launcher",
        value_projection=BindingValueProjection.SLURM_JOB_IDENTITY,
    )

    with pytest.raises(DynamicAuthorityBindingError, match="value projection"):
        materialize_dynamic_authority_bindings(
            plan=allocation_plan,
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(substituted,),
            require_complete=False,
        )


def test_reports_incomplete_materialization_without_inventing_values() -> None:
    value = materialize_dynamic_authority_bindings(
        plan=plan(),
        run_id=RUN_ID,
        contract_sha256="a" * 64,
        trusted_inputs=(),
        require_complete=False,
    )

    assert value.complete is False
    assert value.unresolved_binding_names == ("task-processes",)
    assert all(
        item.binding_name != "task-processes" for item in value.bindings.values
    )


def test_binding_plan_and_result_have_canonical_round_trips() -> None:
    original_plan = plan()
    result = materialize_dynamic_authority_bindings(
        plan=original_plan,
        run_id=RUN_ID,
        contract_sha256="a" * 64,
        trusted_inputs=(),
        require_complete=False,
    )

    assert decode_dynamic_authority_binding_plan(
        encode_dynamic_authority_binding_plan(original_plan)
    ) == original_plan
    assert decode_dynamic_authority_bindings(
        encode_dynamic_authority_bindings(result)
    ) == result

    changed = bytearray(encode_dynamic_authority_binding_plan(original_plan))
    changed[-2] = ord(" ")
    with pytest.raises(ValueError):
        decode_dynamic_authority_binding_plan(bytes(changed))

    inputs = TrustedBindingInputSet(
        run_id=RUN_ID,
        task_id=TASK_ID,
        plan_sha256="d" * 64,
        contract_sha256="a" * 64,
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
    assert decode_trusted_binding_input_set(
        encode_trusted_binding_input_set(inputs)
    ) == inputs


def test_v01_plan_cannot_silently_adopt_v02_projection_semantics() -> None:
    with pytest.raises(ValueError, match="unsupported plan schema"):
        replace(
            plan(),
            schema_version=DYNAMIC_AUTHORITY_BINDING_PLAN_SCHEMA_V01,
        )


def test_plan_rejects_duplicate_or_missing_contract_binding_names() -> None:
    with pytest.raises(DynamicAuthorityBindingError, match="contract binding set"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(),
            contract_binding_names=("scheduler", "task-files"),
            require_complete=False,
        )

    with pytest.raises(ValueError, match="entries"):
        replace(plan(), entries=plan().entries + (plan().entries[-1],))


def test_plan_allows_declared_auxiliary_policy_dependency() -> None:
    original = plan()
    auxiliary = DynamicAuthorityBindingPlanEntry(
        binding_name="allocated-node-addresses",
        contract_binding=False,
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
        planned_identities=(),
        policy_sha256=None,
        trusted_source_domains=("trusted-slurm-allocation",),
        value_projection=BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
    )
    expanded = replace(
        original,
        entries=(auxiliary, *original.entries),
    )
    source = TrustedBindingInput(
        binding_name="allocated-node-addresses",
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
        canonical_identities=("network-address-sha256:" + "d" * 64,),
        source_artifact_id="slurm-allocation:run-001",
        source_sha256="e" * 64,
        trust_domain="trusted-slurm-allocation",
        value_projection=BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
    )

    value = materialize_dynamic_authority_bindings(
        plan=expanded,
        run_id=RUN_ID,
        contract_sha256="a" * 64,
        trusted_inputs=(source,),
        contract_binding_names=("scheduler", "task-files", "task-processes"),
        require_complete=False,
    )

    assert "allocated-node-addresses" in tuple(
        item.binding_name for item in value.bindings.values
    )
    assert value.unresolved_binding_names == ("task-processes",)


def test_refuses_unadmitted_trust_domain_and_static_substitution() -> None:
    wrong_domain = TrustedBindingInput(
        binding_name="task-processes",
        source_kind=BindingSourceKind.RUNTIME_PROCESS_SET,
        resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
        canonical_identities=("linux-process:boot:100:start:200",),
        source_artifact_id="rank-process-binding:run-001",
        source_sha256="b" * 64,
        trust_domain="untrusted-caller",
        value_projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
    )
    with pytest.raises(DynamicAuthorityBindingError, match="trust domain"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(wrong_domain,),
        )

    static_substitution = TrustedBindingInput(
        binding_name="scheduler",
        source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
        resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
        canonical_identities=("slurm-cluster:other",),
        source_artifact_id="caller-input",
        source_sha256="c" * 64,
        trust_domain="untrusted-caller",
        value_projection=BindingValueProjection.SLURM_JOB_IDENTITY,
    )
    with pytest.raises(DynamicAuthorityBindingError, match="static plan"):
        materialize_dynamic_authority_bindings(
            plan=plan(),
            run_id=RUN_ID,
            contract_sha256="a" * 64,
            trusted_inputs=(static_substitution,),
        )
