from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemAccessMode,
    FilesystemEventCommon,
    FilesystemObjectIdentity,
    FilesystemObjectReference,
    FilesystemOperation,
    FilesystemOperationEvent,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemReferenceRole,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecordValidationError,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
    FilesystemSensorStatus,
)


NOW = datetime(2026, 10, 8, tzinfo=timezone.utc)
SHA = "a" * 64


def context() -> FilesystemSensorContext:
    return FilesystemSensorContext(
        sensor_instance_id="filesystem-sensor:00000000-0000-4000-8000-000000000001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        collector_pid=123,
        collector_euid=0,
        boot_id="00000000-0000-4000-8000-000000000002",
        sensor_name="ambit-filesystem-sensor",
        sensor_version="0.1",
        sensor_binary_sha256=SHA,
        kernel_release="5.15.0-194-generic",
        btf_sha256=SHA,
        capture_contract="ambit.filesystem-capture/v0.1",
        scope_type=FilesystemSensorScopeType.CGROUP_V2,
        scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_buffer_capacity_bytes=262_144,
        drain_interval_microseconds=100_000,
        maximum_path_bytes=4_096,
        target_cgroup_id=42,
        target_cgroup_path="/system.slice/slurmstepd.scope/job_1",
        started_at_utc=NOW,
        started_boot_ns=100,
    )


def common() -> FilesystemEventCommon:
    return FilesystemEventCommon(
        sensor_instance_id=context().sensor_instance_id,
        sequence=1,
        boot_ns=110,
        cpu=0,
        cgroup_id=42,
        pid=1001,
        tgid=1001,
        uid=39200065,
        gid=39200065,
        comm=b"worker",
    )


def absolute_path(value: bytes = b"/scratch/input.csv") -> FilesystemPathObservation:
    return FilesystemPathObservation(
        resolution=FilesystemPathResolution.KERNEL_ABSOLUTE,
        path=value,
        dirfd=None,
        truncated=False,
    )


def identity(inode: int = 99) -> FilesystemObjectIdentity:
    return FilesystemObjectIdentity(
        mount_namespace_inode=10,
        mount_id=20,
        device_major=8,
        device_minor=1,
        inode=inode,
    )


def target(
    value: bytes = b"/scratch/input.csv",
) -> FilesystemObjectReference:
    return FilesystemObjectReference(
        role=FilesystemReferenceRole.TARGET,
        path=absolute_path(value),
        object_identity=identity(),
    )


def open_event() -> FilesystemOperationEvent:
    return FilesystemOperationEvent(
        common=common(),
        operation=FilesystemOperation.OPEN,
        outcome=FilesystemOperationOutcome.SUCCEEDED,
        errno=0,
        references=(target(),),
        access_modes=(FilesystemAccessMode.READ,),
        bytes_transferred=None,
        source="security_file_open",
    )


def health(
    status: FilesystemSensorStatus = FilesystemSensorStatus.STOPPED,
) -> FilesystemSensorHealth:
    count = 0 if status is FilesystemSensorStatus.STARTED else 1
    return FilesystemSensorHealth(
        sensor_instance_id=context().sensor_instance_id,
        status=status,
        boot_ns=100 if status is FilesystemSensorStatus.STARTED else 200,
        syscall_entries_observed=count,
        objects_enriched=count,
        syscall_exits_observed=count,
        kernel_operations_observed=count,
        ring_events_submitted=count,
        ring_reservation_failures=0,
        userspace_events_received=count,
        abi_records_rejected=0,
        events_written=count,
        userspace_write_failures=0,
        pending_misses=0,
        pending_update_failures=0,
        error_code=None,
    )


def test_context_freezes_scope_transport_and_path_capacity() -> None:
    value = context()
    assert value.capture_contract == "ambit.filesystem-capture/v0.1"
    assert value.maximum_path_bytes == 4_096
    with pytest.raises(FilesystemSensorRecordValidationError, match="power of two"):
        replace(value, ring_buffer_capacity_bytes=100_000)
    with pytest.raises(FilesystemSensorRecordValidationError, match="canonical"):
        replace(value, target_cgroup_path="/job/../outside")


def test_clean_terminal_health_requires_complete_kernel_joins() -> None:
    with pytest.raises(FilesystemSensorRecordValidationError, match="join its exit"):
        replace(health(), syscall_exits_observed=0)
    with pytest.raises(FilesystemSensorRecordValidationError, match="pending-map"):
        replace(health(), pending_misses=1)


def test_paths_are_bytes_and_resolution_is_explicit() -> None:
    non_utf8 = absolute_path(b"/scratch/\xff-secret")
    assert non_utf8.path == b"/scratch/\xff-secret"

    relative = FilesystemPathObservation(
        FilesystemPathResolution.USER_RELATIVE,
        b"inputs/data.csv",
        -100,
        False,
    )
    assert relative.dirfd == -100

    descriptor = FilesystemPathObservation(
        FilesystemPathResolution.DESCRIPTOR_ONLY,
        None,
        7,
        False,
    )
    assert descriptor.path is None

    with pytest.raises(FilesystemSensorRecordValidationError, match="absolute"):
        replace(non_utf8, path=b"relative")
    with pytest.raises(FilesystemSensorRecordValidationError, match="dirfd"):
        replace(relative, dirfd=None)
    with pytest.raises(FilesystemSensorRecordValidationError, match="path"):
        replace(descriptor, path=b"/invented")


def test_path_is_not_the_same_as_kernel_object_identity() -> None:
    reference = target()
    assert reference.path.path == b"/scratch/input.csv"
    assert reference.object_identity.inode == 99
    assert reference.object_identity.mount_namespace_inode == 10

    path_only = replace(reference, object_identity=None)
    assert path_only.object_identity is None

    unavailable = FilesystemPathObservation(
        FilesystemPathResolution.UNAVAILABLE,
        None,
        None,
        False,
    )
    unavailable_reference = replace(reference, path=unavailable, object_identity=None)
    successful = replace(open_event(), references=(unavailable_reference,))
    assert successful.outcome is FilesystemOperationOutcome.SUCCEEDED
    assert successful.references[0].object_identity is None
    assert successful.references[0].path.resolution is FilesystemPathResolution.UNAVAILABLE
    failed_attempt = replace(
        open_event(),
        outcome=FilesystemOperationOutcome.FAILED,
        errno=14,
        references=(unavailable_reference,),
    )
    assert failed_attempt.references[0].path.resolution is FilesystemPathResolution.UNAVAILABLE


def test_open_requires_one_target_and_explicit_access() -> None:
    value = open_event()
    assert value.references[0].role is FilesystemReferenceRole.TARGET
    with pytest.raises(FilesystemSensorRecordValidationError, match="access"):
        replace(value, access_modes=())
    with pytest.raises(FilesystemSensorRecordValidationError, match="roles"):
        replace(value, references=(replace(target(), role=FilesystemReferenceRole.SOURCE),))


def test_open_access_modes_reject_impossible_combinations() -> None:
    value = open_event()
    with pytest.raises(FilesystemSensorRecordValidationError, match="path-reference"):
        replace(
            value,
            access_modes=(
                FilesystemAccessMode.PATH_REFERENCE,
                FilesystemAccessMode.READ,
            ),
        )
    with pytest.raises(FilesystemSensorRecordValidationError, match="append"):
        replace(value, access_modes=(FilesystemAccessMode.READ, FilesystemAccessMode.APPEND))
    # O_EXCL without O_CREAT is a valid observed Linux request (for example a
    # block-device open); observing the flag must not invent a creation request.
    observed = replace(value, access_modes=(FilesystemAccessMode.WRITE, FilesystemAccessMode.EXCLUSIVE))
    assert FilesystemAccessMode.CREATE not in observed.access_modes


@pytest.mark.parametrize(
    ("operation", "roles"),
    [
        (
            FilesystemOperation.RENAME,
            (FilesystemReferenceRole.SOURCE, FilesystemReferenceRole.DESTINATION),
        ),
        (
            FilesystemOperation.CREATE_HARD_LINK,
            (FilesystemReferenceRole.EXISTING, FilesystemReferenceRole.NEW_LINK),
        ),
        (
            FilesystemOperation.CREATE_SYMBOLIC_LINK,
            (FilesystemReferenceRole.LINK_TARGET, FilesystemReferenceRole.NEW_LINK),
        ),
    ],
)
def test_two_object_operations_require_exact_distinct_roles(
    operation: FilesystemOperation,
    roles: tuple[FilesystemReferenceRole, FilesystemReferenceRole],
) -> None:
    refs = (
        replace(target(b"/scratch/old"), role=roles[0]),
        replace(
            target(b"/scratch/new"),
            role=roles[1],
            object_identity=identity(100),
        ),
    )
    value = replace(open_event(), operation=operation, references=refs, access_modes=())
    assert {item.role for item in value.references} == set(roles)
    with pytest.raises(FilesystemSensorRecordValidationError, match="roles"):
        replace(value, references=(refs[0], refs[0]))


def test_read_and_write_success_record_exact_transferred_bytes() -> None:
    for operation in (
        FilesystemOperation.READ_CONTENT,
        FilesystemOperation.WRITE_CONTENT,
    ):
        value = replace(
            open_event(),
            operation=operation,
            access_modes=(),
            bytes_transferred=0,
        )
        assert value.bytes_transferred == 0
        with pytest.raises(FilesystemSensorRecordValidationError, match="bytes"):
            replace(value, bytes_transferred=None)


def test_failed_or_denied_operations_never_claim_transferred_bytes() -> None:
    denied = replace(
        open_event(),
        outcome=FilesystemOperationOutcome.DENIED,
        errno=13,
    )
    assert denied.errno == 13
    with pytest.raises(FilesystemSensorRecordValidationError, match="errno"):
        replace(denied, errno=0)
    with pytest.raises(FilesystemSensorRecordValidationError, match="bytes"):
        replace(
            denied,
            operation=FilesystemOperation.READ_CONTENT,
            access_modes=(),
            bytes_transferred=1,
        )
    with pytest.raises(FilesystemSensorRecordValidationError, match="permission"):
        replace(denied, errno=2)


def test_success_and_failure_result_codes_are_consistent() -> None:
    value = open_event()
    with pytest.raises(FilesystemSensorRecordValidationError, match="errno"):
        replace(value, errno=2)
    failed = replace(value, outcome=FilesystemOperationOutcome.FAILED, errno=2)
    assert failed.errno == 2


def test_health_exposes_each_loss_boundary_and_failure_reason() -> None:
    value = health()
    assert value.kernel_operations_observed == value.events_written == 1
    with pytest.raises(FilesystemSensorRecordValidationError, match="error_code"):
        replace(value, error_code="unexpected")

    failed = replace(
        value,
        status=FilesystemSensorStatus.FAILED,
        ring_reservation_failures=1,
        ring_events_submitted=0,
        userspace_events_received=0,
        events_written=0,
        error_code="ring-reservation-loss",
    )
    assert failed.error_code == "ring-reservation-loss"
    with pytest.raises(FilesystemSensorRecordValidationError, match="error_code"):
        replace(failed, error_code=None)


def test_health_counter_order_cannot_hide_loss() -> None:
    value = health()
    with pytest.raises(FilesystemSensorRecordValidationError, match="kernel"):
        replace(value, kernel_operations_observed=0)
    with pytest.raises(FilesystemSensorRecordValidationError, match="submitted"):
        replace(value, ring_events_submitted=0)
    with pytest.raises(FilesystemSensorRecordValidationError, match="received"):
        replace(value, userspace_events_received=0)
    with pytest.raises(FilesystemSensorRecordValidationError, match="written"):
        replace(value, events_written=0)
