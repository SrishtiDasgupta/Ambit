"""TLS 1.3 transport primitives for distributed launch coordination."""

from __future__ import annotations

import hashlib
import ssl
import struct
from pathlib import Path
from typing import Protocol

from .schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportEnvelope,
    ProductionDistributedLaunchTransportSession,
    ProductionDistributedReadinessTransportSession,
)
from .storage.json_production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportDecodeError,
    decode_production_distributed_launch_transport_frame,
    decode_production_distributed_launch_transport_record,
    encode_production_distributed_launch_transport_frame,
    encode_production_distributed_launch_transport_record,
)


_MAX_SESSION_BYTES = 16 * 1024
_MAX_ENVELOPE_BYTES = 16 * 1024
_MAX_PAYLOAD_BYTES = 1024 * 1024


class ProductionDistributedLaunchTransportTLSError(RuntimeError):
    """Raised when authenticated framing or TLS peer identity is unavailable."""


class TransportSocket(Protocol):
    def recv(self, size: int) -> bytes: ...
    def sendall(self, payload: bytes) -> None: ...
    def getpeercert(self, binary_form: bool = False) -> object: ...
    def settimeout(self, value: float) -> None: ...


def production_launch_server_ssl_context(
    *, certificate: Path, private_key: Path, certificate_authority: Path
) -> ssl.SSLContext:
    """Create a TLS 1.3 server context requiring node client certificates."""

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=str(certificate_authority))
    context.load_cert_chain(certfile=str(certificate), keyfile=str(private_key))
    return context


def production_launch_client_ssl_context(
    *, certificate: Path, private_key: Path, certificate_authority: Path
) -> ssl.SSLContext:
    """Create a TLS 1.3 client context verifying the coordinator hostname."""

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.load_verify_locations(cafile=str(certificate_authority))
    context.load_cert_chain(certfile=str(certificate), keyfile=str(private_key))
    return context


def production_launch_peer_certificate_sha256(connection: TransportSocket) -> str:
    """Return the exact DER certificate digest authenticated by TLS."""

    certificate = connection.getpeercert(binary_form=True)
    if not isinstance(certificate, bytes) or not certificate:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS peer certificate is unavailable"
        )
    return hashlib.sha256(certificate).hexdigest()


def _receive_exact(connection: TransportSocket, size: int) -> bytes:
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS receive size is invalid"
        )
    blocks: list[bytes] = []
    remaining = size
    while remaining:
        try:
            block = connection.recv(remaining)
        except (OSError, ssl.SSLError) as exc:
            raise ProductionDistributedLaunchTransportTLSError(
                "TLS connection failed while receiving"
            ) from exc
        if not isinstance(block, bytes) or not block:
            raise ProductionDistributedLaunchTransportTLSError(
                "TLS connection closed before the complete record"
            )
        if len(block) > remaining:
            raise ProductionDistributedLaunchTransportTLSError(
                "TLS connection returned excess bytes"
            )
        blocks.append(block)
        remaining -= len(block)
    return b"".join(blocks)


def _send_transport_session(
    connection: TransportSocket,
    session: (
        ProductionDistributedLaunchTransportSession
        | ProductionDistributedReadinessTransportSession
    ),
) -> None:
    payload = encode_production_distributed_launch_transport_record(session)
    if len(payload) > _MAX_SESSION_BYTES:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS session record is oversized"
        )
    try:
        connection.sendall(struct.pack(">I", len(payload)) + payload)
    except (OSError, ssl.SSLError) as exc:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS session record could not be sent"
        ) from exc


def send_production_distributed_launch_transport_session(
    connection: TransportSocket,
    session: ProductionDistributedLaunchTransportSession,
) -> None:
    if not isinstance(session, ProductionDistributedLaunchTransportSession):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS launch session type is invalid"
        )
    _send_transport_session(connection, session)


def send_production_distributed_readiness_transport_session(
    connection: TransportSocket,
    session: ProductionDistributedReadinessTransportSession,
) -> None:
    if not isinstance(session, ProductionDistributedReadinessTransportSession):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS readiness session type is invalid"
        )
    _send_transport_session(connection, session)


def _receive_transport_session(
    connection: TransportSocket,
) -> (
    ProductionDistributedLaunchTransportSession
    | ProductionDistributedReadinessTransportSession
):
    size = struct.unpack(">I", _receive_exact(connection, 4))[0]
    if size < 1 or size > _MAX_SESSION_BYTES:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS session record size is invalid"
        )
    try:
        result = decode_production_distributed_launch_transport_record(
            _receive_exact(connection, size)
        )
    except ProductionDistributedLaunchTransportDecodeError as exc:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS session record is invalid"
        ) from exc
    if not isinstance(
        result,
        (
            ProductionDistributedLaunchTransportSession,
            ProductionDistributedReadinessTransportSession,
        ),
    ):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS peer did not send a session record"
        )
    return result


def receive_production_distributed_launch_transport_session(
    connection: TransportSocket,
) -> ProductionDistributedLaunchTransportSession:
    result = _receive_transport_session(connection)
    if not isinstance(result, ProductionDistributedLaunchTransportSession):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS peer did not send a launch session record"
        )
    return result


def receive_production_distributed_readiness_transport_session(
    connection: TransportSocket,
) -> ProductionDistributedReadinessTransportSession:
    result = _receive_transport_session(connection)
    if not isinstance(result, ProductionDistributedReadinessTransportSession):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS peer did not send a readiness session record"
        )
    return result


def send_production_distributed_launch_transport_frame(
    connection: TransportSocket,
    envelope: ProductionDistributedLaunchTransportEnvelope,
    payload: bytes,
) -> None:
    frame = encode_production_distributed_launch_transport_frame(envelope, payload)
    try:
        connection.sendall(frame)
    except (OSError, ssl.SSLError) as exc:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS transport frame could not be sent"
        ) from exc


def receive_production_distributed_launch_transport_frame(
    connection: TransportSocket,
) -> tuple[ProductionDistributedLaunchTransportEnvelope, bytes]:
    header = _receive_exact(connection, 8)
    envelope_size, payload_size = struct.unpack(">II", header)
    if (
        envelope_size < 1
        or envelope_size > _MAX_ENVELOPE_BYTES
        or payload_size > _MAX_PAYLOAD_BYTES
    ):
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS transport frame size is invalid"
        )
    frame = header + _receive_exact(connection, envelope_size + payload_size)
    try:
        return decode_production_distributed_launch_transport_frame(frame)
    except ProductionDistributedLaunchTransportDecodeError as exc:
        raise ProductionDistributedLaunchTransportTLSError(
            "TLS transport frame is invalid"
        ) from exc
