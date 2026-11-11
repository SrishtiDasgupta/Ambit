"""Gateway-side inventory protocol; receipts are registration, not execution proof."""
from __future__ import annotations

import json
import socket
import struct
from pathlib import Path
from typing import Callable

from .storage.json_controller_scheduler_operation import encode_controller_scheduler_operation

REQUEST = 'ambit.controller-scheduler-inventory-request/v0.1'
RESPONSE = 'ambit.controller-scheduler-inventory-response/v0.1'


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


class LocalInventoryClient:
    def __init__(self, run_id: str, exchange: Callable[[bytes], bytes]) -> None:
        self.run_id, self.exchange = run_id, exchange
        self.sequence = None

    def _send(self, action: str, fields: dict) -> dict:
        payload = canonical({'schema_version': REQUEST, 'run_id': self.run_id, 'action': action, **fields})
        raw = self.exchange(payload)
        response = json.loads(raw)
        if (canonical(response) != raw or set(response) != {'schema_version', 'run_id', 'action', 'sequence', 'verification'}
                or response['schema_version'] != RESPONSE or response['run_id'] != self.run_id
                or response['action'] != action or response['verification'] != 'pass'
                or type(response['sequence']) is not int or response['sequence'] < 1):
            raise ValueError('scheduler inventory acknowledgement is invalid')
        return response

    def begin(self, request, destination: Path) -> int:
        if self.sequence is not None:
            raise ValueError('scheduler inventory client already registered an attempt')
        response = self._send('begin', {'request': json.loads(encode_controller_scheduler_operation(request)),
                                       'destination': str(destination)})
        self.sequence = response['sequence']
        return self.sequence

    def complete(self, result) -> None:
        response = self._send('complete', {'sequence': self.sequence, 'manifest_sha256': result.manifest_sha256})
        if response['sequence'] != self.sequence:
            raise ValueError('scheduler inventory completion sequence disagrees')


class SocketInventoryClient(LocalInventoryClient):
    def __init__(self, run_id: str, socket_path: Path) -> None:
        if not socket_path.is_absolute() or '..' in socket_path.parts:
            raise ValueError('scheduler inventory socket path is invalid')
        self.socket_path = socket_path
        super().__init__(run_id, self._exchange)

    def _exchange(self, payload: bytes) -> bytes:
        if len(payload) > 65536:
            raise ValueError('scheduler inventory request is oversized')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(30)
            connection.connect(str(self.socket_path))
            peer = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if peer[1] != 0:
                raise ValueError('scheduler inventory receiver is not root-authenticated')
            connection.sendall(payload)
            result = bytearray()
            while len(result) <= 65536 and not result.endswith(b'\n'):
                block = connection.recv(min(4096, 65537 - len(result)))
                if not block:
                    break
                result.extend(block)
        if not result.endswith(b'\n') or result.count(b'\n') != 1 or len(result) > 65536:
            raise ValueError('scheduler inventory response is incomplete')
        return bytes(result)
