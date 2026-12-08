"""Read the prototype's digest-only sidecar and the unchanged native open stream."""
import struct
from pathlib import Path

NATIVE = struct.Struct("<HHIQQQQqQQ12I4iHH4B16s256s256s2I")
HANDLE = struct.Struct("<QQQQQIIHH32s4x")
STATUS = {1: "present", 2: "module_btf_unavailable", 3: "kernel_read_failed", 4: "invalid_length"}


def handles(path: Path):
    with path.open("rb") as stream:
        while raw := stream.read(HANDLE.size):
            (entry, major, minor, inode, namespace, mount, pid, status, length, digest) = HANDLE.unpack(raw)
            if status not in STATUS or (status == 1 and not 0 < length <= 128) or (
                status != 1 and (length or any(digest))
            ):
                raise ValueError("invalid NFS handle sidecar record")
            yield dict(entry_boot_ns=entry, dev=[major, minor], ino=inode, mnt_id=mount,
                       mntns=namespace, pid=pid, status=STATUS[status],
                       length=length if status == 1 else None, sha256=digest.hex() if status == 1 else None)


def opens(path: Path):
    with path.open("rb") as stream:
        while raw := stream.read(NATIVE.size):
            row = NATIVE.unpack(raw)
            if row[:3] != (1, 1, NATIVE.size):
                raise ValueError("native record header differs")
            yield dict(entry_boot_ns=row[3], pid=row[13], result=row[7], enriched=bool(row[30]),
                       path=row[-4].rstrip(b"\x00").decode(errors="replace"))


def opened_paths(native: Path, sidecar: Path):
    rows = {(row["pid"], row["entry_boot_ns"]): row for row in opens(native)}
    result = []
    for handle in handles(sidecar):
        key = (handle["pid"], handle["entry_boot_ns"])
        row = rows.pop(key)
        result.append(dict(handle, path=row["path"], result=row["result"]))
    return result
