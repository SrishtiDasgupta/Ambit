from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.compatibility_manifest import (
    ChannelCompatibility,
    CompatibilityManifest,
    CompatibilityManifestValidationError,
    NodePlatformIdentity,
    NormalizerCompatibility,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.schemas.sensor_bundle import SensorChannel


SHA_A = "a" * 64
SHA_B = "b" * 64
BOOT_A = "292742ba-1227-4ef5-972e-12856c2032cd"


def ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier=identifier, version=version)


def channel(value: SensorChannel) -> ChannelCompatibility:
    return ChannelCompatibility(
        channel=value,
        producer=ref(f"{value.value}-producer"),
        implementation_sha256=SHA_A,
        raw_schema=f"ambit.{value.value}/v0.1",
        configuration_sha256=SHA_B,
        scope=ref(f"{value.value}-scope"),
        qualification_evidence_sha256=SHA_A,
    )


def manifest(run_id: str = "run-001") -> CompatibilityManifest:
    return CompatibilityManifest(
        run_id=run_id,
        created_at_utc=datetime(2026, 10, 9, 10, 0, tzinfo=timezone.utc),
        code_commit="1" * 40,
        cluster_name="white-lion",
        nodes=(
            NodePlatformIdentity(
                node_name="white-lion-node3",
                kernel_release="5.15.0-194-generic",
                boot_id=BOOT_A,
                btf_sha256=SHA_A,
            ),
        ),
        slurm_version="slurm 25.05.3",
        apptainer_version="1.5.1",
        bundle=ref("ambit-common-hpc-sensor-bundle"),
        sensor_bundle_plan_sha256=SHA_B,
        channels=tuple(channel(value) for value in reversed(tuple(SensorChannel))),
        normalizers=(
            NormalizerCompatibility(
                normalizer=ref("process-normalizer"),
                implementation_sha256=SHA_A,
                source_schema="ambit.process-lifecycle-jsonl/v0.1",
                target_schema="ambit.operation/v0.2",
            ),
        ),
        graph_builder=ref("ambit-job-graph-builder", "0.2"),
        graph_builder_sha256=SHA_A,
        graph_schema="ambit.job-graph/v0.2",
        contract_evaluator=None,
        contract_evaluator_sha256=None,
        contract_schema=None,
    )


def test_manifest_is_immutable_canonical_and_has_stable_epoch() -> None:
    value = manifest()

    assert value.channels == tuple(sorted(value.channels, key=lambda item: item.channel.value))
    assert value.compatibility_epoch_id.startswith("compatibility-sha256:")
    assert manifest("run-002").compatibility_epoch_id == value.compatibility_epoch_id
    with pytest.raises(FrozenInstanceError):
        value.run_id = "changed"  # type: ignore[misc]


def test_boot_and_capture_time_do_not_change_measurement_epoch() -> None:
    value = manifest()
    changed_node = replace(value.nodes[0], boot_id="11111111-2222-4333-8444-555555555555")
    changed = replace(
        value,
        run_id="run-002",
        created_at_utc=datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc),
        nodes=(changed_node,),
    )

    assert changed.compatibility_epoch_id == value.compatibility_epoch_id


def test_measurement_configuration_changes_epoch() -> None:
    value = manifest()
    changed_channel = replace(value.channels[0], configuration_sha256="c" * 64)
    changed = replace(value, channels=(changed_channel,) + value.channels[1:])

    assert changed.compatibility_epoch_id != value.compatibility_epoch_id


def test_manifest_requires_every_sensor_channel_exactly_once() -> None:
    value = manifest()

    with pytest.raises(CompatibilityManifestValidationError, match="every sensor channel"):
        replace(value, channels=value.channels[:-1])


def test_contract_fields_are_all_present_or_all_absent() -> None:
    value = manifest()

    with pytest.raises(CompatibilityManifestValidationError, match="contract evaluator"):
        replace(value, contract_evaluator=ref("contract-evaluator"))


def test_duplicate_normalizer_identity_is_rejected() -> None:
    value = manifest()

    with pytest.raises(CompatibilityManifestValidationError, match="normalizer identifiers"):
        replace(value, normalizers=value.normalizers + value.normalizers)


@pytest.mark.parametrize("commit", ["", "A" * 40, "1" * 39, "not-a-commit"])
def test_code_commit_is_exact_lowercase_git_object_name(commit: str) -> None:
    with pytest.raises(CompatibilityManifestValidationError, match="code_commit"):
        replace(manifest(), code_commit=commit)

