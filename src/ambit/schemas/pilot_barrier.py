"""Typed coordination records for the deterministic identity pilot."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath


PILOT_BARRIER_SCHEMA_V01 = "ambit.pilot-barrier/v0.1"
PILOT_BARRIER_SCHEMA_V02 = "ambit.pilot-barrier/v0.2"
PILOT_BARRIER_TIMEOUT_SECONDS_V01 = 120

_BOOT_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotBarrierValidationError(ValueError):
    """Raised when a coordination record violates the frozen protocol."""


class BarrierRecordType(str, enum.Enum):
    JOB_READY = "job-ready"
    JOB_RELEASE = "job-release"
    STEP_READY = "step-ready"
    WORKLOAD_RELEASE = "workload-release"


class BarrierWriterRole(str, enum.Enum):
    BATCH_GATE = "batch-gate"
    STEP_GATE = "step-gate"
    ADMIN_HARNESS = "admin-harness"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value:
        raise PilotBarrierValidationError(f"{field} must be non-empty text")


def _positive_integer(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotBarrierValidationError(f"{field} must be a positive integer")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise PilotBarrierValidationError(
            f"{field} must be a lowercase SHA-256 digest"
        )


def _boot_id(value: object, field: str) -> None:
    if not isinstance(value, str) or not _BOOT_ID_RE.fullmatch(value):
        raise PilotBarrierValidationError(f"{field} must be a canonical boot ID")


@dataclass(frozen=True)
class BarrierWriterIdentity:
    role: BarrierWriterRole
    host_name: str
    boot_id: str
    pid: int
    process_start_ticks: int

    def __post_init__(self) -> None:
        if not isinstance(self.role, BarrierWriterRole):
            raise PilotBarrierValidationError("invalid writer role")
        _text(self.host_name, "writer.host_name")
        _boot_id(self.boot_id, "writer.boot_id")
        _positive_integer(self.pid, "writer.pid")
        _positive_integer(
            self.process_start_ticks,
            "writer.process_start_ticks",
        )


@dataclass(frozen=True)
class BarrierSubjectIdentity:
    cluster_name: str
    job_id: int
    step_id: str | None
    node_name: str
    boot_id: str
    pid: int
    process_start_ticks: int
    cgroup_path: str
    cgroup_id: int

    def __post_init__(self) -> None:
        _text(self.cluster_name, "subject.cluster_name")
        _positive_integer(self.job_id, "subject.job_id")
        if self.step_id is not None:
            _text(self.step_id, "subject.step_id")
            if not self.step_id.startswith(f"{self.job_id}."):
                raise PilotBarrierValidationError(
                    "subject.step_id must belong to subject.job_id"
                )
        _text(self.node_name, "subject.node_name")
        _boot_id(self.boot_id, "subject.boot_id")
        _positive_integer(self.pid, "subject.pid")
        _positive_integer(
            self.process_start_ticks,
            "subject.process_start_ticks",
        )
        _text(self.cgroup_path, "subject.cgroup_path")
        path = PurePosixPath(self.cgroup_path)
        if (
            not self.cgroup_path.startswith("/")
            or self.cgroup_path == "/"
            or ".." in path.parts
        ):
            raise PilotBarrierValidationError(
                "subject.cgroup_path must be a non-root absolute path without '..'"
            )
        _positive_integer(self.cgroup_id, "subject.cgroup_id")


@dataclass(frozen=True)
class BarrierCollectorBinding:
    sensor_instance_id: str
    durable_context_sha256: str

    def __post_init__(self) -> None:
        _text(self.sensor_instance_id, "collector.sensor_instance_id")
        _digest(
            self.durable_context_sha256,
            "collector.durable_context_sha256",
        )


@dataclass(frozen=True)
class BarrierSensorBinding:
    channel: str
    sensor_instance_id: str
    durable_context_sha256: str

    def __post_init__(self) -> None:
        if self.channel not in {"filesystem", "process-lifecycle"}:
            raise PilotBarrierValidationError("sensor channel is invalid for pilot v0.2")
        _text(self.sensor_instance_id, "sensor.sensor_instance_id")
        _digest(self.durable_context_sha256, "sensor.durable_context_sha256")


@dataclass(frozen=True)
class BarrierWorkloadBinding:
    sif_sha256: str
    command_argv: tuple[str, ...]

    def __post_init__(self) -> None:
        _digest(self.sif_sha256, "workload.sif_sha256")
        if (
            not isinstance(self.command_argv, tuple)
            or not self.command_argv
            or any(not isinstance(value, str) or not value for value in self.command_argv)
        ):
            raise PilotBarrierValidationError(
                "workload.command_argv must be a non-empty tuple of non-empty text"
            )


@dataclass(frozen=True)
class PilotBarrierRecord:
    run_id: str
    nonce: str
    record_type: BarrierRecordType
    created_at_utc: datetime
    writer: BarrierWriterIdentity
    subject: BarrierSubjectIdentity
    collector_binding: BarrierCollectorBinding | None = None
    workload_binding: BarrierWorkloadBinding | None = None
    sensor_bindings: tuple[BarrierSensorBinding, ...] = ()
    barrier_timeout_seconds: int = PILOT_BARRIER_TIMEOUT_SECONDS_V01
    schema_version: str = PILOT_BARRIER_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID_RE.fullmatch(self.run_id):
            raise PilotBarrierValidationError("run_id is not a safe canonical ID")
        if not isinstance(self.nonce, str) or not _SHA256_RE.fullmatch(self.nonce):
            raise PilotBarrierValidationError(
                "nonce must be 64 lowercase hexadecimal characters"
            )
        if not isinstance(self.record_type, BarrierRecordType):
            raise PilotBarrierValidationError("invalid record_type")
        if self.schema_version not in {
            PILOT_BARRIER_SCHEMA_V01,
            PILOT_BARRIER_SCHEMA_V02,
        }:
            raise PilotBarrierValidationError("unsupported schema_version")
        if (
            type(self.barrier_timeout_seconds) is not int
            or self.barrier_timeout_seconds
            != PILOT_BARRIER_TIMEOUT_SECONDS_V01
        ):
            raise PilotBarrierValidationError(
                "barrier_timeout_seconds must match the frozen protocol"
            )
        if not isinstance(self.created_at_utc, datetime):
            raise PilotBarrierValidationError("created_at_utc must be a datetime")
        if (
            self.created_at_utc.tzinfo is None
            or self.created_at_utc.utcoffset() != timezone.utc.utcoffset(None)
        ):
            raise PilotBarrierValidationError("created_at_utc must be UTC")
        if not isinstance(self.writer, BarrierWriterIdentity):
            raise PilotBarrierValidationError("writer must be a writer identity")
        if not isinstance(self.subject, BarrierSubjectIdentity):
            raise PilotBarrierValidationError("subject must be a subject identity")
        if self.collector_binding is not None and not isinstance(
            self.collector_binding, BarrierCollectorBinding
        ):
            raise PilotBarrierValidationError("invalid collector_binding")
        if self.workload_binding is not None and not isinstance(
            self.workload_binding, BarrierWorkloadBinding
        ):
            raise PilotBarrierValidationError("invalid workload_binding")
        if (
            not isinstance(self.sensor_bindings, tuple)
            or any(not isinstance(item, BarrierSensorBinding) for item in self.sensor_bindings)
        ):
            raise PilotBarrierValidationError("invalid sensor_bindings")
        self._validate_record_shape()

    def _validate_record_shape(self) -> None:
        expected_role = {
            BarrierRecordType.JOB_READY: BarrierWriterRole.BATCH_GATE,
            BarrierRecordType.JOB_RELEASE: BarrierWriterRole.ADMIN_HARNESS,
            BarrierRecordType.STEP_READY: BarrierWriterRole.STEP_GATE,
            BarrierRecordType.WORKLOAD_RELEASE: BarrierWriterRole.ADMIN_HARNESS,
        }[self.record_type]
        if self.writer.role is not expected_role:
            raise PilotBarrierValidationError(
                "writer role does not match record type"
            )

        is_step = self.record_type in (
            BarrierRecordType.STEP_READY,
            BarrierRecordType.WORKLOAD_RELEASE,
        )
        if is_step != (self.subject.step_id is not None):
            raise PilotBarrierValidationError(
                "step records require a step identity and job records forbid it"
            )

        requires_collector = self.record_type is BarrierRecordType.JOB_RELEASE
        if requires_collector != (self.collector_binding is not None):
            raise PilotBarrierValidationError(
                "only job-release requires a collector binding"
            )
        requires_workload = (
            self.record_type is BarrierRecordType.WORKLOAD_RELEASE
        )
        if requires_workload != (self.workload_binding is not None):
            raise PilotBarrierValidationError(
                "only workload-release requires a workload binding"
            )
        if self.schema_version == PILOT_BARRIER_SCHEMA_V01:
            if self.sensor_bindings:
                raise PilotBarrierValidationError("v0.1 forbids sensor_bindings")
            return
        if self.record_type is not BarrierRecordType.JOB_RELEASE:
            raise PilotBarrierValidationError(
                "v0.2 is defined only for dual-sensor job-release"
            )
        expected_channels = ("filesystem", "process-lifecycle")
        channels = tuple(item.channel for item in self.sensor_bindings)
        if channels != expected_channels:
            raise PilotBarrierValidationError(
                "v0.2 job-release requires the exact RC1 sensor bindings"
            )
        process = self.sensor_bindings[1]
        if (
            self.collector_binding is None
            or process.sensor_instance_id
            != self.collector_binding.sensor_instance_id
            or process.durable_context_sha256
            != self.collector_binding.durable_context_sha256
        ):
            raise PilotBarrierValidationError(
                "v0.2 process sensor binding disagrees with collector_binding"
            )
