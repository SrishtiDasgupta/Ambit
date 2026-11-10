"""Decode dynamic DNS caller/wire evidence without a configured process subject.

The v0.2 native producer supplies caller birth observations and exact socket/packet
joins. This adapter never invents them from a controller PID or command name.
"""

from __future__ import annotations

import ipaddress
import json
import struct
from dataclasses import dataclass

from .network_dns_packet_projection import DnsQueryV01, DnsResponseV01
from .schemas.network_sensor_records import (
    NetworkAddressFamily, NetworkEventCommon, NetworkNameResolutionEvent,
    NetworkOperationOutcome, NetworkResolvedAddress, NetworkSensorContext,
    NetworkSensorStatus, NetworkSensorScopeMatch,
)

DNS_DYNAMIC_RECORD_BYTES = 1184
_RECORD = struct.Struct("<HHI7Q6I12H16s16s16s512s512s")
_COUNTERS = ("sender_calls_observed", "sender_witnesses_created", "sender_calls_failed",
    "sender_witness_misses", "sender_witness_conflicts", "sender_payload_mismatches",
    "unsupported_topology", "identity_read_failures", "queries_observed", "responses_observed",
    "ring_events_submitted", "ring_reservation_failures", "pending_misses", "pending_update_failures",
    "pending_queries", "pending_callers", "pending_calls", "abi_records_rejected",
    "userspace_events_received", "events_written", "userspace_write_failures", "runtime_status")


def terminal_fields() -> tuple[str, ...]:
    """Return the closed accounting fields shared with the native collector."""
    return _COUNTERS


def _u16(packet: bytes, offset: int) -> int:
    if offset < 0 or offset + 2 > len(packet):
        raise ValueError("DNS field is truncated")
    return int.from_bytes(packet[offset:offset + 2], "big")


def _name(packet: bytes, offset: int) -> tuple[bytes, int]:
    labels, end, hops = [], None, 0
    while True:
        if offset >= len(packet):
            raise ValueError("DNS name is truncated")
        size = packet[offset]
        if size & 0xc0 == 0xc0:
            pointer = _u16(packet, offset) & 0x3fff
            if pointer >= offset or hops >= 16:
                raise ValueError("DNS compression pointer is invalid")
            end = offset + 2 if end is None else end
            offset, hops = pointer, hops + 1
            continue
        if size & 0xc0:
            raise ValueError("DNS label encoding is unsupported")
        offset += 1
        if not size:
            return b".".join(labels), offset if end is None else end
        label = packet[offset:offset + size]
        if len(label) != size or b"\0" in label or b"." in label:
            raise ValueError("DNS label is invalid")
        labels.append(label.lower())
        if sum(map(len, labels)) + len(labels) - 1 > 253:
            raise ValueError("DNS name exceeds the schema bound")
        offset += size


def _question(packet: bytes) -> tuple[DnsQueryV01, int, tuple[int, int, int]]:
    if not isinstance(packet, bytes) or len(packet) < 12 or _u16(packet, 4) != 1:
        raise ValueError("DNS requires one complete question")
    flags = _u16(packet, 2)
    if flags & 0x7800:
        raise ValueError("DNS opcode is unsupported")
    name, offset = _name(packet, 12)
    kind, classification = _u16(packet, offset), _u16(packet, offset + 2)
    if not name or not kind or classification != 1:
        raise ValueError("DNS question topology is unsupported")
    counts = (_u16(packet, 6), _u16(packet, 8), _u16(packet, 10))
    if sum(counts) > 128:
        raise ValueError("DNS resource count exceeds the bound")
    return DnsQueryV01(_u16(packet, 0), name, kind, classification, bool(flags & 0x200)), offset + 4, counts


def _rr(packet: bytes, offset: int) -> tuple[bytes, int, int, int, int, int]:
    name, offset = _name(packet, offset)
    kind, classification = _u16(packet, offset), _u16(packet, offset + 2)
    length = _u16(packet, offset + 8)
    data, end = offset + 10, offset + 10 + length
    if end > len(packet):
        raise ValueError("DNS resource data is truncated")
    ttl = int.from_bytes(packet[offset + 4:offset + 8], "big")
    return name, kind, classification, ttl, data, end


def parse_query(packet: bytes) -> DnsQueryV01:
    """Parse a bounded ordinary query, including an optional EDNS OPT record."""
    query, offset, counts = _question(packet)
    if _u16(packet, 2) & 0x800f or counts[:2] != (0, 0) or counts[2] > 1:
        raise ValueError("DNS query sections or flags are unsupported")
    if counts[2]:
        name, kind, _classification, ttl, _data, offset = _rr(packet, offset)
        if name or kind != 41 or ttl >> 16:
            raise ValueError("DNS query OPT record is invalid")
    if offset != len(packet):
        raise ValueError("DNS query has trailing bytes")
    return query


def parse_response(query: DnsQueryV01, packet: bytes) -> DnsResponseV01:
    """Check the complete question and project only answer addresses in its chain."""
    question, offset, counts = _question(packet)
    if question.transaction_id != query.transaction_id:
        raise ValueError("DNS response transaction disagrees")
    if (question.query_name, question.query_type, question.query_class) != (query.query_name, query.query_type, query.query_class):
        raise ValueError("DNS response question disagrees")
    if not _u16(packet, 2) & 0x8000:
        raise ValueError("DNS response QR flag is invalid")
    aliases, addresses, extended_rcode, opts = {}, [], 0, 0
    for section, count in enumerate(counts):
        for _ in range(count):
            owner, kind, classification, ttl, data, end = _rr(packet, offset)
            if kind == 41:
                opts += 1
                if section != 2 or owner or opts > 1 or (ttl >> 16) & 0xff:
                    raise ValueError("DNS response OPT record is invalid")
                extended_rcode = ttl >> 24
            elif section == 0 and classification == 1:
                if kind == 5:
                    target, consumed = _name(packet, data)
                    if consumed != end or not target or (owner in aliases and aliases[owner] != target):
                        raise ValueError("DNS alias is ambiguous")
                    aliases[owner] = target
                elif kind in (1, 28):
                    expected = 4 if kind == 1 else 16
                    if end - data != expected:
                        raise ValueError("DNS answer address has invalid length")
                    family = NetworkAddressFamily.IPV4 if kind == 1 else NetworkAddressFamily.IPV6
                    addresses.append((owner, kind, NetworkResolvedAddress(family, ipaddress.ip_address(packet[data:end]).compressed.encode("ascii"))))
            offset = end
    if offset != len(packet):
        raise ValueError("DNS response has trailing bytes")
    chain, name = set(), query.query_name
    while name in aliases:
        if name in chain:
            raise ValueError("DNS alias cycle is invalid")
        chain.add(name)
        name = aliases[name]
    chain.add(name)
    answers = tuple(dict.fromkeys(address for owner, kind, address in addresses
        if owner in chain and (kind == query.query_type or query.query_type == 255)))
    code = extended_rcode * 16 + (_u16(packet, 2) & 15)
    if code and answers:
        raise ValueError("failed DNS response contains resolved addresses")
    return DnsResponseV01(NetworkOperationOutcome.FAILED if code else NetworkOperationOutcome.SUCCEEDED,
        code, answers, query.query_truncated, bool(_u16(packet, 2) & 0x200))


@dataclass(frozen=True)
class DynamicDnsRecord:
    record_type: int
    query_boot_ns: int
    response_boot_ns: int
    cgroup_id: int
    network_namespace_inode: int
    socket_cookie: int
    task_start_boot_ns: int
    process_start_boot_ns: int
    query_cpu: int
    response_cpu: int
    pid: int
    tgid: int
    uid: int
    gid: int
    address_family: int
    local_port: int
    server_port: int
    transaction_id: int
    result_errno: int
    local_address: bytes
    server_address: bytes
    comm: bytes
    query_payload: bytes
    response_payload: bytes
    query_truncated: bool
    response_truncated: bool


def decode_dynamic_dns_records(payload: bytes) -> tuple[DynamicDnsRecord, ...]:
    """Decode the closed v0.2 ABI; never accept a v0.1 configured-subject record."""
    if not isinstance(payload, bytes) or len(payload) % DNS_DYNAMIC_RECORD_BYTES:
        raise ValueError("dynamic DNS raw size is not a record multiple")
    records = []
    for offset in range(0, len(payload), DNS_DYNAMIC_RECORD_BYTES):
        values = _RECORD.unpack_from(payload, offset)
        version, kind, size = values[:3]
        qtime, rtime, cgroup, namespace, cookie, task_start, process_start = values[3:10]
        qcpu, rcpu, pid, tgid, uid, gid = values[10:16]
        qlen, rlen, qtrunc, rtrunc, clen, family, lport, sport, transaction, error, reserved0, reserved1 = values[16:28]
        local, server, comm, query, response = values[28:]
        if (version, size) != (2, DNS_DYNAMIC_RECORD_BYTES) or kind not in (1, 2, 3):
            raise ValueError("dynamic DNS ABI disagrees")
        if (min(qtime, cgroup, namespace, cookie, task_start, process_start, pid, tgid) < 1
                or not process_start <= task_start <= qtime <= rtime or not 1 <= sport <= 65535):
            raise ValueError("dynamic DNS caller identity or interval is invalid")
        if family not in (2, 10) or (family == 2 and (any(local[4:]) or any(server[4:]))):
            raise ValueError("dynamic DNS address family or tail is invalid")
        if (not 12 <= qlen <= 512 or qtrunc not in (0, 1) or rtrunc not in (0, 1)
                or not 1 <= clen <= 16 or reserved0 or reserved1
                or any(comm[clen:]) or b"\0" in comm[:clen] or any(query[qlen:]) or any(response[rlen:])):
            raise ValueError("dynamic DNS length, flags or zero tail is invalid")
        if ((kind == 1 and (not 12 <= rlen <= 512 or not lport or error))
                or (kind == 2 and (rlen or rtrunc or not 1 <= error <= 4095))
                or (kind == 3 and (rlen or rtrunc or error or not lport or rtime != qtime))):
            raise ValueError("dynamic DNS attempt or response record is invalid")
        if _u16(query, 0) != transaction or (kind == 1 and _u16(response, 0) != transaction):
            raise ValueError("dynamic DNS transaction identity disagrees")
        records.append(DynamicDnsRecord(kind, qtime, rtime, cgroup, namespace, cookie, task_start, process_start,
            qcpu, rcpu, pid, tgid, uid, gid, family, lport, sport, transaction, error, local, server, comm[:clen],
            query[:qlen], response[:rlen], bool(qtrunc), bool(rtrunc)))
    return tuple(records)


def project_dynamic_dns_record(record: DynamicDnsRecord, sensor_instance_id: str, sequence: int) -> NetworkNameResolutionEvent:
    """Attribute at query time; a failed send remains a separate attempt source."""
    query = parse_query(record.query_payload)
    if record.record_type == 3:
        raise ValueError("a wire query attempt has no resolution outcome")
    if record.query_truncated or record.response_truncated:
        raise ValueError("dynamic DNS packet capture is incomplete")
    common = NetworkEventCommon(sensor_instance_id, sequence, record.query_boot_ns, record.query_cpu,
        record.cgroup_id, record.network_namespace_inode, record.pid, record.tgid, record.uid, record.gid, record.comm)
    if record.record_type == 2:
        outcome = NetworkOperationOutcome.DENIED if record.result_errno in (1, 13) else NetworkOperationOutcome.FAILED
        return NetworkNameResolutionEvent(common, query.query_name, outcome, record.result_errno, (),
            "socket-send-failed-dns-v02", False, False)
    reply = parse_response(query, record.response_payload)
    return NetworkNameResolutionEvent(common, query.query_name, reply.outcome, reply.resolver_code, reply.answers,
        "socket-call-and-packet-dns-v02", reply.query_truncated, reply.answers_truncated)


@dataclass(frozen=True)
class DynamicDnsCapture:
    context: NetworkSensorContext
    events: tuple[NetworkNameResolutionEvent, ...]
    records: tuple[DynamicDnsRecord, ...]
    query_attempts: tuple[DynamicDnsRecord, ...]
    status: NetworkSensorStatus
    terminal_payload: bytes


def build_dynamic_dns_capture(context: NetworkSensorContext, raw: bytes, terminal_payload: bytes) -> DynamicDnsCapture:
    """Preserve original counters; declared clean must agree with all evidence."""
    records = decode_dynamic_dns_records(raw)
    value = json.loads(terminal_payload)
    canonical = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if (not isinstance(context, NetworkSensorContext) or not isinstance(value, dict)
            or set(value) != set(_COUNTERS) | {"schema_version", "disposition"} or canonical != terminal_payload
            or value["schema_version"] != "ambit.network-dns-dynamic-terminal/v0.2"
            or value["disposition"] not in {"clean", "detected-incomplete"}
            or any(type(value[key]) is not int or not 0 <= value[key] < 2**64 for key in _COUNTERS)):
        raise ValueError("dynamic DNS terminal is invalid")
    if any(record.query_boot_ns < context.started_boot_ns for record in records):
        raise ValueError("dynamic DNS query predates capture interval")
    if context.scope_match is NetworkSensorScopeMatch.EXACT and any(record.cgroup_id != context.target_cgroup_id for record in records):
        raise ValueError("dynamic DNS event is outside exact cgroup scope")
    failed_attempts = sum(record.record_type == 2 for record in records)
    normal = sum(record.record_type == 1 for record in records)
    queries = tuple(record for record in records if record.record_type == 3)
    query_keys = {(record.socket_cookie, record.transaction_id, record.query_boot_ns): record for record in queries}
    if len(query_keys) != len(queries):
        raise ValueError("dynamic DNS wire query source identity is duplicated")
    paired_queries = set()
    for record in records:
        if record.record_type == 1:
            key = (record.socket_cookie, record.transaction_id, record.query_boot_ns)
            observed = query_keys.get(key)
            if key in paired_queries:
                raise ValueError("dynamic DNS query has duplicate resolution records")
            paired_queries.add(key)
            if observed is not None:
                from dataclasses import replace
                if replace(record, record_type=3, response_boot_ns=record.query_boot_ns, response_cpu=0,
                        response_payload=b"", response_truncated=False) != observed:
                    raise ValueError("dynamic DNS resolution and observed wire query disagree")
    clean = (all(value[key] == len(records) for key in ("ring_events_submitted", "userspace_events_received", "events_written"))
        and value["queries_observed"] == value["responses_observed"] == normal
        and value["sender_calls_failed"] == failed_attempts
        and len(queries) == normal and paired_queries == set(query_keys)
        and value["sender_calls_observed"] == value["sender_witnesses_created"] == normal + failed_attempts
        and not any(value[key] for key in _COUNTERS if key not in {"sender_calls_observed", "sender_witnesses_created",
            "sender_calls_failed", "queries_observed", "responses_observed", "ring_events_submitted",
            "userspace_events_received", "events_written"}))
    if value["disposition"] == "clean" and not clean:
        raise ValueError("dynamic DNS declared clean disagrees with native loss/accounting")
    events = tuple(project_dynamic_dns_record(record, context.sensor_instance_id, index) for index, record in
        enumerate(sorted((item for item in records if item.record_type != 3), key=lambda item: (item.query_boot_ns, item.socket_cookie, item.transaction_id)), 1))
    status = NetworkSensorStatus.STOPPED if clean and value["disposition"] == "clean" else NetworkSensorStatus.FAILED
    # The old aggregate health schema cannot express missing caller witnesses or
    # pending DNS queries. Preserve the original v0.2 terminal without inventing
    # socket counts to force it into that schema. Projected events remain typed.
    return DynamicDnsCapture(context, events, records, queries, status, terminal_payload)
