from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.filesystem_channel_runtime import (
    FilesystemChannelRuntimeResult,
    FilesystemChannelRuntimeSession,
)
from src.ambit.network_channel_runtime import (
    NetworkChannelRuntimeResult,
    NetworkChannelRuntimeSession,
)
from src.ambit.process_channel_runtime import (
    ProcessChannelRuntimeResult,
    ProcessChannelRuntimeSession,
)
from src.ambit.production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
)
from src.ambit.production_distributed_seven_channel_runtime import (
    ProductionDistributedSevenChannelRuntimeError,
    activate_production_distributed_seven_channel_runtime,
)
from src.ambit.production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
)
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


class _Session:
    result_type = object

    def __init__(self, label: str, events: list[str], *, stop_failure: bool = False):
        self.label = label
        self.events = events
        self.stop_failure = stop_failure
        self.active = True

    @property
    def is_active(self) -> bool:
        return self.active

    def abort(self, reason: str) -> None:
        self.events.append(f"abort:{self.label}:{reason}")
        self.active = False


class _ProcessSession(_Session, ProcessChannelRuntimeSession):
    def stop(self) -> ProcessChannelRuntimeResult:
        self.events.append("stop:process")
        self.active = False
        if self.stop_failure:
            raise RuntimeError("process stop failed")
        return ProcessChannelRuntimeResult(Path("/process"), "run-1", 0, "a" * 64)


class _FilesystemSession(_Session, FilesystemChannelRuntimeSession):
    def stop(self) -> FilesystemChannelRuntimeResult:
        self.events.append("stop:filesystem")
        self.active = False
        if self.stop_failure:
            raise RuntimeError("filesystem stop failed")
        return FilesystemChannelRuntimeResult(Path("/filesystem"), "run-1", 0, "b" * 64)


class _NetworkSession(_Session, NetworkChannelRuntimeSession):
    def __init__(self, label: str, events: list[str], *, stop_failure: bool = False):
        super().__init__(label, events, stop_failure=stop_failure)
        self.configuration = type(
            "Configuration", (),
            {"run_id": "run-1", "output_directory": Path(f"/{label}")},
        )()

    def stop(self) -> NetworkChannelRuntimeResult:
        self.events.append(f"stop:{self.label}")
        self.active = False
        if self.stop_failure:
            raise RuntimeError("network stop failed")
        return NetworkChannelRuntimeResult(Path("/network"), "run-1", (0, 0, 0), "c" * 64)


def _preconditions(tmp_path: Path) -> tuple[tuple[SensorChannel, Path], ...]:
    result = []
    for channel in SensorChannel:
        path = tmp_path / f"{channel.value}.json"
        path.write_bytes(channel.value.encode())
        result.append((channel, path))
    return tuple(result)


def _activation_proof(**_: object) -> ProductionEventStreamActivations:
    return object.__new__(ProductionEventStreamActivations)


def _finalization(tmp_path: Path, qualified: bool, failures: tuple[str, ...]):
    manifest = tmp_path / "manifest"
    outcome = tmp_path / "outcome"
    manifest.write_bytes(b"manifest")
    outcome.write_bytes(b"outcome")
    return ProductionDistributedNodeFinalization(
        manifest, outcome, qualified, failures
    )


def test_starts_existing_sessions_and_finalizes_in_reverse_order(tmp_path: Path) -> None:
    events: list[str] = []
    process = _ProcessSession("process", events)
    filesystem = _FilesystemSession("filesystem", events)
    network = _NetworkSession("network", events)

    def activate(label: str, session: _Session):
        def result():
            events.append(f"start:{label}")
            return session

        return result

    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=activate("process", process),
        filesystem_activator=activate("filesystem", filesystem),
        network_activator=activate("network", network),
        sealer=lambda results: _finalization(
            tmp_path, not results.failure_codes, results.failure_codes
        ),
        activation_builder=_activation_proof,
    )
    result = runtime.finalize()

    assert result.qualified is True
    assert events == [
        "start:process",
        "start:filesystem",
        "start:network",
        "stop:network",
        "stop:filesystem",
        "stop:process",
    ]


def test_registers_and_finalizes_later_exact_network_rank(tmp_path: Path) -> None:
    events: list[str] = []
    process = _ProcessSession("process", events)
    filesystem = _FilesystemSession("filesystem", events)
    network_zero = _NetworkSession("network-0", events)
    network_one = _NetworkSession("network-1", events)
    observed = []

    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: process,
        filesystem_activator=lambda: filesystem,
        network_activator=lambda: network_zero,
        rank_network_activator=lambda request: (
            observed.append(request), network_one
        )[1],
        sealer=lambda results: _finalization(
            tmp_path, not results.failure_codes, results.failure_codes
        ),
        activation_builder=_activation_proof,
    )
    request = ProductionDistributedNodeActivationRequest(14270, 0, 1, 901)
    runtime.register_rank(request)
    runtime.finalize()

    assert observed == [request]
    assert [item[0] for item in runtime.network_sessions] == [0, 1]
    assert events[-4:] == [
        "stop:network-1",
        "stop:network-0",
        "stop:filesystem",
        "stop:process",
    ]


def test_partial_activation_failure_aborts_owned_prefix(tmp_path: Path) -> None:
    events: list[str] = []
    process = _ProcessSession("process", events)
    filesystem = _FilesystemSession("filesystem", events)

    with pytest.raises(
        ProductionDistributedSevenChannelRuntimeError,
        match="distributed seven-channel activation failed",
    ):
        activate_production_distributed_seven_channel_runtime(
            coordination_root=tmp_path,
            implementation_paths=ProductionEventStreamImplementationPaths(
                "process.json", "filesystem.json", "network.json"
            ),
            channel_preconditions=_preconditions(tmp_path),
            process_activator=lambda: process,
            filesystem_activator=lambda: filesystem,
            network_activator=lambda: (_ for _ in ()).throw(RuntimeError("failed")),
            sealer=lambda _: _finalization(tmp_path, True, ()),
            activation_builder=_activation_proof,
        )

    assert events == [
        "abort:filesystem:distributed-seven-channel-activation-failed",
        "abort:process:distributed-seven-channel-activation-failed",
    ]


def test_finalization_retains_collector_failure_for_node_sealer(tmp_path: Path) -> None:
    events: list[str] = []
    observed = []
    process = _ProcessSession("process", events)
    filesystem = _FilesystemSession("filesystem", events)
    network = _NetworkSession("network", events, stop_failure=True)

    def seal(results):
        observed.append(results)
        return _finalization(tmp_path, False, results.failure_codes)

    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: process,
        filesystem_activator=lambda: filesystem,
        network_activator=lambda: network,
        sealer=seal,
        activation_builder=_activation_proof,
    )
    result = runtime.finalize()

    assert result.failure_codes == ("network-collector-finalization-failed",)
    assert observed[0].network is None
    assert observed[0].process is not None
    assert observed[0].filesystem is not None


def test_sealer_cannot_erase_collector_failure(tmp_path: Path) -> None:
    events: list[str] = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession(
            "network", events, stop_failure=True
        ),
        sealer=lambda _: _finalization(tmp_path, True, ()),
        activation_builder=_activation_proof,
    )

    with pytest.raises(
        ProductionDistributedSevenChannelRuntimeError,
        match="erased event-stream failures",
    ):
        runtime.finalize()
