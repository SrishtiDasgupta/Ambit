from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.network_channel_capture import (
    NetworkChannelCaptureError,
    NetworkChannelComponent,
    NetworkChannelComponentRole,
    build_production_network_channel_stream,
)
from src.ambit.network_socket_operation_v03 import (
    encode_network_socket_operation_record_v03,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkSensorStatus,
    NetworkSocketEvent,
)
from tests.ambit.test_network_connect_qualification_capture import terminal
from tests.ambit.test_network_dns_calibration_capture import (
    raw_record as dns_raw_record,
)
from tests.ambit.test_network_sensor_records import context
from tests.ambit.test_network_socket_operation_v03 import ipv4, record


def dns_terminal(**changes: object) -> bytes:
    import json

    value: dict[str, object] = {
        "abi_records_rejected": 0,
        "disposition": "clean",
        "events_written": 1,
        "pending_misses": 0,
        "pending_queries": 0,
        "pending_update_failures": 0,
        "queries_observed": 1,
        "responses_observed": 1,
        "ring_events_submitted": 1,
        "ring_reservation_failures": 0,
        "runtime_status": 0,
        "schema_version": "ambit.network-dns-collector-terminal/v0.1",
        "userspace_events_received": 1,
        "userspace_write_failures": 0,
    }
    value.update(changes)
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def components() -> tuple[NetworkChannelComponent, ...]:
    lifecycle = record(
        entry_boot_ns=10,
        exit_boot_ns=20,
        cgroup_id=42,
        operation=NetworkOperation.BIND,
        local_endpoint=ipv4(41000),
        remote_endpoint=None,
    )
    connect = record(
        entry_boot_ns=30,
        exit_boot_ns=40,
        cgroup_id=42,
        operation=NetworkOperation.CONNECT,
        remote_endpoint=ipv4(41001),
        socket_cookie=51,
    )
    return (
        NetworkChannelComponent(
            NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER,
            encode_network_socket_operation_record_v03(lifecycle),
            terminal(),
        ),
        NetworkChannelComponent(
            NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN,
            encode_network_socket_operation_record_v03(connect),
            terminal(),
        ),
        NetworkChannelComponent(
            NetworkChannelComponentRole.DNS,
            dns_raw_record(),
            dns_terminal(),
        ),
    )


def test_production_channel_merges_exact_component_set_and_resequences() -> None:
    source_context = replace(
        context(),
        sensor_name="ambit-network-channel",
        sensor_version="1.0",
        target_cgroup_id=42,
        started_boot_ns=1,
    )

    stream = build_production_network_channel_stream(source_context, components())

    events = stream[2:-1]
    assert [item.common.sequence for item in events] == [1, 2, 3]
    assert [item.common.boot_ns for item in events] == [20, 40, 200]
    assert sum(isinstance(item, NetworkSocketEvent) for item in events) == 2
    assert sum(isinstance(item, NetworkNameResolutionEvent) for item in events) == 1
    terminal_health = stream[-1]
    assert terminal_health.status is NetworkSensorStatus.STOPPED
    assert terminal_health.socket_entries_observed == 2
    assert terminal_health.socket_exits_observed == 2
    assert terminal_health.name_queries_observed == 1
    assert terminal_health.events_written == 3


def test_production_channel_propagates_component_loss_as_failed_health() -> None:
    changed = list(components())
    changed[1] = replace(
        changed[1],
        terminal_payload=terminal(
            disposition="detected-incomplete",
            pending_misses=1,
        ),
    )
    stream = build_production_network_channel_stream(
        replace(context(), target_cgroup_id=42, started_boot_ns=1),
        tuple(changed),
    )

    assert stream[-1].status is NetworkSensorStatus.FAILED
    assert stream[-1].error_code == "component-incomplete:socket-connect-shutdown"


def test_production_channel_requires_every_nonoverlapping_component_once() -> None:
    with pytest.raises(NetworkChannelCaptureError, match="component set"):
        build_production_network_channel_stream(
            replace(context(), target_cgroup_id=42, started_boot_ns=1),
            components()[:-1],
        )
    with pytest.raises(NetworkChannelCaptureError, match="component set"):
        build_production_network_channel_stream(
            replace(context(), target_cgroup_id=42, started_boot_ns=1),
            components() + (components()[0],),
        )


def test_production_channel_rejects_operation_outside_component_role() -> None:
    duplicate = record(
        operation=NetworkOperation.CONNECT, socket_cookie=51, cgroup_id=42
    )
    raw = encode_network_socket_operation_record_v03(duplicate)
    source = list(components())
    source[0] = replace(source[0], raw_payload=raw)
    source[1] = replace(source[1], raw_payload=raw)

    with pytest.raises(NetworkChannelCaptureError, match="outside its role"):
        build_production_network_channel_stream(
            replace(context(), target_cgroup_id=42, started_boot_ns=1),
            tuple(source),
        )
