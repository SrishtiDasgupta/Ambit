from __future__ import annotations

from pathlib import Path

from src.ambit.network_bind_qualification_linux_v03 import qualification_cell
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_stress_profiles_freeze_attempt_counts() -> None:
    expected = {
        NetworkQualificationProfile.CONCURRENT_SOCKETS: 64,
        NetworkQualificationProfile.RAPID_SOCKET_CHURN: 128,
        NetworkQualificationProfile.FD_REUSE: 64,
    }
    for profile, attempts in expected.items():
        cell = qualification_cell(profile)
        assert cell.expected_attempts == attempts
        assert cell.cell_id == f"{profile.value}-r1"


def test_stress_bpf_owns_only_connect_join() -> None:
    source = (SENSOR / "network_socket_connect_stress_v03.bpf.c").read_text()
    for section in (
        "sys_enter_connect",
        "security_socket_connect",
        "sys_exit_connect",
    ):
        assert section in source
    assert "AMBIT_NETOP3_EXCLUDE_SERVER_HOOKS" in source
    assert "sys_enter_bind" not in source
    assert "sys_enter_shutdown" not in source


def test_stress_workload_freezes_concurrency_churn_and_reuse() -> None:
    source = (SENSOR / "network_qualification_connect_stress_workload_v03.c").read_text()
    for profile in ("concurrent-sockets", "rapid-socket-churn", "fd-reuse"):
        assert profile in source
    assert "AMBIT_STRESS_MAX_ATTEMPTS 128U" in source
    assert "SO_COOKIE" in source
    assert "connect(client" in source
    assert '"operation\\\":\\\"connect' in source


def test_stress_build_and_launcher_freeze_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_connect_stress_v03.sh").read_text()
    playbook = (
        ROOT / "deploy/ansible/network_connect_stress_qualification_v03.yml"
    ).read_text()
    collector = (SENSOR / "network_socket_connect_stress_collector_v03.c").read_text()
    assert "AMBIT_NETWORK_SOCKET_CONNECT_STRESS_COLLECTOR_V03" in collector
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_connect_stress_v03.bpf.c" in build
    assert "network_qualification_connect_stress_workload_v03.c" in build
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_connect_stress_qualification_linux_v03_cli" in playbook
