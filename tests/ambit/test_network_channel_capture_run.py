from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_channel_capture_run import (
    NetworkChannelCaptureRunError,
    materialize_network_channel_capture,
)
from src.ambit.schemas.network_sensor_records import NetworkSensorStatus
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.json_sensor_bundle import decode_sensor_channel_outcome
from src.ambit.storage.jsonl_network_sensor_records import (
    decode_network_sensor_stream,
    encode_network_sensor_record,
)
from tests.ambit.test_network_channel_capture import components
from tests.ambit.test_network_connect_qualification_capture import terminal
from tests.ambit.test_network_sensor_records import context


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def source_package(tmp_path: Path, run_id: str = "production-network-001") -> Path:
    root = tmp_path / "native"
    root.mkdir()
    source_context = replace(
        context(),
        sensor_name="ambit-network-channel",
        sensor_version="1.0",
        target_cgroup_id=42,
        started_boot_ns=1,
    )
    payloads = {
        "context.jsonl": encode_network_sensor_record(source_context),
        "runtime-provenance.json": canonical(
            {
                "schema_version": "ambit.network-channel-runtime-provenance/v0.1",
                "run_id": run_id,
            }
        ),
    }
    for component in components():
        payloads[f"{component.role.value}.raw"] = component.raw_payload
        payloads[f"{component.role.value}.stderr"] = b""
        payloads[f"{component.role.value}.terminal.json"] = component.terminal_payload
    for name, payload in payloads.items():
        (root / name).write_bytes(payload)
    manifest = {
        "schema_version": "ambit.network-channel-native-capture-manifest/v0.1",
        "run_id": run_id,
        "files": [
            {
                "name": name,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
            for name, payload in sorted(payloads.items())
        ],
    }
    (root / "manifest.json").write_bytes(canonical(manifest))
    return root


def test_source_bound_network_channel_package_is_deterministic(tmp_path: Path) -> None:
    source = source_package(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    result = materialize_network_channel_capture(source, first)
    materialize_network_channel_capture(source, second)

    assert result.run_id == "production-network-001"
    assert result.event_count == 3
    assert result.disposition is SensorTerminalDisposition.COLLECTED
    expected = {
        "context.jsonl",
        "dns.raw",
        "dns.stderr",
        "dns.terminal.json",
        "runtime-provenance.json",
        "socket-connect-shutdown.raw",
        "socket-connect-shutdown.stderr",
        "socket-connect-shutdown.terminal.json",
        "socket-lifecycle-transfer.raw",
        "socket-lifecycle-transfer.stderr",
        "socket-lifecycle-transfer.terminal.json",
        "native-capture-manifest.json",
        "network.jsonl",
        "network-channel-outcome.json",
        "finalization-report.json",
        "manifest.json",
    }
    assert {item.name for item in first.iterdir()} == expected
    for name in expected:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    stream = decode_network_sensor_stream((first / "network.jsonl").read_bytes())
    assert stream[-1].status is NetworkSensorStatus.STOPPED
    outcome = decode_sensor_channel_outcome(
        (first / "network-channel-outcome.json").read_bytes()
    )
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert outcome.observed_records == 3
    assert outcome.lost_records == 0


def test_source_digest_tampering_is_rejected(tmp_path: Path) -> None:
    source = source_package(tmp_path)
    with (source / "dns.raw").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(NetworkChannelCaptureRunError, match="disagrees"):
        materialize_network_channel_capture(source, tmp_path / "output")


def test_failed_component_publishes_failed_channel_outcome(tmp_path: Path) -> None:
    source = source_package(tmp_path)
    terminal_path = source / "socket-connect-shutdown.terminal.json"
    terminal_payload = terminal(
        disposition="detected-incomplete",
        pending_misses=1,
    )
    terminal_path.write_bytes(terminal_payload)
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["files"]:
        if item["name"] == terminal_path.name:
            item["sha256"] = hashlib.sha256(terminal_payload).hexdigest()
            item["size_bytes"] = len(terminal_payload)
    manifest_path.write_bytes(canonical(manifest))

    result = materialize_network_channel_capture(source, tmp_path / "output")
    outcome = decode_sensor_channel_outcome(
        (result.output_directory / "network-channel-outcome.json").read_bytes()
    )

    assert result.disposition is SensorTerminalDisposition.FAILED
    assert outcome.disposition is SensorTerminalDisposition.FAILED
    assert outcome.reason_code == "component-incomplete:socket-connect-shutdown"


def test_source_symlink_is_rejected(tmp_path: Path) -> None:
    source = source_package(tmp_path)
    target = source / "dns.raw"
    payload = target.read_bytes()
    target.unlink()
    external = tmp_path / "outside.raw"
    external.write_bytes(payload)
    target.symlink_to(external)

    with pytest.raises(NetworkChannelCaptureRunError, match="cannot read"):
        materialize_network_channel_capture(source, tmp_path / "output")
