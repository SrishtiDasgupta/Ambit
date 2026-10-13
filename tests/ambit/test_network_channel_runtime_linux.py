from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_channel_capture import NetworkChannelComponentRole
from src.ambit.network_channel_runtime import (
    NetworkChannelCollectorLaunchRequest,
    NetworkChannelDnsSubject,
    NetworkChannelRuntimeError,
)
from src.ambit.network_channel_runtime_linux import collector_command


def request(tmp_path: Path, role: NetworkChannelComponentRole) -> NetworkChannelCollectorLaunchRequest:
    return NetworkChannelCollectorLaunchRequest(
        role,
        tmp_path / "collector",
        tmp_path / "sensor.bpf.o",
        tmp_path / "cgroup",
        42,
        tmp_path / f"{role.value}.raw",
        tmp_path / f"{role.value}.terminal.json",
        tmp_path / f"{role.value}.stderr",
        (
            NetworkChannelDnsSubject(
                101, 101, 1000, 1000, "worker", 555, 53, 999
            )
            if role is NetworkChannelComponentRole.DNS
            else None
        ),
    )


def test_socket_collector_command_is_shell_free_and_role_bound(tmp_path: Path) -> None:
    value = request(tmp_path, NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER)

    assert collector_command(value, 9) == (
        str(value.executable),
        str(value.bpf_object),
        "42",
        str(value.raw_output),
        str(value.terminal_output),
        "9",
    )


def test_dns_collector_command_contains_exact_verified_subject(tmp_path: Path) -> None:
    value = request(tmp_path, NetworkChannelComponentRole.DNS)

    assert collector_command(value, None) == (
        str(value.executable),
        str(value.bpf_object),
        str(value.target_cgroup),
        str(value.raw_output),
        str(value.terminal_output),
        "53",
        "101",
        "101",
        "1000",
        "1000",
        "worker",
        "42",
        "555",
    )


def test_cross_role_subject_or_readiness_inputs_are_rejected(tmp_path: Path) -> None:
    socket_request = request(
        tmp_path, NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN
    )
    dns_request = request(tmp_path, NetworkChannelComponentRole.DNS)

    with pytest.raises(NetworkChannelRuntimeError, match="socket launch"):
        collector_command(socket_request, None)
    with pytest.raises(NetworkChannelRuntimeError, match="DNS launch"):
        collector_command(dns_request, 9)
