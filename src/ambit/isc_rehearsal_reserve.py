"""Operator-owned shared-storage monitor for a single dedicated-account window."""
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

GIB = 1024**3
RESERVE = 10 * GIB
INTERVAL = 60


def must_stop(available: int, previous: int | None) -> bool:
    consumption = max(0, previous - available) if previous is not None else 0
    return available <= RESERVE + max(2 * GIB, 2 * consumption)


def available_bytes() -> int:
    stats = os.statvfs("/nfshome")
    return stats.f_bavail * stats.f_frsize


def check_window() -> list[str]:
    result = subprocess.check_output(["/usr/bin/squeue", "-h", "-u", "user_srishti", "-p", "ambit",
                                      "-o", "%i"], text=True, timeout=8)
    return result.split()


def monitor(root: Path, finished: threading.Event) -> None:
    scope = Path("/sys/fs/cgroup/ambit-observed") / root.name
    previous = None
    stopped = False
    with (root/"reserve-watchdog.jsonl").open("x", buffering=1) as log:
        def record(**fields):
            log.write(json.dumps(dict(time_ns=time.time_ns(), **fields))+"\n")
        while True:
            try:
                free = available_bytes()
                stopped |= must_stop(free, previous)
                record(available=free, previous=previous, reserve=RESERVE, stop=stopped)
                previous = free
            except OSError as exc:
                stopped = True
                record(error=str(exc), stop=True)
            if stopped:
                (root/"reserve-stop").touch()
                try:
                    if scope.exists():
                        # Only this controller and its descendants enter this cgroup.
                        for raw in (scope/"cgroup.procs").read_text().split():
                            try:
                                os.kill(int(raw), signal.SIGTERM)
                            except ProcessLookupError:
                                pass
                        time.sleep(2)
                        if (scope/"cgroup.kill").exists():
                            (scope/"cgroup.kill").write_text("1")
                    jobs = check_window()
                    if jobs:
                        subprocess.run(["/usr/bin/scancel", "--user=user_srishti", "--partition=ambit", *jobs],
                                       check=True, timeout=10)
                    record(cancelled=jobs)
                except (OSError, subprocess.SubprocessError) as exc:
                    record(cleanup_error=str(exc))
                    time.sleep(2)
                    continue
                if finished.is_set() and not jobs:
                    return
            if finished.wait(2 if stopped else INTERVAL) and not stopped:
                return
