"""Fence the existing scientific timer with operator-owned, job-bound markers."""
from pathlib import Path
import os
import shlex
import tempfile


def publish_gate(destination: Path, job: str) -> None:
    """Expose the readable marker only after root finishes writing it."""
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".gate-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write((job + "\n").encode())
            stream.flush()
            os.fchmod(stream.fileno(), 0o444)
            os.fsync(stream.fileno())
            os.link(temporary, destination)
        finally:
            temporary.unlink()


def timer_source(gates: Path, hosts: tuple[str, ...], *, timeout: int = 180) -> str:
    """Generate the batch-side timer for the unchanged scientific command."""
    if not gates.is_absolute() or not hosts or len(hosts) != len(set(hosts)) or timeout <= 0:
        raise ValueError("invalid timed gate configuration")
    return f"""import json, os, socket, subprocess, sys, time
from pathlib import Path

gates = Path({str(gates)!r})
hosts = {hosts!r}
job = os.environ["SLURM_JOB_ID"]


def wait(phase):
    start = time.monotonic_ns()
    partial = Path("gate-" + phase + ".partial")
    with partial.open("x") as stream:
        json.dump(dict(job=job, start_ns=start), stream)
    partial.rename("gate-" + phase + ".json")
    while time.monotonic_ns() - start < {timeout} * 10**9:
        try:
            if all((gates / (phase + "-" + host)).read_text() == job + "\\n" for host in hosts):
                return time.monotonic_ns() - start
        except FileNotFoundError:
            pass
        time.sleep(.05)
    raise TimeoutError(phase + " marker unavailable for job " + job)


before_wait = wait("before")
before = time.monotonic_ns()
rc = subprocess.call(sys.argv[1:])
after = time.monotonic_ns()
with Path("scientific-timing.partial").open("x") as stream:
    json.dump(dict(job=job, host=socket.gethostname(), rc=rc, start_ns=before, end_ns=after), stream)
Path("scientific-timing.partial").rename("scientific-timing.json")
after_wait = wait("after")
with Path("e2b-gate-timing.json").open("x") as stream:
    json.dump(dict(job=job, before_ns=before_wait, after_ns=after_wait), stream)
raise SystemExit(rc)
"""


def submission_plan(options: list[str], script: str, *, scoped: bool) -> tuple[list[str], str]:
    """Keep the native E1 identity arguments visible while preserving Slurm options."""
    if not scoped:
        return ["/usr/bin/sbatch", *options, script], ""
    identity = ("--job-name=", "--chdir=")
    cli, directives = [], []
    for option in options:
        if option == "--parsable" or option.startswith(identity):
            cli.append(option)
        else:
            directives.append("#SBATCH " + shlex.quote(option) + "\n")
    return ["/usr/bin/sbatch", *cli, script], "".join(directives)
