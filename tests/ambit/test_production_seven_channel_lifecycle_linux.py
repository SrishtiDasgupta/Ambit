from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeSession
from src.ambit.network_channel_runtime import NetworkChannelRuntimeSession
from src.ambit.process_channel_runtime import ProcessChannelRuntimeSession
from src.ambit.production_apptainer_launcher_linux import ProductionApptainerLaunch
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
)
from src.ambit.production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLifecycleLinuxError,
    ProductionSevenChannelLiveInputs,
    abort_production_seven_channel_pre_release,
    release_production_seven_channel_workload,
)
from src.ambit.production_snapshot_capture_linux import (
    ProductionSnapshotActivations,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionWorkloadRelease,
)
from src.ambit.schemas.sensor_bundle import SensorChannel

from .test_production_seven_channel_release import configuration
from .test_json_production_workload_barrier import (
    ready as barrier_ready,
    release as barrier_release,
)


class FakeProcess:
    pid = 30

    def __init__(self) -> None:
        self.returncode: int | None = None
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0 if self.returncode is None else self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9


class _FakeSession:
    label: str

    def __init__(self, label: str, order: list[str]) -> None:
        self.label = label
        self.order = order
        self.active = True
        self.fail_abort = False

    @property
    def is_active(self) -> bool:
        return self.active

    def abort(self, reason: str) -> None:
        self.order.append(self.label)
        self.active = False
        assert reason in {
            "seven-channel-precondition-or-release-failed",
            "seven-channel-pre-release-cancelled",
        }
        if self.fail_abort:
            raise RuntimeError(f"{self.label} cleanup failed")


class FakeProcessSession(_FakeSession, ProcessChannelRuntimeSession):
    pass


class FakeFilesystemSession(_FakeSession, FilesystemChannelRuntimeSession):
    pass


class FakeNetworkSession(_FakeSession, NetworkChannelRuntimeSession):
    pass


def inputs(tmp_path: Path) -> tuple[ProductionSevenChannelLiveInputs, list[str], FakeProcess]:
    configured = configuration(tmp_path)
    order: list[str] = []
    process = FakeProcess()
    launch = ProductionApptainerLaunch(
        process=process,
        activation=configured.apptainer,
        barrier_root=tmp_path.parent / f"{tmp_path.name}-barrier",
        launch_record_path=tmp_path / "apptainer-launch.json",
        stdout_path=tmp_path / "apptainer.stdout",
        stderr_path=tmp_path / "apptainer.stderr",
    )
    return (
        ProductionSevenChannelLiveInputs(
            ready=barrier_ready(),
            process_session=FakeProcessSession("process", order),
            filesystem_session=FakeFilesystemSession("filesystem", order),
            network_session=FakeNetworkSession("network", order),
            event_stream_implementation_paths=(
                ProductionEventStreamImplementationPaths(
                    process="controls/process/implementation.json",
                    filesystem="controls/filesystem/implementation.json",
                    network="controls/network/implementation.json",
                )
            ),
            snapshots=ProductionSnapshotActivations(
                credential=configured.credential,
                device=configured.device,
            ),
            slurm=configured.slurm,
            apptainer_launch=launch,
            verifier_implementation_sha256=(
                configured.verifier_implementation_sha256
            ),
        ),
        order,
        process,
    )


def test_success_publishes_exact_seven_channel_set_without_cleanup(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)
    sentinel = barrier_release()
    captured: dict[str, object] = {}
    configured = configuration(tmp_path)
    event_streams = ProductionEventStreamActivations(
        process=configured.process,
        filesystem=configured.filesystem,
        network=configured.network,
    )

    def coordinate(**kwargs: object) -> ProductionWorkloadRelease:
        captured.update(kwargs)
        return sentinel

    result = release_production_seven_channel_workload(
        coordination_root=tmp_path / "coordination",
        compatibility_manifest_path=tmp_path / "compatibility.json",
        expected_compatibility_manifest_sha256="f" * 64,
        command_argv=sentinel.command_argv,
        live=live,
        coordinator=coordinate,
        event_activation_builder=lambda **kwargs: event_streams,
    )

    assert result.release is sentinel
    assert result.live is live
    assert captured["configuration"].process is event_streams.process
    assert captured["configuration"].credential is live.snapshots.credential
    assert captured["configuration"].slurm is live.slurm
    assert captured["configuration"].apptainer is live.apptainer_launch.activation
    assert captured["barrier_root"] == live.apptainer_launch.barrier_root
    assert tuple(channel for channel, _ in captured["configuration"].verifier_implementation_sha256) == tuple(SensorChannel)
    assert order == []
    assert process.terminated is False


def test_release_failure_aborts_collectors_in_reverse_start_order_then_child(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)

    def fail(**kwargs: object) -> ProductionWorkloadRelease:
        del kwargs
        raise ValueError("rejected")

    with pytest.raises(
        ProductionSevenChannelLifecycleLinuxError,
        match="release transaction failed",
    ) as captured:
        release_production_seven_channel_workload(
            coordination_root=tmp_path / "coordination",
            compatibility_manifest_path=tmp_path / "compatibility.json",
            expected_compatibility_manifest_sha256="f" * 64,
            command_argv=("/opt/ambit/workload",),
            live=live,
            coordinator=fail,
            event_activation_builder=lambda **kwargs: ProductionEventStreamActivations(
                process=configuration(tmp_path).process,
                filesystem=configuration(tmp_path).filesystem,
                network=configuration(tmp_path).network,
            ),
        )

    assert isinstance(captured.value.__cause__, ValueError)
    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True


def test_invalid_terminal_session_fails_closed_before_coordinator(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)
    live.filesystem_session.active = False
    called = False
    builder_called = False

    def coordinate(**kwargs: object) -> ProductionWorkloadRelease:
        del kwargs
        nonlocal called
        called = True
        raise AssertionError("unreachable")

    def build(**kwargs: object) -> ProductionEventStreamActivations:
        del kwargs
        nonlocal builder_called
        builder_called = True
        raise AssertionError("unreachable")

    with pytest.raises(ProductionSevenChannelLifecycleLinuxError, match="not live"):
        release_production_seven_channel_workload(
            coordination_root=tmp_path / "coordination",
            compatibility_manifest_path=tmp_path / "compatibility.json",
            expected_compatibility_manifest_sha256="f" * 64,
            command_argv=("/opt/ambit/workload",),
            live=live,
            coordinator=coordinate,
            event_activation_builder=build,
        )

    assert called is False
    assert builder_called is False
    assert order == ["network", "process"]
    assert process.terminated is True


def test_cleanup_attempts_every_owner_and_reports_cleanup_failure(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)
    live.network_session.fail_abort = True

    with pytest.raises(
        ProductionSevenChannelLifecycleLinuxError,
        match="cleanup failures: network",
    ):
        release_production_seven_channel_workload(
            coordination_root=tmp_path / "coordination",
            compatibility_manifest_path=tmp_path / "compatibility.json",
            expected_compatibility_manifest_sha256="f" * 64,
            command_argv=("/opt/ambit/workload",),
            live=live,
            coordinator=lambda **kwargs: (_ for _ in ()).throw(ValueError("bad")),
            event_activation_builder=lambda **kwargs: ProductionEventStreamActivations(
                process=configuration(tmp_path).process,
                filesystem=configuration(tmp_path).filesystem,
                network=configuration(tmp_path).network,
            ),
        )

    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True


def test_pre_release_cancellation_stops_every_owner_in_reverse_order(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)

    result = abort_production_seven_channel_pre_release(live)

    assert result.reason == "seven-channel-pre-release-cancelled"
    assert result.owner_order == (
        "network",
        "filesystem",
        "process",
        "apptainer",
    )
    assert result.stopped_owners == result.owner_order
    assert result.already_inactive_owners == ()
    assert result.failed_owners == ()
    assert order == ["network", "filesystem", "process"]
    assert process.terminated is True


def test_pre_release_cancellation_attempts_all_owners_and_retains_failures(
    tmp_path: Path,
) -> None:
    live, order, process = inputs(tmp_path)
    live.network_session.fail_abort = True
    live.filesystem_session.active = False

    result = abort_production_seven_channel_pre_release(live)

    assert result.stopped_owners == ("process", "apptainer")
    assert result.already_inactive_owners == ("filesystem",)
    assert result.failed_owners == ("network",)
    assert order == ["network", "process"]
    assert process.terminated is True
