from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from src.ambit.pilot_harness_step_verification_linux import (
    PilotHarnessStepObservationFailureAttempt,
    PilotHarnessStepObservationFailureCode,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_harness_step_failure_evidence_store import (
    PilotHarnessStepFailureEvidenceAlreadyExistsError,
    PilotHarnessStepFailureEvidenceStoreError,
    materialize_pilot_harness_step_failure_evidence,
    verify_pilot_harness_step_failure_evidence,
)


RUN = "pilot-step-failure-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
UID = 39_200_065
JOB = 14142
STEP = f"{JOB}.0"
PID = 19_101
START = 2_000_101
CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0"


def step_ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(
        BarrierWriterRole.STEP_GATE, NODE, BOOT, PID, START
    )
    subject = BarrierSubjectIdentity(
        "white-lion", JOB, STEP, NODE, BOOT, PID, START, CGROUP, 40_101
    )
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY,
        datetime(2026, 10, 6, 12, tzinfo=timezone.utc),
        writer,
        subject,
    )


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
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
        Path("/opt/ambit/batch-plan.json"),
        "c" * 64,
        tmp_path / "coordination",
        root,
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def attempt(*, process_changed: bool = False) -> PilotHarnessStepObservationFailureAttempt:
    before = (f"{PID} (gate) S" + " 0" * 18 + f" {START} 0\n").encode()
    after = (f"{PID} (gate) S" + " 0" * 18 + f" {START + 1} 0\n").encode()
    return PilotHarnessStepObservationFailureAttempt(
        NODE,
        BOOT,
        ("/usr/bin/scontrol", "--json", "show", "step", STEP),
        0 if process_changed else 1,
        b'{"steps":[{}]}\n' if process_changed else b"",
        b"" if process_changed else b"failed",
        f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
        if process_changed
        else None,
        before if process_changed else None,
        f"0::{CGROUP}\n".encode() if process_changed else None,
        after if process_changed else None,
        PilotHarnessStepObservationFailureCode.PROCESS_CHANGED
        if process_changed
        else PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO,
    )


@pytest.mark.parametrize("with_process", (False, True))
def test_step_failure_attempt_is_manifest_last_and_round_trips(
    tmp_path: Path, with_process: bool
) -> None:
    deployment = plan(tmp_path)
    source = attempt(process_changed=with_process)

    files = materialize_pilot_harness_step_failure_evidence(
        deployment, step_ready(), source
    )
    verified = verify_pilot_harness_step_failure_evidence(
        deployment, step_ready()
    )

    assert verified.attempt == source
    assert len(verified.manifest_sha256) == 64
    assert files.manifest == files.evidence_files[-1]
    assert not list(files.directory.glob(".*.partial"))


def test_step_failure_evidence_is_no_replace_and_tamper_evident(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_step_failure_evidence(
        deployment, step_ready(), attempt()
    )
    with pytest.raises(PilotHarnessStepFailureEvidenceAlreadyExistsError):
        materialize_pilot_harness_step_failure_evidence(
            deployment, step_ready(), attempt()
        )

    files.command_stderr.chmod(0o600)
    files.command_stderr.write_bytes(b"changed")
    files.command_stderr.chmod(0o400)
    with pytest.raises(PilotHarnessStepFailureEvidenceStoreError):
        verify_pilot_harness_step_failure_evidence(deployment, step_ready())


def test_step_failure_store_is_public() -> None:
    from src.ambit import storage

    assert "materialize_pilot_harness_step_failure_evidence" in storage.__all__
    assert "verify_pilot_harness_step_failure_evidence" in storage.__all__
