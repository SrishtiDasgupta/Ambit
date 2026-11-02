from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_bind_producer_has_entry_enrichment_exit_and_loss_accounting() -> None:
    source = (SENSOR / "network_socket_bind_v03.bpf.c").read_text(encoding="utf-8")

    assert 'SEC("tracepoint/syscalls/sys_enter_bind")' in source
    assert 'SEC("fentry/security_socket_bind")' in source
    assert 'SEC("tracepoint/syscalls/sys_exit_bind")' in source
    assert "bpf_get_current_cgroup_id" in source
    assert "bpf_get_socket_cookie" in source
    assert "network_namespace_inode" in source
    assert "pending_misses++" in source
    assert "ring_reservation_failures++" in source
    assert "pending_update_failures++" in source


def test_v03_collector_is_strictly_specialized_without_changing_v01_or_v02() -> None:
    wrapper = (SENSOR / "network_socket_collector_v03.c").read_text(encoding="utf-8")
    collector = (SENSOR / "network_connect_qualification_collector_v01.c").read_text(
        encoding="utf-8"
    )

    assert "#define AMBIT_NETWORK_SOCKET_COLLECTOR_V03 1" in wrapper
    assert '#define AMBIT_CONFIG_MAP "ambit_netop3_bind_config"' in collector
    assert '#define AMBIT_ENTRY_TRACEPOINT "sys_enter_bind"' in collector
    assert '#define AMBIT_EXIT_TRACEPOINT "sys_exit_bind"' in collector
    assert "record->operation == 1U" in collector
    assert "record->has_bytes_transferred == 0U" in collector
    assert "AMBIT_NETWORK_CONNECT_COLLECTOR_V02" in collector


def test_shared_v03_collector_accepts_ephemeral_ip_bind_and_listen_ports() -> None:
    collector = (SENSOR / "network_connect_qualification_collector_v01.c").read_text(
        encoding="utf-8"
    )

    assert "int allow_zero_ip_port" in collector
    assert "(port != 0U || allow_zero_ip_port)" in collector
    assert "record->operation == 1U || record->operation == 2U" in collector
