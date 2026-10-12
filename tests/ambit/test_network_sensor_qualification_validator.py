from __future__ import annotations

from dataclasses import replace

from src.ambit.network_sensor_qualification_validator import (
    validate_network_qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationDisposition,
    NetworkQualificationDnsTruth,
    NetworkQualificationProfile,
    NetworkQualificationSocketTruth,
    NetworkQualificationWorkloadResult,
    build_network_qualification_matrix,
)
from src.ambit.schemas.network_sensor_records import NetworkSensorStatus
from tests.ambit.test_network_sensor_records import connect_event, context, health
from tests.ambit.test_jsonl_network_sensor_records import resolution_event


def selected(profile: NetworkQualificationProfile):
    return next(cell for cell in build_network_qualification_matrix() if cell.profile is profile)


def truth(event=None) -> NetworkQualificationSocketTruth:
    event = connect_event() if event is None else event
    return NetworkQualificationSocketTruth(
        ordinal=1,
        cgroup_id=event.common.cgroup_id,
        network_namespace_inode=event.common.network_namespace_inode,
        pid=event.common.pid,
        tgid=event.common.tgid,
        socket_fd=event.socket_fd,
        socket_cookie=event.socket_cookie,
        operation=event.operation,
        outcome=event.outcome,
        result_code=event.errno,
        local_endpoint=event.local_endpoint,
        remote_endpoint=event.remote_endpoint,
        bytes_transferred=event.bytes_transferred,
    )


def workload(profile: NetworkQualificationProfile, event=None):
    return NetworkQualificationWorkloadResult(
        profile=profile,
        attempts=1,
        completed=1,
        mismatched=0,
        socket_truth=(truth(event),),
        dns_truth=(),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )


def cell_context(cell):
    return replace(
        context(),
        scope_match=cell.scope_match,
        ring_buffer_capacity_bytes=cell.ring_capacity_bytes,
        drain_interval_microseconds=cell.drain_interval_microseconds,
    )


def stream(cell, event=None):
    event = connect_event() if event is None else event
    return (cell_context(cell), health(NetworkSensorStatus.STARTED), event, health())


def test_successful_connect_requires_exact_independent_truth() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS)
    result = validate_network_qualification_cell(cell, stream(cell), workload(cell.profile))
    assert result.disposition is NetworkQualificationDisposition.PASS
    assert result.failures == ()

    changed = replace(
        connect_event(),
        remote_endpoint=replace(connect_event().remote_endpoint, port=444),
    )
    rejected = validate_network_qualification_cell(
        cell, stream(cell, changed), workload(cell.profile)
    )
    assert rejected.failures == ("workload-truth-mismatch",)


def test_outside_scope_requires_truth_but_forbids_sensor_events() -> None:
    cell = selected(NetworkQualificationProfile.OUTSIDE_SCOPE)
    empty_health = replace(
        health(),
        socket_entries_observed=0,
        socket_exits_observed=0,
        events_submitted=0,
        userspace_events_received=0,
        events_written=0,
    )
    records = (cell_context(cell), health(NetworkSensorStatus.STARTED), empty_health)
    result = validate_network_qualification_cell(cell, records, workload(cell.profile))
    assert result.disposition is NetworkQualificationDisposition.PASS


def test_loss_and_interruption_are_explicit_not_false_clean_results() -> None:
    loss = selected(NetworkQualificationProfile.LOSS_SENTINEL)
    failed_loss = replace(
        health(),
        status=NetworkSensorStatus.FAILED,
        socket_entries_observed=16_384,
        socket_exits_observed=16_384,
        events_submitted=0,
        ring_reservation_failures=16_384,
        userspace_events_received=0,
        events_written=0,
        error_code="ring-reservation-loss",
    )
    loss_workload = replace(
        workload(loss.profile),
        attempts=16_384,
        completed=16_384,
        socket_truth=tuple(replace(truth(), ordinal=index) for index in range(1, 16_385)),
    )
    loss_result = validate_network_qualification_cell(
        loss,
        (cell_context(loss), health(NetworkSensorStatus.STARTED), failed_loss),
        loss_workload,
    )
    assert loss_result.disposition is NetworkQualificationDisposition.PASS

    interrupted = selected(NetworkQualificationProfile.INTERRUPTED_INFLIGHT)
    failed_interrupted = replace(
        health(),
        status=NetworkSensorStatus.FAILED,
        socket_entries_observed=1,
        socket_exits_observed=0,
        pending_socket_operations=1,
        events_submitted=0,
        userspace_events_received=0,
        events_written=0,
        error_code="interrupted-inflight",
    )
    interrupted_result = validate_network_qualification_cell(
        interrupted,
        (cell_context(interrupted), health(NetworkSensorStatus.STARTED), failed_interrupted),
        None,
    )
    assert interrupted_result.disposition is NetworkQualificationDisposition.PASS


def test_dns_requires_exact_independent_resolution_truth() -> None:
    cell = selected(NetworkQualificationProfile.DNS_SUCCESS)
    event = replace(
        resolution_event(),
        common=replace(resolution_event().common, sequence=1),
    )
    dns_truth = NetworkQualificationDnsTruth(
        ordinal=1,
        cgroup_id=event.common.cgroup_id,
        network_namespace_inode=event.common.network_namespace_inode,
        pid=event.common.pid,
        tgid=event.common.tgid,
        query_name=event.query_name,
        outcome=event.outcome,
        resolver_code=event.resolver_code,
        answers=event.answers,
        query_truncated=event.query_truncated,
        answers_truncated=event.answers_truncated,
    )
    dns_workload = NetworkQualificationWorkloadResult(
        profile=cell.profile,
        attempts=1,
        completed=1,
        mismatched=0,
        socket_truth=(),
        dns_truth=(dns_truth,),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )
    terminal = replace(
        health(),
        socket_entries_observed=0,
        socket_exits_observed=0,
        name_queries_observed=1,
    )
    records = (
        cell_context(cell),
        health(NetworkSensorStatus.STARTED),
        event,
        terminal,
    )
    assert (
        validate_network_qualification_cell(cell, records, dns_workload).disposition
        is NetworkQualificationDisposition.PASS
    )

    changed = replace(event, query_name=b"changed.internal")
    rejected = validate_network_qualification_cell(
        cell,
        (records[0], records[1], changed, records[3]),
        dns_workload,
    )
    assert rejected.failures == ("workload-truth-mismatch",)


def test_unmapped_profile_fails_closed_even_when_truth_matches() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS)
    result = validate_network_qualification_cell(
        cell,
        stream(cell),
        workload(cell.profile),
    )
    assert result.disposition is NetworkQualificationDisposition.FAIL
    assert result.failures == ("profile-semantics-unimplemented",)
