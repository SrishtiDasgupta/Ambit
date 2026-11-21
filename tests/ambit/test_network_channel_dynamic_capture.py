from dataclasses import replace

import pytest

from src.ambit.network_channel_capture import NetworkChannelComponentRole as Role
from src.ambit.network_channel_dynamic_capture import (
    DynamicNetworkComponent, build_dynamic_network_capture,
)
from src.ambit.schemas.network_sensor_records import NetworkSensorStatus
from tests.ambit.test_network_channel_capture import components
from tests.ambit.test_network_dns_dynamic_capture import raw_pair, raw_record, terminal
from tests.ambit.test_network_sensor_records import context


def sources():
    base = replace(context(), started_boot_ns=1, target_cgroup_id=42)
    sockets = tuple(DynamicNetworkComponent(item.role,
        replace(base, sensor_instance_id=f"socket-{index}"),
        item.raw_payload, item.terminal_payload) for index, item in enumerate(components()[:2]))
    return sockets + (DynamicNetworkComponent(Role.DNS,
        replace(base, sensor_instance_id="dynamic-dns"), raw_pair(), terminal()),)


def test_requires_all_producers_and_preserves_original_sources_and_sequences():
    original = sources()
    result = build_dynamic_network_capture(original)
    assert result.source_clean
    assert result.sources == tuple(sorted(original, key=lambda item: item.role.value))
    assert result.failed_roles == ()
    assert len(result.events) == 3
    assert len(result.dns.query_attempts) == 1
    assert result.dns.terminal_payload == original[2].terminal_payload
    assert [item.event.common.boot_ns for item in result.events] == [20, 40, 100]
    assert all(item.event.common.sequence == 1 for item in result.events)
    assert build_dynamic_network_capture(tuple(reversed(original))) == result
    for incomplete in (original[:2], original + original[:1], original[:2] + original[:1]):
        with pytest.raises(ValueError, match="component set"):
            build_dynamic_network_capture(incomplete)


@pytest.mark.parametrize("field,value", [
    ("boot_id", "11111111-1111-4111-8111-111111111111"),
    ("node_name", "different-node"), ("cluster_name", "different-cluster"),
    ("target_cgroup_id", 99), ("target_cgroup_path", "/different"),
    ("collector_euid", 1000),
])
def test_rejects_cross_host_scope_or_untrusted_collector(field, value):
    inputs = list(sources())
    inputs[2] = replace(inputs[2], context=replace(inputs[2].context, **{field: value}))
    with pytest.raises(ValueError, match="context"):
        build_dynamic_network_capture(tuple(inputs))


def test_pending_dns_attempt_is_retained_without_inventing_a_resolution():
    inputs = list(sources())
    inputs[2] = replace(inputs[2], raw_payload=raw_record(kind=3), terminal_payload=terminal(
        disposition="detected-incomplete", responses_observed=0, pending_queries=1,
        ring_events_submitted=1, userspace_events_received=1, events_written=1, runtime_status=12))
    result = build_dynamic_network_capture(tuple(inputs))
    assert not result.source_clean and result.failed_roles == (Role.DNS,)
    assert result.dns.status is NetworkSensorStatus.FAILED
    assert len(result.dns.query_attempts) == 1 and not result.dns.events
    assert len(result.events) == 2


def test_socket_loss_cannot_be_hidden_by_clean_dns():
    from tests.ambit.test_network_connect_qualification_capture import terminal as socket_terminal
    inputs = list(sources())
    inputs[0] = replace(inputs[0], terminal_payload=socket_terminal(
        disposition="detected-incomplete", pending_misses=1))
    result = build_dynamic_network_capture(tuple(inputs))
    assert not result.source_clean
    assert result.failed_roles == (Role.SOCKET_LIFECYCLE_TRANSFER,)
    assert result.dns.status is NetworkSensorStatus.STOPPED


def test_unmatched_connect_exits_preserve_other_dynamic_sources():
    from tests.ambit.test_network_connect_qualification_capture import terminal as socket_terminal
    inputs = list(sources())
    index = next(i for i, source in enumerate(inputs) if source.role is Role.SOCKET_CONNECT_SHUTDOWN)
    inputs[index] = replace(inputs[index], terminal_payload=socket_terminal(
        disposition="detected-incomplete", pending_misses=2, syscall_entries_observed=3,
        syscall_exits_observed=3, kernel_operations_observed=3))
    result = build_dynamic_network_capture(tuple(inputs))
    assert result.failed_roles == (Role.SOCKET_CONNECT_SHUTDOWN,)
    assert dict(result.socket_terminals)[Role.SOCKET_CONNECT_SHUTDOWN].unmatched_socket_exits == 2
    assert result.dns.status is NetworkSensorStatus.STOPPED
    assert len(result.events) == 3


def test_old_dns_terminal_is_not_accepted_as_dynamic_dns():
    inputs = list(sources())
    inputs[2] = replace(inputs[2], terminal_payload=components()[2].terminal_payload)
    with pytest.raises(ValueError):
        build_dynamic_network_capture(tuple(inputs))


def test_duplicate_producer_instance_and_wrong_socket_role_are_rejected():
    inputs = list(sources())
    inputs[1] = replace(inputs[1], context=inputs[0].context)
    with pytest.raises(ValueError, match="instance"):
        build_dynamic_network_capture(tuple(inputs))
    inputs = list(sources())
    inputs[0], inputs[1] = replace(inputs[1], role=Role.SOCKET_LIFECYCLE_TRANSFER), replace(
        inputs[0], role=Role.SOCKET_CONNECT_SHUTDOWN)
    with pytest.raises(ValueError, match="operation"):
        build_dynamic_network_capture(tuple(inputs))
