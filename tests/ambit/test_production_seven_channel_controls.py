from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.production_seven_channel_controls import (
    ProductionSevenChannelControlSources,
    ProductionSevenChannelControlsError,
    materialize_production_seven_channel_controls,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_credential_context_configuration import (
    encode_credential_classification_manifest,
)
from tests.ambit.test_production_snapshot_precondition import classification
from tests.ambit.test_production_workload_release_coordinator import manifest


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _inputs(tmp_path: Path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    sources = tmp_path / "sources"
    sources.mkdir()
    controls: dict[SensorChannel, tuple[Path, Path]] = {}
    channels = []
    classification_payload = encode_credential_classification_manifest(
        classification()
    )
    classification_path = sources / "credential-classification.json"
    classification_path.write_bytes(classification_payload)
    for channel in SensorChannel:
        configuration = sources / f"{channel.value}-configuration.json"
        implementation = sources / f"{channel.value}-implementation.json"
        configuration_payload = _canonical(
            {
                "channel": channel.value,
                **(
                    {
                        "classification_manifest_sha256": hashlib.sha256(
                            classification_payload
                        ).hexdigest()
                    }
                    if channel is SensorChannel.CREDENTIAL_CONTEXT
                    else {}
                ),
            }
        )
        implementation_payload = _canonical(
            {"channel": channel.value, "implementation": "qualified"}
        )
        configuration.write_bytes(configuration_payload)
        implementation.write_bytes(implementation_payload)
        controls[channel] = (configuration, implementation)
        original = next(item for item in manifest().channels if item.channel is channel)
        channels.append(
            replace(
                original,
                configuration_sha256=hashlib.sha256(
                    configuration_payload
                ).hexdigest(),
                implementation_sha256=hashlib.sha256(
                    implementation_payload
                ).hexdigest(),
            )
        )
    compatibility_payload = encode_compatibility_manifest(
        replace(manifest(), channels=tuple(channels))
    )
    compatibility = sources / "compatibility-manifest.json"
    compatibility.write_bytes(compatibility_payload)
    return (
        compatibility,
        hashlib.sha256(compatibility_payload).hexdigest(),
        ProductionSevenChannelControlSources(
            channels=tuple(
                (channel, *controls[channel]) for channel in SensorChannel
            ),
            credential_classification=classification_path,
        ),
    )


def test_materializes_exact_compatibility_bound_controls(tmp_path: Path) -> None:
    compatibility, digest, sources = _inputs(tmp_path)
    root = tmp_path / "run"
    root.mkdir(mode=0o700)

    result = materialize_production_seven_channel_controls(
        coordination_root=root,
        compatibility_manifest_path=compatibility,
        expected_compatibility_manifest_sha256=digest,
        sources=sources,
    )

    assert tuple(channel for channel, _, _ in result.channels) == tuple(
        SensorChannel
    )
    for channel, configuration, implementation in result.channels:
        assert configuration == root / f"controls/{channel.value}/configuration.json"
        assert implementation == root / f"controls/{channel.value}/implementation.json"
        assert configuration.stat().st_mode & 0o777 == 0o600
        assert implementation.stat().st_mode & 0o777 == 0o600
    assert result.credential_classification == (
        root / "controls/credential-context/classification.json"
    )


def test_rejects_control_or_manifest_substitution_without_partial_publication(
    tmp_path: Path,
) -> None:
    compatibility, digest, sources = _inputs(tmp_path)
    root = tmp_path / "run"
    root.mkdir(mode=0o700)
    sources.channels[0][2].write_bytes(b"substituted\n")

    with pytest.raises(
        ProductionSevenChannelControlsError,
        match="implementation digest disagrees",
    ):
        materialize_production_seven_channel_controls(
            coordination_root=root,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            sources=sources,
        )

    assert not (root / "controls").exists()

    other = tmp_path / "other"
    other.mkdir(mode=0o700)
    with pytest.raises(
        ProductionSevenChannelControlsError,
        match="compatibility manifest digest disagrees",
    ):
        materialize_production_seven_channel_controls(
            coordination_root=other,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256="f" * 64,
            sources=_inputs(tmp_path / "nested")[2],
        )
    assert not (other / "controls").exists()


def test_rejects_changed_credential_classification(tmp_path: Path) -> None:
    compatibility, digest, sources = _inputs(tmp_path)
    root = tmp_path / "run"
    root.mkdir(mode=0o700)
    original = classification()
    sources.credential_classification.write_bytes(
        encode_credential_classification_manifest(
            replace(
                original,
                rules=(
                    replace(original.rules[0], environment_name="AMBIT_OTHER_TOKEN"),
                ),
            )
        )
    )

    with pytest.raises(
        ProductionSevenChannelControlsError,
        match="credential classification digest disagrees",
    ):
        materialize_production_seven_channel_controls(
            coordination_root=root,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            sources=sources,
        )

    assert not (root / "controls").exists()


def test_rejects_reuse_and_symlink_sources(tmp_path: Path) -> None:
    compatibility, digest, sources = _inputs(tmp_path)
    root = tmp_path / "run"
    root.mkdir(mode=0o700)
    materialize_production_seven_channel_controls(
        coordination_root=root,
        compatibility_manifest_path=compatibility,
        expected_compatibility_manifest_sha256=digest,
        sources=sources,
    )
    with pytest.raises(ProductionSevenChannelControlsError, match="already exists"):
        materialize_production_seven_channel_controls(
            coordination_root=root,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            sources=sources,
        )

    fresh = tmp_path / "fresh"
    fresh.mkdir(mode=0o700)
    channel, configuration, implementation = sources.channels[0]
    configuration.unlink()
    configuration.symlink_to(implementation)
    with pytest.raises(ProductionSevenChannelControlsError, match="unsafe"):
        materialize_production_seven_channel_controls(
            coordination_root=fresh,
            compatibility_manifest_path=compatibility,
            expected_compatibility_manifest_sha256=digest,
            sources=replace(
                sources,
                channels=((channel, configuration, implementation), *sources.channels[1:]),
            ),
        )
    assert not (fresh / "controls").exists()
