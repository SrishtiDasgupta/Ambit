from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    NetworkBindQualificationLinuxV03Error,
    _parse_namespace_ready,
    _parse_unified_cgroup,
    qualification_cell,
    workload_command,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationNamespace,
    NetworkQualificationProfile,
)


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def configuration(tmp_path: Path) -> NetworkBindQualificationLinuxV03Configuration:
    return NetworkBindQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        profile=NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE,
        container_runtime=Path("/usr/bin/apptainer"),
        container_image=Path("/opt/ambit/pilot.sif"),
    )


def test_namespace_profile_freezes_isolated_contract(tmp_path: Path) -> None:
    value = configuration(tmp_path)
    value.validate()
    cell = qualification_cell(value.profile)

    assert cell.expected_attempts == 1
    assert cell.namespace is NetworkQualificationNamespace.APPTAINER_ISOLATED


def test_namespace_rendezvous_names_the_host_worker_pid() -> None:
    assert _parse_namespace_ready(b"1 237038\n") == 237038

    for malformed in (b"1\n", b"1 0\n", b"1 -1\n", b"1 237038 trailing\n"):
        with pytest.raises(NetworkBindQualificationLinuxV03Error, match="rendezvous"):
            _parse_namespace_ready(malformed)


def test_namespace_subject_requires_one_unified_cgroup() -> None:
    assert _parse_unified_cgroup("0::/ambit/container\n") == Path(
        "/ambit/container"
    )

    for malformed in ("", "1:name=/legacy\n", "0::/a\n0::/b\n", "0::/a/../b\n"):
        with pytest.raises(NetworkBindQualificationLinuxV03Error, match="cgroup"):
            _parse_unified_cgroup(malformed)


def test_namespace_workload_command_uses_pinned_apptainer_network(tmp_path: Path) -> None:
    value = configuration(tmp_path)
    command = workload_command(
        value,
        Path("/sys/fs/cgroup/ambit-test"),
        43,
        "41000",
        9,
        10,
        tmp_path / "evidence/workload.json",
    )

    assert str(value.container_runtime) in command
    assert ("--net", "--network", "none") == command[command.index("--net") : command.index("--net") + 3]
    assert str(value.container_image) in command
    assert command[-7:] == (
        str(value.workload),
        value.profile.value,
        "43",
        "41000",
        "9",
        "10",
        str(tmp_path / "evidence/workload.json"),
    )


def test_namespace_sensor_remains_connect_only() -> None:
    source = (SENSOR / "network_socket_namespace_v03.bpf.c").read_text()
    collector = (SENSOR / "network_socket_namespace_collector_v03.c").read_text()

    assert 'network_socket_connect_stress_v03.bpf.c' in source
    assert "AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03" in collector
    assert "sys_enter_bind" not in source
    assert "sys_enter_shutdown" not in source


def test_namespace_build_and_launcher_freeze_container_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_namespace_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_namespace_qualification_v03.yml").read_text()

    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_namespace_v03.bpf.c" in build
    assert "ambit_netns_v03_apptainer_sha256" in playbook
    assert "ambit_netns_v03_sif_sha256" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_namespace_qualification_linux_v03_cli" in playbook
