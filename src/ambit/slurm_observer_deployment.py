"""Exact observation-only AMBIT configuration checks, independent of workflows.

This validates a dedicated administrator-owned AMBIT stack slot. It is not a
general Slurm configuration editor or a claim of kernel-source readiness.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat


NOTICE_SOCKET = Path('/run/ambit-slurm-observer/s')


def optional_stack(plugin: Path, *, observed_job_id: int | None = None) -> bytes:
    if (not isinstance(plugin,Path) or re.fullmatch(
            r'/opt/ambit/slurm-observer/[0-9a-f]{64}/observer[.]so',str(plugin)) is None):
        raise ValueError('observer plugin must name an immutable release artifact')
    suffix = ''
    if observed_job_id is not None:
        if type(observed_job_id) is not int or not 0 <= observed_job_id < 2**32:
            raise ValueError('invalid observer job filter')
        suffix = ' observed-job=' + (str(observed_job_id) if observed_job_id else 'none')
    return f'optional {plugin} notice-socket={NOTICE_SOCKET}{suffix}\n'.encode('ascii')


def require_optional_stack(payload: bytes,plugin: Path) -> str:
    if not isinstance(payload,bytes) or payload!=optional_stack(plugin):
        raise ValueError('installed AMBIT stack is not the exact optional notice-only configuration')
    return hashlib.sha256(payload).hexdigest()


def read_active_stack(path: Path, *, trusted_uid: int = 0,
                      service_directory_owner: tuple[int,int] | None = None) -> bytes:
    """Read the exact protected file through no-follow directory descriptors.

    A service-owned immediate parent is accepted only by explicit owner binding;
    this does not trust that UID at any other directory or in the file itself.
    """
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('invalid active stack path')
    parent=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    descriptor=-1
    def identity(info):
        return (info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,
                info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    try:
        for index,part in enumerate(path.parts[1:-1]):
            child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            os.close(parent); parent=child
            info=os.fstat(parent)
            service=(index==len(path.parts)-3 and service_directory_owner is not None
                and (info.st_uid,info.st_gid)==service_directory_owner and stat.S_IMODE(info.st_mode)==0o755)
            trusted=(info.st_uid in (0,trusted_uid)
                and (not info.st_mode&0o022 or (info.st_uid==0 and info.st_mode&stat.S_ISVTX)))
            if not service and not trusted:
                raise ValueError('active stack directory custody disagrees')
        descriptor=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=parent)
        before=os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=trusted_uid or before.st_nlink!=1
                or stat.S_IMODE(before.st_mode)!=0o444 or not 1<=before.st_size<=65536):
            raise ValueError('active stack file custody disagrees')
        with os.fdopen(os.dup(descriptor),'rb') as stream: payload=stream.read(65537)
        named=os.stat(path.name,dir_fd=parent,follow_symlinks=False)
        if identity(before)!=identity(os.fstat(descriptor)) or identity(before)!=identity(named) or len(payload)!=before.st_size:
            raise ValueError('active stack changed during inspection')
        return payload
    finally:
        if descriptor>=0: os.close(descriptor)
        os.close(parent)
