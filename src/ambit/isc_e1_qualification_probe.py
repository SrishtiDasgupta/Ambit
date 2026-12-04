"""Run an isolated, allocation-free E1 attachment and burst check on White Lion."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import select
import signal
import socket
import stat
import subprocess
import sys
import time

BURST = 32
WAVE = 8
SITE_SBATCH = "/usr/bin/sbatch"
HOSTS = {"white-lion-login", *(f"white-lion-node{n}" for n in range(4, 8))}


def clock() -> dict:
    low = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    realtime = time.time_ns()
    high = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    return dict(boot_low=low, boot_high=high, realtime_ns=realtime)


def spawn(argv: list[str], output: Path, group: Path, witness: Path) -> subprocess.Popen:
    user = pwd.getpwnam("user_srishti")
    with output.open("xb") as stream, witness.open("xb") as report:
        witness_fd = report.fileno()

        def move_and_witness() -> None:
            (group / "cgroup.procs").write_text(str(os.getpid()))
            os.setsid()
            os.initgroups(user.pw_name, user.pw_gid)
            os.setgid(user.pw_gid)
            os.setuid(user.pw_uid)
            point = dict(clock(), pid=os.getpid(), uid=os.getuid(), gid=os.getgid(),
                         session_id=os.getsid(0), session_pid_namespace_inode=os.stat("/proc/self/ns/pid").st_ino)
            os.write(witness_fd, json.dumps(point).encode())
            os.close(witness_fd)

        return subprocess.Popen(argv, stdout=stream, stderr=subprocess.DEVNULL,
                                preexec_fn=move_and_witness, pass_fds=(witness_fd,),
                                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC"})


def run(root: Path, host: str) -> dict:
    if (os.geteuid() != 0 or host != socket.gethostname() or host not in HOSTS
            or root.parent != Path("/tmp") or not root.name.startswith("ambit-e1-qual.")):
        raise ValueError("unexpected qualification scope")
    if os.stat(SITE_SBATCH).st_mode & (stat.S_ISUID | stat.S_ISGID):
        raise ValueError("the witness requires sbatch to preserve real credentials")
    group = Path("/sys/fs/cgroup") / root.name
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    group.mkdir()
    witness_rows = []
    pending = []
    try:
        read_fd, write_fd = os.pipe()
        with (root / "sensor.stderr").open("xb") as errors:
            try:
                collector = subprocess.Popen([
                    str(root / "successful_exec_e1"), "--bpf-object", str(root / "successful_exec_e1.bpf.o"),
                    "--run-id", "isc-e1-native-qualification", "--source-host", host, "--boot-id", boot_id,
                    "--producer-instance-id", "isc-e1-native:" + host, "--target-cgroup", str(group),
                    "--scope", "exact", "--ring-capacity-bytes", "1048576", "--poll-ms", "20",
                    "--ready-fd", str(write_fd), "--output-directory", str(root),
                    "--partial-name", "events.jsonl.partial", "--final-name", "events.jsonl",
                ], stdout=subprocess.DEVNULL, stderr=errors, pass_fds=(write_fd,))
            finally:
                os.close(write_fd)
        try:
            if not select.select([read_fd], [], [], 12)[0] or os.read(read_fd, 6) != b"ready\n":
                raise RuntimeError(f"collector did not attach on {host}; inspect {root}/sensor.stderr")
            for offset in range(0, BURST + 1, WAVE):
                pending = []
                for i in range(offset, min(offset + WAVE, BURST + 1)):
                    argv = [SITE_SBATCH, "--version"] if i < BURST else ["/usr/bin/printf", "scope-negative\n"]
                    output, before = (root / f"{i:02}.{suffix}" for suffix in ("stdout", "before.json"))
                    child = spawn(argv, output, group, before)
                    pending.append((child, argv, output, before))
                for child, argv, output, before in pending:
                    rc = child.wait(timeout=10)
                    witness_rows.append(dict(argv=argv, before=json.loads(before.read_bytes()),
                                             after=clock(), stdout_hex=output.read_bytes().hex(), rc=rc))
                pending = []
        finally:
            os.close(read_fd)
            for child, *_ in pending:
                if child.poll() is None:
                    child.kill()
                child.wait()
            if collector.poll() is None:
                collector.send_signal(signal.SIGTERM)
            try:
                collector_rc = collector.wait(timeout=15)
            except subprocess.TimeoutExpired:
                collector.kill()
                collector.wait()
                raise
    finally:
        group.rmdir()
    return dict(host=host, boot_id=boot_id, kernel=os.uname().release, burst=BURST,
                collector_rc=collector_rc, commands=witness_rows)


if __name__ == "__main__":
    root_arg, host_arg = sys.argv[1:]
    root = Path(root_arg)
    try:
        report = run(root, host_arg)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report = dict(host=host_arg, error=type(error).__name__ + ": " + str(error))
    print(json.dumps(report, sort_keys=True))
    with (root / "witness.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, sort_keys=True)
        file.write("\n")
