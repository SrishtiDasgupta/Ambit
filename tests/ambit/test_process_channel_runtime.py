from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from src.ambit.process_channel_capture_run import materialize_process_channel_capture
from src.ambit.process_channel_runtime import (
    ProcessChannelCollectorLaunchRequest,
    ProcessChannelRuntimeConfiguration,
    ProcessChannelRuntimeError,
    activate_process_channel_runtime,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
from tests.ambit.test_jsonl_process_sensor_records import (
    context,
    fork,
    started,
    stopped,
)


@dataclass
class Handle:
    request: ProcessChannelCollectorLaunchRequest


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

    def start_collector(self, request: ProcessChannelCollectorLaunchRequest) -> Handle:
        self.actions.append("start")
        source_context = replace(
            context(),
            target_cgroup_id=request.target_cgroup_id,
            target_cgroup_path=str(request.target_cgroup),
            scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
            ring_buffer_capacity_bytes=request.ring_capacity_bytes,
            drain_interval_microseconds=request.drain_interval_microseconds,
        )
        terminal = replace(
            stopped(),
            boot_ns=103,
            kernel_events_observed=1 + self.loss,
            ring_events_submitted=1,
            ring_reservation_failures=self.loss,
            userspace_events_received=1,
            events_written=1,
        )
        request.final_output.write_bytes(
            b"".join(
                encode_process_sensor_record(item)
                for item in (source_context, started(), fork(), terminal)
            )
        )
        request.stderr_output.write_bytes(b"")
        return Handle(request)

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


def _configuration(tmp_path: Path) -> ProcessChannelRuntimeConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    return ProcessChannelRuntimeConfiguration(
        run_id="production-process-runtime-001",
        output_directory=tmp_path / "native-capture",
        cluster_name="white-lion",
        target_cgroup=cgroup,
        target_cgroup_id=42,
        collector=_artifact(tmp_path / "collector"),
        bpf_object=_artifact(tmp_path / "process.bpf.o"),
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        readiness_timeout_seconds=7,
        stop_timeout_seconds=11,
    )


def test_runtime_activates_before_workload_and_seals_native_capture(
    tmp_path: Path,
) -> None:
    system = FakeSystem()
    configuration = _configuration(tmp_path)

    session = activate_process_channel_runtime(configuration, system=system)

    assert system.actions == ["start", "ready"]
    assert not configuration.output_directory.exists()
    result = session.stop()
    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]
    assert result.collector_exit_code == 0
    manifest = json.loads(
        (configuration.output_directory / "manifest.json").read_bytes()
    )
    assert manifest["schema_version"] == (
        "ambit.process-channel-native-capture-manifest/v0.1"
    )
    assert {item["name"] for item in manifest["files"]} == {
        "collector.stderr",
        "process.jsonl",
        "runtime-provenance.json",
    }
    finalized = materialize_process_channel_capture(
        configuration.output_directory, tmp_path / "finalized"
    )
    assert finalized.event_count == 1
    assert finalized.disposition is SensorTerminalDisposition.COLLECTED


def test_readiness_failure_stops_collector_and_retains_failure(tmp_path: Path) -> None:
    system = FakeSystem(readiness_failure=True)
    configuration = _configuration(tmp_path)

    with pytest.raises(ProcessChannelRuntimeError, match="readiness"):
        activate_process_channel_runtime(configuration, system=system)

    assert system.actions == ["start", "ready", "request-stop", "wait-stop"]
    failure = json.loads(
        (configuration.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-readiness-failed"
    assert not (configuration.output_directory / "manifest.json").exists()


def test_unexpected_exit_fails_closed_and_retains_evidence(tmp_path: Path) -> None:
    system = FakeSystem(exit_code=70)
    configuration = _configuration(tmp_path)
    session = activate_process_channel_runtime(configuration, system=system)

    with pytest.raises(ProcessChannelRuntimeError, match="exit status"):
        session.stop()

    failure = json.loads(
        (configuration.output_directory / "runtime-failure.json").read_bytes()
    )
    assert failure["failure_code"] == "collector-exit-invalid"


def test_finalized_incomplete_exit_retains_failed_channel_outcome(
    tmp_path: Path,
) -> None:
    system = FakeSystem(exit_code=4, loss=1)
    configuration = _configuration(tmp_path)

    session = activate_process_channel_runtime(configuration, system=system)
    result = session.stop()
    finalized = materialize_process_channel_capture(
        result.output_directory, tmp_path / "finalized"
    )

    assert result.collector_exit_code == 4
    assert finalized.disposition is SensorTerminalDisposition.FAILED
    assert finalized.lost_record_count == 1


def test_runtime_rejects_nonqualified_operating_point(tmp_path: Path) -> None:
    configuration = replace(
        _configuration(tmp_path), drain_interval_microseconds=50_000
    )

    with pytest.raises(ProcessChannelRuntimeError, match="operating point"):
        activate_process_channel_runtime(configuration, system=FakeSystem())
