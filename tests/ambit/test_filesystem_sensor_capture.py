from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_sensor_abi import encode_filesystem_open_record
from src.ambit.filesystem_sensor_capture import (
    FilesystemCaptureFinalizationError,
    build_filesystem_sensor_stream,
    build_filesystem_sensor_stream_from_bytes,
    finalize_filesystem_sensor_capture,
)
from src.ambit.schemas.filesystem_sensor_records import FilesystemSensorStatus
from src.ambit.storage.jsonl_filesystem_sensor_records import read_filesystem_sensor_stream
from tests.ambit.test_filesystem_sensor_abi import raw_record
from tests.ambit.test_filesystem_sensor_records import context


def terminal(*, count: int = 1, disposition: str = "clean") -> dict[str, object]:
    return {
        "abi_records_rejected": 0,
        "disposition": disposition,
        "events_written": count,
        "kernel_operations_observed": count,
        "objects_enriched": count,
        "pending_misses": 0,
        "pending_update_failures": 0,
        "ring_events_submitted": count,
        "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.filesystem-collector-terminal/v0.1",
        "syscall_entries_observed": count,
        "syscall_exits_observed": count,
        "userspace_events_received": count,
        "userspace_write_failures": 0,
    }


def evidence(tmp_path: Path) -> tuple[Path, Path]:
    raw = tmp_path / "filesystem.raw"
    report = tmp_path / "terminal.json"
    raw.write_bytes(encode_filesystem_open_record(raw_record()))
    report.write_text(json.dumps(terminal(), sort_keys=True, separators=(",", ":")) + "\n")
    return raw, report


def capture_context():
    return replace(context(), started_boot_ns=1)


def test_clean_raw_capture_becomes_canonical_immutable_stream(tmp_path: Path) -> None:
    raw, report = evidence(tmp_path)
    destination = tmp_path / "filesystem.jsonl"

    records = finalize_filesystem_sensor_capture(raw, report, capture_context(), destination)

    assert records[-1].status is FilesystemSensorStatus.STOPPED
    assert records[-1].events_written == 1
    assert read_filesystem_sensor_stream(destination) == records


def test_already_bound_capture_bytes_can_be_finalized_without_rereading(
    tmp_path: Path,
) -> None:
    raw, report = evidence(tmp_path)

    records = build_filesystem_sensor_stream_from_bytes(
        raw.read_bytes(), report.read_bytes(), capture_context()
    )

    assert records[-1].status is FilesystemSensorStatus.STOPPED
    assert records[-1].events_written == 1


def test_partial_or_count_mismatched_raw_capture_is_rejected(tmp_path: Path) -> None:
    raw, report = evidence(tmp_path)
    raw.write_bytes(raw.read_bytes() + b"x")
    with pytest.raises(FilesystemCaptureFinalizationError, match="partial"):
        build_filesystem_sensor_stream(raw, report, capture_context())

    raw.write_bytes(encode_filesystem_open_record(raw_record()))
    report.write_text(json.dumps(terminal(count=2)))
    with pytest.raises(FilesystemCaptureFinalizationError, match="count"):
        build_filesystem_sensor_stream(raw, report, capture_context())
