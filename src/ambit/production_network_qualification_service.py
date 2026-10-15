"""Bounded loopback service for production network-channel qualification.

This service is qualification infrastructure, not a network sensor and not a
general-purpose DNS server.  It admits exactly the frozen DNS exchange used by
the production network qualification workload and one loopback TCP connection.
"""

from __future__ import annotations

import hashlib
import math
import selectors
import socket
import threading
import time
from dataclasses import dataclass

from .network_channel_qualification_linux import (
    NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01,
    dns_response,
)


_LOOPBACK_V4 = "127.0.0.1"
_SELECT_INTERVAL_SECONDS = 0.05


class ProductionNetworkQualificationServiceError(RuntimeError):
    """Raised when the bounded qualification service cannot complete exactly."""


def _timeout(value: object, field: str = "timeout_seconds") -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ProductionNetworkQualificationServiceError(f"{field} is invalid")
    return float(value)


@dataclass(frozen=True)
class ProductionNetworkQualificationServiceResult:
    """Terminal truth from the qualification-only loopback service."""

    dns_requests: int
    tcp_connections: int
    dns_query_sha256: str
    dns_response_sha256: str

    def __post_init__(self) -> None:
        if self.dns_requests != 1 or self.tcp_connections != 1:
            raise ProductionNetworkQualificationServiceError(
                "qualification service terminal counts are invalid"
            )
        for value in (self.dns_query_sha256, self.dns_response_sha256):
            if len(value) != 64 or any(
                character not in "0123456789abcdef" for character in value
            ):
                raise ProductionNetworkQualificationServiceError(
                    "qualification service digest is invalid"
                )


class ProductionNetworkQualificationService:
    """Own the sockets and worker for one bounded qualification exchange."""

    def __init__(
        self,
        *,
        udp_socket: socket.socket,
        tcp_socket: socket.socket,
        deadline: float,
    ) -> None:
        self._udp_socket = udp_socket
        self._tcp_socket = tcp_socket
        self._dns_server_port = int(udp_socket.getsockname()[1])
        self._tcp_server_port = int(tcp_socket.getsockname()[1])
        self._deadline = deadline
        self._stop = threading.Event()
        self._state_lock = threading.Lock()
        self._failure: Exception | None = None
        self._result: ProductionNetworkQualificationServiceResult | None = None
        self._thread = threading.Thread(
            target=self._serve,
            name="ambit-production-network-qualification",
            daemon=True,
        )
        self._thread.start()

    @property
    def bind_address(self) -> str:
        return _LOOPBACK_V4

    @property
    def dns_server_port(self) -> int:
        return self._dns_server_port

    @property
    def tcp_server_port(self) -> int:
        return self._tcp_server_port

    @property
    def dns_query(self) -> bytes:
        return NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01

    @property
    def dns_response(self) -> bytes:
        return dns_response(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01)

    def _publish_failure(self, failure: Exception) -> None:
        with self._state_lock:
            if self._failure is None:
                self._failure = failure

    def _serve(self) -> None:
        selector = selectors.DefaultSelector()
        dns_requests = 0
        tcp_connections = 0
        accepted_socket: socket.socket | None = None
        try:
            self._udp_socket.setblocking(False)
            self._tcp_socket.setblocking(False)
            selector.register(self._udp_socket, selectors.EVENT_READ, "dns")
            selector.register(self._tcp_socket, selectors.EVENT_READ, "tcp")
            while not self._stop.is_set() and (
                dns_requests != 1 or tcp_connections != 1
            ):
                remaining = self._deadline - time.monotonic()
                if remaining <= 0:
                    raise ProductionNetworkQualificationServiceError(
                        "qualification service timed out"
                    )
                for key, _ in selector.select(
                    min(remaining, _SELECT_INTERVAL_SECONDS)
                ):
                    if key.data == "dns":
                        query, peer = self._udp_socket.recvfrom(512)
                        response = dns_response(query)
                        if self._udp_socket.sendto(response, peer) != len(response):
                            raise ProductionNetworkQualificationServiceError(
                                "DNS response was incomplete"
                            )
                        dns_requests += 1
                        selector.unregister(self._udp_socket)
                    else:
                        if key.data == "tcp":
                            accepted_socket, _ = self._tcp_socket.accept()
                            accepted_socket.setblocking(False)
                            selector.unregister(self._tcp_socket)
                            selector.register(
                                accepted_socket,
                                selectors.EVENT_READ,
                                "tcp-connection",
                            )
                        else:
                            if accepted_socket is None:
                                raise ProductionNetworkQualificationServiceError(
                                    "TCP qualification state is invalid"
                                )
                            payload = accepted_socket.recv(1)
                            if payload:
                                raise ProductionNetworkQualificationServiceError(
                                    "TCP qualification peer sent unexpected bytes"
                                )
                            selector.unregister(accepted_socket)
                            accepted_socket.close()
                            accepted_socket = None
                            tcp_connections += 1
            if not self._stop.is_set():
                result = ProductionNetworkQualificationServiceResult(
                    dns_requests=dns_requests,
                    tcp_connections=tcp_connections,
                    dns_query_sha256=hashlib.sha256(
                        NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01
                    ).hexdigest(),
                    dns_response_sha256=hashlib.sha256(
                        dns_response(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01)
                    ).hexdigest(),
                )
                with self._state_lock:
                    self._result = result
        except Exception as exc:  # retained for the owning thread to surface
            if not self._stop.is_set():
                self._publish_failure(exc)
        finally:
            selector.close()
            if accepted_socket is not None:
                accepted_socket.close()
            self._close_sockets()

    def _close_sockets(self) -> None:
        for owned_socket in (self._tcp_socket, self._udp_socket):
            try:
                owned_socket.close()
            except OSError:
                pass

    def finish(
        self, *, timeout_seconds: int | float
    ) -> ProductionNetworkQualificationServiceResult:
        """Wait boundedly for exact service completion and return its truth."""

        timeout = _timeout(timeout_seconds)
        self._thread.join(timeout)
        if self._thread.is_alive():
            self.abort()
            raise ProductionNetworkQualificationServiceError(
                "qualification service finish timed out"
            )
        with self._state_lock:
            failure = self._failure
            result = self._result
        if failure is not None:
            raise ProductionNetworkQualificationServiceError(str(failure)) from failure
        if result is None:
            raise ProductionNetworkQualificationServiceError(
                "qualification service stopped without terminal truth"
            )
        return result

    def abort(self) -> None:
        """Idempotently stop and reclaim all service resources."""

        self._stop.set()
        self._close_sockets()
        if self._thread is not threading.current_thread():
            self._thread.join(_SELECT_INTERVAL_SECONDS * 4)
            if self._thread.is_alive():
                raise ProductionNetworkQualificationServiceError(
                    "qualification service abort timed out"
                )


def start_production_network_qualification_service(
    *, timeout_seconds: int | float
) -> ProductionNetworkQualificationService:
    """Bind loopback-only ephemeral endpoints and start their bounded owner."""

    timeout = _timeout(timeout_seconds)
    udp_socket: socket.socket | None = None
    tcp_socket: socket.socket | None = None
    try:
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.bind((_LOOPBACK_V4, 0))
        tcp_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        tcp_socket.bind((_LOOPBACK_V4, 0))
        tcp_socket.listen(1)
        return ProductionNetworkQualificationService(
            udp_socket=udp_socket,
            tcp_socket=tcp_socket,
            deadline=time.monotonic() + timeout,
        )
    except Exception as exc:
        for owned_socket in (tcp_socket, udp_socket):
            if owned_socket is not None:
                owned_socket.close()
        if isinstance(exc, ProductionNetworkQualificationServiceError):
            raise
        raise ProductionNetworkQualificationServiceError(
            f"cannot start qualification service: {exc}"
        ) from exc
