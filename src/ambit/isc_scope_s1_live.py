"""Stage the S1 qualification through existing worker and controller scopes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import time

sys.path[:0] = [str(Path(__file__).resolve().parent / "runtime.pyz"), str(Path(__file__).resolve().parent)]

from isc_scope_e1_live import (
    ENV, capture_worker_job, cgroup_scope, command, digest, native_capture, scoped_release, wait_for,
)
from session import write_new
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.observer_capture_replay import materialize_capture
from src.ambit.observer_segment_storage import FilesystemArchive
from src.ambit.isc_transitive_scope import ArchiveAdmission
from src.ambit.observer_archive_publication import publish_archive_metadata

LABEL = Path(__file__).resolve().parent.name
CASE = LABEL.rsplit("-scoped-", 1)[-1].removesuffix("-r2").removesuffix("-f1")
CASE = "qualification" if CASE.startswith("qual-") else CASE
JOB_NAME = "ambit-noaa-B" if CASE.startswith("s4-") else "ambit-noaa-D"
NODES = tuple(f"white-lion-node{i}" for i in range(1, 5))
SPOOL = Path("/nfshome/user_srishti") / LABEL
GATES = Path("/nfshome/ambit-isc-admission") / LABEL


def ready_directory(path: Path) -> None:
    path.mkdir(mode=0o755, exist_ok=True)
    metadata = path.lstat()
    if metadata.st_uid != 0 or not stat.S_ISDIR(metadata.st_mode) or metadata.st_mode & 0o022:
        raise ValueError(f"{path}: readiness directory lacks operator custody")


def replay(root: Path, report: dict) -> None:
    profile = report["release"]["capture_profile"]
    capture = root / "capture"
    result = materialize_capture(capture, FilesystemArchive(Path(profile["storage"]["archive"]), create=False),
                                 root / "replay", expected_manifest_sha256=digest(capture / "SHA256SUMS"))
    write_new(root / "review.json", json.dumps(result, sort_keys=True).encode())


def authority_directory(gates: Path) -> Path:
    ready_directory(gates)
    directory = gates / "authority"
    directory.mkdir(mode=0o700, exist_ok=True)
    metadata = directory.lstat()
    if metadata.st_uid != 0 or stat.S_IMODE(metadata.st_mode) != 0o700 or not stat.S_ISDIR(metadata.st_mode):
        raise ValueError("the submission authority directory lacks private operator custody")
    return directory


def watch_dependencies(gates: Path, pending_names: tuple[str, ...]):
    pending = authority_directory(gates) / "pending"
    pending.mkdir(mode=0o700, exist_ok=True)
    acct = pwd.getpwnam("user_srishti")
    last = 0.0
    recorded = set()

    def poll() -> None:
        nonlocal last
        if not pending_names or time.monotonic() - last < .2:
            return
        last = time.monotonic()
        jobs = command("/usr/bin/squeue", "--noheader", "--user", acct.pw_name, "--states", "PENDING",
                       "--name", ",".join(pending_names), "--format=%i").split()
        for job in jobs:
            if job in recorded:
                continue
            raw = command("/usr/bin/scontrol", "--oneliner", "show", "job", job)
            row = parse_snapshot(raw)
            if (row["state"] != "PENDING" or row["name"] not in pending_names or row["uid"] != acct.pw_uid
                    or row["job"] != job or not row["dependency"]):
                continue
            publish_archive_metadata(pending / f"{job}.json", (json.dumps(row, sort_keys=True) + "\n").encode())
            ready_directory(gates / job)
            write_new(gates / job / "dependency-seen", (job + "\n").encode(), 0o444)
            recorded.add(job)
    return poll


def controller(root: Path, *, timeout: float = 430, arguments: tuple[str, ...] = ("controller",),
               pending_names: tuple[str, ...] = ()) -> dict:
    acct = pwd.getpwnam("user_srishti")
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(mode=0o755, exist_ok=True)
    scope_path = parent / LABEL
    scope_path.mkdir()
    process = None

    def enter():
        (scope_path / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(acct.pw_name, acct.pw_gid)
        os.setgid(acct.pw_gid)
        os.setuid(acct.pw_uid)

    def launch(_binding):
        nonlocal process
        with (root / "control-input.json").open("rb") as source, (root / "controller.log").open("xb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(root / "control.py"), *arguments],
                stdin=source, stdout=log, stderr=subprocess.STDOUT, preexec_fn=enter,
                env=dict(ENV, HOME=acct.pw_dir))

    start = time.monotonic()
    watch = watch_dependencies(GATES, pending_names)

    def done() -> bool:
        if (process is not None and process.poll() is not None) or time.monotonic() - start > timeout:
            return True
        watch()
        return False

    try:
        release = scoped_release(root, cgroup_scope(root, "controller", LABEL))
        report = native_capture(root, release, launch, done, authority=authority_directory(GATES))
        report["controller_rc"] = process.poll() if process else None
        if (SPOOL / "controller-result.json").is_file():
            report["controller"] = json.loads((SPOOL / "controller-result.json").read_bytes())
        replay(root, report)
        return report
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        scope_path.rmdir()


def worker(root: Path) -> dict:
    host = os.uname().nodename
    acct = pwd.getpwnam("user_srishti")
    authority = authority_directory(GATES)
    authorizer = ArchiveAdmission(authority)
    flagged = {}

    def discover():
        ids = command("/usr/bin/squeue", "--noheader", "--user", acct.pw_name,
                      "--name", JOB_NAME, "--states", "RUNNING", "--format=%i").split()
        pairs = []
        for identity in ids:
            raw = command("/usr/bin/scontrol", "--oneliner", "show", "job", identity)
            info = parse_snapshot(raw)
            if info["command"] != str(SPOOL / CASE / "profile.sbatch"):
                continue
            fields = raw.split()
            node_value, = [word.partition("=")[2] for word in fields if word.startswith("NodeList=")]
            assigned = sorted(command("/usr/bin/scontrol", "show", "hostnames", node_value).split())
            if (info["job"] != identity or info["uid"] != acct.pw_uid or info["dependency"] is not None
                    or info["name"] != JOB_NAME or info["workdir"] != str(SPOOL / CASE / "work")
                    or assigned != list(NODES)):
                raise ValueError("the independently verified S1 allocation differs")
            verdict = authorizer.examine(info)
            if verdict["admitted"]:
                pairs.append((identity, info, verdict))
                flagged.pop(identity, None)
            else:
                flagged[identity] = verdict
        if len(pairs) > 1:
            raise ValueError("multiple eligible S1 jobs")
        return pairs[0] if pairs else None

    try:
        job, info, verdict = wait_for(discover, seconds=250)
    except TimeoutError:
        return dict(error="missing proven scheduler admission", flagged_submissions=flagged)
    ready = GATES / job
    ready_directory(ready.parent.parent)
    ready_directory(ready.parent)
    ready_directory(ready)
    report = capture_worker_job(root, job, lambda _binding: write_new(ready / host, (job + "\n").encode(), 0o444),
                                authority=authority, admission=verdict)
    report["live_scheduler"] = info
    report["submission_admission"] = verdict
    report["flagged_submissions"] = flagged
    replay(root, report)
    return report


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    if (root != Path("/var/tmp") / LABEL or os.geteuid() != 0
            or not re.fullmatch(r"ambit-worker-profiles-isc-(?:s1-scoped-(?:qual-0[1-2]|s1-0[1-5])|s4-scoped-s4-0[1-5])(?:-f1)?(?:-r2)?", LABEL)):
        raise ValueError("S1 qualification requires the operator's private location")
    host = os.uname().nodename
    if host not in (*NODES, "white-lion-login"):
        raise ValueError("host outside the fixed S1 qualification envelope")
    print(json.dumps(controller(root) if host == "white-lion-login" else worker(root), sort_keys=True))
