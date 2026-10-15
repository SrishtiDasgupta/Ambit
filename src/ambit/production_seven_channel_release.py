"""Exact seven-channel composition for the production release coordinator."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .production_apptainer_precondition import (
    ProductionApptainerPreconditionActivation,
    ProductionApptainerPreconditionVerifier,
)
from .production_event_stream_precondition import (
    ProductionEventStreamActivation,
    ProductionEventStreamPreconditionVerifier,
)
from .production_slurm_precondition import (
    ProductionSlurmPreconditionActivation,
    ProductionSlurmPreconditionVerifier,
)
from .production_snapshot_precondition import (
    ProductionSnapshotPreconditionActivation,
    ProductionSnapshotPreconditionVerifier,
)
from .production_workload_release_coordinator import (
    ProductionChannelPreconditionVerifier,
    coordinate_production_workload_release,
)
from .schemas.production_workload_barrier import ProductionWorkloadRelease
from .schemas.sensor_bundle import SensorChannel


_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionSevenChannelReleaseError(ValueError):
    """Raised when the frozen seven-channel release wiring is incomplete."""


@dataclass(frozen=True)
class ProductionSevenChannelPreconditionSet:
    """Typed activations and verifier pins for one production release."""

    process: ProductionEventStreamActivation
    filesystem: ProductionEventStreamActivation
    network: ProductionEventStreamActivation
    credential: ProductionSnapshotPreconditionActivation
    slurm: ProductionSlurmPreconditionActivation
    apptainer: ProductionApptainerPreconditionActivation
    device: ProductionSnapshotPreconditionActivation
    verifier_implementation_sha256: tuple[tuple[SensorChannel, str], ...]

    def __post_init__(self) -> None:
        expected_event = (
            ("process", SensorChannel.PROCESS_LIFECYCLE),
            ("filesystem", SensorChannel.FILESYSTEM),
            ("network", SensorChannel.NETWORK_SERVICE),
        )
        for field, channel in expected_event:
            value = getattr(self, field)
            if (
                not isinstance(value, ProductionEventStreamActivation)
                or value.channel is not channel
            ):
                raise ProductionSevenChannelReleaseError(
                    f"{field} activation disagrees with its channel"
                )
        for field, channel in (
            ("credential", SensorChannel.CREDENTIAL_CONTEXT),
            ("device", SensorChannel.DEVICE_ACCELERATOR),
        ):
            value = getattr(self, field)
            if (
                not isinstance(value, ProductionSnapshotPreconditionActivation)
                or value.channel is not channel
            ):
                raise ProductionSevenChannelReleaseError(
                    f"{field} activation disagrees with its channel"
                )
        if not isinstance(self.slurm, ProductionSlurmPreconditionActivation):
            raise ProductionSevenChannelReleaseError("Slurm activation is invalid")
        if not isinstance(
            self.apptainer, ProductionApptainerPreconditionActivation
        ):
            raise ProductionSevenChannelReleaseError(
                "Apptainer activation is invalid"
            )
        if (
            not isinstance(self.verifier_implementation_sha256, tuple)
            or tuple(
                channel for channel, _ in self.verifier_implementation_sha256
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None
                for _, digest in self.verifier_implementation_sha256
            )
        ):
            raise ProductionSevenChannelReleaseError(
                "verifier pins must cover the frozen channel order exactly"
            )


def build_production_channel_precondition_verifiers(
    configuration: ProductionSevenChannelPreconditionSet,
) -> tuple[ProductionChannelPreconditionVerifier, ...]:
    """Construct exactly one concrete verifier for every frozen channel."""

    if not isinstance(configuration, ProductionSevenChannelPreconditionSet):
        raise ProductionSevenChannelReleaseError(
            "configuration must be a seven-channel precondition set"
        )
    pins = dict(configuration.verifier_implementation_sha256)
    verifiers: tuple[ProductionChannelPreconditionVerifier, ...] = (
        ProductionEventStreamPreconditionVerifier(
            activation=configuration.process,
            implementation_sha256=pins[SensorChannel.PROCESS_LIFECYCLE],
        ),
        ProductionEventStreamPreconditionVerifier(
            activation=configuration.filesystem,
            implementation_sha256=pins[SensorChannel.FILESYSTEM],
        ),
        ProductionEventStreamPreconditionVerifier(
            activation=configuration.network,
            implementation_sha256=pins[SensorChannel.NETWORK_SERVICE],
        ),
        ProductionSnapshotPreconditionVerifier(
            activation=configuration.credential,
            implementation_sha256=pins[SensorChannel.CREDENTIAL_CONTEXT],
        ),
        ProductionSlurmPreconditionVerifier(
            activation=configuration.slurm,
            implementation_sha256=pins[SensorChannel.SLURM],
        ),
        ProductionApptainerPreconditionVerifier(
            activation=configuration.apptainer,
            implementation_sha256=pins[SensorChannel.APPTAINER],
        ),
        ProductionSnapshotPreconditionVerifier(
            activation=configuration.device,
            implementation_sha256=pins[SensorChannel.DEVICE_ACCELERATOR],
        ),
    )
    if tuple(item.channel for item in verifiers) != tuple(SensorChannel):
        raise ProductionSevenChannelReleaseError(
            "constructed verifier order is invalid"
        )
    return verifiers


def coordinate_production_seven_channel_release(
    *,
    coordination_root: Path,
    barrier_root: Path,
    compatibility_manifest_path: Path,
    expected_compatibility_manifest_sha256: str,
    command_argv: tuple[str, ...],
    configuration: ProductionSevenChannelPreconditionSet,
) -> ProductionWorkloadRelease:
    """Run the generic coordinator with the exact concrete seven-channel set."""

    verifiers = build_production_channel_precondition_verifiers(configuration)
    return coordinate_production_workload_release(
        coordination_root=coordination_root,
        barrier_root=barrier_root,
        compatibility_manifest_path=compatibility_manifest_path,
        expected_compatibility_manifest_sha256=(
            expected_compatibility_manifest_sha256
        ),
        command_argv=command_argv,
        verifiers=verifiers,
        expected_verifier_implementation_sha256=(
            configuration.verifier_implementation_sha256
        ),
    )
