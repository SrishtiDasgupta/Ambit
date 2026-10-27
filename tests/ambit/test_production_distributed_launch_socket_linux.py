from __future__ import annotations

import socket
import ssl

import pytest

from src.ambit.production_distributed_launch_socket_linux import (
    ProductionDistributedLaunchSocketLinuxError,
    accept_production_distributed_launch_connections,
    open_production_distributed_launch_listener,
)


class FakeListener:
    def __init__(self, connections):
        self.connections = list(connections)
        self.timeouts = []

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)

    def accept(self):
        if not self.connections:
            raise socket.timeout()
        return self.connections.pop(0), ("127.0.0.1", 1)


class FakeRawSocket:
    def __init__(self, name: str):
        self.name = name
        self.timeout = None
        self.closed = False

    def settimeout(self, value: float) -> None:
        self.timeout = value

    def close(self) -> None:
        self.closed = True


class FakeTLSContext:
    def __init__(self):
        self.wrapped = []

    def wrap_socket(self, sock, *, server_side: bool):
        assert server_side is True
        self.wrapped.append(sock)
        return ("tls", sock)


def test_accepts_only_frozen_count_before_deadline() -> None:
    one, two, excess = (FakeRawSocket(name) for name in ("one", "two", "excess"))
    listener = FakeListener([one, two, excess])
    context = FakeTLSContext()
    values = iter((1.0, 1.1, 2.0, 2.1))
    result = accept_production_distributed_launch_connections(
        listener=listener, tls_context=context, expected_connections=2,
        deadline_monotonic=10.0, clock=lambda: next(values),
    )
    assert result == (("tls", one), ("tls", two))
    assert listener.connections == [excess]


def test_deadline_returns_partial_set_for_explicit_coordinator_abort() -> None:
    one = FakeRawSocket("one")
    listener = FakeListener([one])
    context = FakeTLSContext()
    values = iter((1.0, 1.1, 10.0))
    result = accept_production_distributed_launch_connections(
        listener=listener, tls_context=context, expected_connections=2,
        deadline_monotonic=10.0, clock=lambda: next(values),
    )
    assert result == (("tls", one),)


def test_listener_rejects_dns_names_and_wildcards_before_socket_creation() -> None:
    for address in ("white-lion-node3", "0.0.0.0", "::"):
        with pytest.raises(
            ProductionDistributedLaunchSocketLinuxError,
            match="literal IP",
        ):
            open_production_distributed_launch_listener(
                bind_address=address, port=49491, backlog=1
            )


def test_failed_tls_handshake_closes_the_accepted_socket() -> None:
    raw = FakeRawSocket("bad-peer")
    listener = FakeListener([raw])

    class RefusingTLSContext:
        def wrap_socket(self, sock, *, server_side: bool):
            raise ssl.SSLError("refused")

    result = accept_production_distributed_launch_connections(
        listener=listener,
        tls_context=RefusingTLSContext(),
        expected_connections=1,
        deadline_monotonic=10.0,
        clock=lambda: 1.0,
    )
    assert result == ()
    assert raw.closed
