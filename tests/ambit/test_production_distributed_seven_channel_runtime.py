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
    activate_production_distributed_seven_channel_runtime as _activate_runtime,
)
from src.ambit.production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
)
from src.ambit.production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeResult,
    TrustedExecutableAuthorityRuntimeSession,
)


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


class _ExecutableAuthoritySession(
    _Session, TrustedExecutableAuthorityRuntimeSession
):
    def stop(self) -> TrustedExecutableAuthorityRuntimeResult:
        self.events.append("stop:executable-authority")
        self.active = False
        if self.stop_failure:
            raise RuntimeError("executable authority stop failed")
        return TrustedExecutableAuthorityRuntimeResult(
            Path("/executable-authority"),
            "run-1",
            (0, 0),
            "d" * 64,
            3,
            3,
        )


def activate_production_distributed_seven_channel_runtime(**kwargs):
    process = kwargs["process_activator"]()
    events = process.__dict__["events"]
    kwargs["process_activator"] = lambda: process

    def activate_authority():
        events.append("start:executable-authority")
        return _ExecutableAuthoritySession("executable-authority", events)
    kwargs.setdefault(
        "executable_authority_activator",
        activate_authority,
    )
    return _activate_runtime(**kwargs)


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
        "start:executable-authority",
        "start:filesystem",
        "start:network",
        "stop:network",
        "stop:filesystem",
        "stop:executable-authority",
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
    assert sorted(runtime.network_sessions) == [0, 1]
    assert events[-5:] == [
        "stop:network-1",
        "stop:network-0",
        "stop:filesystem",
        "stop:executable-authority",
        "stop:process",
    ]


def test_accepts_out_of_order_unique_network_ranks_and_seals_in_order(
    tmp_path: Path,
) -> None:
    events: list[str] = []
    sessions = {
        local_task_id: _NetworkSession(f"network-{local_task_id}", events)
        for local_task_id in range(1, 8)
    }
    observed_results = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession("network-0", events),
        rank_network_activator=lambda request: sessions[request.local_task_id],
        expected_network_rank_count=8,
        sealer=lambda results: (
            observed_results.append(results),
            _finalization(tmp_path, not results.failure_codes, results.failure_codes),
        )[1],
        activation_builder=_activation_proof,
    )

    for local_task_id in (7, 3, 1, 6, 2, 5, 4):
        runtime.register_rank(
            ProductionDistributedNodeActivationRequest(
                14270, 0, local_task_id, 900 + local_task_id
            )
        )
    result = runtime.finalize()

    assert result.qualified is True
    assert [item[0] for item in observed_results[0].network] == list(range(8))
    assert events[-11:] == [
        *(f"stop:network-{local_task_id}" for local_task_id in reversed(range(8))),
        "stop:filesystem",
        "stop:executable-authority",
        "stop:process",
    ]


def test_rejects_duplicate_rank_without_starting_another_session(
    tmp_path: Path,
) -> None:
    events: list[str] = []
    activations = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession("network-0", events),
        rank_network_activator=lambda request: (
            activations.append(request.local_task_id),
            _NetworkSession(f"network-{request.local_task_id}", events),
        )[1],
        sealer=lambda results: _finalization(
            tmp_path, not results.failure_codes, results.failure_codes
        ),
        activation_builder=_activation_proof,
    )
    request = ProductionDistributedNodeActivationRequest(14270, 0, 1, 901)
    runtime.register_rank(request)

    with pytest.raises(
        ProductionDistributedSevenChannelRuntimeError,
        match="rank registration is invalid",
    ):
        runtime.register_rank(request)

    assert activations == [1]
    runtime.abort("test-complete")


def test_missing_intermediate_rank_is_retained_as_unqualified(
    tmp_path: Path,
) -> None:
    events: list[str] = []
    observed = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession("network-0", events),
        rank_network_activator=lambda request: _NetworkSession(
            f"network-{request.local_task_id}", events
        ),
        sealer=lambda results: (
            observed.append(results),
            _finalization(tmp_path, False, results.failure_codes),
        )[1],
        activation_builder=_activation_proof,
    )
    runtime.register_rank(
        ProductionDistributedNodeActivationRequest(14270, 0, 2, 902)
    )

    result = runtime.finalize()

    assert result.qualified is False
    assert result.failure_codes == ("network-rank-coverage-incomplete",)
    assert [item[0] for item in observed[0].network] == [0, 2]


def test_missing_trailing_rank_is_retained_as_unqualified(
    tmp_path: Path,
) -> None:
    events: list[str] = []
    observed = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession("network-0", events),
        rank_network_activator=lambda request: _NetworkSession(
            f"network-{request.local_task_id}", events
        ),
        expected_network_rank_count=4,
        sealer=lambda results: (
            observed.append(results),
            _finalization(tmp_path, False, results.failure_codes),
        )[1],
        activation_builder=_activation_proof,
    )
    for local_task_id in (2, 1):
        runtime.register_rank(
            ProductionDistributedNodeActivationRequest(
                14270, 0, local_task_id, 900 + local_task_id
            )
        )

    result = runtime.finalize()

    assert result.qualified is False
    assert result.failure_codes == ("network-rank-coverage-incomplete",)
    assert [item[0] for item in observed[0].network] == [0, 1, 2]


def test_rejects_rank_outside_frozen_local_task_count(tmp_path: Path) -> None:
    events: list[str] = []
    activations = []
    runtime = activate_production_distributed_seven_channel_runtime(
        coordination_root=tmp_path,
        implementation_paths=ProductionEventStreamImplementationPaths(
            "process.json", "filesystem.json", "network.json"
        ),
        channel_preconditions=_preconditions(tmp_path),
        process_activator=lambda: _ProcessSession("process", events),
        filesystem_activator=lambda: _FilesystemSession("filesystem", events),
        network_activator=lambda: _NetworkSession("network-0", events),
        rank_network_activator=lambda request: (
            activations.append(request.local_task_id),
            _NetworkSession(f"network-{request.local_task_id}", events),
        )[1],
        expected_network_rank_count=4,
        sealer=lambda results: _finalization(
            tmp_path, not results.failure_codes, results.failure_codes
        ),
        activation_builder=_activation_proof,
    )

    with pytest.raises(
        ProductionDistributedSevenChannelRuntimeError,
        match="rank registration is invalid",
    ):
        runtime.register_rank(
            ProductionDistributedNodeActivationRequest(14270, 0, 4, 904)
        )

    assert activations == []
    runtime.abort("test-complete")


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
        "start:executable-authority",
        "abort:filesystem:distributed-seven-channel-activation-failed",
        "abort:executable-authority:distributed-seven-channel-activation-failed",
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
