import os
import socket
import threading

import pytest

from src.ambit.isc_campaign_provider_proxy import receive_request, exchange, send_frame, MAX_REQUEST


@pytest.mark.skipif(not hasattr(socket, 'SO_PASSCRED'), reason='Linux kernel credentials')
def test_each_request_chunk_has_supervised_credentials():
    left, right = socket.socketpair()
    with left, right:
        left.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        send_frame(right, b'{}')
        assert receive_request(left, os.getpid(), os.getuid()) == b'{}'
        send_frame(right, b'{}')
        with pytest.raises(PermissionError):
            receive_request(left, os.getpid() + 1, os.getuid())


def test_client_sends_only_body_and_reads_framed_response(tmp_path, monkeypatch):
    import json
    from src.ambit.isc_campaign_provider_proxy import read_frame
    monkeypatch.chdir(tmp_path)
    path = 'proxy'
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        server.listen()
        def serve():
            conn, _ = server.accept()
            with conn:
                body = read_frame(conn, MAX_REQUEST)
                send_frame(conn, json.dumps([200, 'application/json']).encode())
                send_frame(conn, body)
        thread = threading.Thread(target=serve)
        thread.start()
        assert exchange(path, b'{}') == (200, 'application/json', b'{}')
        thread.join()


def test_frozen_wire_uses_local_transport_without_caller_headers(tmp_path, monkeypatch):
    httpx = pytest.importorskip("httpx")
    from src.ambit import isc_campaign_provider_proxy as proxy
    from src.ambit import isc_campaign_v4_launcher as launcher

    monkeypatch.setattr(launcher, 'clock', lambda: 10)
    calls = []
    def local_exchange(path, body):
        calls.append((path, body))
        return 200, 'application/json', b'{"ok":true}', None
    monkeypatch.setattr(proxy, 'exchange_with_headers', local_exchange)
    with launcher.provider_wire(tmp_path, provider_socket='/local'), httpx.Client() as client:
        response = client.post(proxy.LOCAL_BASE + '/chat/completions', content=b'{}',
                               headers={'Authorization': 'Bearer local-placeholder'})
    assert response.json() == {'ok': True}
    assert calls == [('/local', b'{}')]
    folder, = tmp_path.glob('wire-*')
    assert (folder / 'request').read_bytes() == b'{}'
    assert (folder / 'response').read_bytes() == response.content


def test_only_root_forwarder_adds_bearer_to_fixed_https_route():
    from src.ambit import isc_campaign_provider_proxy as proxy
    from unittest.mock import patch
    with patch.object(proxy.http.client, 'HTTPSConnection') as connect:
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.getheader.return_value = 'application/json'
        response.read.return_value = b'{}'
        assert proxy.forward(b'{"model":"control"}', 'test-only') == (200, 'application/json', b'{}')
        connect.assert_called_once_with('api.blablador.fz-juelich.de', timeout=150)
        conn.request.assert_called_once_with('POST', '/v1/chat/completions', body=b'{"model":"control"}',
                                             headers={'Authorization': 'Bearer test-only', 'Content-Type': 'application/json'})
        conn.close.assert_called_once()


def test_rate_limit_hint_survives_proxy_and_wire_journal(tmp_path, monkeypatch):
    import json
    from unittest.mock import patch
    import httpx
    from src.ambit import isc_campaign_provider_proxy as proxy
    from src.ambit.isc_campaign_v4_launcher import provider_wire
    monkeypatch.setattr('src.ambit.isc_campaign_v4_launcher.clock', lambda: 10)
    monkeypatch.chdir(tmp_path)
    with patch.object(proxy.http.client, 'HTTPSConnection') as connect:
        response = connect.return_value.getresponse.return_value
        response.status = 429
        response.getheader.side_effect = {'Retry-After': '37', 'Content-Type': 'application/json'}.get
        response.read.return_value = b'{"error":"busy"}'
        upstream = proxy.forward_with_headers(b'{}', 'test-only')
    with socket.socket(socket.AF_UNIX) as server:
        server.bind('proxy')
        server.listen()
        def serve():
            conn, _ = server.accept()
            with conn:
                proxy.read_frame(conn, MAX_REQUEST)
                proxy.send_response(conn, *upstream)
        thread = threading.Thread(target=serve)
        thread.start()
        with provider_wire(tmp_path, provider_socket='proxy'), httpx.Client() as client:
            response = client.post(proxy.LOCAL_BASE + '/chat/completions', json={})
        thread.join()
    assert response.status_code == 429
    assert response.headers['retry-after'] == '37'
    receipt, = tmp_path.glob('wire-*/response.json')
    assert json.loads(receipt.read_bytes())['headers']['retry-after'] == '37'
