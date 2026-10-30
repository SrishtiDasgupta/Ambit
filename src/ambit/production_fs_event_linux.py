"""Bounded Linux filesystem-event wait used by trusted launch gates."""

from __future__ import annotations

import ctypes
import errno
import os
import select
import time
from pathlib import Path


_IN_CLOSE_WRITE = 0x00000008
_IN_MOVED_TO = 0x00000080
_IN_CREATE = 0x00000100
_MASK = _IN_CLOSE_WRITE | _IN_MOVED_TO | _IN_CREATE


class ProductionFilesystemEventLinuxError(RuntimeError):
    """Raised when an exact event wait cannot be established."""


def wait_for_production_path_event(
    *, target: Path, timeout_seconds: float
) -> bool:
    """Wait for one path creation/write event; return false only on deadline."""

    if (
        not isinstance(target, Path)
        or not target.is_absolute()
        or target == Path("/")
        or ".." in target.parts
        or not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not 0 < float(timeout_seconds) <= 300
    ):
        raise ProductionFilesystemEventLinuxError("event wait inputs are invalid")
    if target.exists() or target.is_symlink():
        return True
    parent = target.parent
    if not parent.is_dir() or parent.is_symlink():
        raise ProductionFilesystemEventLinuxError(
            "event parent is unavailable or unsafe"
        )
    try:
        library = ctypes.CDLL(None, use_errno=True)
        initialize = library.inotify_init1
        add_watch = library.inotify_add_watch
    except (AttributeError, OSError) as exc:
        raise ProductionFilesystemEventLinuxError(
            "Linux inotify is unavailable"
        ) from exc
    initialize.argtypes = [ctypes.c_int]
    initialize.restype = ctypes.c_int
    add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
    add_watch.restype = ctypes.c_int
    descriptor = initialize(os.O_CLOEXEC | os.O_NONBLOCK)
    if descriptor < 0:
        error = ctypes.get_errno()
        raise ProductionFilesystemEventLinuxError(
            f"inotify initialization failed: {errno.errorcode.get(error, error)}"
        )
    try:
        watch = add_watch(descriptor, os.fsencode(parent), _MASK)
        if watch < 0:
            error = ctypes.get_errno()
            raise ProductionFilesystemEventLinuxError(
                f"inotify watch failed: {errno.errorcode.get(error, error)}"
            )
        if target.exists() or target.is_symlink():
            return True
        deadline = time.monotonic() + float(timeout_seconds)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return target.exists() or target.is_symlink()
            ready, _write, _exception = select.select(
                [descriptor], [], [], remaining
            )
            if not ready:
                return target.exists() or target.is_symlink()
            try:
                os.read(descriptor, 64 * 1024)
            except BlockingIOError:
                pass
            if target.exists() or target.is_symlink():
                return True
    finally:
        os.close(descriptor)
