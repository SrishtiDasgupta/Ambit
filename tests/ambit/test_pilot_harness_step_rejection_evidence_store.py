from __future__ import annotations

import json
import stat
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_job_verification_linux import PilotHarnessCommandResult
from src.ambit.pilot_harness_step_verification import (
    PilotHarnessStepDisposition,
)
from src.ambit.pilot_harness_step_verification_linux import (
    collect_pilot_harness_linux_step_verification,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_harness_step_rejection_evidence_store import (
    PilotHarnessStepRejectionEvidenceAlreadyExistsError,
    PilotHarnessStepRejectionEvidenceStoreError,
    materialize_pilot_harness_step_rejection_evidence,
    verify_pilot_harness_step_rejection_evidence,
)


RUN = "pilot-step-rejection-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB = 14142
STEP = f"{JOB}.0"
UID = 39_200_065
JOB_PID = 19_001
STEP_PID = 19_101
JOB_START = 2_000_001
STEP_START = 2_000_101
JOB_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_batch/user/task_0"
STEP_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0"


def ready(kind: BarrierRecordType, *, node: str = NODE) -> PilotBarrierRecord:
    step = kind is BarrierRecordType.STEP_READY
    pid = STEP_PID if step else JOB_PID
    ticks = STEP_START if step else JOB_START
    return PilotBarrierRecord(
        RUN,
        NONCE,
        kind,
        datetime(2026, 10, 6, 12, tzinfo=timezone.utc),
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE if step else BarrierWriterRole.BATCH_GATE,
            node,
            BOOT,
            pid,
            ticks,
        ),
        BarrierSubjectIdentity(
            "white-lion",
            JOB,
            STEP if step else None,
            node,
            BOOT,
            pid,
            ticks,
            STEP_CGROUP if step else JOB_CGROUP,
            40_101 if step else 40_001,
        ),
    )


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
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
        "d" * 64,
        coordination,
        evidence,
        (NODE, "white-lion-node4"),
        artifacts,
        100,
        120,
        600,
    )


class FakeSystem:
    def __init__(self, state: str, scheduler_node: str = NODE) -> None:
        self.state = state
        self.scheduler_node = scheduler_node

    def hostname(self):
        return NODE

    def read_boot_id(self):
        return BOOT

    def run(self, argv, timeout_seconds):
        payload = json.dumps(
            {
                "steps": [
                    {
                        "cluster": "white-lion",
                        "id": STEP,
                        "nodes": self.scheduler_node,
                        "state": [self.state],
                    }
                ],
                "errors": [],
                "warnings": [],
            },
            separators=(",", ":"),
        ).encode() + b"\n"
        return PilotHarnessCommandResult(0, payload, b"")

    def read_process_uids(self, pid):
        if pid == STEP_PID:
            return f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
        return b"Uid:\t0\t0\t0\t0\n"

    def read_process_stat(self, pid):
        parent = STEP_PID - 34 if pid == STEP_PID else 777
        start = STEP_START if pid == STEP_PID else STEP_START - 34
        return (f"{pid} (gate) S {parent}" + " 0" * 17 + f" {start} 0\n").encode()

    def read_process_cgroup(self, pid):
        path = STEP_CGROUP if pid == STEP_PID else f"/system.slice/slurmstepd.scope/job_{JOB}/step_0"
        return f"0::{path}\n".encode()

    def read_cgroup_id(self, path):
        return 40_101 if path == STEP_CGROUP else 40_067

    def read_process_executable(self, pid):
        return b"/usr/sbin/slurmstepd"


def capture(
    state: str,
    *,
    step_record: PilotBarrierRecord | None = None,
    scheduler_node: str = NODE,
):
    return collect_pilot_harness_linux_step_verification(
        job_ready=ready(BarrierRecordType.JOB_READY),
        step_ready=step_record or ready(BarrierRecordType.STEP_READY),
        expected_cluster_name="white-lion",
        verified_job_uid=UID,
        scontrol_path=Path("/usr/bin/scontrol"),
        command_timeout_seconds=10,
        system=FakeSystem(state, scheduler_node),
    )


def test_complete_semantic_rejection_is_private_and_round_trips(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    rejected = capture("COMPLETED")
    assert rejected.result.disposition is PilotHarnessStepDisposition.REJECTED

    files = materialize_pilot_harness_step_rejection_evidence(
        deployment,
        ready(BarrierRecordType.JOB_READY),
        ready(BarrierRecordType.STEP_READY),
        rejected,
    )
    verified = verify_pilot_harness_step_rejection_evidence(
        deployment,
        ready(BarrierRecordType.JOB_READY),
        ready(BarrierRecordType.STEP_READY),
    )

    assert verified.capture == rejected
    assert len(verified.manifest_sha256) == 64
    assert stat.S_IMODE(files.directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o400 for path in files.evidence_files)
    assert files.manifest == files.evidence_files[-1]
    with pytest.raises(PilotHarnessStepRejectionEvidenceAlreadyExistsError):
        materialize_pilot_harness_step_rejection_evidence(
            deployment,
            ready(BarrierRecordType.JOB_READY),
            ready(BarrierRecordType.STEP_READY),
            rejected,
        )
    files.rejection.chmod(0o600)
    files.rejection.write_bytes(b"{}\n")
    files.rejection.chmod(0o400)
    with pytest.raises(PilotHarnessStepRejectionEvidenceStoreError):
        verify_pilot_harness_step_rejection_evidence(
            deployment,
            ready(BarrierRecordType.JOB_READY),
            ready(BarrierRecordType.STEP_READY),
        )


def test_rejection_store_refuses_verified_or_inconsistent_capture(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    verified = capture("RUNNING")
    rejected = capture("COMPLETED")

    for invalid in (
        verified,
        replace(rejected, command_argv=("/usr/bin/false",)),
        replace(rejected, command_stdout=b"{}\n"),
    ):
        with pytest.raises(PilotHarnessStepRejectionEvidenceStoreError):
            materialize_pilot_harness_step_rejection_evidence(
                deployment,
                ready(BarrierRecordType.JOB_READY),
                ready(BarrierRecordType.STEP_READY),
                invalid,
            )
        assert not (deployment.evidence_root / "step-rejection").exists()


def test_remote_node_claim_is_preserved_without_fake_process_evidence(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    claimed = ready(BarrierRecordType.STEP_READY, node="white-lion-node4")
    rejected = capture(
        "RUNNING", step_record=claimed, scheduler_node="white-lion-node4"
    )

    assert rejected.process is None
    files = materialize_pilot_harness_step_rejection_evidence(
        deployment,
        ready(BarrierRecordType.JOB_READY),
        claimed,
        rejected,
    )
    verified = verify_pilot_harness_step_rejection_evidence(
        deployment,
        ready(BarrierRecordType.JOB_READY),
        claimed,
    )

    assert verified.capture == rejected
    assert not (files.directory / "process-status.txt").exists()


def test_step_rejection_store_is_public() -> None:
    from src.ambit import storage

    assert "materialize_pilot_harness_step_rejection_evidence" in storage.__all__
    assert "verify_pilot_harness_step_rejection_evidence" in storage.__all__
