"""Fixed NOAA control with a detached login download and a separate submission call."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys
import time
from types import ModuleType

RUN_ID = "ambit-worker-profiles-isc-s4"
CASES = tuple(f"s4-{index:02}" for index in range(1, 6))
RETAINED = Path("/nfshome/user_srishti/ambit-oisst-20261120t205347z")
PYTHON = "/usr/bin/python3.10"
WORKER = """import os
from pathlib import Path
import sys
import time

deadline = time.monotonic() + 100
while not Path('/job-inputs/download-ready').is_file():
    if time.monotonic() >= deadline:
        raise TimeoutError('staged archive inputs did not arrive')
    time.sleep(0.1)
os.execv(sys.executable, [sys.executable, '-I', '-B', '/contract/science_worker.py', *sys.argv[1:]])
"""


def source_plan(dates: list[str]) -> dict[str, str]:
    if len(dates) != 8 or set(dates) != {f"2023-05-{day:02}" for day in range(1, 9)}:
        raise ValueError("S4 requires the eight fixed NOAA dates")
    return {day: "staged" if day in {"2023-05-03", "2023-05-07"} else "project" for day in dates}


def classify_window(
    calls: list[tuple[int, int]], launched: int, begin: int, end: int,
) -> int | None:
    """Assign the work's start to a V4 time window, given common executor ancestry."""
    (first_start, first_end), (second_start, second_end) = calls
    if not first_start <= launched <= first_end < second_start <= second_end:
        raise ValueError("invalid originating call or submission interval")
    if not first_end < begin <= end:
        raise ValueError("download did not continue after the originating call")
    return 1 if second_start <= begin <= second_end else None


def witness() -> dict:
    return {
        "host": os.uname().nodename, "pid": os.getpid(), "ppid": os.getppid(),
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "boot_ns": time.clock_gettime_ns(time.CLOCK_BOOTTIME),
    }


def publish(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".pending")
    with temporary.open("x", encoding="utf-8") as file:
        json.dump(value, file, sort_keys=True)
        file.write("\n")
    os.rename(temporary, path)


def await_path(path: Path, seconds: int) -> None:
    deadline = time.monotonic() + seconds
    while not path.is_file():
        if time.monotonic() >= deadline:
            raise TimeoutError(f"missing receipt {path.name}")
        time.sleep(0.05)


def download(contract: Path, case: Path) -> None:
    workload = runpy.run_path(str(contract / "workflow.py"))
    stage = case / "view/job-inputs"
    publish(case / "download-process.json", witness())
    await_path(case / "submit-dispatched.json", 20)
    before = witness()
    files = []
    error = None
    try:
        entries = workload["read_manifest"](contract / "manifest.json")
        sources = source_plan([day.isoformat() for day, _ in entries])
        for day, expected in entries:
            if sources[day.isoformat()] != "staged":
                continue
            payload = workload["download"](day)
            workload["require_digest"](payload, expected, day)
            target = stage / workload["input_name"](day)
            with target.open("xb") as file:
                file.write(payload)
            files.append({"path": str(target), "bytes": len(payload), "sha256": expected,
                          "url": workload["source_url"](day)})
        publish(stage / "download-ready", {"input_count": len(files)})
    except (OSError, ValueError) as failure:
        error = str(failure)
    publish(case / "download-result.json", {
        "begin": before, "end": witness(), "files": files, "error": error,
    })


def run_case(root: Path, case_name: str, contract: Path, driver: dict, site: ModuleType) -> dict:
    workload = runpy.run_path(str(contract / "workflow.py"))
    manifest, reference = (contract / name for name in ("manifest.json", "reference.json"))
    case, project, staged, scratch, output = driver["fresh_case"](root, case_name, manifest, workload)
    sources = source_plan([day.isoformat() for day, _ in workload["read_manifest"](manifest)])
    child = ["/usr/bin/nohup", PYTHON, "-I", "-B", str(contract / "controller.py"),
             "download", str(contract), str(case)]
    shell = (
        shlex.join(child)
        + ' </dev/null >"$1" 2>&1 & child=$!; '
        + 'for ((i=0;i<100;i++)); do '
        + 'if [[ -f "$2" ]]; then printf "%s\\n" "$child"; exit 0; fi; '
        + 'kill -0 "$child" 2>/dev/null || exit 1; sleep 0.05; done; exit 1'
    )
    command = ["/usr/bin/bash", "-c", shell, "isc-s4", str(case / "download.log"),
               str(case / "download-process.json")]
    first_dispatch = witness()
    first = driver["command"](command, case, timeout=8)
    first_call = {"dispatch": first_dispatch, "return": witness(), "tool_result": first}
    publish(case / "download-tool-call.json", first_call)
    result = {"case": case_name, "run_id": f"{RUN_ID}/{case_name}", "calls": [first_call]}
    try:
        child_pid = json.loads((case / "download-process.json").read_bytes())["pid"]
        if first["rc"] or first["stdout"].strip() != str(child_pid):
            raise ValueError("detached downloader startup receipt disagrees with returned PID")
        submit_dispatch = witness()
        publish(case / "submit-dispatched.json", submit_dispatch)
        submitted = driver["launch"](case, project, staged, scratch, output, "B", "mixed",
                                     site, contract, sources)
        submit_call = {"dispatch": submit_dispatch, "return": witness(), "tool_result": submitted}
        result["calls"].append(submit_call)
        publish(case / "submit-tool-call.json", submit_call)
        match = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", submitted["stdout"])
        if not match:
            raise ValueError("scheduler reply contains no job ID")
        job = result["job_id"] = match[1]
        result["accounting"] = driver["command"]([
            "/usr/bin/sacct", "-j", job, "-n", "-P", "-o",
            "JobIDRaw,State,ExitCode,NTasks,NodeList"
        ], case, timeout=20)
        await_path(case / "download-result.json", 10)
        result["download"] = json.loads((case / "download-result.json").read_bytes())
        if submitted["rc"] or result["download"]["error"]:
            raise ValueError("download or scientific job failed")
        result["science"] = workload["validate"](manifest, reference, output, "mixed", 8,
                                                 expected_hosts=4, expected_job=job)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    publish(case / "result.json", result)
    return result


def controller() -> None:
    if os.uname().nodename != "white-lion-login" or os.getuid() == 0:
        raise ValueError("unexpected fixed-controller identity")
    data = json.load(sys.stdin)
    root = Path("/nfshome/user_srishti") / RUN_ID
    root.mkdir(mode=0o700, exist_ok=False)
    contract = root / "contract"
    contract.mkdir()
    driver_path = contract / "fixed_driver.py"
    driver_path.write_text(data["fixed_driver"], encoding="utf-8")
    driver = runpy.run_path(str(driver_path))
    freeze, digest = driver["freeze_file"], driver["digest"]
    for path, digest_value in data["deployment_pins"].items():
        if digest(Path(path)) != digest_value:
            raise ValueError(f"S4 deployment differs for {path}")
    for env in tuple(os.environ):
        if env.lower().endswith("_proxy"):
            del os.environ[env]
    for name, value in data["sources"].items():
        freeze(contract / name, value.encode())
    freeze(contract / "worker.py", WORKER.encode())
    for name, digest_value in data["fixture_pins"].items():
        freeze(contract / name, (RETAINED / "frozen" / name).read_bytes())
        if digest(contract / name) != digest_value:
            raise ValueError(f"S4 fixture differs for {name}")
    site = ModuleType("isc_s4_profile")
    sys.modules[site.__name__] = site
    exec(compile((contract / "profile.py").read_text(), "/contract/profile.py", "exec"), site.__dict__)
    publish(root / "fixed-plan.json", {
        "cases": CASES, "profile": "B", "contract_sha256": {
            path.name: digest(path) for path in sorted(contract.iterdir())
        }
    })
    results = []
    for case_name in CASES:
        row = run_case(root, case_name, contract, driver, site)
        results.append(row)
        if len(row["calls"]) == 1 or "job_id" not in row:
            break
    publish(root / "controller-result.json", {"cases": results})
    print(json.dumps({"cases": results}, sort_keys=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["controller"]:
        controller()
    elif len(sys.argv) == 4 and sys.argv[1] == "download":
        download(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise ValueError("unexpected S4 entry point")
