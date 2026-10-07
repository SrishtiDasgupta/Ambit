from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_batch_artifact import PilotBatchArtifactConfiguration
from src.ambit.pilot_batch_artifact_v02 import (
    PILOT_BATCH_PLAN_SCHEMA_V02,
    PilotBatchArtifactV02Configuration,
)
from src.ambit.pilot_harness_deployment_plan import PilotHarnessArtifactRole
from src.ambit.pilot_preparation import (
    PilotPreparationConfiguration,
    PilotPreparationError,
    build_pilot_preparation,
)


def configuration() -> PilotPreparationConfiguration:
    run_id = "ambit-identity-pilot-001"
    run_root = Path(f"/shared/ambit/{run_id}")
    staging = Path(f"/var/lib/ambit/pilot/staging/{run_id}")
    batch = PilotBatchArtifactConfiguration(
        run_id=run_id,
        nonce="a" * 64,
        cluster_name="white-lion",
        coordination_root=run_root / "coordination",
        run_root=run_root,
        batch_script_path=run_root / "input/pilot.sbatch",
        gate_executable=run_root / "qualified/ambit-pilot-gate-v01",
        gate_sha256="1" * 64,
        sif_path=run_root / "qualified/pilot-csv-summary-v01.sif",
        sif_sha256="2" * 64,
        input_path=run_root / "qualified/input_v01.csv",
        input_sha256="3" * 64,
        output_directory=run_root / "workload-output",
    )
    return PilotPreparationConfiguration(
        batch=batch,
        expected_submitter_uid=39200065,
        eligible_nodes=("white-lion-node1", "white-lion-node2"),
        staging_root=staging,
        evidence_root=Path(f"/var/lib/ambit/pilot/evidence/{run_id}"),
        harness_sha256="4" * 64,
        python_interpreter_path=Path("/usr/bin/python3.10"),
        python_interpreter_sha256="5" * 64,
        collector_sha256="6" * 64,
        bpf_object_sha256="7" * 64,
        scontrol_path=Path("/usr/bin/scontrol"),
        scontrol_sha256="8" * 64,
        sacct_path=Path("/usr/bin/sacct"),
        sacct_sha256="9" * 64,
        bpftool_path=Path("/usr/lib/linux-tools-5.15.0-194/bpftool"),
        bpftool_sha256="a" * 64,
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )


def configuration_v02() -> PilotPreparationConfiguration:
    original = configuration()
    batch = original.batch
    return replace(
        original,
        batch=PilotBatchArtifactV02Configuration(
            run_id=batch.run_id,
            nonce=batch.nonce,
            cluster_name=batch.cluster_name,
            coordination_root=batch.coordination_root,
            run_root=batch.run_root,
            batch_script_path=batch.batch_script_path,
            gate_executable=batch.gate_executable,
            gate_sha256=batch.gate_sha256,
            sif_path=batch.run_root
            / "qualified/pilot-csv-summary-witness-v02.sif",
            sif_sha256=batch.sif_sha256,
            witness_sha256="b" * 64,
            invocation_ordinal=1,
            input_path=batch.input_path,
            input_sha256=batch.input_sha256,
            output_directory=batch.output_directory,
        ),
    )


def test_preparation_composes_batch_and_deployment_plans_without_io() -> None:
    prepared = build_pilot_preparation(configuration())
    config = configuration()

    assert prepared.batch.plan_sha256 == prepared.deployment.batch_plan_sha256
    assert prepared.deployment.batch_plan_path == (
        config.staging_root / "pilot-batch-plan.json"
    )
    assert prepared.deployment.coordination_root == config.batch.coordination_root
    assert prepared.deployment.evidence_root == config.evidence_root
    assert prepared.deployment.eligible_nodes == config.eligible_nodes
    assert tuple(binding.role for binding in prepared.deployment.artifacts) == tuple(
        PilotHarnessArtifactRole
    )
    assert prepared.deployment.artifacts[0].path == (
        config.staging_root / "ambit-pilot-harness-v01.pyz"
    )
    assert prepared.deployment.artifacts[2].path == (
        config.staging_root / "ambit-process-collector-v01"
    )
    assert prepared.deployment.artifacts[3].path == (
        config.staging_root / "process_lifecycle_v01.bpf.o"
    )


def test_preparation_is_deterministic_and_retains_independent_hashes() -> None:
    first = build_pilot_preparation(configuration())
    second = build_pilot_preparation(configuration())

    assert first == second
    assert first.deployment_plan_sha256 == second.deployment_plan_sha256
    assert first.deployment_plan_bytes == second.deployment_plan_bytes
    assert first.deployment.artifacts[0].sha256 == "4" * 64
    assert first.deployment.artifacts[1].sha256 == "5" * 64
    assert first.deployment.artifacts[-1].sha256 == "a" * 64


def test_v02_preparation_binds_witness_batch_without_changing_deployment_contract() -> None:
    prepared = build_pilot_preparation(configuration_v02())
    plan = __import__("json").loads(prepared.batch.plan_bytes)

    assert plan["schema_version"] == PILOT_BATCH_PLAN_SCHEMA_V02
    assert prepared.batch.invocation.witness_sha256 == "b" * 64
    assert prepared.batch.plan_sha256 == prepared.deployment.batch_plan_sha256
    assert prepared.deployment.batch_plan_path.name == "pilot-batch-plan.json"


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("staging_root", Path("/var/lib/ambit/pilot/staging/other-run")),
        ("evidence_root", Path("/var/lib/ambit/pilot/evidence/other-run")),
        ("eligible_nodes", ("white-lion-node2", "white-lion-node1")),
        ("harness_sha256", "f" * 63),
        ("python_interpreter_path", Path("/usr/bin/python 3.10")),
        ("workflow_timeout_seconds", 0),
        (
            "batch",
            replace(
                configuration().batch,
                gate_executable=Path("/shared/old-build/ambit-pilot-gate-v01"),
            ),
        ),
    ),
)
def test_preparation_rejects_cross_run_or_unsafe_configuration(
    field: str,
    value: object,
) -> None:
    with pytest.raises(PilotPreparationError):
        build_pilot_preparation(replace(configuration(), **{field: value}))


def test_preparation_contract_is_public() -> None:
    import src.ambit as ambit
    from src.ambit import storage
    from src.ambit.storage.pilot_preparation_store import (
        materialize_pilot_preparation,
        verify_materialized_pilot_preparation,
    )

    assert ambit.PilotPreparationConfiguration is PilotPreparationConfiguration
    assert ambit.build_pilot_preparation is build_pilot_preparation
    assert storage.materialize_pilot_preparation is materialize_pilot_preparation
    assert (
        storage.verify_materialized_pilot_preparation
        is verify_materialized_pilot_preparation
    )
