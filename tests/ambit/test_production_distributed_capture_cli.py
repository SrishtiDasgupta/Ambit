from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from src.ambit.production_distributed_capture_cli import main
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureReady,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    decode_production_distributed_capture_plan,
    encode_production_distributed_capture_plan,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)


def test_cli_materializes_exact_allocation_plan(tmp_path, capsys) -> None:
    destination = tmp_path / "distributed-plan.json"
    scopes = (
        "process-lifecycle=target-and-descendants",
        "filesystem=target-and-descendants",
        "network-service=exact-cgroup",
        "credential-context=node-snapshot",
        "slurm=allocation",
        "apptainer=invocation",
        "device-accelerator=resource-conditional",
    )
    arguments = [
        "plan", str(destination),
        "--run-id", "distributed-lammps-001",
        "--nonce", "a" * 64,
        "--cluster-name", "white-lion",
        "--job-id", "14230",
        "--expected-node", "white-lion-node3",
        "--release-sha256", "b" * 64,
        "--compatibility-manifest-sha256", "c" * 64,
        "--sensor-bundle-plan-sha256", "d" * 64,
        "--created-at-utc", "2026-10-28T10:00:00Z",
    ]
    for scope in scopes:
        arguments.extend(("--channel-scope", scope))

    assert main(arguments) == 0
    plan = decode_production_distributed_capture_plan(
        destination.read_bytes()
    )
    assert plan.job_id == 14230
    assert plan.expected_nodes == ("white-lion-node3",)
    assert tuple(item.channel for item in plan.channel_scopes) == tuple(
        SensorChannel
    )
    report = json.loads(capsys.readouterr().out)
    assert report["plan_sha256"] == hashlib.sha256(
        destination.read_bytes()
    ).hexdigest()


def test_cli_plan_refuses_incomplete_channel_scope_set(
    tmp_path, capsys,
) -> None:
    assert main([
        "plan", str(tmp_path / "plan.json"),
        "--run-id", "distributed-lammps-001",
        "--nonce", "a" * 64,
        "--cluster-name", "white-lion",
        "--job-id", "14230",
        "--expected-node", "white-lion-node3",
        "--release-sha256", "b" * 64,
        "--compatibility-manifest-sha256", "c" * 64,
        "--sensor-bundle-plan-sha256", "d" * 64,
        "--channel-scope", "process-lifecycle=target-and-descendants",
        "--created-at-utc", "2026-10-28T10:00:00Z",
    ]) == 65
    assert "channel scopes must contain every channel" in capsys.readouterr().err


def test_cli_assesses_and_authorizes_complete_allocation(tmp_path, capsys) -> None:
    now = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    plan = ProductionDistributedCapturePlan(
        run_id="distributed-lammps-001", nonce="a" * 64,
        cluster_name="white-lion", job_id=14230,
        expected_nodes=("white-lion-node3",), release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel=channel, scope=scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=now,
    )
    plan_path = tmp_path / "plan.json"
    write_production_distributed_capture_plan(plan_path, plan)
    ready = ProductionNodeCaptureReady(
        run_id=plan.run_id, nonce=plan.nonce, cluster_name=plan.cluster_name,
        job_id=plan.job_id, node_name="white-lion-node3",
        boot_id="11111111-1111-4111-8111-111111111111",
        job_cgroup_path="/sys/fs/cgroup/slurm/job_14230", job_cgroup_id=42,
        activation_implementation_sha256="e" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 1) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=now,
    )
    ready_path = tmp_path / "ready.json"
    write_production_distributed_capture_record(ready_path, ready)
    assessment = tmp_path / "assessment.json"
    authorization = tmp_path / "authorization.json"

    assert main(
        [
            "assess", str(plan_path), str(assessment),
            "--plan-sha256", hashlib.sha256(
                encode_production_distributed_capture_plan(plan)
            ).hexdigest(),
            "--registration", str(ready_path),
            "--authorization", str(authorization),
            "--assessed-at-utc", "2026-10-27T12:01:00Z",
        ]
    ) == 0
    assert assessment.is_file()
    assert authorization.is_file()
    assert '"authorized":true' in capsys.readouterr().out


def test_cli_retains_missing_node_without_authorization(tmp_path, capsys) -> None:
    # Reuse the first invocation's fixture shape with no registrations.
    now = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)
    scopes = tuple(
        ProductionDistributedChannelScope(
            channel=channel,
            scope=(
                ProductionChannelCaptureScope.EXACT_CGROUP
                if channel is SensorChannel.NETWORK_SERVICE
                else ProductionChannelCaptureScope.NODE_SNAPSHOT
            ),
        )
        for channel in SensorChannel
    )
    plan = ProductionDistributedCapturePlan(
        run_id="distributed-lammps-002", nonce="a" * 64,
        cluster_name="white-lion", job_id=14231,
        expected_nodes=("white-lion-node3",), release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64, channel_scopes=scopes,
        created_at_utc=now,
    )
    plan_path = tmp_path / "plan.json"
    write_production_distributed_capture_plan(plan_path, plan)
    assessment = tmp_path / "assessment.json"
    authorization = tmp_path / "authorization.json"
    assert main(
        [
            "assess", str(plan_path), str(assessment),
            "--plan-sha256", hashlib.sha256(plan_path.read_bytes()).hexdigest(),
            "--authorization", str(authorization),
            "--assessed-at-utc", "2026-10-27T12:01:00Z",
        ]
    ) == 0
    assert assessment.is_file()
    assert not authorization.exists()
    assert '"authorized":false' in capsys.readouterr().out
