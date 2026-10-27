from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_slurm_launch_linux import (
    ProductionDistributedSlurmLaunchLinuxError,
    observe_production_slurm_task_post_fork,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


NOW = datetime(2026, 10, 27, 18, 30, tzinfo=timezone.utc)
BOOT = "11111111-1111-4111-8111-111111111111"


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="slurm-post-fork-001", nonce="a" * 64,
        cluster_name="white-lion", job_id=14241,
        expected_nodes=("white-lion-node3",), release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _subject(cgroup_id: int) -> ProductionRuntimeSubject:
    return ProductionRuntimeSubject(
        run_id="slurm-post-fork-001", cluster_name="white-lion",
        job_id=14241, step_id="14241.0", node_name="white-lion-node3",
        boot_id=BOOT, pid=700, tgid=700, process_start_ticks=901,
        cgroup_path="/slurm/job_14241/step_0", cgroup_id=cgroup_id,
        executable_sha256="e" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT, tgid=700, process_start_ticks=901,
        ),
    )


def test_post_fork_observation_binds_network_and_task_to_one_subject(
    tmp_path: Path,
) -> None:
    cgroup_root = tmp_path / "cgroup"
    step = cgroup_root / "slurm/job_14241/step_0"
    step.mkdir(parents=True)
    calls = 0

    def observer(**_: object) -> ProductionRuntimeSubject:
        nonlocal calls
        calls += 1
        return _subject(step.stat().st_ino)

    registration, fork, subject = observe_production_slurm_task_post_fork(
        plan=_plan(), step_id="14241.0", node_name="white-lion-node3",
        scheduler_job_id=14241, local_task_id=0, task_pid=700,
        step_cgroup_path=step, observed_at_utc=NOW, effective_uid=0,
        observed_host_name="white-lion-node3", cgroup_root=cgroup_root,
        subject_observer=observer,
    )

    assert calls == 1
    assert subject == _subject(step.stat().st_ino)
    assert fork.process_lifetime_identity_sha256 == registration.subject_identity_sha256
    assert fork.step_cgroup_id == registration.step_cgroup_id


def test_post_fork_observation_rejects_non_root_boundary(tmp_path: Path) -> None:
    cgroup_root = tmp_path / "cgroup"
    step = cgroup_root / "slurm/job_14241/step_0"
    step.mkdir(parents=True)
    with pytest.raises(
        ProductionDistributedSlurmLaunchLinuxError,
        match="observation failed",
    ):
        observe_production_slurm_task_post_fork(
            plan=_plan(), step_id="14241.0", node_name="white-lion-node3",
            scheduler_job_id=14241, local_task_id=0, task_pid=700,
            step_cgroup_path=step, observed_at_utc=NOW, effective_uid=1000,
            observed_host_name="white-lion-node3", cgroup_root=cgroup_root,
            subject_observer=lambda **_: _subject(step.stat().st_ino),
        )
