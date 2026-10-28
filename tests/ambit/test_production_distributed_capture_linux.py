from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

import src.ambit.production_distributed_capture_linux as capture_linux
from src.ambit.production_distributed_capture_linux import (
    ProductionDistributedCaptureLinuxError,
    observe_production_node_capture_ready,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


def _plan(node: str) -> ProductionDistributedCapturePlan:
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
        run_id="distributed-lammps-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14230,
        expected_nodes=(node,),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel=channel, scope=scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc),
    )


def test_observes_root_owned_node_context_after_all_preconditions(tmp_path) -> None:
    node = "white-lion-node3"
    cgroup = tmp_path / "slurm" / "job_14230"
    cgroup.mkdir(parents=True)
    boot = tmp_path / "boot_id"
    boot.write_text("11111111-1111-4111-8111-111111111111\n", encoding="ascii")
    implementation = tmp_path / "activation.pyz"
    implementation.write_bytes(b"immutable activation")
    preconditions = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes(channel.value.encode("ascii"))
        preconditions.append((channel, path))

    result = observe_production_node_capture_ready(
        plan=_plan(node),
        node_name=node,
        scheduler_job_id=14230,
        job_cgroup_path=cgroup,
        activation_implementation=implementation,
        channel_preconditions=tuple(preconditions),
        ready_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        boot_id_path=boot,
        effective_uid=0,
        observed_host_name=node,
    )

    assert result.node_name == node
    assert result.job_cgroup_id == os.lstat(cgroup).st_ino
    assert tuple(channel for channel, _ in result.channel_precondition_sha256) == tuple(
        SensorChannel
    )


def test_accepts_bounded_procfs_boot_identity_with_zero_reported_size(
    tmp_path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    node = "white-lion-node3"
    cgroup = tmp_path / "slurm" / "job_14230"
    cgroup.mkdir(parents=True)
    boot = tmp_path / "boot_id"
    boot.write_text("11111111-1111-4111-8111-111111111111\n", encoding="ascii")
    implementation = tmp_path / "activation.pyz"
    implementation.write_bytes(b"immutable activation")
    preconditions = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes(channel.value.encode("ascii"))
        preconditions.append((channel, path))

    original_open = capture_linux.os.open
    original_fstat = capture_linux.os.fstat
    original_close = capture_linux.os.close
    boot_descriptors: set[int] = set()

    def open_file(path, flags, *args):
        descriptor = original_open(path, flags, *args)
        if path == boot:
            boot_descriptors.add(descriptor)
        return descriptor

    def file_status(descriptor):
        metadata = original_fstat(descriptor)
        if descriptor not in boot_descriptors:
            return metadata
        fields = list(metadata)
        fields[6] = 0
        return capture_linux.os.stat_result(fields)

    def close_file(descriptor):
        boot_descriptors.discard(descriptor)
        return original_close(descriptor)

    monkeypatch.setattr(capture_linux.os, "open", open_file)
    monkeypatch.setattr(capture_linux.os, "fstat", file_status)
    monkeypatch.setattr(capture_linux.os, "close", close_file)

    result = observe_production_node_capture_ready(
        plan=_plan(node),
        node_name=node,
        scheduler_job_id=14230,
        job_cgroup_path=cgroup,
        activation_implementation=implementation,
        channel_preconditions=tuple(preconditions),
        ready_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        boot_id_path=boot,
        effective_uid=0,
        observed_host_name=node,
    )

    assert result.boot_id == "11111111-1111-4111-8111-111111111111"


def test_refuses_non_root_wrong_host_or_incomplete_preconditions(tmp_path) -> None:
    node = "white-lion-node3"
    cgroup = tmp_path / "job_14230"
    cgroup.mkdir()
    boot = tmp_path / "boot_id"
    boot.write_text("11111111-1111-4111-8111-111111111111\n", encoding="ascii")
    implementation = tmp_path / "activation.pyz"
    implementation.write_bytes(b"implementation")
    precondition = tmp_path / "one.json"
    precondition.write_bytes(b"one")
    arguments = dict(
        plan=_plan(node),
        node_name=node,
        scheduler_job_id=14230,
        job_cgroup_path=cgroup,
        activation_implementation=implementation,
        channel_preconditions=((SensorChannel.PROCESS_LIFECYCLE, precondition),),
        ready_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        boot_id_path=boot,
        observed_host_name=node,
    )

    with pytest.raises(ProductionDistributedCaptureLinuxError, match="root-owned"):
        observe_production_node_capture_ready(**arguments, effective_uid=1000)
    with pytest.raises(ProductionDistributedCaptureLinuxError, match="host identity"):
        observe_production_node_capture_ready(
            **{**arguments, "observed_host_name": "white-lion-node2"},
            effective_uid=0,
        )
    with pytest.raises(ProductionDistributedCaptureLinuxError, match="preconditions"):
        observe_production_node_capture_ready(**arguments, effective_uid=0)


def test_refuses_cgroup_without_exact_job_marker(tmp_path) -> None:
    node = "white-lion-node3"
    cgroup = tmp_path / "job_99999"
    cgroup.mkdir()
    boot = tmp_path / "boot_id"
    boot.write_text("11111111-1111-4111-8111-111111111111\n", encoding="ascii")
    implementation = tmp_path / "activation.pyz"
    implementation.write_bytes(b"implementation")
    preconditions = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes(channel.value.encode("ascii"))
        preconditions.append((channel, path))

    with pytest.raises(ProductionDistributedCaptureLinuxError, match="job cgroup"):
        observe_production_node_capture_ready(
            plan=_plan(node),
            node_name=node,
            scheduler_job_id=14230,
            job_cgroup_path=cgroup,
            activation_implementation=implementation,
            channel_preconditions=tuple(preconditions),
            ready_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
            boot_id_path=boot,
            effective_uid=0,
            observed_host_name=node,
        )
