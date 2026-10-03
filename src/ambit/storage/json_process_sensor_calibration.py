"""Canonical JSON persistence for process-sensor calibration records."""

from __future__ import annotations

import json
import hashlib
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar

from src.ambit.schemas.process_sensor_calibration import (
    PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01,
    PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01,
    PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01,
    CalibrationFailure,
    CalibrationProvenance,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    ProcessSensorCalibrationValidationError,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch


class ProcessSensorCalibrationAlreadyExistsError(FileExistsError):
    """Raised when immutable calibration JSON would be overwritten."""


class ProcessSensorCalibrationDecodeError(ValueError):
    """Raised when JSON is not an exact supported calibration record."""


T = TypeVar("T")


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ProcessSensorCalibrationDecodeError(
            f"{field_name} must be a canonical UTC timestamp"
        )
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ProcessSensorCalibrationDecodeError(
            f"invalid {field_name}: {value!r}"
        ) from exc
    if _timestamp(parsed) != value:
        raise ProcessSensorCalibrationDecodeError(
            f"{field_name} is not canonically encoded"
        )
    return parsed


def _mapping(value: Any, context: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ProcessSensorCalibrationDecodeError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ProcessSensorCalibrationDecodeError(f"{context} must be an array")
    return value


def _exact_fields(
    data: Mapping[str, Any], expected: set[str], context: str
) -> None:
    actual = set(data)
    missing = expected - actual
    unexpected = actual - expected
    if missing:
        raise ProcessSensorCalibrationDecodeError(
            f"{context} missing fields: {', '.join(sorted(missing))}"
        )
    if unexpected:
        raise ProcessSensorCalibrationDecodeError(
            f"{context} has unexpected fields: {', '.join(sorted(unexpected))}"
        )


def _write_new(path: Path, data: Mapping[str, Any]) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = _canonical_bytes(data)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise ProcessSensorCalibrationAlreadyExistsError(str(destination)) from exc
    finally:
        temporary.unlink(missing_ok=True)


def _canonical_bytes(data: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(
            data,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _read(path: Path, decoder: Callable[[Mapping[str, Any]], T]) -> T:
    try:
        decoded = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ProcessSensorCalibrationDecodeError(f"invalid JSON in {path}") from exc
    data = _mapping(decoded, "calibration document root")
    try:
        return decoder(data)
    except ProcessSensorCalibrationDecodeError:
        raise
    except (
        KeyError,
        TypeError,
        ValueError,
        ProcessSensorCalibrationValidationError,
    ) as exc:
        raise ProcessSensorCalibrationDecodeError(
            f"calibration document violates its schema: {exc}"
        ) from exc


def _counts_to_data(value: ProcessEventCounts) -> dict[str, int]:
    return {
        "fork": value.fork,
        "exec": value.exec,
        "exit": value.exit,
        "total": value.total,
    }


def _counts_from_data(value: Any, context: str) -> ProcessEventCounts:
    data = _mapping(value, context)
    _exact_fields(data, {"fork", "exec", "exit", "total"}, context)
    counts = ProcessEventCounts(
        fork=data["fork"], exec=data["exec"], exit=data["exit"]
    )
    if data["total"] != counts.total:
        raise ProcessSensorCalibrationDecodeError(
            f"{context} total does not equal its kind counts"
        )
    return counts


def _workload_to_data(value: ProcessStressWorkload) -> dict[str, Any]:
    return {
        "profile": value.profile.value,
        "operation_count": value.operation_count,
        "burst_size": value.burst_size,
        "worker_count": value.worker_count,
        "execs_per_worker": value.execs_per_worker,
    }


def _workload_from_data(value: Any) -> ProcessStressWorkload:
    data = _mapping(value, "workload")
    _exact_fields(
        data,
        {
            "profile",
            "operation_count",
            "burst_size",
            "worker_count",
            "execs_per_worker",
        },
        "workload",
    )
    return ProcessStressWorkload(
        profile=StressWorkloadProfile(data["profile"]),
        operation_count=data["operation_count"],
        burst_size=data["burst_size"],
        worker_count=data["worker_count"],
        execs_per_worker=data["execs_per_worker"],
    )


_CELL_FIELDS = {
    "schema_version",
    "cell_id",
    "stage",
    "workload",
    "scope_match",
    "ring_capacity_bytes",
    "drain_interval_microseconds",
    "workload_cpu",
    "collector_cpu",
    "timeout_seconds",
    "expected_events",
}


def _cell_to_data(value: ProcessSensorCalibrationCell) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "cell_id": value.cell_id,
        "stage": value.stage.value,
        "workload": _workload_to_data(value.workload),
        "scope_match": value.scope_match.value,
        "ring_capacity_bytes": value.ring_capacity_bytes,
        "drain_interval_microseconds": value.drain_interval_microseconds,
        "workload_cpu": value.workload_cpu,
        "collector_cpu": value.collector_cpu,
        "timeout_seconds": value.timeout_seconds,
        "expected_events": _counts_to_data(value.expected_events),
    }


def _cell_from_data(data: Mapping[str, Any]) -> ProcessSensorCalibrationCell:
    if data.get("schema_version") != PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01:
        raise ProcessSensorCalibrationDecodeError(
            f"unsupported schema_version: {data.get('schema_version')!r}"
        )
    _exact_fields(data, _CELL_FIELDS, "calibration cell")
    return ProcessSensorCalibrationCell(
        schema_version=data["schema_version"],
        cell_id=data["cell_id"],
        stage=CalibrationStage(data["stage"]),
        workload=_workload_from_data(data["workload"]),
        scope_match=ProcessSensorScopeMatch(data["scope_match"]),
        ring_capacity_bytes=data["ring_capacity_bytes"],
        drain_interval_microseconds=data["drain_interval_microseconds"],
        workload_cpu=data["workload_cpu"],
        collector_cpu=data["collector_cpu"],
        timeout_seconds=data["timeout_seconds"],
        expected_events=_counts_from_data(data["expected_events"], "expected_events"),
    )


def calibration_cell_to_data(value: ProcessSensorCalibrationCell) -> dict[str, Any]:
    """Return the exact JSON object used for a nested calibration cell."""

    if not isinstance(value, ProcessSensorCalibrationCell):
        raise TypeError("value must be a ProcessSensorCalibrationCell")
    return _cell_to_data(value)


def calibration_cell_from_data(value: Any) -> ProcessSensorCalibrationCell:
    """Decode one exact calibration-cell object embedded in another record."""

    return _cell_from_data(_mapping(value, "calibration cell"))


def _peaks_to_data(value: PeakEventCounts) -> dict[str, int]:
    return {
        "one_millisecond": value.one_millisecond,
        "ten_milliseconds": value.ten_milliseconds,
        "one_hundred_milliseconds": value.one_hundred_milliseconds,
    }


def _peaks_from_data(value: Any) -> PeakEventCounts:
    data = _mapping(value, "peak_event_counts")
    _exact_fields(
        data,
        {"one_millisecond", "ten_milliseconds", "one_hundred_milliseconds"},
        "peak_event_counts",
    )
    return PeakEventCounts(
        one_millisecond=data["one_millisecond"],
        ten_milliseconds=data["ten_milliseconds"],
        one_hundred_milliseconds=data["one_hundred_milliseconds"],
    )


_RESULT_FIELDS = {
    "schema_version",
    "run_id",
    "calibration_cell_sha256",
    "workload_completed",
    "trace_disposition",
    "observed_events",
    "event_span_nanoseconds",
    "peak_event_counts",
    "failures",
}


def _result_to_data(value: ProcessSensorCalibrationResult) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "calibration_cell_sha256": value.calibration_cell_sha256,
        "workload_completed": value.workload_completed,
        "trace_disposition": value.trace_disposition.value,
        "observed_events": (
            _counts_to_data(value.observed_events)
            if value.observed_events is not None
            else None
        ),
        "event_span_nanoseconds": value.event_span_nanoseconds,
        "peak_event_counts": (
            _peaks_to_data(value.peak_event_counts)
            if value.peak_event_counts is not None
            else None
        ),
        "failures": [item.value for item in value.failures],
    }


def _result_from_data(data: Mapping[str, Any]) -> ProcessSensorCalibrationResult:
    if data.get("schema_version") != PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01:
        raise ProcessSensorCalibrationDecodeError(
            f"unsupported schema_version: {data.get('schema_version')!r}"
        )
    _exact_fields(data, _RESULT_FIELDS, "calibration result")
    observed = data["observed_events"]
    peaks = data["peak_event_counts"]
    return ProcessSensorCalibrationResult(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        calibration_cell_sha256=data["calibration_cell_sha256"],
        workload_completed=data["workload_completed"],
        trace_disposition=CalibrationTraceDisposition(data["trace_disposition"]),
        observed_events=(
            _counts_from_data(observed, "observed_events")
            if observed is not None
            else None
        ),
        event_span_nanoseconds=data["event_span_nanoseconds"],
        peak_event_counts=_peaks_from_data(peaks) if peaks is not None else None,
        failures=tuple(
            CalibrationFailure(item)
            for item in _list(data["failures"], "failures")
        ),
    )


_PROVENANCE_FIELDS = {
    "schema_version",
    "run_id",
    "captured_at_utc",
    "cluster_name",
    "node_name",
    "boot_id",
    "kernel_release",
    "kernel_btf_sha256",
    "collector_sha256",
    "bpf_object_sha256",
    "workload_sha256",
    "target_cgroup_path",
    "target_cgroup_id",
    "workload_cgroup_path",
    "workload_cgroup_id",
    "requested_workload_cpu",
    "requested_collector_cpu",
    "actual_workload_affinity",
    "actual_collector_affinity",
}


def _provenance_to_data(value: CalibrationProvenance) -> dict[str, Any]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "captured_at_utc": _timestamp(value.captured_at_utc),
        "cluster_name": value.cluster_name,
        "node_name": value.node_name,
        "boot_id": value.boot_id,
        "kernel_release": value.kernel_release,
        "kernel_btf_sha256": value.kernel_btf_sha256,
        "collector_sha256": value.collector_sha256,
        "bpf_object_sha256": value.bpf_object_sha256,
        "workload_sha256": value.workload_sha256,
        "target_cgroup_path": value.target_cgroup_path,
        "target_cgroup_id": value.target_cgroup_id,
        "workload_cgroup_path": value.workload_cgroup_path,
        "workload_cgroup_id": value.workload_cgroup_id,
        "requested_workload_cpu": value.requested_workload_cpu,
        "requested_collector_cpu": value.requested_collector_cpu,
        "actual_workload_affinity": list(value.actual_workload_affinity),
        "actual_collector_affinity": list(value.actual_collector_affinity),
    }


def _provenance_from_data(data: Mapping[str, Any]) -> CalibrationProvenance:
    if data.get("schema_version") != PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01:
        raise ProcessSensorCalibrationDecodeError(
            f"unsupported schema_version: {data.get('schema_version')!r}"
        )
    _exact_fields(data, _PROVENANCE_FIELDS, "calibration provenance")
    return CalibrationProvenance(
        schema_version=data["schema_version"],
        run_id=data["run_id"],
        captured_at_utc=_parse_timestamp(data["captured_at_utc"], "captured_at_utc"),
        cluster_name=data["cluster_name"],
        node_name=data["node_name"],
        boot_id=data["boot_id"],
        kernel_release=data["kernel_release"],
        kernel_btf_sha256=data["kernel_btf_sha256"],
        collector_sha256=data["collector_sha256"],
        bpf_object_sha256=data["bpf_object_sha256"],
        workload_sha256=data["workload_sha256"],
        target_cgroup_path=data["target_cgroup_path"],
        target_cgroup_id=data["target_cgroup_id"],
        workload_cgroup_path=data["workload_cgroup_path"],
        workload_cgroup_id=data["workload_cgroup_id"],
        requested_workload_cpu=data["requested_workload_cpu"],
        requested_collector_cpu=data["requested_collector_cpu"],
        actual_workload_affinity=tuple(
            _list(data["actual_workload_affinity"], "actual_workload_affinity")
        ),
        actual_collector_affinity=tuple(
            _list(data["actual_collector_affinity"], "actual_collector_affinity")
        ),
    )


def write_calibration_cell(path: Path, value: ProcessSensorCalibrationCell) -> None:
    _write_new(path, _cell_to_data(value))


def calibration_cell_sha256(value: ProcessSensorCalibrationCell) -> str:
    """Digest the exact canonical bytes written for a calibration cell."""

    if not isinstance(value, ProcessSensorCalibrationCell):
        raise TypeError("value must be a ProcessSensorCalibrationCell")
    return hashlib.sha256(_canonical_bytes(_cell_to_data(value))).hexdigest()


def read_calibration_cell(path: Path) -> ProcessSensorCalibrationCell:
    return _read(path, _cell_from_data)


def write_calibration_result(path: Path, value: ProcessSensorCalibrationResult) -> None:
    _write_new(path, _result_to_data(value))


def read_calibration_result(path: Path) -> ProcessSensorCalibrationResult:
    return _read(path, _result_from_data)


def write_calibration_provenance(path: Path, value: CalibrationProvenance) -> None:
    _write_new(path, _provenance_to_data(value))


def read_calibration_provenance(path: Path) -> CalibrationProvenance:
    return _read(path, _provenance_from_data)
