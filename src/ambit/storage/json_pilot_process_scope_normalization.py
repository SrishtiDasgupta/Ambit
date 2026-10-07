"""Canonical, write-once JSON for pilot process-scope normalization."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

from ..pilot_process_scope_normalizer import (
    PILOT_PROCESS_SCOPE_NORMALIZATION_SCHEMA_V01,
    PilotProcessScopeNormalization,
    PilotProcessScopeNormalizationError,
    ProcessScopeEventAttribution,
    ProcessScopeRole,
    ProcessScopeRoleCount,
)
from ..schemas.process_sensor_records import ProcessEventKind


class PilotProcessScopeNormalizationDecodeError(ValueError):
    """Raised when a normalization artifact is not exact canonical JSON."""


_FIELDS = {
    "schema_version", "run_id", "job_id", "step_id", "sensor_instance_id",
    "process_stream_sha256", "job_verification_sha256",
    "step_verification_sha256", "event_count", "role_counts", "events",
}
_COUNT_FIELDS = {"scope_role", "event_count"}
_EVENT_FIELDS = {
    "source_sequence", "event_kind", "cgroup_id", "pid", "tgid", "uid",
    "gid", "scope_role",
}


def _data(value: PilotProcessScopeNormalization) -> dict[str, object]:
    if not isinstance(value, PilotProcessScopeNormalization):
        raise TypeError("value must be PilotProcessScopeNormalization")
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "sensor_instance_id": value.sensor_instance_id,
        "process_stream_sha256": value.process_stream_sha256,
        "job_verification_sha256": value.job_verification_sha256,
        "step_verification_sha256": value.step_verification_sha256,
        "event_count": value.event_count,
        "role_counts": [
            {"scope_role": item.scope_role.value, "event_count": item.event_count}
            for item in value.role_counts
        ],
        "events": [
            {
                "source_sequence": item.source_sequence,
                "event_kind": item.event_kind.value,
                "cgroup_id": item.cgroup_id,
                "pid": item.pid,
                "tgid": item.tgid,
                "uid": item.uid,
                "gid": item.gid,
                "scope_role": item.scope_role.value,
            }
            for item in value.events
        ],
    }


def encode_pilot_process_scope_normalization(
    value: PilotProcessScopeNormalization,
) -> bytes:
    return (
        json.dumps(_data(value), allow_nan=False, ensure_ascii=False,
                   sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotProcessScopeNormalizationDecodeError(
            f"{name} contains missing or unknown fields"
        )
    return value


def decode_pilot_process_scope_normalization(
    payload: bytes,
) -> PilotProcessScopeNormalization:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(json.loads(payload), _FIELDS, "normalization")
        if root["schema_version"] != PILOT_PROCESS_SCOPE_NORMALIZATION_SCHEMA_V01:
            raise ValueError("schema")
        raw_counts = root["role_counts"]
        raw_events = root["events"]
        if not isinstance(raw_counts, list) or not isinstance(raw_events, list):
            raise ValueError("arrays")
        value = PilotProcessScopeNormalization(
            schema_version=root["schema_version"],
            run_id=root["run_id"], job_id=root["job_id"], step_id=root["step_id"],
            sensor_instance_id=root["sensor_instance_id"],
            process_stream_sha256=root["process_stream_sha256"],
            job_verification_sha256=root["job_verification_sha256"],
            step_verification_sha256=root["step_verification_sha256"],
            event_count=root["event_count"],
            role_counts=tuple(
                ProcessScopeRoleCount(
                    ProcessScopeRole(_exact(item, _COUNT_FIELDS, "role count")["scope_role"]),
                    item["event_count"],
                )
                for item in raw_counts
            ),
            events=tuple(
                ProcessScopeEventAttribution(
                    source_sequence=_exact(item, _EVENT_FIELDS, "event")["source_sequence"],
                    event_kind=ProcessEventKind(item["event_kind"]),
                    cgroup_id=item["cgroup_id"], pid=item["pid"], tgid=item["tgid"],
                    uid=item["uid"], gid=item["gid"],
                    scope_role=ProcessScopeRole(item["scope_role"]),
                )
                for item in raw_events
            ),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError,
            PilotProcessScopeNormalizationError) as exc:
        raise PilotProcessScopeNormalizationDecodeError(
            "process-scope normalization is invalid"
        ) from exc
    if encode_pilot_process_scope_normalization(value) != payload:
        raise PilotProcessScopeNormalizationDecodeError(
            "process-scope normalization is not canonical"
        )
    return value


def write_pilot_process_scope_normalization(
    path: Path, value: PilotProcessScopeNormalization,
) -> None:
    destination = Path(path)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    payload = encode_pilot_process_scope_normalization(value)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".partial"
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_pilot_process_scope_normalization(
    path: Path,
) -> PilotProcessScopeNormalization:
    try:
        payload = Path(path).read_bytes()
    except OSError as exc:
        raise PilotProcessScopeNormalizationDecodeError(
            f"cannot read process-scope normalization: {path}"
        ) from exc
    return decode_pilot_process_scope_normalization(payload)
