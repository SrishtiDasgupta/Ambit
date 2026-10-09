from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlan,
    pilot_filesystem_channel_plan_sha256,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_filesystem_collector_linux import (
    DefaultPilotFilesystemCollectorOperations,
    PilotFilesystemCollectorActiveCapture,
    PilotHarnessFilesystemCollectorError,
    build_pilot_filesystem_collector_command,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
    FilesystemSensorStatus,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    encode_filesystem_sensor_record,
)


RUN_ID = "pilot-filesystem-active-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NOW = datetime(2026, 10, 9, 18, tzinfo=timezone.utc)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deployment(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    coordination = tmp_path / "coordination"
    coordination.mkdir(mode=0o700)
    return PilotHarnessDeploymentPlan(
        run_id=RUN_ID,
        nonce=NONCE,
        cluster_name="white-lion",
        expected_submitter_uid=39_200_065,
        batch_plan_path=tmp_path / "batch-plan.json",
        batch_plan_sha256="b" * 64,
        coordination_root=coordination,
        evidence_root=evidence,
        eligible_nodes=("white-lion-node3",),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role=role,
                path=tmp_path / role.value,
                sha256="c" * 64,
                mode=0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
            )
            for role in PilotHarnessArtifactRole
        ),
        poll_interval_milliseconds=100,
        job_ready_timeout_seconds=120,
        workflow_timeout_seconds=600,
    )


def ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        run_id=RUN_ID,
        nonce=NONCE,
        record_type=BarrierRecordType.JOB_READY,
        created_at_utc=NOW,
        writer=BarrierWriterIdentity(
            BarrierWriterRole.BATCH_GATE,
            "white-lion-node3",
            BOOT,
            1200,
            3400,
        ),
        subject=BarrierSubjectIdentity(
            "white-lion",
            14140,
            None,
            "white-lion-node3",
            BOOT,
            1200,
            3400,
            "/system.slice/slurmstepd.scope/job_14140/step_batch/user/task_0",
            22000,
        ),
    )


def channel(tmp_path: Path, value: PilotHarnessDeploymentPlan) -> PilotFilesystemChannelPlan:
    staging = tmp_path / "staging"
    staging.mkdir()
    collector = staging / "ambit-filesystem-collector-v01"
    bpf = staging / "filesystem_open_v01.bpf.o"
    collector.write_bytes(b"collector\n")
    bpf.write_bytes(b"bpf\n")
    root = value.evidence_root / "filesystem-collector"
    return PilotFilesystemChannelPlan(
        run_id=RUN_ID,
        nonce=NONCE,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(value),
        qualification_run_id="filesystem-sensor-qualification-20261009-004",
        qualification_package_sha256="d" * 64,
        collector_path=collector,
        collector_sha256=_sha(collector),
        bpf_object_path=bpf,
        bpf_object_sha256=_sha(bpf),
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        scope_match="target-and-descendants",
        raw_path=root / "filesystem.raw",
        terminal_path=root / "collector-terminal.json",
        jsonl_path=root / "filesystem.jsonl",
        stderr_path=root / "collector.stderr",
    )


def context(value: PilotFilesystemChannelPlan) -> FilesystemSensorContext:
    return FilesystemSensorContext(
        sensor_instance_id="filesystem-sensor:11111111-2222-3333-4444-555555555555",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        collector_pid=5000,
        collector_euid=0,
        boot_id=BOOT,
        sensor_name="ambit-filesystem-collector",
        sensor_version="0.1",
        sensor_binary_sha256=value.collector_sha256,
        kernel_release="5.15.0-194-generic",
        btf_sha256="e" * 64,
        capture_contract="ambit.filesystem-capture/v0.1",
        scope_type=FilesystemSensorScopeType.CGROUP_V2,
        scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        maximum_path_bytes=256,
        target_cgroup_id=23000,
        target_cgroup_path="/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14140",
        started_at_utc=NOW,
        started_boot_ns=100,
    )


def started(sensor_id: str) -> FilesystemSensorHealth:
    return FilesystemSensorHealth(
        sensor_instance_id=sensor_id,
        status=FilesystemSensorStatus.STARTED,
        boot_ns=100,
        syscall_entries_observed=0,
        objects_enriched=0,
        syscall_exits_observed=0,
        kernel_operations_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        pending_misses=0,
        pending_update_failures=0,
        error_code=None,
    )


def test_command_targets_the_complete_verified_job_and_admitted_bytes(
    tmp_path: Path,
) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(tmp_path, plan)

    command = build_pilot_filesystem_collector_command(
        plan,
        filesystem,
        ready(),
        target_cgroup_id=23000,
        ready_fd=9,
    )

    assert command == (
        str(filesystem.collector_path),
        str(filesystem.bpf_object_path),
        "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14140",
        "23000",
        "target-and-descendants",
        "262144",
        "1000",
        str(filesystem.raw_path),
        str(filesystem.terminal_path),
        "9",
    )


def test_runtime_byte_drift_is_rejected_before_command_construction(
    tmp_path: Path,
) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(tmp_path, plan)
    filesystem.collector_path.write_bytes(b"changed\n")

    with pytest.raises(PilotHarnessFilesystemCollectorError, match="disagree"):
        build_pilot_filesystem_collector_command(
            plan, filesystem, ready(), target_cgroup_id=23000, ready_fd=9
        )


def test_active_context_is_private_write_once_and_digest_bound(
    tmp_path: Path,
) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(tmp_path, plan)
    filesystem.raw_path.parent.mkdir(mode=0o700)
    observed = context(filesystem)
    health = started(observed.sensor_instance_id)
    capture = PilotFilesystemCollectorActiveCapture(
        run_id=RUN_ID,
        nonce=NONCE,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(plan),
        channel_plan_sha256=pilot_filesystem_channel_plan_sha256(filesystem),
        job_id=14140,
        node_name="white-lion-node3",
        collector_pid=5000,
        collector_start_ticks=7000,
        command_argv=(
            str(filesystem.collector_path),
            str(filesystem.bpf_object_path),
            "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14140",
            "23000",
            "target-and-descendants",
            "262144",
            "1000",
            str(filesystem.raw_path),
            str(filesystem.terminal_path),
            "9",
        ),
        context_record=observed,
        started_record=health,
        context_record_bytes=encode_filesystem_sensor_record(observed),
        started_record_bytes=encode_filesystem_sensor_record(health),
    )
    operations = DefaultPilotFilesystemCollectorOperations()

    digest = operations.seal(plan, filesystem, ready(), capture)

    active = filesystem.raw_path.parent / "active-context.jsonl"
    manifest = filesystem.raw_path.parent / "active-context-manifest.json"
    assert digest == hashlib.sha256(capture.context_record_bytes).hexdigest()
    assert active.read_bytes() == (
        capture.context_record_bytes + capture.started_record_bytes
    )
    assert active.stat().st_mode & 0o777 == 0o600
    assert manifest.stat().st_mode & 0o777 == 0o600
    with pytest.raises(PilotHarnessFilesystemCollectorError, match="cannot seal"):
        operations.seal(plan, filesystem, ready(), capture)


def test_active_context_rejects_a_different_job_scope(tmp_path: Path) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(tmp_path, plan)
    filesystem.raw_path.parent.mkdir(mode=0o700)
    observed = replace(
        context(filesystem),
        target_cgroup_path="/sys/fs/cgroup/system.slice/slurmstepd.scope/job_99999",
    )
    health = started(observed.sensor_instance_id)
    capture = PilotFilesystemCollectorActiveCapture(
        run_id=RUN_ID,
        nonce=NONCE,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(plan),
        channel_plan_sha256=pilot_filesystem_channel_plan_sha256(filesystem),
        job_id=14140,
        node_name="white-lion-node3",
        collector_pid=5000,
        collector_start_ticks=7000,
        command_argv=(
            str(filesystem.collector_path),
            str(filesystem.bpf_object_path),
            "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14140",
            "23000",
            "target-and-descendants",
            "262144",
            "1000",
            str(filesystem.raw_path),
            str(filesystem.terminal_path),
            "9",
        ),
        context_record=observed,
        started_record=health,
        context_record_bytes=encode_filesystem_sensor_record(observed),
        started_record_bytes=encode_filesystem_sensor_record(health),
    )

    with pytest.raises(PilotHarnessFilesystemCollectorError, match="not bound"):
        DefaultPilotFilesystemCollectorOperations().seal(
            plan, filesystem, ready(), capture
        )
