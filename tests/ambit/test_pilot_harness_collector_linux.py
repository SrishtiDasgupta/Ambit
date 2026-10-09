from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.pilot_harness_collector_activation import (
    PilotHarnessCollectorActivationError,
    PilotHarnessCollectorConfiguration,
    pilot_harness_cgroup_filesystem_path,
    pilot_harness_job_cgroup_name,
)
from src.ambit.pilot_harness_collector_linux import (
    DefaultPilotHarnessCollectorActivationOperations,
    PilotHarnessCollectorLinuxError,
    build_pilot_harness_collector_command,
    read_pilot_harness_active_prefix,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_job_release import (
    PilotHarnessJobReleaseError,
    build_pilot_harness_job_release,
    build_pilot_harness_dual_sensor_job_release,
    publish_pilot_harness_job_release_as_uid,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.schemas.process_sensor_records import (
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record


RUN_ID = "pilot-linux-collector-001"
NONCE = "a" * 64
NODE = "white-lion-node3"
BOOT = "11111111-2222-3333-4444-555555555555"
JOB_ID = 14132
UID = 39_200_065
CGROUP = "/system.slice/slurmstepd.scope/job_14132/step_batch/user/task_0"
CGROUP_FILESYSTEM = f"/sys/fs/cgroup{CGROUP}"
CGROUP_ID = 23_001
JOB_CGROUP = "/system.slice/slurmstepd.scope/job_14132"
JOB_CGROUP_FILESYSTEM = f"/sys/fs/cgroup{JOB_CGROUP}"
JOB_CGROUP_ID = 22_900
COLLECTOR = Path("/opt/ambit/collector")
BPF = Path("/opt/ambit/process.bpf.o")


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            COLLECTOR
            if role is PilotHarnessArtifactRole.COLLECTOR
            else BPF
            if role is PilotHarnessArtifactRole.BPF_OBJECT
            else Path("/opt/ambit") / role.value,
            "c" * 64 if role is PilotHarnessArtifactRole.COLLECTOR else "b" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        RUN_ID,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch.json"),
        "d" * 64,
        tmp_path / "coordination",
        tmp_path / "evidence",
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.JOB_READY,
        datetime(2026, 10, 5, 19, tzinfo=timezone.utc),
        BarrierWriterIdentity(BarrierWriterRole.BATCH_GATE, NODE, BOOT, 7001, 8001),
        BarrierSubjectIdentity(
            "white-lion", JOB_ID, None, NODE, BOOT, 7001, 8001, CGROUP, CGROUP_ID
        ),
    )


def configuration(tmp_path: Path) -> PilotHarnessCollectorConfiguration:
    return PilotHarnessCollectorConfiguration(
        collector_cpu=1,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        readiness_timeout_seconds=10,
        stop_timeout_seconds=10,
        process_stream_path=tmp_path / "evidence/collector/process.jsonl",
        collector_stderr_path=tmp_path / "evidence/collector/collector.stderr",
    )


def context() -> ProcessSensorContext:
    return ProcessSensorContext(
        "process-sensor:11111111-2222-3333-4444-555555555555",
        "white-lion",
        NODE,
        9001,
        0,
        BOOT,
        "ambit-process-lifecycle-sensor",
        "0.1",
        "c" * 64,
        "5.15.0-194-generic",
        "f" * 64,
        ProcessSensorScopeType.CGROUP_V2,
        ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        262_144,
        100_000,
        JOB_CGROUP_ID,
        JOB_CGROUP_FILESYSTEM,
        datetime(2026, 10, 5, 19, tzinfo=timezone.utc),
        100,
    )


def started() -> ProcessSensorHealth:
    return ProcessSensorHealth(
        context().sensor_instance_id,
        ProcessSensorStatus.STARTED,
        101,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        None,
    )


def test_collector_command_is_exact_shell_free_and_targets_complete_job_scope(
    tmp_path: Path,
) -> None:
    command = build_pilot_harness_collector_command(
        plan(tmp_path), ready(), configuration(tmp_path), ready_fd=7
    )

    assert command == (
        str(COLLECTOR),
        "--bpf-object", str(BPF),
        "--cluster", "white-lion",
        "--target-cgroup", JOB_CGROUP_FILESYSTEM,
        "--scope", "descendants",
        "--ring-capacity-bytes", "262144",
        "--drain-interval-us", "100000",
        "--ready-fd", "7",
        "--output-directory", str(tmp_path / "evidence/collector"),
        "--partial-name", "process.partial",
        "--final-name", "process.jsonl",
    )
    assert all("sh -c" not in value for value in command)


def test_proc_cgroup_name_maps_to_the_cgroup2_filesystem_without_ambiguity() -> None:
    assert pilot_harness_cgroup_filesystem_path(CGROUP) == CGROUP_FILESYSTEM
    for invalid in (
        "",
        "/",
        "relative/path",
        "/system.slice/../escape",
        "/system.slice/./job",
        "/system.slice/job/",
    ):
        with pytest.raises(PilotHarnessCollectorActivationError):
            pilot_harness_cgroup_filesystem_path(invalid)


def test_batch_gate_cgroup_derives_only_the_verified_slurm_job_scope() -> None:
    assert pilot_harness_job_cgroup_name(CGROUP, JOB_ID) == JOB_CGROUP

    for invalid, job_id in (
        (CGROUP, JOB_ID + 1),
        (JOB_CGROUP, JOB_ID),
        (f"{JOB_CGROUP}/step_0/user/task_0", JOB_ID),
        (f"{JOB_CGROUP}/step_batch/user/task_1", JOB_ID),
        (f"{JOB_CGROUP}/step_batch/user/task_0/child", JOB_ID),
        (f"/job_{JOB_ID}{CGROUP}", JOB_ID),
    ):
        with pytest.raises(PilotHarnessCollectorActivationError):
            pilot_harness_job_cgroup_name(invalid, job_id)


def test_active_prefix_requires_two_exact_durable_records(tmp_path: Path) -> None:
    directory = tmp_path / "evidence/collector"
    directory.mkdir(parents=True, mode=0o700)
    partial = directory / "process.partial"
    payload = encode_process_sensor_record(context()) + encode_process_sensor_record(started())
    partial.write_bytes(payload)
    partial.chmod(0o600)

    observed = read_pilot_harness_active_prefix(partial, expected_owner_uid=os.geteuid())

    assert observed == (
        context(),
        started(),
        encode_process_sensor_record(context()),
        encode_process_sensor_record(started()),
    )
    partial.chmod(0o644)
    with pytest.raises(PilotHarnessCollectorLinuxError):
        read_pilot_harness_active_prefix(partial, expected_owner_uid=os.geteuid())


def active_transition() -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN_ID,
        NONCE,
        "d" * 64,
        3,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        datetime(2026, 10, 5, 19, tzinfo=timezone.utc),
        NODE,
        BOOT,
        6001,
        6002,
        "e" * 64,
        job_id=JOB_ID,
        verified_job_uid=UID,
        collector_context_sha256="9" * 64,
        job_verification_sha256="8" * 64,
    )


def test_release_record_binds_harness_job_sensor_and_context(tmp_path: Path) -> None:
    record = build_pilot_harness_job_release(
        plan(tmp_path),
        ready(),
        active_transition(),
        sensor_instance_id=context().sensor_instance_id,
        durable_context_sha256="9" * 64,
        created_at_utc=datetime(2026, 10, 5, 19, 1, tzinfo=timezone.utc),
    )

    assert record.record_type is BarrierRecordType.JOB_RELEASE
    assert record.writer.role is BarrierWriterRole.ADMIN_HARNESS
    assert record.writer.pid == 6001
    assert record.subject == ready().subject
    assert record.collector_binding.sensor_instance_id == context().sensor_instance_id
    assert record.collector_binding.durable_context_sha256 == "9" * 64


def test_v02_release_binds_process_and_filesystem_before_job_release(
    tmp_path: Path,
) -> None:
    record = build_pilot_harness_dual_sensor_job_release(
        plan(tmp_path),
        ready(),
        active_transition(),
        process_sensor_instance_id=context().sensor_instance_id,
        process_context_sha256="9" * 64,
        filesystem_sensor_instance_id=(
            "filesystem-sensor:11111111-2222-3333-4444-555555555555"
        ),
        filesystem_context_sha256="a" * 64,
        created_at_utc=datetime(2026, 10, 5, 19, tzinfo=timezone.utc),
    )

    assert record.schema_version == "ambit.pilot-barrier/v0.2"
    assert tuple(item.channel for item in record.sensor_bindings) == (
        "filesystem",
        "process-lifecycle",
    )
    assert record.sensor_bindings[1].durable_context_sha256 == "9" * 64
    assert record.sensor_bindings[0].durable_context_sha256 == "a" * 64


@dataclass
class FakeUidSystem:
    euid: int = 0
    changes: list[int] = field(default_factory=list)

    def geteuid(self) -> int:
        return self.euid

    def seteuid(self, value: int) -> None:
        self.euid = value
        self.changes.append(value)

    def lstat(self, path: Path):
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=UID)


def test_release_publication_adopts_only_verified_uid_and_restores_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    record = build_pilot_harness_job_release(
        plan(tmp_path), ready(), active_transition(),
        sensor_instance_id=context().sensor_instance_id,
        durable_context_sha256="9" * 64,
        created_at_utc=datetime(2026, 10, 5, 19, 1, tzinfo=timezone.utc),
    )
    system = FakeUidSystem()
    calls: list[tuple[Path, PilotBarrierRecord, int]] = []

    def publish(path: Path, value: PilotBarrierRecord) -> Path:
        calls.append((path, value, system.euid))
        return path / "job-release.json"

    result = publish_pilot_harness_job_release_as_uid(
        root, record, UID, system=system, publisher=publish
    )

    assert result == root / "job-release.json"
    assert calls == [(root, record, UID)]
    assert system.changes == [UID, 0]
    assert system.euid == 0


def test_release_publication_restores_root_after_failure(tmp_path: Path) -> None:
    system = FakeUidSystem()

    def fail(path, value):
        raise OSError("injected")

    with pytest.raises(PilotHarnessJobReleaseError):
        publish_pilot_harness_job_release_as_uid(
            tmp_path,
            build_pilot_harness_job_release(
                plan(tmp_path), ready(), active_transition(),
                sensor_instance_id=context().sensor_instance_id,
                durable_context_sha256="9" * 64,
                created_at_utc=datetime(2026, 10, 5, 19, 1, tzinfo=timezone.utc),
            ),
            UID,
            system=system,
            publisher=fail,
        )

    assert system.euid == 0
    assert system.changes == [UID, 0]


@dataclass
class FakeProcess:
    pid: int = 9001
    returncode: int | None = None
    signals: list[int] = field(default_factory=list)

    def poll(self):
        return self.returncode

    def send_signal(self, value):
        self.signals.append(value)
        self.returncode = 0

    def communicate(self, timeout=None):
        return b"", b""

    def kill(self):
        self.returncode = -9


def test_default_operations_own_ready_affinity_capture_and_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deployment = plan(tmp_path)
    deployment.evidence_root.mkdir(mode=0o700)
    deployment.coordination_root.mkdir(mode=0o700)
    config = configuration(tmp_path)
    observed: dict[str, object] = {}
    process = FakeProcess()

    def popen(command, **kwargs):
        observed["command"] = tuple(command)
        observed.update(kwargs)
        ready_fd = kwargs["pass_fds"][0]
        directory = config.process_stream_path.parent
        partial = config.process_stream_path.with_suffix(".partial")
        payload = encode_process_sensor_record(context()) + encode_process_sensor_record(started())
        partial.write_bytes(payload)
        partial.chmod(0o600)
        os.write(ready_fd, b"ambit-process-collector-ready-v0.1\n")
        return process

    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux.subprocess.Popen", popen
    )
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: {1}, raising=False)
    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux._process_start_ticks",
        lambda pid: 9_999,
    )
    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux.read_pilot_harness_active_prefix",
        lambda path, expected_owner_uid: (
            context(),
            started(),
            encode_process_sensor_record(context()),
            encode_process_sensor_record(started()),
        ),
    )
    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux._read_cgroup_directory_id",
        lambda path: JOB_CGROUP_ID,
    )
    operations = DefaultPilotHarnessCollectorActivationOperations()

    handle = operations.start(deployment, ready(), config)
    operations.wait_ready(handle, 10)
    active = operations.capture(deployment, ready(), config, handle)
    operations.stop(handle)

    assert observed["command"] == build_pilot_harness_collector_command(
        deployment, ready(), config, ready_fd=observed["pass_fds"][0]
    )
    assert observed["shell"] is False
    assert observed["stdin"] is not None
    assert observed["stdout"] is not None
    assert callable(observed["preexec_fn"])
    assert handle.actual_affinity == (1,)
    assert handle.process_start_ticks == 9_999
    assert active.context_record == context()
    assert active.started_record == started()
    assert process.returncode == 0


def test_capture_independently_rejects_a_false_collector_cgroup_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_paths: list[str] = []
    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux.read_pilot_harness_active_prefix",
        lambda path, expected_owner_uid: (
            context(),
            started(),
            encode_process_sensor_record(context()),
            encode_process_sensor_record(started()),
        ),
    )

    def wrong_id(path: str) -> int:
        observed_paths.append(path)
        return JOB_CGROUP_ID + 1

    monkeypatch.setattr(
        "src.ambit.pilot_harness_collector_linux._read_cgroup_directory_id",
        wrong_id,
    )
    handle = SimpleNamespace(
        pid=9001,
        process_start_ticks=9_999,
        actual_affinity=(1,),
        command_argv=("/opt/ambit/collector",),
    )

    with pytest.raises(PilotHarnessCollectorLinuxError, match="cgroup identity"):
        DefaultPilotHarnessCollectorActivationOperations().capture(
            plan(tmp_path),
            ready(),
            configuration(tmp_path),
            handle,
        )

    assert observed_paths == [JOB_CGROUP_FILESYSTEM]
