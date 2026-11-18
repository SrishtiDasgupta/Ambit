"""Actual pipe bytes and archived replay; no kernel readiness claim."""
import hashlib
import errno
import json
import os
import select
import subprocess
import sys
import threading
import uuid

import pytest

from src.ambit import observer_segment_storage as storage
from src.ambit.observer_collector_stream import CollectorStream


def fixture(tmp_path, **settings):
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
    context = dict(source_host='fixture-host', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='fixture-channel',
        capture_session_id='fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'native-context-fixture').hexdigest())
    writer = storage.SegmentWriter(store, context, context_payload=b'native-context-fixture',
        segment_bytes=64, interval_seconds=1)
    read_fd, write_fd = os.pipe()
    os.set_blocking(read_fd, False)
    stream = CollectorStream(read_fd, writer, **settings)
    os.close(read_fd)  # The adapter owns a separate descriptor.
    return store, archive, writer, stream, write_fd


def replay(store, archive, writer):
    drain(store, archive)
    pin = storage.publish_stream_terminal(store, archive, writer.stream_id)
    return list(storage.iter_archive_records(archive, writer.stream_id,
        expected_terminal_sha256=pin))


def drain(store, archive, **options):
    for _ in range(1000):
        result = storage.deliver_once(store, archive, **options)
        if result['status'] == 'idle':
            return
        assert result['status'] == 'acknowledged', result
    pytest.fail('delivery did not become idle within the fixture bound')


@pytest.mark.parametrize('prefetch', [0, 65536], ids=['native-pipe', 'prefetched-data'])
def test_readiness_wait_does_not_consume_bytes_and_wakes_for_data_and_eof(tmp_path, prefetch):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='fixed', record_bytes=4,
        prefetch_bytes=prefetch)
    try:
        assert stream.wait_readable(0) is False
        os.write(fd, b'1234')
        if stream.pipe_buffer is not None:
            # Prove waiting uses the already-prefetched bytes even when its
            # native pipe is no longer readable and its producer remains open.
            with stream.pipe_buffer.condition:
                assert stream.pipe_buffer.condition.wait_for(
                    lambda: stream.pipe_buffer.queued == 4, timeout=3)
            assert select.select([stream.fd], [], [], 0)[0] == []
        assert stream.wait_readable(1) is True
        assert stream.bytes_read == stream.records_written == 0
        assert stream.poll()['records_written'] == 1
        os.close(fd)
        fd = -1
        assert stream.wait_readable(1) is True
        assert stream.poll()['status'] == 'eof'
        assert replay(store, archive, writer) == [b'1234']
        with pytest.raises(ValueError, match='closed'):
            stream.wait_readable(0)
    finally:
        if fd >= 0:
            os.close(fd)
        stream.abort()


@pytest.mark.parametrize('timeout', [True, -1, float('nan'), float('inf'), 2,
    pytest.param(10**1000, id='huge-integer'), '0.1'])
def test_invalid_readiness_wait_cannot_change_stream_state(tmp_path, timeout):
    _, _, _, stream, fd = fixture(tmp_path, encoding='fixed', record_bytes=4)
    try:
        with pytest.raises(ValueError, match='wait timeout'):
            stream.wait_readable(timeout)
        assert not stream.closed and stream.bytes_read == 0
    finally:
        os.close(fd)
        stream.abort()


def test_waiting_consumer_wakes_on_later_pipe_data(tmp_path):
    _, _, _, stream, fd = fixture(tmp_path, encoding='fixed', record_bytes=4)
    entering = threading.Event()
    outcome = []
    def wait():
        entering.set()
        outcome.append(stream.wait_readable(1))
    consumer = threading.Thread(target=wait)
    try:
        consumer.start()
        assert entering.wait(3)
        os.write(fd, b'1234')
        consumer.join(3)
        assert not consumer.is_alive() and outcome == [True]
        assert stream.poll()['records_written'] == 1
    finally:
        os.close(fd)
        consumer.join(3)
        stream.abort()


@pytest.mark.parametrize('encoding,record_bytes,records', [
    ('jsonl', None, [b'{"a":1}\n', b'{"a":1}\n', b'{"unicode":"\xe2\x82\xac"}\n']),
    ('fixed', 7, [b'\x00\x01\x02\x03\x04\x05\x06'] * 20),
])
def test_fragmented_input_preserves_exact_native_records(tmp_path, encoding, record_bytes, records):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding=encoding, record_bytes=record_bytes)
    try:
        for byte in b''.join(records):
            os.write(fd, bytes([byte]))
            stream.poll()
        os.close(fd)
        result = stream.poll()
        assert result['status'] == 'eof'
        assert result['records_written'] == len(records)
        assert result['native_channel_clean'] is None
        assert result['measurement_complete'] is False
        assert replay(store, archive, writer) == records
    finally:
        stream.abort()


@pytest.mark.parametrize('encoding,record_bytes,whole,tail', [
    ('jsonl', None, b'{"ok":1}\n', b'{"unfinished":'),
    ('fixed', 4, b'1234', b'12'),
])
def test_eof_with_partial_record_preserves_tail_without_false_terminal(tmp_path, encoding, record_bytes, whole, tail):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding=encoding, record_bytes=record_bytes)
    os.write(fd, whole)
    stream.poll()
    stream.poll(now=writer.opened_at + 2)  # Publish the valid prefix while producer is idle.
    os.write(fd, tail)
    os.close(fd)
    assert stream.wait_readable(1) is True
    assert stream.closed is False
    with pytest.raises(ValueError, match='incomplete native record'):
        stream.poll()
        stream.poll()
    assert (writer.directory / 'transport-tail.bin').read_bytes() == tail
    failure = json.loads((writer.directory / 'transport-failure.json').read_bytes())
    assert failure['records_written'] == 1 and failure['native_channel_clean'] is None
    assert not (writer.directory / 'terminal.json').exists()
    assert len(store.segments(writer.stream_id)) == 1
    assert storage.deliver_once(store, archive)['status'] == 'acknowledged'
    with pytest.raises(ValueError, match='terminal is absent'):
        storage.publish_stream_terminal(store, archive, writer.stream_id)


def test_idle_rollover_and_delivery_do_not_wait_for_collector_exit(tmp_path):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    try:
        os.write(fd, b'{"first":1}\n')
        stream.poll()
        assert stream.poll(now=writer.opened_at + 2)['status'] == 'idle'
        assert storage.deliver_once(store, archive)['status'] == 'acknowledged'
        storage.reclaim_acknowledged(store, archive)
        os.write(fd, b'{"later":2}\n')
        stream.poll()
        os.close(fd)
        stream.poll()
        assert replay(store, archive, writer) == [b'{"first":1}\n', b'{"later":2}\n']
    finally:
        stream.abort()


def test_exited_real_producer_is_not_reported_as_clean_native_capture(tmp_path):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    child = subprocess.Popen([sys.executable, '-I', '-S', '-c',
        'import os,sys; os.write(int(sys.argv[1]),b"{}\\nunfinished")', str(fd)], pass_fds=(fd,))
    os.close(fd)
    assert child.wait(timeout=5) == 0
    with pytest.raises(ValueError, match='incomplete native record'):
        while not stream.closed:
            stream.poll()
    assert writer.count == 1
    assert not (writer.directory / 'terminal.json').exists()


def test_archive_outage_does_not_stop_input_or_change_occurrences(tmp_path, monkeypatch):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    accept = archive.accept
    monkeypatch.setattr(archive, 'accept', lambda *args: (_ for _ in ()).throw(OSError('offline')))
    records = [b'{"same":1}\n'] * 31
    for record in records:
        os.write(fd, record)
        stream.poll()
    assert storage.deliver_once(store, archive, now=1)['status'] == 'retry-pending'
    os.close(fd)
    stream.poll()
    assert writer.count == len(records)
    monkeypatch.setattr(archive, 'accept', accept)
    drain(store, archive, now=1000)
    assert replay(store, archive, writer) == records


def test_adapter_rejects_regular_file_without_consuming_it(tmp_path):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    os.close(fd)
    stream.abort()
    path = tmp_path / 'input'
    path.write_bytes(b'{}\n')
    source = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        with pytest.raises(ValueError, match='nonblocking read pipe'):
            CollectorStream(source, writer, encoding='jsonl')
        assert os.lseek(source, 0, os.SEEK_CUR) == 0
    finally:
        os.close(source)


def test_caller_abort_retains_buffer_and_cannot_publish_terminal(tmp_path):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    try:
        os.write(fd, b'part')
        stream.poll()
        stream.abort()
        assert (writer.directory / 'transport-tail.bin').read_bytes() == b'part'
        assert not (writer.directory / 'terminal.json').exists()
        with pytest.raises(ValueError, match='closed'):
            stream.poll()
    finally:
        os.close(fd)


def test_disk_failure_keeps_exact_unadmitted_record_and_partial_storage_frame(tmp_path, monkeypatch):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    real_write = os.write
    damaged = False

    def write_then_full(descriptor, payload):
        nonlocal damaged
        if descriptor == writer.fd:
            if not damaged:
                damaged = True
                # A real short batch write completes the first record frame,
                # then writes three bytes of the next frame before ENOSPC.
                return real_write(descriptor, payload[:8 + len(b'{"first":1}\n') + 3])
            raise OSError(errno.ENOSPC, 'fixture disk full')
        return real_write(descriptor, payload)

    monkeypatch.setattr(os, 'write', write_then_full)
    try:
        os.write(fd, b'{"first":1}\n{"second":2}\n')
        with pytest.raises(OSError, match='disk full'):
            stream.poll()
        assert stream.closed and writer.failed
        assert (writer.directory / 'transport-tail.bin').read_bytes() == b'{"second":2}\n'
        assert json.loads((writer.directory / 'transport-failure.json').read_bytes())['records_written'] == 1
        assert list(writer.directory.glob('*.partial'))
        assert not (writer.directory / 'terminal.json').exists()
        assert store.segments(writer.stream_id) == []
    finally:
        os.close(fd)


def test_clean_transport_eof_does_not_invent_native_health_or_terminal_event(tmp_path):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    os.write(fd, b'{"record_kind":"observation"}\n')
    os.close(fd)
    assert stream.poll()['status'] == 'active'
    result = stream.poll()
    assert result['status'] == 'eof' and result['native_channel_clean'] is None
    assert replay(store, archive, writer) == [b'{"record_kind":"observation"}\n']
    assert result['measurement_complete'] is False


@pytest.mark.parametrize('encoding,size', [('unknown', None), ('fixed', 0), ('jsonl', 4)])
def test_unknown_framing_is_refused_before_reading(tmp_path, encoding, size):
    store, archive, writer, stream, fd = fixture(tmp_path, encoding='jsonl')
    try:
        with pytest.raises(ValueError, match='record framing'):
            CollectorStream(stream.fd, writer, encoding=encoding, record_bytes=size)
    finally:
        os.close(fd)
        stream.abort()
