from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pytest

from src.ambit.device_accelerator_applicability import (
    DeviceAcceleratorApplicabilityError,
    build_device_accelerator_channel_outcome,
    device_accelerator_channel_plan,
    derive_device_accelerator_snapshot,
)
from src.ambit.schemas.device_accelerator import (
    DeviceAcceleratorApplicability,
    VisibleAcceleratorDevice,
    VisibleAcceleratorInterface,
)
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorTerminalDisposition,
)
from src.ambit.storage.json_device_accelerator import (
    DeviceAcceleratorDecodeError,
    decode_device_accelerator_snapshot,
    encode_device_accelerator_snapshot,
)


NOW = datetime(2026, 10, 14, 12, tzinfo=timezone.utc)
RAW_SHA = "a" * 64


def source(
    *,
    gpu: bool = False,
    batch_host: str = "white-lion-node3",
    nodes: str = "white-lion-node3",
) -> bytes:
    value = {
        "meta": {
            "plugin": {"data_parser": "data_parser/v0.0.43"},
            "slurm": {"release": "25.05.3", "cluster": "white-lion"},
        },
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": 15001,
                "job_state": ["RUNNING"],
                "batch_host": batch_host,
                "nodes": nodes,
                "tres_alloc_str": "cpu=1,mem=1024M"
                + (",gres/gpu=1" if gpu else ""),
                "tres_per_node": "gres/gpu:a100=1" if gpu else "",
                "gres_detail": ["gpu:a100:IDX:0"] if gpu else [],
            }
        ],
        "errors": [],
        "warnings": [],
    }
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def derive(*, gpu: bool = False, visible=()):
    raw = source(gpu=gpu)
    return derive_device_accelerator_snapshot(
        raw_slurm_job=raw,
        run_id="run-001",
        expected_cluster_name="white-lion",
        expected_node_name="white-lion-node3",
        expected_job_id=15001,
        target_cgroup_id=90210,
        target_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
        visible_devices=visible,
        captured_at_utc=NOW,
        captured_monotonic_ns=123,
    )


def device() -> VisibleAcceleratorDevice:
    return VisibleAcceleratorDevice(
        interface=VisibleAcceleratorInterface.NVIDIA_CHARACTER,
        major=195,
        minor=0,
    )


def test_cpu_allocation_and_empty_visibility_are_explicitly_not_applicable() -> None:
    snapshot = derive()
    outcome = build_device_accelerator_channel_outcome(snapshot)
    plan = device_accelerator_channel_plan("b" * 64)

    assert snapshot.applicability is DeviceAcceleratorApplicability.NOT_APPLICABLE
    assert snapshot.scheduler_gpu_allocations == ()
    assert snapshot.visible_devices == ()
    assert outcome.disposition is SensorTerminalDisposition.NOT_APPLICABLE
    assert outcome.reason_code == "no-allocated-or-visible-accelerator"
    assert plan.channel is SensorChannel.DEVICE_ACCELERATOR
    assert plan.applicability is SensorApplicability.RESOURCE_CONDITIONAL


def test_allocated_and_visible_accelerator_requires_the_channel() -> None:
    snapshot = derive(gpu=True, visible=(device(),))
    outcome = build_device_accelerator_channel_outcome(snapshot)

    assert snapshot.applicability is DeviceAcceleratorApplicability.REQUIRED
    assert snapshot.scheduler_gpu_allocations
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert outcome.observed_records == 1


def test_multi_node_allocation_accepts_each_scheduler_selected_member() -> None:
    raw = source(
        batch_host="white-lion-node1",
        nodes="white-lion-node[1-4]",
    )

    snapshot = derive_device_accelerator_snapshot(
        raw_slurm_job=raw,
        run_id="run-001",
        expected_cluster_name="white-lion",
        expected_node_name="white-lion-node3",
        expected_job_id=15001,
        target_cgroup_id=90210,
        target_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_15001/step_0/user/task_4"
        ),
        boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
        visible_devices=(),
        captured_at_utc=NOW,
        captured_monotonic_ns=123,
    )

    assert snapshot.node_name == "white-lion-node3"
    assert snapshot.applicability is DeviceAcceleratorApplicability.NOT_APPLICABLE


def test_multi_node_allocation_rejects_a_node_outside_the_hostlist() -> None:
    raw = source(
        batch_host="white-lion-node1",
        nodes="white-lion-node[1-4]",
    )

    with pytest.raises(DeviceAcceleratorApplicabilityError):
        derive_device_accelerator_snapshot(
            raw_slurm_job=raw,
            run_id="run-001",
            expected_cluster_name="white-lion",
            expected_node_name="white-lion-node5",
            expected_job_id=15001,
            target_cgroup_id=90210,
            target_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_15001/step_0/user/task_0"
            ),
            boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
            visible_devices=(),
            captured_at_utc=NOW,
            captured_monotonic_ns=123,
        )


@pytest.mark.parametrize(
    ("batch_host", "nodes"),
    [
        ("white-lion-node1", "white-lion-node[4-1]"),
        (
            "white-lion-node1",
            "white-lion-node[1-2],white-lion-node2",
        ),
        ("white-lion-node1", "white-lion-node[1-2"),
        ("white-lion-node4", "white-lion-node[1-2]"),
    ],
)
def test_multi_node_allocation_rejects_an_unsafe_hostlist(
    batch_host: str, nodes: str
) -> None:
    raw = source(batch_host=batch_host, nodes=nodes)

    with pytest.raises(DeviceAcceleratorApplicabilityError):
        derive_device_accelerator_snapshot(
            raw_slurm_job=raw,
            run_id="run-001",
            expected_cluster_name="white-lion",
            expected_node_name="white-lion-node1",
            expected_job_id=15001,
            target_cgroup_id=90210,
            target_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_15001/step_0/user/task_0"
            ),
            boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
            visible_devices=(),
            captured_at_utc=NOW,
            captured_monotonic_ns=123,
        )


@pytest.mark.parametrize(
    ("gpu", "visible", "reason"),
    [
        (True, (), "allocated-accelerator-not-visible"),
        (False, (device(),), "unallocated-accelerator-visible"),
    ],
)
def test_scheduler_and_visibility_disagreement_fails_closed(
    gpu: bool, visible: tuple[VisibleAcceleratorDevice, ...], reason: str
) -> None:
    snapshot = derive(gpu=gpu, visible=visible)
    outcome = build_device_accelerator_channel_outcome(snapshot)

    assert snapshot.applicability is DeviceAcceleratorApplicability.INCONSISTENT
    assert snapshot.reason_code == reason
    assert outcome.disposition is SensorTerminalDisposition.FAILED
    assert outcome.reason_code == reason


def test_raw_scheduler_source_must_be_exact_running_job_truth() -> None:
    for mutate in (
        lambda value: value["jobs"].append(dict(value["jobs"][0])),
        lambda value: value["jobs"][0].update({"job_state": ["PENDING"]}),
        lambda value: value["jobs"][0].pop("gres_detail"),
        lambda value: value.update({"errors": [{"description": "failed"}]}),
    ):
        value = json.loads(source())
        mutate(value)
        raw = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with pytest.raises(DeviceAcceleratorApplicabilityError):
            derive_device_accelerator_snapshot(
                raw_slurm_job=raw,
                run_id="run-001",
                expected_cluster_name="white-lion",
                expected_node_name="white-lion-node3",
                expected_job_id=15001,
                target_cgroup_id=90210,
                target_cgroup_path=(
                    "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
                ),
                boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
                visible_devices=(),
                captured_at_utc=NOW,
                captured_monotonic_ns=123,
            )


def test_snapshot_codec_is_canonical_and_rejects_added_fields() -> None:
    snapshot = derive()
    payload = encode_device_accelerator_snapshot(snapshot)
    assert decode_device_accelerator_snapshot(payload) == snapshot
    assert snapshot.slurm_job_sha256 == hashlib.sha256(source()).hexdigest()

    value = json.loads(payload)
    value["controller_claim"] = "no-gpu"
    tampered = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(DeviceAcceleratorDecodeError):
        decode_device_accelerator_snapshot(tampered)


def test_snapshot_rejects_cgroup_from_a_different_slurm_job() -> None:
    with pytest.raises(DeviceAcceleratorApplicabilityError):
        derive_device_accelerator_snapshot(
            raw_slurm_job=source(),
            run_id="run-001",
            expected_cluster_name="white-lion",
            expected_node_name="white-lion-node3",
            expected_job_id=15001,
            target_cgroup_id=90210,
            target_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_99999/step_batch/user/task_0"
            ),
            boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a",
            visible_devices=(),
            captured_at_utc=NOW,
            captured_monotonic_ns=123,
        )
