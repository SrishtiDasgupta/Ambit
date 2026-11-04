from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import NetworkQualificationProfile


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "profile",
    (
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV4_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS,
    ),
)
def test_socket_executor_accepts_listen_accept_profiles(tmp_path: Path, profile: NetworkQualificationProfile) -> None:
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
    assert qualification_cell(profile).cell_id == f"{profile.value}-r1"


def test_listen_accept_bpf_owns_complete_join_and_loss_accounting() -> None:
    source = (ROOT / "src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c").read_text()
    production_build = (
        ROOT / "scripts/prepare_network_channel_production_v01.sh"
    ).read_text()
    for section in (
        "sys_enter_bind", "security_socket_bind", "sys_exit_bind",
        "sys_enter_listen", "security_socket_listen", "sys_exit_listen",
        "sys_enter_accept4", "fexit/inet_accept", "fexit/unix_accept",
        "sys_exit_accept4",
    ):
        assert section in source
    for counter in (
        "entries_observed", "exits_observed", "ring_events_submitted",
        "ring_reservation_failures", "pending_misses", "pending_update_failures",
        "detail_capture_failures", "join_misses", "peer_resolution_misses",
        "detail_unsupported_family", "detail_unsupported_socket_type",
        "peer_connected_state_misses", "peer_endpoint_parse_failures",
    ):
        assert counter in source
    assert "ambit_netop3_lifecycle_bound" in source
    assert "BPF_MAP_TYPE_PERCPU_ARRAY" in source
    assert "ambit_netop3_lifecycle_scratch" in source
    assert "struct pending_v03 pending = {}" not in source
    assert "pending = &scratch->pending" in source
    assert "bpf_get_socket_cookie" in source
    assert "ambit_netop3_lifecycle_unsupported_families" in source
    assert "note_unsupported_family(family)" in source
    assert "#define AMBIT_NETOP3_RING_BYTES 262144U" in source
    assert "production_ring_bytes=4194304" in production_build
    assert "-DAMBIT_NETOP3_RING_BYTES=$production_ring_bytes" in production_build
    assert "-DAMBIT_NETWORK_DNS_RING_BYTES=$production_ring_bytes" in production_build


def test_listen_accept_workload_records_three_operation_truths() -> None:
    source = (ROOT / "src/ambit/sensors/network/network_qualification_listen_accept_workload_v03.c").read_text()
    assert "bind(listener" in source
    assert "listen(listener" in source
    assert "accept4(listener" in source
    assert '\"operation\\\":\\\"bind' in source
    assert '\"operation\\\":\\\"listen' in source
    assert '\"operation\\\":\\\"accept' in source
    assert "SO_COOKIE" in source


def test_listen_accept_build_and_launcher_freeze_all_inputs() -> None:
    build = (ROOT / "scripts/prepare_network_listen_accept_v03.sh").read_text()
    playbook = (ROOT / "deploy/ansible/network_listen_accept_qualification_v03.yml").read_text()
    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_socket_listen_accept_v03.bpf.c" in build
    assert "network_qualification_listen_accept_workload_v03.c" in build
    assert "ansible_play_hosts_all | length == 1" in playbook
    assert "checksum_algorithm: sha256" in playbook
    assert "SHA256SUMS.root" in playbook
    assert "src.ambit.network_listen_accept_qualification_linux_v03_cli" in playbook
