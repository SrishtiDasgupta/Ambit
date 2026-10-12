from __future__ import annotations

from pathlib import Path
import io
import os

import pytest

from src.ambit.network_connect_qualification_linux import (
    NetworkConnectQualificationLinuxConfiguration,
    collector_command,
    workload_command,
    _collector_readiness,
    NetworkConnectQualificationLinuxError,
)


def configuration(tmp_path: Path) -> NetworkConnectQualificationLinuxConfiguration:
    return NetworkConnectQualificationLinuxConfiguration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "collector.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "cgroup-probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
    )


def test_collector_command_binds_only_one_exact_cgroup_and_private_outputs(
    tmp_path: Path,
) -> None:
    command = collector_command(
        configuration(tmp_path), 44, tmp_path / "raw", tmp_path / "terminal", 9
    )

    assert command == (
        str(tmp_path / "collector"), str(tmp_path / "collector.bpf.o"), "44",
        str(tmp_path / "raw"), str(tmp_path / "terminal"), "9",
    )


def test_workload_command_moves_its_own_pid_before_the_gated_connect(tmp_path: Path) -> None:
    command = workload_command(
        configuration(tmp_path), Path("/sys/fs/cgroup/ambit-test"), 44, 12345,
        7, 8, tmp_path / "truth.json",
    )

    assert command[:4] == ("/bin/sh", "-c", 'printf "%s\\n" "$$" > "$1"; shift; exec "$@"', "sh")
    assert command[4] == "/sys/fs/cgroup/ambit-test/cgroup.procs"
    assert command[6:10] == ("connect-ipv4-tcp-success", "44", "12345", "7")
    assert command[10] == "8"


def test_collector_startup_failure_includes_retained_libbpf_stderr() -> None:
    class FailedCollector:
        returncode = 71
        stderr = io.BytesIO(b"libbpf: verifier rejected program\n")

        def poll(self) -> int:
            return self.returncode

    read_fd, write_fd = os.pipe()
    os.close(write_fd)
    with pytest.raises(NetworkConnectQualificationLinuxError, match="verifier rejected"):
        _collector_readiness(FailedCollector(), read_fd, 1)  # type: ignore[arg-type]


def test_collector_readiness_waits_briefly_for_a_racing_startup_failure() -> None:
    class RacingFailedCollector:
        returncode: int | None = None
        stderr = io.BytesIO(b"libbpf: map creation failed\n")

        def poll(self) -> int | None:
            return self.returncode

        def wait(self, timeout: float) -> int:
            assert timeout == 1
            self.returncode = 71
            return self.returncode

    read_fd, write_fd = os.pipe()
    os.close(write_fd)
    with pytest.raises(NetworkConnectQualificationLinuxError, match="map creation failed"):
        _collector_readiness(RacingFailedCollector(), read_fd, 1)  # type: ignore[arg-type]
