"""Fixed-width block ingestion must retain the existing per-record disk format."""
import errno
import hashlib
import json
import os
import uuid

import pytest

from src.ambit import observer_segment_storage as storage
from src.ambit.observer_collector_stream import CollectorStream


def make_writer(path, *, asynchronous=False):
    store = storage.SegmentStore(path, trusted_uid=os.geteuid())
    context = dict(source_host='fixture', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='filesystem',
        capture_session_id='fixed-block-fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'fixture-context').hexdigest())
    return store, storage.SegmentWriter(store, context, context_payload=b'fixture-context',
        segment_bytes=4096, interval_seconds=30, asynchronous_publication=asynchronous)


@pytest.mark.parametrize('width,count', [(1, 97), (7, 97), (672, 97), (5000, 3)])
@pytest.mark.parametrize('asynchronous', [False, True])
def test_fixed_block_matches_reference_frames_ranges_and_archived_occurrences(tmp_path, width, count, asynchronous):
    reference_store, reference = make_writer(tmp_path / 'reference', asynchronous=asynchronous)
    store, writer = make_writer(tmp_path / 'fixed', asynchronous=asynchronous)
    first = bytes(index % 256 for index in range(width))
    last = bytes((index + 31) % 256 for index in range(width))
    records = [first] * (count - 1) + [last]
    try:
        reference.append_many(records)
        writer.append_fixed_block(b''.join(records), width)
        expected = reference.close()
        actual = writer.close()
        assert actual['record_count'] == expected['record_count'] == count
        old_rows = reference_store.segments(reference.stream_id)
        rows = store.segments(writer.stream_id)
        assert len(rows) == len(old_rows)
        for old, new in zip(old_rows, rows):
            assert store.payload_path(new['descriptor']).read_bytes() == reference_store.payload_path(old['descriptor']).read_bytes()
            for key in ('ordinal', 'first_record', 'record_count', 'bytes', 'payload_sha256'):
                assert new['descriptor'][key] == old['descriptor'][key]
        archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
        while True:
            delivery = storage.deliver_once(store, archive)
            if delivery['status'] == 'idle':
                break
            assert delivery['status'] == 'acknowledged', delivery
        pin = storage.publish_stream_terminal(store, archive, writer.stream_id)
        assert list(storage.iter_archive_records(archive, writer.stream_id,
            expected_terminal_sha256=pin)) == records
    finally:
        reference.abort()
        writer.abort()


@pytest.mark.parametrize('block,width', [(b'', 1), (b'abc', 2), (b'a', 0),
    (b'a', True), ('not bytes', 1), (b'a', storage.MAX_RECORD + 1)])
def test_invalid_fixed_block_is_refused_before_admission(tmp_path, block, width):
    _, writer = make_writer(tmp_path / 'spool')
    try:
        with pytest.raises(ValueError):
            writer.append_fixed_block(block, width)
        assert writer.count == 0 and writer.fd is None
    finally:
        writer.abort()


def test_short_fixed_block_write_preserves_exact_unadmitted_suffix(tmp_path, monkeypatch):
    store, writer = make_writer(tmp_path / 'spool')
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    stream = CollectorStream(reader, writer, encoding='fixed', record_bytes=7)
    os.close(reader)
    real_write = os.write
    damaged = False
    def short_then_full(descriptor, payload):
        nonlocal damaged
        if descriptor == writer.fd:
            if not damaged:
                damaged = True
                return real_write(descriptor, payload[:8 + 7 + 3])
            raise OSError(errno.ENOSPC, 'fixture full')
        return real_write(descriptor, payload)
    monkeypatch.setattr(os, 'write', short_then_full)
    native = b'1234567' + b'abcdefg' + b'7654321'
    try:
        os.write(producer, native)
        with pytest.raises(OSError):
            stream.poll()
        assert writer.count == stream.records_written == 1
        assert (writer.directory / 'transport-tail.bin').read_bytes() == native[7:]
        failure = json.loads((writer.directory / 'transport-failure.json').read_bytes())
        assert failure['records_written'] == 1 and failure['native_channel_clean'] is None
        assert not (writer.directory / 'terminal.json').exists()
        assert store.segments(writer.stream_id) == []
    finally:
        os.close(producer)
        stream.abort()
