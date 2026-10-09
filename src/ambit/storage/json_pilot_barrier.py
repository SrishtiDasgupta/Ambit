"""Strict canonical JSON codec for pilot coordination records."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Mapping

from ..schemas.pilot_barrier import (
    PILOT_BARRIER_SCHEMA_V01,
    PILOT_BARRIER_SCHEMA_V02,
    BarrierCollectorBinding,
    BarrierRecordType,
    BarrierSensorBinding,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
    PilotBarrierValidationError,
)


class PilotBarrierDecodeError(ValueError):
    """Raised when bytes do not encode one exact canonical barrier record."""


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotBarrierDecodeError(f"{name} contains missing or unknown fields")
    return value


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _record_data(value: PilotBarrierRecord) -> dict[str, object]:
    collector = value.collector_binding
    workload = value.workload_binding
    result = {
        "barrier_timeout_seconds": value.barrier_timeout_seconds,
        "collector_binding": None
        if collector is None
        else {
            "durable_context_sha256": collector.durable_context_sha256,
            "sensor_instance_id": collector.sensor_instance_id,
        },
        "created_at_utc": _timestamp(value.created_at_utc),
        "nonce": value.nonce,
        "record_type": value.record_type.value,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "subject": {
            "boot_id": value.subject.boot_id,
            "cgroup_id": value.subject.cgroup_id,
            "cgroup_path": value.subject.cgroup_path,
            "cluster_name": value.subject.cluster_name,
            "job_id": value.subject.job_id,
            "node_name": value.subject.node_name,
            "pid": value.subject.pid,
            "process_start_ticks": value.subject.process_start_ticks,
            "step_id": value.subject.step_id,
        },
        "workload_binding": None
        if workload is None
        else {
            "command_argv": list(workload.command_argv),
            "sif_sha256": workload.sif_sha256,
        },
        "writer": {
            "boot_id": value.writer.boot_id,
            "host_name": value.writer.host_name,
            "pid": value.writer.pid,
            "process_start_ticks": value.writer.process_start_ticks,
            "role": value.writer.role.value,
        },
    }
    if value.schema_version == PILOT_BARRIER_SCHEMA_V02:
        result["sensor_bindings"] = [
            {
                "channel": item.channel,
                "durable_context_sha256": item.durable_context_sha256,
                "sensor_instance_id": item.sensor_instance_id,
            }
            for item in value.sensor_bindings
        ]
    return result


def encode_pilot_barrier_record(value: PilotBarrierRecord) -> bytes:
    if not isinstance(value, PilotBarrierRecord):
        raise TypeError("value must be a PilotBarrierRecord")
    return (
        json.dumps(
            _record_data(value),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _timestamp_value(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise PilotBarrierDecodeError("created_at_utc must be canonical UTC")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise PilotBarrierDecodeError("invalid created_at_utc") from exc
    if _timestamp(parsed) != value:
        raise PilotBarrierDecodeError("created_at_utc is not canonical")
    return parsed


def _decode(value: object) -> PilotBarrierRecord:
    if not isinstance(value, Mapping):
        raise PilotBarrierDecodeError("barrier record is invalid")
    schema_version = value.get("schema_version")
    fields = {
        "barrier_timeout_seconds", "collector_binding", "created_at_utc", "nonce",
        "record_type", "run_id", "schema_version", "subject", "workload_binding",
        "writer",
    }
    if schema_version == PILOT_BARRIER_SCHEMA_V02:
        fields.add("sensor_bindings")
    item = _exact(
        value,
        fields,
        "barrier record",
    )
    writer = _exact(
        item["writer"],
        {"boot_id", "host_name", "pid", "process_start_ticks", "role"},
        "writer",
    )
    subject = _exact(
        item["subject"],
        {
            "boot_id",
            "cgroup_id",
            "cgroup_path",
            "cluster_name",
            "job_id",
            "node_name",
            "pid",
            "process_start_ticks",
            "step_id",
        },
        "subject",
    )

    collector_data = item["collector_binding"]
    collector = None
    if collector_data is not None:
        collector_item = _exact(
            collector_data,
            {"durable_context_sha256", "sensor_instance_id"},
            "collector binding",
        )
        collector = BarrierCollectorBinding(
            sensor_instance_id=collector_item["sensor_instance_id"],
            durable_context_sha256=collector_item["durable_context_sha256"],
        )

    workload_data = item["workload_binding"]
    workload = None
    if workload_data is not None:
        workload_item = _exact(
            workload_data,
            {"command_argv", "sif_sha256"},
            "workload binding",
        )
        argv = workload_item["command_argv"]
        if not isinstance(argv, list):
            raise PilotBarrierDecodeError("command_argv must be an array")
        workload = BarrierWorkloadBinding(
            sif_sha256=workload_item["sif_sha256"],
            command_argv=tuple(argv),
        )

    sensor_bindings = ()
    if schema_version == PILOT_BARRIER_SCHEMA_V02:
        raw_bindings = item["sensor_bindings"]
        if not isinstance(raw_bindings, list):
            raise PilotBarrierDecodeError("sensor_bindings must be an array")
        decoded_bindings = tuple(
            _exact(
                raw_binding,
                {"channel", "durable_context_sha256", "sensor_instance_id"},
                "sensor binding",
            )
            for raw_binding in raw_bindings
        )
        sensor_bindings = tuple(
            BarrierSensorBinding(
                channel=binding["channel"],
                sensor_instance_id=binding["sensor_instance_id"],
                durable_context_sha256=binding["durable_context_sha256"],
            )
            for binding in decoded_bindings
        )

    try:
        return PilotBarrierRecord(
            run_id=item["run_id"],
            nonce=item["nonce"],
            record_type=BarrierRecordType(item["record_type"]),
            created_at_utc=_timestamp_value(item["created_at_utc"]),
            writer=BarrierWriterIdentity(
                role=BarrierWriterRole(writer["role"]),
                host_name=writer["host_name"],
                boot_id=writer["boot_id"],
                pid=writer["pid"],
                process_start_ticks=writer["process_start_ticks"],
            ),
            subject=BarrierSubjectIdentity(
                cluster_name=subject["cluster_name"],
                job_id=subject["job_id"],
                step_id=subject["step_id"],
                node_name=subject["node_name"],
                boot_id=subject["boot_id"],
                pid=subject["pid"],
                process_start_ticks=subject["process_start_ticks"],
                cgroup_path=subject["cgroup_path"],
                cgroup_id=subject["cgroup_id"],
            ),
            collector_binding=collector,
            workload_binding=workload,
            sensor_bindings=sensor_bindings,
            barrier_timeout_seconds=item["barrier_timeout_seconds"],
            schema_version=item["schema_version"],
        )
    except (PilotBarrierValidationError, TypeError, ValueError) as exc:
        raise PilotBarrierDecodeError("invalid barrier record") from exc


def decode_pilot_barrier_record(payload: bytes) -> PilotBarrierRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotBarrierDecodeError("invalid barrier JSON") from exc
    record = _decode(value)
    if encode_pilot_barrier_record(record) != payload:
        raise PilotBarrierDecodeError("barrier JSON is not canonical")
    return record
