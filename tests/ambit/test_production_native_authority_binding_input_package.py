from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.production_native_authority_binding_input_package import (
    ProductionNativeAuthorityBindingInputPackageError,
    create_production_native_authority_binding_input_package,
    verify_production_native_authority_binding_input_package,
)
from src.ambit.production_native_authority_binding_input_package_cli import (
    _parser,
)
from src.ambit.production_native_authority_binding_inputs import (
    NativeIdentityEvidence,
    encode_native_identity_evidence_set,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    encode_production_native_run_binding,
    encode_production_native_run_plan,
)
from src.ambit.schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingSourceKind,
    BindingValueProjection,
    DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry,
)
from src.ambit.storage.json_dynamic_authority_bindings import (
    encode_dynamic_authority_binding_plan,
)


ROOT = Path(__file__).resolve().parents[2]
IMPLEMENTATION = (
    ROOT / "src/ambit/production_native_authority_binding_input_package.py"
)
PRODUCER = ROOT / "src/ambit/production_native_authority_binding_inputs.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(root: Path) -> tuple[Path, Path, Path, Path]:
    binding_plan = DynamicAuthorityBindingPlan(
        plan_id="native-plan:run-001",
        task_id="task:scientific:v1",
        contract_sha256="a" * 64,
        profile_id="profile:native",
        entries=(
            DynamicAuthorityBindingPlanEntry(
                binding_name="run-jobs",
                contract_binding=True,
                source_kind=BindingSourceKind.SCHEDULER_ALLOCATION,
                resolution_phase=BindingResolutionPhase.POST_ALLOCATION,
                planned_identities=(),
                policy_sha256=None,
                trusted_source_domains=("trusted-native-launcher",),
                value_projection=BindingValueProjection.SLURM_JOB_IDENTITY,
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
    created = datetime(2026, 11, 5, 10, 0, tzinfo=timezone.utc)
    run_plan = ProductionNativeRunPlan(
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
    run_binding = ProductionNativeRunBinding(
        run_id="run-001",
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14502,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=("white-lion-node4", "white-lion-node5"),
        expected_task_count=4,
    )
    evidence = (
        NativeIdentityEvidence(
            projection=BindingValueProjection.RUNTIME_PROCESS_IDENTITIES,
            canonical_identities=("linux-process:boot-a:100:start:200",),
            source_artifact_id="rank-process-binding:run-001",
            source_sha256="c" * 64,
            trust_domain="trusted-native-launcher",
            resolution_phase=BindingResolutionPhase.PRE_EXECUTION,
        ),
    )
    paths = (
        root / "binding-plan.json",
        root / "native-run-plan.json",
        root / "native-run-binding.json",
        root / "native-identity-evidence.json",
    )
    payloads = (
        encode_dynamic_authority_binding_plan(binding_plan),
        encode_production_native_run_plan(run_plan),
        encode_production_native_run_binding(run_binding),
        encode_native_identity_evidence_set(evidence),
    )
    for path, payload in zip(paths, payloads):
        path.write_bytes(payload)
    return paths


def test_creates_and_replays_native_binding_input_package(tmp_path: Path) -> None:
    plan, run_plan, run_binding, evidence = _sources(tmp_path)
    destination = tmp_path / "package"

    created = create_production_native_authority_binding_input_package(
        binding_plan=plan,
        native_run_plan=run_plan,
        native_run_binding=run_binding,
        native_identity_evidence=evidence,
        runtime_implementation=IMPLEMENTATION,
        producer_implementation=PRODUCER,
        destination=destination,
        binding_plan_sha256=_sha(plan),
        native_run_plan_sha256=_sha(run_plan),
        native_run_binding_sha256=_sha(run_binding),
        native_identity_evidence_sha256=_sha(evidence),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
        producer_implementation_sha256=_sha(PRODUCER),
        run_binding_source_artifact_id="native-run-binding:run-001",
        run_binding_trust_domain="trusted-native-launcher",
        run_binding_address_trust_domain="trusted-scheduler-allocation",
    )

    assert created == verify_production_native_authority_binding_input_package(
        destination
    )
    assert created["status"] == "trusted-native-binding-inputs-complete"
    assert created["binding_count"] == 2


def test_replay_rejects_changed_native_source(tmp_path: Path) -> None:
    plan, run_plan, run_binding, evidence = _sources(tmp_path)
    destination = tmp_path / "package"
    create_production_native_authority_binding_input_package(
        binding_plan=plan,
        native_run_plan=run_plan,
        native_run_binding=run_binding,
        native_identity_evidence=evidence,
        runtime_implementation=IMPLEMENTATION,
        producer_implementation=PRODUCER,
        destination=destination,
        binding_plan_sha256=_sha(plan),
        native_run_plan_sha256=_sha(run_plan),
        native_run_binding_sha256=_sha(run_binding),
        native_identity_evidence_sha256=_sha(evidence),
        runtime_implementation_sha256=_sha(IMPLEMENTATION),
        producer_implementation_sha256=_sha(PRODUCER),
        run_binding_source_artifact_id="native-run-binding:run-001",
        run_binding_trust_domain="trusted-native-launcher",
        run_binding_address_trust_domain="trusted-scheduler-allocation",
    )
    run_binding.write_bytes(run_binding.read_bytes() + b" ")

    with pytest.raises(
        ProductionNativeAuthorityBindingInputPackageError,
        match="source digest changed",
    ):
        verify_production_native_authority_binding_input_package(destination)


def test_cli_requires_explicit_native_sources_and_provenance() -> None:
    parsed = _parser().parse_args(
        [
            "create",
            "/tmp/plan",
            "/tmp/run-plan",
            "/tmp/run-binding",
            "/tmp/evidence",
            "/tmp/output",
            "--runtime-implementation",
            "/tmp/implementation",
            "--producer-implementation",
            "/tmp/producer",
            "--binding-plan-sha256",
            "a" * 64,
            "--native-run-plan-sha256",
            "b" * 64,
            "--native-run-binding-sha256",
            "c" * 64,
            "--native-identity-evidence-sha256",
            "d" * 64,
            "--runtime-implementation-sha256",
            "e" * 64,
            "--producer-implementation-sha256",
            "f" * 64,
            "--run-binding-source-artifact-id",
            "native-run-binding:run-001",
            "--run-binding-trust-domain",
            "trusted-native-launcher",
            "--run-binding-address-trust-domain",
            "trusted-scheduler-allocation",
        ]
    )

    assert parsed.command == "create"
    assert (
        parsed.run_binding_address_trust_domain
        == "trusted-scheduler-allocation"
    )
