from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_job_verification_linux import (
    PilotHarnessJobObservationFailureAttempt,
    PilotHarnessJobObservationFailureCode,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_harness_job_failure_evidence_store import (
    PilotHarnessJobFailureEvidenceAlreadyExistsError,
    PilotHarnessJobFailureEvidenceStoreError,
    materialize_pilot_harness_job_failure_evidence,
    verify_pilot_harness_job_failure_evidence,
)


RUN = "pilot-failure-evidence-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
UID = 39_200_065
JOB = 14130
PID = 17001
START = 987654
CGROUP = "/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0"


def ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(BarrierWriterRole.BATCH_GATE, NODE, BOOT, PID, START)
    subject = BarrierSubjectIdentity("white-lion", JOB, None, NODE, BOOT, PID, START, CGROUP, 20273)
    return PilotBarrierRecord(RUN, NONCE, BarrierRecordType.JOB_READY, datetime(2026, 10, 5, 18, tzinfo=timezone.utc), writer, subject)


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/usr/bin/scontrol") if role is PilotHarnessArtifactRole.SCONTROL else Path("/opt/ambit") / role.value,
            "b" * 64,
            0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500,
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(RUN, NONCE, "white-lion", UID, Path("/opt/ambit/batch-plan.json"), "c" * 64, tmp_path / "coordination", root, (NODE,), artifacts, 100, 120, 600)


def attempt(*, process: bool = False) -> PilotHarnessJobObservationFailureAttempt:
    before = (f"{PID} (gate) S" + " 0" * 18 + f" {START} 0\n").encode()
    after = (f"{PID} (gate) S" + " 0" * 18 + f" {START + 1} 0\n").encode()
    return PilotHarnessJobObservationFailureAttempt(
        NODE,
        BOOT,
        ("/usr/bin/scontrol", "--json", "show", "job", str(JOB)),
        0 if process else 1,
        b'{"jobs":[]}\n' if not process else b'{"jobs":[{}]}\n',
        b"failed" if not process else b"",
        f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode() if process else None,
        before if process else None,
        f"0::{CGROUP}\n".encode() if process else None,
        after if process else None,
        PilotHarnessJobObservationFailureCode.PROCESS_CHANGED if process else PilotHarnessJobObservationFailureCode.SCONTROL_EXIT_NONZERO,
    )


@pytest.mark.parametrize("with_process", (False, True))
def test_failure_attempt_is_manifest_last_and_round_trips(tmp_path: Path, with_process: bool) -> None:
    deployment = plan(tmp_path)
    source = attempt(process=with_process)
    files = materialize_pilot_harness_job_failure_evidence(deployment, ready(), source)
    verified = verify_pilot_harness_job_failure_evidence(deployment, ready())

    assert verified.attempt == source
    assert len(verified.manifest_sha256) == 64
    assert files.manifest.name == "job-observation-failure-manifest.json"
    assert files.manifest == files.evidence_files[-1]
    assert not list(files.directory.glob(".*.partial"))


def test_failure_evidence_is_no_replace_and_tamper_evident(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_job_failure_evidence(deployment, ready(), attempt())
    with pytest.raises(PilotHarnessJobFailureEvidenceAlreadyExistsError):
        materialize_pilot_harness_job_failure_evidence(deployment, ready(), attempt())

    files.command_stderr.chmod(0o600)
    files.command_stderr.write_bytes(b"changed")
    files.command_stderr.chmod(0o400)
    with pytest.raises(PilotHarnessJobFailureEvidenceStoreError):
        verify_pilot_harness_job_failure_evidence(deployment, ready())


def test_failure_store_is_public() -> None:
    from src.ambit import storage

    assert storage.materialize_pilot_harness_job_failure_evidence is materialize_pilot_harness_job_failure_evidence
    assert "verify_pilot_harness_job_failure_evidence" in storage.__all__
