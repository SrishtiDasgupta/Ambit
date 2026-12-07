from __future__ import annotations

import socket

import pytest

from src.ambit.production_network_qualification_service import (
    ProductionNetworkQualificationServiceError,
    ProductionNetworkQualificationServiceResult,
    start_production_network_qualification_service,
)


@pytest.mark.environment_dependent
def test_service_owns_one_exact_dns_exchange_and_tcp_accept() -> None:
    service = start_production_network_qualification_service(timeout_seconds=2)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as dns_client:
        dns_client.settimeout(1)
        dns_client.sendto(
            service.dns_query,
            (service.bind_address, service.dns_server_port),
        )
        response, peer = dns_client.recvfrom(512)

    with socket.create_connection(
        (service.bind_address, service.tcp_server_port), timeout=1
    ):
        pass

    result = service.finish(timeout_seconds=2)

    assert peer[0] == service.bind_address
    assert response == service.dns_response
    assert result.bind_address == "127.0.0.1"
    assert result.dns_server_port == service.dns_server_port
    assert result.tcp_server_port == service.tcp_server_port
    assert result.dns_requests == 1
    assert result.tcp_connections == 1
    assert result.dns_query_sha256 == (
        "a24a540dcae3557794bbab16e9e5ad47fe2851c68a107a028056559d753be175"
    )
    assert result.dns_response_sha256 == (
        "7df52e59901951525c24cc42f63b73fb88e4eeb4b78fb1fd4e8fb2d712384d79"
    )


@pytest.mark.environment_dependent
def test_service_rejects_an_unexpected_dns_query() -> None:
    service = start_production_network_qualification_service(timeout_seconds=2)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.sendto(
            b"not-the-frozen-query",
            (service.bind_address, service.dns_server_port),
        )

    with pytest.raises(
        ProductionNetworkQualificationServiceError,
        match="DNS query is unexpected",
    ):
        service.finish(timeout_seconds=2)

    service.abort()
    service.abort()


@pytest.mark.environment_dependent
def test_service_rejects_tcp_payload_bytes() -> None:
    service = start_production_network_qualification_service(timeout_seconds=2)

    with socket.create_connection(
        (service.bind_address, service.tcp_server_port), timeout=1
    ) as client:
        client.sendall(b"unexpected")

    with pytest.raises(
        ProductionNetworkQualificationServiceError,
        match="TCP qualification peer sent unexpected bytes",
    ):
        service.finish(timeout_seconds=2)

    service.abort()


@pytest.mark.environment_dependent
def test_service_timeout_fails_closed_and_abort_is_idempotent() -> None:
    service = start_production_network_qualification_service(timeout_seconds=0.05)

    with pytest.raises(
        ProductionNetworkQualificationServiceError,
        match="timed out",
    ):
        service.finish(timeout_seconds=1)

    service.abort()
    service.abort()


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_service_rejects_invalid_timeouts(timeout: float) -> None:
    with pytest.raises(
        ProductionNetworkQualificationServiceError,
        match="timeout_seconds is invalid",
    ):
        start_production_network_qualification_service(timeout_seconds=timeout)


@pytest.mark.parametrize(
    ("address", "dns_port", "tcp_port", "message"),
    [
        ("0.0.0.0", 53, 80, "bind address"),
        ("127.0.0.1", 0, 80, "port"),
        ("127.0.0.1", 53, 65_536, "port"),
    ],
)
def test_terminal_truth_rejects_non_loopback_or_invalid_ports(
    address: str,
    dns_port: int,
    tcp_port: int,
    message: str,
) -> None:
    with pytest.raises(ProductionNetworkQualificationServiceError, match=message):
        ProductionNetworkQualificationServiceResult(
            bind_address=address,
            dns_server_port=dns_port,
            tcp_server_port=tcp_port,
            dns_requests=1,
            tcp_connections=1,
            dns_query_sha256="a" * 64,
            dns_response_sha256="b" * 64,
        )
