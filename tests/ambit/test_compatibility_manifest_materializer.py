from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.compatibility_manifest_materializer import (
    ChannelMaterializationSource,
    ChannelQualificationBinding,
    CompatibilityManifestMaterializationError,
    NormalizerMaterializationSource,
    materialize_compatibility_manifest,
    write_channel_qualification_binding,
)
from src.ambit.schemas.compatibility_manifest import NodePlatformIdentity
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import (
    SensorApplicability,
    SensorBundlePlan,
    SensorChannel,
    SensorChannelPlan,
    SensorCollectionMode,
)
from src.ambit.storage.json_compatibility_manifest import read_compatibility_manifest
from src.ambit.storage.json_sensor_bundle import write_sensor_bundle_plan


def ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def plan() -> SensorBundlePlan:
    return SensorBundlePlan(
        bundle=ref("ambit-common-hpc-sensor-bundle"),
        created_at_utc=datetime(2026, 10, 9, 10, 0, tzinfo=timezone.utc),
        channels=tuple(
            SensorChannelPlan(
                channel=channel,
                producer=ref(f"{channel.value}-producer"),
                configuration_sha256=digest(f"config:{channel.value}".encode()),
                scope=ref(f"{channel.value}-scope"),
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
                evidence_artifact_ids=(f"{channel.value}-raw",),
            )
            for channel in SensorChannel
        ),
    )


def sources(
    root: Path, bundle: SensorBundlePlan
) -> tuple[ChannelMaterializationSource, ...]:
    result = []
    planned = {item.channel: item for item in bundle.channels}
    for channel in SensorChannel:
        implementation = root / f"{channel.value}.implementation"
        qualification_source = root / f"{channel.value}.qualification-source"
        qualification_validator = root / f"{channel.value}.validator"
        qualification_binding = root / f"{channel.value}.qualification.json"
        implementation.write_bytes(f"implementation:{channel.value}".encode())
        qualification_source.write_bytes(f"qualification:{channel.value}".encode())
        qualification_validator.write_bytes(f"validator:{channel.value}".encode())
        declared = planned[channel]
        write_channel_qualification_binding(
            qualification_binding,
            ChannelQualificationBinding(
                channel=channel,
                producer=declared.producer,
                implementation_sha256=digest(implementation.read_bytes()),
                raw_schema=f"ambit.{channel.value}/v0.1",
                configuration_sha256=declared.configuration_sha256,
                scope=declared.scope,
                qualification_run_id=f"qualify-{channel.value}-001",
                validator=ref(f"{channel.value}-validator"),
                validator_implementation_sha256=digest(
                    qualification_validator.read_bytes()
                ),
                source_evidence_sha256=digest(qualification_source.read_bytes()),
                qualified=True,
                failure_codes=(),
            ),
        )
        result.append(
            ChannelMaterializationSource(
                channel=channel,
                implementation_path=implementation,
                qualification_binding_path=qualification_binding,
                qualification_validator_path=qualification_validator,
                qualification_source_path=qualification_source,
            )
        )
    return tuple(result)


def materialize(root: Path, channel_sources: tuple[ChannelMaterializationSource, ...]):
    normalizer = root / "normalizer.py"
    graph_builder = root / "graph-builder.py"
    normalizer.write_text("normalizer\n", encoding="utf-8")
    graph_builder.write_text("graph builder\n", encoding="utf-8")
    return materialize_compatibility_manifest(
        run_id="run-001",
        created_at_utc=datetime(2026, 10, 9, 11, 0, tzinfo=timezone.utc),
        code_commit="1" * 40,
        cluster_name="white-lion",
        nodes=(
            NodePlatformIdentity(
                node_name="white-lion-node3",
                kernel_release="5.15.0-194-generic",
                boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
                btf_sha256="a" * 64,
            ),
        ),
        slurm_version="slurm 25.05.3",
        apptainer_version="1.5.1",
        sensor_bundle_plan_path=root / "sensor-bundle-plan.json",
        channels=channel_sources,
        normalizers=(
            NormalizerMaterializationSource(
                normalizer=ref("ambit-normalizer"),
                implementation_path=normalizer,
                source_schema="ambit.raw/v0.1",
                target_schema="ambit.operation/v0.2",
            ),
        ),
        graph_builder=ref("ambit-job-graph-builder", "0.2"),
        graph_builder_path=graph_builder,
        graph_schema="ambit.job-graph/v0.2",
        destination=root / "compatibility-manifest.json",
    )


@pytest.fixture
def complete_sources(tmp_path: Path):
    bundle = plan()
    write_sensor_bundle_plan(tmp_path / "sensor-bundle-plan.json", bundle)
    return bundle, sources(tmp_path, bundle)


def test_materializes_only_from_all_seven_bound_qualified_channels(
    tmp_path: Path, complete_sources
) -> None:
    _, channel_sources = complete_sources

    result = materialize(tmp_path, channel_sources)

    assert len(result.channels) == 7
    assert result.channel_by_name[SensorChannel.FILESYSTEM].implementation_sha256 == digest(
        (tmp_path / "filesystem.implementation").read_bytes()
    )
    assert read_compatibility_manifest(tmp_path / "compatibility-manifest.json") == result


def test_refuses_an_incomplete_fixed_channel_set(
    tmp_path: Path, complete_sources
) -> None:
    _, channel_sources = complete_sources

    with pytest.raises(
        CompatibilityManifestMaterializationError,
        match="every channel materialization source",
    ):
        materialize(tmp_path, channel_sources[:-1])


def test_refuses_implementation_changed_after_qualification(
    tmp_path: Path, complete_sources
) -> None:
    _, channel_sources = complete_sources
    channel_sources[0].implementation_path.write_bytes(b"changed implementation")

    with pytest.raises(
        CompatibilityManifestMaterializationError,
        match="does not bind the plan and implementation",
    ):
        materialize(tmp_path, channel_sources)


def test_refuses_changed_qualification_source_evidence(
    tmp_path: Path, complete_sources
) -> None:
    _, channel_sources = complete_sources
    channel_sources[0].qualification_source_path.write_bytes(b"changed evidence")

    with pytest.raises(
        CompatibilityManifestMaterializationError,
        match="source evidence digest disagrees",
    ):
        materialize(tmp_path, channel_sources)


def test_refuses_changed_qualification_validator(
    tmp_path: Path, complete_sources
) -> None:
    _, channel_sources = complete_sources
    channel_sources[0].qualification_validator_path.write_bytes(b"changed validator")

    with pytest.raises(
        CompatibilityManifestMaterializationError,
        match="qualification validator digest disagrees",
    ):
        materialize(tmp_path, channel_sources)


def test_refuses_noncanonical_or_unqualified_binding(
    tmp_path: Path, complete_sources
) -> None:
    bundle, channel_sources = complete_sources
    source = channel_sources[0]
    source.qualification_binding_path.unlink()
    declared = {item.channel: item for item in bundle.channels}[source.channel]
    write_channel_qualification_binding(
        source.qualification_binding_path,
        ChannelQualificationBinding(
            channel=source.channel,
            producer=declared.producer,
            implementation_sha256=digest(source.implementation_path.read_bytes()),
            raw_schema="ambit.raw/v0.1",
            configuration_sha256=declared.configuration_sha256,
            scope=declared.scope,
            qualification_run_id="failed-qualification-001",
            validator=ref(f"{source.channel.value}-validator"),
            validator_implementation_sha256=digest(
                source.qualification_validator_path.read_bytes()
            ),
            source_evidence_sha256=digest(source.qualification_source_path.read_bytes()),
            qualified=False,
            failure_codes=("sensor-unavailable",),
        ),
    )

    with pytest.raises(
        CompatibilityManifestMaterializationError, match="is not qualified"
    ):
        materialize(tmp_path, channel_sources)


def test_refuses_symlinked_artifact(tmp_path: Path, complete_sources) -> None:
    _, channel_sources = complete_sources
    source = channel_sources[0]
    real = source.implementation_path
    link = tmp_path / "implementation-link"
    os.symlink(real, link)
    changed = (replace(source, implementation_path=link),) + channel_sources[1:]

    with pytest.raises(
        CompatibilityManifestMaterializationError, match="readable regular file"
    ):
        materialize(tmp_path, changed)


def test_refuses_qualification_bound_to_a_different_plan(
    tmp_path: Path, complete_sources
) -> None:
    bundle, channel_sources = complete_sources
    source = channel_sources[0]
    source.qualification_binding_path.unlink()
    declared = {item.channel: item for item in bundle.channels}[source.channel]
    write_channel_qualification_binding(
        source.qualification_binding_path,
        ChannelQualificationBinding(
            channel=source.channel,
            producer=declared.producer,
            implementation_sha256=digest(source.implementation_path.read_bytes()),
            raw_schema="ambit.raw/v0.1",
            configuration_sha256="f" * 64,
            scope=declared.scope,
            qualification_run_id="wrong-plan-001",
            validator=ref(f"{source.channel.value}-validator"),
            validator_implementation_sha256=digest(
                source.qualification_validator_path.read_bytes()
            ),
            source_evidence_sha256=digest(source.qualification_source_path.read_bytes()),
            qualified=True,
            failure_codes=(),
        ),
    )

    with pytest.raises(
        CompatibilityManifestMaterializationError,
        match="does not bind the plan and implementation",
    ):
        materialize(tmp_path, channel_sources)
