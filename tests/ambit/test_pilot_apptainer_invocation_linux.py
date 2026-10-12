from __future__ import annotations

import pytest

from src.ambit.pilot_apptainer_invocation import LinuxNamespaceKind
from src.ambit.pilot_apptainer_invocation_linux import (
    PilotApptainerInvocationLinuxError,
    collect_stable_process_snapshot,
    discover_exact_witness_process,
)


def stat(pid: int, parent: int, start: int) -> bytes:
    fields = ["S", str(parent), *(["0"] * 17), str(start), *(["0"] * 5)]
    return f"{pid} (ambit witness) {' '.join(fields)}\n".encode()


class FakeSystem:
    def __init__(self) -> None:
        self.stats = [stat(120, 110, 1200), stat(120, 110, 1200)]
        self.status = b"Name:\twitness\nUid:\t39200065\t39200065\t39200065\t39200065\n"
        self.cgroup = b"0::/system.slice/slurmstepd.scope/job_14140/step_0/user/task_0\n"
        self.namespaces = {
            kind: f"{kind.value}:[{1000 + index}]".encode()
            for index, kind in enumerate(LinuxNamespaceKind)
        }

    def read_boot_id(self) -> str:
        return "22222222-2222-4222-8222-222222222222"

    def read_process_stat(self, pid: int) -> bytes:
        assert pid == 120
        return self.stats.pop(0)

    def read_process_status(self, pid: int) -> bytes:
        return self.status

    def read_process_cgroup(self, pid: int) -> bytes:
        return self.cgroup

    def read_cgroup_id(self, path: str) -> int:
        return 22000

    def read_process_executable_target(self, pid: int) -> bytes:
        return b"/opt/ambit/bin/ambit-container-witness-v01"

    def hash_process_executable(self, pid: int) -> str:
        return "a" * 64

    def read_process_namespace(self, pid: int, kind: LinuxNamespaceKind) -> bytes:
        return self.namespaces[kind]

    def read_process_mountinfo(self, pid: int) -> bytes:
        return b"24 1 0:22 / / rw - squashfs /dev/loop0 ro\n"


def test_root_side_capture_produces_stable_typed_and_raw_evidence() -> None:
    result = collect_stable_process_snapshot(
        pid=120,
        expected_step_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14140/step_0"
        ),
        system=FakeSystem(),
    )

    assert result.snapshot.pid == 120
    assert result.snapshot.start_ticks == 1200
    assert result.snapshot.cgroup_id == 22000
    assert result.snapshot.executable_sha256 == "a" * 64
    assert len(result.snapshot.namespace_identities) == 7
    assert result.stat_before == result.stat_after
    assert result.mountinfo.startswith(b"24 1")
    assert result.executable_target.endswith(b"ambit-container-witness-v01")


def test_pid_reuse_or_process_change_fails_closed() -> None:
    system = FakeSystem()
    system.stats[-1] = stat(120, 110, 1201)

    with pytest.raises(PilotApptainerInvocationLinuxError, match="changed"):
        collect_stable_process_snapshot(
            pid=120,
            expected_step_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14140/step_0"
            ),
            system=system,
        )


def test_process_outside_exact_step_or_malformed_namespace_fails_closed() -> None:
    outside = FakeSystem()
    outside.cgroup = b"0::/system.slice/slurmstepd.scope/job_14140/step_batch/user/task_0\n"
    with pytest.raises(PilotApptainerInvocationLinuxError, match="outside"):
        collect_stable_process_snapshot(
            pid=120,
            expected_step_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14140/step_0"
            ),
            system=outside,
        )

    malformed = FakeSystem()
    malformed.namespaces[LinuxNamespaceKind.MOUNT] = b"mnt:not-an-inode"
    with pytest.raises(PilotApptainerInvocationLinuxError, match="namespace"):
        collect_stable_process_snapshot(
            pid=120,
            expected_step_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14140/step_0"
            ),
            system=malformed,
        )


class DiscoverySystem(FakeSystem):
    def __init__(
        self,
        executable_hashes: dict[int, str],
        executable_targets: dict[int, bytes] | None = None,
    ) -> None:
        super().__init__()
        self.executable_hashes = executable_hashes
        self.executable_targets = executable_targets or {
            pid: f"/proc/{pid}/exe".encode() for pid in executable_hashes
        }
        self.membership_reads = 0

    def list_cgroup_paths(self, root: str) -> tuple[str, ...]:
        assert root == "/system.slice/slurmstepd.scope/job_14140/step_0"
        return (root, f"{root}/user/task_0")

    def read_cgroup_processes(self, path: str) -> bytes:
        self.membership_reads += 1
        if path.endswith("task_0"):
            return "".join(f"{pid}\n" for pid in self.executable_hashes).encode()
        return b""

    def read_process_stat(self, pid: int) -> bytes:
        return stat(pid, 110, pid * 10)

    def read_process_status(self, pid: int) -> bytes:
        return self.status

    def read_process_cgroup(self, pid: int) -> bytes:
        return self.cgroup

    def read_process_executable_target(self, pid: int) -> bytes:
        return self.executable_targets[pid]

    def hash_process_executable(self, pid: int) -> str:
        return self.executable_hashes[pid]


def test_discovery_accepts_exactly_one_stable_witness_in_the_step_tree() -> None:
    witness_target = b"/opt/ambit/bin/ambit-container-witness-v01"
    system = DiscoverySystem(
        {110: "b" * 64, 120: "a" * 64, 130: "c" * 64},
        {
            110: b"/usr/libexec/apptainer/bin/starter",
            120: witness_target,
            130: b"/usr/libexec/apptainer/bin/squashfuse_ll",
        },
    )

    result = discover_exact_witness_process(
        expected_step_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14140/step_0"
        ),
        expected_witness_executable_target=witness_target,
        system=system,
    )

    assert result.witness.snapshot.pid == 120
    assert result.observed_pids == (110, 120, 130)
    assert tuple(item.snapshot.pid for item in result.non_witnesses) == (110, 130)
    assert system.membership_reads == 4


@pytest.mark.parametrize(
    ("targets", "message"),
    [
        ({110: b"/usr/bin/other"}, "no exact witness"),
        (
            {
                110: b"/opt/ambit/bin/ambit-container-witness-v01",
                120: b"/opt/ambit/bin/ambit-container-witness-v01",
            },
            "multiple exact witnesses",
        ),
    ],
)
def test_discovery_rejects_missing_or_ambiguous_witness(
    targets: dict[int, bytes], message: str
) -> None:
    with pytest.raises(PilotApptainerInvocationLinuxError, match=message):
        discover_exact_witness_process(
            expected_step_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14140/step_0"
            ),
            expected_witness_executable_target=(
                b"/opt/ambit/bin/ambit-container-witness-v01"
            ),
            system=DiscoverySystem(
                {pid: chr(97 + index) * 64 for index, pid in enumerate(targets)},
                targets,
            ),
        )


def test_discovery_rejects_membership_change_during_the_scan() -> None:
    class ChangingMembership(DiscoverySystem):
        def read_cgroup_processes(self, path: str) -> bytes:
            payload = super().read_cgroup_processes(path)
            if path.endswith("task_0") and self.membership_reads > 2:
                return payload + b"140\n"
            return payload

    with pytest.raises(PilotApptainerInvocationLinuxError, match="membership changed"):
        discover_exact_witness_process(
            expected_step_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14140/step_0"
            ),
            expected_witness_executable_target=(
                b"/opt/ambit/bin/ambit-container-witness-v01"
            ),
            system=ChangingMembership(
                {120: "a" * 64},
                {120: b"/opt/ambit/bin/ambit-container-witness-v01"},
            ),
        )


def test_discovery_does_not_prejudge_the_declared_witness_digest() -> None:
    witness_target = b"/opt/ambit/bin/ambit-container-witness-v01"
    system = DiscoverySystem(
        {120: "a" * 64},
        {120: witness_target},
    )

    result = discover_exact_witness_process(
        expected_step_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14140/step_0"
        ),
        expected_witness_executable_target=witness_target,
        system=system,
    )

    assert result.witness.snapshot.executable_sha256 == "a" * 64
    assert result.witness.executable_target == witness_target
