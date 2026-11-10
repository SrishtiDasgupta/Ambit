"""Stable Linux procfs snapshots for trusted controller enrollment/capture."""

from __future__ import annotations

import hashlib
import os
import socket
import stat
from pathlib import Path, PurePosixPath

from .controller_capture import ControllerProcessObservation, _credentials
from .production_runtime_subject_linux import (
    _stable_read, _process_start_ticks, _process_tgid, _cgroup_membership,
    ProductionRuntimeSubjectLinuxError,
)


def _file_identity(value: os.stat_result) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_size, value.st_mode, value.st_mtime_ns, value.st_ctime_ns)


def _executable(path: Path) -> str:
    # /proc/PID/exe is deliberately a kernel magic link. Hash the file descriptor
    # it supplies; the pathname is not used as executable identity or exec proof.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise ValueError("controller executable snapshot is unavailable")
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        if _file_identity(before) != _file_identity(os.fstat(stream.fileno())):
            raise ValueError("controller executable changed during observation")
        return digest.hexdigest()


def observe_controller_process(*, pid: int, source_host: str | None = None,
                               proc_root: Path = Path("/proc"), cgroup_root: Path = Path("/sys/fs/cgroup"),
                               boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id")) -> ControllerProcessObservation:
    """Sample one leader's exact lifetime/scope without assigning a Slurm job."""
    if type(pid) is not int or pid < 1:
        raise ValueError("controller PID is invalid")
    try:
        boot = _stable_read(boot_id_path, "controller boot identity")
        process = proc_root / str(pid)
        initial_stat = _stable_read(process / "stat", "controller stat")
        status = _stable_read(process / "status", "controller status")
        membership = _stable_read(process / "cgroup", "controller cgroup")
        ticks = _process_start_ticks(initial_stat, pid)
        if _process_tgid(status, pid) != pid:
            raise ValueError("controller is not a process leader")
        path = PurePosixPath(_cgroup_membership(membership))
        current = cgroup_root
        for component in (None, *path.parts[1:]):
            if component is not None:
                current = current / component
            metadata = current.lstat()
            if not stat.S_ISDIR(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode):
                raise ValueError("controller cgroup directory is unsafe")
        scope = current.stat()
        digest = _executable(process / "exe")
        final_stat = _stable_read(process / "stat", "controller stat")
        final_status = _stable_read(process / "status", "controller status")
        final_membership = _stable_read(process / "cgroup", "controller cgroup")
        if (_process_start_ticks(final_stat, pid) != ticks or _process_tgid(final_status, pid) != pid
                or any(_credentials(status, key) != _credentials(final_status, key) for key in ("Uid", "Gid"))
                or _cgroup_membership(final_membership) != str(path)
                or boot != _stable_read(boot_id_path, "controller boot identity")
                or (scope.st_dev, scope.st_ino) != (current.stat().st_dev, current.stat().st_ino)):
            raise ValueError("controller process identity changed during observation")
        return ControllerProcessObservation(
            source_host=socket.gethostname() if source_host is None else source_host,
            boot_id=boot.decode("ascii").strip(), proc_stat=initial_stat,
            proc_status=status, proc_cgroup=membership, cgroup_id=scope.st_ino, executable_sha256=digest,
        )
    except ProductionRuntimeSubjectLinuxError as exc:
        raise ValueError("controller procfs observation is invalid") from exc
