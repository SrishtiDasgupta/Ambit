"""Exact-object engineering probes for paired controller capture qualification."""

from __future__ import annotations

import errno
import hashlib
import os
import stat
from pathlib import Path

from .production_native_run_evidence import _file
from .filesystem_sensor_abi import FilesystemOpenRawRecord


PROBE_BYTES = b"ambit-paired-controller-filesystem-probe\n"
_SCHEMA = "ambit.controller-filesystem-qualification-probes/v0.1"


def _identity(path: Path) -> dict[str, object]:
    value = path.lstat()
    if not stat.S_ISREG(value.st_mode) or value.st_uid != os.geteuid() or value.st_nlink != 1:
        raise ValueError("filesystem probe object is unavailable or unsafe")
    return {"path": str(path), "inode": value.st_ino, "device_major": os.major(value.st_dev), "device_minor": os.minor(value.st_dev)}


def create_filesystem_probes(root: Path, *, execution_gid: int, namespace_inode: int | None = None) -> dict[str, object]:
    """Create root-controlled objects before the worker is launched."""
    metadata = root.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022:
        raise ValueError("filesystem probe parent is unsafe")
    if namespace_inode is None:
        namespace_inode = Path("/proc/self/ns/mnt").stat().st_ino
    if type(namespace_inode) is not int or namespace_inode < 1:
        raise ValueError("filesystem probe namespace is unavailable")
    for name, payload, mode in (("probe-input", PROBE_BYTES, 0o444), ("probe-output", b"", 0o660)):
        path = root / name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if name == "probe-output":
            os.chown(path, os.geteuid(), execution_gid)
        path.chmod(mode)
    missing = root / "probe-missing"
    if missing.exists() or missing.is_symlink():
        raise FileExistsError(missing)
    return {"schema_version": _SCHEMA, "input": _identity(root / "probe-input"), "output": _identity(root / "probe-output"),
            "missing": {"path": str(missing)}, "payload_sha256": hashlib.sha256(PROBE_BYTES).hexdigest(),
            "mount_namespace_inode": namespace_inode}


def execute_filesystem_probes(plan: dict[str, object]) -> None:
    """Perform ordinary worker opens; only the trusted collectors observe them."""
    descriptor = os.open(plan["input"]["path"], os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    with os.fdopen(descriptor, "rb") as stream:
        if stream.read(len(PROBE_BYTES) + 1) != PROBE_BYTES:
            raise ValueError("filesystem probe input bytes disagree")
    descriptor = os.open(plan["output"]["path"], os.O_WRONLY | os.O_TRUNC | getattr(os, "O_CLOEXEC", 0))
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(PROBE_BYTES)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        descriptor = os.open(plan["missing"]["path"], os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    except OSError as exc:
        if exc.errno != errno.ENOENT:
            raise
    else:
        os.close(descriptor)
        raise ValueError("filesystem missing probe unexpectedly opened")


def freeze_filesystem_probes(plan: dict[str, object]) -> None:
    path = Path(plan["output"]["path"])
    if _identity(path) != plan["output"] or stat.S_IMODE(path.lstat().st_mode) != 0o660:
        raise ValueError("filesystem probe output object changed")
    path.chmod(0o444)
    if _file(path) != plan["payload_sha256"]:
        raise ValueError("filesystem probe output bytes disagree")


def verify_filesystem_probes(plan: dict[str, object], records: tuple[FilesystemOpenRawRecord, ...], *,
        binding: dict[str, object], execution_gid: int, interval: tuple[int, int]) -> dict[str, int]:
    """Require exact actor, time, flags and kernel object evidence for each open."""
    if (set(plan) != {"schema_version", "input", "output", "missing", "payload_sha256", "mount_namespace_inode"}
            or plan["schema_version"] != _SCHEMA or plan["payload_sha256"] != hashlib.sha256(PROBE_BYTES).hexdigest()
            or type(plan["mount_namespace_inode"]) is not int or plan["mount_namespace_inode"] < 1):
        raise ValueError("filesystem probe plan disagrees")
    for role in ("input", "output"):
        path = Path(plan[role]["path"])
        if _identity(path) != plan[role] or stat.S_IMODE(path.lstat().st_mode) != 0o444 or _file(path) != plan["payload_sha256"]:
            raise ValueError("filesystem probe object or bytes changed")
    if Path(plan["missing"]["path"]).exists() or Path(plan["missing"]["path"]).is_symlink():
        raise ValueError("filesystem missing probe was created")
    counts = {}
    for role, label in (("input", "read"), ("output", "write"), ("missing", "missing")):
        path = plan[role]["path"].encode()
        hits = [value for value in records if value.input_path == path and not value.input_path_truncated]
        if len(hits) != 1:
            raise ValueError("filesystem probe evidence multiplicity disagrees")
        value = hits[0]
        if (value.pid != binding["controller_pid"] or value.tgid != binding["controller_pid"]
                or value.uid != binding["execution_uid"] or value.gid != execution_gid or value.cgroup_id != binding["target_cgroup_id"]
                or not interval[0] <= value.entry_boot_ns <= value.exit_boot_ns <= interval[1]
                or value.flags & os.O_ACCMODE != (os.O_WRONLY if role == "output" else os.O_RDONLY)):
            raise ValueError("filesystem probe actor, clock or access flags disagree")
        if role == "missing":
            if value.result != -errno.ENOENT or value.result_errno != errno.ENOENT or value.object_enriched:
                raise ValueError("filesystem failed-open evidence disagrees")
        elif (value.result < 0 or value.result_errno != 0 or not value.object_enriched
                or value.inode != plan[role]["inode"] or value.device_major != plan[role]["device_major"]
                or value.device_minor != plan[role]["device_minor"] or value.mount_namespace_inode != plan["mount_namespace_inode"]
                or not value.entry_boot_ns <= value.object_boot_ns <= value.exit_boot_ns
                or (role == "output" and not value.flags & os.O_TRUNC)):
            raise ValueError("filesystem successful-open object evidence disagrees")
        counts[label] = 1
    return counts
