from __future__ import annotations

import hashlib
import stat
from types import SimpleNamespace
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit as ambit
import src.ambit.storage as storage

from src.ambit.pilot_harness_collector_activation import (
    PilotHarnessCollectorActivationError,
    PilotHarnessCollectorActiveCapture,
    PilotHarnessCollectorConfiguration,
    activate_pilot_harness_collector_and_release_job,
    evaluate_pilot_harness_collector_active,
    pilot_harness_cgroup_filesystem_path,
)
from src.ambit.pilot_filesystem_channel_plan import PilotFilesystemChannelPlan
from src.ambit.pilot_harness_dual_collector_activation import (
    PilotHarnessDualCollectorActivationError,
    activate_pilot_harness_dual_collectors_and_release_job,
    ensure_pilot_harness_all_collectors_alive,
    stop_pilot_harness_all_collectors,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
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
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from src.ambit.storage.pilot_harness_collector_active_store import (
    PilotHarnessCollectorActiveStoreError,
    materialize_pilot_harness_collector_active,
    verify_pilot_harness_collector_active,
)
from src.ambit.storage.pilot_harness_journal_store import (
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)
from src.ambit.storage.pilot_barrier_store import publish_pilot_barrier_record


RUN_ID = "pilot-collector-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB_ID = 14131
UID = 39_200_065
JOB_PID = 17_001
JOB_START = 987_654
CGROUP = "/system.slice/slurmstepd.scope/job_14131/step_batch/user/task_0"
CGROUP_FILESYSTEM = f"/sys/fs/cgroup{CGROUP}"
CGROUP_ID = 20_273
JOB_CGROUP = "/system.slice/slurmstepd.scope/job_14131"
JOB_CGROUP_FILESYSTEM = f"/sys/fs/cgroup{JOB_CGROUP}"
JOB_CGROUP_ID = 20_200
HARNESS_PID = 9_001
HARNESS_START = 123_456
COLLECTOR_PID = 17_101
COLLECTOR_START = 987_999
SENSOR_ID = "process-sensor:11111111-2222-3333-4444-555555555555"
COLLECTOR_SHA = "c" * 64
JOB_EVIDENCE_SHA = "e" * 64
NOW = datetime(2026, 10, 5, 18, tzinfo=timezone.utc)


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    coordination = tmp_path / "coordination"
    coordination.mkdir(mode=0o700)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role=role,
            path=Path("/opt/ambit/collector")
            if role is PilotHarnessArtifactRole.COLLECTOR
            else Path("/opt/ambit") / role.value,
            sha256=COLLECTOR_SHA
            if role is PilotHarnessArtifactRole.COLLECTOR
            else "b" * 64,
            mode=0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        RUN_ID,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch-plan.json"),
        "d" * 64,
        coordination,
        evidence,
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
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.BATCH_GATE, NODE, BOOT, JOB_PID, JOB_START
        ),
        BarrierSubjectIdentity(
            "white-lion",
            JOB_ID,
            None,
            NODE,
            BOOT,
            JOB_PID,
            JOB_START,
            CGROUP,
            CGROUP_ID,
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
        sensor_instance_id=SENSOR_ID,
        cluster_name="white-lion",
        node_name=NODE,
        collector_pid=COLLECTOR_PID,
        collector_euid=0,
        boot_id=BOOT,
        sensor_name="ambit-process-lifecycle-sensor",
        sensor_version="0.1",
        sensor_binary_sha256=COLLECTOR_SHA,
        kernel_release="5.15.0-194-generic",
        btf_sha256="f" * 64,
        scope_type=ProcessSensorScopeType.CGROUP_V2,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        target_cgroup_id=JOB_CGROUP_ID,
        target_cgroup_path=JOB_CGROUP_FILESYSTEM,
        started_at_utc=NOW,
        started_boot_ns=100,
    )


def started() -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=ProcessSensorStatus.STARTED,
        boot_ns=101,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
        error_code=None,
    )


def capture(
    tmp_path: Path,
    deployment: PilotHarnessDeploymentPlan,
) -> PilotHarnessCollectorActiveCapture:
    return PilotHarnessCollectorActiveCapture(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        job_id=JOB_ID,
        node_name=NODE,
        collector_pid=COLLECTOR_PID,
        collector_start_ticks=COLLECTOR_START,
        actual_affinity=(1,),
        command_argv=("/opt/ambit/collector", "--scope", "descendants"),
        process_stream_partial_path=tmp_path
        / "evidence/collector/process.partial",
        context_record=context(),
        started_record=started(),
        context_record_bytes=encode_process_sensor_record(context()),
        started_record_bytes=encode_process_sensor_record(started()),
        captured_at_utc=NOW,
    )


def job_verified(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        sequence_number=2,
        phase=PilotHarnessPhase.JOB_VERIFIED,
        created_at_utc=NOW,
        node_name=NODE,
        boot_id=BOOT,
        harness_pid=HARNESS_PID,
        process_start_ticks=HARNESS_START,
        previous_record_sha256="1" * 64,
        job_id=JOB_ID,
        verified_job_uid=UID,
        job_verification_sha256=JOB_EVIDENCE_SHA,
    )


def seed_journal(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    journal = deployment.evidence_root / "journal"
    journal.mkdir(mode=0o700)
    first = PilotHarnessTransition(
        run_id=RUN_ID,
        nonce=NONCE,
        plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        sequence_number=1,
        phase=PilotHarnessPhase.STARTED,
        created_at_utc=NOW,
        node_name=NODE,
        boot_id=BOOT,
        harness_pid=HARNESS_PID,
        process_start_ticks=HARNESS_START,
        previous_record_sha256=None,
    )
    append_pilot_harness_transition(journal, first)
    previous_hash = hashlib.sha256(
        __import__(
            "src.ambit.storage.json_pilot_harness",
            fromlist=["encode_pilot_harness_transition"],
        ).encode_pilot_harness_transition(first)
    ).hexdigest()
    second = replace(job_verified(deployment), previous_record_sha256=previous_hash)
    append_pilot_harness_transition(journal, second)
    return second


def test_active_capture_requires_exact_job_scope_profile_and_affinity(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    active = capture(tmp_path, deployment)

    result = evaluate_pilot_harness_collector_active(
        deployment, ready(), configuration(tmp_path), active
    )

    assert result == active
    for changed in (
        replace(active, context_record=object()),
        replace(active, started_record=object()),
        replace(active, actual_affinity=(0, 1)),
        replace(active, collector_pid=COLLECTOR_PID + 1),
        replace(active, context_record=replace(context(), target_cgroup_id=CGROUP_ID)),
        replace(active, context_record=replace(context(), target_cgroup_path=CGROUP_FILESYSTEM)),
        replace(active, context_record=replace(context(), scope_match=ProcessSensorScopeMatch.EXACT)),
        replace(active, context_record=replace(context(), ring_buffer_capacity_bytes=65_536)),
        replace(active, started_record=replace(started(), status=ProcessSensorStatus.FAILED, error_code="failed")),
    ):
        with pytest.raises(PilotHarnessCollectorActivationError):
            evaluate_pilot_harness_collector_active(
                deployment, ready(), configuration(tmp_path), changed
            )


def test_active_capture_rejects_the_previous_batch_task_scope_even_when_canonical(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    for wrong_context in (
        replace(
            context(),
            target_cgroup_path=CGROUP_FILESYSTEM,
            target_cgroup_id=CGROUP_ID,
        ),
        replace(context(), target_cgroup_id=CGROUP_ID),
    ):
        changed = replace(
            capture(tmp_path, deployment),
            context_record=wrong_context,
            context_record_bytes=encode_process_sensor_record(wrong_context),
        )
        with pytest.raises(PilotHarnessCollectorActivationError):
            evaluate_pilot_harness_collector_active(
                deployment,
                ready(),
                configuration(tmp_path),
                changed,
            )


def test_active_evidence_is_private_immutable_and_reloads_exactly(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    active = capture(tmp_path, deployment)

    files = materialize_pilot_harness_collector_active(deployment, ready(), active)
    verified = verify_pilot_harness_collector_active(deployment, ready())

    assert verified.capture == active
    assert verified.durable_context_sha256 == hashlib.sha256(
        files.active.read_bytes()
    ).hexdigest()
    assert stat.S_IMODE(files.directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o400 for path in files.evidence_files)
    with pytest.raises(PilotHarnessCollectorActiveStoreError):
        materialize_pilot_harness_collector_active(deployment, ready(), active)


def test_active_store_independently_rejects_wrong_job_scope(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    active = capture(tmp_path, deployment)
    for wrong_context in (
        replace(
            context(),
            target_cgroup_path=CGROUP_FILESYSTEM,
            target_cgroup_id=CGROUP_ID,
        ),
        replace(context(), target_cgroup_id=CGROUP_ID),
    ):
        mismatched = replace(
            active,
            context_record=wrong_context,
            context_record_bytes=encode_process_sensor_record(wrong_context),
        )
        with pytest.raises(PilotHarnessCollectorActiveStoreError):
            materialize_pilot_harness_collector_active(
                deployment,
                ready(),
                mismatched,
            )


@dataclass
class FakeHandle:
    pid: int = COLLECTOR_PID
    process_start_ticks: int = COLLECTOR_START
    actual_affinity: tuple[int, ...] = (1,)


@dataclass
class FakeOperations:
    active: PilotHarnessCollectorActiveCapture
    events: list[str] = field(default_factory=list)
    handle: FakeHandle = field(default_factory=FakeHandle)
    fail_at: str | None = None

    def start(self, deployment, record, config):
        self.events.append("start")
        if self.fail_at == "start":
            raise RuntimeError("start")
        return self.handle

    def wait_ready(self, handle, timeout_seconds):
        self.events.append("ready")
        if self.fail_at == "ready":
            raise RuntimeError("ready")

    def capture(self, deployment, record, config, handle):
        self.events.append("capture")
        return self.active

    def seal(self, deployment, record, active):
        self.events.append("seal")
        return "9" * 64

    def ensure_alive(self, handle):
        self.events.append("alive")
        if self.fail_at == "alive":
            raise RuntimeError("alive")

    def publish_release(self, deployment, record, active, digest, identity, uid):
        self.events.append("release")
        if self.fail_at == "release":
            raise RuntimeError("release")
        return PilotBarrierRecord(
            RUN_ID,
            NONCE,
            BarrierRecordType.JOB_RELEASE,
            NOW,
            BarrierWriterIdentity(
                BarrierWriterRole.ADMIN_HARNESS,
                NODE,
                BOOT,
                HARNESS_PID,
                HARNESS_START,
            ),
            record.subject,
            collector_binding=__import__(
                "src.ambit.schemas.pilot_barrier",
                fromlist=["BarrierCollectorBinding"],
            ).BarrierCollectorBinding(SENSOR_ID, digest),
        )

    def stop(self, handle):
        self.events.append("stop")

    def clock(self):
        return NOW


@dataclass
class FakeFilesystemOperations:
    events: list[str] = field(default_factory=list)
    handle: object = field(default_factory=object)
    fail_at: str | None = None

    def start(self, deployment, channel, record, **timeouts):
        self.events.append("start")
        if self.fail_at == "start":
            raise RuntimeError("filesystem start")
        return self.handle

    def capture(self, deployment, channel, record, handle):
        self.events.append("capture")
        return SimpleNamespace(
            context_record=SimpleNamespace(
                sensor_instance_id="filesystem-sensor:test"
            )
        )

    def seal(self, deployment, channel, record, capture):
        self.events.append("seal")
        if self.fail_at == "seal":
            raise RuntimeError("filesystem seal")
        return "8" * 64

    def ensure_alive(self, handle):
        self.events.append("alive")
        if self.fail_at == "alive":
            raise RuntimeError("filesystem alive")

    def stop(self, handle):
        self.events.append("stop")


def filesystem_plan(
    tmp_path: Path, deployment: PilotHarnessDeploymentPlan
) -> PilotFilesystemChannelPlan:
    root = deployment.evidence_root / "filesystem-collector"
    return PilotFilesystemChannelPlan(
        run_id=RUN_ID,
        nonce=NONCE,
        deployment_plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
        qualification_run_id="filesystem-sensor-qualification-20261009-004",
        qualification_package_sha256="7" * 64,
        collector_path=tmp_path / "ambit-filesystem-collector-v01",
        collector_sha256="6" * 64,
        bpf_object_path=tmp_path / "filesystem_open_v01.bpf.o",
        bpf_object_sha256="5" * 64,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        scope_match="target-and-descendants",
        raw_path=root / "filesystem.raw",
        terminal_path=root / "collector-terminal.json",
        jsonl_path=root / "filesystem.jsonl",
        stderr_path=root / "collector.stderr",
    )


def test_activation_seals_before_release_and_returns_owned_live_session(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    previous = seed_journal(deployment)
    operations = FakeOperations(capture(tmp_path, deployment))

    session = activate_pilot_harness_collector_and_release_job(
        deployment,
        ready(),
        previous,
        configuration(tmp_path),
        operations=operations,
    )
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert operations.events == ["start", "ready", "capture", "seal", "release"]
    assert session.handle is operations.handle
    assert session.release.record_type is BarrierRecordType.JOB_RELEASE
    assert session.durable_context_sha256 == "9" * 64
    assert [item.phase for item in journal] == [
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        PilotHarnessPhase.JOB_RELEASED,
    ]
    assert journal[-2].collector_context_sha256 == "9" * 64
    assert journal[-1].publication_fs_uid == UID


@pytest.mark.parametrize("failure", ("start", "ready", "release"))
def test_activation_failure_never_returns_or_leaks_a_started_collector(
    tmp_path: Path,
    failure: str,
) -> None:
    deployment = plan(tmp_path)
    previous = seed_journal(deployment)
    operations = FakeOperations(capture(tmp_path, deployment), fail_at=failure)

    with pytest.raises(PilotHarnessCollectorActivationError):
        activate_pilot_harness_collector_and_release_job(
            deployment,
            ready(),
            previous,
            configuration(tmp_path),
            operations=operations,
        )

    if failure == "start":
        assert "stop" not in operations.events
    else:
        assert operations.events[-1] == "stop"
    assert not (deployment.coordination_root / "job-release.json").exists()


def test_dual_activation_seals_both_collectors_before_v02_release(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    previous = seed_journal(deployment)
    process = FakeOperations(capture(tmp_path, deployment))
    filesystem = FakeFilesystemOperations()

    def publish(root, record, uid):
        assert uid == UID
        return publish_pilot_barrier_record(root, record)

    session = activate_pilot_harness_dual_collectors_and_release_job(
        deployment,
        ready(),
        previous,
        configuration(tmp_path),
        filesystem_plan(tmp_path, deployment),
        process_operations=process,
        filesystem_operations=filesystem,
        release_publisher=publish,
    )

    assert process.events == ["start", "ready", "capture", "seal", "alive"]
    assert filesystem.events == ["start", "capture", "seal", "alive"]
    assert session.filesystem_handle is filesystem.handle
    assert session.filesystem_context_sha256 == "8" * 64
    assert session.durable_context_sha256 == "9" * 64
    assert session.release.schema_version == "ambit.pilot-barrier/v0.2"
    assert tuple(item.channel for item in session.release.sensor_bindings) == (
        "filesystem",
        "process-lifecycle",
    )
    assert [item.phase for item in read_pilot_harness_journal(
        deployment.evidence_root / "journal"
    )] == [
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        PilotHarnessPhase.JOB_RELEASED,
    ]


@pytest.mark.parametrize(
    ("process_failure", "filesystem_failure"),
    (("ready", None), (None, "start"), (None, "seal"), (None, "alive")),
)
def test_dual_activation_failure_stops_every_started_collector(
    tmp_path: Path,
    process_failure: str | None,
    filesystem_failure: str | None,
) -> None:
    deployment = plan(tmp_path)
    previous = seed_journal(deployment)
    process = FakeOperations(
        capture(tmp_path, deployment), fail_at=process_failure
    )
    filesystem = FakeFilesystemOperations(fail_at=filesystem_failure)

    with pytest.raises(PilotHarnessDualCollectorActivationError):
        activate_pilot_harness_dual_collectors_and_release_job(
            deployment,
            ready(),
            previous,
            configuration(tmp_path),
            filesystem_plan(tmp_path, deployment),
            process_operations=process,
            filesystem_operations=filesystem,
            release_publisher=lambda root, record, uid: publish_pilot_barrier_record(
                root, record
            ),
        )

    assert process.events[-1] == "stop"
    if filesystem_failure == "start":
        assert "stop" not in filesystem.events
    else:
        assert filesystem.events[-1] == "stop"
    assert not (deployment.coordination_root / "job-release.json").exists()


def test_dual_runtime_checks_and_stops_attempt_both_collectors(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    process = FakeOperations(capture(tmp_path, deployment))
    filesystem = FakeFilesystemOperations()
    session = activate_pilot_harness_dual_collectors_and_release_job(
        deployment,
        ready(),
        seed_journal(deployment),
        configuration(tmp_path),
        filesystem_plan(tmp_path, deployment),
        process_operations=process,
        filesystem_operations=filesystem,
        release_publisher=lambda root, record, uid: publish_pilot_barrier_record(
            root, record
        ),
    )
    filesystem.events.clear()
    process_checks: list[str] = []

    def failed_process_check(handle):
        process_checks.append("checked")
        raise RuntimeError("process dead")

    with pytest.raises(PilotHarnessDualCollectorActivationError, match="not alive"):
        ensure_pilot_harness_all_collectors_alive(session, failed_process_check)
    assert process_checks == ["checked"]
    assert filesystem.events == ["alive"]

    filesystem.events.clear()
    process_stops: list[str] = []

    def failed_process_stop(handle):
        process_stops.append("stopped")
        raise RuntimeError("process stop failed")

    with pytest.raises(PilotHarnessDualCollectorActivationError, match="failed to stop"):
        stop_pilot_harness_all_collectors(session, failed_process_stop)
    assert process_stops == ["stopped"]
    assert filesystem.events == ["stop"]


def test_public_packages_export_the_collector_activation_boundary() -> None:
    ambit_names = {
        "PilotHarnessCollectorActivationError",
        "PilotHarnessCollectorConfiguration",
        "PilotHarnessCollectorActiveCapture",
        "PilotHarnessCollectorSession",
        "evaluate_pilot_harness_collector_active",
        "activate_pilot_harness_collector_and_release_job",
        "DefaultPilotHarnessCollectorActivationOperations",
        "PilotHarnessCollectorLinuxError",
        "PilotHarnessLinuxCollectorHandle",
        "build_pilot_harness_collector_command",
        "read_pilot_harness_active_prefix",
        "DefaultPilotFilesystemCollectorOperations",
        "PilotFilesystemCollectorActiveCapture",
        "PilotFilesystemCollectorHandle",
        "PilotHarnessFilesystemCollectorError",
        "build_pilot_filesystem_collector_command",
        "PilotHarnessDualCollectorActivationError",
        "PilotHarnessDualCollectorSession",
        "activate_pilot_harness_dual_collectors_and_release_job",
        "ensure_pilot_harness_all_collectors_alive",
        "ensure_pilot_harness_filesystem_collector_alive",
        "stop_pilot_harness_all_collectors",
        "pilot_harness_cgroup_filesystem_path",
        "PilotHarnessJobReleaseError",
        "build_pilot_harness_job_release",
        "publish_pilot_harness_job_release_as_uid",
    }
    storage_names = {
        "PilotHarnessCollectorActiveFiles",
        "PilotHarnessCollectorActiveStoreError",
        "VerifiedPilotHarnessCollectorActive",
        "pilot_harness_collector_active_sha256",
        "materialize_pilot_harness_collector_active",
        "verify_pilot_harness_collector_active",
    }

    assert ambit_names <= set(ambit.__all__)
    assert storage_names <= set(storage.__all__)
