"""Actual process death before/after immutable metadata becomes visible."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from src.ambit.observer_storage_io import read_bytes, write_new


@pytest.mark.parametrize('cut', ['before', 'after'])
def test_killed_publisher_never_leaves_a_multiply_linked_final_file(tmp_path, cut):
    root = Path(__file__).resolve().parents[2]
    command = [sys.executable, '-I', '-S', '-c', '''
import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from src.ambit import observer_storage_io as io
from src.ambit.trusted_control_publication import _rename_noreplace
def interrupted(parent, source, destination):
    if sys.argv[3]=='before': os._exit(17)
    _rename_noreplace(parent,source,destination)
    os._exit(17)
io._rename_noreplace=interrupted
io.write_new(Path(sys.argv[2]),b'exact-immutable-metadata')
''', str(root), str(tmp_path / 'published.json'), cut]
    result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    assert result.returncode == 17, result.stderr
    path = tmp_path / 'published.json'
    if cut == 'before':
        assert not path.exists()
        write_new(path, b'exact-immutable-metadata')
    assert path.stat().st_nlink == 1
    assert path.stat().st_mode & 0o777 == 0o400
    assert read_bytes(path, os.geteuid()) == b'exact-immutable-metadata'
    with pytest.raises(FileExistsError):
        write_new(path, b'cannot-replace')
    assert read_bytes(path, os.geteuid()) == b'exact-immutable-metadata'


def test_an_existing_unexplained_hard_link_is_still_refused(tmp_path):
    path = tmp_path / 'published.json'
    write_new(path, b'preserve')
    os.link(path, tmp_path / 'foreign-alias')
    with pytest.raises(ValueError, match='unsafe storage file'):
        read_bytes(path, os.geteuid())
    assert path.read_bytes() == b'preserve'
