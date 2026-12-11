"""Thirty-minute publication workload for one four-worker allocation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import time


SECONDS = 1800
PERIOD = 0.25


def activity(root: Path, role: str, done=None) -> None:
    start = time.monotonic()
    ticks = 0
    while True:
        subprocess.run(["/usr/bin/true"], check=True)
        with (root / "publication-input.txt").open("rb") as source:
            source.read()
        ticks += 1
        finished = done() if done is not None else time.monotonic() - start >= SECONDS
        if finished:
            break
        time.sleep(PERIOD)
    sample = dict(host=socket.gethostname(), role=role, seconds=time.monotonic() - start,
                  ticks=ticks, target_worker_seconds=SECONDS, job=os.environ.get("SLURM_JOB_ID"))
    (root / f"publication-{role}-{sample['host']}.json").write_text(json.dumps(sample) + "\n")


def controller(root: Path, workers: tuple[str, ...]) -> None:
    tag = root.name.removeprefix("isc-campaign-shell-")
    (root / "publication-input.txt").write_text("publication qualification fixture\n")
    script = "/usr/bin/srun --ntasks-per-node=1 " + shlex.join(
        ["/usr/bin/python3", str(root / "publication-worker.py"), str(root)])
    output = subprocess.check_output(
        ["/usr/bin/sbatch", "--parsable", "--nodes=4", "--ntasks=4", "--ntasks-per-node=1",
         "--mem=128M", "--time=00:36:00", f"--nodelist={','.join(workers)}",
         f"--job-name=acq-{tag}-sustained", f"--chdir={root}",
         f"--output={root}/%j.out", f"--error={root}/%j.err", "--wrap", script], text=True)
    job = output.strip().partition(";")[0]
    if not job.isdecimal():
        raise ValueError(f"Unexpected Slurm submission receipt {output!r}")
    (root / "sustained.job").write_text(job + "\n")
    last_poll = 0.0
    deadline = time.monotonic() + 2250

    def done() -> bool:
        nonlocal last_poll
        now = time.monotonic()
        if now > deadline:
            raise TimeoutError(f"Publication job {job} exceeded its qualification deadline")
        if now - last_poll < 2:
            return False
        last_poll = now
        return not subprocess.check_output(["/usr/bin/squeue", "-h", "-j", job], timeout=10).strip()

    activity(root, "controller", done)
    for host in workers:
        row = json.loads((root / f"publication-worker-{host}.json").read_bytes())
        if row["seconds"] < SECONDS or row["job"] != job:
            raise ValueError(f"Incomplete publication workload on {host}: {row}")


if __name__ == "__main__":
    activity(Path(sys.argv[1]), "worker")
