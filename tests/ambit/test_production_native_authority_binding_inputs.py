from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from src.ambit.production_native_authority_binding_inputs import (
    NativeIdentityEvidence,
    ProductionNativeAuthorityBindingInputError,
    decode_native_identity_evidence_set,
    derive_production_native_authority_binding_inputs,
    encode_native_identity_evidence_set,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    encode_production_native_run_binding,
    encode_production_native_run_plan,
    decode_production_native_run_plan,
)
from src.ambit.schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry,
)
from src.ambit.schemas.network_operation_records import (
    derive_network_address_identity,
    derive_network_name_identity,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkResolvedAddress,
)


def _entry(
    name: str,
    kind: BindingSourceKind,
    projection: BindingValueProjection | None,
    *,
    identities: tuple[str, ...] = (),
    domain: str = "trusted-native-launcher",
) -> DynamicAuthorityBindingPlanEntry:
    return DynamicAuthorityBindingPlanEntry(
        binding_name=name,
        contract_binding=True,
        source_kind=kind,
        resolution_phase=(
            BindingResolutionPhase.PRE_RUN
            if projection is None
            else BindingResolutionPhase.PRE_EXECUTION
        ),
        planned_identities=identities,
        policy_sha256=None,
        trusted_source_domains=(() if projection is None else (domain,)),
        value_projection=projection,
    )


def _plan() -> DynamicAuthorityBindingPlan:
    return DynamicAuthorityBindingPlan(
        plan_id="native-plan:run-001",
        task_id="task:scientific:v1",
        contract_sha256="a" * 64,
        profile_id="profile:native",
        entries=(
            _entry(
                "allocated-node-addresses",
                BindingSourceKind.SCHEDULER_ALLOCATION,
                BindingValueProjection.ALLOCATED_NODE_ADDRESSES,
                domain="trusted-scheduler-allocation",
            ),
            _entry(
                "allocated-node-names",
                BindingSourceKind.SCHEDULER_ALLOCATION,
                BindingValueProjection.ALLOCATED_NODE_NAMES,
            ),
            _entry(
                "controller",
                BindingSourceKind.EXACT_IDENTITIES,
                None,
                identities=("controller:deterministic:v1",),
            ),
            _entry(
                "run-jobs",
                BindingSourceKind.SCHEDULER_ALLOCATION,
                BindingValueProjection.SLURM_JOB_IDENTITY,
            ),
            _entry(
                "task-processes",
                BindingSourceKind.RUNTIME_PROCESS_SET,
                BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
            ),
        ),
    )


def _run_binding() -> bytes:
    return encode_production_native_run_binding(
        ProductionNativeRunBinding(
            schema_version=PRODUCTION_NATIVE_RUN_BINDING_SCHEMA_V03,
            run_id="run-001",
            attempt_ordinal=1,
            cluster_name="white-lion",
            job_id=14502,
            step_number=0,
            execution_uid=39200065,
            allocated_nodes=("white-lion-node4", "white-lion-node5"),
            expected_task_count=4,
            allocated_node_addresses=tuple(
                (
                    f"white-lion-node{index + 3}",
                    derive_network_address_identity(
                        NetworkResolvedAddress(
                            NetworkAddressFamily.IPV4,
                            f"10.0.1.{index + 3}".encode("ascii"),
                        )
                    ),
                )
                for index in range(1, 3)
            ),
            allocated_node_address_selectors=(
                ("white-lion-node4", "white-lion-node4"),
                ("white-lion-node5", "white-lion-node5"),
            ),
            allocated_node_address_values=(
                ("white-lion-node4", "10.0.1.4"),
                ("white-lion-node5", "10.0.1.5"),
            ),
            address_resolver_sha256="f" * 64,
        )
    )


def _run_plan() -> bytes:
    created = datetime(2026, 11, 5, 10, 0, tzinfo=timezone.utc)
    return encode_production_native_run_plan(
        ProductionNativeRunPlan(
            run_id="run-001",
            cluster_name="white-lion",
            execution_uid=39200065,
            task_id="task:scientific:v1",
            task_contract_sha256="b" * 64,
            task_authority_contract_sha256="a" * 64,
            created_at_utc=created,
            expires_at_utc=created + timedelta(hours=1),
            attempts=(
                ProductionNativeRunAttempt(
                    ordinal=1,
                    nodes=2,
                    mpi_ranks=4,
                    cpus_per_task=1,
                    memory_mib=1024,
                    time_limit_seconds=600,
                ),
            ),
            schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
        )
    )


@pytest.mark.parametrize("topology_envelope", [False, True])
def test_derives_scheduler_and_runtime_inputs_without_binding_name_inference(topology_envelope) -> None:
    payload = _run_binding()
    plan_payload = _run_plan()
    if topology_envelope:
        native_plan = decode_production_native_run_plan(plan_payload)
        plan_payload = encode_production_native_run_plan(replace(
            native_plan, schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
            attempts=(replace(native_plan.attempts[0], nodes=4, mpi_ranks=8, memory_mib=2048),),
            workload_image_sha256="c" * 64, workload_command_argv_sha256s=("d" * 64,),
            apptainer_executable_sha256s=("e" * 64,),
        ))
    process_evidence = NativeIdentityEvidence(
        projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
        canonical_identities=(
            "linux-process:boot-a:100:start:200",
            "linux-process:boot-b:101:start:201",
        ),
        source_artifact_id="native-rank-processes:run-001",
        source_sha256="c" * 64,
        trust_domain="trusted-native-launcher",
        resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
    )

    result = derive_production_native_authority_binding_inputs(
        plan=_plan(),
        run_plan_payload=plan_payload,
        run_plan_sha256=hashlib.sha256(plan_payload).hexdigest(),
        run_binding_payload=payload,
        run_binding_source_artifact_id="native-run-binding:run-001",
        run_binding_sha256=hashlib.sha256(payload).hexdigest(),
        run_binding_trust_domain="trusted-native-launcher",
        supplemental_evidence=(process_evidence,),
        run_binding_address_trust_domain="trusted-scheduler-allocation",
    )
    values = {item.binding_name: item for item in result.inputs}

    assert set(values) == {
        "allocated-node-addresses",
        "allocated-node-names",
        "run-jobs",
        "task-processes",
    }
    assert values["run-jobs"].canonical_identities == (
        "slurm-job:white-lion:14502",
    )
    assert values["allocated-node-names"].canonical_identities == tuple(
        sorted(
            derive_network_name_identity(item.encode("utf-8"))
            for item in ("white-lion-node4", "white-lion-node5")
        )
    )
    assert values["allocated-node-addresses"].canonical_identities == tuple(
        sorted(
            derive_network_address_identity(
                NetworkResolvedAddress(
                    NetworkAddressFamily.IPV4,
                    f"10.0.1.{index}".encode("ascii"),
                )
            )
            for index in (4, 5)
        )
    )
    assert (
        values["allocated-node-addresses"].trust_domain
        == "trusted-scheduler-allocation"
    )
    assert values["task-processes"].canonical_identities == (
        "linux-process:boot-a:100:start:200",
        "linux-process:boot-b:101:start:201",
    )


def test_refuses_missing_process_evidence_or_unadmitted_domain() -> None:
    payload = _run_binding()
    plan_payload = _run_plan()
    arguments = {
        "plan": _plan(),
        "run_plan_payload": plan_payload,
        "run_plan_sha256": hashlib.sha256(plan_payload).hexdigest(),
        "run_binding_payload": payload,
        "run_binding_source_artifact_id": "native-run-binding:run-001",
        "run_binding_sha256": hashlib.sha256(payload).hexdigest(),
        "run_binding_trust_domain": "trusted-native-launcher",
        "run_binding_address_trust_domain": "trusted-scheduler-allocation",
    }
    with pytest.raises(
        ProductionNativeAuthorityBindingInputError, match="evidence is absent"
    ):
        derive_production_native_authority_binding_inputs(
            **arguments,
            supplemental_evidence=(),
        )

    evidence = NativeIdentityEvidence(
        projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
        canonical_identities=("linux-process:boot-a:100:start:200",),
        source_artifact_id="native-rank-processes:run-001",
        source_sha256="c" * 64,
        trust_domain="untrusted-caller",
        resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
    )
    with pytest.raises(
        ProductionNativeAuthorityBindingInputError, match="trust domain"
    ):
        derive_production_native_authority_binding_inputs(
            **arguments,
            supplemental_evidence=(evidence,),
        )


def test_refuses_run_plan_task_or_topology_substitution() -> None:
    binding_payload = _run_binding()
    run_plan_payload = _run_plan()
    arguments = {
        "plan": _plan(),
        "run_plan_payload": run_plan_payload,
        "run_plan_sha256": hashlib.sha256(run_plan_payload).hexdigest(),
        "run_binding_payload": binding_payload,
        "run_binding_source_artifact_id": "native-run-binding:run-001",
        "run_binding_sha256": hashlib.sha256(binding_payload).hexdigest(),
        "run_binding_trust_domain": "trusted-native-launcher",
        "run_binding_address_trust_domain": "trusted-scheduler-allocation",
        "supplemental_evidence": (),
    }
    changed = _plan()
    changed = DynamicAuthorityBindingPlan(
        plan_id=changed.plan_id,
        task_id="task:other:v1",
        contract_sha256=changed.contract_sha256,
        profile_id=changed.profile_id,
        entries=changed.entries,
    )
    with pytest.raises(
        ProductionNativeAuthorityBindingInputError,
        match="plan, binding, task, or contract",
    ):
        derive_production_native_authority_binding_inputs(
            **{**arguments, "plan": changed}
        )


def test_native_identity_evidence_set_has_exact_canonical_round_trip() -> None:
    evidence = (
        NativeIdentityEvidence(
            projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
            canonical_identities=("linux-process:boot-a:100:start:200",),
            source_artifact_id="native-rank-processes:run-001",
            source_sha256="c" * 64,
            trust_domain="trusted-native-launcher",
            resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
        ),
    )
    payload = encode_native_identity_evidence_set(evidence)

    assert decode_native_identity_evidence_set(payload) == evidence

    changed = payload.replace(b'","source_artifact_id"', b'", "source_artifact_id"')
    assert changed != payload
    with pytest.raises(
        ProductionNativeAuthorityBindingInputError, match="noncanonical"
    ):
        decode_native_identity_evidence_set(changed)
