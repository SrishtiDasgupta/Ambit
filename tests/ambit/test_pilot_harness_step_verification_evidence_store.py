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
from src.ambit.storage.pilot_harness_step_verification_evidence_store import (
    PilotHarnessStepVerificationEvidenceAlreadyExistsError,
    PilotHarnessStepVerificationEvidenceStoreError,
    materialize_pilot_harness_step_verification_evidence,
    verify_pilot_harness_step_verification_evidence,
)


RUN_ID = "pilot-step-evidence-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB_ID = 14142
STEP_ID = f"{JOB_ID}.0"
UID = 39_200_065
JOB_PID = 19_001
STEP_PID = 19_101
PARENT_PID = 19_067
JOB_START = 2_000_001
STEP_START = 2_000_101
PARENT_START = 2_000_067
JOB_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_batch/user/task_0"
STEP_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0/user/task_0"
JOB_CGROUP_ID = 40_001
STEP_CGROUP_ID = 40_101
PARENT_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0"
PARENT_CGROUP_ID = 40_067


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
        RUN_ID,
        NONCE,
        "white-lion",
        UID,
        Path("/opt/ambit/batch.json"),
        "d" * 64,
        coordination,
        evidence,
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def record(kind: BarrierRecordType) -> PilotBarrierRecord:
    is_step = kind is BarrierRecordType.STEP_READY
    pid = STEP_PID if is_step else JOB_PID
    ticks = STEP_START if is_step else JOB_START
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        kind,
        datetime(2026, 10, 6, 12, tzinfo=timezone.utc),
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE if is_step else BarrierWriterRole.BATCH_GATE,
            NODE,
            BOOT,
            pid,
            ticks,
        ),
        BarrierSubjectIdentity(
            "white-lion",
            JOB_ID,
            STEP_ID if is_step else None,
            NODE,
            BOOT,
            pid,
            ticks,
            STEP_CGROUP if is_step else JOB_CGROUP,
            STEP_CGROUP_ID if is_step else JOB_CGROUP_ID,
        ),
    )


def payload() -> bytes:
    return json.dumps(
        {
            "steps": [
                {
                    "cluster": "white-lion",
                    "id": STEP_ID,
                    "nodes": NODE,
                    "state": ["RUNNING"],
                }
            ],
            "errors": [],
            "warnings": [],
        },
        separators=(",", ":"),
    ).encode() + b"\n"


class FakeSystem:
    def hostname(self):
        return NODE

    def read_boot_id(self):
        return BOOT

    def run(self, argv, timeout_seconds):
        return PilotHarnessCommandResult(0, payload(), b"")

    def read_process_uids(self, pid):
        if pid == STEP_PID:
            return f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
        return b"Uid:\t0\t0\t0\t0\n"

    def read_process_stat(self, pid):
        parent = PARENT_PID if pid == STEP_PID else 777
        start = STEP_START if pid == STEP_PID else PARENT_START
        return (
            f"{pid} (gate) S {parent}" + " 0" * 17 + f" {start} 0\n"
        ).encode()

    def read_process_cgroup(self, pid):
        path = STEP_CGROUP if pid == STEP_PID else PARENT_CGROUP
        return f"0::{path}\n".encode()

    def read_cgroup_id(self, path):
        return STEP_CGROUP_ID if path == STEP_CGROUP else PARENT_CGROUP_ID

    def read_process_executable(self, pid):
        assert pid == PARENT_PID
        return b"/usr/sbin/slurmstepd"


def capture():
    return collect_pilot_harness_linux_step_verification(
        job_ready=record(BarrierRecordType.JOB_READY),
        step_ready=record(BarrierRecordType.STEP_READY),
        expected_cluster_name="white-lion",
        verified_job_uid=UID,
        scontrol_path=Path("/usr/bin/scontrol"),
        command_timeout_seconds=10,
        system=FakeSystem(),
    )


def test_step_evidence_is_private_manifest_last_and_reloads_exactly(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    observed = capture()

    files = materialize_pilot_harness_step_verification_evidence(
        deployment,
        record(BarrierRecordType.JOB_READY),
        record(BarrierRecordType.STEP_READY),
        observed,
    )
    verified = verify_pilot_harness_step_verification_evidence(
        deployment,
        record(BarrierRecordType.JOB_READY),
        record(BarrierRecordType.STEP_READY),
    )

    assert verified.capture == observed
    assert len(verified.manifest_sha256) == 64
    assert stat.S_IMODE(files.directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o400 for path in files.evidence_files)
    assert files.evidence_files[-1].name == "step-verification-manifest.json"
    with pytest.raises(PilotHarnessStepVerificationEvidenceAlreadyExistsError):
        materialize_pilot_harness_step_verification_evidence(
            deployment,
            record(BarrierRecordType.JOB_READY),
            record(BarrierRecordType.STEP_READY),
            observed,
        )


def test_step_store_rejects_unbound_or_internally_inconsistent_capture(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    observed = capture()

    for changed in (
        replace(observed, command_argv=("/usr/bin/false",)),
        replace(observed, command_stdout=b"{}\n"),
        replace(observed, parent_identity=None),
        replace(
            observed,
            process=replace(observed.process, cgroup_id=STEP_CGROUP_ID + 1),
        ),
    ):
        with pytest.raises(PilotHarnessStepVerificationEvidenceStoreError):
            materialize_pilot_harness_step_verification_evidence(
                deployment,
                record(BarrierRecordType.JOB_READY),
                record(BarrierRecordType.STEP_READY),
                changed,
            )
        assert not (deployment.evidence_root / "step-verification").exists()


def test_step_parent_raw_evidence_is_manifest_bound(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_step_verification_evidence(
        deployment,
        record(BarrierRecordType.JOB_READY),
        record(BarrierRecordType.STEP_READY),
        capture(),
    )
    files.parent_executable_target.chmod(0o600)
    files.parent_executable_target.write_bytes(b"/changed")
    files.parent_executable_target.chmod(0o400)
    with pytest.raises(PilotHarnessStepVerificationEvidenceStoreError):
        verify_pilot_harness_step_verification_evidence(
            deployment,
            record(BarrierRecordType.JOB_READY),
            record(BarrierRecordType.STEP_READY),
        )


def test_step_storage_contract_is_public() -> None:
    from src.ambit import storage

    assert "materialize_pilot_harness_step_verification_evidence" in storage.__all__
    assert "verify_pilot_harness_step_verification_evidence" in storage.__all__
