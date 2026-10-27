"""Compose admitted event-stream sessions for the distributed node helper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .filesystem_channel_runtime import (
    FilesystemChannelRuntimeResult,
    FilesystemChannelRuntimeSession,
)
from .network_channel_runtime import (
    NetworkChannelRuntimeResult,
    NetworkChannelRuntimeSession,
)
from .process_channel_runtime import (
    ProcessChannelRuntimeResult,
    ProcessChannelRuntimeSession,
)
from .production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
    build_production_event_stream_activations,
)
from .schemas.sensor_bundle import SensorChannel


class ProductionDistributedSevenChannelRuntimeError(RuntimeError):
    """Raised after every owned event-stream session has been handled."""


@dataclass(frozen=True)
class ProductionDistributedEventStreamResults:
    """All obtainable native results plus explicit collector failures."""

    process: ProcessChannelRuntimeResult | None
    filesystem: FilesystemChannelRuntimeResult | None
    network: NetworkChannelRuntimeResult | None
    failure_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            self.process is not None
            and not isinstance(self.process, ProcessChannelRuntimeResult)
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "process runtime result is invalid"
            )
        if (
            self.filesystem is not None
            and not isinstance(self.filesystem, FilesystemChannelRuntimeResult)
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "filesystem runtime result is invalid"
            )
        if self.network is not None and not isinstance(
            self.network, NetworkChannelRuntimeResult
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "network runtime result is invalid"
            )
        if (
            not isinstance(self.failure_codes, tuple)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "event-stream failure codes are invalid"
            )


NodeSealer = Callable[
    [ProductionDistributedEventStreamResults],
    ProductionDistributedNodeFinalization,
]


@dataclass
class ProductionDistributedSevenChannelRuntime:
    """Owned existing collectors plus the four non-stream channel receipts."""

    process_session: ProcessChannelRuntimeSession
    filesystem_session: FilesystemChannelRuntimeSession
    network_session: NetworkChannelRuntimeSession
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...]
    sealer: NodeSealer
    _terminal: bool = False

    def __post_init__(self) -> None:
        if (
            not isinstance(self.process_session, ProcessChannelRuntimeSession)
            or not isinstance(
                self.filesystem_session, FilesystemChannelRuntimeSession
            )
            or not isinstance(self.network_session, NetworkChannelRuntimeSession)
            or not all(
                session.is_active
                for session in (
                    self.process_session,
                    self.filesystem_session,
                    self.network_session,
                )
            )
            or not callable(self.sealer)
            or not isinstance(self.channel_preconditions, tuple)
            or tuple(
                item[0]
                for item in self.channel_preconditions
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(item[1], Path) or not item[1].is_absolute()
                for item in self.channel_preconditions
            )
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed seven-channel runtime is invalid"
            )

    def abort(self, reason: str) -> None:
        """Abort every still-active owned collector in reverse start order."""

        if self._terminal:
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed runtime is already terminal"
            )
        self._terminal = True
        failures = []
        for label, session in (
            ("network", self.network_session),
            ("filesystem", self.filesystem_session),
            ("process", self.process_session),
        ):
            if not session.is_active:
                continue
            try:
                session.abort(reason)
            except Exception:
                failures.append(label)
        if failures:
            raise ProductionDistributedSevenChannelRuntimeError(
                "collector abort failed: " + ",".join(failures)
            )

    def finalize(self) -> ProductionDistributedNodeFinalization:
        """Drain every stream, then delegate source-bound node sealing."""

        if self._terminal:
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed runtime is already terminal"
            )
        self._terminal = True
        values: dict[str, object] = {}
        failures = []
        for label, session in (
            ("network", self.network_session),
            ("filesystem", self.filesystem_session),
            ("process", self.process_session),
        ):
            try:
                values[label] = session.stop()
            except Exception:
                failures.append(f"{label}-collector-finalization-failed")
        results = ProductionDistributedEventStreamResults(
            process=(
                values.get("process")
                if isinstance(values.get("process"), ProcessChannelRuntimeResult)
                else None
            ),
            filesystem=(
                values.get("filesystem")
                if isinstance(
                    values.get("filesystem"), FilesystemChannelRuntimeResult
                )
                else None
            ),
            network=(
                values.get("network")
                if isinstance(values.get("network"), NetworkChannelRuntimeResult)
                else None
            ),
            failure_codes=tuple(sorted(failures)),
        )
        finalization = self.sealer(results)
        if not isinstance(finalization, ProductionDistributedNodeFinalization):
            raise ProductionDistributedSevenChannelRuntimeError(
                "node sealer result is invalid"
            )
        if results.failure_codes and finalization.qualified:
            raise ProductionDistributedSevenChannelRuntimeError(
                "node sealer erased event-stream failures"
            )
        return finalization


def activate_production_distributed_seven_channel_runtime(
    *,
    coordination_root: Path,
    implementation_paths: ProductionEventStreamImplementationPaths,
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...],
    process_activator: Callable[[], ProcessChannelRuntimeSession],
    filesystem_activator: Callable[[], FilesystemChannelRuntimeSession],
    network_activator: Callable[[], NetworkChannelRuntimeSession],
    sealer: NodeSealer,
    activation_builder: Callable[..., ProductionEventStreamActivations] = (
        build_production_event_stream_activations
    ),
) -> ProductionDistributedSevenChannelRuntime:
    """Start the admitted runtimes once, validate shared scope, and own them."""

    if any(
        not callable(item)
        for item in (
            process_activator,
            filesystem_activator,
            network_activator,
            sealer,
            activation_builder,
        )
    ):
        raise ProductionDistributedSevenChannelRuntimeError(
            "distributed activation dependencies are invalid"
        )
    sessions: list[tuple[str, object]] = []
    try:
        process = process_activator()
        if not isinstance(process, ProcessChannelRuntimeSession):
            raise TypeError("process activator result is invalid")
        sessions.append(("process", process))
        filesystem = filesystem_activator()
        if not isinstance(filesystem, FilesystemChannelRuntimeSession):
            raise TypeError("filesystem activator result is invalid")
        sessions.append(("filesystem", filesystem))
        network = network_activator()
        if not isinstance(network, NetworkChannelRuntimeSession):
            raise TypeError("network activator result is invalid")
        sessions.append(("network", network))
        activations = activation_builder(
            coordination_root=coordination_root,
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            implementation_paths=implementation_paths,
        )
        if not isinstance(activations, ProductionEventStreamActivations):
            raise TypeError("event-stream activation proof is invalid")
        return ProductionDistributedSevenChannelRuntime(
            process_session=process,
            filesystem_session=filesystem,
            network_session=network,
            channel_preconditions=channel_preconditions,
            sealer=sealer,
        )
    except Exception as exc:
        cleanup_failures = []
        for label, session in reversed(sessions):
            if not getattr(session, "is_active", False):
                continue
            try:
                session.abort("distributed-seven-channel-activation-failed")
            except Exception:
                cleanup_failures.append(label)
        detail = "distributed seven-channel activation failed"
        if cleanup_failures:
            detail += "; cleanup failed: " + ",".join(cleanup_failures)
        raise ProductionDistributedSevenChannelRuntimeError(detail) from exc
