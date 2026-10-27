from __future__ import annotations

import hashlib
import struct
from datetime import datetime, timezone

import pytest

from src.ambit.production_distributed_launch_transport import (
    make_production_distributed_launch_transport_envelope,
)
from src.ambit.production_distributed_launch_transport_tls import (
    ProductionDistributedLaunchTransportTLSError,
    production_launch_peer_certificate_sha256,
    receive_production_distributed_launch_transport_frame,
    receive_production_distributed_launch_transport_session,
    receive_production_distributed_readiness_transport_session,
    send_production_distributed_launch_transport_frame,
    send_production_distributed_launch_transport_session,
    send_production_distributed_readiness_transport_session,
)
from src.ambit.schemas.production_distributed_launch_transport import (
    ProductionDistributedLaunchTransportSession,
    ProductionDistributedReadinessTransportSession,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)
from src.ambit.schemas.production_distributed_network_scope import (
    ProductionNetworkStepRegistration,
)
from src.ambit.storage.json_production_distributed_network_scope import (
    encode_production_distributed_network_scope_record,
)


NOW = datetime(2026, 10, 27, 21, 30, tzinfo=timezone.utc)


class FragmentedSocket:
    def __init__(self, incoming: bytes = b"", certificate: bytes = b"certificate"):
        self.incoming = bytearray(incoming)
        self.sent = bytearray()
        self.certificate = certificate

    def recv(self, size: int) -> bytes:
        if not self.incoming:
            return b""
        count = min(size, 3, len(self.incoming))
        result = bytes(self.incoming[:count])
        del self.incoming[:count]
        return result

    def sendall(self, payload: bytes) -> None:
        self.sent.extend(payload)

    def getpeercert(self, binary_form: bool = False) -> object:
        return self.certificate if binary_form else {}


def _session() -> ProductionDistributedLaunchTransportSession:
    return ProductionDistributedLaunchTransportSession(
        run_id="tls-transport-001", job_id=14244, step_id="14244.0",
        node_name="white-lion-node3",
        boot_id="11111111-1111-4111-8111-111111111111",
        session_nonce="a" * 64, plan_sha256="b" * 64,
        allocation_authorization_sha256="c" * 64,
        peer_certificate_sha256=hashlib.sha256(b"certificate").hexdigest(),
        transport_implementation_sha256="d" * 64,
        established_at_utc=NOW,
    )


def _registration() -> ProductionNetworkStepRegistration:
    return ProductionNetworkStepRegistration(
        run_id="tls-transport-001", job_id=14244, step_id="14244.0",
        node_name="white-lion-node3",
        boot_id="11111111-1111-4111-8111-111111111111",
        step_cgroup_path="/sys/fs/cgroup/slurm/job_14244/step_0",
        step_cgroup_id=100, local_task_count=1,
        subject_identity_sha256="e" * 64, registered_at_utc=NOW,
    )


def _readiness_session() -> ProductionDistributedReadinessTransportSession:
    return ProductionDistributedReadinessTransportSession(
        run_id="tls-transport-001", job_id=14244, step_id="14244.0",
        node_name="white-lion-node3",
        boot_id="11111111-1111-4111-8111-111111111111",
        session_nonce="a" * 64, plan_sha256="b" * 64,
        peer_certificate_sha256=hashlib.sha256(b"certificate").hexdigest(),
        transport_implementation_sha256="d" * 64,
        established_at_utc=NOW,
    )


def test_fragmented_session_and_frame_round_trip() -> None:
    session = _session()
    sender = FragmentedSocket()
    send_production_distributed_launch_transport_session(sender, session)
    assert receive_production_distributed_launch_transport_session(
        FragmentedSocket(bytes(sender.sent))
    ) == session

    payload = encode_production_distributed_network_scope_record(_registration())
    envelope = make_production_distributed_launch_transport_envelope(
        session=session,
        direction=ProductionLaunchTransportDirection.NODE_TO_COORDINATOR,
        message_type=ProductionLaunchTransportMessageType.NETWORK_REGISTRATION,
        sequence=1, payload=payload, sent_at_utc=NOW,
    )
    sender = FragmentedSocket()
    send_production_distributed_launch_transport_frame(sender, envelope, payload)
    assert receive_production_distributed_launch_transport_frame(
        FragmentedSocket(bytes(sender.sent))
    ) == (envelope, payload)


def test_readiness_and_launch_sessions_remain_type_separated() -> None:
    readiness = _readiness_session()
    sender = FragmentedSocket()
    send_production_distributed_readiness_transport_session(sender, readiness)
    payload = bytes(sender.sent)
    assert receive_production_distributed_readiness_transport_session(
        FragmentedSocket(payload)
    ) == readiness
    with pytest.raises(
        ProductionDistributedLaunchTransportTLSError,
        match="launch session record",
    ):
        receive_production_distributed_launch_transport_session(
            FragmentedSocket(payload)
        )


def test_peer_certificate_uses_exact_authenticated_der_bytes() -> None:
    assert production_launch_peer_certificate_sha256(
        FragmentedSocket(certificate=b"exact-der")
    ) == hashlib.sha256(b"exact-der").hexdigest()
    with pytest.raises(
        ProductionDistributedLaunchTransportTLSError,
        match="certificate is unavailable",
    ):
        production_launch_peer_certificate_sha256(FragmentedSocket(certificate=b""))


def test_truncation_and_oversized_length_fail_before_allocation() -> None:
    with pytest.raises(
        ProductionDistributedLaunchTransportTLSError,
        match="closed before",
    ):
        receive_production_distributed_launch_transport_session(
            FragmentedSocket(struct.pack(">I", 10) + b"short")
        )
    with pytest.raises(
        ProductionDistributedLaunchTransportTLSError,
        match="frame size is invalid",
    ):
        receive_production_distributed_launch_transport_frame(
            FragmentedSocket(struct.pack(">II", 16 * 1024 + 1, 0))
        )
