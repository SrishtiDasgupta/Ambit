from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_channel_capture_run import (
    FilesystemChannelCaptureRunError,
    materialize_filesystem_channel_capture,
    verify_filesystem_channel_capture,
)
from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemSensorScopeMatch,
)
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.jsonl_filesystem_sensor_records import (
    encode_filesystem_sensor_record,
    read_filesystem_sensor_stream,
)
from tests.ambit.test_filesystem_sensor_abi import raw_record
from tests.ambit.test_filesystem_sensor_capture import terminal
from tests.ambit.test_filesystem_sensor_records import context


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _source(tmp_path: Path, *, loss: int = 0) -> Path:
    root = tmp_path / "native"
    root.mkdir(parents=True)
    source_context = replace(
        context(),
        scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
        target_cgroup_id=42,
        target_cgroup_path="/sys/fs/cgroup/ambit-production",
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
        started_boot_ns=1,
    )
    report = terminal(disposition="detected-incomplete" if loss else "clean")
    report["kernel_operations_observed"] = 1 + loss
    report["ring_reservation_failures"] = loss
    payloads = {
        "collector-terminal.json": _canonical(report),
        "collector.stderr": b"",
        "context.jsonl": encode_filesystem_sensor_record(source_context),
        "filesystem.raw": encode_filesystem_open_record(raw_record()),
        "runtime-provenance.json": _canonical(
            {
                "schema_version": "ambit.filesystem-channel-runtime-provenance/v0.1",
                "run_id": "filesystem-production-001",
                "scope": {
                    "match": "target_and_descendants",
                    "target_cgroup_id": 42,
                    "target_cgroup_path": "/sys/fs/cgroup/ambit-production",
                },
                "configuration": {
                    "ring_capacity_bytes": 262_144,
                    "drain_interval_microseconds": 1_000,
                },
                "inputs": [
                    {"role": "bpf-object", "path": "/build/filesystem.bpf.o", "sha256": "1" * 64},
                    {"role": "collector", "path": "/build/collector", "sha256": "2" * 64},
                ],
            }
        ),
    }
    for name, payload in payloads.items():
        (root / name).write_bytes(payload)
    (root / "manifest.json").write_bytes(
        _canonical(
            {
                "schema_version": "ambit.filesystem-channel-native-capture-manifest/v0.1",
                "run_id": "filesystem-production-001",
                "files": [
                    {
                        "name": name,
                        "sha256": hashlib.sha256(payload).hexdigest(),
                        "size_bytes": len(payload),
                    }
                    for name, payload in sorted(payloads.items())
                ],
            }
        )
    )
    return root


def test_clean_native_capture_becomes_common_channel_package(tmp_path: Path) -> None:
    destination = tmp_path / "package"

    result = materialize_filesystem_channel_capture(_source(tmp_path), destination)

    assert result.event_count == 1
    assert result.lost_record_count == 0
    assert result.disposition is SensorTerminalDisposition.COLLECTED
    stream = read_filesystem_sensor_stream(destination / "filesystem.jsonl")
    assert len(stream) == 4
    outcome = json.loads((destination / "filesystem-channel-outcome.json").read_bytes())
    assert outcome["outcome"]["channel"] == "filesystem"
    assert outcome["outcome"]["disposition"] == "collected"
    assert set(path.name for path in destination.iterdir()) == {
        "collector-terminal.json",
        "collector.stderr",
        "context.jsonl",
        "filesystem.raw",
        "runtime-provenance.json",
        "native-capture-manifest.json",
        "filesystem.jsonl",
        "filesystem-channel-outcome.json",
        "finalization-report.json",
        "manifest.json",
    }


def test_detected_loss_is_retained_as_failed_channel(tmp_path: Path) -> None:
    result = materialize_filesystem_channel_capture(
        _source(tmp_path, loss=1), tmp_path / "package"
    )

    assert result.disposition is SensorTerminalDisposition.FAILED
    assert result.lost_record_count == 1


def test_manifest_tamper_and_provenance_disagreement_fail_closed(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    (source / "filesystem.raw").write_bytes(b"tampered")
    with pytest.raises(FilesystemChannelCaptureRunError, match="disagrees"):
        materialize_filesystem_channel_capture(source, tmp_path / "package")

    source = _source(tmp_path / "second")
    provenance = json.loads((source / "runtime-provenance.json").read_bytes())
    provenance["scope"]["target_cgroup_id"] = 43
    payload = _canonical(provenance)
    (source / "runtime-provenance.json").write_bytes(payload)
    manifest = json.loads((source / "manifest.json").read_bytes())
    binding = next(
        item for item in manifest["files"] if item["name"] == "runtime-provenance.json"
    )
    binding["sha256"] = hashlib.sha256(payload).hexdigest()
    binding["size_bytes"] = len(payload)
    (source / "manifest.json").write_bytes(_canonical(manifest))
    with pytest.raises(FilesystemChannelCaptureRunError, match="provenance"):
        materialize_filesystem_channel_capture(source, tmp_path / "package-two")


def test_package_verifier_replays_derived_filesystem_stream(tmp_path: Path) -> None:
    package = tmp_path / "package"
    expected = materialize_filesystem_channel_capture(_source(tmp_path), package)

    assert verify_filesystem_channel_capture(package) == expected

    stream_path = package / "filesystem.jsonl"
    replacement = stream_path.read_bytes() + stream_path.read_bytes().splitlines(True)[1]
    stream_path.write_bytes(replacement)
    manifest_path = package / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    binding = next(
        item for item in manifest["files"] if item["name"] == stream_path.name
    )
    binding["sha256"] = hashlib.sha256(replacement).hexdigest()
    binding["size_bytes"] = len(replacement)
    manifest_path.chmod(0o600)
    manifest_path.write_bytes(_canonical(manifest))

    with pytest.raises(FilesystemChannelCaptureRunError, match="derived stream"):
        verify_filesystem_channel_capture(package)
