from __future__ import annotations

import json
from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_channel_capture import NetworkChannelComponentRole
from src.ambit.network_channel_capture_run import materialize_network_channel_capture
from src.ambit.network_channel_runtime import (
    NetworkChannelCollectorLaunchRequest,
    NetworkChannelDnsSubject,
    NetworkChannelRuntimeConfiguration,
    NetworkChannelRuntimeError,
    activate_network_channel_runtime,
)
from tests.ambit.test_network_channel_capture import components
from tests.ambit.test_network_sensor_records import context
from src.ambit.schemas.network_sensor_records import NetworkSensorScopeMatch


@dataclass
class Handle:
    role: NetworkChannelComponentRole


class FakeSystem:
    def __init__(
        self,
        *,
        readiness_failure: NetworkChannelComponentRole | None = None,
        stop_failure: NetworkChannelComponentRole | None = None,
        exit_codes: dict[NetworkChannelComponentRole, int] | None = None,
    ) -> None:
        self.readiness_failure = readiness_failure
        self.stop_failure = stop_failure
        self.exit_codes = exit_codes or {}
        self.actions: list[str] = []
        self.payloads = {item.role: item for item in components()}

    def cgroup_id(self, path: Path) -> int:
        del path
        return 42

    def verify_dns_subject(
        self, subject: NetworkChannelDnsSubject, target_cgroup: Path
    ) -> None:
        del subject, target_cgroup
        self.actions.append("verify-subject")

    def start_collector(self, request: NetworkChannelCollectorLaunchRequest) -> Handle:
        self.actions.append(f"start:{request.role.value}")
        component = self.payloads[request.role]
        request.raw_output.write_bytes(component.raw_payload)
        request.stderr_output.write_bytes(b"")
        request.terminal_output.write_bytes(component.terminal_payload)
        return Handle(request.role)

    def wait_ready(self, handle: Handle, timeout_seconds: int) -> None:
        assert timeout_seconds == 7
        self.actions.append(f"ready:{handle.role.value}")
        if handle.role is self.readiness_failure:
            raise RuntimeError("injected readiness failure")

    def request_stop(self, handle: Handle) -> None:
        self.actions.append(f"request-stop:{handle.role.value}")

    def wait_stopped(self, handle: Handle, timeout_seconds: int) -> int:
        assert timeout_seconds == 11
        self.actions.append(f"wait-stop:{handle.role.value}")
        if handle.role is self.stop_failure:
            raise RuntimeError(f"{handle.role.value} collector stop timed out")
        return self.exit_codes.get(handle.role, 0)


def executable(path: Path) -> Path:
    path.write_bytes(b"executable")
    path.chmod(0o500)
    return path


def configuration(tmp_path: Path) -> NetworkChannelRuntimeConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    channel_context = replace(
        context(),
        target_cgroup_path=str(cgroup),
        scope_match=NetworkSensorScopeMatch.EXACT,
        started_boot_ns=1,
    )
    return NetworkChannelRuntimeConfiguration(
        run_id="production-network-runtime-001",
        output_directory=tmp_path / "native-capture",
        context=channel_context,
        target_cgroup=cgroup,
        socket_lifecycle_transfer_collector=executable(
            tmp_path / "lifecycle-collector"
        ),
        socket_lifecycle_transfer_bpf=executable(tmp_path / "lifecycle.bpf.o"),
        socket_connect_shutdown_collector=executable(
            tmp_path / "connect-collector"
        ),
        socket_connect_shutdown_bpf=executable(tmp_path / "connect.bpf.o"),
        dns_collector=executable(tmp_path / "dns-collector"),
        dns_bpf=executable(tmp_path / "dns.bpf.o"),
        dns_subject=NetworkChannelDnsSubject(
            pid=101,
            tgid=101,
            uid=1000,
            gid=1000,
            comm="worker",
            network_namespace_inode=4026531840,
            server_port=53,
            process_start_ticks=999,
        ),
        readiness_timeout_seconds=7,
        stop_timeout_seconds=11,
    )


def test_runtime_starts_all_collectors_before_workload_release_and_seals(
    tmp_path: Path,
) -> None:
    system = FakeSystem()
    config = configuration(tmp_path)

    session = activate_network_channel_runtime(config, system=system)

    assert not config.output_directory.exists()
    assert [item.split(":", 1)[0] for item in system.actions] == [
        "verify-subject",
        "start", "start", "start", "ready", "ready", "ready"
    ]
    result = session.stop()
    assert result.output_directory == config.output_directory
    assert result.run_id == config.run_id
    assert result.collector_exit_codes == (0, 0, 0)
    assert all(
        action.startswith("request-stop:")
        for action in system.actions[7:10]
    )
    assert all(
        action.startswith("wait-stop:")
        for action in system.actions[10:13]
    )
    manifest = json.loads((config.output_directory / "manifest.json").read_bytes())
    assert manifest["schema_version"] == (
        "ambit.network-channel-native-capture-manifest/v0.1"
    )
    assert {item["name"] for item in manifest["files"]} == {
        "context.jsonl",
        "dns.raw",
            "dns.stderr",
        "dns.terminal.json",
            "runtime-provenance.json",
        "socket-connect-shutdown.raw",
            "socket-connect-shutdown.stderr",
        "socket-connect-shutdown.terminal.json",
        "socket-lifecycle-transfer.raw",
            "socket-lifecycle-transfer.stderr",
        "socket-lifecycle-transfer.terminal.json",
    }
    finalized = materialize_network_channel_capture(
        config.output_directory, tmp_path / "finalized"
    )
    assert finalized.event_count == 3


def test_readiness_failure_stops_every_started_collector_and_retains_evidence(
    tmp_path: Path,
) -> None:
    failed_role = NetworkChannelComponentRole.DNS
    system = FakeSystem(readiness_failure=failed_role)
    config = configuration(tmp_path)

    with pytest.raises(NetworkChannelRuntimeError, match="readiness"):
        activate_network_channel_runtime(config, system=system)

    assert config.output_directory.is_dir()
    assert not (config.output_directory / "manifest.json").exists()
    failure = json.loads(
        (config.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-readiness-failed"
    assert failure["failed_role"] == "dns"
    assert len(
        [item for item in system.actions if item.startswith("request-stop:")]
    ) == 3
    assert len(
        [item for item in system.actions if item.startswith("wait-stop:")]
    ) == 3


def test_unexpected_collector_exit_fails_closed_and_retains_evidence(
    tmp_path: Path,
) -> None:
    system = FakeSystem(
        exit_codes={NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN: 70}
    )
    config = configuration(tmp_path)
    session = activate_network_channel_runtime(config, system=system)

    with pytest.raises(NetworkChannelRuntimeError, match="exit status"):
        session.stop()

    assert config.output_directory.is_dir()
    assert not (config.output_directory / "manifest.json").exists()
    failure = json.loads(
        (config.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-exit-invalid"


def test_readiness_cleanup_failure_cannot_masquerade_as_declared_readiness_cell(
    tmp_path: Path,
) -> None:
    system = FakeSystem(
        readiness_failure=NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
        stop_failure=NetworkChannelComponentRole.DNS,
    )
    config = configuration(tmp_path)

    with pytest.raises(NetworkChannelRuntimeError, match="cleanup"):
        activate_network_channel_runtime(config, system=system)

    failure = json.loads(
        (config.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-readiness-cleanup-failed"
    assert "dns collector stop timed out" in failure["detail"]


def test_configuration_requires_context_and_cgroup_identity_agreement(
    tmp_path: Path,
) -> None:
    config = configuration(tmp_path)
    wrong = NetworkChannelRuntimeConfiguration(
        **{
            **config.__dict__,
            "target_cgroup_id": config.context.target_cgroup_id + 1,
        }
    )

    with pytest.raises(NetworkChannelRuntimeError, match="cgroup identity"):
        activate_network_channel_runtime(wrong, system=FakeSystem())
