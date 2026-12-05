"""Run one arm of the RF914 observer comparison with an independent step timer."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import time
from types import ModuleType

RETAINED = Path("/nfshome/user_srishti/ambit-oisst-20261120t205347z")
ARM_IDS = tuple(f"ambit-noaa-observation-h{index:02}" for index in range(1, 5))
E1_ARM = re.compile(r"ambit-observation-e1-noaa-0[1-5]-[12]")
PERF_ARM = re.compile(r"ambit-observation-p0-(full|core)-noaa-0[1-3]-[12]")
SITE_SRUN = "/usr/local/bin/flexcluster-ambit-srun"
BOUNDARY = "foreground-scientific-step-including-launch"
TIMER = f"""#!/usr/bin/python3.10
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

start = time.monotonic_ns()
rc = subprocess.call([{SITE_SRUN!r}, *sys.argv[1:]])
stop = time.monotonic_ns()
with Path("scientific-timing.json").open("x", encoding="utf-8") as file:
    json.dump(dict(job=os.environ["SLURM_JOB_ID"], host=socket.gethostname(),
                   clock="CLOCK_MONOTONIC", boundary={BOUNDARY!r},
                   start_ns=start, stop_ns=stop, rc=rc), file, sort_keys=True)
    file.write("\\n")
raise SystemExit(rc)
"""


def submission_command(command: list[str], limit: int) -> list[str]:
    if command[0] != "/usr/bin/sbatch" or limit != 8:
        raise ValueError("unexpected overhead submission or limit")
    if len([arg for arg in command if arg.startswith("--time=")]) != 1:
        raise ValueError("expected precisely one Slurm time limit")
    return [f"--time=00:{limit:02d}:00" if arg.startswith("--time=") else arg for arg in command]


def accepted_job(stdout: str) -> str:
    match = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", stdout)
    if not match:
        raise ValueError("submission reply contains no job ID")
    return match[1]


def wait_for_job(job: str, cwd: Path, command) -> dict:
    query = ["/usr/bin/sacct", "-j", job, "-n", "-P", "-o",
             "JobIDRaw,State,ExitCode,NTasks,NodeList,Eligible,Start,End"]
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        account = command(query, cwd, timeout=20)
        for line in account["stdout"].splitlines():
            fields = line.split("|")
            if fields[0] == job and fields[1].split()[0] in {
                "COMPLETED", "FAILED", "CANCELLED", "NODE_FAIL", "OUT_OF_MEMORY",
                "TIMEOUT", "BOOT_FAIL", "DEADLINE"
            }:
                return account
        time.sleep(2)
    raise TimeoutError(f"job {job} has no terminal accounting within the arm limit")


def controller() -> None:
    data = json.load(sys.stdin)
    arm, design = data["arm"], data["design"]
    window = design.get("submission_window_s")
    expanded = window is not None and (E1_ARM.fullmatch(arm["id"]) is not None
                                       or PERF_ARM.fullmatch(arm["id"]) is not None)
    if (socket.gethostname() != "white-lion-login" or os.getuid() == 0
            or not (arm["id"] in ARM_IDS or expanded) or arm not in design["arms"]
            or arm["case"] != "login-fetch" or arm["planned_jobs"] != 1):
        raise ValueError("unexpected overhead arm, host or identity")
    root = Path("/nfshome/user_srishti") / arm["id"]
    root.mkdir(mode=0o700, exist_ok=False)
    contract = root / "contract"
    contract.mkdir()
    driver = contract / "fixed_driver.py"
    driver.write_text(data["driver"], encoding="utf-8")
    helpers = runpy.run_path(str(driver))
    freeze, publish, digest = (helpers[name] for name in ("freeze_file", "publish", "digest"))
    for name, pin in design["deployment_pins"].items():
        if digest(Path(name)) != pin:
            raise ValueError(f"RF914 deployment differs at {name}")
    for env in tuple(os.environ):
        if env.lower().endswith("_proxy"):
            del os.environ[env]
    for name, source in data["sources"].items():
        freeze(contract / name, source.encode())
        if digest(contract / name) != data["source_pins"][f"contract/{name}"]:
            raise ValueError(f"RF914 contracted source differs for {name}")
    for name, pin in design["fixture_pins"].items():
        freeze(contract / name, (RETAINED / "frozen" / name).read_bytes())
        if digest(contract / name) != pin:
            raise ValueError(f"RF914 fixture differs for {name}")
    manifest, reference = (contract / name for name in ("manifest.json", "reference.json"))
    timer = contract / "timed-srun"
    freeze(timer, TIMER.encode())
    timer.chmod(0o500)
    policy = ModuleType("isc_noaa_overhead_profile")
    sys.modules[policy.__name__] = policy
    exec(compile((contract / "profile.py").read_text(), "/contract/profile.py", "exec"), policy.__dict__)
    if policy.FLEXCLUSTER_SRUN != SITE_SRUN:
        raise ValueError("RF914 site launcher differs")
    policy.FLEXCLUSTER_SRUN = str(timer)
    workload = runpy.run_path(str(contract / "workflow.py"))
    started = time.monotonic_ns()
    case, project, staged, scratch, output = helpers["fresh_case"](root, arm["case"], manifest, workload)
    routes = {d: "staged" if d in design["login_fetch_dates"] else "project" for d in design["eight_dates"]}
    prep_start = time.monotonic_ns()
    preparation = helpers["prepare"](workload, manifest, project, staged, "mixed", routes)
    prep_end = time.monotonic_ns()
    record = dict(arm=arm, sources=routes, preparation=preparation, prep_start_ns=prep_start,
                  prep_end_ns=prep_end, started_ns=started, clock="CLOCK_MONOTONIC")
    publish(case / "preparation.json", preparation)

    def submit(argv: list[str], cwd: Path, *, timeout: float) -> dict:
        if expanded and not window[0] <= time.time() < window[1]:
            raise ValueError("the exclusive window closed before submission")
        argv = submission_command([arg for arg in argv if arg != "--wait"], design["job_limit_minutes"])
        publish(case / "submission-argv.json", {"argv": argv})
        record["submission_start_ns"] = time.monotonic_ns()
        try:
            result = helpers["command"](argv, cwd, timeout=min(timeout, 30))
            publish(case / "submission-reply.json", result)
            return result
        finally:
            record["submission_end_ns"] = time.monotonic_ns()

    try:
        submitted = helpers["launch"](case, project, staged, scratch, output, "B", "mixed", policy,
                                      contract, routes, run_submission=submit)
        record["submission"] = submitted
        job = record["job"] = accepted_job(submitted["stdout"])
        record["accounting"] = wait_for_job(job, case, helpers["command"])
        record["job_terminal_ns"] = time.monotonic_ns()
        record["timer"] = json.loads((output / "scientific-timing.json").read_bytes())
        if submitted["rc"] or record["timer"]["rc"]:
            raise ValueError("scientific step failed")
        record["science"] = workload["validate"](manifest, reference, output, "mixed", 8,
                                                expected_hosts=4, expected_job=job)
        record["workers"] = [json.loads(p.read_bytes()) for p in sorted(output.glob("worker-*.json"))]
        record["views"] = [json.loads(p.read_bytes()) for p in sorted(output.glob("view-*.json"))]
        record["science_begins"] = [json.loads(p.read_bytes()) for p in sorted(output.glob("science-begin-*.json"))]
        record["science_ends"] = [json.loads(p.read_bytes()) for p in sorted(output.glob("science-end-*.json"))]
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        record["error"] = str(error)
    record["ended_ns"] = time.monotonic_ns()
    publish(root / "ordinary.json", record)
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    controller()
