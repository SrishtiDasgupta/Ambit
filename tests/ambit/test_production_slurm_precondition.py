from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.production_slurm_precondition import (
    ProductionSlurmPreconditionActivation,
    ProductionSlurmPreconditionError,
    ProductionSlurmPreconditionVerifier,
)
from src.ambit.production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from src.ambit.schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.slurm_channel_qualification_binding import (
    slurm_channel_configuration_v01,
)
from src.ambit.slurm_snapshot_collector import SlurmCommandResult
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from tests.ambit.test_production_workload_release_coordinator import (
    NOW,
    manifest,
    ready,
)
from tests.ambit.test_slurm_snapshot_normalizer import (
    encode,
    meta,
    scontrol_job_payload,
    wrapped,
)


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def implementation() -> bytes:
    return canonical(
        {
            "schema_version": "test.slurm-implementation/v0.1",
            "identity": {"identifier": "slurm", "version": "0.1"},
            "components": [{"role": "reconciliation-runner", "sha256": "a" * 64}],
        }
    )


class Clock:
    def __init__(self) -> None:
        self.value = NOW + timedelta(microseconds=1)

    def __call__(self) -> datetime:
        value = self.value
        self.value += timedelta(microseconds=1)
        return value


class Runner:
    def __init__(self, node: str = "white-lion-node3") -> None:
        job = scontrol_job_payload()
        job["jobs"][0]["job_id"] = ready().subject.job_id  # type: ignore[index]
        job["jobs"][0]["nodes"] = node  # type: ignore[index]
        job["jobs"][0]["batch_host"] = node  # type: ignore[index]
        self.job = encode(job)
        self.step = encode(
            {
                "meta": meta("step"),
                "steps": [
                    {
                        "cluster": ready().subject.cluster_name,
                        "id": ready().subject.step_id,
                        "name": "ambit-production-gate-v01",
                        "state": ["RUNNING"],
                        "partition": "batch",
                        "nodes": node,
                        "number_tasks": 1,
                        "number_cpus": 1,
                        "srun": {"host": node, "pid": 1234},
                        "time": {"start": wrapped(1791108471)},
                    }
                ],
                "errors": [],
                "warnings": [],
            }
        )

    def __call__(self, argv: tuple[str, ...], timeout_seconds: int) -> SlurmCommandResult:
        assert timeout_seconds == 10
        return SlurmCommandResult(0, self.step if "step" in argv else self.job, b"")


def arrange(tmp_path: Path, *, node: str = "white-lion-node3") -> tuple[
    ProductionSlurmPreconditionVerifier, ProductionPreconditionVerificationContext
]:
    controls = tmp_path / "controls" / "slurm"
    controls.mkdir(parents=True)
    configuration = slurm_channel_configuration_v01()
    implementation_payload = implementation()
    controls.joinpath("configuration.json").write_bytes(configuration)
    controls.joinpath("implementation.json").write_bytes(implementation_payload)
    scontrol = tmp_path / "bin" / "scontrol"
    scontrol.parent.mkdir()
    scontrol.write_bytes(b"scontrol-test-binary\n")
    scontrol.chmod(0o700)
    compatibility = manifest()
    compatibility = replace(
        compatibility,
        channels=tuple(
            replace(
                item,
                configuration_sha256=hashlib.sha256(configuration).hexdigest(),
                implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
            )
            if item.channel is SensorChannel.SLURM
            else item
            for item in compatibility.channels
        ),
    )
    context = ProductionPreconditionVerificationContext(
        coordination_root=tmp_path,
        ready=ready(),
        subject_sha256=production_runtime_subject_sha256(ready().subject),
        compatibility_manifest=compatibility,
        compatibility_manifest_sha256=hashlib.sha256(
            encode_compatibility_manifest(compatibility)
        ).hexdigest(),
    )
    activation = ProductionSlurmPreconditionActivation(
        live_relative_path="live/slurm",
        configuration_relative_path="controls/slurm/configuration.json",
        implementation_manifest_relative_path="controls/slurm/implementation.json",
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        collector_host=node,
        timeout_seconds=10,
    )
    return (
        ProductionSlurmPreconditionVerifier(
            activation=activation,
            implementation_sha256="f" * 64,
            runner=Runner(node),
            clock=Clock(),
        ),
        context,
    )


def test_slurm_precondition_observes_exact_running_job_and_step(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path)

    receipt = verifier.verify(context)

    assert receipt.channel is SensorChannel.SLURM
    assert receipt.kind is ProductionChannelPreconditionKind.SCHEDULER_STEP_OBSERVED
    assert receipt.subject_sha256 == context.subject_sha256
    assert {item.relative_path for item in receipt.artifacts} >= {
        "live/slurm/live-job/stdout.json",
        "live/slurm/live-job/stderr.txt",
        "live/slurm/live-job/snapshot.json",
        "live/slurm/live-step/stdout.json",
        "live/slurm/live-step/stderr.txt",
        "live/slurm/live-step/snapshot.json",
        "live/slurm/live-job-normalized.json",
        "live/slurm/live-step-normalized.json",
        "live/slurm/active-observation.json",
    }
    assert any(item.size_bytes == 0 for item in receipt.artifacts)


def test_slurm_precondition_rejects_wrong_allocated_node(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path, node="white-lion-node2")

    with pytest.raises(ProductionSlurmPreconditionError, match="node"):
        verifier.verify(context)


def test_slurm_precondition_rejects_subject_outside_the_live_job_step_cgroup(
    tmp_path: Path,
) -> None:
    verifier, context = arrange(tmp_path)
    wrong_subject = replace(
        context.ready.subject,
        cgroup_path=(
            "/system.slice/slurmstepd.scope/job_99999/step_0/user/task_0"
        ),
    )
    wrong_ready = replace(context.ready, subject=wrong_subject)
    context = replace(
        context,
        ready=wrong_ready,
        subject_sha256=production_runtime_subject_sha256(wrong_subject),
    )

    with pytest.raises(ProductionSlurmPreconditionError, match="cgroup"):
        verifier.verify(context)


def test_slurm_precondition_rejects_scontrol_identity_substitution(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path)
    verifier.activation.scontrol_path.write_bytes(b"changed\n")

    with pytest.raises(ProductionSlurmPreconditionError, match="scontrol"):
        verifier.verify(context)


def test_slurm_precondition_rejects_symlinked_live_parent(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    tmp_path.joinpath("live").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ProductionSlurmPreconditionError, match="unsafe"):
        verifier.verify(context)
