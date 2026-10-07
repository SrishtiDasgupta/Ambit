from __future__ import annotations

import json
import os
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
from src.ambit.pilot_harness_job_verification import (
    PilotHarnessJobProcessObservation,
    PilotHarnessJobSchedulerObservation,
    evaluate_pilot_harness_job,
)
from src.ambit.pilot_harness_job_verification_linux import (
    PilotHarnessLinuxJobVerificationCapture,
)
from src.ambit.pilot_parent_identity_linux import (
    PilotParentIdentityCapture,
    PilotParentProcessObservation,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_harness_job_verification_evidence_store import (
    PilotHarnessJobVerificationEvidenceAlreadyExistsError,
    PilotHarnessJobVerificationEvidenceStoreError,
    materialize_pilot_harness_job_verification_evidence,
    verify_pilot_harness_job_verification_evidence,
)


RUN_ID = "pilot-job-evidence-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
JOB_ID = 14130
UID = 39_200_065
NODE = "white-lion-node3"
OTHER_NODE = "white-lion-node4"
PID = 17_001
PARENT_PID = 16_947
PARENT_START_TICKS = 987_600
START_TICKS = 987_654
CGROUP_PATH = "/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0"
CGROUP_ID = 20_273
SHA = "b" * 64


def ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(
        BarrierWriterRole.BATCH_GATE, NODE, BOOT, PID, START_TICKS
    )
    subject = BarrierSubjectIdentity(
        "white-lion", JOB_ID, None, NODE, BOOT, PID, START_TICKS,
        CGROUP_PATH, CGROUP_ID,
    )
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.JOB_READY,
        datetime(2026, 10, 5, 16, tzinfo=timezone.utc),
        writer,
        subject,
    )


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    root = tmp_path / "node-evidence"
    root.mkdir(mode=0o700)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role=role,
            path=(
                Path("/usr/bin/scontrol")
                if role is PilotHarnessArtifactRole.SCONTROL
                else Path("/opt/ambit") / role.value
            ),
            sha256=SHA,
            mode=(0o400 if role is PilotHarnessArtifactRole.BPF_OBJECT else 0o500),
        )
        for role in PilotHarnessArtifactRole
    )
    return PilotHarnessDeploymentPlan(
        run_id=RUN_ID,
        nonce=NONCE,
        cluster_name="white-lion",
        expected_submitter_uid=UID,
        batch_plan_path=Path("/opt/ambit/batch-plan.json"),
        batch_plan_sha256="c" * 64,
        coordination_root=tmp_path / "coordination",
        evidence_root=root,
        eligible_nodes=(NODE, OTHER_NODE),
        artifacts=artifacts,
        poll_interval_milliseconds=100,
        job_ready_timeout_seconds=120,
        workflow_timeout_seconds=600,
    )


def scheduler_stdout() -> bytes:
    return json.dumps(
        {
            "jobs": [{
                "cluster": "white-lion",
                "job_id": JOB_ID,
                "user_id": UID,
                "nodes": NODE,
                "job_state": ["RUNNING"],
            }],
            "errors": [],
            "warnings": [],
        },
        separators=(",", ":"),
    ).encode() + b"\n"


def stat_bytes(start_ticks: int = START_TICKS) -> bytes:
    return (
        f"{PID} (ambit-pilot-gate) S {PARENT_PID}"
        + " 0" * 17
        + f" {start_ticks} 0\n"
    ).encode()


def parent_capture() -> PilotParentIdentityCapture:
    parent_stat = (
        f"{PARENT_PID} (slurmstepd) S 777"
        + " 0" * 17
        + f" {PARENT_START_TICKS} 0\n"
    ).encode()
    parent_status = b"Name:\tslurmstepd\nUid:\t0\t0\t0\t0\n"
    parent_cgroup = b"0::/system.slice/slurmstepd.scope/job_14130/step_batch\n"
    executable = b"/usr/sbin/slurmstepd"
    observation = PilotParentProcessObservation(
        PID, START_TICKS, PARENT_PID, 777, PARENT_START_TICKS, (0, 0, 0, 0),
        "/system.slice/slurmstepd.scope/job_14130/step_batch", 20_247,
        executable,
    )
    return PilotParentIdentityCapture(
        observation, parent_status, parent_stat, parent_cgroup, executable,
        parent_stat,
    )


def capture(*, local_node: str = NODE) -> PilotHarnessLinuxJobVerificationCapture:
    scheduler = PilotHarnessJobSchedulerObservation(
        "white-lion", JOB_ID, UID, (NODE,), ("RUNNING",)
    )
    process = None
    status = before = cgroup = after = None
    if local_node == NODE:
        process = PilotHarnessJobProcessObservation(
            PID, (UID,) * 4, START_TICKS, CGROUP_PATH, CGROUP_ID
        )
        status = f"Name:\tgate\nUid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
        before = stat_bytes()
        cgroup = f"0::{CGROUP_PATH}\n".encode()
        after = stat_bytes()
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
    return PilotHarnessLinuxJobVerificationCapture(
        local_node_name=local_node,
        local_boot_id=BOOT,
        command_argv=("/usr/bin/scontrol", "--json", "show", "job", str(JOB_ID)),
        command_stdout=scheduler_stdout(),
        command_stderr=b"",
        scheduler=scheduler,
        process=process,
        process_status=status,
        process_stat_before=before,
        process_cgroup=cgroup,
        process_stat_after=after,
        result=result,
        parent_identity=parent_capture() if process is not None else None,
    )


def test_allocated_evidence_is_private_manifest_last_and_independently_verified(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_job_verification_evidence(
        deployment, ready(), capture()
    )

    assert files.directory.name == "job-verification"
    assert [path.name for path in files.evidence_files] == [
        "job-ready.json",
        "scontrol.stdout.json",
        "scontrol.stderr",
        "process-status.txt",
        "process-stat-before.txt",
        "process-cgroup.txt",
        "process-stat-after.txt",
        "parent-status.txt",
        "parent-stat-before.txt",
        "parent-cgroup.txt",
        "parent-executable-target.bin",
        "parent-stat-after.txt",
        "job-verification.json",
        "job-verification-manifest.json",
    ]
    assert stat.S_IMODE(files.directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o400 for path in files.evidence_files)

    verified = verify_pilot_harness_job_verification_evidence(
        deployment, ready()
    )
    assert verified.capture == capture()
    assert len(verified.manifest_sha256) == 64
    assert not list(files.directory.glob(".*.partial"))


def test_non_allocated_evidence_has_no_fake_process_files(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_job_verification_evidence(
        deployment, ready(), capture(local_node=OTHER_NODE)
    )

    assert [path.name for path in files.evidence_files] == [
        "job-ready.json",
        "scontrol.stdout.json",
        "scontrol.stderr",
        "job-verification.json",
        "job-verification-manifest.json",
    ]
    verified = verify_pilot_harness_job_verification_evidence(deployment, ready())
    assert verified.capture.process is None


@pytest.mark.parametrize("mutation", ("content", "mode", "symlink"))
def test_verifier_rejects_changed_or_unsafe_evidence(
    tmp_path: Path,
    mutation: str,
) -> None:
    deployment = plan(tmp_path)
    files = materialize_pilot_harness_job_verification_evidence(
        deployment, ready(), capture()
    )
    target = files.command_stdout
    if mutation == "content":
        target.chmod(0o600)
        target.write_bytes(b"{}\n")
        target.chmod(0o400)
    elif mutation == "mode":
        target.chmod(0o600)
    else:
        target.unlink()
        target.symlink_to(files.command_stderr)

    with pytest.raises(PilotHarnessJobVerificationEvidenceStoreError):
        verify_pilot_harness_job_verification_evidence(deployment, ready())


def test_existing_directory_is_never_reused(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    materialize_pilot_harness_job_verification_evidence(
        deployment, ready(), capture()
    )

    with pytest.raises(PilotHarnessJobVerificationEvidenceAlreadyExistsError):
        materialize_pilot_harness_job_verification_evidence(
            deployment, ready(), capture()
        )


def test_inconsistent_typed_or_raw_capture_fails_before_publication(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    inconsistent = replace(capture(), command_stdout=b'{"jobs":[]}\n')

    with pytest.raises(PilotHarnessJobVerificationEvidenceStoreError):
        materialize_pilot_harness_job_verification_evidence(
            deployment, ready(), inconsistent
        )
    assert not (deployment.evidence_root / "job-verification").exists()


def test_parent_identity_is_mandatory_and_manifest_bound(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    without_parent = replace(capture(), parent_identity=None)
    with pytest.raises(PilotHarnessJobVerificationEvidenceStoreError):
        materialize_pilot_harness_job_verification_evidence(
            deployment, ready(), without_parent
        )
    assert not (deployment.evidence_root / "job-verification").exists()

    files = materialize_pilot_harness_job_verification_evidence(
        deployment, ready(), capture()
    )
    assert files.parent_stat_before is not None
    files.parent_stat_before.chmod(0o600)
    files.parent_stat_before.write_bytes(b"changed\n")
    files.parent_stat_before.chmod(0o400)
    with pytest.raises(PilotHarnessJobVerificationEvidenceStoreError):
        verify_pilot_harness_job_verification_evidence(deployment, ready())


def test_job_verification_evidence_store_is_public() -> None:
    from src.ambit import storage

    assert (
        storage.materialize_pilot_harness_job_verification_evidence
        is materialize_pilot_harness_job_verification_evidence
    )
    assert "verify_pilot_harness_job_verification_evidence" in storage.__all__
