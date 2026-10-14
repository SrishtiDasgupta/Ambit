from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.compatibility_manifest_materializer import (
    ChannelMaterializationSource,
)
from src.ambit.production_sensor_bundle_admission import (
    AdmittedProductionChannel,
    ProductionSensorBundleAdmissionError,
    assemble_production_sensor_bundle,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)


NOW = datetime(2026, 10, 14, 14, tzinfo=timezone.utc)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _channels(tmp_path: Path) -> tuple[AdmittedProductionChannel, ...]:
    values = []
    for channel in SensorChannel:
        source = ChannelMaterializationSource(
            channel=channel,
            implementation_path=tmp_path / f"{channel.value}.implementation",
            qualification_binding_path=tmp_path / f"{channel.value}.binding",
            qualification_validator_path=tmp_path / f"{channel.value}.validator",
            qualification_source_path=tmp_path / f"{channel.value}.source",
        )
        values.append(
            AdmittedProductionChannel(
                plan=SensorChannelPlan(
                    channel=channel,
                    producer=VersionedReference(f"{channel.value}-producer", "0.1"),
                    configuration_sha256=_digest(channel.value),
                    scope=VersionedReference(f"{channel.value}-scope", "0.1"),
                    collection_mode=(
                        SensorCollectionMode.EVENT_STREAM
                        if channel
                        in {
                            SensorChannel.PROCESS_LIFECYCLE,
                            SensorChannel.FILESYSTEM,
                            SensorChannel.NETWORK_SERVICE,
                        }
                        else SensorCollectionMode.SNAPSHOT_SEQUENCE
                    ),
                    applicability=(
                        SensorApplicability.RESOURCE_CONDITIONAL
                        if channel is SensorChannel.DEVICE_ACCELERATOR
                        else SensorApplicability.ALWAYS
                    ),
                    evidence_artifact_ids=(f"{channel.value}-artifact",),
                ),
                materialization_source=source,
                qualification_run_id=f"qualify-{channel.value}-001",
            )
        )
    return tuple(values)


def test_assembles_exactly_seven_admitted_channels(tmp_path: Path) -> None:
    result = assemble_production_sensor_bundle(
        channels=_channels(tmp_path),
        created_at_utc=NOW,
    )

    assert len(result.plan.channels) == 7
    assert len(result.materialization_sources) == 7
    assert tuple(item.channel for item in result.plan.channels) == tuple(
        sorted(SensorChannel, key=lambda item: item.value)
    )
    assert dict(result.qualification_run_ids)[SensorChannel.SLURM] == (
        "qualify-slurm-001"
    )


def test_rejects_missing_or_duplicate_channels(tmp_path: Path) -> None:
    channels = _channels(tmp_path)
    with pytest.raises(ProductionSensorBundleAdmissionError, match="exactly once"):
        assemble_production_sensor_bundle(
            channels=channels[:-1],
            created_at_utc=NOW,
        )
    with pytest.raises(ProductionSensorBundleAdmissionError, match="exactly once"):
        assemble_production_sensor_bundle(
            channels=channels[:-1] + (channels[0],),
            created_at_utc=NOW,
        )


def test_rejects_plan_to_materialization_channel_disagreement(
    tmp_path: Path,
) -> None:
    channels = list(_channels(tmp_path))
    source = channels[0].materialization_source
    with pytest.raises(ProductionSensorBundleAdmissionError, match="disagrees"):
        AdmittedProductionChannel(
            plan=channels[0].plan,
            materialization_source=ChannelMaterializationSource(
                channel=SensorChannel.SLURM,
                implementation_path=source.implementation_path,
                qualification_binding_path=source.qualification_binding_path,
                qualification_validator_path=source.qualification_validator_path,
                qualification_source_path=source.qualification_source_path,
            ),
            qualification_run_id=channels[0].qualification_run_id,
        )
