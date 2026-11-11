"""Closed network stress workloads and loss assertions for trusted qualification.

These assertions require the caller to independently replay native sources first.
No synthetic terminal or workload claim establishes capture loss.
"""
from __future__ import annotations

import socket

from .controller_qualification_network_probes import probe_plan

NETWORK_LOSS_CASES = {
    'dns-loss': 'dns',
    'shutdown-loss': 'socket-connect-shutdown',
    'transfer-loss': 'socket-lifecycle-transfer',
}


def assess_network_loss(role: str, returncode: int, receipt: dict, terminal: dict) -> dict:
    lost = terminal.get('ring_reservation_failures')
    if (role not in NETWORK_LOSS_CASES.values() or type(returncode) is not int or returncode != 0
            or receipt['network_channel_clean'] is not False
            or role not in receipt['channel']['failed_roles']
            or terminal.get('disposition') != 'detected-incomplete'
            or type(lost) is not int or lost <= 0):
        raise ValueError('network loss requires successful task and replayed target ring loss')
    return {'channel': role, 'task_returncode': returncode, 'target_lost_record_count': lost,
            'network_channel_clean': False, 'event_channels_clean': False,
            'network_loss_qualified': True, 'full_workflow_qualified': False}


def stress_network(case: str, iterations: int, dns_port: int) -> None:
    if case not in NETWORK_LOSS_CASES or type(iterations) is not int or iterations != 20000:
        raise ValueError('network stress declaration is invalid')
    plan = probe_plan(dns_port)
    if case == 'dns-loss':
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            server.bind(('127.0.0.1', dns_port))
            server.settimeout(3); client.settimeout(3)
            query, response = bytes.fromhex(plan['query_hex']), bytes.fromhex(plan['response_hex'])
            for _ in range(iterations):
                client.sendto(query, server.getsockname())
                message, peer = server.recvfrom(2048)
                if message != query: raise ValueError('DNS stress query disagrees')
                server.sendto(response, peer)
                message, peer = client.recvfrom(2048)
                if message != response or peer != server.getsockname():
                    raise ValueError('DNS stress response disagrees')
    elif case == 'transfer-loss':
        left, right = socket.socketpair()
        with left, right:
            left.settimeout(3); right.settimeout(3)
            for _ in range(iterations):
                left.sendall(b'x')
                if right.recv(1) != b'x': raise ValueError('transfer stress payload disagrees')
    else:
        # AF_UNIX socketpair avoids TIME_WAIT/ephemeral-port exhaustion while
        # exercising the same shutdown producer and its actual fixed-size ring.
        for _ in range(iterations):
            left, right = socket.socketpair()
            with left, right:
                left.shutdown(socket.SHUT_RDWR)
                right.shutdown(socket.SHUT_RDWR)
