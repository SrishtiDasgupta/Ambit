from __future__ import annotations

import json
import hashlib
from pathlib import Path

import pytest

from src.ambit.apptainer_channel_capture_run import (
    materialize_apptainer_channel_capture,
)
from src.ambit.apptainer_channel_qualification_binding import (
    ApptainerChannelImplementationSources,
    ApptainerChannelQualificationBindingError,
    materialize_apptainer_channel_qualification_binding,
)
from src.ambit.apptainer_channel_bundle_adapter import (
    ApptainerChannelBundleAdapterError,
    load_qualified_apptainer_channel,
)
from src.ambit.apptainer_channel_bundle_adapter_cli import main as verify_main
from src.ambit.production_apptainer_capture_run import (
    PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01,
)
from src.ambit.apptainer_channel_qualification_binding_cli import main
from src.ambit.schemas.sensor_bundle import SensorChannel
from tests.ambit.test_apptainer_channel_capture_run import _sources


def _inputs(tmp_path: Path):
    invocation, projection = _sources(tmp_path)
    capture = tmp_path / "capture"
    materialize_apptainer_channel_capture(
        invocation_directory=invocation,
        process_projection_path=projection,
        destination=capture,
    )
    components = tmp_path / "components"
    components.mkdir()
    values = {}
    for role in (
        "capture-materializer",
        "observation-schema",
        "observation-codec",
        "projection-validator",
        "projection-codec",
        "outcome-codec",
    ):
        values[role] = components / role
        values[role].write_text(f"component:{role}\n")
    implementation = ApptainerChannelImplementationSources(
        capture_materializer=values["capture-materializer"],
        observation_schema=values["observation-schema"],
        observation_codec=values["observation-codec"],
        projection_validator=values["projection-validator"],
        projection_codec=values["projection-codec"],
        outcome_codec=values["outcome-codec"],
    )
    return capture, implementation


def test_materializes_and_loads_source_bound_apptainer_channel(tmp_path: Path) -> None:
    capture, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    result = materialize_apptainer_channel_qualification_binding(
        capture_root=capture,
        implementation=implementation,
        destination=destination,
    )

    assert result.binding.channel is SensorChannel.APPTAINER
    assert result.binding.qualified
    source = json.loads(result.source_evidence_path.read_bytes())
    assert source["qualification_run_id"] == result.binding.qualification_run_id
    assert source["capture_manifest_sha256"] == result.capture.manifest_sha256
    qualified = load_qualified_apptainer_channel(binding_root=destination)
    assert qualified.plan.channel is SensorChannel.APPTAINER
    assert (
        qualified.plan.evidence_artifact_ids
        == PRODUCTION_APPTAINER_EVIDENCE_ARTIFACT_IDS_V01
    )
    assert qualified.qualification_run_id == result.binding.qualification_run_id


def _reseal_package(destination: Path) -> None:
    payloads = {
        path.name: path.read_bytes()
        for path in destination.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        )
    )


def test_rejects_capture_substitution_and_binds_exact_implementation(
    tmp_path: Path,
) -> None:
    capture, implementation = _inputs(tmp_path)
    (capture / "provenance.json").write_text("{}\n")
    with pytest.raises(ApptainerChannelQualificationBindingError):
        materialize_apptainer_channel_qualification_binding(
            capture_root=capture,
            implementation=implementation,
            destination=tmp_path / "bad-capture",
        )

    second = tmp_path / "second"
    second.mkdir()
    capture, implementation = _inputs(second)
    implementation.capture_materializer.write_text("substituted\n")
    result = materialize_apptainer_channel_qualification_binding(
        capture_root=capture,
        implementation=implementation,
        destination=tmp_path / "binding",
    )
    implementation_manifest = json.loads(result.implementation_path.read_bytes())
    component = next(
        item
        for item in implementation_manifest["components"]
        if item["role"] == "capture-materializer"
    )
    assert component["sha256"] == hashlib.sha256(b"substituted\n").hexdigest()


def test_binding_package_rejects_manifest_consistent_semantic_tampering(
    tmp_path: Path,
) -> None:
    capture, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_apptainer_channel_qualification_binding(
        capture_root=capture,
        implementation=implementation,
        destination=destination,
    )
    source_path = destination / "apptainer-channel-qualification-source.json"
    source = json.loads(source_path.read_bytes())
    source["qualification_run_id"] = "different-run"
    source_path.write_text(
        json.dumps(source, sort_keys=True, separators=(",", ":")) + "\n"
    )
    _reseal_package(destination)
    with pytest.raises(ApptainerChannelBundleAdapterError):
        load_qualified_apptainer_channel(binding_root=destination)


def test_binding_package_rejects_non_hex_component_digest(tmp_path: Path) -> None:
    capture, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_apptainer_channel_qualification_binding(
        capture_root=capture,
        implementation=implementation,
        destination=destination,
    )
    implementation_path = destination / "apptainer-channel-implementation.json"
    manifest = json.loads(implementation_path.read_bytes())
    manifest["components"][0]["sha256"] = "z" * 64
    implementation_path.write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n"
    )
    _reseal_package(destination)

    with pytest.raises(ApptainerChannelBundleAdapterError):
        load_qualified_apptainer_channel(binding_root=destination)


def test_binding_rejects_source_symlink_and_destination_reuse(
    tmp_path: Path,
) -> None:
    capture, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_apptainer_channel_qualification_binding(
        capture_root=capture,
        implementation=implementation,
        destination=destination,
    )
    with pytest.raises(FileExistsError):
        materialize_apptainer_channel_qualification_binding(
            capture_root=capture,
            implementation=implementation,
            destination=destination,
        )

    second = tmp_path / "second"
    second.mkdir()
    capture, implementation = _inputs(second)
    target = implementation.capture_materializer
    target.unlink()
    target.symlink_to(implementation.observation_schema)
    with pytest.raises(ApptainerChannelQualificationBindingError):
        materialize_apptainer_channel_qualification_binding(
            capture_root=capture,
            implementation=implementation,
            destination=tmp_path / "symlink-binding",
        )


def test_binding_cli_materializes_package(tmp_path: Path) -> None:
    capture, implementation = _inputs(tmp_path)
    destination = tmp_path / "binding"
    argv = [str(capture), str(destination)]
    for option, path in (
        ("--capture-materializer", implementation.capture_materializer),
        ("--observation-schema", implementation.observation_schema),
        ("--observation-codec", implementation.observation_codec),
        ("--projection-validator", implementation.projection_validator),
        ("--projection-codec", implementation.projection_codec),
        ("--outcome-codec", implementation.outcome_codec),
    ):
        argv.extend((option, str(path)))
    assert main(argv) == 0
    assert load_qualified_apptainer_channel(
        binding_root=destination
    ).qualification_run_id
    assert verify_main([str(destination)]) == 0
