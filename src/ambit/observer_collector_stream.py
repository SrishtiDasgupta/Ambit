"""Bounded, record-aligned ingestion from an observer-owned collector pipe.

This adapter knows transport framing, not event semantics or workflow identity.
The capture owner must authenticate the source context and choose a supported
native ABI before constructing it. EOF is transport closure, never proof that
the native channel was clean. No archive access occurs on this input path.
"""
from __future__ import annotations

from collections.abc import Callable
import fcntl
import os
import select
import stat
import time

from .observer_segment_storage import MAX_RECORD, SegmentWriter
from .observer_pipe_buffer import CollectorPipeBuffer
from .observer_storage_io import write_new
from .slurm_observer_service import _canonical


class CollectorStream:
    """Drain bounded batches; call poll from the owner's readiness/idle loop.

    Only a nonblocking read pipe is accepted. The caller retains ownership of
    its descriptor; this object owns a duplicate. Each poll reads at most 64KiB,
    so an active channel cannot indefinitely monopolize the polling loop.
    A production owner must schedule channels independently when disk stalls
    are possible. This class does not launch, signal or wait for workloads.
    """

    def __init__(self, descriptor: int, writer: SegmentWriter, *, encoding: str,
                 record_bytes: int | None = None, initial_bytes: bytes = b'',
                 prefetch_bytes: int = 0,
                 observe_fixed_block: Callable[[bytes, int], None] | None = None) -> None:
        if (encoding not in ('jsonl', 'fixed')
                or (encoding == 'jsonl' and record_bytes is not None)
                or (encoding == 'fixed' and (type(record_bytes) is not int
                    or not 1 <= record_bytes <= MAX_RECORD))):
            raise ValueError('unsupported native record framing')
        if not isinstance(initial_bytes, bytes) or len(initial_bytes) > MAX_RECORD + 65536:
            raise ValueError('invalid bounded collector context prefix')
        if type(prefetch_bytes) is not int or (prefetch_bytes != 0 and not 65536 <= prefetch_bytes <= 64 * 1024 * 1024):
            raise ValueError('invalid collector pipe memory budget')
        info = os.fstat(descriptor)
        flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
        if (not stat.S_ISFIFO(info.st_mode) or info.st_uid != writer.store.uid
                or flags & os.O_ACCMODE != os.O_RDONLY or not flags & os.O_NONBLOCK):
            raise ValueError('collector transport requires an owned nonblocking read pipe')
        if writer.closed or writer.failed:
            raise ValueError('storage writer is closed or failed')
        self.fd = os.dup(descriptor)
        os.set_inheritable(self.fd, False)
        self.writer = writer
        self.encoding = encoding
        self.record_bytes = record_bytes
        self.observe_fixed_block = observe_fixed_block
        self.pending = bytearray()
        self.bytes_read = 0
        self.records_written = 0
        self.closed = False
        self.maximum_poll_nanoseconds = 0
        self.maximum_ingest_poll_nanoseconds = 0
        self.pipe_buffer = None
        # The owner may have read the first context before constructing its
        # authenticated source bundle. Preserve every consumed byte exactly once.
        try:
            for offset in range(0, len(initial_bytes), 65536):
                block = initial_bytes[offset:offset + 65536]
                self.bytes_read += len(block)
                self.pending.extend(block)
                self._consume()
            if prefetch_bytes:
                self.pipe_buffer = CollectorPipeBuffer(self.fd, maximum_bytes=prefetch_bytes)
        except Exception as error:
            self._fail(type(error).__name__ + ': ' + str(error)[:512])
            raise

    def _report(self, status: str, *, started_ns: int | None = None) -> dict:
        if started_ns is not None:
            elapsed = time.monotonic_ns() - started_ns
            self.maximum_poll_nanoseconds = max(self.maximum_poll_nanoseconds, elapsed)
            if status in ('active', 'idle'):
                self.maximum_ingest_poll_nanoseconds = max(self.maximum_ingest_poll_nanoseconds, elapsed)
        return dict(schema_version='ambit.observer-collector-transport/v0.1',
            stream_id=self.writer.stream_id, encoding=self.encoding,
            record_bytes=self.record_bytes, status=status, bytes_read=self.bytes_read,
            records_written=self.records_written, pending_bytes=len(self.pending),
            native_channel_clean=None, measurement_complete=False,
            storage_pressure=dict(schema_version='ambit.observer-storage-pressure/v0.1',
                clock_kind='process-local-monotonic-duration',
                maximum_poll_nanoseconds=self.maximum_poll_nanoseconds,
                maximum_ingest_poll_nanoseconds=self.maximum_ingest_poll_nanoseconds,
                seal_count=self.writer.seal_count,
                maximum_seal_nanoseconds=self.writer.maximum_seal_nanoseconds,
                maximum_sync_nanoseconds=self.writer.maximum_sync_nanoseconds,
                maximum_enqueue_nanoseconds=self.writer.maximum_enqueue_nanoseconds,
                segment_write_batches=self.writer.write_batches,
                maximum_pending_publications=self.writer.maximum_pending_publications,
                maximum_publication_wait_nanoseconds=self.writer.maximum_publication_wait_nanoseconds,
                publication_mode=('background-local-commit' if self.writer.asynchronous_publication else 'synchronous'),
                publication_queue_limit=2 if self.writer.asynchronous_publication else 0,
                pipe_buffer=None if self.pipe_buffer is None else self.pipe_buffer.snapshot(),
                native_loss_cause_established=False))

    def _release(self) -> None:
        try:
            if self.pipe_buffer is not None:
                self.pipe_buffer.close()
        finally:
            self.closed = True
            os.close(self.fd)
            self.fd = -1

    def _fail(self, reason: str) -> None:
        # Preserve only the bounded, unadmitted transport tail. A failed append
        # may already have written part of its storage frame; abort preserves
        # that active segment too. Recovery must not concatenate these blindly.
        try:
            if self.pipe_buffer is not None:
                tail = self.pipe_buffer.take_tail()
                if tail:
                    write_new(self.writer.directory / 'transport-prefetch-tail.bin', tail)
            if self.pending:
                write_new(self.writer.directory / 'transport-tail.bin', bytes(self.pending))
            report = self._report('incomplete')
            report['reason'] = reason
            write_new(self.writer.directory / 'transport-failure.json', _canonical(report))
        finally:
            try:
                self.writer.abort()
            finally:
                self._release()

    def _consume(self) -> None:
        if self.encoding == 'fixed':
            available = len(self.pending) - len(self.pending) % self.record_bytes
            if available:
                before = self.writer.count
                block = bytes(self.pending[:available])
                if self.observe_fixed_block is not None:
                    self.observe_fixed_block(block, before)
                try:
                    self.writer.append_fixed_block(block, self.record_bytes)
                finally:
                    admitted = self.writer.count - before
                    self.records_written += admitted
                    del self.pending[:admitted * self.record_bytes]
            return
        offset = 0
        positions = []
        records = []
        framing_error = None
        try:
            cursor = 0
            try:
                while cursor < len(self.pending):
                    if self.encoding == 'jsonl':
                        end = self.pending.find(b'\n', cursor)
                        if end < 0:
                            if len(self.pending) - cursor >= MAX_RECORD:
                                raise ValueError('native record exceeds framing bound')
                            break
                        end += 1
                    else:
                        end = cursor + self.record_bytes
                        if end > len(self.pending):
                            break
                    if end - cursor > MAX_RECORD:
                        raise ValueError('native record exceeds framing bound')
                    records.append(bytes(self.pending[cursor:end]))
                    positions.append(end)
                    cursor = end
            except ValueError as error:
                framing_error = error
            if records:
                before = self.writer.count
                try:
                    self.writer.append_many(records)
                finally:
                    admitted = self.writer.count - before
                    self.records_written += admitted
                    if admitted:
                        offset = positions[admitted - 1]
            if framing_error is not None:
                raise framing_error
        finally:
            # Consume only fully admitted records, including when a later
            # record fails. Exact pending bytes remain for the failure report.
            del self.pending[:offset]

    def poll(self, *, now: float | None = None) -> dict:
        """Read one batch and rotate on idle; never wait for archive delivery."""
        if self.closed:
            raise ValueError('collector transport is closed')
        started_ns = time.monotonic_ns()
        try:
            self.writer.rotate_if_due(now=now)
            try:
                chunk = (os.read(self.fd, 64 * 1024) if self.pipe_buffer is None
                         else self.pipe_buffer.read())
            except (BlockingIOError, InterruptedError):
                return self._report('idle', started_ns=started_ns)
            if chunk:
                self.bytes_read += len(chunk)
                self.pending.extend(chunk)
                self._consume()
                return self._report('active', started_ns=started_ns)
            if self.pending:
                raise ValueError('collector EOF contains an incomplete native record')
            self.writer.close()
            report = self._report('eof', started_ns=started_ns)
            write_new(self.writer.directory / 'transport-terminal.json', _canonical(report))
            self._release()
            return report
        except Exception as error:
            self.maximum_poll_nanoseconds = max(self.maximum_poll_nanoseconds,
                time.monotonic_ns() - started_ns)
            self._fail(type(error).__name__ + ': ' + str(error)[:512])
            raise

    def wait_readable(self, timeout: float) -> bool:
        """Wake for input readiness, bounded for owner stop/housekeeping checks.

        A prefetch reader may already own bytes while the native pipe is empty;
        in that case wait on its condition rather than the underlying descriptor.
        EOF/error readiness is not an admission or clean-source acknowledgement.
        """
        if self.closed:
            raise ValueError('collector transport is closed')
        if type(timeout) not in (int, float) or not 0 <= timeout <= 1:
            raise ValueError('invalid collector input wait timeout')
        if self.pipe_buffer is not None:
            return self.pipe_buffer.wait_readable(timeout)
        try:
            return bool(select.select([self.fd], [], [], timeout)[0])
        except InterruptedError:
            return False

    def abort(self) -> None:
        """Stop this storage adapter; never signal its producer or workload."""
        if not self.closed:
            self._fail('capture owner aborted transport before observed EOF')
