"""Pure construction of the deterministic Slurm--Apptainer pilot batch artifact."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
from dataclasses import dataclass
from pathlib import Path


PILOT_BATCH_PLAN_SCHEMA_V01 = "ambit.pilot-batch-plan/v0.1"
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_./:-]+$")


class PilotBatchArtifactError(ValueError):
    """Raised when the frozen pilot batch artifact cannot be constructed safely."""


@dataclass(frozen=True)
class PilotBatchArtifactConfiguration:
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
    input_path: Path
    input_sha256: str
    output_directory: Path


@dataclass(frozen=True)
class PilotBatchArtifact:
    script_bytes: bytes
    script_sha256: str
    plan_bytes: bytes
    plan_sha256: str
    gate_sha256: str
    sif_sha256: str
    input_sha256: str
    sbatch_argv: tuple[str, ...]
    job_gate_argv: tuple[str, ...]
    srun_argv: tuple[str, ...]
    step_gate_argv: tuple[str, ...]
    workload_argv: tuple[str, ...]


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotBatchArtifactError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _path(value: object, field: str) -> Path:
    if not isinstance(value, Path):
        raise PilotBatchArtifactError(f"{field} must be a Path")
    text = value.as_posix()
    if (
        not value.is_absolute()
        or ".." in value.parts
        or not _SAFE_PATH_RE.fullmatch(text)
        or "//" in text
    ):
        raise PilotBatchArtifactError(f"{field} must be a safe absolute path")
    return value


def _within(path: Path, root: Path, field: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise PilotBatchArtifactError(f"{field} must be below run_root") from exc


def _validated(
    config: PilotBatchArtifactConfiguration,
) -> PilotBatchArtifactConfiguration:
    if not isinstance(config, PilotBatchArtifactConfiguration):
        raise TypeError("config must be a PilotBatchArtifactConfiguration")
    if not _RUN_ID_RE.fullmatch(config.run_id):
        raise PilotBatchArtifactError("run_id is not canonical")
    _digest(config.nonce, "nonce")
    if not _NAME_RE.fullmatch(config.cluster_name):
        raise PilotBatchArtifactError("cluster_name is not canonical")
    run_root = _path(config.run_root, "run_root")
    coordination = _path(config.coordination_root, "coordination_root")
    script = _path(config.batch_script_path, "batch_script_path")
    gate = _path(config.gate_executable, "gate_executable")
    sif = _path(config.sif_path, "sif_path")
    input_path = _path(config.input_path, "input_path")
    output = _path(config.output_directory, "output_directory")
    _within(coordination, run_root, "coordination_root")
    _within(script, run_root, "batch_script_path")
    _within(output, run_root, "output_directory")
    if script.suffix != ".sbatch":
        raise PilotBatchArtifactError("batch_script_path must end in .sbatch")
    if len({coordination, script, output}) != 3:
        raise PilotBatchArtifactError("run output paths must be distinct")
    _digest(config.gate_sha256, "gate_sha256")
    _digest(config.sif_sha256, "sif_sha256")
    _digest(config.input_sha256, "input_sha256")
    if gate.name == "" or sif.name == "" or input_path.name == "":
        raise PilotBatchArtifactError("artifact paths must name files")
    return config


def _canonical(data: dict[str, object]) -> bytes:
    return (
        json.dumps(
            data,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def build_pilot_batch_artifact(
    configuration: PilotBatchArtifactConfiguration,
) -> PilotBatchArtifact:
    config = _validated(configuration)
    workload_argv = (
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
    sbatch_argv = (
        "/usr/bin/sbatch",
        "--parsable",
        str(config.batch_script_path),
    )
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
    script_text = "\n".join(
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
    )
    script_bytes = script_text.encode("utf-8")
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
            "job_gate_argv": list(job_gate_argv),
            "nonce": config.nonce,
            "output_directory": str(config.output_directory),
            "run_id": config.run_id,
            "run_root": str(config.run_root),
            "sbatch_argv": list(sbatch_argv),
            "schema_version": PILOT_BATCH_PLAN_SCHEMA_V01,
            "script_sha256": script_sha256,
            "sif_sha256": config.sif_sha256,
            "srun_argv": list(srun_argv),
            "step_gate_argv": list(step_gate_argv),
            "workload_argv": list(workload_argv),
        }
    )
    return PilotBatchArtifact(
        script_bytes=script_bytes,
        script_sha256=script_sha256,
        plan_bytes=plan_bytes,
        plan_sha256=hashlib.sha256(plan_bytes).hexdigest(),
        gate_sha256=config.gate_sha256,
        sif_sha256=config.sif_sha256,
        input_sha256=config.input_sha256,
        sbatch_argv=sbatch_argv,
        job_gate_argv=job_gate_argv,
        srun_argv=srun_argv,
        step_gate_argv=step_gate_argv,
        workload_argv=workload_argv,
    )
