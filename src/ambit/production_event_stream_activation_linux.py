"""Bind owned Linux collector sessions into production precondition activations."""

from __future__ import annotations

import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator

from .filesystem_channel_runtime import FilesystemChannelRuntimeSession
from .filesystem_channel_runtime_linux import FilesystemChannelLinuxCollectorHandle
from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_runtime import NetworkChannelRuntimeSession
from .network_channel_runtime_linux import NetworkChannelLinuxCollectorHandle
from .process_channel_runtime import ProcessChannelRuntimeSession
from .process_channel_runtime_linux import ProcessChannelLinuxCollectorHandle
from .production_event_stream_precondition import (
    ProductionEventStreamActivation,
    ProductionEventStreamCollector,
    ProductionEventStreamPreconditionError,
    observe_linux_collector_process,
)
from .schemas.sensor_bundle import SensorChannel


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_JOB_CGROUP = re.compile(r"^job_[1-9][0-9]*$")
_STEP_CGROUP = re.compile(r"^step_(?:0|[1-9][0-9]*)$")
_TASK_CGROUP = re.compile(r"^task_(?:0|[1-9][0-9]*)$")
_NETWORK_ROLES = (
    NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
    NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN,
    NetworkChannelComponentRole.DNS,
)
_NETWORK_RECEIPT_ROLES = {
    NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER: (
        "socket-lifecycle-transfer-collector"
    ),
    NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN: (
        "socket-connect-shutdown-collector"
    ),
    NetworkChannelComponentRole.DNS: "dns-collector",
}


class ProductionEventStreamActivationLinuxError(RuntimeError):
    """Raised when owned collector handles cannot prove one live scope."""


def _relative(value: object, field: str) -> str:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionEventStreamActivationLinuxError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class ProductionEventStreamImplementationPaths:
    """Run-relative admitted implementation manifests for three producers."""

    process: str
    filesystem: str
    network: str

    def __post_init__(self) -> None:
        values = (
            _relative(self.process, "process implementation path"),
            _relative(self.filesystem, "filesystem implementation path"),
            _relative(self.network, "network implementation path"),
        )
        if len(set(values)) != len(values):
            raise ProductionEventStreamActivationLinuxError(
                "implementation paths must be distinct"
            )


@dataclass(frozen=True)
class ProductionEventStreamActivations:
    """The exact process/filesystem/network activation order."""

    process: ProductionEventStreamActivation
    filesystem: ProductionEventStreamActivation
    network: ProductionEventStreamActivation

    def __iter__(self) -> Iterator[ProductionEventStreamActivation]:
        return iter((self.process, self.filesystem, self.network))


ProcessObserver = Callable[[int], tuple[int, str]]


def _private_root(root: Path) -> None:
    if (
        not isinstance(root, Path)
        or not root.is_absolute()
        or root == Path("/")
        or ".." in root.parts
    ):
        raise ProductionEventStreamActivationLinuxError(
            "coordination root is invalid"
        )
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionEventStreamActivationLinuxError(
            "coordination root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionEventStreamActivationLinuxError(
            "coordination root must be a private real directory"
        )


def _runtime_provenance_relative(root: Path, partial: Path) -> str:
    try:
        relative_directory = partial.relative_to(root)
    except (TypeError, ValueError) as exc:
        raise ProductionEventStreamActivationLinuxError(
            "collector evidence is outside the coordination root"
        ) from exc
    if not relative_directory.parts:
        raise ProductionEventStreamActivationLinuxError(
            "collector evidence directory is invalid"
        )
    current = root
    try:
        for part in relative_directory.parts:
            current /= part
            metadata = current.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise OSError("unsafe directory")
        if stat.S_IMODE(current.lstat().st_mode) != 0o700:
            raise OSError("non-private directory")
        provenance = current / "runtime-provenance.json"
        metadata = provenance.lstat()
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_size < 1
        ):
            raise OSError("unsafe provenance")
    except OSError as exc:
        raise ProductionEventStreamActivationLinuxError(
            "runtime provenance path is unsafe"
        ) from exc
    return provenance.relative_to(root).as_posix()


def _identity(
    *,
    pid: object,
    poll: Callable[[], int | None],
    role: str,
    observer: ProcessObserver,
) -> ProductionEventStreamCollector:
    if (
        isinstance(pid, bool)
        or not isinstance(pid, int)
        or pid < 1
        or poll() is not None
    ):
        raise ProductionEventStreamActivationLinuxError(
            f"{role} collector is not live"
        )
    try:
        start_ticks, executable_sha256 = observer(pid)
    except ProductionEventStreamActivationLinuxError:
        raise
    except ProductionEventStreamPreconditionError as exc:
        raise ProductionEventStreamActivationLinuxError(
            f"{role} collector identity is unavailable: {exc}"
        ) from exc
    except Exception as exc:
        raise ProductionEventStreamActivationLinuxError(
            f"{role} collector identity is unavailable"
        ) from exc
    if (
        isinstance(start_ticks, bool)
        or not isinstance(start_ticks, int)
        or start_ticks < 1
        or not isinstance(executable_sha256, str)
        or _DIGEST.fullmatch(executable_sha256) is None
        or poll() is not None
    ):
        raise ProductionEventStreamActivationLinuxError(
            f"{role} collector identity is invalid"
        )
    return ProductionEventStreamCollector(
        role=role,
        pid=pid,
        process_start_ticks=start_ticks,
        executable_sha256=executable_sha256,
    )


def _process_collector(
    session: ProcessChannelRuntimeSession,
    observer: ProcessObserver,
) -> ProductionEventStreamCollector:
    handle = session.handle
    if not isinstance(handle, ProcessChannelLinuxCollectorHandle):
        raise ProductionEventStreamActivationLinuxError(
            "process collector handle is not the owned Linux handle"
        )
    return _identity(
        pid=handle.process.pid,
        poll=handle.process.poll,
        role="collector",
        observer=observer,
    )


def _filesystem_collector(
    session: FilesystemChannelRuntimeSession,
    observer: ProcessObserver,
) -> ProductionEventStreamCollector:
    handle = session.handle
    if not isinstance(handle, FilesystemChannelLinuxCollectorHandle):
        raise ProductionEventStreamActivationLinuxError(
            "filesystem collector handle is not the owned Linux handle"
        )
    return _identity(
        pid=handle.process.pid,
        poll=handle.process.poll,
        role="collector",
        observer=observer,
    )


def _network_collectors(
    session: NetworkChannelRuntimeSession,
    observer: ProcessObserver,
) -> tuple[ProductionEventStreamCollector, ...]:
    roles = tuple(role for role, _ in session.handles)
    if roles != _NETWORK_ROLES:
        raise ProductionEventStreamActivationLinuxError(
            "network collector order is invalid"
        )
    result: list[ProductionEventStreamCollector] = []
    for role, handle in session.handles:
        if (
            not isinstance(handle, NetworkChannelLinuxCollectorHandle)
            or handle.role is not role
        ):
            raise ProductionEventStreamActivationLinuxError(
                "network collector handle is not the owned Linux handle"
            )
        result.append(
            _identity(
                pid=handle.process.pid,
                poll=handle.process.poll,
                role=_NETWORK_RECEIPT_ROLES[role],
                observer=observer,
            )
        )
    return tuple(result)


def _compatible_target_cgroups(
    paths: tuple[Path, Path, Path], cgroup_ids: tuple[int, int, int]
) -> bool:
    """Admit one shared scope or the exact job/rank production split."""

    process_path, filesystem_path, network_path = paths
    process_id, filesystem_id, network_id = cgroup_ids
    if process_path == filesystem_path == network_path:
        return process_id == filesystem_id == network_id
    if process_path == filesystem_path:
        if process_id != filesystem_id:
            return False
        rank_path = network_path
        rank_id = network_id
    elif filesystem_path == network_path:
        if filesystem_id != network_id:
            return False
        rank_path = filesystem_path
        rank_id = filesystem_id
    else:
        return False
    try:
        relative_rank = rank_path.relative_to(process_path)
    except ValueError:
        return False
    return (
        process_id != rank_id
        and _JOB_CGROUP.fullmatch(process_path.name) is not None
        and len(relative_rank.parts) >= 3
        and _STEP_CGROUP.fullmatch(relative_rank.parts[0]) is not None
        and relative_rank.parts[1] == "user"
        and _TASK_CGROUP.fullmatch(relative_rank.parts[2]) is not None
    )


def build_production_event_stream_activations(
    *,
    coordination_root: Path,
    process_session: ProcessChannelRuntimeSession,
    filesystem_session: FilesystemChannelRuntimeSession,
    network_session: NetworkChannelRuntimeSession,
    implementation_paths: ProductionEventStreamImplementationPaths,
    process_observer: ProcessObserver = observe_linux_collector_process,
) -> ProductionEventStreamActivations:
    """Freeze exact ready collector lifetimes from three owned sessions."""

    _private_root(coordination_root)
    if (
        not isinstance(process_session, ProcessChannelRuntimeSession)
        or not isinstance(filesystem_session, FilesystemChannelRuntimeSession)
        or not isinstance(network_session, NetworkChannelRuntimeSession)
        or not isinstance(
            implementation_paths, ProductionEventStreamImplementationPaths
        )
        or not callable(process_observer)
    ):
        raise ProductionEventStreamActivationLinuxError(
            "event-stream activation inputs are invalid"
        )
    if (
        not process_session.is_active
        or not filesystem_session.is_active
        or not network_session.is_active
    ):
        raise ProductionEventStreamActivationLinuxError(
            "collector session is already terminal"
        )
    configurations = (
        process_session.configuration,
        filesystem_session.configuration,
        network_session.configuration,
    )
    run_ids = tuple(item.run_id for item in configurations)
    paths = tuple(item.target_cgroup for item in configurations)
    cgroup_ids = (
        process_session.configuration.target_cgroup_id,
        filesystem_session.configuration.target_cgroup_id,
        network_session.configuration.context.target_cgroup_id,
    )
    if len(set(run_ids)) != 1:
        raise ProductionEventStreamActivationLinuxError(
            "event-stream sessions do not share one run"
        )
    if not _compatible_target_cgroups(paths, cgroup_ids):
        raise ProductionEventStreamActivationLinuxError(
            "event-stream sessions do not have compatible target cgroups"
        )
    run_id = run_ids[0]
    process_provenance = _runtime_provenance_relative(
        coordination_root, process_session.partial_directory
    )
    filesystem_provenance = _runtime_provenance_relative(
        coordination_root, filesystem_session.partial_directory
    )
    network_provenance = _runtime_provenance_relative(
        coordination_root, network_session.partial_directory
    )
    return ProductionEventStreamActivations(
        process=ProductionEventStreamActivation(
            run_id=run_id,
            channel=SensorChannel.PROCESS_LIFECYCLE,
            target_cgroup_path=paths[0],
            target_cgroup_id=cgroup_ids[0],
            runtime_provenance_relative_path=process_provenance,
            implementation_manifest_relative_path=implementation_paths.process,
            collectors=(_process_collector(process_session, process_observer),),
        ),
        filesystem=ProductionEventStreamActivation(
            run_id=run_id,
            channel=SensorChannel.FILESYSTEM,
            target_cgroup_path=paths[1],
            target_cgroup_id=cgroup_ids[1],
            runtime_provenance_relative_path=filesystem_provenance,
            implementation_manifest_relative_path=implementation_paths.filesystem,
            collectors=(
                _filesystem_collector(filesystem_session, process_observer),
            ),
        ),
        network=ProductionEventStreamActivation(
            run_id=run_id,
            channel=SensorChannel.NETWORK_SERVICE,
            target_cgroup_path=paths[2],
            target_cgroup_id=cgroup_ids[2],
            runtime_provenance_relative_path=network_provenance,
            implementation_manifest_relative_path=implementation_paths.network,
            collectors=_network_collectors(network_session, process_observer),
        ),
    )
