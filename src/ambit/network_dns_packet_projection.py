"""Strict DNS wire projection for the controlled trusted-DNS calibration."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
)


_DNS_HEADER_BYTES = 12
_DNS_CLASS_IN = 1
_DNS_TYPE_A = 1
_DNS_TYPE_AAAA = 28
_MAX_ANSWERS = 16
_MAX_NAME_BYTES = 253


class DnsPacketProjectionError(ValueError):
    """Raised when controlled DNS packet evidence is ambiguous or malformed."""


@dataclass(frozen=True)
class DnsQueryV01:
    transaction_id: int
    query_name: bytes
    query_type: int
    query_class: int
    query_truncated: bool


@dataclass(frozen=True)
class DnsResponseV01:
    outcome: NetworkOperationOutcome
    resolver_code: int
    answers: tuple[NetworkResolvedAddress, ...]
    query_truncated: bool
    answers_truncated: bool


def _u16(packet: bytes, offset: int, field: str) -> int:
    if offset < 0 or offset + 2 > len(packet):
        raise DnsPacketProjectionError(f"DNS {field} is truncated")
    return int.from_bytes(packet[offset : offset + 2], "big")


def _name(packet: bytes, offset: int) -> tuple[bytes, int]:
    labels: list[bytes] = []
    encoded_length = 0
    while True:
        if offset >= len(packet):
            raise DnsPacketProjectionError("DNS query name is truncated")
        length = packet[offset]
        offset += 1
        if length == 0:
            break
        if length & 0xC0:
            raise DnsPacketProjectionError(
                "DNS query name compression is unsupported in calibration evidence"
            )
        if length > 63 or offset + length > len(packet):
            raise DnsPacketProjectionError("DNS query name label is invalid")
        label = packet[offset : offset + length]
        if any(byte < 0x21 or byte > 0x7E or byte == 0x2E for byte in label):
            raise DnsPacketProjectionError("DNS query name label is noncanonical")
        labels.append(label.lower())
        encoded_length += length + (1 if labels[:-1] else 0)
        if encoded_length > _MAX_NAME_BYTES:
            raise DnsPacketProjectionError("DNS query name exceeds the schema limit")
        offset += length
    if not labels:
        raise DnsPacketProjectionError("DNS root query is outside the calibration")
    return b".".join(labels), offset


def _header(packet: bytes) -> tuple[int, int, int, int, int, int]:
    if len(packet) < _DNS_HEADER_BYTES:
        raise DnsPacketProjectionError("DNS header is truncated")
    return (
        _u16(packet, 0, "transaction"),
        _u16(packet, 2, "flags"),
        _u16(packet, 4, "question count"),
        _u16(packet, 6, "answer count"),
        _u16(packet, 8, "authority count"),
        _u16(packet, 10, "additional count"),
    )


def parse_dns_query_v01(packet: bytes) -> DnsQueryV01:
    """Parse one complete, single-question controlled DNS query."""

    if not isinstance(packet, bytes):
        raise DnsPacketProjectionError("DNS query must be bytes")
    transaction, flags, questions, answers, authority, additional = _header(packet)
    if flags & 0x8000 or flags & 0x7800 or flags & 0x000F:
        raise DnsPacketProjectionError("DNS query flags are invalid")
    if (questions, answers, authority, additional) != (1, 0, 0, 0):
        raise DnsPacketProjectionError("DNS query section counts are unsupported")
    query_name, offset = _name(packet, _DNS_HEADER_BYTES)
    query_type = _u16(packet, offset, "query type")
    query_class = _u16(packet, offset + 2, "query class")
    if offset + 4 != len(packet):
        raise DnsPacketProjectionError("DNS query has trailing bytes")
    if query_type not in (_DNS_TYPE_A, _DNS_TYPE_AAAA):
        raise DnsPacketProjectionError("DNS query type is unsupported")
    if query_class != _DNS_CLASS_IN:
        raise DnsPacketProjectionError("DNS query class is unsupported")
    return DnsQueryV01(
        transaction,
        query_name,
        query_type,
        query_class,
        bool(flags & 0x0200),
    )


def _answer(packet: bytes, offset: int) -> tuple[NetworkResolvedAddress, int]:
    if packet[offset : offset + 2] != b"\xc0\x0c":
        raise DnsPacketProjectionError("DNS answer owner is not the frozen question")
    record_type = _u16(packet, offset + 2, "answer type")
    record_class = _u16(packet, offset + 4, "answer class")
    data_length = _u16(packet, offset + 10, "answer data length")
    data_offset = offset + 12
    if record_class != _DNS_CLASS_IN or data_offset + data_length > len(packet):
        raise DnsPacketProjectionError("DNS answer record is invalid")
    if record_type == _DNS_TYPE_A and data_length == 4:
        family = NetworkAddressFamily.IPV4
    elif record_type == _DNS_TYPE_AAAA and data_length == 16:
        family = NetworkAddressFamily.IPV6
    else:
        raise DnsPacketProjectionError("DNS answer type is unsupported")
    address = ipaddress.ip_address(packet[data_offset : data_offset + data_length])
    return NetworkResolvedAddress(family, address.compressed.encode("ascii")), (
        data_offset + data_length
    )


def project_dns_response_v01(
    query: DnsQueryV01,
    packet: bytes,
) -> DnsResponseV01:
    """Project one response that exactly corresponds to a parsed query."""

    if not isinstance(query, DnsQueryV01) or not isinstance(packet, bytes):
        raise DnsPacketProjectionError("DNS response inputs are invalid")
    transaction, flags, questions, answer_count, authority, additional = _header(packet)
    if transaction != query.transaction_id:
        raise DnsPacketProjectionError("DNS response transaction does not match")
    if not flags & 0x8000 or flags & 0x7800:
        raise DnsPacketProjectionError("DNS response flags are invalid")
    if questions != 1 or authority != 0 or additional != 0:
        raise DnsPacketProjectionError("DNS response section counts are unsupported")
    if answer_count > _MAX_ANSWERS:
        raise DnsPacketProjectionError("DNS answer count exceeds the calibration limit")
    query_name, offset = _name(packet, _DNS_HEADER_BYTES)
    query_type = _u16(packet, offset, "response query type")
    query_class = _u16(packet, offset + 2, "response query class")
    offset += 4
    if (query_name, query_type, query_class) != (
        query.query_name,
        query.query_type,
        query.query_class,
    ):
        raise DnsPacketProjectionError("DNS response question does not match")
    resolver_code = flags & 0x000F
    if resolver_code != 0 and answer_count != 0:
        raise DnsPacketProjectionError("failed DNS response contains answers")
    answers: list[NetworkResolvedAddress] = []
    for _ in range(answer_count):
        answer, offset = _answer(packet, offset)
        answers.append(answer)
    if offset != len(packet):
        raise DnsPacketProjectionError("DNS response has trailing bytes")
    outcome = (
        NetworkOperationOutcome.SUCCEEDED
        if resolver_code == 0
        else NetworkOperationOutcome.FAILED
    )
    return DnsResponseV01(
        outcome,
        resolver_code,
        tuple(answers),
        query.query_truncated,
        bool(flags & 0x0200),
    )
