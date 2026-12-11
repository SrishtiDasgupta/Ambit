"""Attest the calling controller process against the live login slice."""
import os
from pathlib import Path
import socket


def placement() -> dict:
    uid = os.getuid()
    group, = (r[3:] for r in Path('/proc/self/cgroup').read_text().splitlines() if r.startswith('0::'))
    path = Path('/sys/fs/cgroup') / group.lstrip('/')
    ancestor, = (p for p in (path, *path.parents) if p.name == f'user-{uid}.slice')
    cpu = (ancestor/'cpu.max').read_text().split()
    memory = int((ancestor/'memory.max').read_text())
    if (socket.gethostname() != 'white-lion-login' or uid != 39200065 or cpu[0]=='max'
            or int(cpu[0]) != 2*int(cpu[1]) or memory != 4*1024**3):
        raise RuntimeError('Controller outside the qualified login limits')
    return dict(pid=os.getpid(), uid=uid, group=group, cpu_max=cpu, memory_max=memory)
