"""Seal one stopped pilot filesystem collector as immutable evidence."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .filesystem_sensor_capture import build_filesystem_sensor_stream
from .pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlan,
    pilot_filesystem_channel_plan_sha256,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .pilot_harness_filesystem_collector_linux import (
    PilotFilesystemCollectorActiveCapture,
    PilotFilesystemCollectorHandle,
)
from .schemas.filesystem_sensor_records import (
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorStatus,
)
from .schemas.pilot_harness import PilotHarnessTransition
from .storage.json_pilot_harness import encode_pilot_harness_transition
from .storage.jsonl_filesystem_sensor_records import (
    encode_filesystem_sensor_record,
    validate_filesystem_sensor_stream,
)


SCHEMA_V01 = "ambit.pilot-filesystem-collector-terminal-manifest/v0.1"
_MANIFEST = "terminal-manifest.json"
_FINISHED = "workload-finished-transition.json"
_RESULT = "terminal-result.json"
_ACTIVE_CONTEXT = "active-context.jsonl"
_ACTIVE_MANIFEST = "active-context-manifest.json"
_MAX_RAW = 268_435_456
_MAX_OTHER = 16_777_216


class PilotFilesystemCollectorTerminalError(RuntimeError):
    """Raised unless stopped filesystem evidence is exact, clean, and durable."""


@dataclass(frozen=True)
class PilotFilesystemCollectorTerminalCapture:
    raw_bytes: bytes
    terminal_bytes: bytes
    stderr_bytes: bytes
    stream_bytes: bytes
    records: tuple[FilesystemSensorRecord, ...]
    collector_returncode: int
    captured_files: tuple[tuple[str, bytes], ...]


@dataclass(frozen=True)
class VerifiedPilotFilesystemCollectorTerminalEvidence:
    manifest_sha256: str
    raw_bytes: bytes
    terminal_bytes: bytes
    stderr_bytes: bytes
    stream_bytes: bytes


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _stable_private_file(
    path: Path,
    *,
    maximum_bytes: int,
    allow_empty: bool,
    modes: tuple[int, ...] = (0o600, 0o400),
) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotFilesystemCollectorTerminalError(
            f"filesystem collector artifact is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) not in modes
        or before.st_uid != os.geteuid()
        or before.st_size > maximum_bytes
        or (before.st_size == 0 and not allow_empty)
    ):
        raise PilotFilesystemCollectorTerminalError(
            f"filesystem collector artifact is unsafe: {path}"
        )
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotFilesystemCollectorTerminalError(
            f"filesystem collector artifact changed while reading: {path}"
        )
    return payload


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    descriptor = os.open(
        partial,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(partial, path)
        partial.unlink()
        directory = os.open(
            path.parent,
            os.O_RDONLY | getattr(os, "O_DIRECTORY", 0),
        )
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except BaseException as exc:
        partial.unlink(missing_ok=True)
        raise PilotFilesystemCollectorTerminalError(
            f"cannot publish filesystem terminal evidence: {path.name}"
        ) from exc


def _result(capture: PilotFilesystemCollectorTerminalCapture) -> bytes:
    terminal = capture.records[-1]
    assert isinstance(terminal, FilesystemSensorHealth)
    return _canonical(
        {
            "collector_returncode": capture.collector_returncode,
            "disposition": "sealed",
            "event_count": len(capture.records) - 3,
            "failures": [],
            "filesystem_stream_sha256": hashlib.sha256(
                capture.stream_bytes
            ).hexdigest(),
            "filesystem_stream_size_bytes": len(capture.stream_bytes),
            "terminal_health_sha256": hashlib.sha256(
                encode_filesystem_sensor_record(terminal)
            ).hexdigest(),
        }
    )


def collect_pilot_harness_filesystem_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    channel: PilotFilesystemChannelPlan,
    active: PilotFilesystemCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
    handle: PilotFilesystemCollectorHandle,
) -> PilotFilesystemCollectorTerminalCapture:
    """Reconstruct and validate the canonical stream after collector shutdown."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(channel, PilotFilesystemChannelPlan):
        raise TypeError("channel must be a PilotFilesystemChannelPlan")
    if not isinstance(active, PilotFilesystemCollectorActiveCapture):
        raise TypeError("active must be a PilotFilesystemCollectorActiveCapture")
    if not isinstance(handle, PilotFilesystemCollectorHandle):
        raise TypeError("handle must be a PilotFilesystemCollectorHandle")
    if (
        channel.run_id != plan.run_id
        or channel.deployment_plan_sha256
        != pilot_harness_deployment_plan_sha256(plan)
        or active.run_id != plan.run_id
        or active.channel_plan_sha256 != pilot_filesystem_channel_plan_sha256(channel)
        or workload_finished.run_id != plan.run_id
        or active.job_id != workload_finished.job_id
        or active.node_name != workload_finished.node_name
        or handle.pid != active.collector_pid
        or handle.process_start_ticks != active.collector_start_ticks
        or handle.process.pid != handle.pid
    ):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal identity differs from active evidence"
        )
    returncode = handle.process.poll()
    if isinstance(returncode, bool) or not isinstance(returncode, int):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem collector has not reached a terminal state"
        )
    if returncode != 0:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem collector did not terminate cleanly"
        )
    directory = channel.raw_path.parent
    for path in (
        channel.raw_path,
        channel.terminal_path,
        channel.jsonl_path,
        channel.stderr_path,
    ):
        try:
            path.relative_to(plan.evidence_root)
        except ValueError as exc:
            raise PilotFilesystemCollectorTerminalError(
                "filesystem terminal evidence escapes the run root"
            ) from exc
    raw = _stable_private_file(
        channel.raw_path, maximum_bytes=_MAX_RAW, allow_empty=True
    )
    terminal = _stable_private_file(
        channel.terminal_path, maximum_bytes=_MAX_OTHER, allow_empty=False
    )
    stderr = _stable_private_file(
        channel.stderr_path, maximum_bytes=_MAX_OTHER, allow_empty=True
    )
    try:
        records = build_filesystem_sensor_stream(
            channel.raw_path,
            channel.terminal_path,
            active.context_record,
        )
        validate_filesystem_sensor_stream(records, require_terminal=True)
    except (OSError, ValueError) as exc:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem collector stream cannot be finalized"
        ) from exc
    if (
        _stable_private_file(
            channel.raw_path, maximum_bytes=_MAX_RAW, allow_empty=True
        )
        != raw
        or _stable_private_file(
            channel.terminal_path, maximum_bytes=_MAX_OTHER, allow_empty=False
        )
        != terminal
        or encode_filesystem_sensor_record(records[0])
        != active.context_record_bytes
        or encode_filesystem_sensor_record(records[1])
        != active.started_record_bytes
        or not isinstance(records[-1], FilesystemSensorHealth)
        or records[-1].status is not FilesystemSensorStatus.STOPPED
    ):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal stream contradicts active evidence"
        )
    if channel.jsonl_path.exists() or channel.jsonl_path.is_symlink():
        raise PilotFilesystemCollectorTerminalError(
            "filesystem canonical stream already exists"
        )
    stream = b"".join(encode_filesystem_sensor_record(record) for record in records)
    _publish(channel.jsonl_path, stream)
    active_context = _stable_private_file(
        directory / _ACTIVE_CONTEXT,
        maximum_bytes=_MAX_OTHER,
        allow_empty=False,
    )
    active_manifest = _stable_private_file(
        directory / _ACTIVE_MANIFEST,
        maximum_bytes=_MAX_OTHER,
        allow_empty=False,
    )
    expected_active_context = (
        active.context_record_bytes + active.started_record_bytes
    )
    expected_active_manifest = _canonical(
        {
            "active_context_sha256": hashlib.sha256(
                expected_active_context
            ).hexdigest(),
            "active_context_size_bytes": len(expected_active_context),
            "channel_plan_sha256": active.channel_plan_sha256,
            "context_record_sha256": hashlib.sha256(
                active.context_record_bytes
            ).hexdigest(),
            "deployment_plan_sha256": active.deployment_plan_sha256,
            "job_id": active.job_id,
            "nonce": active.nonce,
            "run_id": active.run_id,
            "schema_version": "ambit.pilot-filesystem-collector-active/v0.1",
        }
    )
    if (
        active_context != expected_active_context
        or active_manifest != expected_active_manifest
    ):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem active evidence changed before terminal capture"
        )
    captured = (
        (_ACTIVE_CONTEXT, active_context),
        (_ACTIVE_MANIFEST, active_manifest),
        (channel.raw_path.name, raw),
        (channel.terminal_path.name, terminal),
        (channel.jsonl_path.name, stream),
        (channel.stderr_path.name, stderr),
    )
    return PilotFilesystemCollectorTerminalCapture(
        raw,
        terminal,
        stderr,
        stream,
        records,
        returncode,
        captured,
    )


def materialize_pilot_harness_filesystem_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    channel: PilotFilesystemChannelPlan,
    active: PilotFilesystemCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
    capture: PilotFilesystemCollectorTerminalCapture,
) -> str:
    """Publish a manifest last and make every terminal member read-only."""

    directory = channel.raw_path.parent
    current = tuple(
        (
            name,
            _stable_private_file(
                directory / name,
                maximum_bytes=_MAX_RAW if name == channel.raw_path.name else _MAX_OTHER,
                allow_empty=name in {channel.raw_path.name, channel.stderr_path.name},
            ),
        )
        for name, _ in capture.captured_files
    )
    if current != capture.captured_files:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal evidence changed before sealing"
        )
    finished = encode_pilot_harness_transition(workload_finished)
    result = _result(capture)
    _publish(directory / _FINISHED, finished)
    _publish(directory / _RESULT, result)
    payloads = (*capture.captured_files, (_FINISHED, finished), (_RESULT, result))
    for name, _ in payloads:
        os.chmod(directory / name, 0o400, follow_symlinks=False)
    manifest = _canonical(
        {
            "channel_plan_sha256": pilot_filesystem_channel_plan_sha256(channel),
            "deployment_plan_sha256": pilot_harness_deployment_plan_sha256(plan),
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "size_bytes": len(payload),
                }
                for name, payload in payloads
            ],
            "job_id": active.job_id,
            "run_id": plan.run_id,
            "schema_version": SCHEMA_V01,
        }
    )
    _publish(directory / _MANIFEST, manifest)
    verified = verify_pilot_harness_filesystem_collector_terminal(
        plan,
        channel,
        active,
        workload_finished,
    )
    digest = hashlib.sha256(manifest).hexdigest()
    if (
        verified.manifest_sha256 != digest
        or verified.raw_bytes != capture.raw_bytes
        or verified.terminal_bytes != capture.terminal_bytes
        or verified.stderr_bytes != capture.stderr_bytes
        or verified.stream_bytes != capture.stream_bytes
    ):
        raise PilotFilesystemCollectorTerminalError(
            "sealed filesystem evidence did not reload exactly"
        )
    return digest


def verify_pilot_harness_filesystem_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    channel: PilotFilesystemChannelPlan,
    active: PilotFilesystemCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
) -> VerifiedPilotFilesystemCollectorTerminalEvidence:
    """Recompute one filesystem terminal decision from sealed files."""

    directory = channel.raw_path.parent
    manifest = _stable_private_file(
        directory / _MANIFEST,
        maximum_bytes=_MAX_OTHER,
        allow_empty=False,
        modes=(0o400,),
    )
    try:
        data = json.loads(manifest)
        entries = data["files"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal manifest is invalid"
        ) from exc
    expected_names = [
        name for name, _ in (
            *_active_runtime_payload_names(channel),
            (_FINISHED, b""),
            (_RESULT, b""),
        )
    ]
    try:
        actual_names = {
            path.name
            for path in directory.iterdir()
            if path.is_file() and not path.is_symlink()
        }
    except OSError as exc:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal directory is unreadable"
        ) from exc
    if (
        not isinstance(entries, list)
        or data.get("schema_version") != SCHEMA_V01
        or data.get("run_id") != plan.run_id
        or data.get("job_id") != active.job_id
        or data.get("deployment_plan_sha256")
        != pilot_harness_deployment_plan_sha256(plan)
        or data.get("channel_plan_sha256")
        != pilot_filesystem_channel_plan_sha256(channel)
        or [item.get("name") for item in entries if isinstance(item, dict)]
        != expected_names
        or actual_names != {*expected_names, _MANIFEST}
        or _canonical(data) != manifest
    ):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal manifest identity is invalid"
        )
    payloads: dict[str, bytes] = {}
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise PilotFilesystemCollectorTerminalError(
                "filesystem terminal manifest entry is invalid"
            )
        name = item["name"]
        payload = _stable_private_file(
            directory / name,
            maximum_bytes=_MAX_RAW if name == channel.raw_path.name else _MAX_OTHER,
            allow_empty=name in {channel.raw_path.name, channel.stderr_path.name},
            modes=(0o400,),
        )
        if (
            len(payload) != item["size_bytes"]
            or hashlib.sha256(payload).hexdigest() != item["sha256"]
        ):
            raise PilotFilesystemCollectorTerminalError(
                "filesystem terminal manifest member disagrees"
            )
        payloads[name] = payload
    if payloads[_FINISHED] != encode_pilot_harness_transition(workload_finished):
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal names a different completion"
        )
    records = build_filesystem_sensor_stream(
        channel.raw_path,
        channel.terminal_path,
        active.context_record,
    )
    stream = b"".join(encode_filesystem_sensor_record(record) for record in records)
    reconstructed = PilotFilesystemCollectorTerminalCapture(
        payloads[channel.raw_path.name],
        payloads[channel.terminal_path.name],
        payloads[channel.stderr_path.name],
        stream,
        records,
        0,
        tuple((name, payloads[name]) for name in expected_names[:-2]),
    )
    if stream != payloads[channel.jsonl_path.name] or _result(reconstructed) != payloads[_RESULT]:
        raise PilotFilesystemCollectorTerminalError(
            "filesystem terminal decision does not reproduce"
        )
    return VerifiedPilotFilesystemCollectorTerminalEvidence(
        hashlib.sha256(manifest).hexdigest(),
        payloads[channel.raw_path.name],
        payloads[channel.terminal_path.name],
        payloads[channel.stderr_path.name],
        stream,
    )


def _active_runtime_payload_names(
    channel: PilotFilesystemChannelPlan,
) -> tuple[tuple[str, bytes], ...]:
    return (
        (_ACTIVE_CONTEXT, b""),
        (_ACTIVE_MANIFEST, b""),
        (channel.raw_path.name, b""),
        (channel.terminal_path.name, b""),
        (channel.jsonl_path.name, b""),
        (channel.stderr_path.name, b""),
    )
