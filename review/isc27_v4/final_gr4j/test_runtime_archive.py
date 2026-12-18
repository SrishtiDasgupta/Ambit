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
