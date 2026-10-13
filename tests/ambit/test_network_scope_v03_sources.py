from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    NetworkBindQualificationLinuxV03Error,
    collector_command,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationProfile,
)
from src.ambit.schemas.network_sensor_records import NetworkSensorScopeMatch


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_scope_profiles_freeze_distinct_capture_contracts() -> None:
    descendant = qualification_cell(NetworkQualificationProfile.DESCENDANT_SCOPE)
    outside = qualification_cell(NetworkQualificationProfile.OUTSIDE_SCOPE)

    assert descendant.expected_attempts == outside.expected_attempts == 1
    assert descendant.scope_match is NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
    assert outside.scope_match is NetworkSensorScopeMatch.EXACT


@pytest.mark.parametrize(
    ("profile", "mode"),
    (
        (NetworkQualificationProfile.DESCENDANT_SCOPE, "target-and-descendants"),
        (NetworkQualificationProfile.OUTSIDE_SCOPE, "exact"),
    ),
)
def test_scope_collector_command_binds_target_and_workload_cgroups(
    tmp_path: Path,
    profile: NetworkQualificationProfile,
    mode: str,
) -> None:
    configuration = NetworkBindQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "evidence",
        cluster_name="white-lion",
        profile=profile,
    )
    assert collector_command(
        configuration,
        41,
        tmp_path / "raw",
        tmp_path / "terminal",
        9,
        42,
    ) == (
        str(configuration.collector),
        str(configuration.bpf_object),
        mode,
        "41",
        "42",
        str(tmp_path / "raw"),
        str(tmp_path / "terminal"),
        "9",
    )
    with pytest.raises(NetworkBindQualificationLinuxV03Error, match="workload cgroup"):
        collector_command(
            configuration,
            41,
            tmp_path / "raw",
            tmp_path / "terminal",
            9,
        )


def test_scope_bpf_uses_an_explicit_admitted_cgroup_set() -> None:
    common = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    source = (SENSOR / "network_socket_scope_v03.bpf.c").read_text()

    assert "AMBIT_NETOP3_SCOPE_SET" in source
    assert "ambit_netop3_lifecycle_scope" in common
    assert "bpf_map_lookup_elem(&ambit_netop3_lifecycle_scope" in common
    assert "sys_enter_bind" not in source
    assert "sys_enter_shutdown" not in source


def test_scope_collector_and_workload_are_strict() -> None:
    collector = (SENSOR / "network_socket_scope_collector_v03.c").read_text()
    shared_collector = (
        SENSOR / "network_connect_qualification_collector_v01.c"
    ).read_text()
    workload = (
        SENSOR / "network_qualification_connect_stress_workload_v03.c"
    ).read_text()

    assert "AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03" in collector
    assert shared_collector.count("AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03") >= 8
    assert "defined(AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03)" in shared_collector
    assert "defined(AMBIT_NETWORK_SOCKET_SCOPE_COLLECTOR_V03)" in shared_collector
    assert '"descendant-scope"' in workload
    assert '"outside-scope"' in workload


def test_scope_build_and_launcher_freeze_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_scope_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_scope_qualification_v03.yml").read_text()

    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_scope_v03.bpf.c" in build
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_scope_qualification_linux_v03_cli" in playbook
