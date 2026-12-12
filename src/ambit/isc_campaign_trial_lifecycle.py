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
    raw = subprocess.check_output(['/usr/bin/squeue','-h','-u','user_srishti','-p','ambit','-o','%i'],
                                  text=True, timeout=10)
    return raw.split()


def cancel_jobs(jobs: list[str]) -> None:
    result = subprocess.run(['/usr/bin/scancel','--user=user_srishti','--partition=ambit',*jobs], capture_output=True, text=True, timeout=15)
    if result.returncode and set(jobs).intersection(active_jobs()):
        raise RuntimeError(result.stderr)


def drain(deadline: float, *, queue=active_jobs, cancel=cancel_jobs, clock=time.monotonic, sleep=time.sleep) -> None:
    """Keep the observer window open through scheduler epilog and terminal state."""
    while jobs := queue():
        if clock() >= deadline:
            cancel(jobs)
        sleep(1)
