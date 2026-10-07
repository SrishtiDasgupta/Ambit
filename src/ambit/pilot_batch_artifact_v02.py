"""Versioned pilot batch artifact with an in-SIF invocation witness."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from .pilot_apptainer_invocation_plan import PilotApptainerInvocationPlan


PILOT_BATCH_PLAN_SCHEMA_V02 = "ambit.pilot-batch-plan/v0.2"
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_SAFE_PATH = re.compile(r"^[A-Za-z0-9_./:-]+$")
_CONTAINER_COORDINATION_ROOT = "/ambit/coordination"
_WITNESS = "/opt/ambit/bin/ambit-container-witness-v01"
_WORKER = "/opt/ambit/bin/pilot-csv-summary"


class PilotBatchArtifactV02Error(ValueError):
    """Raised when a witness-bearing batch artifact is unsafe or ambiguous."""


@dataclass(frozen=True)
class PilotBatchArtifactV02Configuration:
    run_id: str
    nonce: str
    cluster_name: str
    coordination_root: Path
    run_root: Path
    batch_script_path: Path
    gate_executable: Path
    gate_sha256: str
    sif_path: Path
    sif_sha256: str
    witness_sha256: str
    invocation_ordinal: int
    input_path: Path
    input_sha256: str
    output_directory: Path


@dataclass(frozen=True)
class PilotBatchArtifactV02:
    script_bytes: bytes
    script_sha256: str
    plan_bytes: bytes
    plan_sha256: str
    invocation: PilotApptainerInvocationPlan
    sbatch_argv: tuple[str, ...]
    job_gate_argv: tuple[str, ...]
    srun_argv: tuple[str, ...]
    step_gate_argv: tuple[str, ...]
    workload_argv: tuple[str, ...]


def _path(value: object, field: str) -> Path:
    if (
        not isinstance(value, Path)
        or not value.is_absolute()
        or ".." in value.parts
        or "//" in value.as_posix()
        or not _SAFE_PATH.fullmatch(value.as_posix())
    ):
        raise PilotBatchArtifactV02Error(f"{field} must be a safe absolute path")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise PilotBatchArtifactV02Error(f"{field} must be a SHA-256 digest")
    return value


def _within(path: Path, root: Path, field: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise PilotBatchArtifactV02Error(f"{field} must be below run_root") from exc


def _validate(
    value: PilotBatchArtifactV02Configuration,
) -> PilotBatchArtifactV02Configuration:
    if not isinstance(value, PilotBatchArtifactV02Configuration):
        raise TypeError("value must be a PilotBatchArtifactV02Configuration")
    if not _RUN_ID.fullmatch(value.run_id):
        raise PilotBatchArtifactV02Error("run_id is invalid")
    if not _NAME.fullmatch(value.cluster_name):
        raise PilotBatchArtifactV02Error("cluster_name is invalid")
    for field in ("nonce", "gate_sha256", "sif_sha256", "witness_sha256", "input_sha256"):
        _digest(getattr(value, field), field)
    if (
        isinstance(value.invocation_ordinal, bool)
        or not isinstance(value.invocation_ordinal, int)
        or value.invocation_ordinal < 1
    ):
        raise PilotBatchArtifactV02Error("invocation_ordinal must be positive")
    run_root = _path(value.run_root, "run_root")
    coordination = _path(value.coordination_root, "coordination_root")
    script = _path(value.batch_script_path, "batch_script_path")
    gate = _path(value.gate_executable, "gate_executable")
    sif = _path(value.sif_path, "sif_path")
    input_path = _path(value.input_path, "input_path")
    output = _path(value.output_directory, "output_directory")
    for path, field in (
        (coordination, "coordination_root"),
        (script, "batch_script_path"),
        (output, "output_directory"),
    ):
        _within(path, run_root, field)
    if script.suffix != ".sbatch":
        raise PilotBatchArtifactV02Error("batch_script_path must end in .sbatch")
    if len({coordination, script, output}) != 3:
        raise PilotBatchArtifactV02Error("run output paths must be distinct")
    if not gate.name or not sif.name or not input_path.name:
        raise PilotBatchArtifactV02Error("artifact paths must name files")
    return value


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def build_pilot_batch_artifact_v02(
    configuration: PilotBatchArtifactV02Configuration,
) -> PilotBatchArtifactV02:
    """Build a new artifact without changing the frozen v0.1 batch format."""

    config = _validate(configuration)
    worker_argv = (
        _WORKER,
        "/ambit/input/input.csv",
        "/ambit/output/result.json",
    )
    invocation = PilotApptainerInvocationPlan(
        config.run_id,
        config.nonce,
        config.invocation_ordinal,
        config.sif_sha256,
        config.witness_sha256,
        worker_argv,
    )
    witness_argv = (
        _WITNESS,
        "--coordination-root",
        _CONTAINER_COORDINATION_ROOT,
        "--run-id",
        config.run_id,
        "--nonce",
        config.nonce,
        "--invocation-ordinal",
        str(config.invocation_ordinal),
        "--sif-sha256",
        config.sif_sha256,
        "--command-argv-sha256",
        invocation.command_argv_sha256,
        "--",
        *worker_argv,
    )
    workload_argv = (
        "/usr/bin/apptainer",
        "exec",
        "--cleanenv",
        "--containall",
        "--bind",
        f"{config.input_path}:/ambit/input/input.csv:ro",
        "--bind",
        f"{config.output_directory}:/ambit/output:rw",
        "--bind",
        f"{config.coordination_root}:{_CONTAINER_COORDINATION_ROOT}:rw",
        str(config.sif_path),
        *witness_argv,
    )
    common_gate = (
        str(config.gate_executable),
        "--coordination-root",
        str(config.coordination_root),
        "--run-id",
        config.run_id,
        "--nonce",
        config.nonce,
        "--cluster-name",
        config.cluster_name,
    )
    step_gate_argv = (
        common_gate[0],
        "--mode",
        "step",
        *common_gate[1:],
        "--sif-path",
        str(config.sif_path),
        "--sif-sha256",
        config.sif_sha256,
        "--",
        *workload_argv,
    )
    srun_argv = (
        "/usr/bin/srun",
        "--nodes=1",
        "--ntasks=1",
        "--cpus-per-task=1",
        "--exact",
        *step_gate_argv,
    )
    job_gate_argv = (
        common_gate[0],
        "--mode",
        "job",
        *common_gate[1:],
        "--",
        *srun_argv,
    )
    sbatch_argv = ("/usr/bin/sbatch", "--parsable", str(config.batch_script_path))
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
        f"#SBATCH --chdir={config.run_root}",
        f"#SBATCH --output={config.run_root}/slurm.out",
        f"#SBATCH --error={config.run_root}/slurm.err",
    )
    script_bytes = "\n".join(
        (
            "#!/bin/bash",
            *directives,
            "",
            "set -euo pipefail",
            "umask 077",
            "export LC_ALL=C",
            "export TZ=UTC",
            "",
            f"exec {shlex.join(job_gate_argv)}",
            "",
        )
    ).encode("utf-8")
    script_sha256 = hashlib.sha256(script_bytes).hexdigest()
    plan_bytes = _canonical(
        {
            "allocation": {
                "cpus_per_task": 1,
                "exclusive": True,
                "minimum_cpus_per_node": 2,
                "nodes": 1,
                "partition": "batch",
                "requeue": False,
                "tasks": 1,
                "time_limit": "00:10:00",
            },
            "batch_script_path": str(config.batch_script_path),
            "cluster_name": config.cluster_name,
            "coordination_root": str(config.coordination_root),
            "gate_sha256": config.gate_sha256,
            "input_sha256": config.input_sha256,
            "invocation": {
                "command_argv_sha256": invocation.command_argv_sha256,
                "container_coordination_root": _CONTAINER_COORDINATION_ROOT,
                "invocation_ordinal": invocation.invocation_ordinal,
                "witness_sha256": invocation.witness_sha256,
                "worker_argv": list(invocation.worker_argv),
            },
            "job_gate_argv": list(job_gate_argv),
            "nonce": config.nonce,
            "output_directory": str(config.output_directory),
            "run_id": config.run_id,
            "run_root": str(config.run_root),
            "sbatch_argv": list(sbatch_argv),
            "schema_version": PILOT_BATCH_PLAN_SCHEMA_V02,
            "script_sha256": script_sha256,
            "sif_sha256": config.sif_sha256,
            "srun_argv": list(srun_argv),
            "step_gate_argv": list(step_gate_argv),
            "workload_argv": list(workload_argv),
        }
    )
    return PilotBatchArtifactV02(
        script_bytes,
        script_sha256,
        plan_bytes,
        hashlib.sha256(plan_bytes).hexdigest(),
        invocation,
        sbatch_argv,
        job_gate_argv,
        srun_argv,
        step_gate_argv,
        workload_argv,
    )
