from __future__ import annotations

import json
import struct
from dataclasses import replace

import pytest

from src.ambit.network_dns_dynamic_capture import (
    DNS_DYNAMIC_RECORD_BYTES, build_dynamic_dns_capture, decode_dynamic_dns_records,
    project_dynamic_dns_record, terminal_fields,
)
from src.ambit.schemas.network_sensor_records import NetworkOperationOutcome, NetworkSensorStatus
from tests.ambit.test_network_dns_calibration_capture import query, response
from tests.ambit.test_network_sensor_records import context


def raw_record(*, pid=2001, cookie=301, kind=1, error=0, start=10, qtime=100, uid=1000, gid=1000, query_payload=None):
    request, reply, comm = query() if query_payload is None else query_payload, response() if kind == 1 else b"", b"dns-child"
    return struct.pack("<HHI7Q6I12H16s16s16s512s512s", 2, kind, DNS_DYNAMIC_RECORD_BYTES,
        qtime, qtime if kind == 3 else qtime + 100, 42, 4026531840, cookie, start, start, 1, 0 if kind == 3 else 2, pid, pid, uid, gid,
        len(request), len(reply), 0, 0, len(comm), 2, 40001 if kind in (1, 3) else 0, 53, 0x1234, error, 0, 0,
        b"\x7f\0\0\1".ljust(16, b"\0"), b"\x7f\0\0\x35".ljust(16, b"\0"), comm.ljust(16, b"\0"),
        request.ljust(512, b"\0"), reply.ljust(512, b"\0"))


def raw_pair():
    return raw_record(kind=3) + raw_record()


def terminal(*, count=1, failed=0, **changes):
    value = {field: 0 for field in terminal_fields()}
    value.update(schema_version="ambit.network-dns-dynamic-terminal/v0.2", disposition="clean",
        sender_calls_observed=count, sender_witnesses_created=count, sender_calls_failed=failed,
        queries_observed=count - failed, responses_observed=count - failed, ring_events_submitted=2 * count - failed,
        userspace_events_received=2 * count - failed, events_written=2 * count - failed)
    value.update(changes)
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def test_dynamic_subjects_keep_distinct_callers_with_the_same_transaction():
    records = decode_dynamic_dns_records(raw_record() + raw_record(pid=2002, cookie=302))
    events = [project_dynamic_dns_record(record, context().sensor_instance_id, i + 1) for i, record in enumerate(records)]
    assert [item.common.pid for item in events] == [2001, 2002]
    assert [item.socket_cookie for item in records] == [301, 302]
    assert [item.transaction_id for item in records] == [0x1234, 0x1234]
    assert all(item.common.boot_ns == 100 for item in events)  # Query actor's lifetime, not later response time.
    assert all(item.query_name == b"success.ambit.test" for item in events)


def test_clean_capture_requires_complete_exact_query_and_response_pairs():
    raw = raw_pair() + raw_record(pid=2002, cookie=302, kind=3) + raw_record(pid=2002, cookie=302)
    capture = build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw, terminal(count=2))
    assert capture.status is NetworkSensorStatus.STOPPED
    assert len(capture.query_attempts) == 2 and [event.common.pid for event in capture.events] == [2001, 2002]
    with pytest.raises(ValueError, match="clean"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_record(), terminal())


def test_same_wire_query_record_cannot_be_counted_twice():
    with pytest.raises(ValueError, match="duplicated"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_record(kind=3) * 2, terminal())


def test_failed_send_is_an_attempt_and_never_a_successful_wire_resolution():
    record = decode_dynamic_dns_records(raw_record(kind=2, error=13))[0]
    event = project_dynamic_dns_record(record, context().sensor_instance_id, 1)
    assert event.outcome is NetworkOperationOutcome.DENIED
    assert event.source == "socket-send-failed-dns-v02"
    assert event.answers == () and event.resolver_code == 13
    capture = build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_record(kind=2, error=13), terminal(failed=1))
    assert capture.status is NetworkSensorStatus.STOPPED


@pytest.mark.parametrize("field", ["sender_witness_misses", "sender_witness_conflicts", "sender_payload_mismatches",
    "unsupported_topology", "identity_read_failures", "ring_reservation_failures", "pending_misses", "pending_queries",
    "pending_callers", "pending_calls", "pending_update_failures", "abi_records_rejected", "userspace_write_failures"])
def test_actual_loss_and_unresolved_joins_cannot_be_relabelled_clean(field):
    with pytest.raises(ValueError, match="clean"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_pair(), terminal(**{field: 1}))
    capture = build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_pair(),
        terminal(disposition="detected-incomplete", runtime_status=12, **{field: 1}))
    assert capture.status is NetworkSensorStatus.FAILED
    assert json.loads(capture.terminal_payload)[field] == 1


def test_binary_rejects_zero_cookie_changed_transaction_and_partial_records():
    with pytest.raises(ValueError, match="identity"):
        decode_dynamic_dns_records(raw_record(cookie=0))
    with pytest.raises(ValueError, match="multiple"):
        decode_dynamic_dns_records(raw_record()[:-1])
    changed = bytearray(raw_record())
    changed[160] ^= 1  # First query payload byte, independently bound to transaction_id.
    with pytest.raises(ValueError, match="transaction"):
        decode_dynamic_dns_records(bytes(changed))


def test_packet_question_substitution_is_rejected():
    record = decode_dynamic_dns_records(raw_record())[0]
    with pytest.raises(ValueError, match="question"):
        project_dynamic_dns_record(replace(record, response_payload=record.response_payload.replace(b"success", b"foreign")), context().sensor_instance_id, 1)


def test_received_event_counts_and_clock_bounds_are_independent_of_declared_clean():
    with pytest.raises(ValueError, match="clean"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_pair(), terminal(events_written=0))
    with pytest.raises(ValueError, match="interval"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=101), raw_pair(), terminal())


def test_unanswered_query_keeps_observed_caller_bytes_without_inventing_an_outcome():
    capture = build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_record(kind=3),
        terminal(count=0, sender_calls_observed=1, sender_witnesses_created=1, queries_observed=1,
            ring_events_submitted=1, userspace_events_received=1, events_written=1,
            pending_queries=1, disposition="detected-incomplete", runtime_status=12))
    assert capture.events == () and capture.query_attempts[0].pid == 2001
    assert capture.status is NetworkSensorStatus.FAILED
    with pytest.raises(ValueError, match="no resolution"):
        project_dynamic_dns_record(capture.query_attempts[0], context().sensor_instance_id, 1)


def test_resolution_cannot_substitute_another_query_caller_after_resealing():
    with pytest.raises(ValueError, match="disagree"):
        build_dynamic_dns_capture(replace(context(), started_boot_ns=1), raw_record(kind=3, pid=2002) + raw_record(), terminal())


def test_dynamic_parser_supports_edns_without_changing_the_old_calibration_parser():
    from src.ambit.network_dns_dynamic_capture import parse_query, parse_response
    q = bytearray(query())
    q[11] = 1
    opt = b"\0\0\x29\x10\0\0\0\0\0\0\0"
    projected = parse_query(bytes(q) + opt)
    r = bytearray(response())
    r[11] = 1
    answers = parse_response(projected, bytes(r) + opt)
    assert answers.answers[0].address == b"192.0.2.10"


def test_dynamic_parser_joins_cname_chain_but_not_unrelated_answer_owners():
    from src.ambit.network_dns_dynamic_capture import parse_query, parse_response
    from tests.ambit.test_network_dns_calibration_capture import dns_name
    alias = dns_name("alias.ambit.test")
    cname = b"\xc0\x0c\0\5\0\1\0\0\0\1" + len(alias).to_bytes(2, "big") + alias
    address = alias + b"\0\1\0\1\0\0\0\1\0\4\xc0\0\2\x0a"
    header = response()[:6] + b"\0\2\0\0\0\0"
    projected = parse_response(parse_query(query()), header + query()[12:] + cname + address)
    assert projected.answers[0].address == b"192.0.2.10"
    foreign = dns_name("other.ambit.test") + address[len(alias):]
    result = parse_response(parse_query(query()), response()[:12] + query()[12:] + foreign)
    assert result.answers == ()


def test_dynamic_parser_retains_ipv6_addresses_and_any_query_answers():
    from src.ambit.network_dns_dynamic_capture import parse_query, parse_response
    question = query()[:-4] + b"\0\x1c\0\1"
    ipv6 = bytes.fromhex("20010db8000000000000000000000001")
    reply = response()[:12] + question[12:] + b"\xc0\x0c\0\x1c\0\1\0\0\0\1\0\x10" + ipv6
    assert parse_response(parse_query(question), reply).answers[0].address == b"2001:db8::1"
    question = query()[:-4] + b"\0\xff\0\1"
    reply = bytearray(response())
    reply[len(query()) - 4:len(query()) - 2] = b"\0\xff"
    assert parse_response(parse_query(question), bytes(reply)).answers[0].address == b"192.0.2.10"
