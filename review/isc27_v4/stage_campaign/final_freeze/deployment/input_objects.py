"""Attest operator-staged input files on each host before opening the trial."""
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import sys
import time


def measure(path: Path) -> dict:
    parent = os.open("/", os.O_DIRECTORY)
    try:
        for component in path.parent.parts[1:]:
            next_fd = os.open(component, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            os.close(parent)
            parent = next_fd
        fd = os.open(path.name, os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    finally:
        os.close(parent)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid != 0:
            raise ValueError(f"Untrusted staged object {path}")
        mid = next(line.split()[1] for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines() if line.startswith("mnt_id:"))
        mount, = [line for line in Path("/proc/self/mountinfo").read_text().splitlines() if line.split()[0] == mid]
        fs = mount.split(" - ")[1].split()[0]
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
        after = os.fstat(fd)
        if (before.st_mtime_ns, before.st_ctime_ns, before.st_size) != (after.st_mtime_ns, after.st_ctime_ns, after.st_size):
            raise ValueError("Staged object changed during measurement")
        return dict(path=str(path), inspected_path=str(path), host=socket.gethostname().split(".")[0],
                    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                    mount_id=int(mid), mount_namespace=os.stat("/proc/self/ns/mnt").st_ino,
                    filesystem=fs, device_major=os.major(before.st_dev), device_minor=os.minor(before.st_dev),
                    inode=before.st_ino, mtime_ns=before.st_mtime_ns, observed_ns=time.time_ns(),
                    sha256=digest.hexdigest(), storage_class=("shared" if fs in ("nfs", "nfs4") else
                    "node-local" if path == Path("/var/lib/gr4j/forcing/current.dly") and fs in ("ext4","xfs") else "unknown"))


if __name__ == "__main__":
    fixture = json.loads(sys.argv[1])
    rows = []
    for name, pin in fixture["inputs"].items():
        if Path(name).name != name:
            raise ValueError("Invalid fixture filename")
        row = measure(Path(fixture["project"])/"inputs"/name)
        if row["sha256"] != pin:
            raise ValueError("Project pin mismatch")
        rows.append(row)
    if fixture["flow"] == "gr4j" and socket.gethostname().startswith("white-lion-node"):
        rows.append(measure(Path("/var/lib/gr4j/forcing/current.dly")))
    print(json.dumps(rows))
