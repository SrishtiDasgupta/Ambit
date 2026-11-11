from __future__ import annotations

import errno
import os
import stat
import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from src.ambit import trusted_control_publication as module
from src.ambit.production_native_run_evidence import _file

pytestmark = pytest.mark.skipif(sys.platform not in {'linux', 'darwin'}, reason='native exclusive rename required')


def boundary(tmp_path):
    root = tmp_path / 'control'
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    return root / 'release'


def test_waiter_only_sees_complete_final_mode_and_single_link(tmp_path, monkeypatch):
    path = boundary(tmp_path)
    payload = b'release\n' * 10000
    rename = module._rename_noreplace
    observations = []

    def observe(parent, staged, target):
        assert not path.exists()
        info = os.stat(staged, dir_fd=parent, follow_symlinks=False)
        assert stat.S_IMODE(info.st_mode) == 0o444 and info.st_nlink == 1
        rename(parent, staged, target)
        # Simulate the waiting reader waking at the publication boundary.
        observations.append((_file(path, read=True), path.stat()))

    monkeypatch.setattr(module, '_rename_noreplace', observe)
    module.publish_trusted_control(path, payload, trusted_uid=os.getuid())
    seen, before = observations[0]
    after = path.stat()
    assert seen == payload
    assert (before.st_ino, before.st_mtime_ns, before.st_ctime_ns, before.st_mode) == (
        after.st_ino, after.st_mtime_ns, after.st_ctime_ns, after.st_mode)
    assert sorted(p.name for p in path.parent.iterdir()) == ['release']


@pytest.mark.parametrize('existing', ['file', 'symlink', 'dangling-symlink', 'directory'])
def test_publication_never_replaces_an_existing_destination(tmp_path, existing):
    path = boundary(tmp_path)
    other = tmp_path / 'other'
    other.write_bytes(b'preserve\n')
    if existing == 'file':
        path.write_bytes(b'old\n')
    elif existing == 'directory':
        path.mkdir()
    else:
        path.symlink_to(other if existing == 'symlink' else tmp_path / 'absent')
    before = path.lstat()
    with pytest.raises(OSError):
        module.publish_trusted_control(path, b'new\n', trusted_uid=os.getuid())
    assert path.lstat() == before
    assert other.read_bytes() == b'preserve\n'
    assert sorted(p.name for p in path.parent.iterdir()) == ['release']


def test_concurrent_publishers_have_one_winner_without_overwrite(tmp_path):
    path = boundary(tmp_path)
    def publish(payload):
        try:
            module.publish_trusted_control(path, payload, trusted_uid=os.getuid())
            return payload
        except FileExistsError:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(publish, [b'first\n', b'second\n']))
    winners = [value for value in outcomes if value is not None]
    assert len(winners) == 1 and _file(path, read=True) == winners[0]
    assert path.stat().st_nlink == 1


@pytest.mark.parametrize('operation', ['fchmod', 'fsync', '_rename_noreplace'])
def test_failure_before_publication_leaves_no_visible_control(tmp_path, monkeypatch, operation):
    path = boundary(tmp_path)
    def fail(*args):
        raise OSError(errno.EIO, 'injected publication failure')
    monkeypatch.setattr(module if operation.startswith('_') else module.os, operation, fail)
    with pytest.raises(OSError):
        module.publish_trusted_control(path, b'release\n', trusted_uid=os.getuid())
    assert not path.exists() and list(path.parent.iterdir()) == []


def test_directory_sync_failure_does_not_delete_published_control(tmp_path, monkeypatch):
    path = boundary(tmp_path)
    sync = module.os.fsync
    def fail_directory(descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(errno.EIO, 'injected directory sync failure')
        sync(descriptor)
    monkeypatch.setattr(module.os, 'fsync', fail_directory)
    with pytest.raises(OSError):
        module.publish_trusted_control(path, b'release\n', trusted_uid=os.getuid())
    assert _file(path, read=True) == b'release\n'
    assert stat.S_IMODE(path.stat().st_mode) == 0o444
    assert sorted(p.name for p in path.parent.iterdir()) == ['release']


def test_qualification_control_writer_uses_publication_without_later_chmod(tmp_path, monkeypatch):
    from src.ambit import controller_capture_qualification as qualification
    path = boundary(tmp_path)
    calls = []
    def publish(target, payload, *, trusted_uid):
        calls.append((target, payload, trusted_uid))
        # Do not create a file: any later chmod or read in the wrapper must fail.
    monkeypatch.setattr(qualification, 'publish_trusted_control', publish)
    qualification._public_write(SimpleNamespace(trusted_uid=os.getuid()), path, b'release\n')
    assert calls == [(path, b'release\n', os.getuid())]


def test_unsafe_parent_is_rejected_before_creating_any_file(tmp_path):
    path = boundary(tmp_path)
    path.parent.chmod(0o777)
    with pytest.raises(ValueError, match='directory'):
        module.publish_trusted_control(path, b'release\n', trusted_uid=os.getuid())
    assert list(path.parent.iterdir()) == []
