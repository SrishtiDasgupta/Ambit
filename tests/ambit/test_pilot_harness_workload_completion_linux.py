from __future__ import annotations

import json
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_workload_completion import (
    PilotHarnessWorkloadCompletionDisposition,
    PilotHarnessWorkloadCompletionFailure,
)
from src.ambit.pilot_harness_workload_completion_linux import (
    collect_pilot_harness_linux_workload_completion,
    collect_pilot_harness_linux_workload_completion_with_retry,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT,
    PILOT_CSV_SUMMARY_INPUT,
)
from src.ambit.schemas.pilot_harness import PilotHarnessPhase, PilotHarnessTransition
from src.ambit.slurm_snapshot_collector import SlurmCommandResult
from src.ambit.storage.pilot_harness_workload_completion_evidence_store import (
    PilotHarnessWorkloadCompletionEvidenceStoreError,
    materialize_pilot_harness_workload_completion_evidence,
    verify_pilot_harness_workload_completion_evidence,
)


NOW = datetime(2026, 10, 6, 14, tzinfo=timezone.utc)
RUN = "pilot-linux-completion-001"
NONCE = "a" * 64
NODE = "white-lion-node3"
BOOT = "292742ba-1227-4ef5-972e-12856c2032cd"
JOB = 14131
STEP = f"{JOB}.0"
UID = 39_200_065


def plan(tmp_path: Path) -> PilotHarnessDeploymentPlan:
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    artifacts = tuple(
        PilotHarnessArtifactBinding(
            role,
            Path("/usr/bin/sacct")
            if role is PilotHarnessArtifactRole.SACCT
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
        tmp_path / "coordination",
        evidence,
        (NODE,),
        artifacts,
        100,
        120,
        600,
    )


def subject() -> BarrierSubjectIdentity:
    return BarrierSubjectIdentity(
        "white-lion",
        JOB,
        STEP,
        NODE,
        BOOT,
        52_101,
        88_101,
        f"/system.slice/slurmstepd.scope/job_{JOB}/step_0/user/task_0",
        44_101,
    )


def ready() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.STEP_READY,
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.STEP_GATE, NODE, BOOT, 52_101, 88_101
        ),
        subject(),
    )


def release() -> PilotBarrierRecord:
    return PilotBarrierRecord(
        RUN,
        NONCE,
        BarrierRecordType.WORKLOAD_RELEASE,
        NOW,
        BarrierWriterIdentity(
            BarrierWriterRole.ADMIN_HARNESS, NODE, BOOT, 40_101, 77_101
        ),
        subject(),
        workload_binding=BarrierWorkloadBinding(
            "d" * 64, ("/usr/bin/apptainer", "exec", "/opt/ambit/pilot.sif")
        ),
    )


def transition(deployment: PilotHarnessDeploymentPlan) -> PilotHarnessTransition:
    return PilotHarnessTransition(
        RUN,
        NONCE,
        pilot_harness_deployment_plan_sha256(deployment),
        6,
        PilotHarnessPhase.WORKLOAD_RELEASED,
        NOW,
        NODE,
        BOOT,
        40_101,
        77_101,
        "e" * 64,
        job_id=JOB,
        step_id=STEP,
        verified_job_uid=UID,
        publication_fs_uid=UID,
        collector_context_sha256="f" * 64,
        job_verification_sha256="1" * 64,
        step_verification_sha256="2" * 64,
    )


def accounting_payload(*, successful: bool = True) -> bytes:
    state = "COMPLETED" if successful else "FAILED"
    status = "SUCCESS" if successful else "ERROR"
    code = 0 if successful else 1
    exit_value = {
        "status": [status],
        "return_code": {"set": True, "infinite": False, "number": code},
        "signal": {
            "id": {"set": False, "infinite": False, "number": 0},
            "name": "",
        },
    }
    step = {
        "step": {"id": STEP, "name": "apptainer"},
        "state": [state],
        "nodes": {"count": 1, "range": NODE, "list": [NODE]},
        "tasks": {"count": 1},
        "time": {"start": {"set": True, "infinite": False, "number": 1_791_108_471}},
        "exit_code": exit_value,
    }
    value = {
        "meta": {
            "plugin": {"data_parser": "data_parser/v0.0.43"},
            "command": ["sacct", "--json"],
            "slurm": {"release": "25.05.3", "cluster": "white-lion"},
        },
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": JOB,
                "name": "ambit-identity-pilot",
                "state": {"current": [state], "reason": "None"},
                "partition": "batch",
                "nodes": NODE,
                "allocation_nodes": 1,
                "time": {"submission": 1_791_108_470, "start": 1_791_108_471, "end": 1_791_108_491},
                "exit_code": exit_value,
                "steps": [step],
            }
        ],
        "errors": [],
        "warnings": [],
    }
    return (json.dumps(value, separators=(",", ":")) + "\n").encode()


def task_files(tmp_path: Path) -> tuple[Path, Path]:
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "result.json"
    input_path.write_bytes(PILOT_CSV_SUMMARY_INPUT)
    output_path.write_bytes(PILOT_CSV_SUMMARY_EXPECTED_OUTPUT)
    return input_path, output_path


class Runner:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls: list[tuple[tuple[str, ...], int]] = []

    def __call__(self, argv: tuple[str, ...], timeout_seconds: int):
        self.calls.append((argv, timeout_seconds))
        return SlurmCommandResult(0, self.payload, b"")


class SequencedRunner:
    def __init__(self, payloads: list[bytes]) -> None:
        self.payloads = payloads
        self.calls: list[tuple[tuple[str, ...], int]] = []

    def __call__(self, argv: tuple[str, ...], timeout_seconds: int):
        self.calls.append((argv, timeout_seconds))
        return SlurmCommandResult(0, self.payloads.pop(0), b"")


def test_linux_capture_preserves_and_normalizes_exact_sacct_evidence(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)
    runner = Runner(accounting_payload())

    capture = collect_pilot_harness_linux_workload_completion(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=runner,
        clock=lambda: NOW,
    )

    assert (
        capture.result.disposition
        is PilotHarnessWorkloadCompletionDisposition.VERIFIED
    ), capture.result.failures
    assert capture.accounting.run_id == RUN
    assert capture.raw_snapshot_directory.is_dir()
    assert capture.normalization_directory.is_dir()
    assert (capture.raw_snapshot_directory / "stdout.json").read_bytes() == accounting_payload()
    assert runner.calls == [(("/usr/bin/sacct", "--json", "-j", str(JOB)), 10)]

    manifest_digest = materialize_pilot_harness_workload_completion_evidence(
        deployment,
        ready(),
        release(),
        transition(deployment),
        capture,
        input_path=input_path,
        output_path=output_path,
    )
    verified = verify_pilot_harness_workload_completion_evidence(deployment)

    assert verified.manifest_sha256 == manifest_digest
    assert verified.result == capture.result
    assert verified.accounting == capture.accounting
    manifest = deployment.evidence_root / "workload-completion" / "manifest.json"
    assert stat.S_IMODE(manifest.stat().st_mode) == 0o400


def test_completion_manifest_detects_changed_raw_accounting(tmp_path: Path) -> None:
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)
    capture = collect_pilot_harness_linux_workload_completion(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=Runner(accounting_payload()),
        clock=lambda: NOW,
    )
    materialize_pilot_harness_workload_completion_evidence(
        deployment,
        ready(),
        release(),
        transition(deployment),
        capture,
        input_path=input_path,
        output_path=output_path,
    )
    raw = capture.raw_snapshot_directory / "stdout.json"
    raw.chmod(0o600)
    raw.write_bytes(b"{}\n")

    with pytest.raises(PilotHarnessWorkloadCompletionEvidenceStoreError):
        verify_pilot_harness_workload_completion_evidence(deployment)


def test_linux_capture_retains_failed_scheduler_outcome_without_claiming_completion(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)

    capture = collect_pilot_harness_linux_workload_completion(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=Runner(accounting_payload(successful=False)),
        clock=lambda: NOW,
    )

    assert capture.result.disposition is PilotHarnessWorkloadCompletionDisposition.REJECTED
    assert PilotHarnessWorkloadCompletionFailure.JOB_EXIT_FAILED in capture.result.failures
    assert PilotHarnessWorkloadCompletionFailure.STEP_EXIT_FAILED in capture.result.failures
    assert capture.raw_snapshot_directory.is_dir()
    assert capture.normalization_directory.is_dir()


def test_bounded_retry_preserves_each_attempt_and_selects_first_verified_result(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)
    runner = SequencedRunner(
        [accounting_payload(successful=False), accounting_payload()]
    )
    sleeps: list[float] = []

    capture = collect_pilot_harness_linux_workload_completion_with_retry(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=runner,
        clock=lambda: NOW,
        max_attempts=3,
        retry_interval_seconds=0.25,
        sleeper=sleeps.append,
    )

    assert capture.result.disposition is PilotHarnessWorkloadCompletionDisposition.VERIFIED
    assert len(runner.calls) == 2
    assert sleeps == [0.25]
    attempts = deployment.evidence_root / "workload-completion-attempts"
    assert capture.raw_snapshot_directory == attempts / "attempt-000002/raw/final-accounting"
    assert (attempts / "attempt-000001/raw/final-accounting/snapshot.json").is_file()
    assert (attempts / "attempt-000002/raw/final-accounting/snapshot.json").is_file()
    assert stat.S_IMODE(
        (attempts / "attempt-000001/raw/final-accounting/stdout.json").stat().st_mode
    ) == 0o400

    digest = materialize_pilot_harness_workload_completion_evidence(
        deployment,
        ready(),
        release(),
        transition(deployment),
        capture,
        input_path=input_path,
        output_path=output_path,
    )
    assert verify_pilot_harness_workload_completion_evidence(deployment).manifest_sha256 == digest


def test_bounded_retry_stops_after_the_declared_attempt_limit(
    tmp_path: Path,
) -> None:
    deployment = plan(tmp_path)
    input_path, output_path = task_files(tmp_path)
    runner = SequencedRunner([accounting_payload(successful=False)] * 3)
    sleeps: list[float] = []

    capture = collect_pilot_harness_linux_workload_completion_with_retry(
        deployment,
        ready(),
        release(),
        transition(deployment),
        input_path=input_path,
        output_path=output_path,
        slurm_version="slurm 25.05.3",
        collector_host=NODE,
        runner=runner,
        clock=lambda: NOW,
        max_attempts=3,
        retry_interval_seconds=0.5,
        sleeper=sleeps.append,
    )

    assert capture.result.disposition is PilotHarnessWorkloadCompletionDisposition.REJECTED
    assert len(runner.calls) == 3
    assert sleeps == [0.5, 0.5]
    assert len(
        list((deployment.evidence_root / "workload-completion-attempts").glob("attempt-*"))
    ) == 3


def test_completion_capture_and_storage_are_public() -> None:
    import src.ambit as ambit
    from src.ambit import storage

    assert "collect_pilot_harness_linux_workload_completion" in ambit.__all__
    assert (
        "collect_pilot_harness_linux_workload_completion_with_retry"
        in ambit.__all__
    )
    assert (
        "materialize_pilot_harness_workload_completion_evidence"
        in storage.__all__
    )
    assert "verify_pilot_harness_workload_completion_evidence" in storage.__all__
