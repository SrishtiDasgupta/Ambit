"""Attempt two known-missing opens with resident and untouched argument pages."""

import ctypes
import errno
import json
import mmap
import os
from pathlib import Path
import select
import subprocess
import sys
import time


def run_opens(root: Path) -> list[dict]:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int, ctypes.c_long]
    libc.mmap.restype = ctypes.c_void_p
    libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    libc.openat.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    rows = []
    for resident, label in [(True, "warm"), (False, "cold")]:
        path = root / f"{label}-absent"
        payload = os.fsencode(path) + b"\0"
        with (root / f"{label}-buffer").open("x+b") as buffer:
            buffer.write(payload)
            buffer.flush()
            address = libc.mmap(None, mmap.PAGESIZE, mmap.PROT_READ, mmap.MAP_PRIVATE, buffer.fileno(), 0)
            if address == ctypes.c_void_p(-1).value:
                raise OSError(ctypes.get_errno(), "mmap")
            try:
                if resident:
                    assert ctypes.string_at(address, len(payload)) == payload
                begin = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                fd = libc.openat(-100, address, os.O_RDONLY | os.O_CLOEXEC)
                status = ctypes.get_errno()
                end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                rows.append(dict(path=str(path), resident=resident, pid=os.getpid(),
                                 begin_ns=begin, end_ns=end, fd=fd, errno=status))
                if fd >= 0:
                    os.close(fd)
            finally:
                libc.munmap(address, mmap.PAGESIZE)
    return rows


def probe(root: Path, collector: str, bpf: str) -> None:
    group = Path("/sys/fs/cgroup") / Path(Path("/proc/self/cgroup").read_text().strip().split("::", 1)[1]).relative_to("/")
    if not group.name.startswith("ambit-fs-path-") or group.suffix != ".scope":
        raise ValueError("an isolated calibration cgroup is required")
    read_fd, write_fd = os.pipe()
    try:
        with (root / "collector.stderr").open("xb") as stderr:
            argv = [collector, bpf, str(group), str(group.stat().st_ino), "exact",
                    "4194304", "500000", str(root / "filesystem.raw"), str(root / "collector.json"),
                    str(write_fd)]
            with subprocess.Popen(argv, pass_fds=(write_fd,), stderr=stderr) as capture:
                try:
                    if not select.select([read_fd], [], [], 10)[0] or os.read(read_fd, 1) != b"1":
                        raise RuntimeError("collector readiness was not witnessed")
                    rows = run_opens(root)
                    with (root / "witnesses.json").open("x") as receipt:
                        json.dump(dict(host=os.uname().nodename, kernel=os.uname().release,
                                       boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                                       cgroup_id=group.stat().st_ino, calls=rows), receipt)
                    if any(row["fd"] >= 0 or row["errno"] != errno.ENOENT for row in rows):
                        raise RuntimeError("the application did not observe ENOENT for both controls")
                finally:
                    if capture.poll() is None:
                        capture.terminate()
                        try:
                            capture.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            capture.kill()
                            capture.wait(timeout=5)
                if capture.returncode:
                    raise RuntimeError(f"collector exited {capture.returncode}")
    finally:
        os.close(read_fd)
        os.close(write_fd)


if __name__ == "__main__":
    probe(Path(__file__).parent, sys.argv[1], sys.argv[2])
