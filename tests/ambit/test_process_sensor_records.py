from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from typing import Callable

import pytest

from src.ambit.schemas.process_sensor_records import (
    PROCESS_SENSOR_SCHEMA_V01,
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorRecordValidationError,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)


SENSOR_ID = "process-sensor:292742ba-1227-4ef5-972e-12856c2032cd:1"
BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"
SHA_A = "a" * 64
SHA_B = "b" * 64
NOW = datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc)


def context(**changes: object) -> ProcessSensorContext:
    values: dict[str, object] = {
        "sensor_instance_id": SENSOR_ID,
        "cluster_name": "white-lion",
        "node_name": "white-lion-node3",
        "collector_pid": 2_401,
        "collector_euid": 0,
        "boot_id": BOOT_ID,
        "sensor_name": "ambit-process-lifecycle-sensor",
        "sensor_version": "0.1",
        "sensor_binary_sha256": SHA_A,
        "kernel_release": "5.15.0-194-generic",
        "btf_sha256": SHA_B,
        "scope_type": ProcessSensorScopeType.CGROUP_V2,
        "scope_match": ProcessSensorScopeMatch.EXACT,
        "ring_buffer_capacity_bytes": 1 << 20,
        "drain_interval_microseconds": 10_000,
        "target_cgroup_id": 4_182,
        "target_cgroup_path": (
            "/system.slice/slurmstepd.scope/job_14109/step_0"
        ),
        "started_at_utc": NOW,
        "started_boot_ns": 123_456_789,
    }
    values.update(changes)
    return ProcessSensorContext(**values)  # type: ignore[arg-type]


def common(**changes: object) -> ProcessEventCommon:
    values: dict[str, object] = {
        "sensor_instance_id": SENSOR_ID,
        "sequence": 1,
        "boot_ns": 123_456_999,
        "cpu": 1,
        "cgroup_id": 4_182,
        "pid": 1_260,
        "tgid": 1_260,
        "uid": 1_001,
        "gid": 1_001,
        "comm": b"worker",
    }
    values.update(changes)
    return ProcessEventCommon(**values)  # type: ignore[arg-type]


def test_schema_version_is_frozen() -> None:
    assert PROCESS_SENSOR_SCHEMA_V01 == "ambit.process-lifecycle-sensor/v0.1"


def test_context_retains_exact_host_boot_binary_kernel_and_btf_identity() -> None:
    value = context()

    assert value.schema_version == PROCESS_SENSOR_SCHEMA_V01
    assert value.cluster_name == "white-lion"
    assert value.node_name == "white-lion-node3"
    assert value.collector_pid == 2_401
    assert value.collector_euid == 0
    assert value.boot_id == BOOT_ID
    assert value.sensor_binary_sha256 == SHA_A
    assert value.kernel_release == "5.15.0-194-generic"
    assert value.btf_sha256 == SHA_B
    assert value.scope_type is ProcessSensorScopeType.CGROUP_V2
    assert value.scope_match is ProcessSensorScopeMatch.EXACT
    assert value.ring_buffer_capacity_bytes == 1 << 20
    assert value.drain_interval_microseconds == 10_000
    assert value.target_cgroup_id == 4_182
    assert value.target_cgroup_path.endswith("/job_14109/step_0")
    assert value.started_at_utc is NOW
    assert value.started_boot_ns == 123_456_789
    assert not hasattr(value, "machine_id")


@pytest.mark.parametrize(
    ("field", "bad_value", "message"),
    [
        ("sensor_instance_id", "", "sensor_instance_id"),
        ("cluster_name", "", "cluster_name"),
        ("node_name", "", "node_name"),
        ("collector_pid", 0, "collector_pid"),
        ("collector_pid", 1 << 32, "collector_pid"),
        ("collector_euid", -1, "collector_euid"),
        ("collector_euid", 1 << 32, "collector_euid"),
        ("boot_id", "not-a-uuid", "boot_id"),
        ("sensor_name", "", "sensor_name"),
        ("sensor_version", "", "sensor_version"),
        ("sensor_binary_sha256", "A" * 64, "SHA-256"),
        ("kernel_release", "", "kernel_release"),
        ("btf_sha256", "short", "SHA-256"),
        ("scope_type", "cgroup_v2", "scope_type"),
        ("scope_match", "exact", "scope_match"),
        ("ring_buffer_capacity_bytes", 0, "ring_buffer_capacity_bytes"),
        ("ring_buffer_capacity_bytes", 4_095, "ring_buffer_capacity_bytes"),
        ("ring_buffer_capacity_bytes", 12_288, "ring_buffer_capacity_bytes"),
        ("ring_buffer_capacity_bytes", 1 << 32, "ring_buffer_capacity_bytes"),
        ("drain_interval_microseconds", 0, "drain_interval_microseconds"),
        ("drain_interval_microseconds", 1_000_001, "drain_interval_microseconds"),
        ("drain_interval_microseconds", True, "drain_interval_microseconds"),
        ("target_cgroup_id", 0, "target_cgroup_id"),
        ("target_cgroup_id", 1 << 64, "target_cgroup_id"),
        ("target_cgroup_path", "relative/path", "target_cgroup_path"),
        ("target_cgroup_path", "/", "target_cgroup_path"),
        ("target_cgroup_path", "/job//step", "target_cgroup_path"),
        ("target_cgroup_path", "/job/../step", "target_cgroup_path"),
        ("target_cgroup_path", "/job/step/", "target_cgroup_path"),
        ("target_cgroup_path", "/job/\x00step", "target_cgroup_path"),
        ("started_boot_ns", -1, "started_boot_ns"),
        ("schema_version", "ambit.process-lifecycle-sensor/v0.2", "schema"),
    ],
)
def test_context_rejects_invalid_identity_or_version(
    field: str,
    bad_value: object,
    message: str,
) -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match=message):
        context(**{field: bad_value})


def test_context_requires_utc_start_time() -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match="UTC"):
        context(started_at_utc=datetime(2026, 10, 2, 10, 0))


def test_common_event_retains_exact_numeric_and_byte_observations() -> None:
    value = common(comm=b"\xffworker")

    assert value.comm == b"\xffworker"
    assert value.cgroup_id == 4_182
    assert value.pid == value.tgid == 1_260
    assert value.uid == value.gid == 1_001


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("sensor_instance_id", ""),
        ("sequence", 0),
        ("boot_ns", -1),
        ("cpu", -1),
        ("cgroup_id", -1),
        ("pid", 0),
        ("tgid", 0),
        ("uid", -1),
        ("gid", -1),
        ("comm", "worker"),
        ("comm", b""),
        ("comm", b"x" * 17),
    ],
)
def test_common_event_rejects_invalid_observations(
    field: str,
    bad_value: object,
) -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match=field):
        common(**{field: bad_value})


def test_fork_event_retains_tracepoint_fields_without_inference() -> None:
    payload = ForkEvent(
        parent_pid=1_200,
        child_pid=1_260,
        parent_comm=b"apptainer",
        child_comm=b"worker",
    )
    value = ProcessLifecycleEvent(
        common=common(),
        event_kind=ProcessEventKind.FORK,
        event=payload,
    )

    assert value.event is payload
    assert not hasattr(value, "canonical_child_identity")


def test_exec_event_preserves_old_pid_raw_filename_and_truncation() -> None:
    payload = ExecEvent(
        pid=1_260,
        old_pid=1_261,
        filename=b"/opt/invalid-utf8-\xff-worker",
        filename_truncated=True,
    )
    value = ProcessLifecycleEvent(
        common=common(),
        event_kind=ProcessEventKind.EXEC,
        event=payload,
    )

    assert value.event is payload
    assert payload.old_pid == 1_261
    assert payload.filename.endswith(b"\xff-worker")
    assert payload.filename_truncated is True
    assert not hasattr(payload, "resolved_executable")


def test_exit_event_contains_no_exit_code() -> None:
    payload = ExitEvent(pid=1_260, comm=b"worker", priority=120)
    value = ProcessLifecycleEvent(
        common=common(),
        event_kind=ProcessEventKind.EXIT,
        event=payload,
    )

    assert value.event is payload
    assert not hasattr(payload, "exit_code")


@pytest.mark.parametrize(
    ("event_kind", "event"),
    [
        (
            ProcessEventKind.FORK,
            ExecEvent(1, 1, b"/bin/true", False),
        ),
        (
            ProcessEventKind.EXEC,
            ExitEvent(1, b"true", 120),
        ),
        (
            ProcessEventKind.EXIT,
            ForkEvent(1, 2, b"parent", b"child"),
        ),
    ],
)
def test_event_kind_must_match_payload_type(
    event_kind: ProcessEventKind,
    event: object,
) -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match="event_kind"):
        ProcessLifecycleEvent(
            common=common(),
            event_kind=event_kind,
            event=event,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "factory",
    [
        lambda: ForkEvent(0, 2, b"parent", b"child"),
        lambda: ForkEvent(1, 0, b"parent", b"child"),
        lambda: ForkEvent(1, 2, b"", b"child"),
        lambda: ForkEvent(1, 2, b"parent", b"x" * 17),
        lambda: ExecEvent(0, 1, b"/bin/true", False),
        lambda: ExecEvent(1, 0, b"/bin/true", False),
        lambda: ExecEvent(1, 1, b"", False),
        lambda: ExitEvent(0, b"true", 120),
        lambda: ExitEvent(1, b"", 120),
    ],
)
def test_event_payloads_reject_invalid_tracepoint_values(
    factory: Callable[[], object],
) -> None:
    with pytest.raises(ProcessSensorRecordValidationError):
        factory()


def health(**changes: object) -> ProcessSensorHealth:
    values: dict[str, object] = {
        "sensor_instance_id": SENSOR_ID,
        "status": ProcessSensorStatus.COUNTER_SNAPSHOT,
        "boot_ns": 124_000_000,
        "kernel_events_observed": 12,
        "ring_events_submitted": 11,
        "ring_reservation_failures": 1,
        "userspace_events_received": 11,
        "abi_records_rejected": 0,
        "events_written": 10,
        "userspace_write_failures": 1,
        "error_code": None,
    }
    values.update(changes)
    return ProcessSensorHealth(**values)  # type: ignore[arg-type]


def test_health_retains_cumulative_loss_and_write_counters() -> None:
    value = health()

    assert value.kernel_events_observed == 12
    assert value.ring_events_submitted == 11
    assert value.ring_reservation_failures == 1
    assert value.userspace_events_received == 11
    assert value.abi_records_rejected == 0
    assert value.events_written == 10
    assert value.userspace_write_failures == 1


def test_started_health_requires_zero_counters_and_no_error() -> None:
    value = health(
        status=ProcessSensorStatus.STARTED,
        kernel_events_observed=0,
        ring_events_submitted=0,
        ring_reservation_failures=0,
        userspace_events_received=0,
        abi_records_rejected=0,
        events_written=0,
        userspace_write_failures=0,
    )
    assert value.status is ProcessSensorStatus.STARTED

    with pytest.raises(ProcessSensorRecordValidationError, match="started"):
        replace(value, kernel_events_observed=1)


def test_failed_health_requires_error_and_other_statuses_forbid_it() -> None:
    failed = health(
        status=ProcessSensorStatus.FAILED,
        error_code="ring-poll-failed",
    )
    assert failed.error_code == "ring-poll-failed"

    with pytest.raises(ProcessSensorRecordValidationError, match="error_code"):
        health(status=ProcessSensorStatus.FAILED)
    with pytest.raises(ProcessSensorRecordValidationError, match="error_code"):
        health(error_code="unexpected")


def test_terminal_health_requires_counter_conservation() -> None:
    stopped = health(
        status=ProcessSensorStatus.STOPPED,
        events_written=11,
        userspace_write_failures=0,
    )
    assert stopped.kernel_events_observed == (
        stopped.ring_events_submitted + stopped.ring_reservation_failures
    )

    with pytest.raises(ProcessSensorRecordValidationError, match="kernel events"):
        health(
            status=ProcessSensorStatus.STOPPED,
            kernel_events_observed=13,
            events_written=11,
            userspace_write_failures=0,
        )


def test_clean_stop_requires_complete_decode_and_delivery() -> None:
    clean = health(
        status=ProcessSensorStatus.STOPPED,
        events_written=11,
        userspace_write_failures=0,
    )
    assert clean.abi_records_rejected == 0

    with pytest.raises(ProcessSensorRecordValidationError, match="rejected"):
        replace(clean, abi_records_rejected=1)
    with pytest.raises(ProcessSensorRecordValidationError, match="write failures"):
        replace(clean, userspace_write_failures=1)
    with pytest.raises(ProcessSensorRecordValidationError, match="submitted"):
        replace(
            clean,
            ring_events_submitted=12,
            kernel_events_observed=13,
        )
    with pytest.raises(ProcessSensorRecordValidationError, match="written"):
        replace(clean, events_written=10)


def test_failed_health_can_report_rejected_abi_records() -> None:
    failed = health(
        status=ProcessSensorStatus.FAILED,
        abi_records_rejected=1,
        events_written=10,
        userspace_write_failures=0,
        error_code="abi-record-rejected",
    )

    assert failed.abi_records_rejected == 1


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("sensor_instance_id", ""),
        ("boot_ns", -1),
        ("kernel_events_observed", -1),
        ("ring_events_submitted", -1),
        ("ring_reservation_failures", -1),
        ("userspace_events_received", -1),
        ("abi_records_rejected", -1),
        ("events_written", -1),
        ("userspace_write_failures", -1),
    ],
)
def test_health_rejects_invalid_identity_timestamp_or_counter(
    field: str,
    bad_value: object,
) -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match=field):
        health(**{field: bad_value})


def test_health_rejects_impossible_counter_relationships() -> None:
    with pytest.raises(ProcessSensorRecordValidationError, match="received"):
        health(userspace_events_received=12)
    with pytest.raises(ProcessSensorRecordValidationError, match="written"):
        health(events_written=11, userspace_events_received=10)
    with pytest.raises(ProcessSensorRecordValidationError, match="rejected"):
        health(abi_records_rejected=2, events_written=10)


def test_values_are_immutable() -> None:
    value = ProcessLifecycleEvent(
        common=common(),
        event_kind=ProcessEventKind.EXIT,
        event=ExitEvent(1_260, b"worker", 120),
    )

    with pytest.raises(FrozenInstanceError):
        value.event_kind = ProcessEventKind.EXEC  # type: ignore[misc]
