"""Fixed White Lion qualification for E1a live scheduler evidence."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
import time

RUN = "ambit-worker-profiles-isc-e1a"
LOGIN = "white-lion-login"
NODE = "white-lion-node4"
PYTHON = "/usr/bin/python3.10"
SLURM_ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC", "HOME": os.environ.get("HOME", "/")}
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "TIMEOUT", "NODE_FAIL", "OUT_OF_MEMORY", "BOOT_FAIL", "DEADLINE"}


def clock_sample() -> dict:
    boot_low = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    realtime_ns = time.time_ns()
    boot_high = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    return dict(host=os.uname().nodename, boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                boot_low=boot_low, boot_high=boot_high, realtime_ns=realtime_ns)


def publish(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(payload, file, sort_keys=True)
        file.write("\n")


def command(argv: list[str], cwd: Path, timeout: int = 20) -> dict:
    before = clock_sample()
    result = subprocess.run(argv, cwd=cwd, env=SLURM_ENV,
                            capture_output=True, text=True, timeout=timeout, check=False)
    return dict(argv=argv, before=before, after=clock_sample(), rc=result.returncode,
                stdout=result.stdout, stderr=result.stderr)


def job_id(receipt: dict) -> str:
    matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", receipt["stdout"])
    if not matched or receipt["rc"]:
        raise ValueError("the submission result contains no accepted job ID")
    return matched[1]


def submit_argv(root: Path, name: str, script: Path, parent: str | None) -> list[str]:
    args = ["/usr/bin/sbatch", "--parsable", "--export=NIL", "--nodes=1", "--ntasks=1",
            "--cpus-per-task=1", "--mem=256M", f"--nodelist={NODE}", "--time=00:02:00",
            f"--job-name={name}", f"--chdir={root}", f"--output={root}/%j.out", f"--error={root}/%j.err"]
    if parent is not None:
        if not re.fullmatch(r"[1-9][0-9]*", parent):
            raise ValueError("invalid parent ID")
        args.append(f"--dependency=afterok:{parent}")
    return [*args, str(script)]


def submit(root: Path, role: str, argv: list[str]) -> str:
    receipt = command(argv, root, timeout=12)
    publish(root / f"{role}-submit.json", receipt)
    job = job_id(receipt)
    snapshot = command(["/usr/bin/scontrol", "--oneliner", "show", "job", job], root, timeout=8)
    publish(root / f"{role}-scheduler.json", snapshot)
    if snapshot["rc"]:
        raise ValueError(f"{role} scheduler snapshot failed")
    return job


def wait_terminal(root: Path, job: str) -> str:
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        status = command(["/usr/bin/sacct", "--noheader", "--parsable2", "-j", job,
                          "-o", "JobIDRaw,State,ExitCode,NodeList"], root, timeout=12)
        for row in status["stdout"].splitlines():
            pieces = row.split("|")
            if pieces[0] == job and len(pieces) > 1 and pieces[1].split()[0] in TERMINAL:
                publish(root / f"accounting-{job}.json", status)
                return pieces[1].split()[0]
        time.sleep(2)
    raise TimeoutError(f"no terminal Slurm accounting for {job}")


def in_job(root: Path) -> None:
    if os.uname().nodename != NODE or int(os.environ["SLURM_PROCID"]) != 0:
        raise ValueError("in-job control did not start as the expected rank")
    parent = os.environ["SLURM_JOB_ID"]
    session = os.getsid(0)
    script = root / "child.sh"
    direct = submit(root, "injob", submit_argv(root, "isc-e1a-injob", script, parent))
    args = submit_argv(root, "isc-e1a-contention", script, parent)
    barrier = threading.Barrier(2)
    target = int(time.time()) + 1.15

    def collide(role: str) -> str:
        barrier.wait(timeout=4)
        time.sleep(max(0, target - time.time()))
        if os.getsid(0) != session:
            raise ValueError("contention submitter changed session")
        return submit(root, role, args)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(collide, role) for role in ("collision-a", "collision-b")]
        collision = [first.result(), second.result()]
    publish(root / "injob-context.json", dict(job=parent, step=os.environ["SLURM_STEP_ID"], rank=0,
             host=os.uname().nodename, pid=os.getpid(), control_session=session, children=[direct, *collision]))


def controller(root: Path) -> None:
    if root != Path("/nfshome/user_srishti") / RUN or os.uname().nodename != LOGIN or os.getuid() == 0:
        raise ValueError("unexpected E1a testing root or identity")
    root.mkdir(mode=0o700, exist_ok=False)
    script = root / "control.py"
    script.write_text(sys.stdin.read(), encoding="utf-8")
    child = root / "child.sh"
    child.write_text("#!/bin/bash\nset -euo pipefail\nexec /usr/bin/sleep 8\n", encoding="utf-8")
    parent = root / "parent.sh"
    parent.write_text("#!/bin/bash\nset -euo pipefail\nexec " + shlex.join([
        "/usr/bin/srun", "--nodes=1", "--ntasks=1", f"--nodelist={NODE}",
        PYTHON, str(script), "injob", str(root),
    ]) + "\n", encoding="utf-8")
    result: dict = {"run_id": RUN, "accounting": {}}
    try:
        job = submit(root, "login", submit_argv(root, "isc-e1a-login", child, None))
        result["login"] = job
        result["accounting"][job] = wait_terminal(root, job)
        parent_id = submit(root, "parent", submit_argv(root, "isc-e1a-parent", parent, None))
        result["parent"] = parent_id
        result["accounting"][parent_id] = wait_terminal(root, parent_id)
        for role in ("injob", "collision-a", "collision-b"):
            path = root / f"{role}-submit.json"
            if path.exists():
                accepted = job_id(json.loads(path.read_bytes()))
                result[role] = accepted
                result["accounting"][accepted] = wait_terminal(root, accepted)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    publish(root / "controller-result.json", result)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    action, directory = sys.argv[1:]
    if action == "controller":
        controller(Path(directory))
    elif action == "injob":
        in_job(Path(directory))
    else:
        raise ValueError("unexpected E1a action")
