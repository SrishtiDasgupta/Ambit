from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_workload_plan import (
    PilotHarnessWorkloadFiles,
    PilotHarnessWorkloadPlanError,
    read_pilot_harness_workload_binding,
    read_pilot_harness_workload_files,
)
from src.ambit.schemas.pilot_barrier import BarrierWorkloadBinding


RUN = "pilot-workload-plan-001"
NONCE = "a" * 64
SIF = "b" * 64
WORKLOAD = ("/usr/bin/apptainer", "exec", "/opt/ambit/pilot.sif")


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def batch_value(tmp_path: Path) -> dict[str, object]:
    step_gate = (
        "/opt/ambit/gate",
        "--mode",
        "step",
        "--sif-sha256",
        SIF,
        "--",
        *WORKLOAD,
    )
    srun = ("/usr/bin/srun", "--exact", *step_gate)
    return {
        "allocation": {},
        "batch_script_path": "/opt/ambit/pilot.sbatch",
        "cluster_name": "white-lion",
        "coordination_root": str(tmp_path / "coordination"),
        "gate_sha256": "c" * 64,
        "input_sha256": "d" * 64,
        "job_gate_argv": ["/opt/ambit/gate", "--", *srun],
        "nonce": NONCE,
        "output_directory": "/opt/ambit/output",
        "run_id": RUN,
        "run_root": "/opt/ambit",
        "sbatch_argv": ["/usr/bin/sbatch", "--parsable", "/opt/ambit/pilot.sbatch"],
        "schema_version": "ambit.pilot-batch-plan/v0.1",
        "script_sha256": "e" * 64,
        "sif_sha256": SIF,
        "srun_argv": list(srun),
        "step_gate_argv": list(step_gate),
        "workload_argv": list(WORKLOAD),
    }


def plan(tmp_path: Path, payload: bytes) -> PilotHarnessDeploymentPlan:
    source = tmp_path / "pilot-batch-plan.json"
    source.write_bytes(payload)
    source.chmod(0o400)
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
        RUN,
        NONCE,
        "white-lion",
        39_200_065,
        source,
        hashlib.sha256(payload).hexdigest(),
        tmp_path / "coordination",
        tmp_path / "evidence",
        ("white-lion-node3",),
        artifacts,
        100,
        120,
        600,
    )


def test_exact_digest_bound_batch_plan_yields_only_frozen_workload(
    tmp_path: Path,
) -> None:
    payload = canonical(batch_value(tmp_path))

    result = read_pilot_harness_workload_binding(plan(tmp_path, payload))

    assert result == BarrierWorkloadBinding(SIF, WORKLOAD)


def test_reader_derives_host_files_only_from_validated_bind_mounts(
    tmp_path: Path,
) -> None:
    value = batch_value(tmp_path)
    input_path = tmp_path / "qualified/input_v01.csv"
    output_root = tmp_path / "workload-output"
    workload = (
        "/usr/bin/apptainer", "exec", "--bind",
        f"{input_path}:/ambit/input/input.csv:ro", "--bind",
        f"{output_root}:/ambit/output:rw", "/opt/ambit/pilot.sif",
    )
    value["workload_argv"] = list(workload)
    step_gate = list(value["step_gate_argv"])
    step_gate[step_gate.index("--") + 1 :] = workload
    value["step_gate_argv"] = step_gate
    srun = ["/usr/bin/srun", "--exact", *step_gate]
    value["srun_argv"] = srun
    value["job_gate_argv"] = ["/opt/ambit/gate", "--", *srun]
    payload = canonical(value)

    assert read_pilot_harness_workload_files(plan(tmp_path, payload)) == (
        PilotHarnessWorkloadFiles(input_path, output_root / "result.json")
    )


@pytest.mark.parametrize("mutation", ("command", "gate", "noncanonical"))
def test_reader_rejects_unbound_or_noncanonical_workload(
    tmp_path: Path, mutation: str
) -> None:
    value = batch_value(tmp_path)
    if mutation == "command":
        value["workload_argv"] = ["/usr/bin/false"]
    elif mutation == "gate":
        value["step_gate_argv"] = ["/opt/ambit/gate", "--", "/usr/bin/false"]
    payload = canonical(value)
    if mutation == "noncanonical":
        payload = json.dumps(value, indent=2).encode() + b"\n"

    with pytest.raises(PilotHarnessWorkloadPlanError):
        read_pilot_harness_workload_binding(plan(tmp_path, payload))


def test_workload_plan_reader_is_public() -> None:
    import src.ambit as ambit

    assert "read_pilot_harness_workload_binding" in ambit.__all__
