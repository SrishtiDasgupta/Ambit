"""Archive publication with actual competing processes and crash boundaries."""
import errno
import os
import select
from pathlib import Path
import subprocess
import sys

import pytest

from src.ambit.observer_archive_publication import publish_archive_metadata
from src.ambit.observer_storage_io import read_bytes


ROOT = Path(__file__).resolve().parents[2]


def child(tmp_path, body, *arguments):
    return [sys.executable, '-I', '-S', '-c',
        'import sys; sys.path.insert(0,sys.argv.pop(1));\n' + body,
        str(ROOT), str(tmp_path / 'metadata.json'), *arguments]


@pytest.mark.parametrize('cut', ['before', 'after'])
def test_retry_restores_single_link_complete_metadata_after_publisher_death(tmp_path, cut):
    command = child(tmp_path, '''
import os
from pathlib import Path
from src.ambit import observer_archive_publication as publication
link=os.link
def interrupted(*args,**kwargs):
    if sys.argv[2]=='before': os._exit(17)
    link(*args,**kwargs)
    os._exit(17)
publication.os.link=interrupted
publication.publish_archive_metadata(Path(sys.argv[1]),b'exact',trusted_uid=os.geteuid())
''', cut)
    result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    assert result.returncode == 17, result.stderr
    path = tmp_path / 'metadata.json'
    if cut == 'before':
        assert not path.exists()
    else:
        assert path.stat().st_nlink == 2
        with pytest.raises(ValueError, match='unsafe storage file'):
            read_bytes(path, os.geteuid())
        with pytest.raises(ValueError, match='conflicting'):
            publish_archive_metadata(path, b'wrong', trusted_uid=os.geteuid())
        assert path.stat().st_nlink == 2
    publish_archive_metadata(path, b'exact', trusted_uid=os.geteuid())
    assert read_bytes(path, os.geteuid()) == b'exact'
    assert path.stat().st_nlink == 1
    assert path.stat().st_mode & 0o777 == 0o400


@pytest.mark.parametrize('identical', [True, False])
def test_competing_processes_are_idempotent_or_refuse_conflicting_bytes(tmp_path, identical):
    body = '''
import os,time
from pathlib import Path
from src.ambit.observer_archive_publication import publish_archive_metadata
deadline=time.monotonic()+10
while time.monotonic()<deadline:
    try:
        publish_archive_metadata(Path(sys.argv[1]),sys.argv[2].encode(),trusted_uid=os.geteuid())
        raise SystemExit(0)
    except BlockingIOError: time.sleep(.005)
    except ValueError: raise SystemExit(3)
raise SystemExit(4)
'''
    first = subprocess.Popen(child(tmp_path, body, 'first'), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    second = subprocess.Popen(child(tmp_path, body, 'first' if identical else 'second'),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        outputs = [process.communicate(timeout=15) for process in (first, second)]
    finally:
        for process in (first, second):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
    for index, (stdout, stderr) in enumerate(outputs):
        (tmp_path / f'publisher-{index}.stdout').write_bytes(stdout)
        (tmp_path / f'publisher-{index}.stderr').write_bytes(stderr)
    codes = sorted([first.returncode, second.returncode])
    assert codes == ([0, 0] if identical else [0, 3]), outputs
    path = tmp_path / 'metadata.json'
    original = path.read_bytes()
    assert original in (b'first', b'second')
    with pytest.raises(ValueError, match='conflicting'):
        publish_archive_metadata(path, b'foreign', trusted_uid=os.geteuid())
    assert path.read_bytes() == original and path.stat().st_nlink == 1


def test_archive_path_does_not_require_exclusive_rename_flags(tmp_path, monkeypatch):
    from src.ambit import observer_segment_storage as storage
    from src.ambit import observer_storage_io as io
    from tests.ambit.test_observer_segment_storage import identity
    store = storage.SegmentStore(tmp_path / 'spool', trusted_uid=os.geteuid())
    archive = storage.FilesystemArchive(tmp_path / 'archive', trusted_uid=os.geteuid())
    writer = storage.SegmentWriter(store, identity(), context_payload=b'fixture-only-native-context',
        segment_bytes=64)
    for _ in range(20):
        writer.append(b'same-occurrence')
    writer.close()
    def unsupported(*_args):
        raise OSError(errno.EINVAL, 'exclusive rename flag unsupported by test backend')
    monkeypatch.setattr(io, '_rename_noreplace', unsupported)
    while True:
        result = storage.deliver_once(store, archive)
        if result['status'] == 'idle':
            break
        assert result['status'] == 'acknowledged', result
    pin = storage.publish_stream_terminal(store, archive, writer.stream_id)
    assert list(storage.iter_archive_records(archive, writer.stream_id,
        expected_terminal_sha256=pin)) == [b'same-occurrence'] * 20


def test_unsafe_existing_metadata_and_publication_lock_are_not_repaired(tmp_path):
    path = tmp_path / 'metadata.json'
    publish_archive_metadata(path, b'preserve', trusted_uid=os.geteuid())
    alias = tmp_path / 'alias'
    os.link(path, alias)
    with pytest.raises(ValueError, match='unsafe storage file'):
        publish_archive_metadata(path, b'preserve', trusted_uid=os.geteuid())
    assert path.read_bytes() == alias.read_bytes() == b'preserve'


def test_writable_publication_lock_is_rejected_even_for_identical_metadata(tmp_path):
    path = tmp_path / 'metadata.json'
    publish_archive_metadata(path, b'preserve', trusted_uid=os.geteuid())
    lock = next(tmp_path.glob('.archive-publish-*.lock'))
    lock.chmod(0o666)
    try:
        with pytest.raises(ValueError, match='unsafe archive metadata publication lock'):
            publish_archive_metadata(path, b'preserve', trusted_uid=os.geteuid())
        assert path.read_bytes() == b'preserve'
    finally:
        lock.chmod(0o600)


def test_lock_creation_and_existing_lock_open_are_separate_operations(tmp_path, monkeypatch):
    from src.ambit import observer_archive_publication as publication
    original_open=os.open
    attempts=[]
    def observed_open(path,flags,*args,**kwargs):
        if str(path).startswith('.archive-publish-'):
            attempts.append(flags)
            if flags & os.O_CREAT and not flags & os.O_EXCL:
                # Retained subprocess failure: the former combined
                # create-or-open call returned ENOENT under contention.
                raise FileNotFoundError(errno.ENOENT,'observed lock creation race',path)
        return original_open(path,flags,*args,**kwargs)
    monkeypatch.setattr(publication.os,'open',observed_open)
    path=tmp_path/'metadata.json'
    publish_archive_metadata(path,b'exact',trusted_uid=os.geteuid())
    publish_archive_metadata(path,b'exact',trusted_uid=os.geteuid())
    assert any(flags & os.O_CREAT and flags & os.O_EXCL for flags in attempts)
    assert any(not flags & os.O_CREAT for flags in attempts)
    assert read_bytes(path,os.geteuid())==b'exact'


def test_existing_symlink_cannot_become_a_publication_lock(tmp_path):
    path=tmp_path/'metadata.json'
    publish_archive_metadata(path,b'preserve',trusted_uid=os.geteuid())
    lock=next(tmp_path.glob('.archive-publish-*.lock'))
    lock.unlink()
    foreign=tmp_path/'foreign'
    foreign.write_bytes(b'leave-unchanged')
    lock.symlink_to(foreign)
    with pytest.raises(OSError):
        publish_archive_metadata(path,b'preserve',trusted_uid=os.geteuid())
    assert foreign.read_bytes()==b'leave-unchanged'
    assert path.read_bytes()==b'preserve'


def test_busy_metadata_lock_retains_payload_until_an_actual_retry_can_acknowledge(tmp_path):
    from src.ambit import observer_segment_storage as storage
    from src.ambit.slurm_observer_service import _canonical
    from tests.ambit.test_observer_segment_storage import identity
    store=storage.SegmentStore(tmp_path/'spool',trusted_uid=os.geteuid())
    archive=storage.FilesystemArchive(tmp_path/'archive',trusted_uid=os.geteuid())
    writer=storage.SegmentWriter(store,identity(),context_payload=b'fixture-only-native-context')
    writer.append(b'retain-until-verified');writer.close()
    stream=archive.root/'streams'/writer.stream_id
    stream.mkdir(mode=0o700)
    command=child(stream, '''
import os
from pathlib import Path
from src.ambit import observer_archive_publication as publication
link=os.link
def held(*args,**kwargs):
    link(*args,**kwargs)
    print('linked-under-lock',flush=True)
    if sys.stdin.read(1)!='x': raise ValueError('test release missing')
publication.os.link=held
publication.publish_archive_metadata(Path(sys.argv[1]).with_name('context.json'),
    bytes.fromhex(sys.argv[2]),trusted_uid=os.geteuid())
''',_canonical(writer.context).hex())
    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        assert select.select([process.stdout],[],[],10)[0], 'publisher did not reach its real file lock'
        assert process.stdout.readline()==b'linked-under-lock\n'
        waiting=storage.deliver_once(store,archive,now=100)
        assert waiting['status']=='retry-pending',waiting
        assert waiting['error_type']=='BlockingIOError',waiting
        assert list(writer.directory.glob('*.data'))
        assert storage.reclaim_acknowledged(store,archive)==[]
        assert not (writer.directory/'archive-terminal-receipt.json').exists()
        _,stderr=process.communicate(input=b'x',timeout=15)
        assert process.returncode==0,stderr
    finally:
        if process.poll() is None:process.kill()
        process.wait(timeout=5)
    assert storage.deliver_once(store,archive,now=1000)['status']=='acknowledged'
    pin=storage.publish_stream_terminal(store,archive,writer.stream_id)
    assert list(storage.iter_archive_records(archive,writer.stream_id,
        expected_terminal_sha256=pin))==[b'retain-until-verified']
