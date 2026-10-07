from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_batch_artifact import build_pilot_batch_artifact
from src.ambit.pilot_batch_artifact_v02 import (
    PILOT_BATCH_PLAN_SCHEMA_V02,
    PilotBatchArtifactV02Configuration,
    PilotBatchArtifactV02Error,
    build_pilot_batch_artifact_v02,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_workload_plan import (
    PilotHarnessWorkloadPlanError,
    read_pilot_harness_apptainer_invocation_plan,
    read_pilot_harness_workload_binding,
)
from tests.ambit.test_pilot_batch_artifact import configuration as v01_configuration


def configuration() -> PilotBatchArtifactV02Configuration:
    root = Path("/nfshome/user/ambit/run-010")
    return PilotBatchArtifactV02Configuration(
        "ambit-identity-pilot-010",
        "a" * 64,
        "white-lion",
        root / "coordination",
        root,
        root / "pilot.sbatch",
        root / "qualified/ambit-pilot-gate-v01",
        "b" * 64,
        root / "qualified/pilot-csv-summary-witness-v02.sif",
        "c" * 64,
        "d" * 64,
        1,
        root / "qualified/input_v01.csv",
        "e" * 64,
        root / "task-output",
    )


def deployment(tmp_path: Path, payload: bytes) -> PilotHarnessDeploymentPlan:
    source = tmp_path / "pilot-batch-plan.json"
    source.write_bytes(payload)
    source.chmod(0o400)
    config = configuration()
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/opt/ambit") / role.value,
            "f" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        config.run_id,
        config.nonce,
        config.cluster_name,
        39_200_065,
        source,
        hashlib.sha256(payload).hexdigest(),
        config.coordination_root,
        tmp_path / "evidence",
        ("white-lion-node3",),
        artifacts,
        100,
        120,
        600,
    )


def test_v02_binds_the_witness_handshake_without_changing_v01() -> None:
    before = build_pilot_batch_artifact(v01_configuration())
    artifact = build_pilot_batch_artifact_v02(configuration())
    after = build_pilot_batch_artifact(v01_configuration())
    plan = json.loads(artifact.plan_bytes)

    assert before == after
    assert plan["schema_version"] == PILOT_BATCH_PLAN_SCHEMA_V02
    assert plan["invocation"] == {
        "command_argv_sha256": artifact.invocation.command_argv_sha256,
        "container_coordination_root": "/ambit/coordination",
        "invocation_ordinal": 1,
        "witness_sha256": "d" * 64,
        "worker_argv": list(artifact.invocation.worker_argv),
    }
    assert artifact.workload_argv.count("--bind") == 3
    assert (
        f"{configuration().coordination_root}:/ambit/coordination:rw"
        in artifact.workload_argv
    )
    witness_index = artifact.workload_argv.index(
        "/opt/ambit/bin/ambit-container-witness-v01"
    )
    separator = artifact.workload_argv.index("--", witness_index)
    assert artifact.workload_argv[separator + 1 :] == artifact.invocation.worker_argv
    assert artifact.step_gate_argv[-len(artifact.workload_argv) :] == artifact.workload_argv
    assert artifact.srun_argv[-len(artifact.step_gate_argv) :] == artifact.step_gate_argv
    assert artifact.job_gate_argv[-len(artifact.srun_argv) :] == artifact.srun_argv
    assert hashlib.sha256(artifact.script_bytes).hexdigest() == artifact.script_sha256
    assert hashlib.sha256(artifact.plan_bytes).hexdigest() == artifact.plan_sha256


def test_v02_loader_recovers_only_the_digest_bound_invocation(
    tmp_path: Path,
) -> None:
    artifact = build_pilot_batch_artifact_v02(configuration())
    deployed = deployment(tmp_path, artifact.plan_bytes)

    assert read_pilot_harness_apptainer_invocation_plan(deployed) == artifact.invocation
    workload = read_pilot_harness_workload_binding(deployed)
    assert workload.sif_sha256 == artifact.invocation.sif_sha256
    assert workload.command_argv == artifact.workload_argv


def test_v02_loader_rejects_a_plan_whose_witness_tail_was_substituted(
    tmp_path: Path,
) -> None:
    artifact = build_pilot_batch_artifact_v02(configuration())
    value = json.loads(artifact.plan_bytes)
    workload = value["workload_argv"]
    witness = workload.index("/opt/ambit/bin/ambit-container-witness-v01")
    workload[witness] = "/opt/ambit/bin/not-the-witness"
    step = value["step_gate_argv"]
    step[-len(workload) :] = workload
    srun = value["srun_argv"]
    srun[-len(step) :] = step
    job = value["job_gate_argv"]
    job[-len(srun) :] = srun
    payload = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()

    with pytest.raises(PilotHarnessWorkloadPlanError, match="witness"):
        read_pilot_harness_apptainer_invocation_plan(deployment(tmp_path, payload))


@pytest.mark.parametrize(
    "changed",
    [
        {"witness_sha256": "D" * 64},
        {"invocation_ordinal": 0},
        {"coordination_root": Path("/outside")},
    ],
)
def test_v02_rejects_incomplete_or_unsafe_invocation_contracts(changed) -> None:
    with pytest.raises(PilotBatchArtifactV02Error):
        build_pilot_batch_artifact_v02(replace(configuration(), **changed))


def test_v02_batch_contract_is_public_without_replacing_v01() -> None:
    import src.ambit as ambit

    for name in (
        "PILOT_BATCH_PLAN_SCHEMA_V01",
        "PILOT_BATCH_PLAN_SCHEMA_V02",
        "PilotBatchArtifact",
        "PilotBatchArtifactV02",
        "PilotBatchArtifactConfiguration",
        "PilotBatchArtifactV02Configuration",
        "build_pilot_batch_artifact",
        "build_pilot_batch_artifact_v02",
    ):
        assert hasattr(ambit, name)
        assert name in ambit.__all__
