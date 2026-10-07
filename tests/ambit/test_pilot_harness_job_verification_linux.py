from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.pilot_harness_job_verification import PilotHarnessJobDisposition
from src.ambit.pilot_harness_job_verification_linux import (
    PilotHarnessCommandResult,
    PilotHarnessJobObservationFailureAttempt,
    PilotHarnessJobObservationFailureCode,
    PilotHarnessJobLinuxObservationError,
    collect_pilot_harness_linux_job_verification,
)
from src.ambit.schemas.pilot_barrier import (
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)


RUN_ID = "pilot-job-linux-001"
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
PARENT_CGROUP_PATH = "/system.slice/slurmstepd.scope/job_14130/step_batch"
PARENT_CGROUP_ID = 20_247
SCONTROL = Path("/usr/bin/scontrol")


def ready() -> PilotBarrierRecord:
    writer = BarrierWriterIdentity(
        BarrierWriterRole.BATCH_GATE,
        NODE,
        BOOT,
        PID,
        START_TICKS,
    )
    subject = BarrierSubjectIdentity(
        "white-lion",
        JOB_ID,
        None,
        NODE,
        BOOT,
        PID,
        START_TICKS,
        CGROUP_PATH,
        CGROUP_ID,
    )
    return PilotBarrierRecord(
        RUN_ID,
        NONCE,
        BarrierRecordType.JOB_READY,
        datetime(2026, 10, 5, 16, tzinfo=timezone.utc),
        writer,
        subject,
    )


def payload(**job_changes: object) -> bytes:
    job: dict[str, object] = {
        "cluster": "white-lion",
        "job_id": JOB_ID,
        "user_id": UID,
        "nodes": NODE,
        "job_state": ["RUNNING"],
    }
    job.update(job_changes)
    return json.dumps(
        {"jobs": [job], "errors": [], "warnings": []},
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
    start_ticks: int = START_TICKS
    cgroup_line: bytes = f"0::{CGROUP_PATH}\n".encode()
    cgroup_id: int = CGROUP_ID
    commands: list[tuple[tuple[str, ...], int]] = field(default_factory=list)
    process_reads: list[int] = field(default_factory=list)

    def hostname(self) -> str:
        return self.node_name

    def read_boot_id(self) -> str:
        return self.boot_id

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> PilotHarnessCommandResult:
        self.commands.append((argv, timeout_seconds))
        return self.command_result

    def read_process_uids(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        return self.uid_line if pid == PID else b"Uid:\t0\t0\t0\t0\n"

    def read_process_stat(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        parent = PARENT_PID if pid == PID else 777
        start = self.start_ticks if pid == PID else PARENT_START_TICKS
        prefix = f"{pid} (ambit-pilot-gate) S {parent}"
        fields_5_through_21 = " 0" * 17
        return f"{prefix}{fields_5_through_21} {start} 0\n".encode()

    def read_process_cgroup(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        return (
            self.cgroup_line
            if pid == PID
            else f"0::{PARENT_CGROUP_PATH}\n".encode()
        )

    def read_cgroup_id(self, cgroup_path: str) -> int:
        if cgroup_path == CGROUP_PATH:
            return self.cgroup_id
        assert cgroup_path == PARENT_CGROUP_PATH
        return PARENT_CGROUP_ID

    def read_process_executable(self, pid: int) -> bytes:
        self.process_reads.append(pid)
        assert pid == PARENT_PID
        return b"/usr/sbin/slurmstepd"


def collect(system: FakeSystem):
    return collect_pilot_harness_linux_job_verification(
        ready=ready(),
        expected_cluster_name="white-lion",
        expected_submitter_uid=UID,
        eligible_nodes=(NODE, OTHER_NODE),
        scontrol_path=SCONTROL,
        command_timeout_seconds=10,
        system=system,
    )


def test_allocated_node_uses_fixed_slurm_command_and_proc_identity() -> None:
    system = FakeSystem()
    capture = collect(system)

    assert system.commands == [
        (("/usr/bin/scontrol", "--json", "show", "job", str(JOB_ID)), 10)
    ]
    assert len(system.process_reads) == 9
    assert capture.command_argv == system.commands[0][0]
    assert capture.command_stdout == payload()
    assert capture.command_stderr == b""
    assert capture.process_status == system.uid_line
    assert capture.process_stat_before == system.read_process_stat(PID)
    assert capture.process_cgroup == system.cgroup_line
    assert capture.process_stat_after == system.read_process_stat(PID)
    assert capture.result.disposition is PilotHarnessJobDisposition.JOB_VERIFIED
    assert capture.process is not None
    assert capture.process.user_ids == (UID, UID, UID, UID)
    assert capture.parent_identity is not None
    assert capture.parent_identity.observation.parent_pid == PARENT_PID
    assert capture.parent_identity.observation.parent_start_ticks == PARENT_START_TICKS
    assert capture.parent_identity.observation.parent_user_ids == (0, 0, 0, 0)
    assert capture.parent_identity.observation.parent_cgroup_path == PARENT_CGROUP_PATH
    assert capture.parent_identity.observation.parent_executable_target == b"/usr/sbin/slurmstepd"


def test_non_allocated_node_confirms_scheduler_but_never_reads_remote_proc() -> None:
    system = FakeSystem(node_name=OTHER_NODE)
    capture = collect(system)

    assert len(system.commands) == 1
    assert system.process_reads == []
    assert capture.process is None
    assert capture.process_status is None
    assert capture.process_stat_before is None
    assert capture.process_cgroup is None
    assert capture.process_stat_after is None
    assert capture.parent_identity is None
    assert capture.result.disposition is PilotHarnessJobDisposition.NOT_ALLOCATED


@pytest.mark.parametrize(
    "command_result",
    (
        PilotHarnessCommandResult(1, b"", b"failed"),
        PilotHarnessCommandResult(0, b"not-json\n", b""),
        PilotHarnessCommandResult(
            0,
            json.dumps({"jobs": [], "errors": [], "warnings": []}).encode(),
            b"",
        ),
        PilotHarnessCommandResult(
            0,
            json.dumps(
                {
                    "jobs": [json.loads(payload())["jobs"][0]],
                    "errors": [{"description": "source error"}],
                    "warnings": [],
                }
            ).encode(),
            b"",
        ),
    ),
)
def test_slurm_command_or_payload_failure_is_fail_closed(
    command_result: PilotHarnessCommandResult,
) -> None:
    with pytest.raises(PilotHarnessJobLinuxObservationError) as raised:
        collect(FakeSystem(command_result=command_result))
    attempt = raised.value.attempt
    assert attempt is not None
    assert attempt.command_stdout == command_result.stdout
    assert attempt.command_stderr == command_result.stderr
    assert attempt.process_status is None
    assert attempt.failure_code in (
        PilotHarnessJobObservationFailureCode.SCONTROL_EXIT_NONZERO,
        PilotHarnessJobObservationFailureCode.SCONTROL_PAYLOAD_INVALID,
    )


def test_pid_reuse_between_proc_reads_is_rejected() -> None:
    system = FakeSystem()
    calls = 0

    def changing_stat(pid: int) -> bytes:
        nonlocal calls
        if pid == PID:
            calls += 1
            system.start_ticks = START_TICKS if calls == 1 else START_TICKS + 1
        return FakeSystem.read_process_stat(system, pid)

    system.read_process_stat = changing_stat  # type: ignore[method-assign]

    with pytest.raises(PilotHarnessJobLinuxObservationError, match="changed") as raised:
        collect(system)
    attempt = raised.value.attempt
    assert attempt is not None
    assert attempt.failure_code is PilotHarnessJobObservationFailureCode.PROCESS_CHANGED
    assert attempt.process_status == system.uid_line
    assert attempt.process_cgroup == system.cgroup_line
    assert attempt.process_stat_before is not None
    assert attempt.process_stat_after is not None


def test_malformed_proc_uid_or_cgroup_is_rejected() -> None:
    with pytest.raises(PilotHarnessJobLinuxObservationError, match="Uid"):
        collect(FakeSystem(uid_line=b"Name:\tgate\n"))
    with pytest.raises(PilotHarnessJobLinuxObservationError, match="cgroup"):
        collect(FakeSystem(cgroup_line=b"1:name=systemd:/wrong\n"))


def test_linux_job_verification_contract_is_public() -> None:
    import src.ambit as ambit

    assert (
        ambit.collect_pilot_harness_linux_job_verification
        is collect_pilot_harness_linux_job_verification
    )
    assert "collect_pilot_harness_linux_job_verification" in ambit.__all__
    assert (
        ambit.PilotHarnessJobObservationFailureAttempt
        is PilotHarnessJobObservationFailureAttempt
    )
    assert (
        ambit.PilotHarnessJobObservationFailureCode
        is PilotHarnessJobObservationFailureCode
    )
