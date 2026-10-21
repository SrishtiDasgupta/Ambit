from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.production_negative_collector_failure_linux as fault_module
from src.ambit.network_channel_capture import NetworkChannelComponentRole
from src.ambit.network_channel_runtime_linux import NetworkChannelLinuxCollectorHandle
from src.ambit.production_negative_collector_failure_linux import (
    ProductionNegativeCollectorFailureLinuxError,
    inject_network_collector_terminal_failure,
)

from .test_production_event_stream_terminal_linux import FakeProcess, ownership


class _CollectorProcess:
    pid = 443700

    def __init__(self) -> None:
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def kill(self) -> None:
        self.returncode = -9


def test_injects_exact_native_network_collector_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    released, _, _, network, _ = ownership(tmp_path, FakeProcess(0))
    process = _CollectorProcess()
    handle = NetworkChannelLinuxCollectorHandle(
        NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
        process,  # type: ignore[arg-type]
        None,
    )
    network.handles = [
        (NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER, handle)
    ]
    monkeypatch.setattr(fault_module, "observe_process_start_ticks", lambda pid: 99123)
    destination = tmp_path / "n07-injection.json"

    digest = inject_network_collector_terminal_failure(released, destination)

    payload = destination.read_bytes()
    document = json.loads(payload)
    assert hashlib.sha256(payload).hexdigest() == digest
    assert document["collector_role"] == "socket-lifecycle-transfer"
    assert document["collector_pid"] == process.pid
    assert document["collector_process_start_ticks"] == 99123
    assert document["signal"] == 9
    assert process.returncode == -9


def test_refuses_an_already_terminal_collector(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    released, _, _, network, _ = ownership(tmp_path, FakeProcess(0))
    process = _CollectorProcess()
    process.returncode = -9
    network.handles = [
        (
            NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
            NetworkChannelLinuxCollectorHandle(
                NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
                process,  # type: ignore[arg-type]
                None,
            ),
        )
    ]
    monkeypatch.setattr(fault_module, "observe_process_start_ticks", lambda pid: 99123)

    with pytest.raises(
        ProductionNegativeCollectorFailureLinuxError,
        match="already terminal",
    ):
        inject_network_collector_terminal_failure(
            released,
            tmp_path / "n07-injection.json",
        )
