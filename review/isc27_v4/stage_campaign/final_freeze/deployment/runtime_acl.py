"""Final campaign operator. Stage a verified release privately, then publish with the site ACL."""
import ctypes
import errno
import functools
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import stat
import struct
import sys
import tempfile

UID = 39200065
BASE = Path("/opt/ambit/slurm-observer")


def trusted(path):
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Absolute canonical site path required")
    for item in (*reversed(path.parents), path):
        st = item.lstat()
        if item == Path("/var/tmp"):
            if (len(path.parts) < 5 or not re.fullmatch(r"isc-campaign-shell-f23(?:r1|acl)[0-9]+", path.parts[3])
                    or (st.st_uid, st.st_gid, st.st_mode) != (0, 0, stat.S_IFDIR | 0o1777)):
                raise PermissionError(item)
            trial = Path(*path.parts[:4]).lstat()
            if (trial.st_uid, trial.st_gid, trial.st_mode) != (0, 0, stat.S_IFDIR | 0o700):
                raise PermissionError("Expected root-private final trial directory")
            continue
        if st.st_uid or st.st_mode & 0o022 or stat.S_ISLNK(st.st_mode):
            raise PermissionError(item)


ATTR = "system.posix_acl_access"
ENTRY = struct.Struct("<HHI")
UNDEFINED = 0xffffffff


def read_acl(fd, mode):
    try:
        raw = os.getxattr(fd, ATTR)
    except OSError as exc:
        if exc.errno != errno.ENODATA:
            raise
        return {(1, UNDEFINED): (mode >> 6) & 7, (4, UNDEFINED): (mode >> 3) & 7,
                (32, UNDEFINED): mode & 7}
    if raw[:4] != struct.pack("<I", 2):
        raise ValueError("Unsupported POSIX ACL")
    return {(tag, who): permissions for tag, permissions, who in ENTRY.iter_unpack(raw[4:])}


def deny(path, sha):
    trusted(path)
    if path.name != "runtime.pyz" or pwd.getpwnam("user_srishti").pw_uid != UID:
        raise ValueError("Unexpected site runtime or UID")
    with path.open("rb") as stream:
        fd = stream.fileno()
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or hashlib.sha256(stream.read()).hexdigest() != sha:
            raise ValueError("Unexpected site runtime identity")
        original = read_acl(fd, before.st_mode)
        expected = dict(original)
        expected.setdefault((16, UNDEFINED), original[4, UNDEFINED])
        expected[2, UID] = 0
        if expected != original:
            raw = b"".join(ENTRY.pack(tag, perms, who) for (tag, who), perms in sorted(expected.items()))
            os.setxattr(fd, ATTR, struct.pack("<I", 2) + raw)
            os.fsync(fd)
        after = os.fstat(fd)
        stream.seek(0)
        if (read_acl(fd, after.st_mode) != expected or not os.path.samestat(before, path.lstat())
                or (before.st_uid, before.st_gid, before.st_mode) != (after.st_uid, after.st_gid, after.st_mode)
                or hashlib.sha256(stream.read()).hexdigest() != sha):
            raise ValueError("Runtime ACL postcondition failed")
        return dict(changed=expected != original, mode=oct(stat.S_IMODE(after.st_mode)), sha256=sha,
                    uid=UID, inode=before.st_ino, other_entries_preserved=True)


def publish(stage, incoming, parent, pins, **options):
    if parent != BASE:
        raise ValueError("Unexpected release publication root")
    trusted(parent)
    with tempfile.TemporaryDirectory(prefix=".final-incoming-", dir=parent) as tmp:
        private = Path(tmp)
        if stat.S_IMODE(private.stat().st_mode) != 0o700:
            raise PermissionError(private)
        release = stage(incoming, private, pins, **options)
        name = release["release_id"]
        source = private/name
        if (not re.fullmatch(r"[a-f0-9]{64}", name)
                or str(parent/name/"observer.so") not in release["plugstack"].split()
                or str(private) in release["plugstack"]):
            raise ValueError("Plugstack does not reference final plugin path")
        deny(source/"runtime.pyz", pins["runtime.pyz"])
        # Both directories are on the site release filesystem. Never replace an existing release.
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.renameat2(-100, os.fsencode(source), -100, os.fsencode(parent/name), 1):
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error), parent/name)
        fd = os.open(parent, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return release


def install(root):
    runtime = root/"runtime.pyz"
    trusted(runtime)
    trusted(root/"candidate.json")
    trusted(root/"operator.py")
    candidate = json.loads((root/"candidate.json").read_bytes())
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != candidate["runtime_sha256"]:
        raise ValueError("Unexpected capture runtime")
    if hashlib.sha256((root/"operator.py").read_bytes()).hexdigest() != candidate["operator_sha256"]:
        raise ValueError("Unexpected operator")
    sys.path.insert(0, str(runtime))
    from src.ambit import slurm_observer_release
    if not slurm_observer_release.__file__.startswith(str(runtime) + "/"):
        raise ValueError("Unpinned release module")
    slurm_observer_release.stage_release = functools.partial(publish, slurm_observer_release.stage_release)
    return slurm_observer_release


if __name__ == "__main__":
    root = Path(__file__).absolute().parent
    trusted(root/"operator.py")
    install(root)
    runpy.run_path(str(root/"operator.py"), run_name="__main__")
