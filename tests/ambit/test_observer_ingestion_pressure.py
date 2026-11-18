"""Real ledger contention and pipe backpressure, not simulated sensor loss.

These tests diagnose the storage critical path. They make no Linux ring-buffer
or workload-attribution claim. The database lock is released by the test owner;
no collector or workflow is stopped to induce the wait.
"""
from contextlib import contextmanager
import hashlib
import json
import os
import threading
import time
import uuid

import pytest

from src.ambit.observer_collector_stream import CollectorStream
from src.ambit import observer_segment_storage as storage


class TracedStore(storage.SegmentStore):
    """Observe actual SQLite transaction entry without replacing database I/O."""

    traced_thread = None

    @contextmanager
    def connection(self):
        with super().connection() as db:
            def observe(statement):
                if (threading.get_ident() == self.traced_thread
                        and statement == 'BEGIN IMMEDIATE'):
                    self.transaction_entered.set()
            db.set_trace_callback(observe)
            yield db


@pytest.mark.parametrize('prefetch_bytes', [0, 2 * 1024 * 1024])
def test_real_ledger_wait_is_visible_and_pipe_bytes_replay_exactly(tmp_path, prefetch_bytes):
    store = TracedStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    store.transaction_entered = threading.Event()
    context = dict(source_host='fixture', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='filesystem',
        capture_session_id='pressure-fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'fixture-context').hexdigest())
    writer = storage.SegmentWriter(store, context, context_payload=b'fixture-context',
        segment_bytes=1024 * 1024, interval_seconds=1)
    read_fd, write_fd = os.pipe()
    os.set_blocking(read_fd, False)
    stream = CollectorStream(read_fd, writer, encoding='fixed', record_bytes=32,
        prefetch_bytes=prefetch_bytes)
    os.close(read_fd)
    worker = None
    completed = threading.Event()
    errors = []
    expected = [b'a' * 32, b'b' * 32]
    try:
        os.write(write_fd, expected[0])
        deadline = time.monotonic() + 5
        while stream.records_written != 1:
            assert time.monotonic() < deadline
            stream.poll()
            time.sleep(.001)
        os.write(write_fd, expected[1])
        with store.connection() as holder:
            holder.execute('BEGIN IMMEDIATE')
            try:
                def poll_while_locked():
                    store.traced_thread = threading.get_ident()
                    try:
                        stream.poll(now=writer.opened_at + 2)
                    except BaseException as error:
                        errors.append(error)
                    finally:
                        completed.set()
                worker = threading.Thread(target=poll_while_locked)
                worker.start()
                assert store.transaction_entered.wait(5), 'writer did not enter real enqueue'
                # At this checkpoint SQLite is waiting for the held write lock.
                # No injected sleep or mocked fsync is used to stop input reads.
                os.set_blocking(write_fd, False)
                saturated = False
                deadline = time.monotonic() + 5
                for _ in range(131072):
                    try:
                        assert os.write(write_fd, b'c' * 32) == 32
                        expected.append(b'c' * 32)
                    except BlockingIOError:
                        if prefetch_bytes:
                            assert time.monotonic() < deadline
                            time.sleep(.001)
                            continue
                        saturated = True
                        break
                    if prefetch_bytes and len(expected) >= 4098:
                        break
                if prefetch_bytes:
                    # The disk/ledger consumer is still blocked, yet the actual
                    # independent pipe reader accepts more than one read batch.
                    while stream.pipe_buffer.snapshot()['queued_bytes'] < 128 * 1024:
                        assert time.monotonic() < deadline
                        time.sleep(.001)
                    assert stream.pipe_buffer.snapshot()['maximum_queued_bytes'] <= prefetch_bytes
                else:
                    assert saturated, 'bounded real producer did not encounter pipe backpressure'
                assert not completed.is_set(), 'ledger wait did not block this input reader'
            finally:
                holder.execute('ROLLBACK')
        worker.join(5)
        assert not worker.is_alive() and not errors, errors
        os.close(write_fd)
        write_fd = -1
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            report = stream.poll()
            if report['status'] == 'eof':
                break
            if report['status'] == 'idle':
                time.sleep(.001)
        else:
            raise AssertionError('retained pipe bytes did not close')
        pressure = report['storage_pressure']
        assert pressure['schema_version'] == 'ambit.observer-storage-pressure/v0.1'
        assert pressure['maximum_enqueue_nanoseconds'] > 0
        assert pressure['maximum_seal_nanoseconds'] >= pressure['maximum_enqueue_nanoseconds']
        assert pressure['maximum_poll_nanoseconds'] >= pressure['maximum_enqueue_nanoseconds']
        assert pressure['native_loss_cause_established'] is False
        assert pressure['seal_count'] >= 2
        terminal = json.loads((writer.directory / 'transport-terminal.json').read_bytes())
        assert terminal['storage_pressure'] == pressure
        archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
        while True:
            delivery = storage.deliver_once(store, archive)
            if delivery['status'] == 'idle':
                break
            assert delivery['status'] == 'acknowledged', delivery
        pin = storage.publish_stream_terminal(store, archive, writer.stream_id)
        assert list(storage.iter_archive_records(archive, writer.stream_id,
            expected_terminal_sha256=pin)) == expected
    finally:
        if write_fd >= 0:
            os.close(write_fd)
        if worker is not None:
            worker.join(12)
        stream.abort()


def test_idle_poll_reports_no_completed_seal_and_no_native_loss_claim(tmp_path):
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    context = dict(source_host='fixture', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='filesystem',
        capture_session_id='idle-fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'fixture-context').hexdigest())
    writer = storage.SegmentWriter(store, context, context_payload=b'fixture-context')
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    stream = CollectorStream(reader, writer, encoding='fixed', record_bytes=32)
    os.close(reader)
    try:
        report = stream.poll()
        assert report['status'] == 'idle'
        assert report['storage_pressure']['seal_count'] == 0
        assert report['storage_pressure']['maximum_enqueue_nanoseconds'] == 0
        assert report['storage_pressure']['native_loss_cause_established'] is False
        os.close(producer)
        producer = -1
        assert stream.poll()['status'] == 'eof'
    finally:
        if producer >= 0:
            os.close(producer)
        stream.abort()


def test_aborted_buffered_reader_preserves_prefetched_bytes_separately(tmp_path):
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    context = dict(source_host='fixture', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='filesystem',
        capture_session_id='aborted-fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'fixture-context').hexdigest())
    writer = storage.SegmentWriter(store, context, context_payload=b'fixture-context')
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    stream = CollectorStream(reader, writer, encoding='fixed', record_bytes=32, prefetch_bytes=65536)
    os.close(reader)
    raw = b'retained-unadmitted-bytes'
    try:
        os.write(producer, raw)
        deadline = time.monotonic() + 5
        while stream.pipe_buffer.snapshot()['bytes_received'] != len(raw):
            assert time.monotonic() < deadline
            time.sleep(.001)
        stream.abort()
        assert (writer.directory / 'transport-prefetch-tail.bin').read_bytes() == raw
        report = json.loads((writer.directory / 'transport-failure.json').read_bytes())
        assert report['records_written'] == 0
        assert report['storage_pressure']['pipe_buffer']['retained_tail_bytes'] == len(raw)
        assert report['native_channel_clean'] is None and not report['measurement_complete']
        assert not stream.pipe_buffer.thread.is_alive()
        assert not (writer.directory / 'terminal.json').exists()
    finally:
        os.close(producer)
        stream.abort()
