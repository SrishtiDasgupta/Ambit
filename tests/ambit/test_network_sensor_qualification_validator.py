from __future__ import annotations

from dataclasses import replace

from src.ambit.network_sensor_qualification_validator import (
    _DNS_PROFILES,
    _SOCKET_PROFILES,
    validate_network_qualification_cell as _validate_network_qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationDisposition,
    NetworkQualificationDnsTruth,
    NetworkQualificationProfile,
    NetworkQualificationSocketTruth,
    NetworkQualificationTopologyEvidence,
    NetworkQualificationWorkloadResult,
    build_network_qualification_matrix,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkTransport,
    NetworkUnixAddressType,
)
from tests.ambit.test_network_sensor_records import connect_event, context, health
from tests.ambit.test_jsonl_network_sensor_records import resolution_event


def selected(profile: NetworkQualificationProfile):
    return next(cell for cell in build_network_qualification_matrix() if cell.profile is profile)


def test_every_frozen_profile_has_an_explicit_validator_branch() -> None:
    assert _SOCKET_PROFILES | _DNS_PROFILES | {
        NetworkQualificationProfile.INTERRUPTED_INFLIGHT
    } == set(NetworkQualificationProfile)
    assert not (_SOCKET_PROFILES & _DNS_PROFILES)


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


def topology(
    cell,
    workload: NetworkQualificationWorkloadResult | None,
) -> NetworkQualificationTopologyEvidence:
    context_record = cell_context(cell)
    if workload is None:
        workload_cgroup_id = context_record.target_cgroup_id
        workload_namespace_inode = 4_026_532_000
    elif workload.socket_truth:
        workload_cgroup_id = workload.socket_truth[0].cgroup_id
        workload_namespace_inode = workload.socket_truth[0].network_namespace_inode
    else:
        workload_cgroup_id = workload.dns_truth[0].cgroup_id
        workload_namespace_inode = workload.dns_truth[0].network_namespace_inode
    if cell.profile is NetworkQualificationProfile.DESCENDANT_SCOPE:
        workload_path = f"{context_record.target_cgroup_path}/worker"
        if workload_cgroup_id == context_record.target_cgroup_id:
            workload_cgroup_id += 1
    elif cell.profile is NetworkQualificationProfile.OUTSIDE_SCOPE:
        workload_path = "/system.slice/ambit-outside.scope"
    else:
        workload_path = context_record.target_cgroup_path
    host_namespace_inode = (
        workload_namespace_inode - 1
        if cell.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
        else workload_namespace_inode
    )
    return NetworkQualificationTopologyEvidence(
        cell_id=cell.cell_id,
        profile=cell.profile,
        target_cgroup_id=context_record.target_cgroup_id,
        target_cgroup_path=context_record.target_cgroup_path,
        workload_cgroup_id=workload_cgroup_id,
        workload_cgroup_path=workload_path,
        host_network_namespace_inode=host_namespace_inode,
        workload_network_namespace_inode=workload_namespace_inode,
    )


def validate_network_qualification_cell(cell, records, workload):
    return _validate_network_qualification_cell(
        cell,
        records,
        workload,
        topology(cell, workload),
    )


def workload_for_events(
    profile: NetworkQualificationProfile,
    events: tuple,
    *,
    attempts: int = 1,
) -> NetworkQualificationWorkloadResult:
    return NetworkQualificationWorkloadResult(
        profile=profile,
        attempts=attempts,
        completed=attempts,
        mismatched=0,
        socket_truth=tuple(
            replace(truth(event), ordinal=index)
            for index, event in enumerate(events, 1)
        ),
        dns_truth=(),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )


def stream_for_events(cell, events: tuple):
    sequenced = tuple(
        replace(
            event,
            common=replace(event.common, sequence=index, boot_ns=110 + index),
        )
        for index, event in enumerate(events, 1)
    )
    count = len(sequenced)
    terminal = replace(
        health(),
        boot_ns=1_000,
        socket_entries_observed=count,
        socket_exits_observed=count,
        events_submitted=count,
        userspace_events_received=count,
        events_written=count,
    )
    return (
        cell_context(cell),
        health(NetworkSensorStatus.STARTED),
        *sequenced,
        terminal,
    ), sequenced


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
    outside = replace(
        connect_event(),
        common=replace(connect_event().common, cgroup_id=43),
    )
    result = validate_network_qualification_cell(
        cell,
        records,
        workload(cell.profile, outside),
    )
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


def test_ipv6_profile_rejects_ipv4_truth_even_when_sensor_matches() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS)
    result = validate_network_qualification_cell(
        cell,
        stream(cell),
        workload(cell.profile),
    )
    assert result.disposition is NetworkQualificationDisposition.FAIL
    assert result.failures == ("profile-endpoint-mismatch",)


def test_refused_profile_requires_failed_connect_truth() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV4_TCP_REFUSED)
    result = validate_network_qualification_cell(
        cell,
        stream(cell),
        workload(cell.profile),
    )
    assert result.failures == ("profile-outcome-mismatch",)


def test_descendant_scope_requires_a_non_target_cgroup() -> None:
    cell = selected(NetworkQualificationProfile.DESCENDANT_SCOPE)
    result = validate_network_qualification_cell(
        cell,
        stream(cell),
        workload(cell.profile),
    )
    assert result.failures == (
        "profile-scope-mismatch",
        "topology-workload-identity-mismatch",
    )


def test_missing_topology_evidence_fails_closed() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS)
    result = _validate_network_qualification_cell(
        cell,
        stream(cell),
        workload(cell.profile),
    )
    assert result.disposition is NetworkQualificationDisposition.FAIL
    assert result.failures == ("topology-evidence-missing",)


def test_fd_reuse_requires_one_descriptor_to_name_distinct_sockets() -> None:
    cell = selected(NetworkQualificationProfile.FD_REUSE)
    base = truth()
    repeated = tuple(replace(base, ordinal=index) for index in range(1, 65))
    declared = replace(
        workload(cell.profile),
        attempts=64,
        completed=64,
        socket_truth=repeated,
    )
    records = (
        cell_context(cell),
        health(NetworkSensorStatus.STARTED),
        *(
            replace(
                connect_event(),
                common=replace(connect_event().common, sequence=index),
            )
            for index in range(1, 65)
        ),
        replace(
            health(),
            socket_entries_observed=64,
            socket_exits_observed=64,
            events_submitted=64,
            userspace_events_received=64,
            events_written=64,
        ),
    )
    result = validate_network_qualification_cell(cell, records, declared)
    assert result.failures == ("profile-socket-identity-mismatch",)


def test_valid_ipv6_connect_profile_passes_profile_semantics() -> None:
    cell = selected(NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS)
    ipv6 = replace(
        connect_event(),
        local_endpoint=NetworkSocketEndpoint(
            NetworkAddressFamily.IPV6,
            NetworkTransport.TCP,
            b"2001:db8::1",
            40000,
            None,
            False,
        ),
        remote_endpoint=NetworkSocketEndpoint(
            NetworkAddressFamily.IPV6,
            NetworkTransport.TCP,
            b"2001:db8::2",
            443,
            None,
            False,
        ),
    )
    result = validate_network_qualification_cell(
        cell,
        stream(cell, ipv6),
        workload(cell.profile, ipv6),
    )
    assert result.disposition is NetworkQualificationDisposition.PASS


def test_dns_profile_outcome_and_answer_shape_are_enforced() -> None:
    cell = selected(NetworkQualificationProfile.DNS_NO_ANSWER)
    event = replace(
        resolution_event(),
        common=replace(resolution_event().common, sequence=1),
    )
    declared = NetworkQualificationWorkloadResult(
        profile=cell.profile,
        attempts=1,
        completed=1,
        mismatched=0,
        socket_truth=(),
        dns_truth=(
            NetworkQualificationDnsTruth(
                ordinal=1,
                cgroup_id=event.common.cgroup_id,
                network_namespace_inode=event.common.network_namespace_inode,
                pid=event.common.pid,
                tgid=event.common.tgid,
                query_name=event.query_name,
                outcome=NetworkOperationOutcome.SUCCEEDED,
                resolver_code=0,
                answers=event.answers,
                query_truncated=False,
                answers_truncated=False,
            ),
        ),
        started_monotonic_ns=100,
        finished_monotonic_ns=200,
    )
    terminal = replace(
        health(),
        socket_entries_observed=0,
        socket_exits_observed=0,
        name_queries_observed=1,
    )
    result = validate_network_qualification_cell(
        cell,
        (cell_context(cell), health(NetworkSensorStatus.STARTED), event, terminal),
        declared,
    )
    assert result.failures == ("profile-dns-answer-mismatch",)


def test_bind_listen_accept_and_shutdown_profiles_freeze_operation_sets() -> None:
    base = connect_event()
    bind = replace(base, operation=NetworkOperation.BIND, remote_endpoint=None)
    listen = replace(base, operation=NetworkOperation.LISTEN, remote_endpoint=None)
    accept = replace(base, operation=NetworkOperation.ACCEPT)
    shutdown = replace(base, operation=NetworkOperation.SHUTDOWN)

    cases = (
        (NetworkQualificationProfile.BIND_IPV4_TCP_SUCCESS, (bind,)),
        (
            NetworkQualificationProfile.LISTEN_ACCEPT_IPV4_TCP_SUCCESS,
            (bind, listen, accept),
        ),
        (
            NetworkQualificationProfile.SHUTDOWN_IPV4_TCP,
            (base, shutdown),
        ),
    )
    for profile, events in cases:
        cell = selected(profile)
        records, sequenced = stream_for_events(cell, events)
        result = validate_network_qualification_cell(
            cell,
            records,
            workload_for_events(profile, sequenced),
        )
        assert result.disposition is NetworkQualificationDisposition.PASS


def test_udp_transfer_requires_send_receive_and_positive_byte_counts() -> None:
    cell = selected(NetworkQualificationProfile.TRANSFER_IPV4_UDP)
    local = NetworkSocketEndpoint(
        NetworkAddressFamily.IPV4,
        NetworkTransport.UDP,
        b"127.0.0.1",
        40000,
        None,
        False,
    )
    remote = replace(local, port=40001)
    bind = replace(
        connect_event(),
        operation=NetworkOperation.BIND,
        local_endpoint=local,
        remote_endpoint=None,
    )
    send = replace(
        connect_event(),
        operation=NetworkOperation.SEND,
        local_endpoint=local,
        remote_endpoint=remote,
        bytes_transferred=8,
    )
    receive = replace(send, operation=NetworkOperation.RECEIVE)
    records, sequenced = stream_for_events(cell, (bind, send, receive))
    result = validate_network_qualification_cell(
        cell,
        records,
        workload_for_events(cell.profile, sequenced),
    )
    assert result.disposition is NetworkQualificationDisposition.PASS


def test_unix_truncation_profile_requires_a_truncated_unix_endpoint() -> None:
    cell = selected(NetworkQualificationProfile.UNIX_ADDRESS_TRUNCATION)
    local = NetworkSocketEndpoint(
        NetworkAddressFamily.UNIX,
        NetworkTransport.UNIX_STREAM,
        b"",
        None,
        NetworkUnixAddressType.UNNAMED,
        False,
    )
    remote = NetworkSocketEndpoint(
        NetworkAddressFamily.UNIX,
        NetworkTransport.UNIX_STREAM,
        b"/tmp/ambit-socket",
        None,
        NetworkUnixAddressType.PATHNAME,
        True,
    )
    event = replace(connect_event(), local_endpoint=local, remote_endpoint=remote)
    result = validate_network_qualification_cell(
        cell,
        stream(cell, event),
        workload(cell.profile, event),
    )
    assert result.disposition is NetworkQualificationDisposition.PASS
