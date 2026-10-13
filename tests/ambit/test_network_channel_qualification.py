from __future__ import annotations

import json
from dataclasses import replace

from src.ambit.network_channel_qualification import (
    NetworkChannelQualificationDisposition,
    NetworkChannelQualificationWorkload,
    decode_network_channel_qualification_workload,
    validate_network_channel_qualification,
)
from src.ambit.network_channel_runtime import NetworkChannelDnsSubject
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
    NetworkSensorHealth,
    NetworkSensorScopeMatch,
    NetworkSensorStatus,
    NetworkSocketEndpoint,
    NetworkSocketEvent,
    NetworkTransport,
)
from tests.ambit.test_network_sensor_records import common, context, health


def subject() -> NetworkChannelDnsSubject:
    return NetworkChannelDnsSubject(
        1001, 1001, 39200065, 39200065, "worker", 4026532000, 5353, 999
    )


def workload() -> NetworkChannelQualificationWorkload:
    return NetworkChannelQualificationWorkload(
        42, 55, 39, 5353, 9001, 4026532000, 1001, 8443, 9002, 1001
    )


def endpoint(transport: NetworkTransport, port: int) -> NetworkSocketEndpoint:
    return NetworkSocketEndpoint(
        NetworkAddressFamily.IPV4,
        transport,
        b"127.0.0.1",
        port,
        None,
        False,
    )


def stream() -> tuple[object, ...]:
    source_context = replace(context(), scope_match=NetworkSensorScopeMatch.EXACT)
    events = []
    for sequence, operation, cookie, transport, port, count in (
        (1, NetworkOperation.SEND, 9001, NetworkTransport.UDP, 5353, 39),
        (2, NetworkOperation.RECEIVE, 9001, NetworkTransport.UDP, 5353, 55),
        (3, NetworkOperation.CONNECT, 9002, NetworkTransport.TCP, 8443, None),
        (4, NetworkOperation.SHUTDOWN, 9002, NetworkTransport.TCP, 8443, None),
    ):
        events.append(
            NetworkSocketEvent(
                replace(common(sequence), boot_ns=110 + sequence),
                3 if cookie == 9001 else 4,
                cookie,
                operation,
                NetworkOperationOutcome.SUCCEEDED,
                0,
                None,
                endpoint(transport, port),
                count,
                "qualification",
            )
        )
    events.append(
        NetworkNameResolutionEvent(
            replace(common(5), boot_ns=120),
            b"production.ambit.test",
            NetworkOperationOutcome.SUCCEEDED,
            0,
            (NetworkResolvedAddress(NetworkAddressFamily.IPV4, b"127.0.0.1"),),
            "controlled-dns",
            False,
            False,
        )
    )
    terminal = NetworkSensorHealth(
        source_context.sensor_instance_id,
        NetworkSensorStatus.STOPPED,
        200,
        4,
        4,
        0,
        1,
        5,
        0,
        5,
        0,
        5,
        0,
        None,
    )
    return (source_context, health(NetworkSensorStatus.STARTED), *events, terminal)


def test_combined_qualification_requires_all_five_truth_bound_events() -> None:
    result = validate_network_channel_qualification(stream(), workload(), subject())

    assert result.disposition is NetworkChannelQualificationDisposition.PASS
    assert result.failures == ()
    assert result.observed_events == 5


def test_socket_cookie_disagreement_fails_without_discarding_other_evidence() -> None:
    records = list(stream())
    records[2] = replace(records[2], socket_cookie=9999)

    result = validate_network_channel_qualification(
        tuple(records), workload(), subject()
    )

    assert result.disposition is NetworkChannelQualificationDisposition.FAIL
    assert result.failures == ("send-truth-mismatch",)
    assert result.observed_events == 5


def test_workload_truth_decoder_requires_canonical_exact_fields() -> None:
    value = {
        "schema_version": workload().schema_version,
        "cgroup_id": 42,
        "dns_bytes_received": 55,
        "dns_bytes_sent": 39,
        "dns_port": 5353,
        "dns_socket_cookie": 9001,
        "network_namespace_inode": 4026532000,
        "pid": 1001,
        "tcp_port": 8443,
        "tcp_socket_cookie": 9002,
        "tgid": 1001,
    }
    payload = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()

    assert decode_network_channel_qualification_workload(payload) == workload()
