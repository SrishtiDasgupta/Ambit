"""Run one isolated existing-hook attach and controlled open."""
import datetime
import json
import os
from pathlib import Path
import pwd
import select
import signal
import subprocess
import sys

from records import opened_paths, opens

WORK = Path(__file__).resolve().parent
ACCT = pwd.getpwnam("user_srishti")


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def enter(group):
    def child_setup():
        if group is not None:
            (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(ACCT.pw_name, ACCT.pw_gid)
        os.setgid(ACCT.pw_gid)
        os.setuid(ACCT.pw_uid)
    return child_setup


def main():
    name, file, *command = sys.argv[1:]
    outside = command[:1] == ["--outside"]
    if outside:
        command = command[1:]
    work = WORK / name
    work.mkdir(mode=0o700)
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(exist_ok=True)
    group = parent / f"{WORK.name}-{name}"
    group.mkdir()
    proc = None
    opened = None
    started = utc()
    err = None
    rd, wr = os.pipe()
    try:
        log = (work / "collector.stderr").open("xb")
        proc = subprocess.Popen([WORK / "filesystem-prototype", WORK / "filesystem-prototype.bpf.o",
            group, str(group.stat().st_ino), "target-and-descendants", "134217728", "100000",
            work / "native.raw", work / "terminal.json", str(wr)],
            env=dict(os.environ, AMBIT_NFS_FH_OUTPUT=str(work / "handle.bin"), AMBIT_NFS_FH_LIBBPF_DEBUG="1"),
            stderr=log, stdout=log, pass_fds=(wr,))
        os.close(wr)
        if not select.select([rd], [], [], 35)[0] or os.read(rd, 1) != b"1":
            raise RuntimeError(f"collector did not attach, status={proc.poll()}")
        args = command or ["/bin/cat", "--", file]
        child = subprocess.Popen(args, preexec_fn=enter(None if outside else group),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        _, stderr = child.communicate(timeout=150)
        opened = dict(pid=child.pid, rc=child.returncode, stderr=stderr.decode(errors="replace"))
    except Exception as failure:
        err = str(failure)
    finally:
        if proc is not None and proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=20)
        os.close(rd)
        group.rmdir()
    recorded = []
    native_matches = []
    if (work / "native.raw").exists() and (work / "handle.bin").exists():
        for row in opened_paths(work / "native.raw", work / "handle.bin"):
            if row["path"] == file or row["path"].endswith("/" + Path(file).name):
                recorded.append(row)
        joined = {(item["pid"], item["entry_boot_ns"]): item["status"] for item in recorded}
        name_matches = lambda row: row["path"] == file or Path(row["path"]).name == Path(file).name
        native_matches = [
            dict(row, nfs_handle=joined.get((row["pid"], row["entry_boot_ns"]),
                                           "no_vfs_object" if not row["enriched"] else "not_nfs"))
            for row in opens(work / "native.raw") if name_matches(row)
        ]
    result = dict(host=os.uname().nodename, kernel=os.uname().release, started_utc=started,
                  ended_utc=utc(), actor=opened, captures=recorded,
                  observed_scope=not outside, matching_native_opens=native_matches,
                  error=err, collector_rc=proc.returncode if proc else None,
                  terminal=json.loads((work / "terminal.json").read_bytes()) if (work / "terminal.json").exists() else None)
    (work / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
