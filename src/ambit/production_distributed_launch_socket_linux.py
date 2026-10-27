"""Bounded Linux TCP/TLS connection lifecycle for distributed launch."""

from __future__ import annotations

import hashlib
import ipaddress
import math
import socket
import ssl
import time
from pathlib import Path
from typing import Callable, Protocol


class ProductionDistributedLaunchSocketLinuxError(RuntimeError):
    """Raised when a bounded coordinator or node TLS connection fails."""


class ListenerSocket(Protocol):
    def settimeout(self, value: float) -> None: ...
    def accept(self) -> tuple[object, object]: ...


class ServerTLSContext(Protocol):
    def wrap_socket(self, sock: object, *, server_side: bool) -> object: ...


def _address(value: object) -> str:
    if not isinstance(value, str):
        raise ProductionDistributedLaunchSocketLinuxError(
            "transport address must be a literal IP address"
        )
    try:
        parsed = ipaddress.ip_address(value)
        if parsed.is_unspecified or parsed.is_multicast:
            raise ValueError("non-specific")
        return str(parsed)
    except ValueError as exc:
        raise ProductionDistributedLaunchSocketLinuxError(
            "transport address must be a literal IP address"
        ) from exc


def _port(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65535:
        raise ProductionDistributedLaunchSocketLinuxError(
            "transport port is invalid"
        )
    return value


def open_production_distributed_launch_listener(
    *, bind_address: str, port: int, backlog: int
) -> socket.socket:
    """Open one exact-address listener without DNS or wildcard binding."""

    address = _address(bind_address)
    _port(port)
    if isinstance(backlog, bool) or not isinstance(backlog, int) or backlog < 1:
        raise ProductionDistributedLaunchSocketLinuxError(
            "listener backlog is invalid"
        )
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    listener = socket.socket(family, socket.SOCK_STREAM)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((address, port))
        listener.listen(backlog)
    except OSError as exc:
        listener.close()
        raise ProductionDistributedLaunchSocketLinuxError(
            "coordinator listener could not be opened"
        ) from exc
    return listener


def accept_production_distributed_launch_connections(
    *,
    listener: ListenerSocket,
    tls_context: ServerTLSContext,
    expected_connections: int,
    deadline_monotonic: float,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[object, ...]:
    """Accept at most the frozen node count until one monotonic deadline."""

    if (
        isinstance(expected_connections, bool)
        or not isinstance(expected_connections, int)
        or expected_connections < 1
        or not isinstance(deadline_monotonic, (int, float))
        or isinstance(deadline_monotonic, bool)
        or not math.isfinite(float(deadline_monotonic))
        or not callable(clock)
    ):
        raise ProductionDistributedLaunchSocketLinuxError(
            "accept boundary is invalid"
        )
    accepted: list[object] = []
    while len(accepted) < expected_connections:
        remaining = deadline_monotonic - clock()
        if remaining <= 0:
            break
        listener.settimeout(remaining)
        raw = None
        try:
            raw, _ = listener.accept()
            settimeout = getattr(raw, "settimeout", None)
            if not callable(settimeout):
                raise OSError("accepted socket cannot enforce a deadline")
            settimeout(max(0.001, deadline_monotonic - clock()))
            connection = tls_context.wrap_socket(raw, server_side=True)
        except (OSError, socket.timeout, ssl.SSLError):
            if raw is not None:
                close = getattr(raw, "close", None)
                if callable(close):
                    close()
            break
        accepted.append(connection)
    return tuple(accepted)


def connect_production_distributed_launch_coordinator(
    *,
    address: str,
    port: int,
    server_hostname: str,
    tls_context: ssl.SSLContext,
    timeout_seconds: float,
) -> ssl.SSLSocket:
    """Connect to one literal address while verifying the configured TLS name."""

    canonical_address = _address(address)
    _port(port)
    if (
        not isinstance(server_hostname, str)
        or not server_hostname
        or any(character.isspace() for character in server_hostname)
        or not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not math.isfinite(float(timeout_seconds))
        or not 0 < timeout_seconds <= 300
        or not isinstance(tls_context, ssl.SSLContext)
    ):
        raise ProductionDistributedLaunchSocketLinuxError(
            "coordinator connection boundary is invalid"
        )
    try:
        raw = socket.create_connection(
            (canonical_address, port), timeout=float(timeout_seconds)
        )
        return tls_context.wrap_socket(raw, server_hostname=server_hostname)
    except (OSError, ssl.SSLError) as exc:
        if "raw" in locals():
            raw.close()
        raise ProductionDistributedLaunchSocketLinuxError(
            "coordinator TLS connection failed"
        ) from exc


def production_certificate_der_sha256(certificate: Path) -> str:
    """Digest the exact DER leaf certificate represented by one PEM file."""

    if not isinstance(certificate, Path) or not certificate.is_absolute():
        raise ProductionDistributedLaunchSocketLinuxError(
            "certificate path must be absolute"
        )
    try:
        pem = certificate.read_text(encoding="ascii")
        der = ssl.PEM_cert_to_DER_cert(pem)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ProductionDistributedLaunchSocketLinuxError(
            "certificate is unavailable or invalid"
        ) from exc
    return hashlib.sha256(der).hexdigest()
