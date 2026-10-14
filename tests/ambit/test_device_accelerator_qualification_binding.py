from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.device_accelerator_bundle_adapter import (
    DeviceAcceleratorBundleAdapterError,
    load_qualified_device_accelerator_channel,
)
from src.ambit.device_accelerator_qualification import (
    DeviceAcceleratorQualificationProfile,
    materialize_device_accelerator_qualification,
)
from src.ambit.device_accelerator_qualification_binding import (
    DeviceAcceleratorImplementationSources,
    DeviceAcceleratorQualificationBindingError,
    DeviceAcceleratorValidatorSources,
    materialize_device_accelerator_qualification_binding,
)
from src.ambit.schemas.sensor_bundle import SensorApplicability, SensorChannel
from tests.ambit.test_device_accelerator_qualification import _capture


PACKAGE_ID = "device-accelerator-cpu-qualified-001"
PRESERVATION_KIND = "device-accelerator-qualification"


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _preserve(source: Path, destination: Path) -> Path:
    destination.mkdir()
    archive = destination / f"{source.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(source, arcname=source.name)
    source_manifest = source / "SHA256SUMS.root"
    provenance = _canonical(
        {
            "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "evidence_kind": PRESERVATION_KIND,
            "node_name": "white-lion-node3",
            "python_sha256": "a" * 64,
            "run_id": source.name,
            "schema_version": "ambit.production-evidence-preservation/v0.1",
            "source_manifest_sha256": hashlib.sha256(
                source_manifest.read_bytes()
            ).hexdigest(),
            "verifier_sha256": "b" * 64,
        }
    )
    (destination / "provenance.json").write_bytes(provenance)
    payloads = {
        archive.name: archive.read_bytes(),
        "provenance.json": provenance,
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  ./{name}\n"
            for name in sorted(payloads)
        ),
        encoding="ascii",
    )
    return destination


def _sources(tmp_path: Path) -> tuple[
    DeviceAcceleratorImplementationSources,
    DeviceAcceleratorValidatorSources,
]:
    paths: dict[str, Path] = {}
    for name in (
        "applicability",
        "capture",
        "linux",
        "outcome-codec",
        "snapshot-codec",
        "snapshot-schema",
        "qualification",
        "preservation",
    ):
        path = tmp_path / f"{name}.py"
        path.write_text(f"# {name}\n", encoding="utf-8")
        paths[name] = path
    return (
        DeviceAcceleratorImplementationSources(
            applicability_reconciler=paths["applicability"],
            capture_materializer=paths["capture"],
            linux_observer=paths["linux"],
            outcome_codec=paths["outcome-codec"],
            snapshot_codec=paths["snapshot-codec"],
            snapshot_schema=paths["snapshot-schema"],
        ),
        DeviceAcceleratorValidatorSources(
            qualification_verifier=paths["qualification"],
            preservation_verifier=paths["preservation"],
        ),
    )


def _package(tmp_path: Path) -> tuple[Path, Path]:
    qualification = materialize_device_accelerator_qualification(
        source_capture=_capture(tmp_path),
        destination=tmp_path / PACKAGE_ID,
        cell_id="cpu-not-applicable-r1",
        profile=DeviceAcceleratorQualificationProfile.CPU_NOT_APPLICABLE,
    ).directory
    return qualification, _preserve(qualification, tmp_path / "preservation")


def test_materializes_and_loads_source_bound_device_channel(tmp_path: Path) -> None:
    qualification, preservation = _package(tmp_path)
    implementation, validator = _sources(tmp_path)
    result = materialize_device_accelerator_qualification_binding(
        qualification_root=qualification,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=tmp_path / "binding",
    )
    loaded = load_qualified_device_accelerator_channel(binding_root=result.directory)

    assert result.binding.channel is SensorChannel.DEVICE_ACCELERATOR
    assert result.binding.qualified
    assert loaded.plan.channel is SensorChannel.DEVICE_ACCELERATOR
    assert loaded.plan.applicability is SensorApplicability.RESOURCE_CONDITIONAL
    assert loaded.qualification_profile == "cpu-not-applicable"
    assert loaded.qualification_run_id == "device-qualification-001"


def test_binding_rejects_preservation_for_different_source(tmp_path: Path) -> None:
    qualification, preservation = _package(tmp_path)
    implementation, validator = _sources(tmp_path)
    provenance = preservation / "provenance.json"
    payload = json.loads(provenance.read_bytes())
    payload["source_manifest_sha256"] = "0" * 64
    provenance.write_bytes(_canonical(payload))
    files = {
        path.name: path.read_bytes()
        for path in preservation.iterdir()
        if path.name != "SHA256SUMS"
    }
    (preservation / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(files[name]).hexdigest()}  ./{name}\n"
            for name in sorted(files)
        ),
        encoding="ascii",
    )

    with pytest.raises(DeviceAcceleratorQualificationBindingError):
        materialize_device_accelerator_qualification_binding(
            qualification_root=qualification,
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "binding",
        )


def test_adapter_rejects_manifest_consistent_source_substitution(
    tmp_path: Path,
) -> None:
    qualification, preservation = _package(tmp_path)
    implementation, validator = _sources(tmp_path)
    root = materialize_device_accelerator_qualification_binding(
        qualification_root=qualification,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=tmp_path / "binding",
    ).directory
    source = root / "device-channel-qualification-source.json"
    payload = json.loads(source.read_bytes())
    payload["profile"] = "gpu-allocated-visible"
    source.write_bytes(_canonical(payload))
    files = {
        path.name: path.read_bytes()
        for path in root.iterdir()
        if path.name != "SHA256SUMS"
    }
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n"
            for name in sorted(files)
        ),
        encoding="ascii",
    )

    with pytest.raises(DeviceAcceleratorBundleAdapterError):
        load_qualified_device_accelerator_channel(binding_root=root)
