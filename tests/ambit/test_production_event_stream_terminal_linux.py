from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.filesystem_channel_capture_run import FilesystemChannelCaptureRun
from src.ambit.filesystem_channel_runtime import (
    FilesystemChannelRuntimeResult,
    FilesystemChannelRuntimeSession,
)
from src.ambit.network_channel_capture_run import NetworkChannelCaptureRun
from src.ambit.network_channel_runtime import (
    NetworkChannelRuntimeResult,
    NetworkChannelRuntimeSession,
)
from src.ambit.process_channel_capture_run import ProcessChannelCaptureRun
from src.ambit.process_channel_runtime import (
    ProcessChannelRuntimeResult,
    ProcessChannelRuntimeSession,
)
from src.ambit.production_apptainer_launcher_linux import ProductionApptainerLaunch
from src.ambit.production_apptainer_capture_run import (
    ProductionApptainerCaptureRun,
)
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from src.ambit.production_event_stream_terminal_linux import (
    ProductionEventStreamTerminalConfiguration,
    ProductionEventStreamTerminalLinuxError,
    finalize_production_event_streams,
)
from src.ambit.production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
    ProductionSevenChannelReleasedWorkload,
)
from src.ambit.production_snapshot_capture_linux import ProductionSnapshotActivations
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadTermination,
)
from src.ambit.schemas.production_slurm_terminal import (
    ProductionSlurmTerminalHandoff,
)
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorChannelOutcome,
    SensorTerminalDisposition,
)
from src.ambit.storage.json_production_workload_execution import (
    read_production_workload_execution_observation,
)

from .test_production_seven_channel_release import configuration as release_configuration
from .test_json_production_workload_barrier import (
    ready as workload_ready,
    release as workload_release,
)


RUN_ID = "production-lifecycle-20261015-001"


class FakeProcess:
    pid = 30

    def __init__(self, result: int | BaseException) -> None:
        self.result = result
        self.returncode: int | None = None
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if isinstance(self.result, BaseException):
            raise self.result
        self.returncode = self.result
        return self.result

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15
        self.result = -15

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        self.result = -9


class _Session:
    def __init__(self, label: str, order: list[str], native: Path) -> None:
        self.label = label
        self.order = order
        self.native = native
        self.active = True
        self.fail = False

    @property
    def is_active(self) -> bool:
        return self.active

    def _finish(self) -> None:
        self.order.append(self.label)
        self.active = False
        if self.fail:
            raise RuntimeError(f"{self.label} stop failed")


class FakeProcessSession(_Session, ProcessChannelRuntimeSession):
    def stop(self) -> ProcessChannelRuntimeResult:
        self._finish()
        return ProcessChannelRuntimeResult(self.native, RUN_ID, 0, "1" * 64)


class FakeFilesystemSession(_Session, FilesystemChannelRuntimeSession):
    def stop(self) -> FilesystemChannelRuntimeResult:
        self._finish()
        return FilesystemChannelRuntimeResult(self.native, RUN_ID, 0, "2" * 64)


class FakeNetworkSession(_Session, NetworkChannelRuntimeSession):
    def stop(self) -> NetworkChannelRuntimeResult:
        self._finish()
        return NetworkChannelRuntimeResult(
            self.native,
            RUN_ID,
            (0, 0, 0),
            "3" * 64,
        )


def terminal_configuration(tmp_path: Path) -> ProductionEventStreamTerminalConfiguration:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    return ProductionEventStreamTerminalConfiguration(
        coordination_root=root,
        process_capture_relative_path="terminal/process",
        filesystem_capture_relative_path="terminal/filesystem",
        network_capture_relative_path="terminal/network",
        apptainer_capture_relative_path="terminal/apptainer",
        workload_observation_relative_path="terminal/workload-execution.json",
        slurm_handoff_relative_path="terminal/slurm-terminal-handoff.json",
        compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
        workload_timeout_seconds=30,
    )


def test_terminal_destinations_must_not_overlap(tmp_path: Path) -> None:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)

    with pytest.raises(ValueError, match="overlap"):
        ProductionEventStreamTerminalConfiguration(
            coordination_root=root,
            process_capture_relative_path="terminal/process",
            filesystem_capture_relative_path="terminal/process/filesystem",
            network_capture_relative_path="terminal/network",
            apptainer_capture_relative_path="terminal/apptainer",
            workload_observation_relative_path="terminal/workload-execution.json",
            slurm_handoff_relative_path="terminal/slurm-terminal-handoff.json",
            compatibility_manifest_path=tmp_path / "compatibility-manifest.json",
            workload_timeout_seconds=30,
        )


def ownership(
    tmp_path: Path,
    process: FakeProcess,
) -> tuple[
    ProductionSevenChannelReleasedWorkload,
    FakeProcessSession,
    FakeFilesystemSession,
    FakeNetworkSession,
    list[str],
]:
    configured = release_configuration(tmp_path)
    order: list[str] = []
    launch = ProductionApptainerLaunch(
        process=process,
        activation=configured.apptainer,
        barrier_root=tmp_path.parent / f"{tmp_path.name}-barrier",
        launch_record_path=tmp_path / "launch.json",
        stdout_path=tmp_path / "stdout",
        stderr_path=tmp_path / "stderr",
    )
    process_session = FakeProcessSession(
        "process", order, tmp_path / "native-process"
    )
    filesystem_session = FakeFilesystemSession(
        "filesystem", order, tmp_path / "native-filesystem"
    )
    network_session = FakeNetworkSession(
        "network", order, tmp_path / "native-network"
    )
    live = ProductionSevenChannelLiveInputs(
        ready=workload_ready(),
        process_session=process_session,
        filesystem_session=filesystem_session,
        network_session=network_session,
        event_stream_implementation_paths=ProductionEventStreamImplementationPaths(
            process="controls/process/implementation.json",
            filesystem="controls/filesystem/implementation.json",
            network="controls/network/implementation.json",
        ),
        snapshots=ProductionSnapshotActivations(
            credential=configured.credential,
            device=configured.device,
        ),
        slurm=configured.slurm,
        apptainer_launch=launch,
        verifier_implementation_sha256=configured.verifier_implementation_sha256,
    )
    return (
        ProductionSevenChannelReleasedWorkload(
            release=workload_release(),
            live=live,
        ),
        process_session,
        filesystem_session,
        network_session,
        order,
    )


def materializers(calls: list[tuple[str, Path, Path]]):
    def process(source: Path, destination: Path) -> ProcessChannelCaptureRun:
        calls.append(("process", source, destination))
        return ProcessChannelCaptureRun(
            destination, RUN_ID, 2, 0, SensorTerminalDisposition.COLLECTED, "4" * 64
        )

    def filesystem(source: Path, destination: Path) -> FilesystemChannelCaptureRun:
        calls.append(("filesystem", source, destination))
        return FilesystemChannelCaptureRun(
            destination, RUN_ID, 1, 0, SensorTerminalDisposition.COLLECTED, "5" * 64
        )

    def network(source: Path, destination: Path) -> NetworkChannelCaptureRun:
        calls.append(("network", source, destination))
        return NetworkChannelCaptureRun(
            destination, RUN_ID, 5, 0, SensorTerminalDisposition.COLLECTED, "6" * 64
        )

    return process, filesystem, network


def apptainer_materializer(
    calls: list[tuple[str, Path, Path]],
):
    def materialize(
        *,
        coordination_root: Path,
        compatibility_manifest_path: Path,
        workload_observation_relative_path: str,
        destination: Path,
    ) -> ProductionApptainerCaptureRun:
        assert workload_observation_relative_path == "terminal/workload-execution.json"
        assert compatibility_manifest_path.name == "compatibility-manifest.json"
        calls.append(("apptainer", coordination_root, destination))
        observed = read_production_workload_execution_observation(
            coordination_root / workload_observation_relative_path
        )
        return ProductionApptainerCaptureRun(
            directory=destination,
            run_id=observed.run_id,
            outcome=SensorChannelOutcome(
                channel=SensorChannel.APPTAINER,
                disposition=SensorTerminalDisposition.COLLECTED,
                evidence_artifact_ids=("apptainer-terminal-outcome",),
                observed_records=1,
                lost_records=0,
                reason_code=None,
            ),
            workload_termination=observed.termination,
            release_sha256=observed.workload_release_sha256,
            manifest_sha256="8" * 64,
            precondition_artifact_sha256=(),
        )

    return materialize


def slurm_handoff_materializer(calls: list[tuple[str, Path, Path]]):
    def materialize(
        *,
        coordination_root: Path,
        compatibility_manifest_path: Path,
        workload_observation_relative_path: str,
        destination: Path,
    ) -> ProductionSlurmTerminalHandoff:
        assert compatibility_manifest_path.name == "compatibility-manifest.json"
        observed = read_production_workload_execution_observation(
            coordination_root / workload_observation_relative_path
        )
        calls.append(("slurm-handoff", coordination_root, destination))
        return ProductionSlurmTerminalHandoff(
            run_id=observed.run_id,
            created_at_utc=datetime(2026, 10, 15, 14, 0, tzinfo=timezone.utc),
            job_id=14156,
            step_id="14156.0",
            subject_sha256=workload_release().subject_sha256,
            workload_release_sha256=observed.workload_release_sha256,
            workload_execution_sha256="2" * 64,
            slurm_precondition_sha256="3" * 64,
            compatibility_manifest_sha256="4" * 64,
        )

    return materialize


def test_nonzero_workload_exit_is_observed_separately_from_clean_trace(
    tmp_path: Path,
) -> None:
    configured = terminal_configuration(tmp_path)
    released, process, filesystem, network, order = ownership(tmp_path, FakeProcess(17))
    calls: list[tuple[str, Path, Path]] = []
    process_materializer, filesystem_materializer, network_materializer = materializers(calls)

    result = finalize_production_event_streams(
        configuration=configured,
        released=released,
        process_materializer=process_materializer,
        filesystem_materializer=filesystem_materializer,
        network_materializer=network_materializer,
        apptainer_materializer=apptainer_materializer(calls),
        slurm_handoff_materializer=slurm_handoff_materializer(calls),
    )

    assert result.workload.termination is ProductionWorkloadTermination.EXITED
    assert result.workload.exit_code == 17
    assert result.failure_codes == ()
    assert order == ["network", "filesystem", "process"]
    assert [item[0] for item in calls] == [
        "network",
        "filesystem",
        "process",
        "apptainer",
        "slurm-handoff",
    ]
    assert result.apptainer is not None
    assert result.slurm_handoff is not None
    assert read_production_workload_execution_observation(
        configured.coordination_root / configured.workload_observation_relative_path
    ) == result.workload


def test_timeout_terminates_owned_workload_then_drains_collectors(
    tmp_path: Path,
) -> None:
    configured = terminal_configuration(tmp_path)
    timeout = subprocess.TimeoutExpired(("apptainer",), 30)
    child = FakeProcess(timeout)
    released, process, filesystem, network, order = ownership(tmp_path, child)
    materialize = materializers([])

    result = finalize_production_event_streams(
        configuration=configured,
        released=released,
        process_materializer=materialize[0],
        filesystem_materializer=materialize[1],
        network_materializer=materialize[2],
        apptainer_materializer=apptainer_materializer([]),
        slurm_handoff_materializer=slurm_handoff_materializer([]),
    )

    assert result.workload.termination is ProductionWorkloadTermination.TIMED_OUT
    assert result.workload.exit_code is None
    assert child.terminated is True
    assert order == ["network", "filesystem", "process"]


def test_wait_observation_failure_is_explicit_and_still_drains_collectors(
    tmp_path: Path,
) -> None:
    configured = terminal_configuration(tmp_path)
    child = FakeProcess(OSError("wait unavailable"))
    released, process, filesystem, network, order = ownership(tmp_path, child)
    materialize = materializers([])

    result = finalize_production_event_streams(
        configuration=configured,
        released=released,
        process_materializer=materialize[0],
        filesystem_materializer=materialize[1],
        network_materializer=materialize[2],
        apptainer_materializer=apptainer_materializer([]),
        slurm_handoff_materializer=slurm_handoff_materializer([]),
    )

    assert (
        result.workload.termination
        is ProductionWorkloadTermination.OBSERVATION_FAILED
    )
    assert result.workload.reason_code == "workload-wait-failed"
    assert child.terminated is True
    assert order == ["network", "filesystem", "process"]


def test_stop_failure_does_not_prevent_other_collectors_from_sealing(
    tmp_path: Path,
) -> None:
    configured = terminal_configuration(tmp_path)
    released, process, filesystem, network, order = ownership(tmp_path, FakeProcess(0))
    network.fail = True
    calls: list[tuple[str, Path, Path]] = []
    materialize = materializers(calls)

    with pytest.raises(ProductionEventStreamTerminalLinuxError) as captured:
        finalize_production_event_streams(
            configuration=configured,
            released=released,
            process_materializer=materialize[0],
            filesystem_materializer=materialize[1],
            network_materializer=materialize[2],
            apptainer_materializer=apptainer_materializer(calls),
            slurm_handoff_materializer=slurm_handoff_materializer(calls),
        )

    assert captured.value.result.failure_codes == (
        "network-collector-finalization-failed",
    )
    assert order == ["network", "filesystem", "process"]
    assert [item[0] for item in calls] == [
        "filesystem",
        "process",
        "apptainer",
        "slurm-handoff",
    ]


def test_materialization_failure_is_trace_failure_and_other_channels_continue(
    tmp_path: Path,
) -> None:
    configured = terminal_configuration(tmp_path)
    released, process, filesystem, network, order = ownership(tmp_path, FakeProcess(0))
    calls: list[tuple[str, Path, Path]] = []
    materialize = list(materializers(calls))

    def fail(source: Path, destination: Path) -> FilesystemChannelCaptureRun:
        calls.append(("filesystem", source, destination))
        raise ValueError("bad evidence")

    materialize[1] = fail
    with pytest.raises(ProductionEventStreamTerminalLinuxError) as captured:
        finalize_production_event_streams(
            configuration=configured,
            released=released,
            process_materializer=materialize[0],
            filesystem_materializer=materialize[1],
            network_materializer=materialize[2],
            apptainer_materializer=apptainer_materializer(calls),
            slurm_handoff_materializer=slurm_handoff_materializer(calls),
        )

    assert captured.value.result.failure_codes == (
        "filesystem-channel-materialization-failed",
    )
    assert "filesystem-channel-materialization-failed=bad evidence" in str(
        captured.value
    )
    assert order == ["network", "filesystem", "process"]
    assert [item[0] for item in calls] == [
        "network",
        "filesystem",
        "process",
        "apptainer",
        "slurm-handoff",
    ]


def test_observation_publication_failure_retains_all_available_channel_captures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured = terminal_configuration(tmp_path)
    released, process, filesystem, network, order = ownership(tmp_path, FakeProcess(0))
    calls: list[tuple[str, Path, Path]] = []
    materialize = materializers(calls)

    def fail(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise OSError("storage unavailable")

    monkeypatch.setattr(
        "src.ambit.production_event_stream_terminal_linux."
        "write_production_workload_execution_observation",
        fail,
    )
    with pytest.raises(ProductionEventStreamTerminalLinuxError) as captured:
        finalize_production_event_streams(
            configuration=configured,
            released=released,
            process_materializer=materialize[0],
            filesystem_materializer=materialize[1],
            network_materializer=materialize[2],
            apptainer_materializer=apptainer_materializer(calls),
            slurm_handoff_materializer=slurm_handoff_materializer(calls),
        )

    assert order == ["network", "filesystem", "process"]
    assert [item[0] for item in calls] == [
        "network",
        "filesystem",
        "process",
        "apptainer",
    ]
    assert captured.value.result.failure_codes == (
        "apptainer-channel-materialization-failed",
        "slurm-terminal-handoff-publication-failed",
        "workload-observation-publication-failed",
    )
    assert captured.value.result.network is not None
    assert captured.value.result.filesystem is not None
    assert captured.value.result.process is not None
    assert captured.value.result.apptainer is None
    assert captured.value.result.slurm_handoff is None
