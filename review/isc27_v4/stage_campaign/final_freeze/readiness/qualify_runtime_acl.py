"""Filesystem-only site control and repair of the enumerated historical runtimes."""
import errno
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import sys
import time

root = Path(__file__).absolute().parent
sys.path.insert(0, str(root))
import runtime_acl as policy

base = policy.BASE
host = socket.gethostname()
paths = [base/name/"runtime.pyz" for name in json.loads((root/"history.json").read_bytes())[host]]
account = pwd.getpwnam("user_srishti")


def can_open(path):
    pid = os.fork()
    if pid == 0:
        try:
            os.initgroups(account.pw_name, account.pw_gid)
            os.setgid(account.pw_gid)
            os.setuid(account.pw_uid)
            with path.open("rb") as f:
                f.read(1)
        except PermissionError:
            os._exit(1)
        except BaseException:
            os._exit(2)
        os._exit(0)
    _, status = os.waitpid(pid, 0)
    rc = os.waitstatus_to_exitcode(status)
    if rc not in (0, 1):
        raise ValueError(f"Access check failed at {path}, rc={rc}")
    return rc == 0


def verify_plugstack(path, release):
    stack = (path/"plugstack.conf.candidate").read_text()
    if (stack != release["plugstack"] or str(path/"observer.so") not in stack.split()
            or ".final-incoming-" in stack or not (path/"observer.so").is_file()):
        raise ValueError("Invalid published plugstack")
    return stack.strip()


def disposable():
    shutil.copyfile(paths[0], root/"runtime.pyz")
    module = policy.install(root)
    reference = module.verify_release(paths[0].parent)
    profile = reference["capture_profile"]
    storage = dict(profile["storage"], spool="/var/lib/ambit/"+root.name, archive="/nfshome/"+root.name+"-"+host)
    kwargs = dict(storage_policy=storage, recording_policy=profile["recording_policy"],
                  filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                  source_selection=profile["source_selection"], maximum_seconds=profile["maximum_seconds"])
    release = module.stage_release(paths[0].parent, base, reference["artifacts"], **kwargs)
    dest = base/release["release_id"]
    try:
        assert module.verify_release(dest) == release
        plugstack = verify_plugstack(dest, release)
        assert not can_open(dest/"runtime.pyz") and can_open(dest/"observer.so")
        try:
            module.stage_release(paths[0].parent, base, reference["artifacts"], **kwargs)
        except FileExistsError:
            pass
        else:
            raise ValueError("Release collision did not fail")
        assert not can_open(dest/"runtime.pyz") and module.verify_release(dest) == release
        alias = root/"alias"
        alias.symlink_to(root/"operator.py")
        for bad in [alias, root/".."/root.name/"operator.py", Path("/var/tmp/arbitrary/operator.py")]:
            try:
                policy.trusted(bad)
            except (ValueError, PermissionError):
                continue
            raise ValueError("Accepted alias")
        print(json.dumps(dict(host=host, phase="disposable", private_operator=str(root), release=release["release_id"],
                  verified_all_artifacts=True, runtime_readable=False, observer_readable=True,
                  aliases_rejected=3, collision_rejected=True, plugstack=plugstack)), flush=True)
    finally:
        shutil.rmtree(dest)  # Only the release just created with this control's unique storage identity.


def repair(selected=paths):
    for path in selected:
        policy.trusted(path)
        manifest = path.parent/"release.json"
        policy.trusted(manifest)
        release = json.loads(manifest.read_bytes())
        assert release["release_id"] == path.parent.name
        pin = release["artifacts"]["runtime.pyz"]
        assert pin == json.loads((root/"candidate.json").read_bytes())["runtime_sha256"]
        old_access = can_open(path)
        before = {q.name:(q.lstat().st_ino,q.lstat().st_ctime_ns) for q in path.parent.iterdir() if q!=path}
        result = policy.deny(path, pin)
        assert before == {q.name:(q.lstat().st_ino,q.lstat().st_ctime_ns) for q in path.parent.iterdir() if q!=path}
        assert not can_open(path)
        print(json.dumps(dict(host=host,phase="repair",path=str(path),previously_readable=old_access,
                              readable=False,unchanged_siblings=len(before),**result)),flush=True)


def after_control():
    tag = sys.argv[2]
    if not re.fullmatch(r"f23e2e[0-9]+", tag):
        raise ValueError("Invalid closed control")
    state = Path("/var/lib/ambit-final-freeze")
    window = state/"journals"/(tag+".window.json")
    policy.trusted(window)
    if json.loads(window.read_bytes())["tag"] != tag or (state/"receiver-owner.json").exists():
        raise ValueError("Receiver still active or window mismatch")
    expected = "/var/lib/ambit/isc-campaign-shell-"+tag
    selected = []
    for path in sorted(base.glob("*/runtime.pyz")):
        manifest = path.parent/"release.json"
        if not manifest.is_file():
            continue
        metadata = json.loads(manifest.read_bytes())
        if metadata["capture_profile"].get("storage", {}).get("spool") == expected and can_open(path):
            selected.append(path)
    print(json.dumps(dict(host=host, phase="after-control", tag=tag, verified_window=str(window),
                          exposed=[str(p) for p in selected])), flush=True)
    repair(selected)


with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    {"disposable":disposable,"repair":repair,"after-control":after_control}[sys.argv[1]]()
