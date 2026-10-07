from __future__ import annotations

from dataclasses import dataclass, field, replace

import pytest

from src.ambit.pilot_parent_identity_linux import (
    PilotParentIdentityLinuxError,
    collect_stable_parent_identity,
    parse_process_stat_identity,
)


CHILD_PID = 18_101
CHILD_START = 1_000_101
PARENT_PID = 18_067
PARENT_PARENT_PID = 777
PARENT_START = 999_900
JOB_ROOT = "/system.slice/slurmstepd.scope/job_14141"
PARENT_CGROUP = f"{JOB_ROOT}/step_0"
PARENT_CGROUP_ID = 30_067


def stat_line(pid: int, parent_pid: int, start: int, name: str = "name (with paren)") -> bytes:
    return (
        f"{pid} ({name}) S {parent_pid}" + " 0" * 17 + f" {start} 0\n"
    ).encode()


@dataclass
class FakeSystem:
    parent_start_after: int = PARENT_START
    parent_cgroup: str = PARENT_CGROUP
    calls: list[tuple[str, object]] = field(default_factory=list)

    def read_process_stat(self, pid: int) -> bytes:
        self.calls.append(("stat", pid))
        if pid != PARENT_PID:
            raise AssertionError(pid)
        previous_stat_reads = sum(
            name == "stat" for name, _value in self.calls[:-1]
        )
        start = PARENT_START if previous_stat_reads == 0 else self.parent_start_after
        return stat_line(PARENT_PID, PARENT_PARENT_PID, start, "slurmstepd")

    def read_process_uids(self, pid: int) -> bytes:
        self.calls.append(("status", pid))
        return b"Name:\tslurmstepd\nUid:\t0\t0\t0\t0\n"

    def read_process_cgroup(self, pid: int) -> bytes:
        self.calls.append(("cgroup", pid))
        return f"0::{self.parent_cgroup}\n".encode()

    def read_cgroup_id(self, cgroup_path: str) -> int:
        self.calls.append(("cgroup-id", cgroup_path))
        return PARENT_CGROUP_ID

    def read_process_executable(self, pid: int) -> bytes:
        self.calls.append(("exe", pid))
        return b"/usr/sbin/slurmstepd"


def test_stat_parser_uses_fields_outside_parenthesized_comm() -> None:
    parsed = parse_process_stat_identity(
        stat_line(CHILD_PID, PARENT_PID, CHILD_START)
    )

    assert parsed.pid == CHILD_PID
    assert parsed.parent_pid == PARENT_PID
    assert parsed.start_ticks == CHILD_START


def test_one_stable_parent_hop_captures_raw_and_typed_identity() -> None:
    system = FakeSystem()
    capture = collect_stable_parent_identity(
        child_pid=CHILD_PID,
        child_stat=stat_line(CHILD_PID, PARENT_PID, CHILD_START),
        job_root_cgroup_path=JOB_ROOT,
        system=system,
    )

    assert capture.observation.child_pid == CHILD_PID
    assert capture.observation.child_start_ticks == CHILD_START
    assert capture.observation.parent_pid == PARENT_PID
    assert capture.observation.parent_parent_pid == PARENT_PARENT_PID
    assert capture.observation.parent_start_ticks == PARENT_START
    assert capture.observation.parent_user_ids == (0, 0, 0, 0)
    assert capture.observation.parent_cgroup_path == PARENT_CGROUP
    assert capture.observation.parent_cgroup_id == PARENT_CGROUP_ID
    assert capture.observation.parent_executable_target == b"/usr/sbin/slurmstepd"
    assert [name for name, _value in system.calls] == [
        "stat", "status", "cgroup", "cgroup-id", "exe", "stat"
    ]


def test_parent_capture_rejects_reuse_or_parent_outside_job_root() -> None:
    with pytest.raises(PilotParentIdentityLinuxError, match="changed"):
        collect_stable_parent_identity(
            child_pid=CHILD_PID,
            child_stat=stat_line(CHILD_PID, PARENT_PID, CHILD_START),
            job_root_cgroup_path=JOB_ROOT,
            system=FakeSystem(parent_start_after=PARENT_START + 1),
        )

    with pytest.raises(PilotParentIdentityLinuxError, match="job root"):
        collect_stable_parent_identity(
            child_pid=CHILD_PID,
            child_stat=stat_line(CHILD_PID, PARENT_PID, CHILD_START),
            job_root_cgroup_path=JOB_ROOT,
            system=FakeSystem(parent_cgroup="/system.slice/other.scope"),
        )


def test_parent_identity_values_reject_unsafe_mutation() -> None:
    capture = collect_stable_parent_identity(
        child_pid=CHILD_PID,
        child_stat=stat_line(CHILD_PID, PARENT_PID, CHILD_START),
        job_root_cgroup_path=JOB_ROOT,
        system=FakeSystem(),
    )

    with pytest.raises(PilotParentIdentityLinuxError):
        replace(capture.observation, parent_pid=True)
    with pytest.raises(PilotParentIdentityLinuxError):
        replace(capture.observation, parent_executable_target=b"")


def test_parent_identity_contract_is_public() -> None:
    import src.ambit as ambit

    assert ambit.collect_stable_parent_identity is collect_stable_parent_identity
    assert ambit.parse_process_stat_identity is parse_process_stat_identity
    assert "PilotParentProcessObservation" in ambit.__all__
    assert "validate_parent_identity_capture" in ambit.__all__
