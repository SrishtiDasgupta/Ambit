from __future__ import annotations

from pathlib import Path

from src.ambit.network_connect_qualification_linux import (
    NetworkConnectQualificationLinuxConfiguration,
    collector_command,
    workload_command,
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
