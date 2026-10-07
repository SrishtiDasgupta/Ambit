from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_barrier_wait import PilotBarrierTimeoutError
from src.ambit.pilot_apptainer_invocation import (
    LinuxNamespaceIdentity,
    LinuxNamespaceKind,
    StableLinuxProcessSnapshot,
)
from src.ambit.pilot_apptainer_invocation_linux import (
    RawLinuxNamespaceLink,
    StableLinuxProcessCapture,
)
from src.ambit.pilot_harness_collector_activation import PilotHarnessCollectorSession
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_step_coordinator import (
    PilotHarnessStepCoordinationResult,
    PilotHarnessStepCoordinatorError,
    coordinate_pilot_harness_step_and_release_workload,
)
from src.ambit.pilot_harness_step_verification import (
    PilotHarnessStepDisposition,
    PilotHarnessStepProcessObservation,
    PilotHarnessStepSchedulerObservation,
    evaluate_pilot_harness_step,
)
from src.ambit.pilot_harness_step_verification_linux import (
    PilotHarnessLinuxStepVerificationCapture,
    PilotHarnessStepLinuxObservationError,
    PilotHarnessStepObservationFailureAttempt,
    PilotHarnessStepObservationFailureCode,
)
from src.ambit.pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionFailure,
    PilotHarnessWorkloadCompletionResult,
)
from src.ambit.pilot_harness_workload_completion_coordinator import (
    PilotHarnessWorkloadCompletionCoordinatorError,
    coordinate_pilot_harness_workload_completion,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierCollectorBinding,
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.storage.json_pilot_harness import encode_pilot_harness_transition
from src.ambit.storage.pilot_harness_journal_store import (
    append_pilot_harness_transition,
    read_pilot_harness_journal,
)


RUN = "pilot-continuous-step-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB = 14142
STEP = f"{JOB}.0"
UID = 39_200_065
HARNESS_PID = 9_001
HARNESS_START = 123_456
JOB_PID = 19_001
JOB_START = 2_000_001
STEP_PID = 19_101
STEP_START = 2_000_101
JOB_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_batch/user/task_0"
STEP_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0"
JOB_EVIDENCE = "d" * 64
COLLECTOR_EVIDENCE = "e" * 64
STEP_EVIDENCE = "f" * 64
NOW = datetime(2026, 10, 6, 18, tzinfo=timezone.utc)
WORKLOAD = BarrierWorkloadBinding("1" * 64, ("/usr/bin/apptainer", "exec", "pilot.sif"))


def gate_process_capture() -> StableLinuxProcessCapture:
    namespaces = tuple(
        LinuxNamespaceIdentity(kind, 10_000 + index)
        for index, kind in enumerate(LinuxNamespaceKind)
    )
    raw_namespaces = tuple(
        RawLinuxNamespaceLink(kind, f"{kind.value}:[{10_000 + index}]".encode())
        for index, kind in enumerate(LinuxNamespaceKind)
    )
    snapshot = StableLinuxProcessSnapshot(
        BOOT,
        STEP_PID,
        STEP_START,
        (UID,) * 4,
        STEP_CGROUP,
        40_101,
        "8" * 64,
        namespaces,
        "9" * 64,
    )
    stat_line = (f"{STEP_PID} (gate) S" + " 0" * 18 + f" {STEP_START} 0\n").encode()
    return StableLinuxProcessCapture(
        snapshot,
        stat_line,
        f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode(),
        f"0::{STEP_CGROUP}\n".encode(),
        b"/opt/ambit/ambit-pilot-gate-v01",
        raw_namespaces,
        b"24 1 0:22 / / rw - ext4 /dev/vda1 rw\n",
        stat_line,
    )


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700, parents=True)
    coordination = tmp_path / "coordination"
    coordination.mkdir(mode=0o700)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/usr/bin/scontrol")
            if role is PilotHarnessArtifactRole.SCONTROL
            else Path("/opt/ambit") / role.value,
            "b" * 64,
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
        "c" * 64,
        coordination,
        evidence,
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def subject(*, step: bool) -> BarrierSubjectIdentity:
    return BarrierSubjectIdentity(
        "white-lion",
        JOB,
        STEP if step else None,
        NODE,
        BOOT,
        STEP_PID if step else JOB_PID,
        STEP_START if step else JOB_START,
        STEP_CGROUP if step else JOB_CGROUP,
        40_101 if step else 40_001,
    )


def ready(*, step: bool) -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY if step else BarrierRecordType.JOB_READY,
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE if step else BarrierWriterRole.BATCH_GATE,
            NODE,
            BOOT,
            STEP_PID if step else JOB_PID,
            STEP_START if step else JOB_START,
        ),
        subject(step=step),
    )


def transition(
    deployment: PilotHarnessDeploymentPlan,
    phase: PilotHarnessPhase,
    sequence: int,
    previous: PilotHarnessTransition | None,
) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        sequence,
        phase,
        NOW,
        NODE,
        BOOT,
        HARNESS_PID,
        HARNESS_START,
        None
        if previous is None
        else hashlib.sha256(encode_pilot_harness_transition(previous)).hexdigest(),
        job_id=None if phase is PilotHarnessPhase.STARTED else JOB,
        verified_job_uid=None if phase is PilotHarnessPhase.STARTED else UID,
        publication_fs_uid=UID if phase is PilotHarnessPhase.JOB_RELEASED else None,
        collector_context_sha256=COLLECTOR_EVIDENCE
        if phase in (PilotHarnessPhase.COLLECTOR_ACTIVE, PilotHarnessPhase.JOB_RELEASED)
        else None,
        job_verification_sha256=JOB_EVIDENCE
        if phase is not PilotHarnessPhase.STARTED
        else None,
    )


@dataclass
class Handle:
    stopped: bool = False


def seeded_session(
    deployment: PilotHarnessDeploymentPlan,
) -> PilotHarnessCollectorSession[Handle]:
    journal = deployment.evidence_root / "journal"
    journal.mkdir(mode=0o700)
    records: list[PilotHarnessTransition] = []
    for phase in (
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
        PilotHarnessPhase.COLLECTOR_ACTIVE,
        PilotHarnessPhase.JOB_RELEASED,
    ):
        item = transition(
            deployment, phase, len(records) + 1, records[-1] if records else None
        )
        append_pilot_harness_transition(journal, item)
        records.append(item)
    release = PilotBarrierRecord(
        RUN,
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
        subject(step=False),
        collector_binding=BarrierCollectorBinding(
            "process-sensor:test", COLLECTOR_EVIDENCE
        ),
    )
    return PilotHarnessCollectorSession(
        Handle(), object(), release, COLLECTOR_EVIDENCE, records[-1]
    )


def capture(*, running: bool) -> PilotHarnessLinuxStepVerificationCapture:
    job = ready(step=False)
    step = ready(step=True)
    scheduler = PilotHarnessStepSchedulerObservation(
        "white-lion",
        JOB,
        STEP,
        (NODE,),
        ("RUNNING" if running else "COMPLETED",),
    )
    process = PilotHarnessStepProcessObservation(
        STEP_PID, (UID,) * 4, STEP_START, STEP_CGROUP, 40_101
    )
    result = evaluate_pilot_harness_step(
        job_ready=job,
        step_ready=step,
        scheduler=scheduler,
        process=process,
        expected_cluster_name="white-lion",
        verified_job_uid=UID,
        local_node_name=NODE,
        local_boot_id=BOOT,
    )
    state = "RUNNING" if running else "COMPLETED"
    stdout = (
        '{"errors":[],"steps":[{"cluster":"white-lion","id":"'
        + STEP
        + '","nodes":"white-lion-node3","state":["'
        + state
        + '"]}],"warnings":[]}\n'
    ).encode()
    status = f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
    stat_line = (f"{STEP_PID} (gate) S" + " 0" * 18 + f" {STEP_START} 0\n").encode()
    return PilotHarnessLinuxStepVerificationCapture(
        NODE,
        BOOT,
        ("/usr/bin/scontrol", "--json", "show", "step", STEP),
        stdout,
        b"",
        scheduler,
        process,
        status,
        stat_line,
        f"0::{STEP_CGROUP}\n".encode(),
        stat_line,
        result,
    )


@dataclass
class Operations:
    observed: PilotHarnessLinuxStepVerificationCapture | None = None
    observation_error: PilotHarnessStepLinuxObservationError | None = None
    timeout: bool = False
    invalid_release: bool = False
    workload_error: bool = False
    gate_capture_error: bool = False
    events: list[str] = field(default_factory=list)

    def ensure_collector_alive(self, handle):
        self.events.append("collector-alive")

    def load_workload(self, deployment):
        self.events.append("load-workload")
        if self.workload_error:
            raise RuntimeError("batch plan cannot be trusted")
        return WORKLOAD

    def wait_step_ready(self, deployment):
        self.events.append("wait-step")
        if self.timeout:
            raise PilotBarrierTimeoutError(
                record_type=BarrierRecordType.STEP_READY,
                timeout_seconds=120,
                elapsed_seconds=120.0,
            )
        return ready(step=True)

    def collect(self, deployment, job_ready, step_ready, verified_uid):
        self.events.append("collect")
        if self.observation_error is not None:
            raise self.observation_error
        assert self.observed is not None
        return self.observed

    def seal_verified(self, deployment, job_ready, step_ready, observed):
        self.events.append("seal-verified")
        return STEP_EVIDENCE

    def capture_invocation_gate(self, deployment, step_ready):
        self.events.append("capture-invocation-gate")
        if self.gate_capture_error:
            raise RuntimeError("pre-Apptainer gate changed")
        return gate_process_capture()

    def seal_rejection(self, deployment, job_ready, step_ready, observed):
        self.events.append("seal-rejection")
        return "2" * 64

    def seal_observation_failure(self, deployment, step_ready, attempt):
        self.events.append("seal-observation-failure")
        return "3" * 64

    def publish_workload_release(
        self, deployment, step_ready, workload, transition, verified_uid
    ):
        self.events.append("publish-workload-release")
        return PilotBarrierRecord(
            RUN,
            NONCE,
            BarrierRecordType.WORKLOAD_RELEASE,
            NOW,
            BarrierWriterIdentity(
                BarrierWriterRole.ADMIN_HARNESS,
                NODE,
                BOOT,
                HARNESS_PID,
                HARNESS_START,
            ),
            subject(step=False) if self.invalid_release else step_ready.subject,
            workload_binding=workload,
        )

    def stop_collector(self, handle):
        self.events.append("stop-collector")
        handle.stopped = True

    def clock(self):
        return NOW


def phases(deployment: PilotHarnessDeploymentPlan) -> list[PilotHarnessPhase]:
    return [
        item.phase
        for item in read_pilot_harness_journal(deployment.evidence_root / "journal")
    ]


def test_verified_step_is_sealed_before_release_and_keeps_collector_owned(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    operations = Operations(observed=capture(running=True))

    result = coordinate_pilot_harness_step_and_release_workload(
        deployment,
        ready(step=False),
        session,
        operations=operations,
    )

    assert isinstance(result, PilotHarnessStepCoordinationResult)
    assert result.phase is PilotHarnessPhase.WORKLOAD_RELEASED
    assert result.collector_session is session
    assert result.workload_release.workload_binding == WORKLOAD
    assert result.gate_process_capture == gate_process_capture()
    assert not session.handle.stopped
    assert operations.events == [
        "collector-alive",
        "load-workload",
        "wait-step",
        "collect",
        "seal-verified",
        "capture-invocation-gate",
        "collector-alive",
        "publish-workload-release",
    ]
    assert phases(deployment)[-2:] == [
        PilotHarnessPhase.STEP_VERIFIED,
        PilotHarnessPhase.WORKLOAD_RELEASED,
    ]
    assert read_pilot_harness_journal(deployment.evidence_root / "journal")[-1].step_verification_sha256 == STEP_EVIDENCE


def test_semantic_rejection_is_sealed_stops_collector_and_never_releases(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    operations = Operations(observed=capture(running=False))

    result = coordinate_pilot_harness_step_and_release_workload(
        deployment, ready(step=False), session, operations=operations
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert result.collector_session is None
    assert session.handle.stopped
    assert operations.events[-2:] == ["seal-rejection", "stop-collector"]
    assert "publish-workload-release" not in operations.events
    assert not (deployment.coordination_root / "workload-release.json").exists()


def test_unstable_pre_apptainer_gate_stops_before_workload_release(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    operations = Operations(
        observed=capture(running=True), gate_capture_error=True
    )

    result = coordinate_pilot_harness_step_and_release_workload(
        deployment, ready(step=False), session, operations=operations
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert session.handle.stopped
    assert "capture-invocation-gate" in operations.events
    assert "publish-workload-release" not in operations.events
    assert not (deployment.coordination_root / "workload-release.json").exists()


def test_observation_failure_and_timeout_stop_before_workload_release(
    tmp_path: Path,
) -> None:
    for mode in ("observation", "timeout"):
        deployment = plan(tmp_path / mode)
        session = seeded_session(deployment)
        attempt = PilotHarnessStepObservationFailureAttempt(
            NODE,
            BOOT,
            ("/usr/bin/scontrol", "--json", "show", "step", STEP),
            1,
            b"",
            b"failed",
            None,
            None,
            None,
            None,
            PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO,
        )
        operations = Operations(
            timeout=mode == "timeout",
            observation_error=None
            if mode == "timeout"
            else PilotHarnessStepLinuxObservationError("failed", attempt=attempt),
        )

        result = coordinate_pilot_harness_step_and_release_workload(
            deployment, ready(step=False), session, operations=operations
        )

        assert result.phase is (
            PilotHarnessPhase.TIMED_OUT
            if mode == "timeout"
            else PilotHarnessPhase.FAILED
        )
        assert session.handle.stopped
        assert "publish-workload-release" not in operations.events


def test_invalid_release_fails_closed_after_verified_step(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    operations = Operations(observed=capture(running=True), invalid_release=True)

    result = coordinate_pilot_harness_step_and_release_workload(
        deployment, ready(step=False), session, operations=operations
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert session.handle.stopped
    assert phases(deployment)[-2:] == [
        PilotHarnessPhase.STEP_VERIFIED,
        PilotHarnessPhase.FAILED,
    ]


def test_invalid_workload_plan_stops_before_waiting_for_the_step(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    operations = Operations(workload_error=True)

    result = coordinate_pilot_harness_step_and_release_workload(
        deployment, ready(step=False), session, operations=operations
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert result.collector_session is None
    assert session.handle.stopped
    assert operations.events == [
        "collector-alive",
        "load-workload",
        "stop-collector",
    ]
    assert phases(deployment)[-1] is PilotHarnessPhase.FAILED
    assert (
        read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
        .failure_code
        == "workload-plan-invalid"
    )


def test_coordinator_refuses_job_record_from_another_run(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    session = seeded_session(deployment)
    wrong = replace(ready(step=False), run_id="different-run")

    with pytest.raises(PilotHarnessStepCoordinatorError):
        coordinate_pilot_harness_step_and_release_workload(
            deployment,
            wrong,
            session,
            operations=Operations(observed=capture(running=True)),
        )


@dataclass(frozen=True)
class CompletionCapture:
    result: PilotHarnessWorkloadCompletionResult


def completion_result(
    *, verified: bool = True
) -> PilotHarnessWorkloadCompletionResult:
    return PilotHarnessWorkloadCompletionResult(
        PilotHarnessWorkloadCompletionDisposition.VERIFIED
        if verified
        else PilotHarnessWorkloadCompletionDisposition.REJECTED,
        ()
        if verified
        else (PilotHarnessWorkloadCompletionFailure.TASK_VALIDATION_FAILED,),
        JOB,
        STEP,
        "4" * 64,
        "5" * 64,
    )


@dataclass
class CompletionOperations:
    observed: PilotHarnessWorkloadCompletionResult = field(
        default_factory=completion_result
    )
    timeout: bool = False
    invalid_digest: bool = False
    liveness_error: bool = False
    events: list[str] = field(default_factory=list)

    def ensure_collector_alive(self, handle):
        self.events.append("collector-alive")
        if self.liveness_error:
            raise RuntimeError("collector identity changed")

    def capture(self, deployment, step_ready, workload_release, released):
        self.events.append("capture-completion")
        if self.timeout:
            raise PilotBarrierTimeoutError(
                record_type=BarrierRecordType.WORKLOAD_RELEASE,
                timeout_seconds=600,
                elapsed_seconds=600.0,
            )
        return CompletionCapture(self.observed)

    def seal(self, deployment, step_ready, workload_release, released, observed):
        self.events.append("seal-completion")
        return "not-a-digest" if self.invalid_digest else "6" * 64

    def stop_collector(self, handle):
        self.events.append("stop-collector")
        handle.stopped = True

    def clock(self):
        return NOW


def released_step(
    deployment: PilotHarnessDeploymentPlan,
) -> PilotHarnessStepCoordinationResult[Handle]:
    session = seeded_session(deployment)
    result = coordinate_pilot_harness_step_and_release_workload(
        deployment,
        ready(step=False),
        session,
        operations=Operations(observed=capture(running=True)),
    )
    assert result.phase is PilotHarnessPhase.WORKLOAD_RELEASED
    return result


def test_verified_workload_completion_is_sealed_and_keeps_collector_owned(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    operations = CompletionOperations()

    result = coordinate_pilot_harness_workload_completion(
        deployment,
        released,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.WORKLOAD_FINISHED
    assert result.collector_session is released.collector_session
    assert result.evidence_sha256 == "6" * 64
    assert not released.collector_session.handle.stopped
    assert operations.events == [
        "collector-alive",
        "capture-completion",
        "seal-completion",
        "collector-alive",
    ]
    record = read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
    assert record.phase is PilotHarnessPhase.WORKLOAD_FINISHED
    assert record.workload_completion_sha256 == "6" * 64
    assert record.step_verification_sha256 == STEP_EVIDENCE


def test_rejected_workload_completion_stops_without_claiming_finished(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    operations = CompletionOperations(observed=completion_result(verified=False))

    result = coordinate_pilot_harness_workload_completion(
        deployment,
        released,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert result.collector_session is None
    assert released.collector_session.handle.stopped
    assert operations.events[-1] == "stop-collector"
    assert "seal-completion" not in operations.events
    record = read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
    assert record.phase is PilotHarnessPhase.FAILED
    assert record.failure_code == "workload-completion-rejected"
    assert PilotHarnessPhase.WORKLOAD_FINISHED not in phases(deployment)


def test_workload_completion_timeout_stops_collector_and_records_timeout(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    operations = CompletionOperations(timeout=True)

    result = coordinate_pilot_harness_workload_completion(
        deployment,
        released,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.TIMED_OUT
    assert released.collector_session.handle.stopped
    assert phases(deployment)[-1] is PilotHarnessPhase.TIMED_OUT
    assert (
        read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
        .failure_code
        == "workload-completion-timeout"
    )


def test_invalid_completion_manifest_digest_fails_closed(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    operations = CompletionOperations(invalid_digest=True)

    result = coordinate_pilot_harness_workload_completion(
        deployment,
        released,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert released.collector_session.handle.stopped
    assert phases(deployment)[-1] is PilotHarnessPhase.FAILED


def test_initial_collector_liveness_failure_is_recorded_and_cleaned_up(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    operations = CompletionOperations(liveness_error=True)

    result = coordinate_pilot_harness_workload_completion(
        deployment,
        released,
        operations=operations,
    )

    assert result.phase is PilotHarnessPhase.FAILED
    assert released.collector_session.handle.stopped
    assert operations.events == ["collector-alive", "stop-collector"]
    record = read_pilot_harness_journal(deployment.evidence_root / "journal")[-1]
    assert record.failure_code == "workload-completion-collector-not-live"


def test_completion_coordinator_refuses_a_stale_released_result(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    released = released_step(deployment)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")
    stale = replace(released, evidence_sha256="7" * 64)

    with pytest.raises(PilotHarnessWorkloadCompletionCoordinatorError):
        coordinate_pilot_harness_workload_completion(
            deployment,
            stale,
            operations=CompletionOperations(),
        )

    assert read_pilot_harness_journal(deployment.evidence_root / "journal") == journal
