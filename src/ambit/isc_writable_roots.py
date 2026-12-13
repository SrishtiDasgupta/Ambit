"""Enumerate writable directories using the trial account's actual Linux access checks."""
import json
import os
from pathlib import Path
import pwd
import re
import socket
import subprocess
import sys
import time


def scan(work: Path) -> dict:
    uid = os.getuid()
    account = pwd.getpwuid(uid)
    if not uid or not work.is_absolute():
        raise ValueError("Expected an unprivileged account and an absolute project path")
    required = {str(Path(p).resolve()) for p in (account.pw_dir, work, "/tmp", "/var/tmp", "/dev/shm")}
    roots = set(required)
    opaque = set()
    # procfs and sysfs have dynamic and process-relative trees. Paths inside
    # either require independent location evidence before they can pass.
    pending = [("/", frozenset())]
    while pending:
        path, parents = pending.pop()
        if path in required:
            continue
        if not os.access(path, os.X_OK):
            continue
        if os.access(path, os.W_OK):
            roots.add(path)
            continue
        if path in ("/proc", "/sys"):
            opaque.add(path)
            continue
        try:
            st = os.stat(path, follow_symlinks=False)
            key = st.st_dev, st.st_ino
            if key in parents:
                opaque.add(path)
                continue
            with os.scandir(path) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        pending.append((entry.path, parents | {key}))
        except OSError:
            opaque.add(path)
    return dict(host=socket.gethostname(), boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                uid=uid, mount_ns=os.stat("/proc/self/ns/mnt").st_ino, roots=sorted(roots), unresolved=sorted(opaque),
                captured_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME))


def inventory(work: Path) -> dict:
    source = Path(__file__).read_bytes()
    # The trial account cannot traverse the private release directory.
    run = subprocess.run(["/usr/sbin/runuser", "-u", "user_srishti", "--",
                          "/usr/bin/python3", "-I", "-B", "-", str(work)],
                         input=source, stdout=subprocess.PIPE, check=True)
    return json.loads(run.stdout)


def verified_scan(slot: str, profile: dict) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]+", slot):
        raise ValueError("Invalid trial directory")
    public = Path("/nfshome/ambit-projects")
    work = public / slot / "project"
    scan = inventory(work)
    if scan["mount_ns"] != os.stat("/proc/self/ns/mnt").st_ino:
        raise ValueError("Access scanner changed mount namespace")
    expected = profile["writable_locations"][scan["host"]]
    if scan["uid"] != expected["uid"] or not work.is_dir():
        raise ValueError("UID or project differs from profile")
    # Provisioning and retiring trial directories changes roots inside the
    # managed project export. Retain every such root in the actual sealed scan.
    for field in ("roots", "unresolved"):
        def fixed(paths):
            return {p for p in paths if public not in Path(p).parents}
        if fixed(scan[field]) != fixed(expected[field]):
            raise ValueError(f"{field} changed outside project export: "
                             f"{sorted(fixed(scan[field]) ^ fixed(expected[field]))}")
    return scan


def seal_supervisor_scope(request: Path) -> None:
    from .isc_campaign_call_witness import private_path
    private_path(request)
    spec = json.loads(request.read_bytes())
    profile = Path("/var/lib/ambit-readiness/site.json")
    private_path(profile)
    scan = verified_scan(spec["slot"], json.loads(profile.read_bytes()))
    scan.update(tag=spec["tag"], slot=spec["slot"])
    target = request.with_suffix(".scan")
    with target.open("x") as stream:
        os.fchmod(stream.fileno(), 0o400)
        json.dump(scan, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


if __name__ == "__main__":
    print(json.dumps(scan(Path(sys.argv[1])), sort_keys=True))
