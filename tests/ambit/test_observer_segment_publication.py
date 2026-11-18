"""Independent local publication with real SQLite contention and process death."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import threading
import time
import uuid

import pytest

from src.ambit import observer_segment_storage as storage


class ObservedStore(storage.SegmentStore):
    def __init__(self, *args, **kwargs):
        self.owner_thread = threading.get_ident()
        self.publisher_entered = threading.Event()
        super().__init__(*args, **kwargs)

    @contextmanager
    def connection(self):
        with super().connection() as db:
            def observe(statement):
                if threading.get_ident() != self.owner_thread and statement == 'BEGIN IMMEDIATE':
                    self.publisher_entered.set()
            db.set_trace_callback(observe)
            yield db


def context():
    return dict(source_host='fixture', boot_id=str(uuid.uuid4()),
        producer_instance_id=str(uuid.uuid4()), channel='filesystem',
        capture_session_id='publication-fixture', storage_generation_id=str(uuid.uuid4()),
        source_context_sha256=hashlib.sha256(b'fixture-context').hexdigest())


def writer_for(store):
    return storage.SegmentWriter(store, context(), context_payload=b'fixture-context',
        segment_bytes=64, interval_seconds=30, asynchronous_publication=True)


def replay(store, writer, archive_root):
    archive = storage.FilesystemArchive(archive_root, trusted_uid=os.geteuid())
    while True:
        result = storage.deliver_once(store, archive)
        if result['status'] == 'idle':
            break
        assert result['status'] == 'acknowledged', result
    pin = storage.publish_stream_terminal(store, archive, writer.stream_id)
    return list(storage.iter_archive_records(archive, writer.stream_id, expected_terminal_sha256=pin))


def test_real_ledger_wait_does_not_stop_writing_the_next_segment(tmp_path):
    store = ObservedStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    writer = writer_for(store)
    try:
        writer.append(b'a' * 32)
        with store.connection() as holder:
            holder.execute('BEGIN IMMEDIATE')
            try:
                writer.append(b'b' * 32)
                assert store.publisher_entered.wait(5)
                assert writer.count == 2
                assert writer.fd is not None  # Next segment is open while enqueue waits.
                assert not (writer.directory / 'terminal.json').exists()
                assert writer.maximum_pending_publications == 1
            finally:
                holder.execute('ROLLBACK')
        terminal = writer.close()
        assert terminal['record_count'] == 2 and writer.seal_count == 2
        assert replay(store, writer, tmp_path / 'archive') == [b'a' * 32, b'b' * 32]
    finally:
        writer.abort()


def test_pending_publications_are_bounded_and_resume_without_record_loss(tmp_path):
    store = ObservedStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    writer = writer_for(store)
    finished = threading.Event()
    entered = threading.Event()
    errors = []
    worker = None
    try:
        writer.append(b'a' * 32)
        with store.connection() as holder:
            holder.execute('BEGIN IMMEDIATE')
            try:
                writer.append(b'b' * 32)
                assert store.publisher_entered.wait(5)
                writer.append(b'c' * 32)
                def next_record():
                    entered.set()
                    try:
                        writer.append(b'd' * 32)
                    except BaseException as error:
                        errors.append(error)
                    finally:
                        finished.set()
                worker = threading.Thread(target=next_record)
                worker.start()
                assert entered.wait(5)
                assert not finished.wait(.05)
                assert writer.maximum_pending_publications == 2
                assert len(writer.pending_publications) == 2
            finally:
                holder.execute('ROLLBACK')
        worker.join(5)
        assert not worker.is_alive() and not errors, errors
        writer.close()
        assert writer.maximum_publication_wait_nanoseconds > 0
        assert replay(store, writer, tmp_path / 'archive') == [value * 32 for value in (b'a', b'b', b'c', b'd')]
    finally:
        if worker is not None:
            worker.join(12)
        writer.abort()


def test_background_publication_failure_refuses_clean_closure_and_preserves_evidence(tmp_path):
    store = ObservedStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    writer = writer_for(store)
    try:
        writer.append(b'a' * 32)
        collision = writer.directory / '00000000000000000000.segment.json'
        collision.write_bytes(b'deliberately conflicting metadata')
        collision.chmod(0o400)
        writer.append(b'b' * 32)
        with pytest.raises(FileExistsError):
            writer.close()
        assert not (writer.directory / 'terminal.json').exists()
        assert collision.read_bytes() == b'deliberately conflicting metadata'
        assert writer.failed
    finally:
        writer.abort()


def test_killed_owner_recovers_only_published_prefix_and_keeps_unfinished_tail(tmp_path):
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    source = context()
    code = '''import json,os,sys
from pathlib import Path
from src.ambit.observer_segment_storage import SegmentStore,SegmentWriter
s=SegmentStore(Path(sys.argv[1]),trusted_uid=os.geteuid())
w=SegmentWriter(s,json.loads(sys.argv[2]),context_payload=b'fixture-context',segment_bytes=64,asynchronous_publication=True)
print(w.stream_id,flush=True)
sys.stdin.readline()
w.append(b'a'*32);w.append(b'b'*32)
print('appended',flush=True)
sys.stdin.readline()
'''
    child = subprocess.Popen([sys.executable, '-c', code, str(store.root), json.dumps(source)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        assert select.select([child.stdout], [], [], 8)[0]
        stream_id = child.stdout.readline().decode().strip()
        assert len(stream_id) == 64
        directory = store.root / 'streams' / stream_id
        with store.connection() as holder:
            holder.execute('BEGIN IMMEDIATE')
            try:
                child.stdin.write(b'go\n'); child.stdin.flush()
                assert select.select([child.stdout], [], [], 5)[0]
                assert child.stdout.readline() == b'appended\n'
                deadline = time.monotonic() + 5
                while not (directory / '00000000000000000000.segment.json').exists():
                    assert time.monotonic() < deadline
                    time.sleep(.001)
                child.kill()
                child.wait(timeout=5)
            finally:
                holder.execute('ROLLBACK')
        recovered = store.recover()
        assert stream_id in recovered['unfinished_streams']
        assert not (directory / 'terminal.json').exists()
        rows = store.segments(stream_id)
        assert len(rows) == 1 and rows[0]['descriptor']['record_count'] == 1
        assert store.payload_path(rows[0]['descriptor']).read_bytes()[8:] == b'a' * 32
        assert (directory / '00000000000000000001.partial').read_bytes()[8:] == b'b' * 32
    finally:
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=5)
