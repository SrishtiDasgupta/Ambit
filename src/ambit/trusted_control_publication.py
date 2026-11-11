"""Publish complete single-link control files without replacing an existing name."""
from __future__ import annotations

import ctypes
import os
import stat
import sys
import uuid
from pathlib import Path


def _rename_noreplace(parent: int, source: str, destination: str) -> None:
    # Linux include/uapi/linux/fs.h: RENAME_NOREPLACE = 1.
    # Darwin bsd/sys/stdio.h: renameatx_np(..., RENAME_EXCL = 4).
    # No check-then-rename or link/unlink fallback: those break exclusion or
    # expose a transient link count/ctime change to strict concurrent readers.
    variants = {'linux': ('renameat2', 1), 'darwin': ('renameatx_np', 4)}
    if sys.platform not in variants:
        raise ValueError('exclusive control publication is unsupported on this platform')
    name, flags = variants[sys.platform]
    library = ctypes.CDLL(None, use_errno=True)
    rename = getattr(library, name, None)
    if rename is None:
        raise ValueError('exclusive control publication is unavailable in the C runtime')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(source), parent, os.fsencode(destination), flags) != 0:
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), destination)


def publish_trusted_control(path: Path, payload: bytes, *, trusted_uid: int = 0) -> None:
    """Finish data/mode before atomically exposing a fresh 0444 control file.

    The caller selects a directory under its trusted control root. Its immediate
    directory is checked and pinned by descriptor throughout publication. The
    destination, including a dangling symlink, must not exist. Failure after the
    rename leaves the published file intact and propagates the durability error.
    """
    if (not isinstance(path, Path) or not path.is_absolute() or '..' in path.parts
            or not path.name or not isinstance(payload, bytes) or len(payload) > 8 * 1024 * 1024
            or type(trusted_uid) is not int or trusted_uid < 0):
        raise ValueError('control publication input is invalid')
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    staged = '.ambit-control-' + uuid.uuid4().hex
    created = published = False
    try:
        metadata = os.fstat(parent)
        if (not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != trusted_uid
                or metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
            raise ValueError('control publication directory is unsafe')
        descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                             0o600, dir_fd=parent)
        created = True
        with os.fdopen(descriptor, 'wb') as stream:
            info = os.fstat(stream.fileno())
            if info.st_uid != trusted_uid or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('staged control file custody disagrees')
            stream.write(payload)
            stream.flush()
            os.fchmod(stream.fileno(), 0o444)
            os.fsync(stream.fileno())
        _rename_noreplace(parent, staged, path.name)
        published = True
        os.fsync(parent)
    finally:
        try:
            if created and not published:
                os.unlink(staged, dir_fd=parent)
        finally:
            os.close(parent)
