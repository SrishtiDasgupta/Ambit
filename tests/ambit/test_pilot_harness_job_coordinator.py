from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_barrier_wait import PilotBarrierTimeoutError
from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_job_coordinator import (
    DefaultPilotHarnessJobCoordinatorOperations,
    PilotHarnessJobCoordinatorError,
    PilotHarnessRuntimeIdentity,
    run_pilot_harness_job_verification,
)
from src.ambit.pilot_harness_job_verification import (
    PilotHarnessJobProcessObservation,
    PilotHarnessJobSchedulerObservation,
    evaluate_pilot_harness_job,
)
from src.ambit.pilot_harness_job_verification_linux import (
    PilotHarnessJobObservationFailureAttempt,
    PilotHarnessJobObservationFailureCode,
    PilotHarnessJobLinuxObservationError,
    PilotHarnessLinuxJobVerificationCapture,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase
from src.ambit.storage.pilot_harness_journal_store import (
    read_pilot_harness_journal,
)
from src.ambit.storage.pilot_harness_preflight_evidence_store import (
    PilotHarnessPreflightEvidenceStoreError,
)


RUN_ID = "pilot-coordinator-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
JOB_ID = 14130
UID = 39_200_065
NODE = "white-lion-node3"
OTHER_NODE = "white-lion-node4"
PID = 17_001
START = 987_654
CGROUP = "/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0"
CGROUP_ID = 20_273
MANIFEST = "e" * 64
FAILURE_MANIFEST = "f" * 64


def ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(
        BarrierWriterRole.BATCH_GATE, NODE, BOOT, PID, START
    )
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.JOB_READY,
        datetime(2026, 10, 5, 17, tzinfo=timezone.utc),
        writer,
        BarrierSubjectIdentity(
            "white-lion", JOB_ID, None, NODE, BOOT, PID, START, CGROUP, CGROUP_ID
        ),
    )


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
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
        RUN_ID,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch-plan.json"),
        "c" * 64,
        tmp_path / "coordination",
        evidence,
        (NODE, OTHER_NODE),
        artifacts,
        100,
        120,
        600,
    )


def capture(local_node: str, *, rejected: bool = False) -> PilotHarnessLinuxJobVerificationCapture:
    scheduler = PilotHarnessJobSchedulerObservation(
        "white-lion",
        JOB_ID,
        UID + 1 if rejected else UID,
        (NODE,),
        ("RUNNING",),
    )
    process = None
    status = before = cgroup = after = None
    if local_node == NODE:
        process = PilotHarnessJobProcessObservation(
            PID, (UID,) * 4, START, CGROUP, CGROUP_ID
        )
        status = f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
        before = after = (
            f"{PID} (gate) S" + " 0" * 18 + f" {START} 0\n"
        ).encode()
        cgroup = f"0::{CGROUP}\n".encode()
    result = evaluate_pilot_harness_job(
        ready=ready(),
        scheduler=scheduler,
        process=process,
        expected_cluster_name="white-lion",
        expected_submitter_uid=UID,
        eligible_nodes=(NODE, OTHER_NODE),
        local_node_name=local_node,
        local_boot_id=BOOT,
    )
    stdout = json.dumps(
        {
            "jobs": [{
                "cluster": scheduler.cluster_name,
                "job_id": scheduler.job_id,
                "user_id": scheduler.user_id,
                "nodes": NODE,
                "job_state": ["RUNNING"],
            }],
            "errors": [],
            "warnings": [],
        },
        separators=(",", ":"),
    ).encode() + b"\n"
    return PilotHarnessLinuxJobVerificationCapture(
        local_node,
        BOOT,
        ("/usr/bin/scontrol", "--json", "show", "job", str(JOB_ID)),
        stdout,
        b"",
        scheduler,
        process,
        status,
        before,
        cgroup,
        after,
        result,
    )


@dataclass
class FakeOperations:
    local_node: str = NODE
    observed_capture: PilotHarnessLinuxJobVerificationCapture | None = None
    wait_error: BaseException | None = None
    collect_error: BaseException | None = None
    sealed: list[PilotHarnessLinuxJobVerificationCapture] = field(default_factory=list)
    sealed_failures: list[PilotHarnessJobObservationFailureAttempt] = field(default_factory=list)
    now: datetime = datetime(2026, 10, 5, 17, 1, tzinfo=timezone.utc)
    preflight_checks: int = 0
    preflight_error: BaseException | None = None

    def verify_preflight(self, deployment: PilotHarnessDeploymentPlan) -> None:
        self.preflight_checks += 1
        if self.preflight_error is not None:
            raise self.preflight_error

    def identity(self) -> PilotHarnessRuntimeIdentity:
        return PilotHarnessRuntimeIdentity(self.local_node, BOOT, 9_001, 123_456)

    def clock(self) -> datetime:
        current = self.now
        self.now += timedelta(microseconds=1)
        return current

    def wait_ready(self, deployment: PilotHarnessDeploymentPlan) -> PilotBarrierRecord:
        if self.wait_error is not None:
            raise self.wait_error
        return ready()

    def collect(
        self,
        deployment: PilotHarnessDeploymentPlan,
        record: PilotBarrierRecord,
    ) -> PilotHarnessLinuxJobVerificationCapture:
        if self.collect_error is not None:
            raise self.collect_error
        return self.observed_capture or capture(self.local_node)

    def seal(
        self,
        deployment: PilotHarnessDeploymentPlan,
        record: PilotBarrierRecord,
        observed: PilotHarnessLinuxJobVerificationCapture,
    ) -> str:
        self.sealed.append(observed)
        return MANIFEST

    def seal_failure(
        self,
        deployment: PilotHarnessDeploymentPlan,
        record: PilotBarrierRecord,
        attempt: PilotHarnessJobObservationFailureAttempt,
    ) -> str:
        self.sealed_failures.append(attempt)
        return FAILURE_MANIFEST


def test_allocated_node_seals_before_job_verified_transition(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    operations = FakeOperations()

    phase = run_pilot_harness_job_verification(deployment, operations=operations)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert phase is PilotHarnessPhase.JOB_VERIFIED
    assert [record.phase for record in journal] == [
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.JOB_VERIFIED,
    ]
    assert journal[-1].job_verification_sha256 == MANIFEST
    assert journal[-1].verified_job_uid == UID
    assert operations.sealed == [capture(NODE)]
    assert operations.preflight_checks == 1


def test_other_node_seals_before_not_allocated_and_exits(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    operations = FakeOperations(local_node=OTHER_NODE)

    phase = run_pilot_harness_job_verification(deployment, operations=operations)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert phase is PilotHarnessPhase.NOT_ALLOCATED
    assert [record.phase for record in journal] == [
        PilotHarnessPhase.STARTED,
        PilotHarnessPhase.NOT_ALLOCATED,
    ]
    assert journal[-1].job_verification_sha256 == MANIFEST
    assert journal[-1].verified_job_uid is None


def test_rejected_completed_capture_is_sealed_then_journaled_failed(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    rejected = capture(NODE, rejected=True)
    operations = FakeOperations(observed_capture=rejected)

    phase = run_pilot_harness_job_verification(deployment, operations=operations)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert phase is PilotHarnessPhase.FAILED
    assert journal[-1].failure_code == "job-verification-rejected"
    assert journal[-1].job_verification_sha256 == MANIFEST
    assert operations.sealed == [rejected]


def test_job_ready_timeout_is_terminal_and_never_seals(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    timeout = PilotBarrierTimeoutError(
        record_type=BarrierRecordType.JOB_READY,
        timeout_seconds=120,
        elapsed_seconds=120.0,
    )
    operations = FakeOperations(wait_error=timeout)

    phase = run_pilot_harness_job_verification(deployment, operations=operations)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert phase is PilotHarnessPhase.TIMED_OUT
    assert journal[-1].failure_code == "job-ready-timeout"
    assert journal[-1].job_verification_sha256 is None
    assert operations.sealed == []


def test_observation_failure_is_terminal_and_never_claims_verification(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    attempt = PilotHarnessJobObservationFailureAttempt(
        NODE,
        BOOT,
        ("/usr/bin/scontrol", "--json", "show", "job", str(JOB_ID)),
        1,
        b"",
        b"failed",
        None,
        None,
        None,
        None,
        PilotHarnessJobObservationFailureCode.SCONTROL_EXIT_NONZERO,
    )
    operations = FakeOperations(collect_error=PilotHarnessJobLinuxObservationError(
        "malformed source", attempt=attempt
    ))

    phase = run_pilot_harness_job_verification(deployment, operations=operations)
    journal = read_pilot_harness_journal(deployment.evidence_root / "journal")

    assert phase is PilotHarnessPhase.FAILED
    assert journal[-1].failure_code == "job-observation-failed"
    assert journal[-1].job_verification_sha256 is None
    assert journal[-1].failure_evidence_sha256 == FAILURE_MANIFEST
    assert operations.sealed == []
    assert operations.sealed_failures == [attempt]


def test_existing_journal_is_never_reused(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    (deployment.evidence_root / "journal").mkdir(mode=0o700)

    with pytest.raises(PilotHarnessJobCoordinatorError, match="already exists"):
        run_pilot_harness_job_verification(
            deployment,
            operations=FakeOperations(),
        )


def test_invalid_preflight_is_reported_as_a_coordinator_bootstrap_error(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    operations = FakeOperations(
        preflight_error=PilotHarnessPreflightEvidenceStoreError(
            "sealed preflight is invalid"
        )
    )

    with pytest.raises(PilotHarnessJobCoordinatorError, match="preflight"):
        run_pilot_harness_job_verification(
            deployment,
            operations=operations,
        )

    assert not (deployment.evidence_root / "journal").exists()


def test_default_wait_uses_the_deployment_plan_timing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deployment = plan(tmp_path)
    observed: dict[str, object] = {}

    def wait(root: Path, **values: object) -> PilotBarrierRecord:
        observed["root"] = root
        observed.update(values)
        return ready()

    monkeypatch.setattr(
        "src.ambit.pilot_harness_job_coordinator.wait_for_pilot_barrier_record",
        wait,
    )

    record = DefaultPilotHarnessJobCoordinatorOperations().wait_ready(deployment)

    assert record == ready()
    assert observed["root"] == deployment.coordination_root
    assert observed["timeout_seconds"] == deployment.job_ready_timeout_seconds
    assert observed["poll_interval_seconds"] == 0.1


def test_job_coordinator_contract_is_public() -> None:
    import src.ambit as ambit

    assert ambit.run_pilot_harness_job_verification is run_pilot_harness_job_verification
    assert "run_pilot_harness_job_verification" in ambit.__all__
