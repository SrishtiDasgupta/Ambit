from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from src.ambit.filesystem_channel_capture_run import (
    materialize_filesystem_channel_capture,
)
from src.ambit.filesystem_channel_runtime import (
    FilesystemChannelCollectorLaunchRequest,
    FilesystemChannelPlatformIdentity,
    FilesystemChannelRuntimeConfiguration,
    FilesystemChannelRuntimeError,
    activate_filesystem_channel_runtime,
)
from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from tests.ambit.test_filesystem_sensor_abi import raw_record
from tests.ambit.test_filesystem_sensor_capture import terminal


@dataclass
class Handle:
    request: FilesystemChannelCollectorLaunchRequest


class FakeSystem:
    def __init__(
        self,
        *,
        readiness_failure: bool = False,
        stop_failure: bool = False,
        exit_code: int = 0,
        loss: int = 0,
    ) -> None:
        self.readiness_failure = readiness_failure
        self.stop_failure = stop_failure
        self.exit_code = exit_code
        self.loss = loss
        self.actions: list[str] = []

    def cgroup_id(self, path: Path) -> int:
        del path
        return 42

    def boot_time_ns(self) -> int:
        return 1

    def platform_identity(self) -> FilesystemChannelPlatformIdentity:
        return FilesystemChannelPlatformIdentity(
            node_name="white-lion-node3",
            effective_user_id=0,
            boot_id="00000000-0000-4000-8000-000000000001",
            kernel_release="5.15.0-194-generic",
            btf_sha256="0" * 64,
        )

    def start_collector(self, request: FilesystemChannelCollectorLaunchRequest) -> Handle:
        self.actions.append("start")
        request.raw_output.write_bytes(encode_filesystem_open_record(raw_record()))
        report = terminal(
            disposition="detected-incomplete" if self.loss else "clean"
        )
        report["kernel_operations_observed"] = 1 + self.loss
        report["ring_reservation_failures"] = self.loss
        request.terminal_output.write_text(
            json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n"
        )
        request.stderr_output.write_bytes(b"")
        return Handle(request)

    def collector_pid(self, handle: Handle) -> int:
        del handle
        return 4321

    def wait_ready(self, handle: Handle, timeout_seconds: int) -> None:
        del handle
        assert timeout_seconds == 7
        self.actions.append("ready")
        if self.readiness_failure:
            raise RuntimeError("injected readiness failure")

    def request_stop(self, handle: Handle) -> None:
        del handle
        self.actions.append("request-stop")

    def wait_stopped(self, handle: Handle, timeout_seconds: int) -> int:
        del handle
        assert timeout_seconds == 11
        self.actions.append("wait-stop")
        if self.stop_failure:
            raise RuntimeError("collector stop timed out")
        return self.exit_code


def _artifact(path: Path) -> Path:
    path.write_bytes(b"artifact")
    path.chmod(0o500)
    return path


def _configuration(tmp_path: Path) -> FilesystemChannelRuntimeConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    return FilesystemChannelRuntimeConfiguration(
        run_id="production-filesystem-runtime-001",
        output_directory=tmp_path / "native-capture",
        cluster_name="white-lion",
        target_cgroup=cgroup,
        target_cgroup_id=42,
        collector=_artifact(tmp_path / "collector"),
        bpf_object=_artifact(tmp_path / "filesystem.bpf.o"),
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        readiness_timeout_seconds=7,
        stop_timeout_seconds=11,
    )


def test_runtime_gates_workload_and_materializes_clean_channel(tmp_path: Path) -> None:
    system = FakeSystem()
    configuration = _configuration(tmp_path)

    session = activate_filesystem_channel_runtime(configuration, system=system)

    assert system.actions == ["start", "ready"]
    assert not configuration.output_directory.exists()
    result = session.stop()
    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]
    assert result.collector_exit_code == 0
    manifest = json.loads(
        (configuration.output_directory / "manifest.json").read_bytes()
    )
    assert manifest["schema_version"] == (
        "ambit.filesystem-channel-native-capture-manifest/v0.1"
    )
    assert {item["name"] for item in manifest["files"]} == {
        "collector-terminal.json",
        "collector.stderr",
        "context.jsonl",
        "filesystem.raw",
        "runtime-provenance.json",
    }
    finalized = materialize_filesystem_channel_capture(
        result.output_directory, tmp_path / "finalized"
    )
    assert finalized.event_count == 1
    assert finalized.lost_record_count == 0
    assert finalized.disposition is SensorTerminalDisposition.COLLECTED


def test_readiness_failure_stops_and_retains_unsealed_evidence(tmp_path: Path) -> None:
    system = FakeSystem(readiness_failure=True)
    configuration = _configuration(tmp_path)

    with pytest.raises(FilesystemChannelRuntimeError, match="activation"):
        activate_filesystem_channel_runtime(configuration, system=system)

    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]
    failure = json.loads(
        (configuration.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-activation-failed"
    assert not (configuration.output_directory / "manifest.json").exists()


def test_incomplete_terminal_becomes_failed_channel_outcome(tmp_path: Path) -> None:
    system = FakeSystem(exit_code=1, loss=1)
    configuration = _configuration(tmp_path)

    result = activate_filesystem_channel_runtime(configuration, system=system).stop()
    finalized = materialize_filesystem_channel_capture(
        result.output_directory, tmp_path / "finalized"
    )

    assert result.collector_exit_code == 1
    assert finalized.disposition is SensorTerminalDisposition.FAILED
    assert finalized.lost_record_count == 1


def test_runtime_rejects_wrong_cgroup_or_operating_point(tmp_path: Path) -> None:
    configuration = _configuration(tmp_path)
    wrong_cgroup = FakeSystem()
    wrong_cgroup.cgroup_id = lambda path: 43  # type: ignore[method-assign]
    with pytest.raises(FilesystemChannelRuntimeError, match="cgroup identity"):
        activate_filesystem_channel_runtime(configuration, system=wrong_cgroup)

    wrong_setting = replace(configuration, drain_interval_microseconds=2_000)
    with pytest.raises(FilesystemChannelRuntimeError, match="operating point"):
        activate_filesystem_channel_runtime(wrong_setting, system=FakeSystem())
