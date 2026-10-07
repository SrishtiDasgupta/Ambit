"""Pure composition of the deterministic pilot and privileged deployment plans."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .pilot_batch_artifact import (
    PilotBatchArtifact,
    PilotBatchArtifactConfiguration,
    PilotBatchArtifactError,
    build_pilot_batch_artifact,
)
from .pilot_batch_artifact_v02 import (
    PilotBatchArtifactV02,
    PilotBatchArtifactV02Configuration,
    PilotBatchArtifactV02Error,
    build_pilot_batch_artifact_v02,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    PilotHarnessDeploymentPlanValidationError,
    pilot_harness_deployment_plan_bytes,
    pilot_harness_deployment_plan_sha256,
)


class PilotPreparationError(ValueError):
    """Raised when the two pilot plans cannot be composed unambiguously."""


@dataclass(frozen=True)
class PilotPreparationConfiguration:
    batch: PilotBatchArtifactConfiguration | PilotBatchArtifactV02Configuration
    expected_submitter_uid: int
    eligible_nodes: tuple[str, ...]
    staging_root: Path
    evidence_root: Path
    harness_sha256: str
    python_interpreter_path: Path
    python_interpreter_sha256: str
    collector_sha256: str
    bpf_object_sha256: str
    scontrol_path: Path
    scontrol_sha256: str
    sacct_path: Path
    sacct_sha256: str
    bpftool_path: Path
    bpftool_sha256: str
    poll_interval_milliseconds: int
    job_ready_timeout_seconds: int
    workflow_timeout_seconds: int


@dataclass(frozen=True)
class PilotPreparation:
    batch: PilotBatchArtifact | PilotBatchArtifactV02
    deployment: PilotHarnessDeploymentPlan
    deployment_plan_bytes: bytes
    deployment_plan_sha256: str


def _run_root(path: object, expected_parent: Path, run_id: str, field: str) -> Path:
    if not isinstance(path, Path) or path.parent != expected_parent or path.name != run_id:
        raise PilotPreparationError(
            f"{field} must be the frozen pilot parent followed by run_id"
        )
    return path


def build_pilot_preparation(
    configuration: PilotPreparationConfiguration,
) -> PilotPreparation:
    if not isinstance(configuration, PilotPreparationConfiguration):
        raise TypeError("configuration must be a PilotPreparationConfiguration")
    config = configuration
    if not isinstance(
        config.batch,
        (PilotBatchArtifactConfiguration, PilotBatchArtifactV02Configuration),
    ):
        raise PilotPreparationError("batch configuration is invalid")
    run_id = config.batch.run_id
    qualified_root = config.batch.run_root / "qualified"
    expected_runtime_files = (
        (
            config.batch.gate_executable,
            qualified_root / "ambit-pilot-gate-v01",
            "gate_executable",
        ),
        (
            config.batch.sif_path,
            qualified_root
            / (
                "pilot-csv-summary-witness-v02.sif"
                if isinstance(config.batch, PilotBatchArtifactV02Configuration)
                else "pilot-csv-summary-v01.sif"
            ),
            "sif_path",
        ),
        (
            config.batch.input_path,
            qualified_root / "input_v01.csv",
            "input_path",
        ),
    )
    for actual, expected, field in expected_runtime_files:
        if actual != expected:
            raise PilotPreparationError(
                f"{field} must name its frozen copy below run_root"
            )
    staging = _run_root(
        config.staging_root,
        Path("/var/lib/ambit/pilot/staging"),
        run_id,
        "staging_root",
    )
    evidence = _run_root(
        config.evidence_root,
        Path("/var/lib/ambit/pilot/evidence"),
        run_id,
        "evidence_root",
    )
    try:
        batch = (
            build_pilot_batch_artifact_v02(config.batch)
            if isinstance(config.batch, PilotBatchArtifactV02Configuration)
            else build_pilot_batch_artifact(config.batch)
        )
        artifacts = (
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.HARNESS,
                path=staging / "ambit-pilot-harness-v01.pyz",
                sha256=config.harness_sha256,
                mode=0o555,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.PYTHON_INTERPRETER,
                path=config.python_interpreter_path,
                sha256=config.python_interpreter_sha256,
                mode=0o755,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.COLLECTOR,
                path=staging / "ambit-process-collector-v01",
                sha256=config.collector_sha256,
                mode=0o555,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.BPF_OBJECT,
                path=staging / "process_lifecycle_v01.bpf.o",
                sha256=config.bpf_object_sha256,
                mode=0o444,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.SCONTROL,
                path=config.scontrol_path,
                sha256=config.scontrol_sha256,
                mode=0o755,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.SACCT,
                path=config.sacct_path,
                sha256=config.sacct_sha256,
                mode=0o755,
            ),
            PilotHarnessArtifactBinding(
                role=PilotHarnessArtifactRole.BPFTOOL,
                path=config.bpftool_path,
                sha256=config.bpftool_sha256,
                mode=0o755,
            ),
        )
        deployment = PilotHarnessDeploymentPlan(
            run_id=run_id,
            nonce=config.batch.nonce,
            cluster_name=config.batch.cluster_name,
            expected_submitter_uid=config.expected_submitter_uid,
            batch_plan_path=staging / "pilot-batch-plan.json",
            batch_plan_sha256=batch.plan_sha256,
            coordination_root=config.batch.coordination_root,
            evidence_root=evidence,
            eligible_nodes=config.eligible_nodes,
            artifacts=artifacts,
            poll_interval_milliseconds=config.poll_interval_milliseconds,
            job_ready_timeout_seconds=config.job_ready_timeout_seconds,
            workflow_timeout_seconds=config.workflow_timeout_seconds,
        )
    except (
        PilotBatchArtifactError,
        PilotBatchArtifactV02Error,
        PilotHarnessDeploymentPlanValidationError,
    ) as exc:
        raise PilotPreparationError("pilot preparation configuration is invalid") from exc
    return PilotPreparation(
        batch=batch,
        deployment=deployment,
        deployment_plan_bytes=pilot_harness_deployment_plan_bytes(deployment),
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
    )
