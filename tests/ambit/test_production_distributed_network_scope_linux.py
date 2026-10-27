from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_network_scope_linux import (
    ProductionDistributedNetworkScopeLinuxError,
    observe_production_network_step_registration,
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
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)


NOW = datetime(2026, 10, 27, 16, 30, tzinfo=timezone.utc)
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
        run_id="distributed-network-linux-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14232,
        expected_nodes=("white-lion-node3",),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _subject(cgroup_id: int, *, tgid: int = 500) -> ProductionRuntimeSubject:
    return ProductionRuntimeSubject(
        run_id="distributed-network-linux-001",
        cluster_name="white-lion",
        job_id=14232,
        step_id="14232.0",
        node_name="white-lion-node3",
        boot_id=BOOT,
        pid=500,
        tgid=tgid,
        process_start_ticks=900,
        cgroup_path="/slurm/job_14232/step_0",
        cgroup_id=cgroup_id,
        executable_sha256="e" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT,
            tgid=tgid,
            process_start_ticks=900,
        ),
    )


def test_observes_one_strong_subject_in_exact_step_cgroup(tmp_path: Path) -> None:
    cgroup_root = tmp_path / "cgroup"
    step = cgroup_root / "slurm/job_14232/step_0"
    step.mkdir(parents=True)
    subject = _subject(step.stat().st_ino)

    result = observe_production_network_step_registration(
        plan=_plan(),
        step_id="14232.0",
        node_name="white-lion-node3",
        scheduler_job_id=14232,
        step_cgroup_path=step,
        local_task_pids=(500,),
        registered_at_utc=NOW,
        effective_uid=0,
        observed_host_name="white-lion-node3",
        cgroup_root=cgroup_root,
        subject_observer=lambda **_: subject,
    )

    assert result.local_task_count == 1
    assert result.step_cgroup_id == step.stat().st_ino
    assert result.subject_identity_sha256 == production_runtime_subject_sha256(
        subject
    )


def test_rejects_multiple_local_tasks_before_subject_observation(tmp_path: Path) -> None:
    cgroup_root = tmp_path / "cgroup"
    step = cgroup_root / "slurm/job_14232/step_0"
    step.mkdir(parents=True)
    called = False

    def observer(**_: object) -> ProductionRuntimeSubject:
        nonlocal called
        called = True
        return _subject(step.stat().st_ino)

    with pytest.raises(
        ProductionDistributedNetworkScopeLinuxError,
        match="requires one local task",
    ):
        observe_production_network_step_registration(
            plan=_plan(),
            step_id="14232.0",
            node_name="white-lion-node3",
            scheduler_job_id=14232,
            step_cgroup_path=step,
            local_task_pids=(500, 501),
            registered_at_utc=NOW,
            effective_uid=0,
            observed_host_name="white-lion-node3",
            cgroup_root=cgroup_root,
            subject_observer=observer,
        )
    assert called is False


def test_rejects_thread_instead_of_single_process_leader(tmp_path: Path) -> None:
    cgroup_root = tmp_path / "cgroup"
    step = cgroup_root / "slurm/job_14232/step_0"
    step.mkdir(parents=True)

    with pytest.raises(
        ProductionDistributedNetworkScopeLinuxError,
        match="subject disagrees",
    ):
        observe_production_network_step_registration(
            plan=_plan(),
            step_id="14232.0",
            node_name="white-lion-node3",
            scheduler_job_id=14232,
            step_cgroup_path=step,
            local_task_pids=(500,),
            registered_at_utc=NOW,
            effective_uid=0,
            observed_host_name="white-lion-node3",
            cgroup_root=cgroup_root,
            subject_observer=lambda **_: _subject(step.stat().st_ino, tgid=499),
        )
