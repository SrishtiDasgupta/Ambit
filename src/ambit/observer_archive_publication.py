"""Conditional archive metadata publication with recoverable staging aliases.

Unlike local control files, the POSIX archive does not require renameat2 flags.
Server-side link creation refuses replacement. A per-object writer lock protects
publication/recovery; readers still require single-link immutable final files.
Only a recognized, exact-inode staging alias can be removed during recovery.
Backend link, fsync, cache and cross-client lock behavior require qualification.
"""
from __future__ import annotations

import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import uuid

from .observer_storage_io import read_bytes
from .slurm_observer_service import _directory, _identity


def _finish_existing(path: Path, payload: bytes, uid: int, parent: int, prefix: str) -> None:
    info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
    if stat.S_ISREG(info.st_mode) and info.st_nlink == 2:
        matches = []
        for name in os.listdir(parent):
            if not re.fullmatch(re.escape(prefix) + '[0-9a-f]{32}', name):
                continue
            candidate = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if ((candidate.st_dev, candidate.st_ino) == (info.st_dev, info.st_ino)
                    and stat.S_ISREG(candidate.st_mode)):
                matches.append(name)
        if (len(matches) != 1 or info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o400):
            raise ValueError('unsafe storage file: unexplained archive metadata aliases')
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            before = os.fstat(descriptor)
            if _identity(before) != _identity(info):
                raise ValueError('archive metadata changed before alias recovery')
            if before.st_size != len(payload):
                raise ValueError('conflicting immutable archive metadata')
            with os.fdopen(os.dup(descriptor), 'rb') as stream:
                actual = stream.read(len(payload) + 1)
            if actual != payload or _identity(before) != _identity(os.fstat(descriptor)):
                raise ValueError('conflicting or changed archive metadata')
            # The final bytes are already complete/fsynced. Keep that final
            # name; remove only its recognized same-inode unfinished alias.
            os.unlink(matches[0], dir_fd=parent)
            os.fsync(parent)
        finally:
            os.close(descriptor)
    if read_bytes(path, uid, maximum=len(payload) + 1) != payload:
        raise ValueError('conflicting immutable archive metadata')


def publish_archive_metadata(path: Path, payload: bytes, *, trusted_uid: int = 0) -> None:
    """Publish or verify identical bytes, never replacing an existing object.

    This explicit archive protocol is not an error-triggered downgrade of local
    control publication. Wrong bytes, unknown aliases and unsafe locks fail closed.
    A busy lock returns immediately so only transfer workers retry.
    """
    if (not isinstance(payload, bytes) or type(trusted_uid) is not int
            or trusted_uid != os.geteuid() or not path.is_absolute() or '..' in path.parts):
        raise ValueError('invalid archive publication inputs')
    parent = _directory(path.parent, trusted_uid)
    lock = None
    try:
        info = os.fstat(parent)
        if info.st_uid != trusted_uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError('archive publication directory is not private and owned')
        key = hashlib.sha256(os.fsencode(path.name)).hexdigest()
        prefix = '.archive-stage-' + key + '-'
        lock_name = '.archive-publish-' + key + '.lock'
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
        try:
            # Creation and access to an existing coordination object are
            # distinct operations. The nonexclusive O_CREAT path returned
            # ENOENT during observed competing publisher startup on Darwin.
            lock = os.open(lock_name, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
        except FileExistsError:
            # Lock files are stable and never removed by this protocol. A
            # missing/unsafe existing lock remains an error, not a downgrade.
            lock = os.open(lock_name, flags, dir_fd=parent)
        info = os.fstat(lock)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != trusted_uid
                or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError('unsafe archive metadata publication lock')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            staged = prefix + uuid.uuid4().hex
            descriptor = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600, dir_fd=parent)
            try:
                with os.fdopen(descriptor, 'wb') as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fchmod(stream.fileno(), 0o400)
                    os.fsync(stream.fileno())
                try:
                    # The server refuses EEXIST even if a client's earlier
                    # directory lookup was stale; ordinary rename would replace.
                    os.link(staged, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                except FileExistsError:
                    _finish_existing(path, payload, trusted_uid, parent, prefix)
            finally:
                try:
                    os.unlink(staged, dir_fd=parent)
                except FileNotFoundError:
                    # An ambiguous/retried NFS link may report EEXIST after
                    # creating this exact inode; verified alias recovery can
                    # already have removed its staging name.
                    pass
        _finish_existing(path, payload, trusted_uid, parent, prefix)
        os.fsync(parent)
    finally:
        if lock is not None:
            os.close(lock)
        os.close(parent)
