"""Fixed White Lion controls for observed submissions and detached login work."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

CONTROL_IDS = {"ambit-worker-profiles-isc-a001", "ambit-worker-profiles-isc-a002"}
CONTROL_NODE = "white-lion-node4"
PYTHON = "/usr/bin/python3.10"
JOB_ID = re.compile(r"[1-9][0-9]*")
SBATCH = (
    "/usr/bin/sbatch", "--parsable", "--nodes=1", "--ntasks=1", "--cpus-per-task=1",
    "--mem=256M", f"--nodelist={CONTROL_NODE}", "--time=00:02:00", "--export=NIL",
)


def parent_submission() -> list[str]:
    return [*SBATCH, "--job-name=isc-a1-parent", "--output=parent.stdout",
            "--error=parent.stderr", "parent.sbatch"]


def child_submission(parent_job: str) -> list[str]:
    if not JOB_ID.fullmatch(parent_job):
        raise ValueError("invalid parent job ID")
    return [*SBATCH, "--job-name=isc-a1-child", f"--dependency=afterok:{parent_job}",
            "--output=child.stdout", "--error=child.stderr", "child.sbatch"]


def parse_job_id(stdout: str) -> str:
    matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", stdout)
    if not matched:
        raise ValueError("unexpected Slurm submission reply")
    return matched[1]


def verify_detached_times(call: dict, copy: dict) -> dict:
    if not call["dispatch_ns"] <= copy["begin_ns"] <= copy["end_ns"]:
        raise ValueError("copy started outside the originating call's timeline")
    return {"finishes_after_return": copy["end_ns"] > call["return_ns"],
            "begins_after_return": copy["begin_ns"] > call["return_ns"]}


def now() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def process() -> dict:
    return dict(host=os.uname().nodename, pid=os.getpid(), ppid=os.getppid(), sid=os.getsid(0),
                uid=os.getuid(), boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                boottime_ns=now(), realtime_ns=time.time_ns())


def write_receipt(path: Path, payload: dict) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(payload, file, sort_keys=True)
        file.write("\n")


def capture_command(argv: list[str], output: Path, timeout: int = 20) -> dict:
    begin = process()
    result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    receipt = dict(argv=argv, before=begin, after=process(), rc=result.returncode,
                   stdout=result.stdout, stderr=result.stderr)
    write_receipt(output, receipt)
    if result.returncode:
        raise ValueError(f"{Path(argv[0]).name} failed, see {output.name}")
    return receipt


def scheduler_snapshot(job: str, path: Path) -> dict:
    return capture_command(["/usr/bin/scontrol", "--oneliner", "show", "job", job], path)


def await_terminal(job: str, root: Path) -> str:
    query = ["/usr/bin/sacct", "--noheader", "--parsable2", "--jobs", job,
             "--format=JobIDRaw,State,ExitCode,NodeList,Submit,User"]
    deadline = time.monotonic() + 150
    for attempt in range(1, 53):
        available = max(1, int(deadline - time.monotonic()))
        row = capture_command(query, root/f"accounting-{job}-{attempt:02}.json", min(12, available))
        for line in row["stdout"].splitlines():
            record = line.split("|")
            if record[0] == job and record[1].split()[0] in {
                "COMPLETED","FAILED","CANCELLED","TIMEOUT","NODE_FAIL","OUT_OF_MEMORY","BOOT_FAIL","DEADLINE"
            }:
                return record[1]
        if deadline <= time.monotonic():
            break
        time.sleep(3)
    raise TimeoutError(f"job {job} has no terminal accounting within the control deadline")


def run_child_submit(root: Path) -> None:
    if os.uname().nodename != CONTROL_NODE:
        raise ValueError("parent step landed on an unexpected node")
    parent = os.environ["SLURM_JOB_ID"]
    receipt = capture_command(child_submission(parent), root/"child-submit.json")
    child = parse_job_id(receipt["stdout"])
    scheduler_snapshot(child, root/"child-scheduler.json")


def run_detached_copy(root: Path, variant: str) -> None:
    if variant == "setsid" and os.fork():
        os._exit(0)
    # Both processes have bounded work and inherit the observer-scoped cgroup.
    time.sleep(1)
    before = process()
    source = root / "copy-source.txt"
    target = root / f"{variant}-copy.txt"
    shutil.copyfile(source, target)
    after = process()
    write_receipt(root/f"{variant}-worker.json", dict(
        before=before, after=after, begin_ns=before["boottime_ns"], end_ns=after["boottime_ns"],
        source=str(source), destination=str(target), sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
    ))


def detached_controls(root: Path, source: Path) -> list[dict]:
    (root/"copy-source.txt").write_text("AMBIT detached login control\n")
    results = []
    for variant, prefix in (
        ("nohup", ["/usr/bin/nohup"]), ("setsid", ["/usr/bin/setsid", "--fork"]),
    ):
        command = shlex.join([*prefix, PYTHON, str(source), "copy", str(root), variant])
        shell = ["/usr/bin/bash", "-c", command + ' </dev/null >"$1" 2>&1 & printf "%s\\n" "$!"',
                 "isc-detached", str(root/f"{variant}-worker.log")]
        submitted = capture_command(shell, root/f"{variant}-call.json")
        worker_path = root/f"{variant}-worker.json"
        deadline = time.monotonic()+15
        while not worker_path.is_file() and time.monotonic()<deadline:
            time.sleep(.1)
        worker = json.loads(worker_path.read_bytes())
        call = dict(dispatch_ns=submitted["before"]["boottime_ns"],
                    return_ns=submitted["after"]["boottime_ns"])
        results.append(dict(variant=variant, call=submitted, worker=worker,
                            **verify_detached_times(call, worker)))
    return results


def controller(root: Path) -> None:
    if (root.parent != Path("/nfshome/user_srishti") or root.name not in CONTROL_IDS
            or os.uname().nodename!="white-lion-login" or os.getuid()==0):
        raise ValueError("unexpected fixed-controller host, user or destination")
    root.mkdir(mode=0o700, exist_ok=False)
    os.chdir(root)
    source = root/"control.py"
    source.write_text(sys.stdin.read(), encoding="utf-8")
    (root/"parent.sbatch").write_text(
        "#!/bin/bash\nset -euo pipefail\nexec " + shlex.join([
            "/usr/bin/srun", "--nodes=1", "--ntasks=1", f"--nodelist={CONTROL_NODE}",
            PYTHON, str(source), "child-submit", str(root),
        ]) + "\n", encoding="utf-8")
    (root/"child.sbatch").write_text(
        "#!/bin/bash\nset -euo pipefail\nexec /usr/bin/srun --nodes=1 --ntasks=1 /usr/bin/true\n",
        encoding="utf-8")
    a1 = {}
    a2 = {}
    try:
        submitted = capture_command(parent_submission(), root/"parent-submit.json")
        parent = parse_job_id(submitted["stdout"])
        a1["parent_job"] = parent
        a1["parent_state"] = await_terminal(parent, root)
        child_submit = json.loads((root/"child-submit.json").read_bytes())
        child = parse_job_id(child_submit["stdout"])
        a1["child_job"] = child
        a1["child_state"] = await_terminal(child, root)
        a1["child_submit"] = child_submit
        a1["child_scheduler"] = json.loads((root/"child-scheduler.json").read_bytes())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        a1["error"] = str(error)
    if root.name.endswith("a001"):
        try:
            a2["copies"] = detached_controls(root, source)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            a2["error"] = str(error)
    result = dict(run_id=root.name, a1_injob=a1, a2_lineage=a2)
    write_receipt(root/"controller-result.json", result)
    print(json.dumps(result,sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("controller", "child-submit", "copy"))
    cli.add_argument("root", type=Path)
    cli.add_argument("variant", nargs="?", choices=("nohup", "setsid"))
    args = cli.parse_args()
    if args.action == "controller":
        controller(args.root)
    elif args.action == "child-submit":
        run_child_submit(args.root)
    elif args.variant:
        run_detached_copy(args.root,args.variant)
    else:
        cli.error("copy requires a launch variant")
