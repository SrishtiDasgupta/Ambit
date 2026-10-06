"""Immutable durable context proving that the pilot collector became active."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from ..pilot_harness_collector_activation import (
    PilotHarnessCollectorActiveCapture,
    pilot_harness_cgroup_filesystem_path,
    pilot_harness_job_cgroup_name,
)
from ..pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from ..schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from ..schemas.process_sensor_records import (
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from .jsonl_process_sensor_records import (
    decode_process_sensor_record_line,
    encode_process_sensor_record,
)


SCHEMA_V01 = "ambit.pilot-harness-collector-active/v0.1"
MANIFEST_SCHEMA_V01 = "ambit.pilot-harness-collector-active-manifest/v0.1"
_DIRECTORY = "collector-active"
_CONTEXT = "context.jsonl"
_STARTED = "started.jsonl"
_ACTIVE = "collector-active.json"
_MANIFEST = "collector-active-manifest.json"
_NAMES = (_CONTEXT, _STARTED, _ACTIVE, _MANIFEST)


class PilotHarnessCollectorActiveStoreError(RuntimeError):
    """Raised when durable collector-active evidence is unsafe or inconsistent."""


@dataclass(frozen=True)
class PilotHarnessCollectorActiveFiles:
    directory: Path
    context: Path
    started: Path
    active: Path
    manifest: Path

    @property
    def evidence_files(self) -> tuple[Path, ...]:
        return (self.context, self.started, self.active, self.manifest)


@dataclass(frozen=True)
class VerifiedPilotHarnessCollectorActive:
    capture: PilotHarnessCollectorActiveCapture
    durable_context_sha256: str
    manifest_sha256: str


def _files(root: Path) -> PilotHarnessCollectorActiveFiles:
    directory = root / _DIRECTORY
    return PilotHarnessCollectorActiveFiles(
        directory,
        directory / _CONTEXT,
        directory / _STARTED,
        directory / _ACTIVE,
        directory / _MANIFEST,
    )


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _active_bytes(capture: PilotHarnessCollectorActiveCapture) -> bytes:
    return _canonical(
        {
            "actual_affinity": list(capture.actual_affinity),
            "captured_at_utc": _timestamp(capture.captured_at_utc),
            "collector_pid": capture.collector_pid,
            "collector_start_ticks": capture.collector_start_ticks,
            "command_argv": list(capture.command_argv),
            "context_record_sha256": hashlib.sha256(
                capture.context_record_bytes
            ).hexdigest(),
            "job_id": capture.job_id,
            "node_name": capture.node_name,
            "nonce": capture.nonce,
            "plan_sha256": capture.plan_sha256,
            "process_stream_partial_path": str(
                capture.process_stream_partial_path
            ),
            "run_id": capture.run_id,
            "schema_version": SCHEMA_V01,
            "started_record_sha256": hashlib.sha256(
                capture.started_record_bytes
            ).hexdigest(),
        }
    )


def pilot_harness_collector_active_sha256(
    capture: PilotHarnessCollectorActiveCapture,
) -> str:
    """Return the digest used to bind the complete durable active record."""

    if not isinstance(capture, PilotHarnessCollectorActiveCapture):
        raise TypeError("capture must be a PilotHarnessCollectorActiveCapture")
    return hashlib.sha256(_active_bytes(capture)).hexdigest()


def _validate_binding(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    capture: PilotHarnessCollectorActiveCapture,
) -> None:
    try:
        collector_sha256 = next(
            item.sha256
            for item in plan.artifacts
            if item.role is PilotHarnessArtifactRole.COLLECTOR
        )
    except (AttributeError, StopIteration) as exc:
        raise PilotHarnessCollectorActiveStoreError(
            "deployment plan lacks a collector binding"
        ) from exc
    context = capture.context_record
    started = capture.started_record
    if (
        not isinstance(ready, PilotBarrierRecord)
        or ready.record_type is not BarrierRecordType.JOB_READY
        or not isinstance(context, ProcessSensorContext)
        or not isinstance(started, ProcessSensorHealth)
        or capture.run_id != plan.run_id
        or capture.run_id != ready.run_id
        or capture.nonce != plan.nonce
        or capture.nonce != ready.nonce
        or capture.plan_sha256 != pilot_harness_deployment_plan_sha256(plan)
        or capture.job_id != ready.subject.job_id
        or capture.node_name != ready.subject.node_name
        or context.cluster_name != plan.cluster_name
        or context.node_name != ready.subject.node_name
        or context.boot_id != ready.subject.boot_id
        or context.collector_euid != 0
        or context.sensor_binary_sha256 != collector_sha256
        or context.scope_type is not ProcessSensorScopeType.CGROUP_V2
        or context.scope_match is not ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
        or context.target_cgroup_path
        != pilot_harness_cgroup_filesystem_path(
            pilot_harness_job_cgroup_name(
                ready.subject.cgroup_path,
                ready.subject.job_id,
            )
        )
        or context.target_cgroup_id <= 0
        or context.target_cgroup_id == ready.subject.cgroup_id
        or started.sensor_instance_id != context.sensor_instance_id
        or started.status is not ProcessSensorStatus.STARTED
        or started.error_code is not None
        or capture.context_record_bytes != encode_process_sensor_record(context)
        or capture.started_record_bytes != encode_process_sensor_record(started)
    ):
        raise PilotHarnessCollectorActiveStoreError(
            "collector-active evidence is not bound to the verified job"
        )


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(partial, flags, 0o400)
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(partial, path)
        partial.unlink()
        _sync(path.parent)
    except BaseException as exc:
        raise PilotHarnessCollectorActiveStoreError(
            f"cannot publish collector-active evidence: {path}"
        ) from exc


def _safe_file(path: Path) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessCollectorActiveStoreError(
            f"collector-active evidence is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size <= 0
        or before.st_size > 1_048_576
    ):
        raise PilotHarnessCollectorActiveStoreError(
            f"collector-active evidence is unsafe: {path}"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as handle:
        payload = handle.read(1_048_577)
        after = os.fstat(handle.fileno())
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessCollectorActiveStoreError(
            f"collector-active evidence changed while reading: {path}"
        )
    return payload


def _mapping(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessCollectorActiveStoreError(
            f"{name} contains missing or unknown fields"
        )
    return value


def materialize_pilot_harness_collector_active(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    capture: PilotHarnessCollectorActiveCapture,
) -> PilotHarnessCollectorActiveFiles:
    _validate_binding(plan, ready, capture)
    files = _files(plan.evidence_root)
    try:
        files.directory.mkdir(mode=0o700)
        os.chmod(files.directory, 0o700)
    except OSError as exc:
        raise PilotHarnessCollectorActiveStoreError(
            "collector-active evidence directory already exists or is unsafe"
        ) from exc
    active = _active_bytes(capture)
    payloads = {
        _CONTEXT: capture.context_record_bytes,
        _STARTED: capture.started_record_bytes,
        _ACTIVE: active,
    }
    manifest = _canonical(
        {
            "entries": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                    "size_bytes": len(payloads[name]),
                }
                for name in (_CONTEXT, _STARTED, _ACTIVE)
            ],
            "run_id": capture.run_id,
            "schema_version": MANIFEST_SCHEMA_V01,
        }
    )
    for name in (_CONTEXT, _STARTED, _ACTIVE):
        _publish(files.directory / name, payloads[name])
    _publish(files.manifest, manifest)
    return files


def verify_pilot_harness_collector_active(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
) -> VerifiedPilotHarnessCollectorActive:
    files = _files(plan.evidence_root)
    try:
        metadata = files.directory.lstat()
    except OSError as exc:
        raise PilotHarnessCollectorActiveStoreError(
            "collector-active directory is missing"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
        or {path.name for path in files.directory.iterdir()} != set(_NAMES)
    ):
        raise PilotHarnessCollectorActiveStoreError(
            "collector-active directory is unsafe or has unknown entries"
        )
    payloads = {path.name: _safe_file(path) for path in files.evidence_files}
    try:
        manifest = _mapping(
            json.loads(payloads[_MANIFEST]),
            {"entries", "run_id", "schema_version"},
            "collector-active manifest",
        )
        if manifest["schema_version"] != MANIFEST_SCHEMA_V01:
            raise ValueError("schema")
        if _canonical(dict(manifest)) != payloads[_MANIFEST]:
            raise ValueError("canonical")
        expected_entries = [
            {
                "name": name,
                "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                "size_bytes": len(payloads[name]),
            }
            for name in (_CONTEXT, _STARTED, _ACTIVE)
        ]
        if manifest["run_id"] != plan.run_id or manifest["entries"] != expected_entries:
            raise ValueError("manifest")
        active = _mapping(
            json.loads(payloads[_ACTIVE]),
            {
                "actual_affinity",
                "captured_at_utc",
                "collector_pid",
                "collector_start_ticks",
                "command_argv",
                "context_record_sha256",
                "job_id",
                "node_name",
                "nonce",
                "plan_sha256",
                "process_stream_partial_path",
                "run_id",
                "schema_version",
                "started_record_sha256",
            },
            "collector-active record",
        )
        if active["schema_version"] != SCHEMA_V01 or _canonical(dict(active)) != payloads[_ACTIVE]:
            raise ValueError("active")
        context = decode_process_sensor_record_line(payloads[_CONTEXT])
        started = decode_process_sensor_record_line(payloads[_STARTED])
        if not isinstance(context, ProcessSensorContext) or not isinstance(started, ProcessSensorHealth):
            raise ValueError("records")
        if active["context_record_sha256"] != hashlib.sha256(payloads[_CONTEXT]).hexdigest():
            raise ValueError("context digest")
        if active["started_record_sha256"] != hashlib.sha256(payloads[_STARTED]).hexdigest():
            raise ValueError("started digest")
        captured_at = datetime.fromisoformat(
            str(active["captured_at_utc"]).replace("Z", "+00:00")
        )
        capture = PilotHarnessCollectorActiveCapture(
            run_id=active["run_id"],
            nonce=active["nonce"],
            plan_sha256=active["plan_sha256"],
            job_id=active["job_id"],
            node_name=active["node_name"],
            collector_pid=active["collector_pid"],
            collector_start_ticks=active["collector_start_ticks"],
            actual_affinity=tuple(active["actual_affinity"]),
            command_argv=tuple(active["command_argv"]),
            process_stream_partial_path=Path(active["process_stream_partial_path"]),
            context_record=context,
            started_record=started,
            context_record_bytes=payloads[_CONTEXT],
            started_record_bytes=payloads[_STARTED],
            captured_at_utc=captured_at,
        )
        _validate_binding(plan, ready, capture)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise PilotHarnessCollectorActiveStoreError(
            "collector-active evidence is invalid"
        ) from exc
    durable = pilot_harness_collector_active_sha256(capture)
    return VerifiedPilotHarnessCollectorActive(
        capture,
        durable,
        hashlib.sha256(payloads[_MANIFEST]).hexdigest(),
    )
