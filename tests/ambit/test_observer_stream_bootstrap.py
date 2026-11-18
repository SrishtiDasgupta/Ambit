"""Force writer creation to overlap recovery in separate real processes."""
import json
import os
import select
import subprocess
import sys

import pytest

from src.ambit import observer_segment_storage as storage
from tests.ambit.test_observer_segment_storage import identity, setup, drain


def checkpoint(child):
    assert select.select([child.stdout], [], [], 15)[0], 'child checkpoint timed out'
    line = child.stdout.readline().strip()
    assert line, child.communicate(timeout=5)
    return line


def test_recovery_cannot_open_a_stream_between_directory_and_writer_lock_creation(tmp_path):
    store, archive = setup(tmp_path)
    context = identity()
    writer_code = r'''
import json,os,sys
from pathlib import Path
from src.ambit import observer_segment_storage as s
store=s.SegmentStore(Path(sys.argv[1]),trusted_uid=os.geteuid())
original=s._sync
paused=False
def barrier(path):
    global paused
    if path==store.root/'streams' and not paused:
        paused=True
        print('directory-created-before-owner-lock',flush=True)
        if sys.stdin.buffer.read(1)!=b'c': raise ValueError('missing writer release')
    original(path)
s._sync=barrier
writer=s.SegmentWriter(store,json.loads(sys.argv[2]),context_payload=b'fixture-only-native-context')
writer.append(b'preserved-once')
print('writer-initialized',flush=True)
if sys.stdin.buffer.read(1)!=b'f': raise ValueError('missing writer finish')
print(json.dumps(writer.close()),flush=True)
'''
    recovery_code = r'''
import fcntl,json,os,sys
from pathlib import Path
from src.ambit import observer_segment_storage as s
store=s.SegmentStore(Path(sys.argv[1]),trusted_uid=os.geteuid())
original=fcntl.flock
def observe(descriptor,operation):
    lock=store.root/'stream-bootstrap.lock'
    if lock.exists() and os.fstat(descriptor).st_ino==lock.stat().st_ino and not operation&fcntl.LOCK_NB:
        try: return original(descriptor,operation|fcntl.LOCK_NB)
        except BlockingIOError:
            print('recovery-waiting-for-bootstrap',flush=True)
    return original(descriptor,operation)
fcntl.flock=observe
print(json.dumps(store.recover()),flush=True)
'''
    writer = subprocess.Popen([sys.executable, '-u', '-c', writer_code, str(store.root), json.dumps(context)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    recovery = None
    try:
        assert checkpoint(writer) == 'directory-created-before-owner-lock'
        recovery = subprocess.Popen([sys.executable, '-u', '-c', recovery_code, str(store.root)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert checkpoint(recovery) == 'recovery-waiting-for-bootstrap'
        writer.stdin.write('c'); writer.stdin.flush()
        assert checkpoint(writer) == 'writer-initialized'
        output, errors = recovery.communicate(timeout=15)
        assert recovery.returncode == 0, errors
        assert len(json.loads(output)['active_streams']) == 1
        writer.stdin.write('f'); writer.stdin.flush()
        output, errors = writer.communicate(timeout=15)
        assert writer.returncode == 0, errors
        terminal = json.loads(output)
        assert terminal['record_count'] == 1
        assert store.recover()['unfinished_streams'] == []
        drain(store, archive)
        pin = storage.publish_stream_terminal(store, archive, terminal['stream_id'])
        assert list(storage.iter_archive_records(archive, terminal['stream_id'], expected_terminal_sha256=pin)) == [b'preserved-once']
    finally:
        for child in (writer, recovery):
            if child is not None and child.poll() is None:
                child.kill(); child.communicate(timeout=5)


def test_missing_owner_lock_without_a_live_bootstrap_is_still_refused(tmp_path):
    store, _ = setup(tmp_path)
    orphan = store.root / 'streams' / ('a' * 64)
    orphan.mkdir(mode=0o700)
    retained = orphan / 'retained.partial'
    retained.write_bytes(b'unclassified-tail')
    with pytest.raises(FileNotFoundError):
        store.recover()
    assert retained.read_bytes() == b'unclassified-tail'


@pytest.mark.parametrize('kind', ['symlink', 'hardlink', 'writable'])
def test_unsafe_bootstrap_lock_cannot_admit_writer_or_recovery(tmp_path, kind):
    store, _ = setup(tmp_path)
    lock = store.root / 'stream-bootstrap.lock'
    if kind == 'symlink':
        target = tmp_path / 'foreign'
        target.write_bytes(b'not-owned-coordination')
        lock.symlink_to(target)
    else:
        lock.write_bytes(b'')
        lock.chmod(0o666 if kind == 'writable' else 0o600)
        if kind == 'hardlink':
            os.link(lock, tmp_path / 'alias')
    with pytest.raises((OSError, ValueError)):
        storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context')
    with pytest.raises((OSError, ValueError)):
        store.recover()
    assert list((store.root / 'streams').iterdir()) == []
