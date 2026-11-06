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
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
    build_production_event_stream_activations,
)
from .schemas.sensor_bundle import SensorChannel
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeResult,
    TrustedExecutableAuthorityRuntimeSession,
)


class ProductionDistributedSevenChannelRuntimeError(RuntimeError):
    """Raised after every owned event-stream session has been handled."""


@dataclass(frozen=True)
class ProductionDistributedEventStreamResults:
    """All obtainable native results plus explicit collector failures."""

    process: ProcessChannelRuntimeResult | None
    filesystem: FilesystemChannelRuntimeResult | None
    network: (
        tuple[tuple[int, NetworkChannelRuntimeResult], ...]
        | NetworkChannelRuntimeResult
        | None
    )
    executable_authority: TrustedExecutableAuthorityRuntimeResult | None
    failure_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if isinstance(self.network, NetworkChannelRuntimeResult):
            object.__setattr__(self, "network", ((0, self.network),))
        if (
            not isinstance(self.failure_codes, tuple)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "event-stream failure codes are invalid"
            )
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
        if (
            self.network is not None
            and not isinstance(self.network, tuple)
            or (
                self.network is None
                and not any(
                    item.startswith("network-")
                    for item in self.failure_codes
                )
            )
            or (
                isinstance(self.network, tuple)
                and not self.network
                and not any(
                    item.startswith("network-")
                    for item in self.failure_codes
                )
            )
            or (
                isinstance(self.network, tuple)
                and tuple(item[0] for item in self.network)
                != tuple(range(len(self.network)))
                and "network-rank-coverage-incomplete" not in self.failure_codes
            )
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[1], NetworkChannelRuntimeResult)
                for item in (self.network or ())
            )
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "network runtime result is invalid"
            )
        if (
            self.executable_authority is not None
            and not isinstance(
                self.executable_authority,
                TrustedExecutableAuthorityRuntimeResult,
            )
            or (
                self.executable_authority is None
                and not any(
                    item.startswith("executable-authority-")
                    for item in self.failure_codes
                )
            )
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "executable authority runtime result is invalid"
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
    executable_authority_session: TrustedExecutableAuthorityRuntimeSession
    rank_network_activator: Callable[
        [ProductionDistributedNodeActivationRequest], NetworkChannelRuntimeSession
    ] | None
    expected_network_rank_count: int | None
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
            or not isinstance(
                self.executable_authority_session,
                TrustedExecutableAuthorityRuntimeSession,
            )
            or not all(
                session.is_active
                for session in (
                    self.process_session,
                    self.filesystem_session,
                    self.network_session,
                    self.executable_authority_session,
                )
            )
            or not callable(self.sealer)
            or (
                self.rank_network_activator is not None
                and not callable(self.rank_network_activator)
            )
            or (
                self.expected_network_rank_count is not None
                and (
                    isinstance(self.expected_network_rank_count, bool)
                    or not isinstance(self.expected_network_rank_count, int)
                    or self.expected_network_rank_count < 1
                )
            )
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
        self.network_sessions: dict[int, NetworkChannelRuntimeSession] = {
            0: self.network_session
        }

    def register_rank(
        self, request: ProductionDistributedNodeActivationRequest
    ) -> None:
        """Start exact-scope network collectors before admitting a later rank."""

        if (
            self._terminal
            or not isinstance(request, ProductionDistributedNodeActivationRequest)
            or request.local_task_id < 1
            or (
                self.expected_network_rank_count is not None
                and request.local_task_id >= self.expected_network_rank_count
            )
            or request.local_task_id in self.network_sessions
            or self.rank_network_activator is None
        ):
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed network rank registration is invalid"
            )
        session = self.rank_network_activator(request)
        if (
            not isinstance(session, NetworkChannelRuntimeSession)
            or not session.is_active
            or session.configuration.run_id
            != self.network_session.configuration.run_id
            or session.configuration.output_directory
            in {
                value.configuration.output_directory
                for value in self.network_sessions.values()
            }
        ):
            if isinstance(session, NetworkChannelRuntimeSession) and session.is_active:
                session.abort("distributed-network-rank-registration-failed")
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed network rank session is invalid"
            )
        self.network_sessions[request.local_task_id] = session

    def abort(self, reason: str) -> None:
        """Abort every still-active owned collector in reverse start order."""

        if self._terminal:
            raise ProductionDistributedSevenChannelRuntimeError(
                "distributed runtime is already terminal"
            )
        self._terminal = True
        failures = []
        for label, session in (
            *tuple(
                (
                    "network" if local_task_id == 0 else f"network-rank-{local_task_id}",
                    session,
                )
                for local_task_id, session in sorted(
                    self.network_sessions.items(), reverse=True
                )
            ),
            ("filesystem", self.filesystem_session),
            ("executable-authority", self.executable_authority_session),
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
        registered_task_ids = tuple(sorted(self.network_sessions))
        expected_task_ids = tuple(
            range(
                self.expected_network_rank_count
                if self.expected_network_rank_count is not None
                else registered_task_ids[-1] + 1
            )
        )
        if registered_task_ids != expected_task_ids:
            failures.append("network-rank-coverage-incomplete")
        network_values: list[tuple[int, NetworkChannelRuntimeResult]] = []
        for label, session in (
            *tuple(
                (
                    "network" if local_task_id == 0 else f"network-rank-{local_task_id}",
                    session,
                )
                for local_task_id, session in sorted(
                    self.network_sessions.items(), reverse=True
                )
            ),
            ("filesystem", self.filesystem_session),
            ("executable-authority", self.executable_authority_session),
            ("process", self.process_session),
        ):
            try:
                value = session.stop()
                values[label] = value
                if label == "network" and isinstance(value, NetworkChannelRuntimeResult):
                    network_values.append((0, value))
                elif label.startswith("network-rank-") and isinstance(
                    value, NetworkChannelRuntimeResult
                ):
                    network_values.append(
                        (int(label.removeprefix("network-rank-")), value)
                    )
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
            network=(tuple(sorted(network_values)) if network_values else None),
            executable_authority=(
                values.get("executable-authority")
                if isinstance(
                    values.get("executable-authority"),
                    TrustedExecutableAuthorityRuntimeResult,
                )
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
    executable_authority_activator: Callable[
        [], TrustedExecutableAuthorityRuntimeSession
    ],
    sealer: NodeSealer,
    rank_network_activator: Callable[
        [ProductionDistributedNodeActivationRequest], NetworkChannelRuntimeSession
    ] | None = None,
    expected_network_rank_count: int | None = None,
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
            executable_authority_activator,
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
        executable_authority = executable_authority_activator()
        if not isinstance(
            executable_authority, TrustedExecutableAuthorityRuntimeSession
        ):
            raise TypeError("executable authority activator result is invalid")
        sessions.append(("executable-authority", executable_authority))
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
            executable_authority_session=executable_authority,
            rank_network_activator=rank_network_activator,
            expected_network_rank_count=expected_network_rank_count,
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
