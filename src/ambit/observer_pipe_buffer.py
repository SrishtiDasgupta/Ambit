"""Bounded observer-owned pipe read-ahead; no durability or loss-free claim."""
from __future__ import annotations

from collections import deque
import fcntl
import os
import select
import stat
import threading
import time


DEFAULT_PREFETCH_BYTES = 16 * 1024 * 1024


class CollectorPipeBuffer:
    """One reader drains a nonblocking pipe while local segment commits wait.

    Queue saturation waits only this observer reader; native reservation loss
    remains possible and must still be reported. Bytes in memory have not been
    durably acknowledged. A single consumer owns read/take_tail/close calls.
    """

    def __init__(self, descriptor: int, *, maximum_bytes: int) -> None:
        if type(maximum_bytes) is not int or not 65536 <= maximum_bytes <= 64 * 1024 * 1024:
            raise ValueError('invalid collector pipe memory budget')
        info = os.fstat(descriptor)
        flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
        if (not stat.S_ISFIFO(info.st_mode) or info.st_uid != os.geteuid()
                or flags & os.O_ACCMODE != os.O_RDONLY or not flags & os.O_NONBLOCK):
            raise ValueError('read-ahead requires an owned nonblocking collector pipe')
        self.maximum_bytes = maximum_bytes
        self.fd = os.dup(descriptor)
        os.set_inheritable(self.fd, False)
        self.condition = threading.Condition()
        self.chunks: deque[bytes] = deque()
        self.queued = self.high_water = self.received = self.wait_ns = self.tail_bytes = 0
        self.eof = self.stopping = False
        self.error: Exception | None = None
        self.thread = threading.Thread(target=self._run, name='ambit-collector-pipe-reader')
        try:
            self.thread.start()
        except BaseException:
            os.close(self.fd)
            raise

    def _run(self) -> None:
        try:
            while True:
                with self.condition:
                    if self.queued == self.maximum_bytes and not self.stopping:
                        started = time.monotonic_ns()
                        self.condition.wait_for(lambda: self.stopping or self.queued < self.maximum_bytes)
                        self.wait_ns += time.monotonic_ns() - started
                    if self.stopping:
                        return
                    allowance = min(65536, self.maximum_bytes - self.queued)
                try:
                    if not select.select([self.fd], [], [], .02)[0]:
                        continue
                    chunk = os.read(self.fd, allowance)
                except (BlockingIOError, InterruptedError):
                    continue
                with self.condition:
                    if not chunk:
                        self.eof = True
                        self.condition.notify_all()
                        return
                    # Even if close was requested during read, retain these
                    # already consumed bytes for explicit failure-tail custody.
                    self.chunks.append(chunk)
                    self.queued += len(chunk)
                    self.received += len(chunk)
                    self.high_water = max(self.high_water, self.queued)
                    self.condition.notify_all()
        except Exception as error:
            with self.condition:
                self.error = error
                self.condition.notify_all()
        finally:
            os.close(self.fd)

    def read(self) -> bytes:
        with self.condition:
            if self.chunks:
                # A producer's individual write/read sizes are not an output
                # batch boundary. Consume up to64KiB already queued, without
                # waiting for new bytes, so backlog becomes full storage writes
                # rather than thousands of tiny poll/append transactions.
                parts = []
                remaining = 65536
                while self.chunks and remaining:
                    head = self.chunks.popleft()
                    if len(head) > remaining:
                        parts.append(head[:remaining])
                        self.chunks.appendleft(head[remaining:])
                        remaining = 0
                    else:
                        parts.append(head)
                        remaining -= len(head)
                chunk = b''.join(parts)
                self.queued -= len(chunk)
                self.condition.notify_all()
                return chunk
            if self.error is not None:
                raise self.error
            if self.eof:
                return b''
            if self.stopping:
                raise ValueError('collector pipe reader is closed before EOF')
            raise BlockingIOError('collector pipe buffer is not yet readable')

    def wait_readable(self, timeout: float) -> bool:
        """Wait for queued data, EOF or error without consuming any bytes."""
        if type(timeout) not in (int, float) or not 0 <= timeout <= 1:
            raise ValueError('invalid collector input wait timeout')
        with self.condition:
            return self.condition.wait_for(
                lambda: bool(self.chunks) or self.eof or self.error is not None or self.stopping,
                timeout=timeout)

    def snapshot(self) -> dict:
        with self.condition:
            return dict(schema_version='ambit.observer-pipe-buffer/v0.1',
                maximum_bytes=self.maximum_bytes, queued_bytes=self.queued,
                maximum_queued_bytes=self.high_water, bytes_received=self.received,
                backpressure_wait_nanoseconds=self.wait_ns,
                end_of_stream_observed=self.eof, reader_failed=self.error is not None,
                retained_tail_bytes=self.tail_bytes, memory_bytes_are_durable=False)

    def close(self) -> None:
        with self.condition:
            self.stopping = True
            self.condition.notify_all()
        self.thread.join(5)
        if self.thread.is_alive():
            raise RuntimeError('owned collector pipe reader did not stop')

    def take_tail(self) -> bytes:
        self.close()
        with self.condition:
            tail = b''.join(self.chunks)
            self.chunks.clear()
            self.queued = 0
            self.tail_bytes += len(tail)
            return tail
