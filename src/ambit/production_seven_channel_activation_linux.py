"""Owned pre-release activation transaction for one production lifecycle."""

from __future__ import annotations

import os
import re
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .filesystem_channel_runtime import FilesystemChannelRuntimeSession
from .network_channel_runtime import NetworkChannelRuntimeSession
from .process_channel_runtime import ProcessChannelRuntimeSession
from .production_apptainer_launcher_linux import (
    ProductionApptainerLaunch,
    ProductionApptainerLaunchRequest,
    ProductionLaunchedProcess,
    launch_production_apptainer_gate,
    terminate_production_apptainer_launch,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeActivator,
    ProductionEventStreamRuntimeConfiguration,
)
from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
)
from .production_slurm_precondition import ProductionSlurmPreconditionActivation
from .production_snapshot_capture_linux import (
    ProductionSnapshotActivations,
    ProductionSnapshotCaptureConfiguration,
    capture_production_snapshot_activations,
)
from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    derive_command_argv_sha256,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    encode_production_workload_ready,
    write_production_workload_ready,
)


_ABORT_REASON = "seven-channel-activation-failed"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionSevenChannelActivationLinuxError(RuntimeError):
    """Raised after a failed activation has attempted all owned cleanup."""


@dataclass(frozen=True)
class ProductionSevenChannelActivationRequest:
    """Frozen inputs that exist before the held workload is launched."""

    launch: ProductionApptainerLaunchRequest
    snapshot: ProductionSnapshotCaptureConfiguration
    slurm: ProductionSlurmPreconditionActivation
    event_stream_implementation_paths: ProductionEventStreamImplementationPaths
    verifier_implementation_sha256: tuple[tuple[SensorChannel, str], ...]
    readiness_timeout_seconds: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.launch, ProductionApptainerLaunchRequest)
            or not isinstance(
                self.snapshot, ProductionSnapshotCaptureConfiguration
            )
            or not isinstance(self.slurm, ProductionSlurmPreconditionActivation)
            or not isinstance(
                self.event_stream_implementation_paths,
                ProductionEventStreamImplementationPaths,
            )
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "activation request is invalid"
            )
        if self.snapshot.coordination_root != self.launch.coordination_root:
            raise ProductionSevenChannelActivationLinuxError(
                "activation roots disagree"
            )
        pins = self.verifier_implementation_sha256
        if (
            not isinstance(pins, tuple)
            or tuple(
                item[0]
                for item in pins
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
            or len(pins) != len(tuple(SensorChannel))
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[0], SensorChannel)
                or not isinstance(item[1], str)
                or _DIGEST.fullmatch(item[1]) is None
                for item in pins
            )
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "verifier pins are incomplete or reordered"
            )
        if (
            isinstance(self.readiness_timeout_seconds, bool)
            or not isinstance(self.readiness_timeout_seconds, int)
            or not 1 <= self.readiness_timeout_seconds <= 3_600
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "readiness timeout is invalid"
            )


def await_production_workload_ready(
    *,
    launch: ProductionApptainerLaunchRequest,
    process: ProductionLaunchedProcess,
    timeout_seconds: int,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> ProductionWorkloadReady:
    """Wait for one canonical gate record while continuously owning the child."""

    if (
        not isinstance(launch, ProductionApptainerLaunchRequest)
        or not callable(monotonic)
        or not callable(sleep)
        or isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= 3_600
    ):
        raise ProductionSevenChannelActivationLinuxError(
            "readiness wait inputs are invalid"
        )
    ready_path = launch.barrier_root / "workload-ready.json"
    trusted_ready_path = launch.coordination_root / "workload-ready.json"
    try:
        barrier_metadata = launch.barrier_root.lstat()
    except OSError as exc:
        raise ProductionSevenChannelActivationLinuxError(
            "production barrier root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(barrier_metadata.st_mode)
        or not stat.S_ISDIR(barrier_metadata.st_mode)
        or stat.S_IMODE(barrier_metadata.st_mode) != 0o700
        or barrier_metadata.st_uid != launch.execution_uid
        or barrier_metadata.st_gid != launch.execution_gid
    ):
        raise ProductionSevenChannelActivationLinuxError(
            "production barrier root is unsafe"
        )
    if trusted_ready_path.exists() or trusted_ready_path.is_symlink():
        raise ProductionSevenChannelActivationLinuxError(
            "trusted production gate readiness already exists"
        )
    deadline = monotonic() + timeout_seconds
    while True:
        if process.poll() is not None:
            raise ProductionSevenChannelActivationLinuxError(
                "production gate exited before readiness"
            )
        try:
            metadata = ready_path.lstat()
        except FileNotFoundError:
            if monotonic() >= deadline:
                raise ProductionSevenChannelActivationLinuxError(
                    "production gate readiness timed out"
                )
            sleep(0.01)
            continue
        except OSError as exc:
            raise ProductionSevenChannelActivationLinuxError(
                "production gate readiness is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISREG(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_size < 1
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "production gate readiness is unsafe"
            )
        descriptor = -1
        try:
            descriptor = os.open(
                ready_path,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or stat.S_IMODE(before.st_mode) != 0o600
                or before.st_uid != launch.execution_uid
                or before.st_gid != launch.execution_gid
                or before.st_size < 1
                or before.st_size > 16 * 1024 * 1024
            ):
                raise OSError("unsafe")
            payload = b"".join(iter(lambda: os.read(descriptor, 65536), b""))
            after = os.fstat(descriptor)
            identity = lambda item: (
                item.st_dev,
                item.st_ino,
                item.st_size,
                item.st_mtime_ns,
                item.st_ctime_ns,
                item.st_mode,
                item.st_uid,
                item.st_gid,
            )
            if identity(before) != identity(after) or len(payload) != before.st_size:
                raise OSError("changed")
            observed = decode_production_workload_ready(payload)
        except (OSError, TypeError, ValueError) as exc:
            # The gate publishes atomically, but a distributed filesystem may
            # briefly return inconsistent metadata or bytes immediately after
            # publication. Do not release on that observation: retain the
            # child and retry only within the existing bounded readiness wait.
            if monotonic() >= deadline:
                raise ProductionSevenChannelActivationLinuxError(
                    "production gate readiness is invalid"
                ) from exc
            sleep(0.01)
            continue
        finally:
            if descriptor >= 0:
                os.close(descriptor)
        if process.poll() is not None:
            raise ProductionSevenChannelActivationLinuxError(
                "production gate exited during readiness observation"
            )
        if (
            observed.run_id != launch.run_id
            or observed.nonce != launch.nonce
            or observed.subject.cluster_name != launch.cluster_name
            or observed.sif_sha256 != launch.sif_sha256
            or observed.command_argv_sha256
            != derive_command_argv_sha256(launch.command_argv)
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "production gate readiness disagrees with launch request"
            )
        try:
            write_production_workload_ready(trusted_ready_path, observed)
        except (OSError, FileExistsError, TypeError, ValueError) as exc:
            raise ProductionSevenChannelActivationLinuxError(
                "trusted production gate readiness cannot be retained"
            ) from exc
        if trusted_ready_path.read_bytes() != encode_production_workload_ready(
            observed
        ):
            raise ProductionSevenChannelActivationLinuxError(
                "trusted production gate readiness disagrees"
            )
        return observed


Launcher = Callable[[ProductionApptainerLaunchRequest], ProductionApptainerLaunch]
ReadyWaiter = Callable[..., ProductionWorkloadReady]
ProcessActivator = Callable[[ProductionWorkloadReady], ProcessChannelRuntimeSession]
FilesystemActivator = Callable[
    [ProductionWorkloadReady], FilesystemChannelRuntimeSession
]
NetworkActivator = Callable[[ProductionWorkloadReady], NetworkChannelRuntimeSession]
SnapshotCapture = Callable[..., ProductionSnapshotActivations]
RuntimeActivatorFactory = Callable[
    [ProductionEventStreamRuntimeConfiguration],
    ProductionEventStreamRuntimeActivator,
]


def _abort(
    launch: ProductionApptainerLaunch | None,
    sessions: list[
        tuple[
            str,
            ProcessChannelRuntimeSession
            | FilesystemChannelRuntimeSession
            | NetworkChannelRuntimeSession,
        ]
    ],
) -> tuple[str, ...]:
    failures: list[str] = []
    for label, session in reversed(sessions):
        if not session.is_active:
            continue
        try:
            session.abort(_ABORT_REASON)
        except BaseException:
            failures.append(label)
    if launch is not None:
        try:
            terminate_production_apptainer_launch(launch)
        except BaseException:
            failures.append("apptainer")
    return tuple(failures)


def activate_production_seven_channel_lifecycle(
    request: ProductionSevenChannelActivationRequest,
    *,
    process_activator: ProcessActivator,
    filesystem_activator: FilesystemActivator,
    network_activator: NetworkActivator,
    launcher: Launcher = launch_production_apptainer_gate,
    ready_waiter: ReadyWaiter = await_production_workload_ready,
    snapshot_capture: SnapshotCapture = capture_production_snapshot_activations,
) -> ProductionSevenChannelLiveInputs:
    """Activate every pre-release lifetime or unwind the owned prefix."""

    if not isinstance(request, ProductionSevenChannelActivationRequest) or any(
        not callable(item)
        for item in (
            process_activator,
            filesystem_activator,
            network_activator,
            launcher,
            ready_waiter,
            snapshot_capture,
        )
    ):
        raise ProductionSevenChannelActivationLinuxError(
            "activation transaction inputs are invalid"
        )
    launch: ProductionApptainerLaunch | None = None
    sessions: list[
        tuple[
            str,
            ProcessChannelRuntimeSession
            | FilesystemChannelRuntimeSession
            | NetworkChannelRuntimeSession,
        ]
    ] = []
    try:
        launch = launcher(request.launch)
        if not isinstance(launch, ProductionApptainerLaunch):
            raise ProductionSevenChannelActivationLinuxError(
                "launcher result is invalid"
            )
        ready = ready_waiter(
            launch=request.launch,
            process=launch.process,
            timeout_seconds=request.readiness_timeout_seconds,
        )
        if not isinstance(ready, ProductionWorkloadReady):
            raise ProductionSevenChannelActivationLinuxError(
                "readiness result is invalid"
            )
        process_session = process_activator(ready)
        if not isinstance(process_session, ProcessChannelRuntimeSession):
            raise ProductionSevenChannelActivationLinuxError(
                "process activation result is invalid"
            )
        sessions.append(("process", process_session))
        filesystem_session = filesystem_activator(ready)
        if not isinstance(filesystem_session, FilesystemChannelRuntimeSession):
            raise ProductionSevenChannelActivationLinuxError(
                "filesystem activation result is invalid"
            )
        sessions.append(("filesystem", filesystem_session))
        network_session = network_activator(ready)
        if not isinstance(network_session, NetworkChannelRuntimeSession):
            raise ProductionSevenChannelActivationLinuxError(
                "network activation result is invalid"
            )
        sessions.append(("network", network_session))
        snapshots = snapshot_capture(
            configuration=request.snapshot,
            ready=ready,
        )
        if not isinstance(snapshots, ProductionSnapshotActivations):
            raise ProductionSevenChannelActivationLinuxError(
                "snapshot activation result is invalid"
            )
        return ProductionSevenChannelLiveInputs(
            ready=ready,
            process_session=process_session,
            filesystem_session=filesystem_session,
            network_session=network_session,
            event_stream_implementation_paths=(
                request.event_stream_implementation_paths
            ),
            snapshots=snapshots,
            slurm=request.slurm,
            apptainer_launch=launch,
            verifier_implementation_sha256=(
                request.verifier_implementation_sha256
            ),
        )
    except BaseException as exc:
        cleanup_failures = _abort(launch, sessions)
        if not isinstance(exc, Exception):
            raise
        detail = f"seven-channel activation transaction failed: {exc}"
        if cleanup_failures:
            detail += f"; cleanup failures: {','.join(cleanup_failures)}"
        raise ProductionSevenChannelActivationLinuxError(detail) from exc


def activate_production_seven_channel_native_lifecycle(
    request: ProductionSevenChannelActivationRequest,
    runtime_configuration: ProductionEventStreamRuntimeConfiguration,
    *,
    runtime_activator_factory: RuntimeActivatorFactory = (
        ProductionEventStreamRuntimeActivator
    ),
    launcher: Launcher = launch_production_apptainer_gate,
    ready_waiter: ReadyWaiter = await_production_workload_ready,
    snapshot_capture: SnapshotCapture = capture_production_snapshot_activations,
) -> ProductionSevenChannelLiveInputs:
    """Activate the transaction with the concrete native Linux runtimes."""

    if (
        not isinstance(runtime_configuration, ProductionEventStreamRuntimeConfiguration)
        or runtime_configuration.run_id != request.launch.run_id
        or runtime_configuration.coordination_root
        != request.launch.coordination_root
        or runtime_configuration.cluster_name != request.launch.cluster_name
        or not callable(runtime_activator_factory)
    ):
        raise ProductionSevenChannelActivationLinuxError(
            "native runtime activation inputs disagree"
        )
    try:
        runtimes = runtime_activator_factory(runtime_configuration)
    except Exception as exc:
        raise ProductionSevenChannelActivationLinuxError(
            "native runtime activator construction failed"
        ) from exc
    for field in ("activate_process", "activate_filesystem", "activate_network"):
        if not callable(getattr(runtimes, field, None)):
            raise ProductionSevenChannelActivationLinuxError(
                "native runtime activator is incomplete"
            )
    return activate_production_seven_channel_lifecycle(
        request,
        process_activator=runtimes.activate_process,
        filesystem_activator=runtimes.activate_filesystem,
        network_activator=runtimes.activate_network,
        launcher=launcher,
        ready_waiter=ready_waiter,
        snapshot_capture=snapshot_capture,
    )
