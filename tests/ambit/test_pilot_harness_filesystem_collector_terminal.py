from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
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
from src.ambit.pilot_harness_dual_collector_terminal import (
    PilotHarnessDualCollectorTerminalError,
    materialize_pilot_harness_dual_collector_terminal,
    verify_pilot_harness_dual_collector_terminal,
)
from src.ambit.pilot_harness_filesystem_collector_linux import (
    PilotFilesystemCollectorActiveCapture,
    PilotFilesystemCollectorHandle,
)
from src.ambit.pilot_harness_filesystem_collector_terminal import (
    PilotFilesystemCollectorTerminalError,
    collect_pilot_harness_filesystem_collector_terminal,
    materialize_pilot_harness_filesystem_collector_terminal,
    verify_pilot_harness_filesystem_collector_terminal,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemSensorHealth,
    FilesystemSensorStatus,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    encode_filesystem_sensor_record,
)
from tests.ambit.test_filesystem_sensor_abi import raw_record
from tests.ambit.test_filesystem_sensor_records import context


RUN = "pilot-filesystem-terminal-001"
NONCE = "a" * 64
JOB = 14150
NODE = "white-lion-node1"
NOW = datetime(2026, 10, 9, 18, tzinfo=timezone.utc)


class Process:
    pid = 123

    def poll(self):
        return 0


def deployment(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/opt/ambit") / role.value,
            "b" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    return PilotHarnessDeploymentPlan(
        RUN,
        NONCE,
        "white-lion",
        39_200_065,
        Path("/opt/ambit/batch.json"),
        "c" * 64,
        tmp_path / "coordination",
        root,
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def channel(plan: PilotHarnessDeploymentPlan) -> PilotFilesystemChannelPlan:
    root = plan.evidence_root / "filesystem-collector"
    return PilotFilesystemChannelPlan(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(plan),
        "qualified-filesystem-001",
        "d" * 64,
        Path("/opt/ambit/filesystem-collector"),
        "a" * 64,
        Path("/opt/ambit/filesystem.bpf.o"),
        "e" * 64,
        262_144,
        1_000,
        "target-and-descendants",
        root / "filesystem.raw",
        root / "collector-terminal.json",
        root / "filesystem.jsonl",
        root / "collector.stderr",
    )


def active(
    plan: PilotHarnessDeploymentPlan,
    filesystem: PilotFilesystemChannelPlan,
) -> PilotFilesystemCollectorActiveCapture:
    value = replace(
        context(),
        cluster_name="white-lion",
        node_name=NODE,
        collector_pid=123,
        sensor_binary_sha256="a" * 64,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        maximum_path_bytes=256,
        target_cgroup_id=99,
        target_cgroup_path=f"/sys/fs/cgroup/system.slice/slurmstepd.scope/job_{JOB}",
        started_at_utc=NOW,
        started_boot_ns=100,
    )
    started = FilesystemSensorHealth(
        value.sensor_instance_id,
        FilesystemSensorStatus.STARTED,
        100,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        None,
    )
    return PilotFilesystemCollectorActiveCapture(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(plan),
        pilot_filesystem_channel_plan_sha256(filesystem),
        JOB,
        NODE,
        123,
        999,
        ("/opt/ambit/filesystem-collector",),
        value,
        started,
        encode_filesystem_sensor_record(value),
        encode_filesystem_sensor_record(started),
    )


def finished(plan: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(plan),
        7,
        PilotHarnessPhase.WORKLOAD_FINISHED,
        NOW,
        NODE,
        context().boot_id,
        9001,
        8001,
        "1" * 64,
        job_id=JOB,
        step_id=f"{JOB}.0",
        verified_job_uid=39_200_065,
        collector_context_sha256="2" * 64,
        job_verification_sha256="3" * 64,
        step_verification_sha256="4" * 64,
        workload_completion_sha256="5" * 64,
    )


def prepare_runtime(
    filesystem: PilotFilesystemChannelPlan,
    capture: PilotFilesystemCollectorActiveCapture,
) -> None:
    root = filesystem.raw_path.parent
    root.mkdir(mode=0o700)
    active_payload = capture.context_record_bytes + capture.started_record_bytes
    active_manifest = {
        "active_context_sha256": hashlib.sha256(active_payload).hexdigest(),
        "active_context_size_bytes": len(active_payload),
        "channel_plan_sha256": capture.channel_plan_sha256,
        "context_record_sha256": hashlib.sha256(
            capture.context_record_bytes
        ).hexdigest(),
        "deployment_plan_sha256": capture.deployment_plan_sha256,
        "job_id": JOB,
        "nonce": NONCE,
        "run_id": RUN,
        "schema_version": "ambit.pilot-filesystem-collector-active/v0.1",
    }
    event = replace(
        raw_record(),
        entry_boot_ns=110,
        object_boot_ns=111,
        exit_boot_ns=112,
        cgroup_id=99,
    )
    terminal = {
        "abi_records_rejected": 0,
        "disposition": "clean",
        "events_written": 1,
        "kernel_operations_observed": 1,
        "objects_enriched": 1,
        "pending_misses": 0,
        "pending_update_failures": 0,
        "ring_events_submitted": 1,
        "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.filesystem-collector-terminal/v0.1",
        "syscall_entries_observed": 1,
        "syscall_exits_observed": 1,
        "userspace_events_received": 1,
        "userspace_write_failures": 0,
    }
    files = {
        root / "active-context.jsonl": active_payload,
        root / "active-context-manifest.json": (
            json.dumps(active_manifest, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode(),
        filesystem.raw_path: encode_filesystem_open_record(event),
        filesystem.terminal_path: (
            json.dumps(terminal, sort_keys=True, separators=(",", ":")) + "\n"
        ).encode(),
        filesystem.stderr_path: b"",
    }
    for path, payload in files.items():
        path.write_bytes(payload)
        path.chmod(0o600)


def test_filesystem_terminal_is_reconstructed_sealed_and_reverified(
    tmp_path: Path,
) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(plan)
    activated = active(plan, filesystem)
    prepare_runtime(filesystem, activated)
    handle = PilotFilesystemCollectorHandle(
        Process(), -1, ("/opt/ambit/filesystem-collector",),
        Path("/sys/fs/cgroup/job"), 99, activated.context_record.sensor_instance_id,
        NOW, 100, 10, 999,
    )

    capture = collect_pilot_harness_filesystem_collector_terminal(
        plan, filesystem, activated, finished(plan), handle
    )
    digest = materialize_pilot_harness_filesystem_collector_terminal(
        plan, filesystem, activated, finished(plan), capture
    )
    verified = verify_pilot_harness_filesystem_collector_terminal(
        plan, filesystem, activated, finished(plan)
    )

    assert verified.manifest_sha256 == digest
    assert verified.stream_bytes == capture.stream_bytes
    assert capture.records[-1].status is FilesystemSensorStatus.STOPPED
    assert all(
        path.stat().st_mode & 0o777 == 0o400
        for path in filesystem.raw_path.parent.iterdir()
    )


def test_filesystem_terminal_rejects_changed_active_prefix(tmp_path: Path) -> None:
    plan = deployment(tmp_path)
    filesystem = channel(plan)
    activated = active(plan, filesystem)
    prepare_runtime(filesystem, activated)
    prefix = filesystem.raw_path.parent / "active-context.jsonl"
    prefix.write_bytes(prefix.read_bytes() + b" ")
    prefix.chmod(0o600)
    handle = PilotFilesystemCollectorHandle(
        Process(), -1, ("/opt/ambit/filesystem-collector",),
        Path("/sys/fs/cgroup/job"), 99, activated.context_record.sensor_instance_id,
        NOW, 100, 10, 999,
    )

    with pytest.raises(PilotFilesystemCollectorTerminalError, match="active evidence"):
        collect_pilot_harness_filesystem_collector_terminal(
            plan, filesystem, activated, finished(plan), handle
        )


def test_dual_terminal_binding_covers_both_manifest_digests(tmp_path: Path) -> None:
    plan = deployment(tmp_path)

    digest = materialize_pilot_harness_dual_collector_terminal(
        plan, "6" * 64, "7" * 64
    )
    verified = verify_pilot_harness_dual_collector_terminal(plan, digest)

    assert verified.process_terminal_sha256 == "6" * 64
    assert verified.filesystem_terminal_sha256 == "7" * 64
    binding = plan.evidence_root / "collector-terminal-set.json"
    binding.chmod(0o600)
    binding.write_bytes(binding.read_bytes().replace(b'"6', b'"8', 1))
    binding.chmod(0o400)
    with pytest.raises(PilotHarnessDualCollectorTerminalError):
        verify_pilot_harness_dual_collector_terminal(plan, digest)
