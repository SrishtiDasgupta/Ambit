from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_batch_artifact import (
    PilotBatchArtifactConfiguration,
    PilotBatchArtifactError,
    build_pilot_batch_artifact,
)


GATE_SHA = "b8cffa2fc8824e2521e0d832af8f083ca2ddef56f01d72aad454270aa13ba3ab"
SIF_SHA = "fef726ab9aff117730e0e307e16530eb8a12e955cea530807b3a9787ab3b42a4"
INPUT_SHA = "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"


def configuration() -> PilotBatchArtifactConfiguration:
    return PilotBatchArtifactConfiguration(
        run_id="ambit-pilot-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        coordination_root=Path("/nfshome/user_srishti/ambit-private-evidence/run-001/coordination"),
        run_root=Path("/nfshome/user_srishti/ambit-private-evidence/run-001"),
        batch_script_path=Path("/nfshome/user_srishti/ambit-private-evidence/run-001/input/pilot.sbatch"),
        gate_executable=Path("/nfshome/user_srishti/Ambit/Ambit/build/pilot-gate-v01/ambit-pilot-gate-v01"),
        gate_sha256=GATE_SHA,
        sif_path=Path("/nfshome/user_srishti/ambit-private-evidence/pilot-sif-build-v2-2026-10-04/pilot-csv-summary-v01.sif"),
        sif_sha256=SIF_SHA,
        input_path=Path("/nfshome/user_srishti/Ambit/Ambit/src/ambit/pilot/input_v01.csv"),
        input_sha256=INPUT_SHA,
        output_directory=Path("/nfshome/user_srishti/ambit-private-evidence/run-001/workload-output"),
    )


def test_batch_script_is_self_contained_and_freezes_pilot_allocation() -> None:
    artifact = build_pilot_batch_artifact(configuration())
    script = artifact.script_bytes.decode("utf-8")

    assert script.startswith("#!/bin/bash\n")
    directives = (
        "#SBATCH --job-name=ambit-identity-pilot",
        "#SBATCH --partition=batch",
        "#SBATCH --nodes=1",
        "#SBATCH --ntasks=1",
        "#SBATCH --cpus-per-task=1",
        "#SBATCH --mincpus=2",
        "#SBATCH --exclusive",
        "#SBATCH --time=00:10:00",
        "#SBATCH --no-requeue",
        "#SBATCH --export=NONE",
        f"#SBATCH --chdir={configuration().run_root}",
        f"#SBATCH --output={configuration().run_root}/slurm.out",
        f"#SBATCH --error={configuration().run_root}/slurm.err",
    )
    for directive in directives:
        assert directive in script
    assert "#SBATCH --nodelist" not in script
    assert "set -euo pipefail" in script
    assert "umask 077" in script
    assert "export LC_ALL=C" in script
    assert "export TZ=UTC" in script


def test_nested_argument_vectors_are_exact_and_shell_free() -> None:
    config = configuration()
    artifact = build_pilot_batch_artifact(config)

    assert artifact.sbatch_argv == (
        "/usr/bin/sbatch",
        "--parsable",
        str(config.batch_script_path),
    )
    assert artifact.job_gate_argv[:3] == (
        str(config.gate_executable),
        "--mode",
        "job",
    )
    assert artifact.job_gate_argv[-len(artifact.srun_argv) :] == artifact.srun_argv
    assert artifact.srun_argv[:7] == (
        "/usr/bin/srun",
        "--nodes=1",
        "--ntasks=1",
        "--cpus-per-task=1",
        "--exact",
        str(config.gate_executable),
        "--mode",
    )
    assert artifact.srun_argv[-len(artifact.step_gate_argv) :] == artifact.step_gate_argv
    assert artifact.step_gate_argv[-len(artifact.workload_argv) :] == artifact.workload_argv
    assert artifact.workload_argv == (
        "/usr/bin/apptainer",
        "exec",
        "--cleanenv",
        "--containall",
        "--bind",
        f"{config.input_path}:/ambit/input/input.csv:ro",
        "--bind",
        f"{config.output_directory}:/ambit/output:rw",
        str(config.sif_path),
        "/opt/ambit/bin/pilot-csv-summary",
        "/ambit/input/input.csv",
        "/ambit/output/result.json",
    )
    script = artifact.script_bytes.decode("utf-8")
    assert "exec " in script
    for forbidden in ("eval ", "source ", "bash -c", "sh -c", "`", "$("):
        assert forbidden not in script


def test_artifact_hashes_script_and_canonical_plan() -> None:
    artifact = build_pilot_batch_artifact(configuration())

    assert artifact.script_sha256 == hashlib.sha256(artifact.script_bytes).hexdigest()
    assert artifact.plan_bytes.endswith(b"\n")
    assert artifact.plan_sha256 == hashlib.sha256(artifact.plan_bytes).hexdigest()
    assert artifact.gate_sha256 == GATE_SHA
    assert artifact.sif_sha256 == SIF_SHA
    assert artifact.input_sha256 == INPUT_SHA
    assert __import__("json").loads(artifact.plan_bytes)["allocation"][
        "minimum_cpus_per_node"
    ] == 2
    for argv in (
        artifact.sbatch_argv,
        artifact.job_gate_argv,
        artifact.srun_argv,
        artifact.step_gate_argv,
        artifact.workload_argv,
    ):
        assert list(argv) == __import__("json").loads(artifact.plan_bytes)[
            {
                artifact.sbatch_argv: "sbatch_argv",
                artifact.job_gate_argv: "job_gate_argv",
                artifact.srun_argv: "srun_argv",
                artifact.step_gate_argv: "step_gate_argv",
                artifact.workload_argv: "workload_argv",
            }[argv]
        ]


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("run_id", "../run"),
        ("nonce", "A" * 64),
        ("cluster_name", "white lion"),
        ("run_root", Path("relative/run")),
        ("batch_script_path", Path("/tmp/pilot script.sbatch")),
        ("gate_executable", Path("/tmp/gate\nchanged")),
        ("gate_sha256", "f" * 63),
        ("sif_sha256", "F" * 64),
        ("input_sha256", "not-a-digest"),
    ),
)
def test_configuration_rejects_unsafe_or_ambiguous_values(
    field: str,
    value: object,
) -> None:
    with pytest.raises(PilotBatchArtifactError):
        build_pilot_batch_artifact(replace(configuration(), **{field: value}))


def test_public_api_exports_batch_artifact_builder() -> None:
    import src.ambit as ambit

    assert ambit.PilotBatchArtifactConfiguration is PilotBatchArtifactConfiguration
    assert ambit.build_pilot_batch_artifact is build_pilot_batch_artifact
    assert "PilotBatchArtifactConfiguration" in ambit.__all__
    assert "build_pilot_batch_artifact" in ambit.__all__
