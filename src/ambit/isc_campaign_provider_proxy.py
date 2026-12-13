"""One local, credential-checked Unix socket per supervised Hermes process."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import socket
import stat
import struct
import threading
import uuid

KEY = Path('/etc/ambit/provider/blablador.key')
SOCKET_DIR = Path('/run/ambit-provider')
ENV_SOCKET = 'AMBIT_PROVIDER_SOCKET'
LOCAL_BASE = 'http://localhost/v1'
MAX_REQUEST = 32 << 20
MAX_RESPONSE = 64 << 20
CREDENTIALS = struct.Struct('3i')


def send_frame(conn: socket.socket, payload: bytes) -> None:
    conn.sendall(struct.pack('!I', len(payload)))
    conn.sendall(payload)


def read_frame(conn: socket.socket, limit: int, read=None) -> bytes:
    def exact(size):
        data = bytearray()
        while len(data) < size:
            block = (read or conn.recv)(min(65536, size - len(data)))
            if not block:
                raise EOFError('Short provider frame')
            data.extend(block)
        return bytes(data)
    length, = struct.unpack('!I', exact(4))
    if length > limit:
        raise ValueError('Provider frame exceeds limit')
    return exact(length)


def receive_request(conn: socket.socket, pid: int, uid: int) -> bytes:
    def authenticated(size):
        data, control, flags, _ = conn.recvmsg(size, socket.CMSG_SPACE(CREDENTIALS.size))
        identities = [CREDENTIALS.unpack(value)[:2] for level, kind, value in control
                      if level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS]
        if flags & socket.MSG_CTRUNC or identities != [(pid, uid)]:
            raise PermissionError('Unauthorized provider request')
        return data
    return read_frame(conn, MAX_REQUEST, authenticated)


def exchange(path: str, body: bytes) -> tuple[int, str, bytes]:
    status, content_type, payload, _ = exchange_with_headers(path, body)
    return status, content_type, payload


def exchange_with_headers(path: str, body: bytes) -> tuple[int, str, bytes, str | None]:
    """The client protocol contains only the JSON request body."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(180)
        conn.connect(path)
        send_frame(conn, body)
        status, content_type = json.loads(read_frame(conn, 4096))
        payload = read_frame(conn, MAX_RESPONSE)
        # One connection carries one response. Older proxies close after the body.
        hint = None
        if status == 429 and conn.recv(1, socket.MSG_PEEK):
            hint = read_frame(conn, 1024).decode("ascii")
        return status, content_type, payload, hint


def forward(body: bytes, key: str) -> tuple[int, str, bytes]:
    status, content_type, payload, _ = forward_with_headers(body, key)
    return status, content_type, payload


def forward_with_headers(body: bytes, key: str) -> tuple[int, str, bytes, str | None]:
    conn = http.client.HTTPSConnection('api.blablador.fz-juelich.de', timeout=150)
    try:
        conn.request('POST', '/v1/chat/completions', body=body,
                     headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        payload = response.read(MAX_RESPONSE + 1)
        if len(payload) > MAX_RESPONSE:
            raise ValueError('Oversize upstream response')
        hint = response.getheader('Retry-After') if response.status == 429 else None
        return response.status, response.getheader('Content-Type', 'application/json'), payload, hint
    finally:
        conn.close()


def send_response(conn: socket.socket, status: int, content_type: str, payload: bytes,
                  retry_after: str | None = None) -> None:
    send_frame(conn, json.dumps([status, content_type]).encode())
    send_frame(conn, payload)
    if status == 429 and retry_after and len(retry_after) <= 1024 and retry_after.isascii() and retry_after.isprintable():
        send_frame(conn, retry_after.encode('ascii'))


def load_key(path: Path) -> str:
    for directory in path.parents:
        info = directory.lstat()
        if info.st_uid or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022:
            raise PermissionError('Unsafe credential directory')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)) as src:
        info = os.fstat(src.fileno())
        if info.st_uid or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise PermissionError('Unsafe provider credential')
        key = src.read(8193).strip()
    if not key or len(key) > 8192 or any(c.isspace() for c in key):
        raise ValueError('Invalid provider credential')
    return key


class ProviderProxy:
    def __init__(self, receiver, *, credential=KEY, upstream=forward_with_headers):
        self.receiver = receiver
        self.credential = credential
        self.key = None
        self.upstream = upstream
        self.path = SOCKET_DIR / (uuid.uuid4().hex + '.sock')
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        self.listener.bind(str(self.path))
        os.chmod(self.path, 0o666)
        self.listener.listen(8)
        self.listener.settimeout(0.2)
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        # Read only after the supervisor has forked and enrolled Hermes.
        self.key = load_key(self.credential)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except socket.timeout:
                continue
            with conn:
                conn.settimeout(10)
                try:
                    pid, uid, _ = CREDENTIALS.unpack(conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, CREDENTIALS.size))
                    if not self.receiver.authorized(pid, uid):
                        continue
                    body = receive_request(conn, pid, uid)
                    if not self.receiver.authorized(pid, uid):
                        continue
                    try:
                        result = self.upstream(body, self.key)
                    except (OSError, ValueError, http.client.HTTPException):
                        result = (502, 'application/json', b'{"error":"provider unavailable"}')
                    send_response(conn, *result)
                except (OSError, EOFError, ValueError):
                    continue

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join()
        self.key = None
        self.listener.close()
        self.path.unlink(missing_ok=True)
