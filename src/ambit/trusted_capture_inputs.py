"""Stable reads of trusted capture inputs, independent of qualification runners."""
from __future__ import annotations

import os
import stat
from pathlib import Path

from .production_native_run_evidence import _file


def trusted_metadata(path: Path, mode: int, uid: int = 0) -> os.stat_result:
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('qualification input path is invalid')
    for parent in path.parents:
        metadata = parent.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != uid or metadata.st_mode & 0o022:
            raise ValueError('qualification input directory is unsafe')
    metadata = path.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != uid or metadata.st_nlink != 1
            or stat.S_IMODE(metadata.st_mode) != mode):
        raise ValueError('qualification input is unsafe')
    return metadata


def trusted_file(path: Path, *, mode: int, uid: int = 0) -> bytes:
    """Read a single-link control file with exact custody, mode and stable identity."""
    before = trusted_metadata(path, mode, uid)
    payload = _file(path, read=True)
    after = path.lstat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        raise ValueError('qualification input changed while read')
    return payload
