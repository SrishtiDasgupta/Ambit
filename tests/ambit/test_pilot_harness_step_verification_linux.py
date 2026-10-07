from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_job_verification_linux import PilotHarnessCommandResult
from src.ambit.pilot_harness_step_verification import PilotHarnessStepDisposition
from src.ambit.pilot_harness_step_verification_linux import (
    PilotHarnessStepLinuxObservationError,
    PilotHarnessStepObservationFailureCode,
    collect_pilot_harness_linux_step_verification,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)


RUN_ID = "pilot-step-linux-001"
NONCE = "a" * 64
BOOT = "11111111-2222-3333-4444-555555555555"
NODE = "white-lion-node3"
JOB_ID = 14141
STEP_ID = f"{JOB_ID}.0"
UID = 39_200_065
JOB_PID = 18_001
STEP_PID = 18_101
PARENT_PID = 18_067
JOB_START = 1_000_001
STEP_START = 1_000_101
PARENT_START = 1_000_067
JOB_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_batch/user/task_0"
STEP_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0/user/task_0"
JOB_CGROUP_ID = 30_001
STEP_CGROUP_ID = 30_101
PARENT_CGROUP = f"/system.slice/slurmstepd.scope/job_{JOB_ID}/step_0"
PARENT_CGROUP_ID = 30_067
SCONTROL = Path("/usr/bin/scontrol")


def record(kind: BarrierRecordType) -> PilotBarrierRecord:
    step = kind is BarrierRecordType.STEP_READY
    pid = STEP_PID if step else JOB_PID
    ticks = STEP_START if step else JOB_START
    role = BarrierWriterRole.STEP_GATE if step else BarrierWriterRole.BATCH_GATE
    identity = BarrierWriterIdentity(role, NODE, BOOT, pid, ticks)
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        kind,
        datetime(2026, 10, 6, 11, tzinfo=timezone.utc),
        identity,
        BarrierSubjectIdentity(
            "white-lion",
            JOB_ID,
            STEP_ID if step else None,
            NODE,
            BOOT,
            pid,
            ticks,
            STEP_CGROUP if step else JOB_CGROUP,
            STEP_CGROUP_ID if step else JOB_CGROUP_ID,
        ),
    )


def payload(**changes: object) -> bytes:
    step: dict[str, object] = {
        "cluster": "white-lion",
        "id": STEP_ID,
        "nodes": NODE,
        "state": ["RUNNING"],
    }
    step.update(changes)
    return json.dumps(
        {"steps": [step], "errors": [], "warnings": []},
        separators=(",", ":"),
    ).encode() + b"\n"


@dataclass
class FakeSystem:
    node_name: str = NODE
    boot_id: str = BOOT
    command_result: PilotHarnessCommandResult = field(
        default_factory=lambda: PilotHarnessCommandResult(0, payload(), b"")
    )
    uid_line: bytes = f"Uid:\t{UID}\t{UID}\t{UID}\t{UID}\n".encode()
    start_ticks: int = STEP_START
    cgroup_line: bytes = f"0::{STEP_CGROUP}\n".encode()
    cgroup_id: int = STEP_CGROUP_ID
    commands: list[tuple[tuple[str, ...], int]] = field(default_factory=list)
    process_reads: list[int] = field(default_factory=list)

    def hostname(self) -> str:
        return self.node_name

    def read_boot_id(self) -> str:
        return self.boot_id

    def run(self, argv, timeout_seconds):
        self.commands.append((argv, timeout_seconds))
        return self.command_result

    def read_process_uids(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        return self.uid_line if pid == STEP_PID else b"Uid:\t0\t0\t0\t0\n"

    def read_process_stat(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        parent = PARENT_PID if pid == STEP_PID else 777
        start = self.start_ticks if pid == STEP_PID else PARENT_START
        return (
            f"{pid} (ambit-pilot-gate) S {parent}" + " 0" * 17
            + f" {start} 0\n"
        ).encode()

    def read_process_cgroup(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        return (
            self.cgroup_line
            if pid == STEP_PID
            else f"0::{PARENT_CGROUP}\n".encode()
        )

    def read_cgroup_id(self, cgroup_path: str) -> int:
        if cgroup_path == STEP_CGROUP:
            return self.cgroup_id
        assert cgroup_path == PARENT_CGROUP
        return PARENT_CGROUP_ID

    def read_process_executable(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        assert pid == PARENT_PID
        return b"/usr/sbin/slurmstepd"


def collect(system: FakeSystem):
    return collect_pilot_harness_linux_step_verification(
        job_ready=record(BarrierRecordType.JOB_READY),
        step_ready=record(BarrierRecordType.STEP_READY),
        expected_cluster_name="white-lion",
        verified_job_uid=UID,
        scontrol_path=SCONTROL,
        command_timeout_seconds=10,
        system=system,
    )


def test_step_uses_fixed_slurm_command_and_stable_proc_identity() -> None:
    system = FakeSystem()
    capture = collect(system)

    assert system.commands == [
        (("/usr/bin/scontrol", "--json", "show", "step", STEP_ID), 10)
    ]
    assert len(system.process_reads) == 9
    assert capture.command_stdout == payload()
    assert capture.process_status == system.uid_line
    assert capture.process_cgroup == system.cgroup_line
    assert capture.result.disposition is PilotHarnessStepDisposition.STEP_VERIFIED
    assert capture.process is not None
    assert capture.process.user_ids == (UID,) * 4
    assert capture.parent_identity is not None
    assert capture.parent_identity.observation.parent_pid == PARENT_PID
    assert capture.parent_identity.observation.parent_start_ticks == PARENT_START
    assert capture.parent_identity.observation.parent_user_ids == (0, 0, 0, 0)
    assert capture.parent_identity.observation.parent_cgroup_path == PARENT_CGROUP


@pytest.mark.parametrize(
    "command_result",
    (
        PilotHarnessCommandResult(1, b"", b"failed"),
        PilotHarnessCommandResult(0, b"not-json\n", b""),
        PilotHarnessCommandResult(
            0,
            json.dumps({"steps": [], "errors": [], "warnings": []}).encode(),
            b"",
        ),
    ),
)
def test_step_slurm_failure_retains_the_attempt(command_result) -> None:
    with pytest.raises(PilotHarnessStepLinuxObservationError) as raised:
        collect(FakeSystem(command_result=command_result))

    assert raised.value.attempt is not None
    assert raised.value.attempt.command_stdout == command_result.stdout
    assert raised.value.attempt.failure_code in (
        PilotHarnessStepObservationFailureCode.SCONTROL_EXIT_NONZERO,
        PilotHarnessStepObservationFailureCode.SCONTROL_PAYLOAD_INVALID,
    )


def test_step_pid_change_is_rejected_with_raw_proc_evidence() -> None:
    system = FakeSystem()
    calls = 0

    def changing_stat(pid: int) -> bytes:
        nonlocal calls
        if pid == STEP_PID:
            calls += 1
            system.start_ticks = STEP_START if calls == 1 else STEP_START + 1
        return FakeSystem.read_process_stat(system, pid)

    system.read_process_stat = changing_stat  # type: ignore[method-assign]
    with pytest.raises(PilotHarnessStepLinuxObservationError, match="changed") as raised:
        collect(system)

    assert raised.value.attempt is not None
    assert (
        raised.value.attempt.failure_code
        is PilotHarnessStepObservationFailureCode.PROCESS_CHANGED
    )
    assert raised.value.attempt.process_stat_before is not None
    assert raised.value.attempt.process_stat_after is not None


def test_step_linux_contract_is_public() -> None:
    import src.ambit as ambit

    assert (
        ambit.collect_pilot_harness_linux_step_verification
        is collect_pilot_harness_linux_step_verification
    )
    assert "PilotHarnessStepLinuxObservationError" in ambit.__all__
    assert "PilotHarnessStepObservationFailureAttempt" in ambit.__all__
    assert "PilotHarnessStepObservationFailureCode" in ambit.__all__
