"""Attest resolved site files used by native launchers on this host."""
from __future__ import annotations

import os
from pathlib import Path
import stat

# The receiver extension is a root-installed Slurm plugin on the qualification host.
LIBRARY_ROOTS = tuple(Path(p) for p in ("/usr/lib", "/usr/lib64", "/usr/local/lib",
                                        "/opt/ambit/slurm-observer", "/opt/ambit/launcher-receipt-q1", "/opt/flexcluster/ambit-egress"))


def inspect_site_object(path: str, *, shared_project: Path | None = None) -> dict:
    """Sample local regular files by pinned descriptor. Only protected site ELF objects may pass."""
    original = Path(path)
    if not original.is_absolute() or '..' in original.parts:
        return dict(status="uninspectable")
    try:
        resolved = original.resolve(strict=True)
        # Pin the inode before opening it for a four-byte format check. Never
        # open a device, FUSE file, proc entry, FIFO or user-selected remote file.
        handle = os.open(resolved, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
        try:
            proc = Path("/proc/self/fd") / str(handle)
            info = os.fstat(handle)
            if not stat.S_ISREG(info.st_mode):
                return dict(status="unclassified-object")
            line = next(s for s in Path(f"/proc/self/fdinfo/{handle}").read_text().splitlines()
                        if s.startswith("mnt_id:"))
            mount = line.split()[1]
            filesystem = next(s.split(" - ", 1)[1].split()[0] for s in
                              Path("/proc/self/mountinfo").read_text().splitlines() if s.split()[0] == mount)
            # The operator may opt in to four-byte reads on the known project
            # NFS export. Resolve and pin first; never follow a path on FUSE.
            pinned = Path(os.readlink(proc))
            if pinned != resolved or not os.path.samestat(info, resolved.stat()):
                return dict(status="changed-object")
            project_regular = (shared_project is not None and filesystem in ("nfs", "nfs4")
                               and pinned.is_relative_to(shared_project))
            if not project_regular and filesystem not in ("ext4", "xfs", "tmpfs"):
                return dict(status="unsupported-filesystem", filesystem=filesystem)
            fd = os.open(proc, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
            try:
                before = os.fstat(fd)
                magic = os.read(fd, 4)
                after = os.fstat(fd)
            finally:
                os.close(fd)
        finally:
            os.close(handle)
        if before.st_ctime_ns != after.st_ctime_ns or not os.path.samestat(after, resolved.stat()):
            return dict(status="changed-object")
        library = magic == b'\x7fELF'
        allowed = (any(resolved.is_relative_to(prefix) for prefix in LIBRARY_ROOTS)
                   and after.st_uid == 0 and not after.st_mode & 0o022
                   and all(st.st_uid == 0 and stat.S_ISDIR(st.st_mode) and not st.st_mode & 0o022
                           for st in (d.lstat() for d in resolved.parents)))
        kind = ("site-library" if allowed else "outside-library") if library else "verified-nonlibrary"
        return dict(status="verified", kind=kind, resolved=str(resolved), filesystem=filesystem, ctime_ns=after.st_ctime_ns,
                    object=[os.major(after.st_dev), os.minor(after.st_dev), after.st_ino])
    except (OSError, ValueError, RuntimeError, StopIteration) as exc:
        return dict(status="uninspectable", reason=type(exc).__name__)
