"""Pre-trial identities under protected site library directories, in the host mount namespace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import tempfile
import time

from .isc_campaign_call_witness import private_path
from .isc_launcher_object_catalog import LIBRARY_ROOTS


OBSERVER_PIN = "cccbc7971db4edb6bf7457e483dc0b38ef7fbbf488d0037b382b4024ce348c5a"
OBSERVER = Path("/opt/ambit/slurm-observer") / OBSERVER_PIN / "observer.so"
SYSTEM_INPUTS = tuple(Path(p) for p in (
    "/etc/ld.so.cache", "/etc/passwd", "/etc/group", "/etc/hosts", "/etc/host.conf",
    "/etc/nsswitch.conf", "/etc/gai.conf", "/etc/resolv.conf", "/etc/localtime",
    "/etc/services", "/etc/protocols", "/etc/slurm/slurm.conf", "/etc/slurm/plugstack.conf",
    "/etc/slurm/flexcluster-ambit-slurm.conf", "/etc/slurm/flexcluster-ambit.plugstack.conf",
    "/etc/slurm/flexcluster-ambit-egress.conf", "/etc/slurm/gres.conf",
    "/etc/slurm/topology.conf", "/etc/slurm/cgroup.conf"))


def identity(st: os.stat_result) -> list[int]:
    return [os.major(st.st_dev), os.minor(st.st_dev), st.st_ino]


def prefix_roots() -> dict:
    roots = {}
    for path in LIBRARY_ROOTS:
        try:
            try:
                private_path(path)
            except PermissionError:
                continue
            st = path.lstat()
            if not stat.S_ISDIR(st.st_mode):
                raise PermissionError(path)
            roots[str(path)] = dict(status="verified", object=identity(st))
        except FileNotFoundError:
            roots[str(path)] = dict(status="absent")
        except OSError:
            roots[str(path)] = dict(status="untrusted")
    return roots


def snapshot(tag: str) -> dict:
    if not re.fullmatch(r"f23[a-z0-9]+", tag):
        raise ValueError("Invalid trial tag")
    roots = prefix_roots()
    files = {}
    # Do not descend into nested mounts (including bind mounts). No file payload is read.
    mounts = {os.fsdecode(re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), line.split()[4]))
              for line in Path("/proc/self/mountinfo").read_bytes().splitlines()}
    def raise_error(exc):
        raise exc
    for root, entry in roots.items():
        if entry["status"] != "verified":
            continue
        for parent, directories, names, fd in os.fwalk(root, onerror=raise_error):
            protected = []
            for name in directories:
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if (stat.S_ISDIR(st.st_mode) and not st.st_uid and not st.st_mode & 0o022
                        and os.path.join(parent, name) not in mounts):
                    protected.append(name)
            directories[:] = protected
            for name in names:
                path = os.path.join(parent, name)
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if stat.S_ISREG(st.st_mode) and not st.st_uid and not st.st_mode & 0o022 and path not in mounts:
                    files[path] = [*identity(st), st.st_ctime_ns]
    for candidate in SYSTEM_INPUTS:
        if candidate.exists():
            path = candidate.resolve(strict=True)
            try:
                private_path(path)
            except PermissionError:
                continue
            st = path.stat()
            if stat.S_ISREG(st.st_mode):
                files[str(path)] = [*identity(st), st.st_ctime_ns]
    private_path(OBSERVER)
    with OBSERVER.open("rb") as stream:
        st = os.fstat(stream.fileno())
        pin = hashlib.sha256(stream.read()).hexdigest()
    if pin != OBSERVER_PIN or files.get(str(OBSERVER)) != [*identity(st), st.st_ctime_ns]:
        raise ValueError("Fixed observer differs from pre-trial catalog")
    observer = dict(path=str(OBSERVER), identity=identity(st), sha256=pin)
    if roots != prefix_roots():
        raise ValueError("Site prefixes changed during collection")
    return dict(schema=1, tag=tag, host=socket.gethostname(),
                boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                captured_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME), prefixes=roots, files=files, observer=observer)


def project_catalog(pre: dict, objects: dict, roots: dict, tag: str, host: str, boot: str) -> dict:
    result = dict(host=host, boot=boot, objects={})
    if (pre.get("schema"), pre.get("tag"), pre.get("host"), pre.get("boot")) != (1, tag, host, boot):
        return result
    verified = {Path(p) for p, r in roots.items() if r.get("status") == "verified"
                and p in map(str, LIBRARY_ROOTS) and pre["prefixes"].get(p) == r}
    accepted = []
    for obj in objects.values():
        path = obj.get("resolved")
        kind = obj.get("kind")
        approved_name = path and (verified.intersection(Path(path).parents) or
                                  (kind == "verified-nonlibrary" and path in pre["files"]))
        if (kind in ("site-library", "verified-nonlibrary") and obj.get("status") == "verified"
                and approved_name and isinstance(obj.get("object"), list)
                and pre["files"].get(path) == [*obj["object"], obj.get("ctime_ns")]):
            accepted.append(obj["object"])
    if "writable_inventory" in pre:
        result["writable_inventory"] = pre["writable_inventory"]
    result["site_prefix_catalog"] = dict(tag=tag, captured_boot_ns=pre["captured_boot_ns"], identities=accepted)
    return result


def seal(directory: Path, tag: str, slot: str | None = None) -> None:
    private_path(directory)
    pre = snapshot(tag)
    if any(entry["status"] != "verified" for entry in pre["prefixes"].values()):
        raise ValueError("Site library prefix missing or untrusted")
    if slot is not None:
        from .isc_writable_roots import verified_scan
        site = Path("/var/lib/ambit-readiness/site.json")
        private_path(site)
        pre["writable_inventory"] = verified_scan(slot, json.loads(site.read_bytes()))
    raw = json.dumps(pre, sort_keys=True, separators=(",", ":")).encode()
    path = directory/(tag+".prefix.json")
    with tempfile.NamedTemporaryFile(dir=directory) as tmp:
        tmp.write(raw)
        tmp.flush()
        os.fchmod(tmp.fileno(), 0o400)
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)
    print(json.dumps(dict(host=pre["host"], boot=pre["boot"], prefixes=pre["prefixes"],
                          files=len(pre["files"]), sha256=hashlib.sha256(raw).hexdigest())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("tag")
    parser.add_argument("slot", nargs="?")
    args = parser.parse_args()
    seal(args.directory, args.tag, args.slot)
