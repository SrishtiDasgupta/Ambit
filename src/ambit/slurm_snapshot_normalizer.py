"""Normalize supported Slurm 25.05.3 snapshots without graph inference."""

from __future__ import annotations

import enum
import json
from datetime import datetime
from pathlib import Path
from typing import Mapping

from .schemas.slurm_normalized_snapshot import (
    SlurmExitObservation,
    SlurmJobIdentity,
    SlurmJobLocator,
    SlurmJobObservation,
    SlurmNormalizedSnapshot,
    SlurmReportedProcessLocator,
    SlurmSourceMessage,
    SlurmStepKind,
    SlurmStepObservation,
)
from .schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotResult,
)
from .storage.json_run_artifacts import sha256_file
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


SUPPORTED_SLURM_RELEASE = "25.05.3"
SUPPORTED_DATA_PARSER = "data_parser/v0.0.43"


class SlurmNormalizationFailure(str, enum.Enum):
    SNAPSHOT_NOT_MATCHED = "snapshot-not-matched"
    RAW_INTEGRITY_FAILED = "raw-integrity-failed"
    UNSUPPORTED_SOURCE = "unsupported-source"
    MALFORMED_SOURCE = "malformed-source"


class SlurmNormalizationError(ValueError):
    """Reject a source snapshot without creating inferred facts."""

    def __init__(self, failure: SlurmNormalizationFailure, message: str) -> None:
        super().__init__(message)
        self.failure = failure


def _reject(failure: SlurmNormalizationFailure, message: str) -> None:
    raise SlurmNormalizationError(failure, message)


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field} must be an object")
    return value


def _text(value: object, field: str, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not value:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field} must be non-empty text")
    return value


def _positive(value: object, field: str, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field} must be positive")
    return value


def _tokens(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or any(
        not isinstance(item, str) or not item for item in value
    ):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field} must be a non-empty string array")
    return tuple(value)


def _wrapped_positive(value: object, field: str, *, required: bool) -> int | None:
    item = _mapping(value, field)
    if item.get("set") is not True or item.get("infinite") is not False:
        if required:
            _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field} is not set and finite")
        return None
    return _positive(item.get("number"), f"{field}.number")


def _wrapped_nonnegative(value: object, field: str) -> int | None:
    item = _mapping(value, field)
    if item.get("set") is not True or item.get("infinite") is not False:
        return None
    number = item.get("number")
    if not isinstance(number, int) or isinstance(number, bool) or number < 0:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field}.number must be non-negative")
    return number


def _exit(value: object, field: str) -> SlurmExitObservation:
    item = _mapping(value, field)
    statuses_raw = item.get("status")
    if not isinstance(statuses_raw, list) or any(
        not isinstance(status, str) or not status for status in statuses_raw
    ):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field}.status must be a string array")
    signal = _mapping(item.get("signal"), f"{field}.signal")
    signal_name_raw = signal.get("name")
    if not isinstance(signal_name_raw, str):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"{field}.signal.name must be text")
    return SlurmExitObservation(
        native_statuses=tuple(statuses_raw),
        return_code=_wrapped_nonnegative(item.get("return_code"), f"{field}.return_code"),
        signal_id=_wrapped_nonnegative(signal.get("id"), f"{field}.signal.id"),
        signal_name=signal_name_raw or None,
    )


def _warnings(value: object) -> tuple[SlurmSourceMessage, ...]:
    if not isinstance(value, list):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "warnings must be an array")
    messages = []
    for index, raw in enumerate(value):
        item = _mapping(raw, f"warnings[{index}]")
        description = _text(item.get("description"), f"warnings[{index}].description")
        source = item.get("source")
        if not isinstance(source, str):
            _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, f"warnings[{index}].source must be text")
        assert description is not None
        messages.append(SlurmSourceMessage(description, source))
    return tuple(messages)


def _job_locator(record: Mapping[str, object], sidecar: SlurmSnapshotResult) -> SlurmJobLocator:
    cluster = _text(record.get("cluster"), "job.cluster")
    job_id = _positive(record.get("job_id"), "job.job_id")
    if cluster != sidecar.cluster_name or job_id != sidecar.job_id:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "job identity disagrees with snapshot request")
    assert cluster is not None and job_id is not None
    return SlurmJobLocator(cluster, job_id)


def _scontrol_job(record: Mapping[str, object], sidecar: SlurmSnapshotResult) -> SlurmJobObservation:
    locator = _job_locator(record, sidecar)
    submission = _wrapped_positive(record.get("submit_time"), "job.submit_time", required=True)
    assert submission is not None
    return SlurmJobObservation(
        identity=SlurmJobIdentity(locator, submission),
        name=_text(record.get("name"), "job.name"),  # type: ignore[arg-type]
        native_states=_tokens(record.get("job_state"), "job.job_state"),
        partition=_text(record.get("partition"), "job.partition"),  # type: ignore[arg-type]
        node_expression=_text(record.get("nodes"), "job.nodes"),  # type: ignore[arg-type]
        batch_host=_text(record.get("batch_host"), "job.batch_host", optional=True),
        declared_node_count=_wrapped_positive(record.get("node_count"), "job.node_count", required=False),
        task_count=_wrapped_positive(record.get("tasks"), "job.tasks", required=False),
        cpu_count=_wrapped_positive(record.get("cpus"), "job.cpus", required=False),
        start_time_epoch_seconds=_wrapped_positive(record.get("start_time"), "job.start_time", required=False),
        exit_observation=None,
    )


def _step_kind(component: str) -> SlurmStepKind:
    if component == "batch":
        return SlurmStepKind.BATCH
    if component == "extern":
        return SlurmStepKind.EXTERN
    if component.isdecimal():
        return SlurmStepKind.NUMERIC
    return SlurmStepKind.OTHER


def _split_step_id(value: object, locator: SlurmJobLocator) -> tuple[str, str]:
    step_id = _text(value, "step.id")
    assert step_id is not None
    prefix = f"{locator.job_id}."
    if not step_id.startswith(prefix) or len(step_id) == len(prefix):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "step ID does not belong to requested job")
    return step_id, step_id[len(prefix):]


def _live_step(record: Mapping[str, object], sidecar: SlurmSnapshotResult) -> SlurmStepObservation:
    cluster = _text(record.get("cluster"), "step.cluster")
    if cluster != sidecar.cluster_name:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "step cluster disagrees with request")
    assert cluster is not None
    locator = SlurmJobLocator(cluster, sidecar.job_id)
    step_id, component = _split_step_id(record.get("id"), locator)
    srun_raw = record.get("srun")
    srun = None
    if srun_raw is not None:
        item = _mapping(srun_raw, "step.srun")
        host = _text(item.get("host"), "step.srun.host")
        pid = _positive(item.get("pid"), "step.srun.pid")
        assert host is not None and pid is not None
        srun = SlurmReportedProcessLocator(host, pid)
    time = _mapping(record.get("time"), "step.time")
    return SlurmStepObservation(
        parent_job_locator=locator,
        step_id=step_id,
        step_component=component,
        step_kind=_step_kind(component),
        name=_text(record.get("name"), "step.name"),  # type: ignore[arg-type]
        native_states=_tokens(record.get("state"), "step.state"),
        partition=_text(record.get("partition"), "step.partition", optional=True),
        node_expression=_text(record.get("nodes"), "step.nodes"),  # type: ignore[arg-type]
        node_names=(),
        task_count=_positive(record.get("number_tasks"), "step.number_tasks", optional=True),
        cpu_count=_positive(record.get("number_cpus"), "step.number_cpus", optional=True),
        start_time_epoch_seconds=_wrapped_positive(time.get("start"), "step.time.start", required=False),
        exit_observation=None,
        reported_srun_locator=srun,
    )


def _accounting_step(record: Mapping[str, object], locator: SlurmJobLocator) -> SlurmStepObservation:
    identity = _mapping(record.get("step"), "accounting.step.step")
    step_id, component = _split_step_id(identity.get("id"), locator)
    nodes = _mapping(record.get("nodes"), "accounting.step.nodes")
    names_raw = nodes.get("list")
    if not isinstance(names_raw, list) or not names_raw or any(
        not isinstance(name, str) or not name for name in names_raw
    ):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "accounting.step.nodes.list must be non-empty")
    tasks = _mapping(record.get("tasks"), "accounting.step.tasks")
    time = _mapping(record.get("time"), "accounting.step.time")
    return SlurmStepObservation(
        parent_job_locator=locator,
        step_id=step_id,
        step_component=component,
        step_kind=_step_kind(component),
        name=_text(identity.get("name"), "accounting.step.name"),  # type: ignore[arg-type]
        native_states=_tokens(record.get("state"), "accounting.step.state"),
        partition=None,
        node_expression=_text(nodes.get("range"), "accounting.step.nodes.range"),  # type: ignore[arg-type]
        node_names=tuple(names_raw),
        task_count=_positive(tasks.get("count"), "accounting.step.tasks.count", optional=True),
        cpu_count=None,
        start_time_epoch_seconds=_wrapped_positive(time.get("start"), "accounting.step.time.start", required=False),
        exit_observation=_exit(record.get("exit_code"), "accounting.step.exit_code"),
        reported_srun_locator=None,
    )


def _accounting_job(record: Mapping[str, object], sidecar: SlurmSnapshotResult) -> tuple[SlurmJobObservation, tuple[SlurmStepObservation, ...]]:
    locator = _job_locator(record, sidecar)
    time = _mapping(record.get("time"), "accounting.job.time")
    submission = _positive(time.get("submission"), "accounting.job.time.submission")
    state = _mapping(record.get("state"), "accounting.job.state")
    steps_raw = record.get("steps")
    if not isinstance(steps_raw, list):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "accounting.job.steps must be an array")
    assert submission is not None
    job = SlurmJobObservation(
        identity=SlurmJobIdentity(locator, submission),
        name=_text(record.get("name"), "accounting.job.name"),  # type: ignore[arg-type]
        native_states=_tokens(state.get("current"), "accounting.job.state.current"),
        partition=_text(record.get("partition"), "accounting.job.partition"),  # type: ignore[arg-type]
        node_expression=_text(record.get("nodes"), "accounting.job.nodes"),  # type: ignore[arg-type]
        batch_host=None,
        declared_node_count=_positive(record.get("allocation_nodes"), "accounting.job.allocation_nodes", optional=True),
        task_count=None,
        cpu_count=None,
        start_time_epoch_seconds=_positive(time.get("start"), "accounting.job.time.start", optional=True),
        exit_observation=_exit(record.get("exit_code"), "accounting.job.exit_code"),
    )
    return job, tuple(_accounting_step(_mapping(step, "accounting.step"), locator) for step in steps_raw)


def _one_match(records: object, sidecar: SlurmSnapshotResult) -> Mapping[str, object]:
    if not isinstance(records, list):
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "native record collection must be an array")
    if sidecar.kind is SlurmSnapshotKind.LIVE_STEP:
        expected = f"{sidecar.job_id}.{sidecar.step_id}"
        matches = [item for item in records if isinstance(item, Mapping) and item.get("cluster") == sidecar.cluster_name and item.get("id") == expected]
    else:
        matches = [item for item in records if isinstance(item, Mapping) and item.get("cluster") == sidecar.cluster_name and item.get("job_id") == sidecar.job_id]
    if len(matches) != 1:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "native identity no longer matches exactly once")
    return matches[0]


def normalize_slurm_snapshot(
    snapshot_directory: Path, *, normalized_at_utc: datetime
) -> SlurmNormalizedSnapshot:
    directory = Path(snapshot_directory)
    sidecar = read_slurm_snapshot_result(directory / "snapshot.json")
    if (
        sidecar.command_status is not SlurmCommandStatus.SUCCEEDED
        or sidecar.payload_disposition is not SlurmPayloadDisposition.MATCHED
    ):
        _reject(SlurmNormalizationFailure.SNAPSHOT_NOT_MATCHED, "raw snapshot is not a successful exact match")
    if sidecar.stdout_relative_path != "stdout.json":
        _reject(SlurmNormalizationFailure.RAW_INTEGRITY_FAILED, "unexpected raw stdout path")
    raw_path = directory / sidecar.stdout_relative_path
    if (
        not raw_path.is_file()
        or raw_path.stat().st_size != sidecar.stdout_size_bytes
        or sha256_file(raw_path) != sidecar.stdout_sha256
    ):
        _reject(SlurmNormalizationFailure.RAW_INTEGRITY_FAILED, "raw stdout size or digest changed")
    try:
        native = json.loads(raw_path.read_bytes())
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SlurmNormalizationError(
            SlurmNormalizationFailure.MALFORMED_SOURCE, "raw stdout is not valid JSON"
        ) from exc
    root = _mapping(native, "root")
    metadata = _mapping(root.get("meta"), "meta")
    plugin = _mapping(metadata.get("plugin"), "meta.plugin")
    slurm = _mapping(metadata.get("slurm"), "meta.slurm")
    release = _text(slurm.get("release"), "meta.slurm.release")
    parser = _text(plugin.get("data_parser"), "meta.plugin.data_parser")
    cluster = _text(slurm.get("cluster"), "meta.slurm.cluster")
    if release != SUPPORTED_SLURM_RELEASE or parser != SUPPORTED_DATA_PARSER:
        _reject(SlurmNormalizationFailure.UNSUPPORTED_SOURCE, "unsupported Slurm release or data parser")
    if cluster != sidecar.cluster_name:
        _reject(SlurmNormalizationFailure.MALFORMED_SOURCE, "metadata cluster disagrees with request")
    warnings = _warnings(root.get("warnings"))
    collection = "steps" if sidecar.kind is SlurmSnapshotKind.LIVE_STEP else "jobs"
    record = _one_match(root.get(collection), sidecar)
    if sidecar.kind is SlurmSnapshotKind.LIVE_STEP:
        job = None
        steps = (_live_step(record, sidecar),)
    elif sidecar.kind is SlurmSnapshotKind.FINAL_ACCOUNTING:
        job, steps = _accounting_job(record, sidecar)
    else:
        job = _scontrol_job(record, sidecar)
        steps = ()
    assert release is not None and parser is not None
    return SlurmNormalizedSnapshot(
        snapshot_id=sidecar.snapshot_id,
        run_id=sidecar.run_id,
        source_kind=sidecar.kind,
        source_stdout_sha256=sidecar.stdout_sha256,
        normalized_at_utc=normalized_at_utc,
        slurm_release=release,
        data_parser=parser,
        job=job,
        steps=steps,
        warnings=warnings,
    )
