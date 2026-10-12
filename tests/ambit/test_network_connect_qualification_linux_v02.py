from __future__ import annotations

from pathlib import Path

from src.ambit.network_connect_qualification_linux_v02 import (
    NetworkConnectQualificationLinuxV02Configuration,
    collector_command,
    denial_policy_command,
    qualification_cell,
    workload_command,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


def configuration(tmp_path: Path, profile: NetworkQualificationProfile) -> NetworkConnectQualificationLinuxV02Configuration:
    return NetworkConnectQualificationLinuxV02Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "cgroup-id",
        denial_policy_loader=tmp_path / "denial-policy-loader",
        denial_policy_bpf_object=tmp_path / "denial-policy.bpf.o",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        profile=profile,
    )


def test_v02_commands_freeze_abi_and_gate_before_connect(tmp_path: Path) -> None:
    value = configuration(tmp_path, NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED)

    assert collector_command(value, 71, tmp_path / "raw", tmp_path / "terminal", 9) == (
        str(value.collector), str(value.bpf_object), "71", str(tmp_path / "raw"),
        str(tmp_path / "terminal"), "9",
    )
    command = workload_command(value, Path("/sys/fs/cgroup/cell"), 71, "4321", 10, 11, tmp_path / "truth")
    assert command[-7:] == (
        str(value.workload), "connect-ipv6-tcp-refused", "71", "4321", "10", "11", str(tmp_path / "truth")
    )
    assert command[:5] == ("/bin/sh", "-c", 'printf "%s\\n" "$$" > "$1"; shift; exec "$@"', "sh", "/sys/fs/cgroup/cell/cgroup.procs")


def test_v02_executor_admits_the_controlled_unreachable_profile(tmp_path: Path) -> None:
    value = configuration(
        tmp_path, NetworkQualificationProfile.CONNECT_IPV4_TCP_UNREACHABLE
    )

    value.validate()
    assert qualification_cell(value.profile).profile is value.profile


def test_v02_executor_admits_the_controlled_permission_denial_profile(tmp_path: Path) -> None:
    value = configuration(tmp_path, NetworkQualificationProfile.PERMISSION_DENIED)

    value.validate()
    assert qualification_cell(value.profile).profile is value.profile
    assert denial_policy_command(value, Path("/sys/fs/cgroup/cell"), 12, 13) == (
        str(value.denial_policy_loader),
        str(value.denial_policy_bpf_object),
        "/sys/fs/cgroup/cell",
        "12",
        "13",
    )


def test_v02_executor_freezes_the_regular_exact_scope_cell(tmp_path: Path) -> None:
    profile = NetworkQualificationProfile.CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS

    cell = qualification_cell(profile)

    assert cell.cell_id == "connect-unix-abstract-stream-success-r1"
    assert cell.expected_attempts == 1
    assert cell.ring_capacity_bytes == 262_144
    assert cell.drain_interval_microseconds == 1_000
    assert cell.scope_match.value == "exact"
