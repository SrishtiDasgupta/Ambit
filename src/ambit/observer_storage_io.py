"""Protected, bounded file I/O shared by observer storage implementations."""
from __future__ import annotations

import os
from pathlib import Path
import re
import stat
import uuid

from .slurm_observer_service import _directory, _identity
from .trusted_control_publication import _rename_noreplace


def valid_digest(value: object) -> bool:
    return isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value) is not None


def open_regular(path: Path, uid: int) -> int:
    parent=_directory(path.parent,uid)
    try:
        fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
    finally:os.close(parent)
    info=os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_nlink!=1
            or info.st_mode&0o022):
        os.close(fd)
        raise ValueError('unsafe storage file')
    return fd


def read_bytes(path: Path, uid: int, maximum: int = 64*1024*1024) -> bytes:
    fd=open_regular(path,uid)
    try:
        before=os.fstat(fd)
        if before.st_size>maximum:raise ValueError('storage metadata exceeds its bound')
        with os.fdopen(os.dup(fd),'rb') as stream:payload=stream.read(maximum+1)
        if len(payload)!=before.st_size or _identity(before)!=_identity(os.fstat(fd)):
            raise ValueError('storage file changed during read')
        return payload
    finally:os.close(fd)


def write_new(path: Path, payload: bytes) -> None:
    """Publish one complete singly linked file, never replacing an existing name.

    A link/unlink pair leaves an unsafe second alias if the publisher dies between
    those calls. Exclusive atomic rename has only absent or singly linked final
    states. Crash-left unpublished temporary files remain diagnostic artifacts.
    """
    parent=_directory(path.parent,os.geteuid())
    try:
        temporary='.partial-index-'+uuid.uuid4().hex
        fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,
                   0o600,dir_fd=parent)
        published=False
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(payload);stream.flush();os.fchmod(stream.fileno(),0o400)
                os.fsync(stream.fileno())
            _rename_noreplace(parent,temporary,path.name)
            published=True
            os.fsync(parent)
        finally:
            if not published:
                os.unlink(temporary,dir_fd=parent)
    finally:os.close(parent)
