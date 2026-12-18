"""Operator checks for the dedicated campaign account."""
import json
from pathlib import Path
import re
import subprocess
import time


def verify_limit(expected_minutes: int | str, record: Path) -> None:
    raw = subprocess.check_output(['/usr/bin/scontrol','-o','show','partition','ambit'], text=True, timeout=10)
    fields = dict(token.split('=',1) for token in raw.split() if '=' in token)
    expected = 'UNLIMITED' if expected_minutes == 'UNLIMITED' else f'00:{expected_minutes:02}:00'
    observed = fields.get('MaxTime')
    entry = dict(time_ns=time.time_ns(), expected=expected, observed=observed, partition=fields.get('PartitionName'))
    with record.open('x') as stream:
        json.dump(entry, stream)
    if entry['partition'] != 'ambit' or observed != expected or fields.get('DefaultTime') != 'NONE':
        raise ValueError(f'Campaign partition setup deviation: {entry}')


def active_jobs() -> list[str]:
    raw = subprocess.check_output(['/usr/bin/squeue','--array','-h','-u','user_srishti','-p','ambit','-o','%i'],
                                  text=True, timeout=10)
    jobs = raw.split()
    if any(not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", job) for job in jobs):
        raise ValueError(f"Unexpected Slurm job identifiers: {jobs}")
    return jobs


# Each login supervisor process serves one trial. Its deadline callback and
# final drain share cancellation requests, even if the queue changes between them.
_requested: set[str] = set()
_TERMINAL = {"BOOT_FAIL", "CANCELLED", "COMPLETED", "DEADLINE", "FAILED", "NODE_FAIL",
             "OUT_OF_MEMORY", "PREEMPTED", "REVOKED", "SPECIAL_EXIT", "TIMEOUT"}


def terminal_history(job: str, accounting: str) -> bool:
    rows = [line.split("|") for line in accounting.splitlines() if line.strip()]
    allocations = [r for r in rows if r[0] == job]
    if len(allocations) != 1:
        return False
    for row in rows:
        if len(row) != 4 or (row[0] != job and not row[0].startswith(job + ".")):
            return False
        state = row[1].partition(" ")[0]
        if state not in _TERMINAL or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", row[2]):
            return False
    return len(rows) > 1 or allocations[0][3] in ("Unknown", "None", "")


def confirmed_terminal(jobs: set[str]) -> bool:
    if not jobs:
        return True
    # Fetch all elements and steps of each parent together, including pending
    # elements that Slurm would otherwise collapse into a range.
    parents = sorted({job.split("_")[0] for job in jobs})
    history = subprocess.check_output(
        ["/usr/bin/sacct", "--array", "-nP", "-j", ",".join(parents),
         "-o", "JobID,State,End,Start"], text=True, timeout=15)
    records = {}
    for row in history.splitlines():
        element = row.split("|", 1)[0].split(".", 1)[0]
        records.setdefault(element, []).append(row)
    for job in jobs:
        if not terminal_history(job, "\n".join(records.get(job, []))):
            return False
    return True


def cancel_jobs(jobs: list[str]) -> None:
    # The account and partition are exclusive to the trial. Cancel a whole
    # array once, retaining each visible element for the retirement proof.
    groups = {}
    for job in set(jobs) - _requested:
        groups.setdefault(job.split("_")[0], set()).add(job)
    for parent, elements in sorted(groups.items()):
        result = subprocess.run(
            ["/usr/bin/scancel", "--user=user_srishti", "--partition=ambit", parent],
            capture_output=True, text=True, timeout=15)
        if result.returncode and "Invalid job id specified" not in result.stderr:
            raise RuntimeError(result.stderr)
        _requested.update(elements)


def drain(deadline: float, *, queue=active_jobs, cancel=cancel_jobs, clock=time.monotonic,
          sleep=time.sleep, confirmed=confirmed_terminal) -> None:
    """Wait for scheduler retirement, including the steps of cancelled jobs."""
    seen = set(_requested)
    requested = set(_requested)
    confirmation_deadline = max(clock(), deadline) + 120
    while True:
        jobs = set(queue())
        seen.update(jobs)
        now = clock()
        if now >= deadline and jobs - requested:
            cancel(sorted(jobs - requested))
            requested.update(jobs)
        if not jobs and confirmed(seen):
            return
        if now >= confirmation_deadline:
            raise RuntimeError(f"Slurm retirement unconfirmed: {sorted(seen)}")
        sleep(1)
