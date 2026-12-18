from pathlib import Path
import subprocess
import pytest
import runtime_archive as archive


def test_failed_restore_keeps_runtime(tmp_path, monkeypatch):
    src = tmp_path/'release'
    src.mkdir()
    (src/'runtime.pyz').write_bytes(b'sealed runtime')
    dest = tmp_path/'custody'
    dest.mkdir()
    monkeypatch.setattr(archive, 'verify_restore', lambda *args: (_ for _ in ()).throw(ValueError('restore mismatch')))
    monkeypatch.setattr(archive, 'write_archive', lambda src,path: (path.write_bytes(b'archive'),archive.digest(path))[1])
    with pytest.raises(ValueError,match='restore mismatch'):
        archive.archive_runtime(src,dest)
    assert (src/'runtime.pyz').read_bytes()==b'sealed runtime'
    assert list(dest.iterdir())==[]


def test_checksum_changes_abort(tmp_path, monkeypatch):
    src=tmp_path/'release'
    src.mkdir()
    dest=tmp_path/'custody'
    dest.mkdir()
    monkeypatch.setattr(archive,'write_archive',lambda src,p: 'incorrect')
    with pytest.raises(ValueError,match='checksum'):
        archive.archive_runtime(src,dest)
    assert src.is_dir()
    assert list(dest.iterdir())==[]


def test_archived_release_must_belong_to_closed_host_and_stage():
    key = 'f' * 64
    staged = {'releases': {'128-shared-default': key}}
    closed = {'host': 'worker', 'restored_idle_hook': True}
    assert archive.stage_names_release(key, 'worker', staged, closed)
    assert not archive.stage_names_release('a' * 64, 'worker', staged, closed)
    assert not archive.stage_names_release(key, 'other', staged, closed)
    assert not archive.stage_names_release(key, 'worker', staged, dict(closed, restored_idle_hook=False))


def test_historical_profile_uses_verified_archive_even_outside_install_root(tmp_path):
    base = tmp_path / 'installed'
    history = tmp_path / 'custody' / 'historical-exports'
    src = tmp_path / 'profile'
    assert archive.archive_target(src, history / src.name, base) == history / 'profile.tar'
    assert archive.archive_target(base / 'abc', tmp_path / 'release-abc', base) == tmp_path / 'release-abc.tar'
    assert archive.archive_target(src, tmp_path / 'spool', base) is None


def test_only_closed_historical_snapshots_are_selected(tmp_path):
    trial = tmp_path / 'h-v4-lammps-01'
    trial.mkdir()
    snapshot = trial / 'scientific-snapshot'
    snapshot.mkdir()
    assert not archive.closed_snapshot(trial)
    (trial/'closure-approved.json').write_text('{}')
    assert not archive.closed_snapshot(trial)
    (trial/'science.json').write_text('{}')
    assert archive.closed_snapshot(trial)
    snapshot.rename(trial/'relocated')
    snapshot.symlink_to(trial/'relocated')
    assert not archive.closed_snapshot(trial)
