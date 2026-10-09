from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.filesystem_sensor_qualification_validator import (
    validate_filesystem_qualification_cell,
)
from src.ambit.schemas.filesystem_sensor_qualification import (
    FilesystemQualificationCell,
    FilesystemQualificationDisposition,
    FilesystemQualificationProfile,
    FilesystemQualificationResult,
    FilesystemQualificationWorkloadResult,
    FilesystemQualificationValidationError,
    build_filesystem_qualification_matrix,
    qualify_filesystem_matrix,
)
from src.ambit.schemas.filesystem_sensor_records import (
    FilesystemObjectReference,
    FilesystemOperationOutcome,
    FilesystemPathObservation,
    FilesystemPathResolution,
    FilesystemSensorScopeMatch,
    FilesystemSensorStatus,
)
from tests.ambit.test_filesystem_sensor_records import (
    absolute_path,
    context,
    health,
    open_event,
)


def cell(
    profile: FilesystemQualificationProfile,
    *,
    attempts: int = 1,
    scope: FilesystemSensorScopeMatch = FilesystemSensorScopeMatch.EXACT,
    ring: int = 262_144,
    drain: int = 1_000,
) -> FilesystemQualificationCell:
    return FilesystemQualificationCell(
        cell_id=f"{profile.value}-r1",
        profile=profile,
        repeat=1,
        scope_match=scope,
        expected_attempts=attempts,
        ring_capacity_bytes=ring,
        drain_interval_microseconds=drain,
    )


def clean_records(
    selected: FilesystemQualificationCell,
    events=(),
):
    selected_context = replace(
        context(),
        scope_match=selected.scope_match,
        ring_buffer_capacity_bytes=selected.ring_capacity_bytes,
        drain_interval_microseconds=selected.drain_interval_microseconds,
    )
    count = len(events)
    terminal = replace(
        health(),
        syscall_entries_observed=count,
        objects_enriched=sum(
            item.references[0].object_identity is not None for item in events
        ),
        syscall_exits_observed=count,
        kernel_operations_observed=count,
        ring_events_submitted=count,
        userspace_events_received=count,
        events_written=count,
    )
    return (selected_context, health(FilesystemSensorStatus.STARTED), *events, terminal)


def workload(selected: FilesystemQualificationCell) -> FilesystemQualificationWorkloadResult:
    denied = (
        selected.expected_attempts
        if selected.profile is FilesystemQualificationProfile.PERMISSION_DENIED
        else 0
    )
    failed = (
        selected.expected_attempts
        if selected.profile is FilesystemQualificationProfile.MISSING_FAILURE
        else 0
    )
    return FilesystemQualificationWorkloadResult(
        profile=selected.profile,
        attempts=selected.expected_attempts,
        completed=selected.expected_attempts,
        succeeded=selected.expected_attempts - denied - failed,
        denied=denied,
        failed=failed,
        mismatched=0,
        pid=1234,
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )


def events(count: int, *, cgroup_id: int = 42, distinct_pids: bool = False):
    return tuple(
        replace(
            open_event(),
            common=replace(
                open_event().common,
                sequence=index,
                pid=1000 + index if distinct_pids else 1001,
                cgroup_id=cgroup_id,
            ),
        )
        for index in range(1, count + 1)
    )


def test_frozen_matrix_covers_positive_negative_scope_pressure_and_lifecycle() -> None:
    matrix = build_filesystem_qualification_matrix()

    assert len(matrix) == 29
    assert {item.profile for item in matrix} == set(FilesystemQualificationProfile)
    assert sum(item.profile is FilesystemQualificationProfile.LOSS_SENTINEL for item in matrix) == 1
    assert sum(
        item.profile is FilesystemQualificationProfile.INTERRUPTED_INFLIGHT
        for item in matrix
    ) == 1
    assert all(
        len([item for item in matrix if item.profile is profile]) == 3
        for profile in set(FilesystemQualificationProfile)
        - {
            FilesystemQualificationProfile.LOSS_SENTINEL,
            FilesystemQualificationProfile.INTERRUPTED_INFLIGHT,
        }
    )


def test_success_missing_denied_and_truncation_cells_are_semantically_checked() -> None:
    success = cell(FilesystemQualificationProfile.EXISTING_SUCCESS)
    assert validate_filesystem_qualification_cell(
        success, clean_records(success, events(1)), workload(success)
    ).disposition is FilesystemQualificationDisposition.PASS

    missing = cell(FilesystemQualificationProfile.MISSING_FAILURE)
    missing_reference = FilesystemObjectReference(
        role=open_event().references[0].role,
        path=absolute_path(b"/does/not/exist"),
        object_identity=None,
    )
    missing_event = replace(
        open_event(),
        outcome=FilesystemOperationOutcome.FAILED,
        errno=2,
        references=(missing_reference,),
    )
    assert validate_filesystem_qualification_cell(
        missing, clean_records(missing, (missing_event,)), workload(missing)
    ).disposition is FilesystemQualificationDisposition.PASS

    denied = cell(FilesystemQualificationProfile.PERMISSION_DENIED)
    denied_event = replace(
        open_event(), outcome=FilesystemOperationOutcome.DENIED, errno=13
    )
    assert validate_filesystem_qualification_cell(
        denied, clean_records(denied, (denied_event,)), workload(denied)
    ).disposition is FilesystemQualificationDisposition.PASS

    truncation = cell(FilesystemQualificationProfile.LONG_PATH_TRUNCATION)
    truncated_reference = replace(
        open_event().references[0],
        path=FilesystemPathObservation(
            resolution=FilesystemPathResolution.KERNEL_ABSOLUTE,
            path=b"/" + b"x" * 254,
            dirfd=None,
            truncated=True,
        ),
    )
    truncated_event = replace(open_event(), references=(truncated_reference,))
    assert validate_filesystem_qualification_cell(
        truncation, clean_records(truncation, (truncated_event,)), workload(truncation)
    ).disposition is FilesystemQualificationDisposition.PASS


def test_concurrency_descendant_and_outside_scope_require_observable_distinctions() -> None:
    concurrent = cell(
        FilesystemQualificationProfile.CONCURRENT_OPEN, attempts=4
    )
    assert validate_filesystem_qualification_cell(
        concurrent,
        clean_records(concurrent, events(4, distinct_pids=True)),
        workload(concurrent),
    ).disposition is FilesystemQualificationDisposition.PASS
    failed_concurrency = validate_filesystem_qualification_cell(
        concurrent,
        clean_records(concurrent, events(4, distinct_pids=False)),
        workload(concurrent),
    )
    assert failed_concurrency.failures == ("concurrency-not-observed",)

    descendant = cell(
        FilesystemQualificationProfile.DESCENDANT_SCOPE,
        scope=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
    )
    assert validate_filesystem_qualification_cell(
        descendant,
        clean_records(descendant, events(1, cgroup_id=99)),
        workload(descendant),
    ).disposition is FilesystemQualificationDisposition.PASS

    outside = cell(FilesystemQualificationProfile.OUTSIDE_SCOPE)
    assert validate_filesystem_qualification_cell(
        outside, clean_records(outside), workload(outside)
    ).disposition is FilesystemQualificationDisposition.PASS


def test_loss_and_inflight_interruption_must_be_detected_not_silently_clean() -> None:
    loss = cell(
        FilesystemQualificationProfile.LOSS_SENTINEL,
        attempts=16_384,
        ring=4_096,
        drain=1_000_000,
    )
    loss_context = replace(
        context(),
        scope_match=loss.scope_match,
        ring_buffer_capacity_bytes=loss.ring_capacity_bytes,
        drain_interval_microseconds=loss.drain_interval_microseconds,
    )
    loss_terminal = replace(
        health(),
        status=FilesystemSensorStatus.FAILED,
        syscall_entries_observed=16_384,
        objects_enriched=0,
        syscall_exits_observed=16_384,
        kernel_operations_observed=16_384,
        ring_events_submitted=10,
        ring_reservation_failures=16_374,
        userspace_events_received=10,
        events_written=10,
        error_code="collector-incomplete",
    )
    loss_records = (
        loss_context,
        health(FilesystemSensorStatus.STARTED),
        *events(10),
        loss_terminal,
    )
    assert validate_filesystem_qualification_cell(
        loss, loss_records, workload(loss)
    ).disposition is FilesystemQualificationDisposition.PASS

    interrupted = cell(FilesystemQualificationProfile.INTERRUPTED_INFLIGHT)
    interrupted_context = replace(
        context(),
        scope_match=interrupted.scope_match,
        ring_buffer_capacity_bytes=interrupted.ring_capacity_bytes,
        drain_interval_microseconds=interrupted.drain_interval_microseconds,
    )
    interrupted_terminal = replace(
        health(),
        status=FilesystemSensorStatus.FAILED,
        syscall_entries_observed=1,
        objects_enriched=0,
        syscall_exits_observed=0,
        kernel_operations_observed=0,
        ring_events_submitted=0,
        userspace_events_received=0,
        events_written=0,
        error_code="collector-incomplete",
    )
    assert validate_filesystem_qualification_cell(
        interrupted,
        (
            interrupted_context,
            health(FilesystemSensorStatus.STARTED),
            interrupted_terminal,
        ),
        None,
    ).disposition is FilesystemQualificationDisposition.PASS


def test_campaign_qualification_requires_every_frozen_cell_to_pass() -> None:
    matrix = build_filesystem_qualification_matrix()
    passing = tuple(
        FilesystemQualificationResult(
            cell_id=item.cell_id,
            profile=item.profile,
            disposition=FilesystemQualificationDisposition.PASS,
            observed_events=0,
            observed_tgids=0,
            observed_tids=0,
            terminal_status="stopped",
            failures=(),
        )
        for item in matrix
    )
    assert qualify_filesystem_matrix(matrix, passing) == ()

    failed = replace(
        passing[0],
        disposition=FilesystemQualificationDisposition.FAIL,
        failures=("event-count-mismatch",),
    )
    assert qualify_filesystem_matrix(matrix, (failed,) + passing[1:]) == (
        f"{failed.cell_id}-fail",
    )

    with pytest.raises(
        FilesystemQualificationValidationError, match="exactly one result"
    ):
        qualify_filesystem_matrix(matrix, passing[:-1])
