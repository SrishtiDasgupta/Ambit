"""Frozen engineering traffic and native-evidence coverage checks."""
from __future__ import annotations

import socket

from .network_channel_dynamic_capture import DynamicNetworkCapture
from .schemas.network_sensor_records import NetworkOperation, NetworkTransport


def probe_plan(dns_port: int) -> dict:
    if type(dns_port) is not int or not 1024 <= dns_port < 65535:
        raise ValueError('network probe ports must be unprivileged and bounded')
    question = b'\x12\x34\x01\0\0\1\0\0\0\0\0\0\x0acontroller\x05ambit\x04test\0\0\1\0\1'
    answer = question[:2] + b'\x81\x80\0\1\0\1\0\0\0\0' + question[12:] + b'\xc0\x0c\0\1\0\1\0\0\0\1\0\4\xc0\0\2\x0a'
    return {'schema_version': 'ambit.controller-network-probes/v0.1', 'dns_port': dns_port,
            'tcp_port': dns_port + 1, 'query_hex': question.hex(), 'response_hex': answer.hex(),
            'tcp_payload_hex': b'ambit-controller-network-probe'.hex()}


def execute_network_probes(plan: dict) -> None:
    if plan != probe_plan(plan.get('dns_port')):
        raise ValueError('network probe declaration disagrees')
    # Sequential sockets avoid adding unmeasured helper processes or threads.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener, socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        listener.settimeout(3); client.settimeout(3)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', plan['tcp_port'])); listener.listen(1)
        client.connect(listener.getsockname())
        peer, _ = listener.accept()
        with peer:
            peer.settimeout(3)
            payload = bytes.fromhex(plan['tcp_payload_hex'])
            client.sendall(payload)
            received = b''
            while len(received) < len(payload):
                chunk = peer.recv(len(payload) - len(received))
                if not chunk: raise ValueError('network probe TCP stream ended early')
                received += chunk
            if received != payload: raise ValueError('network probe TCP payload disagrees')
            client.shutdown(socket.SHUT_RDWR); peer.shutdown(socket.SHUT_RDWR)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        server.settimeout(3); client.settimeout(3)
        server.bind(('127.0.0.1', plan['dns_port']))
        query, answer = bytes.fromhex(plan['query_hex']), bytes.fromhex(plan['response_hex'])
        client.sendto(query, server.getsockname())
        received, peer = server.recvfrom(2048)
        if received != query: raise ValueError('network probe DNS query disagrees')
        server.sendto(answer, peer)
        received, peer = client.recvfrom(2048)
        if received != answer or peer != server.getsockname():
            raise ValueError('network probe DNS response disagrees')


def assess_network_probes(plan: dict, capture: DynamicNetworkCapture, *, binding: dict,
                          gid: int, interval: tuple[int, int]) -> dict:
    if plan != probe_plan(plan.get('dns_port')) or not capture.source_clean:
        raise ValueError('network probe declaration or source quality disagrees')
    def actor(item: object) -> bool:
        return (item.pid == item.tgid == binding['controller_pid']
                and item.uid == binding['execution_uid'] and item.gid == gid
                and item.cgroup_id == binding['target_cgroup_id'])
    operations, namespaces = set(), set()
    tcp_events = []
    for sourced in capture.events:
        event = sourced.event
        if not hasattr(event, 'operation'):
            continue
        endpoints = (event.local_endpoint, event.remote_endpoint)
        if not any(ep is not None and ep.transport is NetworkTransport.TCP
                   and ep.address == b'127.0.0.1' and ep.port == plan['tcp_port'] for ep in endpoints):
            continue
        if not actor(event.common) or not interval[0] <= event.common.boot_ns <= interval[1]:
            raise ValueError('TCP probe actor, interval or result disagrees')
        # Native errno is Linux ABI data, even when replay runs on another OS.
        # EINPROGRESS is an attempt, never a successful connect observation.
        if event.errno and not (event.operation is NetworkOperation.CONNECT and event.errno == 115):
            raise ValueError('TCP probe syscall result disagrees')
        tcp_events.append(event)
        operations.add(event.operation)
        namespaces.add(event.common.network_namespace_inode)
    if operations != set(NetworkOperation):
        raise ValueError('TCP probe operation coverage is incomplete')
    pending_connects = [e for e in tcp_events if e.operation is NetworkOperation.CONNECT and e.errno == 115]
    for connect in pending_connects:
        if not any(e.operation is NetworkOperation.SEND and e.errno == 0
                   and e.bytes_transferred is not None and e.bytes_transferred > 0
                   and e.socket_cookie == connect.socket_cookie
                   and e.common.network_namespace_inode == connect.common.network_namespace_inode
                   and e.remote_endpoint == connect.remote_endpoint
                   and e.common.boot_ns > connect.common.boot_ns for e in tcp_events):
            raise ValueError('TCP asynchronous connect lacks a later same-socket successful transfer')
    responses = [r for r in capture.dns.records if r.record_type == 1]
    queries = capture.dns.query_attempts
    if len(capture.dns.records) != 2 or len(responses) != 1 or len(queries) != 1:
        raise ValueError('DNS probe query or response coverage disagrees')
    response, query = responses[0], queries[0]
    for record in (response, query):
        if (not actor(record) or record.query_payload != bytes.fromhex(plan['query_hex'])
                or record.server_port != plan['dns_port'] or record.server_address != b'\x7f\0\0\1' + b'\0' * 12
                or not interval[0] <= record.query_boot_ns <= interval[1] or record.result_errno):
            raise ValueError('DNS probe actor, query or endpoint disagrees')
        namespaces.add(record.network_namespace_inode)
    if (response.response_payload != bytes.fromhex(plan['response_hex'])
            or not response.query_boot_ns <= response.response_boot_ns <= interval[1]
            or response.socket_cookie != query.socket_cookie or response.query_boot_ns != query.query_boot_ns):
        raise ValueError('DNS probe response or exact query join disagrees')
    if len(namespaces) != 1 or next(iter(namespaces)) < 1:
        raise ValueError('network probe namespace disagrees')
    return {'tcp_operations': sorted(op.value for op in operations),
            'tcp_connect_inprogress_count': len(pending_connects), 'dns_wire_queries': 1,
            'dns_responses': 1, 'network_namespace_inode': next(iter(namespaces)), 'verification': 'pass'}
