"""Canonical JSON codecs for normalized Slurm observations and reports."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Mapping, TypeVar

from ..schemas.slurm_normalization_report import (
    SLURM_NORMALIZATION_REPORT_SCHEMA_V01,
    SlurmNormalizationDisposition,
    SlurmNormalizationReport,
    SlurmNormalizationReportValidationError,
)
from ..schemas.slurm_normalized_snapshot import (
    SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01,
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
    SlurmNormalizedSnapshotValidationError,
    SlurmReportedProcessLocator,
    SlurmSourceMessage,
    SlurmStepKind,
    SlurmStepObservation,
)
from ..schemas.slurm_snapshot import SlurmSnapshotKind


class SlurmNormalizationDecodeError(ValueError):
    """Raised when a normalization artifact violates its exact schema."""


T = TypeVar("T")


def _timestamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise SlurmNormalizationDecodeError(f"{field} must be canonical UTC text")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise SlurmNormalizationDecodeError(f"{field} is invalid") from exc
    if _timestamp(parsed) != value:
        raise SlurmNormalizationDecodeError(f"{field} is not canonical")
    return parsed


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise SlurmNormalizationDecodeError(
            f"{name} contains missing or unknown fields"
        )
    return value


def _write(path: Path, value: Mapping[str, Any]) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor = os.open(
        destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def _read(path: Path, decoder: Callable[[object], T]) -> T:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SlurmNormalizationDecodeError(f"invalid JSON in {path}") from exc
    return decoder(value)


def _locator_data(value: SlurmJobLocator) -> dict[str, Any]:
    return {"cluster_name": value.cluster_name, "job_id": value.job_id}


def _locator(value: object) -> SlurmJobLocator:
    item = _exact(value, {"cluster_name", "job_id"}, "job locator")
    return SlurmJobLocator(item["cluster_name"], item["job_id"])


def _exit_data(value: SlurmExitObservation | None) -> object:
    if value is None:
        return None
    return {
        "native_statuses": list(value.native_statuses),
        "return_code": value.return_code,
        "signal_id": value.signal_id,
        "signal_name": value.signal_name,
    }


def _exit(value: object) -> SlurmExitObservation | None:
    if value is None:
        return None
    item = _exact(
        value,
        {"native_statuses", "return_code", "signal_id", "signal_name"},
        "exit observation",
    )
    statuses = item["native_statuses"]
    if not isinstance(statuses, list):
        raise SlurmNormalizationDecodeError("native_statuses must be an array")
    return SlurmExitObservation(
        tuple(statuses), item["return_code"], item["signal_id"], item["signal_name"]
    )


def _job_data(value: SlurmJobObservation | None) -> object:
    if value is None:
        return None
    return {
        "identity": {
            "locator": _locator_data(value.identity.locator),
            "submission_time_epoch_seconds": (
                value.identity.submission_time_epoch_seconds
            ),
        },
        "name": value.name,
        "native_states": list(value.native_states),
        "partition": value.partition,
        "node_expression": value.node_expression,
        "batch_host": value.batch_host,
        "declared_node_count": value.declared_node_count,
        "task_count": value.task_count,
        "cpu_count": value.cpu_count,
        "start_time_epoch_seconds": value.start_time_epoch_seconds,
        "exit_observation": _exit_data(value.exit_observation),
    }


_JOB_FIELDS = {
    "identity", "name", "native_states", "partition", "node_expression",
    "batch_host", "declared_node_count", "task_count", "cpu_count",
    "start_time_epoch_seconds", "exit_observation",
}


def _job(value: object) -> SlurmJobObservation | None:
    if value is None:
        return None
    item = _exact(value, _JOB_FIELDS, "job observation")
    identity = _exact(
        item["identity"],
        {"locator", "submission_time_epoch_seconds"},
        "job identity",
    )
    states = item["native_states"]
    if not isinstance(states, list):
        raise SlurmNormalizationDecodeError("job native_states must be an array")
    return SlurmJobObservation(
        identity=SlurmJobIdentity(
            _locator(identity["locator"]),
            identity["submission_time_epoch_seconds"],
        ),
        name=item["name"],
        native_states=tuple(states),
        partition=item["partition"],
        node_expression=item["node_expression"],
        batch_host=item["batch_host"],
        declared_node_count=item["declared_node_count"],
        task_count=item["task_count"],
        cpu_count=item["cpu_count"],
        start_time_epoch_seconds=item["start_time_epoch_seconds"],
        exit_observation=_exit(item["exit_observation"]),
    )


def _step_data(value: SlurmStepObservation) -> dict[str, Any]:
    locator = value.reported_srun_locator
    return {
        "parent_job_locator": _locator_data(value.parent_job_locator),
        "step_id": value.step_id,
        "step_component": value.step_component,
        "step_kind": value.step_kind.value,
        "name": value.name,
        "native_states": list(value.native_states),
        "partition": value.partition,
        "node_expression": value.node_expression,
        "node_names": list(value.node_names),
        "task_count": value.task_count,
        "cpu_count": value.cpu_count,
        "start_time_epoch_seconds": value.start_time_epoch_seconds,
        "exit_observation": _exit_data(value.exit_observation),
        "reported_srun_locator": (
            {"host": locator.host, "pid": locator.pid} if locator else None
        ),
    }


_STEP_FIELDS = {
    "parent_job_locator", "step_id", "step_component", "step_kind", "name",
    "native_states", "partition", "node_expression", "node_names", "task_count",
    "cpu_count", "start_time_epoch_seconds", "exit_observation",
    "reported_srun_locator",
}


def _step(value: object) -> SlurmStepObservation:
    item = _exact(value, _STEP_FIELDS, "step observation")
    states = item["native_states"]
    nodes = item["node_names"]
    if not isinstance(states, list) or not isinstance(nodes, list):
        raise SlurmNormalizationDecodeError(
            "step states and node names must be arrays"
        )
    reported_raw = item["reported_srun_locator"]
    if reported_raw is None:
        reported = None
    else:
        reported_item = _exact(
            reported_raw, {"host", "pid"}, "reported srun locator"
        )
        reported = SlurmReportedProcessLocator(
            reported_item["host"], reported_item["pid"]
        )
    return SlurmStepObservation(
        parent_job_locator=_locator(item["parent_job_locator"]),
        step_id=item["step_id"],
        step_component=item["step_component"],
        step_kind=SlurmStepKind(item["step_kind"]),
        name=item["name"],
        native_states=tuple(states),
        partition=item["partition"],
        node_expression=item["node_expression"],
        node_names=tuple(nodes),
        task_count=item["task_count"],
        cpu_count=item["cpu_count"],
        start_time_epoch_seconds=item["start_time_epoch_seconds"],
        exit_observation=_exit(item["exit_observation"]),
        reported_srun_locator=reported,
    )


_OBSERVATION_FIELDS = {
    "schema_version", "snapshot_id", "run_id", "source_kind",
    "source_stdout_sha256", "normalized_at_utc", "slurm_release", "data_parser",
    "job", "steps", "warnings",
}


def _observation_data(value: SlurmNormalizedSnapshot) -> dict[str, Any]:
    if not isinstance(value, SlurmNormalizedSnapshot):
        raise TypeError("value must be a SlurmNormalizedSnapshot")
    return {
        "schema_version": value.schema_version,
        "snapshot_id": value.snapshot_id,
        "run_id": value.run_id,
        "source_kind": value.source_kind.value,
        "source_stdout_sha256": value.source_stdout_sha256,
        "normalized_at_utc": _timestamp(value.normalized_at_utc),
        "slurm_release": value.slurm_release,
        "data_parser": value.data_parser,
        "job": _job_data(value.job),
        "steps": [_step_data(step) for step in value.steps],
        "warnings": [
            {"description": message.description, "source": message.source}
            for message in value.warnings
        ],
    }


def _observation(value: object) -> SlurmNormalizedSnapshot:
    item = _exact(value, _OBSERVATION_FIELDS, "normalized observation")
    if item["schema_version"] != SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01:
        raise SlurmNormalizationDecodeError("unsupported observation schema")
    steps = item["steps"]
    warnings = item["warnings"]
    if not isinstance(steps, list) or not isinstance(warnings, list):
        raise SlurmNormalizationDecodeError("steps and warnings must be arrays")
    messages = []
    for raw in warnings:
        message = _exact(raw, {"description", "source"}, "source warning")
        messages.append(SlurmSourceMessage(message["description"], message["source"]))
    try:
        return SlurmNormalizedSnapshot(
            schema_version=item["schema_version"],
            snapshot_id=item["snapshot_id"],
            run_id=item["run_id"],
            source_kind=SlurmSnapshotKind(item["source_kind"]),
            source_stdout_sha256=item["source_stdout_sha256"],
            normalized_at_utc=_parse_timestamp(
                item["normalized_at_utc"], "normalized_at_utc"
            ),
            slurm_release=item["slurm_release"],
            data_parser=item["data_parser"],
            job=_job(item["job"]),
            steps=tuple(_step(step) for step in steps),
            warnings=tuple(messages),
        )
    except SlurmNormalizedSnapshotValidationError:
        raise
    except (TypeError, ValueError) as exc:
        raise SlurmNormalizationDecodeError(
            f"normalized observation violates its schema: {exc}"
        ) from exc


_REPORT_FIELDS = {
    "schema_version", "normalization_id", "run_id", "source_snapshot_id",
    "source_kind", "source_snapshot_sidecar_sha256", "declared_stdout_sha256",
    "observed_stdout_sha256", "normalizer_identifier", "normalizer_version",
    "started_at_utc", "finished_at_utc", "disposition", "failure_code",
    "failure_description", "observation_relative_path", "observation_sha256",
    "observation_size_bytes", "job_count", "step_count", "warning_count",
}


def _report_data(value: SlurmNormalizationReport) -> dict[str, Any]:
    if not isinstance(value, SlurmNormalizationReport):
        raise TypeError("value must be a SlurmNormalizationReport")
    return {
        "schema_version": value.schema_version,
        "normalization_id": value.normalization_id,
        "run_id": value.run_id,
        "source_snapshot_id": value.source_snapshot_id,
        "source_kind": value.source_kind.value,
        "source_snapshot_sidecar_sha256": value.source_snapshot_sidecar_sha256,
        "declared_stdout_sha256": value.declared_stdout_sha256,
        "observed_stdout_sha256": value.observed_stdout_sha256,
        "normalizer_identifier": value.normalizer_identifier,
        "normalizer_version": value.normalizer_version,
        "started_at_utc": _timestamp(value.started_at_utc),
        "finished_at_utc": _timestamp(value.finished_at_utc),
        "disposition": value.disposition.value,
        "failure_code": value.failure_code,
        "failure_description": value.failure_description,
        "observation_relative_path": value.observation_relative_path,
        "observation_sha256": value.observation_sha256,
        "observation_size_bytes": value.observation_size_bytes,
        "job_count": value.job_count,
        "step_count": value.step_count,
        "warning_count": value.warning_count,
    }


def _report(value: object) -> SlurmNormalizationReport:
    item = _exact(value, _REPORT_FIELDS, "normalization report")
    if item["schema_version"] != SLURM_NORMALIZATION_REPORT_SCHEMA_V01:
        raise SlurmNormalizationDecodeError("unsupported normalization report schema")
    try:
        return SlurmNormalizationReport(
            schema_version=item["schema_version"],
            normalization_id=item["normalization_id"],
            run_id=item["run_id"],
            source_snapshot_id=item["source_snapshot_id"],
            source_kind=SlurmSnapshotKind(item["source_kind"]),
            source_snapshot_sidecar_sha256=item["source_snapshot_sidecar_sha256"],
            declared_stdout_sha256=item["declared_stdout_sha256"],
            observed_stdout_sha256=item["observed_stdout_sha256"],
            normalizer_identifier=item["normalizer_identifier"],
            normalizer_version=item["normalizer_version"],
            started_at_utc=_parse_timestamp(item["started_at_utc"], "started_at_utc"),
            finished_at_utc=_parse_timestamp(item["finished_at_utc"], "finished_at_utc"),
            disposition=SlurmNormalizationDisposition(item["disposition"]),
            failure_code=item["failure_code"],
            failure_description=item["failure_description"],
            observation_relative_path=item["observation_relative_path"],
            observation_sha256=item["observation_sha256"],
            observation_size_bytes=item["observation_size_bytes"],
            job_count=item["job_count"],
            step_count=item["step_count"],
            warning_count=item["warning_count"],
        )
    except SlurmNormalizationReportValidationError:
        raise
    except (TypeError, ValueError) as exc:
        raise SlurmNormalizationDecodeError(
            f"normalization report violates its schema: {exc}"
        ) from exc


def write_slurm_normalized_snapshot(
    path: Path, value: SlurmNormalizedSnapshot
) -> None:
    _write(path, _observation_data(value))


def read_slurm_normalized_snapshot(path: Path) -> SlurmNormalizedSnapshot:
    return _read(path, _observation)


def write_slurm_normalization_report(
    path: Path, value: SlurmNormalizationReport
) -> None:
    _write(path, _report_data(value))


def read_slurm_normalization_report(path: Path) -> SlurmNormalizationReport:
    return _read(path, _report)
