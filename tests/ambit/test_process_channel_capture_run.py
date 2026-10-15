from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.process_channel_capture_run import (
    ProcessChannelCaptureRunError,
    materialize_process_channel_capture,
    verify_process_channel_capture,
)
from src.ambit.process_channel_capture_cli import main as capture_main
from src.ambit.schemas.process_sensor_records import ProcessSensorStatus
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.json_sensor_bundle import decode_sensor_channel_outcome
from src.ambit.storage.jsonl_process_sensor_records import (
    decode_process_sensor_stream,
    encode_process_sensor_record,
)
from tests.ambit.test_jsonl_process_sensor_records import (
    context,
    fork,
    started,
    stopped,
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _source_package(tmp_path: Path, run_id: str = "production-process-001") -> Path:
    root = tmp_path / "native"
    root.mkdir()
    terminal = replace(
        stopped(),
        boot_ns=103,
        kernel_events_observed=1,
        ring_events_submitted=1,
        ring_reservation_failures=0,
        userspace_events_received=1,
        events_written=1,
    )
    stream = b"".join(
        encode_process_sensor_record(item)
        for item in (context(), started(), fork(), terminal)
    )
    payloads = {
        "collector.stderr": b"",
        "process.jsonl": stream,
        "runtime-provenance.json": _canonical(
            {
                "schema_version": "ambit.process-channel-runtime-provenance/v0.1",
                "run_id": run_id,
                "scope": {
                    "match": "target_and_descendants",
                    "target_cgroup_id": context().target_cgroup_id,
                    "target_cgroup_path": context().target_cgroup_path,
                },
                "configuration": {
                    "ring_capacity_bytes": context().ring_buffer_capacity_bytes,
                    "drain_interval_microseconds": (
                        context().drain_interval_microseconds
                    ),
                },
                "inputs": [
                    {
                        "role": "bpf-object",
                        "path": "/opt/ambit/process_lifecycle_v01.bpf.o",
                        "sha256": "b" * 64,
                    },
                    {
                        "role": "collector",
                        "path": "/opt/ambit/ambit-process-collector-v01",
                        "sha256": "a" * 64,
                    },
                ],
            }
        ),
    }
    for name, payload in payloads.items():
        (root / name).write_bytes(payload)
    (root / "manifest.json").write_bytes(
        _canonical(
            {
                "schema_version": (
                    "ambit.process-channel-native-capture-manifest/v0.1"
                ),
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
        )
    )
    return root


def test_source_bound_process_channel_package_is_deterministic(tmp_path: Path) -> None:
    source = _source_package(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    result = materialize_process_channel_capture(source, first)
    materialize_process_channel_capture(source, second)

    assert result.run_id == "production-process-001"
    assert result.event_count == 1
    assert result.disposition is SensorTerminalDisposition.COLLECTED
    expected = {
        "collector.stderr",
        "process.jsonl",
        "runtime-provenance.json",
        "native-capture-manifest.json",
        "process-channel-outcome.json",
        "finalization-report.json",
        "manifest.json",
    }
    assert {item.name for item in first.iterdir()} == expected
    for name in expected:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    stream = decode_process_sensor_stream((first / "process.jsonl").read_bytes())
    assert stream[-1].status is ProcessSensorStatus.STOPPED
    outcome = decode_sensor_channel_outcome(
        (first / "process-channel-outcome.json").read_bytes()
    )
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert outcome.observed_records == 1
    assert outcome.lost_records == 0


def test_source_digest_tampering_is_rejected(tmp_path: Path) -> None:
    source = _source_package(tmp_path)
    with (source / "process.jsonl").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(ProcessChannelCaptureRunError, match="disagrees"):
        materialize_process_channel_capture(source, tmp_path / "output")


def test_detected_loss_publishes_failed_channel_outcome(tmp_path: Path) -> None:
    source = _source_package(tmp_path)
    stream_path = source / "process.jsonl"
    terminal = replace(
        stopped(),
        boot_ns=103,
        kernel_events_observed=2,
        ring_events_submitted=1,
        ring_reservation_failures=1,
        userspace_events_received=1,
        events_written=1,
    )
    payload = b"".join(
        encode_process_sensor_record(item)
        for item in (context(), started(), fork(), terminal)
    )
    stream_path.write_bytes(payload)
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    for item in manifest["files"]:
        if item["name"] == "process.jsonl":
            item["sha256"] = hashlib.sha256(payload).hexdigest()
            item["size_bytes"] = len(payload)
    manifest_path.write_bytes(_canonical(manifest))

    result = materialize_process_channel_capture(source, tmp_path / "output")
    outcome = decode_sensor_channel_outcome(
        (result.output_directory / "process-channel-outcome.json").read_bytes()
    )

    assert result.disposition is SensorTerminalDisposition.FAILED
    assert outcome.disposition is SensorTerminalDisposition.FAILED
    assert outcome.observed_records == 1
    assert outcome.lost_records == 1
    assert outcome.reason_code == "process-loss-detected"


def test_source_symlink_is_rejected(tmp_path: Path) -> None:
    source = _source_package(tmp_path)
    target = source / "collector.stderr"
    target.unlink()
    external = tmp_path / "outside.stderr"
    external.write_bytes(b"")
    target.symlink_to(external)

    with pytest.raises(ProcessChannelCaptureRunError, match="cannot read"):
        materialize_process_channel_capture(source, tmp_path / "output")


def test_package_verifier_replays_derived_process_outcome(tmp_path: Path) -> None:
    package = tmp_path / "package"
    expected = materialize_process_channel_capture(_source_package(tmp_path), package)

    verified = verify_process_channel_capture(package)
    assert verified == expected

    outcome_path = package / "process-channel-outcome.json"
    outcome = json.loads(outcome_path.read_bytes())
    outcome["outcome"]["observed_records"] = 0
    replacement = _canonical(outcome)
    outcome_path.write_bytes(replacement)
    manifest_path = package / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    binding = next(
        item for item in manifest["files"] if item["name"] == outcome_path.name
    )
    binding["sha256"] = hashlib.sha256(replacement).hexdigest()
    binding["size_bytes"] = len(replacement)
    manifest_path.chmod(0o600)
    manifest_path.write_bytes(_canonical(manifest))

    with pytest.raises(ProcessChannelCaptureRunError, match="derived outcome"):
        verify_process_channel_capture(package)


def test_capture_cli_reports_terminal_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = _source_package(tmp_path)
    output = tmp_path / "output"

    assert capture_main([str(source), str(output)]) == 0

    stdout = capsys.readouterr().out
    assert f"output={output}\n" in stdout
    assert "events=1\n" in stdout
    assert "lost_records=0\n" in stdout
    assert "disposition=collected\n" in stdout
