from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    NetworkBindQualificationLinuxV03Error,
    collector_command,
    qualification_cell,
    workload_command,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


def configuration(tmp_path: Path, profile: NetworkQualificationProfile) -> NetworkBindQualificationLinuxV03Configuration:
    return NetworkBindQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "cgroup-probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        profile=profile,
    )


@pytest.mark.parametrize(
    "profile",
    (
        NetworkQualificationProfile.BIND_IPV4_TCP_SUCCESS,
        NetworkQualificationProfile.BIND_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.BIND_UNIX_PATHNAME_SUCCESS,
    ),
)
def test_configuration_accepts_exactly_the_three_bind_profiles(tmp_path: Path, profile: NetworkQualificationProfile) -> None:
    value = configuration(tmp_path, profile)
    value.validate()
    assert qualification_cell(profile).cell_id == f"{profile.value}-r1"


def test_configuration_rejects_a_non_bind_profile(tmp_path: Path) -> None:
    with pytest.raises(NetworkBindQualificationLinuxV03Error, match="profile"):
        configuration(tmp_path, NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS).validate()


def test_commands_bind_exact_artifacts_cgroup_and_gate_descriptors(tmp_path: Path) -> None:
    value = configuration(tmp_path, NetworkQualificationProfile.BIND_IPV4_TCP_SUCCESS)
    cgroup = Path("/sys/fs/cgroup/ambit-test")

    assert collector_command(value, 42, tmp_path / "raw", tmp_path / "terminal", 8) == (
        str(value.collector), str(value.bpf_object), "42", str(tmp_path / "raw"), str(tmp_path / "terminal"), "8"
    )
    command = workload_command(value, cgroup, 42, "41000", 9, 10, tmp_path / "workload.json")
    assert command[-7:] == (
        str(value.workload), value.profile.value, "42", "41000", "9", "10", str(tmp_path / "workload.json")
    )
    assert str(cgroup / "cgroup.procs") in command
