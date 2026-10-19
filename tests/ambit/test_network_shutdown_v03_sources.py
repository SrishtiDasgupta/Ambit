from __future__ import annotations

from pathlib import Path

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_socket_executor_accepts_shutdown_profile(tmp_path: Path) -> None:
    profile = NetworkQualificationProfile.SHUTDOWN_IPV4_TCP
    configuration = NetworkSocketQualificationLinuxV03Configuration(
        collector=tmp_path / "collector",
        bpf_object=tmp_path / "sensor.bpf.o",
        workload=tmp_path / "workload",
        cgroup_probe=tmp_path / "probe",
        cgroup_parent=Path("/sys/fs/cgroup"),
        output_directory=tmp_path / "output",
        cluster_name="white-lion",
        profile=profile,
    )
    configuration.validate()
    assert qualification_cell(profile).cell_id == "shutdown-ipv4-tcp-r1"


def test_shutdown_bpf_owns_only_connect_and_shutdown_join() -> None:
    source = (SENSOR / "network_socket_shutdown_v03.bpf.c").read_text()
    shared_lifecycle = (SENSOR / "network_socket_listen_accept_v03.bpf.c").read_text()
    for section in (
        "sys_enter_connect",
        "security_socket_connect",
        "sys_exit_connect",
        "sys_enter_shutdown",
        "security_socket_shutdown",
        "sys_exit_shutdown",
    ):
        assert section in source
    assert "AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS" in source
    # The shutdown translation unit obtains the shared socket-state maps by
    # including the lifecycle implementation; it must not duplicate a map
    # declaration in its thin connect/shutdown wrapper.
    assert '#include "network_socket_listen_accept_v03.bpf.c"' in source
    assert "ambit_netop3_lifecycle_connected" in shared_lifecycle
    assert "OP_CONNECT_V03" in source
    assert "OP_SHUTDOWN_V03" in source
    assert "bpf_map_lookup_elem(" in source
    assert "&ambit_netop3_lifecycle_connected, &key" in source
    assert "if (connected != 0)" in source
    assert "prior in-scope connect" in source


def test_shutdown_workload_records_connect_and_shutdown_truth() -> None:
    source = (SENSOR / "network_qualification_shutdown_workload_v03.c").read_text()
    assert "connect(client" in source
    assert "shutdown(client, SHUT_RDWR)" in source
    assert '\"operation\\\":\\\"connect' in source
    assert '\"operation\\\":\\\"shutdown' in source
    assert "SO_COOKIE" in source


def test_shutdown_build_and_launcher_freeze_all_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_shutdown_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_shutdown_qualification_v03.yml").read_text()
    collector = (SENSOR / "network_socket_shutdown_collector_v03.c").read_text()
    assert "AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03" in collector
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_shutdown_v03.bpf.c" in build
    assert "network_qualification_shutdown_workload_v03.c" in build
    assert "shutdown-ipv4-tcp" in playbook
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_shutdown_qualification_linux_v03_cli" in playbook
