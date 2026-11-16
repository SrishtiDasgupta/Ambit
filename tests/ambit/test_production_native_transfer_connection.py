"""Real framed transfer over sockets; TLS identity is controlled by the fixture."""
import json
import socket
import threading
from types import SimpleNamespace

import pytest

from src.ambit import production_native_launch_service_cli as service
from src.ambit.production_native_evidence_transfer import (
    ProductionNativeEvidenceTransferStore,
    build_production_native_node_evidence_bundle,
    transfer_production_native_node_evidence_bundle,
)
from tests.ambit.test_production_native_evidence_transfer import _source


def test_whole_bundle_uses_one_connection_and_commits_identical_bytes(tmp_path, monkeypatch):
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path, seal_root=seal, step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    destination = tmp_path / "received"
    destination.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(root=destination, trusted_uid=destination.stat().st_uid)
    client, server = socket.socketpair()
    client.settimeout(5)
    server.settimeout(5)
    connects, wraps, accepted, errors = [], [], [], []
    def connect(*args, **kwargs):
        connects.append(args)
        assert len(connects) == 1
        return client
    class Context:
        def wrap_socket(self, raw, *, server_hostname):
            wraps.append(server_hostname)
            return raw
    monkeypatch.setattr(service.socket, "create_connection", connect)
    monkeypatch.setattr(service, "production_launch_peer_certificate_sha256", lambda _: "a" * 64)
    class Receiver:
        def accept(self, payload, *, expected_node):
            accepted.append(json.loads(payload)["action"])
            return store.accept(payload, expected_node=expected_node)
    def receive():
        try:
            with server:
                service._coordinator_connection(
                    server, coordinator=object(), transfer_store=Receiver(),
                    certificates={"white-lion-node1": "a" * 64},
                    authorization_timeout_seconds=5,
                )
        except BaseException as error:
            errors.append(error)
    worker = threading.Thread(target=receive, daemon=True)
    worker.start()
    args = SimpleNamespace(coordinator_address="coordinator", coordinator_port=1234,
                           coordinator_server_hostname="coordinator", timeout_seconds=5,
                           coordinator_certificate_sha256="a" * 64)
    try:
        with service._CoordinatorTransferSession(args, Context()) as send:
            transfer_production_native_node_evidence_bundle(bundle=bundle, send=send, chunk_bytes=64)
    finally:
        client.close()
        worker.join(timeout=5)
    assert not worker.is_alive()
    assert errors == []
    assert len(connects) == len(wraps) == 1
    assert accepted[0] == "begin" and accepted[-1] == "commit"
    assert accepted.count("chunk") > 10
    final = store.verify(bundle.manifest)
    for relative, original in bundle.sources:
        assert (final / relative).read_bytes() == original.read_bytes()


@pytest.mark.parametrize("payload,valid", [(b"", True), (b"{\"action\":", False)])
def test_persistent_stream_accepts_clean_eof_but_not_a_truncated_frame(payload, valid):
    client, server = socket.socketpair()
    try:
        client.sendall(payload)
        client.shutdown(socket.SHUT_WR)
        if valid:
            assert service._receive_line(server, allow_eof=True) == b""
        else:
            with pytest.raises(service.ProductionNativeLaunchServiceError, match="incomplete"):
                service._receive_line(server, allow_eof=True)
    finally:
        client.close()
        server.close()


def test_wrong_coordinator_certificate_closes_connection_before_sending(monkeypatch):
    client, server = socket.socketpair()
    server.settimeout(2)
    monkeypatch.setattr(service.socket, "create_connection", lambda *a, **kw: client)
    monkeypatch.setattr(service, "production_launch_peer_certificate_sha256", lambda _: "b" * 64)
    class Context:
        def wrap_socket(self, raw, **_):
            return raw
    args = SimpleNamespace(coordinator_address="coordinator", coordinator_port=1234,
                           coordinator_server_hostname="coordinator", timeout_seconds=2,
                           coordinator_certificate_sha256="a" * 64)
    try:
        with pytest.raises(service.ProductionNativeLaunchServiceError, match="certificate"):
            with service._CoordinatorTransferSession(args, Context()) as send:
                send(b'{"action":"begin"}\n')
        assert client.fileno() == -1
        assert server.recv(1) == b""
    finally:
        client.close()
        server.close()


def test_closed_stream_is_not_silently_reconnected(monkeypatch):
    client, server = socket.socketpair()
    server.close()
    calls = []
    def connect(*args, **kwargs):
        calls.append(args)
        return client
    class Context:
        def wrap_socket(self, raw, **_):
            return raw
    monkeypatch.setattr(service.socket, "create_connection", connect)
    monkeypatch.setattr(service, "production_launch_peer_certificate_sha256", lambda _: "a" * 64)
    args = SimpleNamespace(coordinator_address="coordinator", coordinator_port=1234,
                           coordinator_server_hostname="coordinator", timeout_seconds=2,
                           coordinator_certificate_sha256="a" * 64)
    with service._CoordinatorTransferSession(args, Context()) as send:
        with pytest.raises((OSError, service.ProductionNativeLaunchServiceError)):
            send(b'{"action":"begin"}\n')
        with pytest.raises(service.ProductionNativeLaunchServiceError, match="already failed"):
            send(b'{"action":"begin"}\n')
    assert len(calls) == 1
    assert client.fileno() == -1
