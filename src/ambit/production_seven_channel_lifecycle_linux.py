"""Fail-closed ownership boundary for one seven-channel production release."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .filesystem_channel_runtime import FilesystemChannelRuntimeSession
from .network_channel_runtime import NetworkChannelRuntimeSession
from .process_channel_runtime import ProcessChannelRuntimeSession
from .production_apptainer_launcher_linux import (
    ProductionApptainerLaunch,
    terminate_production_apptainer_launch,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamActivations,
    ProductionEventStreamImplementationPaths,
    build_production_event_stream_activations,
)
from .production_seven_channel_release import (
    ProductionSevenChannelPreconditionSet,
    coordinate_production_seven_channel_release,
)
from .production_workload_barrier import validate_production_workload_release
from .production_slurm_precondition import ProductionSlurmPreconditionActivation
from .production_snapshot_capture_linux import ProductionSnapshotActivations
from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
)
from .schemas.sensor_bundle import SensorChannel


_ABORT_REASON = "seven-channel-precondition-or-release-failed"
_PRE_RELEASE_CANCELLATION_REASON = "seven-channel-pre-release-cancelled"
_OWNED_STOP_ORDER = ("network", "filesystem", "process", "apptainer")


class ProductionSevenChannelLifecycleLinuxError(RuntimeError):
    """Raised after a pre-release failure has triggered owned cleanup."""


@dataclass(frozen=True)
class ProductionSevenChannelOwnedCleanup:
    """Exact result of stopping every lifetime still owned before release."""

    reason: str
    owner_order: tuple[str, ...]
    stopped_owners: tuple[str, ...]
    already_inactive_owners: tuple[str, ...]
    failed_owners: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.reason, str)
            or not self.reason
            or self.owner_order != _OWNED_STOP_ORDER
            or any(
                not isinstance(item, str)
                for values in (
                    self.stopped_owners,
                    self.already_inactive_owners,
                    self.failed_owners,
                )
                for item in values
            )
            or any(
                len(values) != len(set(values))
                for values in (
                    self.stopped_owners,
                    self.already_inactive_owners,
                    self.failed_owners,
                )
            )
            or set(self.stopped_owners)
            | set(self.already_inactive_owners)
            | set(self.failed_owners)
            != set(self.owner_order)
            or any(
                set(left) & set(right)
                for left, right in (
                    (self.stopped_owners, self.already_inactive_owners),
                    (self.stopped_owners, self.failed_owners),
                    (self.already_inactive_owners, self.failed_owners),
                )
            )
        ):
            raise ProductionSevenChannelLifecycleLinuxError(
                "owned cleanup result is invalid"
            )


@dataclass(frozen=True)
class ProductionSevenChannelLiveInputs:
    """All launcher-owned lifetimes and completed pre-release observations."""

    ready: ProductionWorkloadReady
    process_session: ProcessChannelRuntimeSession
    filesystem_session: FilesystemChannelRuntimeSession
    network_session: NetworkChannelRuntimeSession
    event_stream_implementation_paths: ProductionEventStreamImplementationPaths
    snapshots: ProductionSnapshotActivations
    slurm: ProductionSlurmPreconditionActivation
    apptainer_launch: ProductionApptainerLaunch
    verifier_implementation_sha256: tuple[tuple[SensorChannel, str], ...]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.ready, ProductionWorkloadReady)
            or not isinstance(self.process_session, ProcessChannelRuntimeSession)
            or not isinstance(
                self.filesystem_session, FilesystemChannelRuntimeSession
            )
            or not isinstance(self.network_session, NetworkChannelRuntimeSession)
            or not isinstance(
                self.event_stream_implementation_paths,
                ProductionEventStreamImplementationPaths,
            )
            or not isinstance(self.snapshots, ProductionSnapshotActivations)
            or not isinstance(self.slurm, ProductionSlurmPreconditionActivation)
            or not isinstance(self.apptainer_launch, ProductionApptainerLaunch)
        ):
            raise ProductionSevenChannelLifecycleLinuxError(
                "live release inputs are invalid"
            )


@dataclass(frozen=True)
class ProductionSevenChannelReleasedWorkload:
    """Successful release plus the exact lifetimes whose ownership transferred."""

    release: ProductionWorkloadRelease
    live: ProductionSevenChannelLiveInputs

    def __post_init__(self) -> None:
        if (
            not isinstance(self.release, ProductionWorkloadRelease)
            or not isinstance(self.live, ProductionSevenChannelLiveInputs)
        ):
            raise ProductionSevenChannelLifecycleLinuxError(
                "released workload ownership is invalid"
            )


ReleaseCoordinator = Callable[..., ProductionWorkloadRelease]
EventActivationBuilder = Callable[..., ProductionEventStreamActivations]


def _stop_owned(
    live: ProductionSevenChannelLiveInputs, reason: str
) -> ProductionSevenChannelOwnedCleanup:
    stopped: list[str] = []
    inactive: list[str] = []
    failures: list[str] = []
    sessions = (
        ("network", live.network_session),
        ("filesystem", live.filesystem_session),
        ("process", live.process_session),
    )
    for label, session in sessions:
        if not session.is_active:
            inactive.append(label)
            continue
        try:
            session.abort(reason)
            stopped.append(label)
        except BaseException:
            failures.append(label)
    if live.apptainer_launch.process.poll() is not None:
        inactive.append("apptainer")
        return ProductionSevenChannelOwnedCleanup(
            reason=reason,
            owner_order=_OWNED_STOP_ORDER,
            stopped_owners=tuple(stopped),
            already_inactive_owners=tuple(inactive),
            failed_owners=tuple(failures),
        )
    try:
        terminate_production_apptainer_launch(live.apptainer_launch)
        stopped.append("apptainer")
    except BaseException:
        failures.append("apptainer")
    return ProductionSevenChannelOwnedCleanup(
        reason=reason,
        owner_order=_OWNED_STOP_ORDER,
        stopped_owners=tuple(stopped),
        already_inactive_owners=tuple(inactive),
        failed_owners=tuple(failures),
    )


def abort_production_seven_channel_pre_release(
    live: ProductionSevenChannelLiveInputs,
) -> ProductionSevenChannelOwnedCleanup:
    """Stop all still-owned lifetimes without publishing workload release.

    This is the N05 cancellation boundary.  It deliberately performs no Slurm
    operation: the caller must first retain this cleanup result and then cancel
    only the independently verified job identity.
    """

    if not isinstance(live, ProductionSevenChannelLiveInputs):
        raise ProductionSevenChannelLifecycleLinuxError(
            "live cancellation inputs are invalid"
        )
    return _stop_owned(live, _PRE_RELEASE_CANCELLATION_REASON)


def _abort_owned(live: ProductionSevenChannelLiveInputs) -> tuple[str, ...]:
    return _stop_owned(live, _ABORT_REASON).failed_owners


def _require_active(live: ProductionSevenChannelLiveInputs) -> None:
    if not all(
        (
            live.process_session.is_active,
            live.filesystem_session.is_active,
            live.network_session.is_active,
        )
    ):
        raise ProductionSevenChannelLifecycleLinuxError(
            "an owned collector session is not live"
        )
    if live.apptainer_launch.process.poll() is not None:
        raise ProductionSevenChannelLifecycleLinuxError(
            "the owned Apptainer gate is not live"
        )


def _configuration(
    live: ProductionSevenChannelLiveInputs,
    event_streams: ProductionEventStreamActivations,
) -> ProductionSevenChannelPreconditionSet:
    return ProductionSevenChannelPreconditionSet(
        process=event_streams.process,
        filesystem=event_streams.filesystem,
        network=event_streams.network,
        credential=live.snapshots.credential,
        slurm=live.slurm,
        apptainer=live.apptainer_launch.activation,
        device=live.snapshots.device,
        verifier_implementation_sha256=(
            live.verifier_implementation_sha256
        ),
    )


def release_production_seven_channel_workload(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    expected_compatibility_manifest_sha256: str,
    command_argv: tuple[str, ...],
    live: ProductionSevenChannelLiveInputs,
    coordinator: ReleaseCoordinator = coordinate_production_seven_channel_release,
    event_activation_builder: EventActivationBuilder = (
        build_production_event_stream_activations
    ),
) -> ProductionSevenChannelReleasedWorkload:
    """Publish release once or abort every still-owned pre-release lifetime.

    Ownership transfers to the terminal lifecycle only after the coordinator
    returns a verified release. Before that point, every failure stops the
    collectors in reverse startup order and then terminates the gated child.
    """

    if not isinstance(live, ProductionSevenChannelLiveInputs):
        raise ProductionSevenChannelLifecycleLinuxError(
            "live release inputs are invalid"
        )
    try:
        if not callable(coordinator) or not callable(event_activation_builder):
            raise ProductionSevenChannelLifecycleLinuxError(
                "release dependency is invalid"
            )
        _require_active(live)
        event_streams = event_activation_builder(
            coordination_root=coordination_root,
            process_session=live.process_session,
            filesystem_session=live.filesystem_session,
            network_session=live.network_session,
            implementation_paths=live.event_stream_implementation_paths,
        )
        if not isinstance(event_streams, ProductionEventStreamActivations):
            raise ProductionSevenChannelLifecycleLinuxError(
                "event-stream activation result is invalid"
            )
        configured = _configuration(live, event_streams)
        released = coordinator(
            coordination_root=coordination_root,
            barrier_root=live.apptainer_launch.barrier_root,
            compatibility_manifest_path=compatibility_manifest_path,
            expected_compatibility_manifest_sha256=(
                expected_compatibility_manifest_sha256
            ),
            command_argv=command_argv,
            configuration=configured,
        )
        if not isinstance(released, ProductionWorkloadRelease):
            raise ProductionSevenChannelLifecycleLinuxError(
                "release coordinator result is invalid"
            )
        validate_production_workload_release(live.ready, released)
        return ProductionSevenChannelReleasedWorkload(
            release=released,
            live=live,
        )
    except BaseException as exc:
        cleanup_failures = _abort_owned(live)
        if not isinstance(exc, Exception):
            raise
        detail = f"seven-channel release transaction failed: {exc}"
        if cleanup_failures:
            detail += f"; cleanup failures: {','.join(cleanup_failures)}"
        raise ProductionSevenChannelLifecycleLinuxError(detail) from exc
