"""Independent semantic validator for one filesystem qualification cell."""

from __future__ import annotations

from .schemas.filesystem_sensor_qualification import (
    FilesystemQualificationCell,
    FilesystemQualificationDisposition,
    FilesystemQualificationProfile,
    FilesystemQualificationResult,
    FilesystemQualificationWorkloadResult,
)
from .schemas.filesystem_sensor_records import (
    FilesystemOperationEvent,
    FilesystemOperationOutcome,
    FilesystemPathResolution,
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorRecord,
    FilesystemSensorStatus,
)


def validate_filesystem_qualification_cell(
    cell: FilesystemQualificationCell,
    records: tuple[FilesystemSensorRecord, ...],
    workload: FilesystemQualificationWorkloadResult | None,
) -> FilesystemQualificationResult:
    """Validate already-decoded immutable evidence without repairing it."""

    failures: set[str] = set()
    if (
        not isinstance(records, tuple)
        or len(records) < 3
        or not isinstance(records[0], FilesystemSensorContext)
        or not isinstance(records[1], FilesystemSensorHealth)
        or not isinstance(records[-1], FilesystemSensorHealth)
    ):
        return FilesystemQualificationResult(
            cell_id=cell.cell_id,
            profile=cell.profile,
            disposition=FilesystemQualificationDisposition.UNQUALIFIED,
            observed_events=None,
            observed_tgids=None,
            observed_tids=None,
            terminal_status=None,
            failures=("stream-structure-invalid",),
        )
    context = records[0]
    started = records[1]
    terminal = records[-1]
    events = tuple(item for item in records[2:-1] if isinstance(item, FilesystemOperationEvent))
    if len(events) != len(records) - 3:
        failures.add("unexpected-record-type")
    if started.status is not FilesystemSensorStatus.STARTED:
        failures.add("started-health-missing")
    if context.scope_match is not cell.scope_match:
        failures.add("scope-mode-mismatch")
    if context.ring_buffer_capacity_bytes != cell.ring_capacity_bytes:
        failures.add("ring-capacity-mismatch")
    if context.drain_interval_microseconds != cell.drain_interval_microseconds:
        failures.add("drain-interval-mismatch")

    profile = cell.profile
    loss_expected = profile is FilesystemQualificationProfile.LOSS_SENTINEL
    interrupted = profile is FilesystemQualificationProfile.INTERRUPTED_INFLIGHT
    if interrupted:
        if workload is not None:
            failures.add("interrupted-workload-unexpectedly-completed")
    elif workload is None:
        failures.add("workload-result-missing")
    else:
        if workload.profile is not profile:
            failures.add("workload-profile-mismatch")
        if workload.attempts != cell.expected_attempts:
            failures.add("workload-attempt-count-mismatch")
        if workload.completed != workload.attempts or workload.mismatched != 0:
            failures.add("workload-incomplete")
    if loss_expected:
        if terminal.status is not FilesystemSensorStatus.FAILED:
            failures.add("loss-not-detected")
        if terminal.ring_reservation_failures < 1:
            failures.add("ring-loss-not-observed")
        if terminal.kernel_operations_observed != cell.expected_attempts:
            failures.add("kernel-attempt-count-mismatch")
    elif interrupted:
        if terminal.status is not FilesystemSensorStatus.FAILED:
            failures.add("interruption-not-detected")
        if terminal.syscall_entries_observed <= terminal.syscall_exits_observed - terminal.unadmitted_exits:
            failures.add("inflight-operation-not-observed")
    else:
        if terminal.status is not FilesystemSensorStatus.STOPPED:
            failures.add("terminal-health-not-clean")
        expected_events = (
            0
            if profile is FilesystemQualificationProfile.OUTSIDE_SCOPE
            else cell.expected_attempts
        )
        if len(events) != expected_events:
            failures.add("event-count-mismatch")

    if events and any(item.operation.value != "open" for item in events):
        failures.add("unexpected-operation-kind")
    if profile in {
        FilesystemQualificationProfile.EXISTING_SUCCESS,
        FilesystemQualificationProfile.LONG_PATH_TRUNCATION,
        FilesystemQualificationProfile.REPEATED_OPEN,
        FilesystemQualificationProfile.CONCURRENT_OPEN,
        FilesystemQualificationProfile.RAPID_THREAD_CHURN,
        FilesystemQualificationProfile.DESCENDANT_SCOPE,
    }:
        if any(item.outcome is not FilesystemOperationOutcome.SUCCEEDED for item in events):
            failures.add("successful-open-outcome-mismatch")
        if any(item.references[0].object_identity is None for item in events):
            failures.add("successful-open-object-identity-missing")
    elif profile is FilesystemQualificationProfile.MISSING_FAILURE:
        if len(events) == 1 and not (
            events[0].outcome is FilesystemOperationOutcome.FAILED
            and events[0].errno == 2
            and events[0].references[0].object_identity is None
        ):
            failures.add("missing-open-outcome-mismatch")
    elif profile is FilesystemQualificationProfile.PERMISSION_DENIED:
        if len(events) == 1 and events[0].outcome is not FilesystemOperationOutcome.DENIED:
            failures.add("denied-open-outcome-mismatch")

    if profile is FilesystemQualificationProfile.LONG_PATH_TRUNCATION and len(events) == 1:
        reference = events[0].references[0]
        if not reference.path.truncated:
            failures.add("path-truncation-not-observed")
        if reference.path.resolution not in {
            FilesystemPathResolution.USER_ABSOLUTE,
            FilesystemPathResolution.KERNEL_ABSOLUTE,
        }:
            failures.add("truncated-path-resolution-invalid")
    if profile is FilesystemQualificationProfile.CONCURRENT_OPEN and events:
        if len({item.common.pid for item in events}) < 2:
            failures.add("concurrency-not-observed")
    if profile is FilesystemQualificationProfile.RAPID_THREAD_CHURN and events:
        if len({item.common.pid for item in events}) < 2:
            failures.add("thread-churn-not-observed")
    if profile is FilesystemQualificationProfile.DESCENDANT_SCOPE and events:
        if any(item.common.cgroup_id == context.target_cgroup_id for item in events):
            failures.add("descendant-scope-not-observed")

    disposition = (
        FilesystemQualificationDisposition.PASS
        if not failures
        else FilesystemQualificationDisposition.FAIL
    )
    return FilesystemQualificationResult(
        cell_id=cell.cell_id,
        profile=cell.profile,
        disposition=disposition,
        observed_events=len(events),
        observed_tgids=len({item.common.tgid for item in events}),
        observed_tids=len({item.common.pid for item in events}),
        terminal_status=terminal.status.value,
        failures=tuple(sorted(failures)),
    )
