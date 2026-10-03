from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import src.ambit.storage as storage
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationProvenance,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.storage.json_process_sensor_calibration import (
    ProcessSensorCalibrationAlreadyExistsError,
    ProcessSensorCalibrationDecodeError,
    calibration_cell_sha256,
    read_calibration_cell,
    read_calibration_provenance,
    read_calibration_result,
    write_calibration_cell,
    write_calibration_provenance,
    write_calibration_result,
)


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64


def cell() -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.BURST,
        operation_count=5,
        burst_size=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id="screening-burst-64k-1ms",
        stage=CalibrationStage.SCREENING,
        workload=workload,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_capacity_bytes=1 << 16,
        drain_interval_microseconds=1_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=60,
        expected_events=workload.expected_events,
    )


def result() -> ProcessSensorCalibrationResult:
    return ProcessSensorCalibrationResult(
        run_id="run-001",
        calibration_cell_sha256=SHA_A,
        workload_completed=True,
        trace_disposition=CalibrationTraceDisposition.CLEAN,
        observed_events=ProcessEventCounts(5, 5, 6),
        event_span_nanoseconds=8_000_000,
        peak_event_counts=PeakEventCounts(6, 16, 16),
        failures=(),
    )


def provenance() -> CalibrationProvenance:
    return CalibrationProvenance(
        run_id="run-001",
        captured_at_utc=datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc),
        cluster_name="white-lion",
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        kernel_release="5.15.0-194-generic",
        kernel_btf_sha256=SHA_A,
        collector_sha256=SHA_B,
        bpf_object_sha256=SHA_C,
        workload_sha256=SHA_D,
        target_cgroup_path="/system.slice/ambit-calibration.scope",
        target_cgroup_id=12345,
        workload_cgroup_path="/system.slice/ambit-calibration.scope",
        workload_cgroup_id=12345,
        requested_workload_cpu=0,
        requested_collector_cpu=1,
        actual_workload_affinity=(0,),
        actual_collector_affinity=(1,),
    )


@pytest.mark.parametrize(
    ("filename", "value", "writer", "reader"),
    [
        ("cell.json", cell(), write_calibration_cell, read_calibration_cell),
        ("result.json", result(), write_calibration_result, read_calibration_result),
        (
            "provenance.json",
            provenance(),
            write_calibration_provenance,
            read_calibration_provenance,
        ),
    ],
)
def test_records_round_trip_with_canonical_deterministic_bytes(
    tmp_path: Path,
    filename: str,
    value: object,
    writer: object,
    reader: object,
) -> None:
    first = tmp_path / filename
    second = tmp_path / f"second-{filename}"

    writer(first, value)  # type: ignore[operator]
    writer(second, value)  # type: ignore[operator]

    assert reader(first) == value  # type: ignore[operator]
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes().endswith(b"\n")
    assert b'": ' not in first.read_bytes()


def test_cell_json_has_explicit_expected_total_and_null_profile_fields(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cell.json"
    write_calibration_cell(path, cell())

    decoded = json.loads(path.read_text(encoding="utf-8"))
    assert decoded["expected_events"] == {
        "exec": 5,
        "exit": 6,
        "fork": 5,
        "total": 16,
    }
    assert decoded["workload"]["worker_count"] is None
    assert decoded["workload"]["execs_per_worker"] is None
    assert calibration_cell_sha256(cell()) == hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def test_provenance_timestamp_and_affinities_have_canonical_encoding(
    tmp_path: Path,
) -> None:
    path = tmp_path / "provenance.json"
    write_calibration_provenance(path, provenance())

    decoded = json.loads(path.read_text(encoding="utf-8"))
    assert decoded["captured_at_utc"] == "2026-10-02T12:00:00Z"
    assert decoded["actual_workload_affinity"] == [0]
    assert decoded["actual_collector_affinity"] == [1]


def test_writer_never_overwrites_and_requires_existing_parent(tmp_path: Path) -> None:
    existing = tmp_path / "cell.json"
    existing.write_text("original", encoding="utf-8")
    with pytest.raises(ProcessSensorCalibrationAlreadyExistsError):
        write_calibration_cell(existing, cell())
    assert existing.read_text(encoding="utf-8") == "original"

    missing_parent = tmp_path / "missing" / "cell.json"
    with pytest.raises(FileNotFoundError):
        write_calibration_cell(missing_parent, cell())


@pytest.mark.parametrize(
    ("writer", "value"),
    [
        (write_calibration_cell, cell()),
        (write_calibration_result, result()),
        (write_calibration_provenance, provenance()),
    ],
)
def test_reader_rejects_unknown_fields(
    tmp_path: Path,
    writer: object,
    value: object,
) -> None:
    path = tmp_path / "record.json"
    writer(path, value)  # type: ignore[operator]
    decoded = json.loads(path.read_text(encoding="utf-8"))
    decoded["unexpected"] = True
    path.write_text(json.dumps(decoded), encoding="utf-8")

    readers = {
        ProcessSensorCalibrationCell: read_calibration_cell,
        ProcessSensorCalibrationResult: read_calibration_result,
        CalibrationProvenance: read_calibration_provenance,
    }
    with pytest.raises(ProcessSensorCalibrationDecodeError, match="unexpected fields"):
        readers[type(value)](path)


def test_reader_rejects_derived_total_that_disagrees_with_kind_counts(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cell.json"
    write_calibration_cell(path, cell())
    decoded = json.loads(path.read_text(encoding="utf-8"))
    decoded["expected_events"]["total"] = 15
    path.write_text(json.dumps(decoded), encoding="utf-8")

    with pytest.raises(ProcessSensorCalibrationDecodeError, match="total"):
        read_calibration_cell(path)


def test_wrong_document_kind_and_malformed_json_are_rejected(tmp_path: Path) -> None:
    wrong = tmp_path / "wrong.json"
    write_calibration_result(wrong, result())
    with pytest.raises(ProcessSensorCalibrationDecodeError, match="schema_version"):
        read_calibration_cell(wrong)

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ProcessSensorCalibrationDecodeError, match="invalid JSON"):
        read_calibration_cell(malformed)


def test_storage_functions_are_public() -> None:
    expected = {
        "ProcessSensorCalibrationAlreadyExistsError",
        "ProcessSensorCalibrationDecodeError",
        "calibration_cell_sha256",
        "read_calibration_cell",
        "read_calibration_provenance",
        "read_calibration_result",
        "write_calibration_cell",
        "write_calibration_provenance",
        "write_calibration_result",
    }

    assert expected <= set(storage.__all__)
    for name in expected:
        assert getattr(storage, name) is not None
