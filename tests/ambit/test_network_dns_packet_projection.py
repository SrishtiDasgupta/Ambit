from __future__ import annotations

import pytest

from src.ambit.network_dns_packet_projection import (
    DnsPacketProjectionError,
    parse_dns_query_v01,
    project_dns_response_v01,
)
from src.ambit.schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
)


def name(value: str) -> bytes:
    return b"".join(bytes((len(part),)) + part.encode() for part in value.split(".")) + b"\0"


def query(*, transaction: int = 0x1234, flags: int = 0x0100) -> bytes:
    return (
        transaction.to_bytes(2, "big")
        + flags.to_bytes(2, "big")
        + b"\0\1\0\0\0\0\0\0"
        + name("success.ambit.test")
        + b"\0\1\0\1"
    )


def response(
    *, transaction: int = 0x1234, flags: int = 0x8180, answer: bytes | None = b"\xc0\0\2\x0a"
) -> bytes:
    question = name("success.ambit.test") + b"\0\1\0\1"
    answer_count = 0 if answer is None else 1
    record = b"" if answer is None else b"\xc0\x0c\0\1\0\1\0\0\0<\0\4" + answer
    return (
        transaction.to_bytes(2, "big")
        + flags.to_bytes(2, "big")
        + b"\0\1"
        + answer_count.to_bytes(2, "big")
        + b"\0\0\0\0"
        + question
        + record
    )


def test_success_response_projects_exact_a_answer() -> None:
    request = parse_dns_query_v01(query())
    result = project_dns_response_v01(request, response())

    assert request.query_name == b"success.ambit.test"
    assert result.outcome is NetworkOperationOutcome.SUCCEEDED
    assert result.resolver_code == 0
    assert result.answers[0].family is NetworkAddressFamily.IPV4
    assert result.answers[0].address == b"192.0.2.10"
    assert not result.query_truncated
    assert not result.answers_truncated


def test_no_answer_and_nxdomain_remain_different_outcomes() -> None:
    request = parse_dns_query_v01(query())
    empty = project_dns_response_v01(request, response(answer=None))
    failed = project_dns_response_v01(
        request,
        response(flags=0x8183, answer=None),
    )

    assert empty.outcome is NetworkOperationOutcome.SUCCEEDED
    assert empty.answers == ()
    assert failed.outcome is NetworkOperationOutcome.FAILED
    assert failed.resolver_code == 3
    assert failed.answers == ()


def test_mismatch_compression_and_trailing_bytes_fail_closed() -> None:
    request = parse_dns_query_v01(query())
    with pytest.raises(DnsPacketProjectionError, match="transaction"):
        project_dns_response_v01(request, response(transaction=0x4321))
    with pytest.raises(DnsPacketProjectionError, match="query name"):
        parse_dns_query_v01(query().replace(name("success.ambit.test"), b"\xc0\x0c"))
    with pytest.raises(DnsPacketProjectionError, match="trailing"):
        project_dns_response_v01(request, response() + b"unexpected")


def test_truncation_flags_are_preserved_without_inventing_answers() -> None:
    request = parse_dns_query_v01(query(flags=0x0300))
    result = project_dns_response_v01(
        request,
        response(flags=0x8380, answer=None),
    )

    assert result.query_truncated
    assert result.answers_truncated
    assert result.answers == ()
