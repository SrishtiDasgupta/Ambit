"""Assemble the fixed seven-channel plan from source-bound admissions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .apptainer_channel_bundle_adapter import load_qualified_apptainer_channel
from .compatibility_manifest_materializer import ChannelMaterializationSource
from .credential_context_bundle_adapter import (
    load_qualified_credential_context_channel,
)
from .device_accelerator_bundle_adapter import (
    load_qualified_device_accelerator_channel,
)
from .filesystem_channel_bundle_adapter import load_qualified_filesystem_channel
from .network_channel_bundle_adapter import load_qualified_network_channel
from .process_channel_bundle_adapter import load_qualified_process_channel
from .schemas.run_artifacts import VersionedReference
from .schemas.sensor_bundle import SensorBundlePlan, SensorChannel, SensorChannelPlan
from .slurm_channel_bundle_adapter import load_qualified_slurm_channel


class ProductionSensorBundleAdmissionError(ValueError):
    """Raised when the production seven-channel admission is incomplete."""


@dataclass(frozen=True)
class ProductionChannelBindingRoots:
    process_lifecycle: Path
    filesystem: Path
    network_service: Path
    credential_context: Path
    slurm: Path
    apptainer: Path
    device_accelerator: Path


@dataclass(frozen=True)
class AdmittedProductionChannel:
    plan: SensorChannelPlan
    materialization_source: ChannelMaterializationSource
    qualification_run_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.plan, SensorChannelPlan):
            raise ProductionSensorBundleAdmissionError("channel plan is invalid")
        if not isinstance(self.materialization_source, ChannelMaterializationSource):
            raise ProductionSensorBundleAdmissionError(
                "channel materialization source is invalid"
            )
        if (
            not isinstance(self.qualification_run_id, str)
            or not self.qualification_run_id
            or self.qualification_run_id != self.qualification_run_id.strip()
        ):
            raise ProductionSensorBundleAdmissionError(
                "qualification run identity is invalid"
            )
        if self.plan.channel is not self.materialization_source.channel:
            raise ProductionSensorBundleAdmissionError(
                "channel plan disagrees with materialization source"
            )


@dataclass(frozen=True)
class AdmittedProductionSensorBundle:
    plan: SensorBundlePlan
    materialization_sources: tuple[ChannelMaterializationSource, ...]
    qualification_run_ids: tuple[tuple[SensorChannel, str], ...]


def assemble_production_sensor_bundle(
    *,
    channels: tuple[AdmittedProductionChannel, ...],
    created_at_utc: datetime,
) -> AdmittedProductionSensorBundle:
    """Require exactly one admitted source for each fixed production channel."""

    if not isinstance(channels, tuple) or any(
        not isinstance(item, AdmittedProductionChannel) for item in channels
    ):
        raise ProductionSensorBundleAdmissionError(
            "admitted channels must be a tuple"
        )
    names = tuple(item.plan.channel for item in channels)
    if len(names) != len(SensorChannel) or set(names) != set(SensorChannel):
        raise ProductionSensorBundleAdmissionError(
            "every production sensor channel must occur exactly once"
        )
    ordered = tuple(sorted(channels, key=lambda item: item.plan.channel.value))
    try:
        plan = SensorBundlePlan(
            bundle=VersionedReference("ambit-common-hpc-sensor-bundle", "0.1"),
            created_at_utc=created_at_utc,
            channels=tuple(item.plan for item in ordered),
        )
    except (TypeError, ValueError) as exc:
        raise ProductionSensorBundleAdmissionError(
            "admitted channel plans cannot form the production bundle"
        ) from exc
    return AdmittedProductionSensorBundle(
        plan=plan,
        materialization_sources=tuple(
            item.materialization_source for item in ordered
        ),
        qualification_run_ids=tuple(
            (item.plan.channel, item.qualification_run_id) for item in ordered
        ),
    )


def load_qualified_production_sensor_bundle(
    *,
    roots: ProductionChannelBindingRoots,
    created_at_utc: datetime,
) -> AdmittedProductionSensorBundle:
    """Replay all seven source-bound packages and assemble their exact plan."""

    if not isinstance(roots, ProductionChannelBindingRoots):
        raise ProductionSensorBundleAdmissionError("binding roots are invalid")
    try:
        loaded = (
            load_qualified_process_channel(binding_root=roots.process_lifecycle),
            load_qualified_filesystem_channel(binding_root=roots.filesystem),
            load_qualified_network_channel(binding_root=roots.network_service),
            load_qualified_credential_context_channel(
                binding_root=roots.credential_context
            ),
            load_qualified_slurm_channel(binding_root=roots.slurm),
            load_qualified_apptainer_channel(binding_root=roots.apptainer),
            load_qualified_device_accelerator_channel(
                binding_root=roots.device_accelerator
            ),
        )
        channels = tuple(
            AdmittedProductionChannel(
                plan=item.plan,
                materialization_source=item.materialization_source,
                qualification_run_id=item.qualification_run_id,
            )
            for item in loaded
        )
        return assemble_production_sensor_bundle(
            channels=channels,
            created_at_utc=created_at_utc,
        )
    except ProductionSensorBundleAdmissionError:
        raise
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionSensorBundleAdmissionError(
            "a source-bound production channel failed independent replay"
        ) from exc
