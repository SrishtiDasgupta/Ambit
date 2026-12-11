"""Measure and bound AMBIT's allocation prolog without returning a job failure."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import argparse
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import time

JOB = re.compile(r"[1-9][0-9]{0,9}")
CGROUPS = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope")
WATCHDOG_SECONDS = 55
SETUP_FAILURES = frozenset({"spool-reserve", "capture-setup-failed"})


def allocation_budget_ns(watchdog_seconds: int) -> int:
    """Reserve time to persist the fail-open outcome before the hard watchdog."""
    if type(watchdog_seconds) is not int or watchdog_seconds not in (10, 55, 120):
        raise ValueError("Unsupported qualification watchdog")
    return watchdog_seconds * 1_000_000_000 - 250_000_000


BUDGET_NS = allocation_budget_ns(WATCHDOG_SECONDS)


@dataclass(frozen=True)
class Allocation:
    host: str
    boot: str
    job: str
    uid: int


def trusted_json(path: Path) -> dict:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022 or info.st_size > 16384:
            raise ValueError(f"{path.name} is outside operator custody")
        return json.load(stream)


def cgroup(directory: Path, job: str) -> int | None:
    try:
        witness = (directory / f"job_{job}").stat(follow_symlinks=False)
        return witness.st_ino if stat.S_ISDIR(witness.st_mode) else None
    except FileNotFoundError:
        return None


def wait_for_recording(allocation: Allocation, start: int, read_cgroup, marker, *,
                       clock=time.monotonic_ns, sleep=time.sleep, budget_ns=BUDGET_NS) -> dict:
    """Check readiness for this boot and cgroup generation before releasing."""
    first_seen = None
    error = None
    while clock() < start + budget_ns:
        group = read_cgroup()
        if group is not None and first_seen is None:
            first_seen = clock()
        row = None
        try:
            row = marker()
        except (FileNotFoundError, ValueError, OSError) as exc:
            if not isinstance(exc, FileNotFoundError):
                error = str(exc)
        observed = clock()
        if (row and group is not None and observed < start + budget_ns
                and all(row.get(key) == value for key, value in asdict(allocation).items())
                and row.get("cgroup_id") == group and row.get("admitted") is True):
            common = dict(asdict(allocation), cgroup_id=group, started_ns=start,
                          cgroup_first_seen_ns=first_seen, finished_ns=observed)
            if (row.get("status") == "unavailable" and row.get("failure_reason") in SETUP_FAILURES
                    and type(row.get("failed_ns")) is int and start <= row["failed_ns"] <= observed):
                return dict(common, status="unavailable", gap=True, failure_reason=row["failure_reason"])
            if (row.get("status") != "unavailable" and type(row.get("collectors_ready_ns")) is int
                    and 0 < row["collectors_ready_ns"] <= observed):
                return dict(common, status="ready", gap=False, collectors_ready_ns=row["collectors_ready_ns"])
        sleep(min(.05, max(0, (start + budget_ns - observed) / 1e9)))
    return dict(asdict(allocation), status="timeout", started_ns=start,
                cgroup_first_seen_ns=first_seen, finished_ns=clock(), gap=True, last_marker_error=error)


def write_record(path: Path, row: dict) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(row, file, sort_keys=True)
        file.write("\n")


def selects_job(config: dict, job: str, name: str, array_job: str = "") -> bool:
    if config.get("name_independent") is True:
        excluded = config["excluded_jobs"]
        return job not in excluded and array_job not in excluded
    return name.startswith(config["job_name_prefix"])


def main(state: Path, mode: str) -> None:
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    start = clock()
    job = os.environ.get("SLURM_JOB_ID", "")
    uid = os.environ.get("SLURM_JOB_UID", "")
    if os.geteuid() != 0 or not JOB.fullmatch(job) or not uid.isdecimal():
        return
    config = trusted_json(state/"config.json")
    host = socket.gethostname()
    if host not in config["hosts"] or int(uid) != config["uid"]:
        return
    independent = config.get("name_independent") is True
    expected = os.environ.get("SLURM_JOB_NAME", "")
    if not expected and not independent:
        # Some node prologs omit JobName. Use the live scheduler to select
        # qualification jobs. This query is inside the total time budget.
        reply = subprocess.run(["/usr/bin/scontrol", "-o", "show", "job", job],
                               capture_output=True, text=True, timeout=.6, check=False)
        matched = re.search(r"(?:^|\s)JobName=(\S+)", reply.stdout)
        expected = matched[1] if matched else ""
    if not selects_job(config, job, expected, os.environ.get("SLURM_ARRAY_JOB_ID", "")):
        return
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    allocation = Allocation(host, boot, job, int(uid))
    group = cgroup(CGROUPS, job)
    write_record(state/"requests"/(job+".json"), dict(asdict(allocation), started_ns=start,
                 cgroup_present_at_entry=group is not None, step_extern_present=(
                     (CGROUPS/f"job_{job}"/"step_extern").is_dir()), cgroup_id=group, name=expected))
    if mode == "probe" or not independent and expected.endswith("-probe"):
        result = dict(asdict(allocation), status="probe", started_ns=start, finished_ns=clock(),
                      cgroup_id=group)
    else:
        result = wait_for_recording(allocation, start, lambda: cgroup(CGROUPS, job),
                                    lambda: trusted_json(state/"ready"/(job+".json")), clock=clock,
                                    budget_ns=allocation_budget_ns(config.get("watchdog_seconds", WATCHDOG_SECONDS)))
    write_record(state/"receipts"/(job+".json"), result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("mode", choices=("probe", "gate"))
    args = parser.parse_args()
    main(args.state, args.mode)
