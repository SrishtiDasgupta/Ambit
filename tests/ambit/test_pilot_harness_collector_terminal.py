from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from src.ambit.pilot_harness_collector_activation import (
    PilotHarnessCollectorActiveCapture,
    PilotHarnessCollectorConfiguration,
    PilotHarnessCollectorSession,
)
from src.ambit.pilot_harness_collector_linux import PilotHarnessLinuxCollectorHandle
from src.ambit.pilot_harness_collector_terminal import (
    PilotHarnessCollectorTerminalDisposition,
    PilotHarnessCollectorTerminalFailure,
    PilotHarnessCollectorTerminalResult,
    evaluate_pilot_harness_collector_terminal,
)
from src.ambit.pilot_harness_collector_terminal_linux import (
    DefaultPilotHarnessCollectorTerminalOperations,
    PilotHarnessCollectorTerminalLinuxError,
    collect_pilot_harness_linux_collector_terminal,
)
from src.ambit.pilot_harness_collector_terminal_coordinator import (
    coordinate_pilot_harness_collector_terminal,
)
from src.ambit.pilot_harness_dual_collector_activation import (
    PilotHarnessDualCollectorSession,
)
from src.ambit.pilot_harness_dual_collector_terminal import (
    verify_pilot_harness_dual_collector_terminal,
)
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.pilot_harness_workload_completion_coordinator import (
    PilotHarnessWorkloadCompletionCoordinationResult,
)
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
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from src.ambit.storage.pilot_harness_journal_store import (
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)
from src.ambit.storage.pilot_harness_collector_terminal_evidence_store import (
    PilotHarnessCollectorTerminalEvidenceStoreError,
    materialize_pilot_harness_collector_terminal_evidence,
    verify_pilot_harness_collector_terminal_evidence,
)
from src.ambit.storage.pilot_harness_collector_active_store import (
    pilot_harness_collector_active_sha256,
)


RUN = "pilot-terminal-001"
NONCE = "a" * 64
NODE = "white-lion-node3"
BOOT = "11111111-2222-3333-4444-555555555555"
JOB = 14142
STEP = f"{JOB}.0"
UID = 39_200_065
SENSOR = "process-sensor:11111111-2222-3333-4444-555555555555"
NOW = datetime(2026, 10, 6, 20, tzinfo=timezone.utc)


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/opt/ambit") / role.value,
            "c" * 64 if role is PilotHarnessArtifactRole.COLLECTOR else "b" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        RUN,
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


def context() -> ProcessSensorContext:
    return ProcessSensorContext(
        SENSOR,
        "white-lion",
        NODE,
        17_101,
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
        20_273,
        f"/system.slice/slurmstepd.scope/job_{JOB}/step_batch/user/task_0",
        NOW,
        100,
    )


def health(status: ProcessSensorStatus) -> ProcessSensorHealth:
    failed = status is ProcessSensorStatus.FAILED
    return ProcessSensorHealth(
        SENSOR,
        status,
        101 if status is ProcessSensorStatus.STARTED else 200,
        1 if failed else 0,
        0,
        1 if failed else 0,
        0,
        0,
        0,
        0,
        "ring-reservation-loss" if failed else None,
    )


def active(tmp_path: Path, deployment: PilotHarnessDeploymentPlan):
    initial = health(ProcessSensorStatus.STARTED)
    return PilotHarnessCollectorActiveCapture(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        JOB,
        NODE,
        17_101,
        900_001,
        (1,),
        ("/opt/ambit/collector",),
        tmp_path / "evidence/collector/process.partial",
        context(),
        initial,
        encode_process_sensor_record(context()),
        encode_process_sensor_record(initial),
        NOW,
    )


def finished(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    collector_active = active(deployment.evidence_root.parent, deployment)
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        7,
        PilotHarnessPhase.WORKLOAD_FINISHED,
        NOW,
        NODE,
        BOOT,
        9001,
        8001,
        "1" * 64,
        job_id=JOB,
        step_id=STEP,
        verified_job_uid=UID,
        collector_context_sha256=pilot_harness_collector_active_sha256(
            collector_active
        ),
        job_verification_sha256="2" * 64,
        step_verification_sha256="3" * 64,
        workload_completion_sha256="4" * 64,
    )


def stream(*records) -> bytes:
    return b"".join(encode_process_sensor_record(item) for item in records)


def configuration(tmp_path: Path) -> PilotHarnessCollectorConfiguration:
    return PilotHarnessCollectorConfiguration(
        1,
        262_144,
        100_000,
        10,
        10,
        tmp_path / "evidence/collector/process.jsonl",
        tmp_path / "evidence/collector/collector.stderr",
    )


class Process:
    def __init__(self, returncode: int = 0) -> None:
        self.pid = 17_101
        self.returncode = returncode

    def poll(self):
        return self.returncode


def handle(returncode: int = 0) -> PilotHarnessLinuxCollectorHandle:
    return PilotHarnessLinuxCollectorHandle(
        Process(returncode),
        -1,
        ("/opt/ambit/collector",),
        1,
        17_101,
        10,
        900_001,
        (1,),
    )


def test_clean_terminal_stream_is_qualified_without_inventing_events(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    raw = stream(*records)

    result = evaluate_pilot_harness_collector_terminal(
        deployment,
        active(tmp_path, deployment),
        finished(deployment),
        records,
        raw,
        collector_returncode=0,
    )

    assert result.disposition is PilotHarnessCollectorTerminalDisposition.SEALED
    assert result.failures == ()
    assert result.process_stream_sha256 == hashlib.sha256(raw).hexdigest()
    assert result.event_count == 0
    assert result.terminal_health == records[-1]


def test_failed_terminal_and_loss_are_rejected_even_when_stream_is_well_formed(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.FAILED),
    )

    result = evaluate_pilot_harness_collector_terminal(
        deployment,
        active(tmp_path, deployment),
        finished(deployment),
        records,
        stream(*records),
        collector_returncode=4,
    )

    assert result.disposition is PilotHarnessCollectorTerminalDisposition.REJECTED
    assert PilotHarnessCollectorTerminalFailure.PROCESS_EXIT_INVALID in result.failures
    assert PilotHarnessCollectorTerminalFailure.TERMINAL_STATUS_INVALID in result.failures
    assert PilotHarnessCollectorTerminalFailure.RING_RESERVATION_LOSS in result.failures


def test_changed_prefix_or_noncanonical_raw_bytes_cannot_be_sealed(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    changed = replace(context(), sensor_name="changed-sensor")
    records = (
        changed,
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )

    result = evaluate_pilot_harness_collector_terminal(
        deployment,
        active(tmp_path, deployment),
        finished(deployment),
        records,
        stream(*records) + b" ",
        collector_returncode=0,
    )

    assert result.disposition is PilotHarnessCollectorTerminalDisposition.REJECTED
    assert PilotHarnessCollectorTerminalFailure.ACTIVE_PREFIX_MISMATCH in result.failures
    assert PilotHarnessCollectorTerminalFailure.STREAM_BYTES_INVALID in result.failures


def test_linux_capture_reads_exact_final_stream_and_stderr(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    collector_active = active(tmp_path, deployment)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    raw = stream(*records)
    config.process_stream_path.write_bytes(raw)
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"libbpf warning\n")
    config.collector_stderr_path.chmod(0o600)

    capture = collect_pilot_harness_linux_collector_terminal(
        deployment,
        collector_active,
        finished(deployment),
        handle(),
        config,
        clock=lambda: NOW,
    )

    assert capture.stream_bytes == raw
    assert capture.stderr_bytes == b"libbpf warning\n"
    assert capture.records == records
    assert capture.result.disposition is PilotHarnessCollectorTerminalDisposition.SEALED
    assert capture.collector_returncode == 0


def test_linux_capture_refuses_a_leftover_partial_stream(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    config.process_stream_path.write_bytes(
        stream(
            context(),
            health(ProcessSensorStatus.STARTED),
            health(ProcessSensorStatus.STOPPED),
        )
    )
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"")
    config.collector_stderr_path.chmod(0o600)
    partial = config.process_stream_path.with_suffix(".partial")
    partial.write_bytes(b"incomplete")
    partial.chmod(0o600)

    try:
        collect_pilot_harness_linux_collector_terminal(
            deployment,
            active(tmp_path, deployment),
            finished(deployment),
            handle(),
            config,
            clock=lambda: NOW,
        )
    except PilotHarnessCollectorTerminalLinuxError as exc:
        assert "partial" in str(exc)
    else:
        raise AssertionError("leftover partial stream was accepted")


def test_terminal_evidence_is_manifest_last_and_independently_reverified(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    collector_active = active(tmp_path, deployment)
    completed = finished(deployment)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    raw = stream(
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    config.process_stream_path.write_bytes(raw)
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"")
    config.collector_stderr_path.chmod(0o600)
    capture = collect_pilot_harness_linux_collector_terminal(
        deployment,
        collector_active,
        completed,
        handle(),
        config,
        clock=lambda: NOW,
    )

    digest = materialize_pilot_harness_collector_terminal_evidence(
        deployment,
        collector_active,
        completed,
        capture,
    )
    verified = verify_pilot_harness_collector_terminal_evidence(
        deployment,
        collector_active,
        completed,
    )

    assert verified.manifest_sha256 == digest
    assert verified.result == capture.result
    assert verified.stream_bytes == raw
    root = deployment.evidence_root / "collector-terminal"
    assert (root / "manifest.json").is_file()
    assert all(path.stat().st_mode & 0o777 == 0o400 for path in root.iterdir())


def test_terminal_evidence_rejects_raw_stream_tampering(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    collector_active = active(tmp_path, deployment)
    completed = finished(deployment)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    raw = stream(
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    config.process_stream_path.write_bytes(raw)
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"")
    config.collector_stderr_path.chmod(0o600)
    capture = collect_pilot_harness_linux_collector_terminal(
        deployment,
        collector_active,
        completed,
        handle(),
        config,
        clock=lambda: NOW,
    )
    materialize_pilot_harness_collector_terminal_evidence(
        deployment,
        collector_active,
        completed,
        capture,
    )
    sealed = deployment.evidence_root / "collector-terminal/process.jsonl"
    sealed.chmod(0o600)
    sealed.write_bytes(raw + b"{}\n")

    try:
        verify_pilot_harness_collector_terminal_evidence(
            deployment,
            collector_active,
            completed,
        )
    except PilotHarnessCollectorTerminalEvidenceStoreError:
        pass
    else:
        raise AssertionError("tampered terminal stream was accepted")


def test_failed_terminal_stream_is_sealed_as_rejection_evidence(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    collector_active = active(tmp_path, deployment)
    completed = finished(deployment)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    raw = stream(
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.FAILED),
    )
    config.process_stream_path.write_bytes(raw)
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"trace finalized incomplete\n")
    config.collector_stderr_path.chmod(0o600)
    capture = collect_pilot_harness_linux_collector_terminal(
        deployment,
        collector_active,
        completed,
        handle(4),
        config,
        clock=lambda: NOW,
    )

    digest = materialize_pilot_harness_collector_terminal_evidence(
        deployment,
        collector_active,
        completed,
        capture,
    )
    verified = verify_pilot_harness_collector_terminal_evidence(
        deployment,
        collector_active,
        completed,
    )

    assert len(digest) == 64
    assert (
        verified.result.disposition
        is PilotHarnessCollectorTerminalDisposition.REJECTED
    )
    assert PilotHarnessCollectorTerminalFailure.RING_RESERVATION_LOSS in verified.result.failures


def seed_finished_journal(
    deployment: PilotHarnessDeploymentPlan,
) -> PilotHarnessTransition:
    journal = deployment.evidence_root / "journal"
    journal.mkdir(mode=0o700, parents=True)
    active_digest = pilot_harness_collector_active_sha256(
        active(deployment.evidence_root.parent, deployment)
    )
    records: list[PilotHarnessTransition] = []
    for phase in (
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        PilotHarnessPhase.JOB_RELEASED,
        PilotHarnessPhase.STEP_VERIFIED,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        PilotHarnessPhase.WORKLOAD_FINISHED,
    ):
        previous = records[-1] if records else None
        step_phase = phase in (
            PilotHarnessPhase.STEP_VERIFIED,
            PilotHarnessPhase.WORKLOAD_RELEASED,
            PilotHarnessPhase.WORKLOAD_FINISHED,
        )
        record = PilotHarnessTransition(
            RUN,
            NONCE,
            pilot_harness_deployment_plan_sha256(deployment),
            len(records) + 1,
            phase,
            NOW,
            NODE,
            BOOT,
            9001,
            8001,
            None
            if previous is None
            else hashlib.sha256(
                encode_pilot_harness_transition(previous)
            ).hexdigest(),
            job_id=None if phase is PilotHarnessPhase.STARTED else JOB,
            step_id=STEP if step_phase else None,
            verified_job_uid=None
            if phase is PilotHarnessPhase.STARTED
            else UID,
            publication_fs_uid=UID
            if phase
            in (PilotHarnessPhase.JOB_RELEASED, PilotHarnessPhase.WORKLOAD_RELEASED)
            else None,
            collector_context_sha256=active_digest
            if phase
            in (
                PilotHarnessPhase.COLLECTOR_ACTIVE,
                PilotHarnessPhase.JOB_RELEASED,
                PilotHarnessPhase.STEP_VERIFIED,
                PilotHarnessPhase.WORKLOAD_RELEASED,
                PilotHarnessPhase.WORKLOAD_FINISHED,
            )
            else None,
            job_verification_sha256=None
            if phase is PilotHarnessPhase.STARTED
            else "2" * 64,
            step_verification_sha256="3" * 64 if step_phase else None,
            workload_completion_sha256="4" * 64
            if phase is PilotHarnessPhase.WORKLOAD_FINISHED
            else None,
        )
        append_pilot_harness_transition(journal, record)
        records.append(record)
    return records[-1]


@dataclass(frozen=True)
class TerminalCapture:
    result: object


@dataclass
class TerminalOperations:
    result: PilotHarnessCollectorTerminalResult
    fail_capture: bool = False
    events: list[str] = field(default_factory=list)

    def stop_collector(self, collector_handle):
        self.events.append("stop-collector")
        collector_handle.process.returncode = 0

    def capture(self, deployment, collector_active, completed, collector_handle):
        self.events.append("capture-terminal")
        if self.fail_capture:
            raise RuntimeError("missing final stream")
        return TerminalCapture(self.result)

    def seal(self, deployment, collector_active, completed, observed):
        self.events.append("seal-terminal")
        return "7" * 64

    def clock(self):
        return NOW


@dataclass
class FilesystemTerminalOperations:
    events: list[str] = field(default_factory=list)

    def stop(self, handle):
        self.events.append("stop-filesystem")

    def capture_terminal(self, deployment, channel, active, completed, handle):
        self.events.append("capture-filesystem-terminal")
        return object()

    def seal_terminal(self, deployment, channel, active, completed, capture):
        self.events.append("seal-filesystem-terminal")
        return "8" * 64


def completion_coordination(
    tmp_path: Path,
    deployment: PilotHarnessDeploymentPlan,
) -> PilotHarnessWorkloadCompletionCoordinationResult[PilotHarnessLinuxCollectorHandle]:
    completed = seed_finished_journal(deployment)
    collector_active = active(tmp_path, deployment)
    collector_handle = handle()
    session = PilotHarnessCollectorSession(
        collector_handle,
        collector_active,
        object(),
        completed.collector_context_sha256,
        object(),
    )
    return PilotHarnessWorkloadCompletionCoordinationResult(
        PilotHarnessPhase.WORKLOAD_FINISHED,
        session,
        completed,
        completed.workload_completion_sha256,
    )


def test_terminal_coordinator_stops_seals_and_appends_collector_sealed(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    coordinated = completion_coordination(tmp_path, deployment)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    result_value = evaluate_pilot_harness_collector_terminal(
        deployment,
        coordinated.collector_session.active_capture,
        coordinated.transition,
        records,
        stream(*records),
        collector_returncode=0,
    )
    operations = TerminalOperations(result_value)

    result = coordinate_pilot_harness_collector_terminal(
        deployment,
        coordinated,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.COLLECTOR_SEALED
    assert result.evidence_sha256 == "7" * 64
    assert operations.events == [
        "stop-collector",
        "capture-terminal",
        "seal-terminal",
    ]
    final = read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
    assert final.collector_terminal_sha256 == "7" * 64


def test_terminal_rejection_is_preserved_but_cannot_advance(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    coordinated = completion_coordination(tmp_path, deployment)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.FAILED),
    )
    rejected = evaluate_pilot_harness_collector_terminal(
        deployment,
        coordinated.collector_session.active_capture,
        coordinated.transition,
        records,
        stream(*records),
        collector_returncode=4,
    )
    operations = TerminalOperations(rejected)

    result = coordinate_pilot_harness_collector_terminal(
        deployment,
        coordinated,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert PilotHarnessPhase.COLLECTOR_SEALED not in [
        item.phase
        for item in read_pilot_harness_journal(deployment.evidence_root / "journal")
    ]
    final = read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
    assert final.failure_code == "collector-terminal-rejected"
    assert final.failure_evidence_sha256 == "7" * 64


def test_dual_terminal_coordinator_binds_both_terminal_packages(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    coordinated = completion_coordination(tmp_path, deployment)
    base = coordinated.collector_session
    assert base is not None
    filesystem_operations = FilesystemTerminalOperations()
    dual = PilotHarnessDualCollectorSession(
        base.handle,
        base.active_capture,
        base.release,
        base.durable_context_sha256,
        base.transition,
        object(),
        SimpleNamespace(
            run_id=RUN,
            nonce=NONCE,
            job_id=JOB,
            node_name=NODE,
        ),
        "6" * 64,
        object(),
        filesystem_operations,
    )
    coordinated = replace(coordinated, collector_session=dual)
    records = (
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    process_result = evaluate_pilot_harness_collector_terminal(
        deployment,
        dual.active_capture,
        coordinated.transition,
        records,
        stream(*records),
        collector_returncode=0,
    )
    operations = TerminalOperations(process_result)

    result = coordinate_pilot_harness_collector_terminal(
        deployment,
        coordinated,
        operations=operations,
    )
    binding = verify_pilot_harness_dual_collector_terminal(
        deployment, result.evidence_sha256
    )

    assert result.phase is PilotHarnessPhase.COLLECTOR_SEALED
    assert binding.process_terminal_sha256 == "7" * 64
    assert binding.filesystem_terminal_sha256 == "8" * 64
    assert filesystem_operations.events == [
        "stop-filesystem",
        "capture-filesystem-terminal",
        "seal-filesystem-terminal",
    ]


def test_default_terminal_operations_compose_stop_capture_and_verified_storage(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    collector_active = active(tmp_path, deployment)
    completed = finished(deployment)
    config = configuration(tmp_path)
    config.process_stream_path.parent.mkdir(mode=0o700, parents=True)
    raw = stream(
        context(),
        health(ProcessSensorStatus.STARTED),
        health(ProcessSensorStatus.STOPPED),
    )
    config.process_stream_path.write_bytes(raw)
    config.process_stream_path.chmod(0o600)
    config.collector_stderr_path.write_bytes(b"")
    config.collector_stderr_path.chmod(0o600)
    collector_handle = handle()

    class Stopper:
        called = False

        def stop(self, observed_handle):
            assert observed_handle is collector_handle
            self.called = True
            observed_handle.process.returncode = 0

    stopper = Stopper()
    operations = DefaultPilotHarnessCollectorTerminalOperations(
        config,
        collector_operations=stopper,
    )

    operations.stop_collector(collector_handle)
    capture = operations.capture(
        deployment,
        collector_active,
        completed,
        collector_handle,
    )
    digest = operations.seal(
        deployment,
        collector_active,
        completed,
        capture,
    )

    assert stopper.called
    assert capture.result.disposition is PilotHarnessCollectorTerminalDisposition.SEALED
    assert verify_pilot_harness_collector_terminal_evidence(
        deployment, collector_active, completed
    ).manifest_sha256 == digest


def test_collector_terminal_contract_is_public() -> None:
    import src.ambit as ambit
    from src.ambit import storage

    for name in (
        "PilotHarnessCollectorTerminalDisposition",
        "PilotHarnessCollectorTerminalResult",
        "collect_pilot_harness_linux_collector_terminal",
        "coordinate_pilot_harness_collector_terminal",
        "DefaultPilotHarnessCollectorTerminalOperations",
    ):
        assert name in ambit.__all__
    for name in (
        "materialize_pilot_harness_collector_terminal_evidence",
        "verify_pilot_harness_collector_terminal_evidence",
    ):
        assert name in storage.__all__
