"""Collect immutable byte-exact Slurm JSON command snapshots."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping, Protocol

from .schemas.slurm_snapshot import (
    SlurmCommandStatus,
    SlurmPayloadDisposition,
    SlurmSnapshotKind,
    SlurmSnapshotRequest,
    SlurmSnapshotResult,
)
from .storage.json_slurm_snapshot import write_slurm_snapshot_result


@dataclass(frozen=True)
class SlurmCommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.returncode, int) or isinstance(self.returncode, bool):
            raise ValueError("returncode must be an integer")
        if not isinstance(self.stdout, bytes) or not isinstance(self.stderr, bytes):
            raise TypeError("stdout and stderr must be bytes")


class SlurmCommandTimedOut(TimeoutError):
    """A command timeout carrying every byte captured before termination."""

    def __init__(self, stdout: bytes, stderr: bytes) -> None:
        super().__init__("Slurm command timed out")
        if not isinstance(stdout, bytes) or not isinstance(stderr, bytes):
            raise TypeError("timeout stdout and stderr must be bytes")
        self.stdout = stdout
        self.stderr = stderr


@dataclass(frozen=True)
class SlurmSnapshotCollectorConfiguration:
    scontrol_path: Path
    sacct_path: Path
    slurm_version: str
    collector_host: str
    timeout_seconds: int

    def __post_init__(self) -> None:
        for field in ("scontrol_path", "sacct_path"):
            value = Path(getattr(self, field))
            if not value.is_absolute():
                raise ValueError(f"{field} must be absolute")
        for field in ("slurm_version", "collector_host"):
            if not isinstance(getattr(self, field), str) or not getattr(self, field):
                raise ValueError(f"{field} must be non-empty")
        if (
            not isinstance(self.timeout_seconds, int)
            or isinstance(self.timeout_seconds, bool)
            or self.timeout_seconds < 1
        ):
            raise ValueError("timeout_seconds must be a positive integer")


class SlurmCommandRunner(Protocol):
    def __call__(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult: ...


@dataclass(frozen=True)
class _PayloadSummary:
    disposition: SlurmPayloadDisposition
    record_count: int
    match_count: int
    warning_count: int
    error_count: int


def _command(
    request: SlurmSnapshotRequest,
    configuration: SlurmSnapshotCollectorConfiguration,
) -> tuple[str, ...]:
    job = str(request.job_id)
    if request.kind is SlurmSnapshotKind.LIVE_STEP:
        assert request.step_id is not None
        return (
            str(configuration.scontrol_path), "--json", "show", "step",
            f"{job}.{request.step_id}",
        )
    if request.kind is SlurmSnapshotKind.FINAL_ACCOUNTING:
        return (str(configuration.sacct_path), "--json", "-j", job)
    return (str(configuration.scontrol_path), "--json", "show", "job", job)


def _matches(
    record: Mapping[str, object], request: SlurmSnapshotRequest
) -> bool:
    if record.get("cluster") != request.cluster_name:
        return False
    if request.kind is SlurmSnapshotKind.LIVE_STEP:
        return record.get("id") == f"{request.job_id}.{request.step_id}"
    job_id = record.get("job_id")
    return (
        isinstance(job_id, int)
        and not isinstance(job_id, bool)
        and job_id == request.job_id
    )


def _inspect_payload(raw: bytes, request: SlurmSnapshotRequest) -> _PayloadSummary:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _PayloadSummary(SlurmPayloadDisposition.INVALID_JSON, 0, 0, 0, 0)
    collection_name = (
        "steps" if request.kind is SlurmSnapshotKind.LIVE_STEP else "jobs"
    )
    if not isinstance(value, dict):
        return _PayloadSummary(SlurmPayloadDisposition.INVALID_JSON, 0, 0, 0, 0)
    records = value.get(collection_name)
    warnings = value.get("warnings")
    errors = value.get("errors")
    if (
        not isinstance(records, list)
        or not isinstance(warnings, list)
        or not isinstance(errors, list)
        or any(not isinstance(record, dict) for record in records)
    ):
        return _PayloadSummary(SlurmPayloadDisposition.INVALID_JSON, 0, 0, 0, 0)
    matches = sum(_matches(record, request) for record in records)
    if errors:
        disposition = SlurmPayloadDisposition.SOURCE_ERROR
    elif matches == 0:
        disposition = SlurmPayloadDisposition.EMPTY
    elif matches == 1:
        disposition = SlurmPayloadDisposition.MATCHED
    else:
        disposition = SlurmPayloadDisposition.AMBIGUOUS
    return _PayloadSummary(
        disposition, len(records), matches, len(warnings), len(errors)
    )


def _write_exact(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def collect_slurm_snapshot(
    *,
    root: Path,
    request: SlurmSnapshotRequest,
    configuration: SlurmSnapshotCollectorConfiguration,
    runner: SlurmCommandRunner,
    clock: Callable[[], datetime],
) -> Path:
    """Execute one fixed Slurm query and seal its raw bytes plus sidecar."""

    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(root_path)
    final = root_path / request.snapshot_id
    partial = root_path / f"{request.snapshot_id}.partial"
    if final.exists() or partial.exists():
        raise FileExistsError(final if final.exists() else partial)
    partial.mkdir(mode=0o700)

    argv = _command(request, configuration)
    started = clock()
    try:
        command_result = runner(argv, configuration.timeout_seconds)
    except SlurmCommandTimedOut as exc:
        status = SlurmCommandStatus.TIMED_OUT
        exit_code = None
        stdout = exc.stdout
        stderr = exc.stderr
        summary = None
    except TimeoutError:
        status = SlurmCommandStatus.TIMED_OUT
        exit_code = None
        stdout = b""
        stderr = b""
        summary = None
    else:
        stdout = command_result.stdout
        stderr = command_result.stderr
        exit_code = command_result.returncode
        if exit_code == 0:
            status = SlurmCommandStatus.SUCCEEDED
            summary = _inspect_payload(stdout, request)
        else:
            status = SlurmCommandStatus.FAILED
            summary = None
    finished = clock()

    stdout_path = partial / "stdout.json"
    stderr_path = partial / "stderr.txt"
    _write_exact(stdout_path, stdout)
    _write_exact(stderr_path, stderr)
    result = SlurmSnapshotResult(
        snapshot_id=request.snapshot_id,
        run_id=request.run_id,
        kind=request.kind,
        cluster_name=request.cluster_name,
        job_id=request.job_id,
        step_id=request.step_id,
        command_argv=argv,
        timeout_seconds=configuration.timeout_seconds,
        slurm_version=configuration.slurm_version,
        collector_host=configuration.collector_host,
        started_at_utc=started,
        finished_at_utc=finished,
        command_status=status,
        exit_code=exit_code,
        payload_disposition=summary.disposition if summary else None,
        record_count=summary.record_count if summary else 0,
        match_count=summary.match_count if summary else 0,
        warning_count=summary.warning_count if summary else 0,
        error_count=summary.error_count if summary else 0,
        stdout_relative_path="stdout.json",
        stdout_sha256=_digest(stdout),
        stdout_size_bytes=len(stdout),
        stderr_relative_path="stderr.txt",
        stderr_sha256=_digest(stderr),
        stderr_size_bytes=len(stderr),
    )
    write_slurm_snapshot_result(partial / "snapshot.json", result)
    os.rename(partial, final)
    return final
