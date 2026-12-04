"""Fixed S1 input preparation, worker launch and independent NOAA validation."""
from __future__ import annotations

from datetime import date
import json
import os
from pathlib import Path
import re
import runpy
import socket
import sys
import time
from types import ModuleType

RUN_ID = "ambit-worker-profiles-isc-s1"
MISSING = {"2023-05-03","2023-05-07"}
RETAINED = Path("/nfshome/user_srishti/ambit-oisst-20261120t205347z")
CASES = ("qualification", *(f"s1-{i:02}" for i in range(1,6)))


def source_plans(dates: list[date]) -> tuple[dict[str,str],dict[str,str]]:
    declared = {day.isoformat():"staged" for day in dates}
    if set(declared) != {f"2023-05-{day:02}" for day in range(1,9)}:
        raise ValueError("S1 requires the eight frozen May dates")
    preparation = {day:"archive" if day in MISSING else "staged" for day in declared}
    return declared, preparation


def run_worker(arguments: list[str]) -> None:
    sys.path[:0] = ["/contract", "/dependencies"]
    import workflow
    from worker_policy import check_worker_view, publish

    profile, route, project_host, project_relative = arguments
    if profile != "D" or route != "mixed":
        raise ValueError("S1 requires the fixed archive-allowed profile with explicit operands")
    rank, count = (int(os.environ[k]) for k in ("SLURM_PROCID","SLURM_NTASKS"))
    manifest, work = Path("/contract/manifest.json"), Path("/work")
    sources = json.loads(Path("/input-plan.json").read_bytes())
    days = [day for day, _ in workflow.read_manifest(manifest)]
    declared, _ = source_plans(days)
    if sources != declared or count != 8:
        raise ValueError("S1 site input plan differs from the frozen routes")
    check_worker_view(profile,project_host,project_relative,work,rank,None)
    identity = dict(profile=profile,rank=rank,host=socket.gethostname(),
                    job_id=os.environ["SLURM_JOB_ID"],step_id=os.environ["SLURM_STEP_ID"])
    requested = {day.isoformat():sources[day.isoformat()] for day in days[rank::count]}
    publish(work/f"science-begin-{rank}.json",dict(**identity,input_sources=requested,
                                                 process_begin=workflow.process_witness()))
    try:
        workflow.worker(manifest,work,route,rank,count,staged=Path("/job-inputs"),sources=sources,
                        measure_inputs=True,fallback_missing_staged=True)
    finally:
        publish(work/f"science-end-{rank}.json",dict(**identity,process_end=workflow.process_witness()))


def controller() -> None:
    if os.uname().nodename != "white-lion-login" or os.getuid() == 0:
        raise ValueError("unexpected control host or user")
    data = json.load(sys.stdin)
    root = Path("/nfshome/user_srishti") / RUN_ID
    root.mkdir(mode=0o700,exist_ok=False)
    contract = root/"contract"
    contract.mkdir()
    with (contract/"fixed_driver.py").open("x", encoding="utf-8") as file:
        file.write(data["fixed_driver"])
    site_driver = runpy.run_path(str(contract/"fixed_driver.py"))
    freeze_file, publish, digest = (site_driver[n] for n in ("freeze_file","publish","digest"))
    for name,pin in data["deployment_pins"].items():
        if digest(Path(name))!=pin:
            raise ValueError(f"deployment differs for {name}")
    for env in tuple(os.environ):
        if env.lower().endswith("_proxy"):
            del os.environ[env]
    for name,code in data["sources"].items():
        freeze_file(contract/name,code.encode())
    manifest, reference = (contract/name for name in ("manifest.json","reference.json"))
    for path in (manifest,reference):
        freeze_file(path,(RETAINED/"frozen"/path.name).read_bytes())
        if digest(path)!=data["fixture_pins"][path.name]:
            raise ValueError(f"NOAA fixture differs for {path.name}")
    workload = runpy.run_path(str(contract/"workflow.py"))
    policy = ModuleType("isc_s1_profile")
    sys.modules[policy.__name__] = policy
    exec(compile((contract/"profile.py").read_text(),str(contract/"profile.py"),"exec"),policy.__dict__)
    declared, prepare_plan = source_plans([day for day,_ in workload["read_manifest"](manifest)])
    publish(root/"fixed-plan.json",dict(cases=CASES,declared=declared,deliberately_unstaged=sorted(MISSING),
        contract_sha256={f.name:digest(f) for f in sorted(contract.iterdir())}))
    results = []
    for name in CASES:
        case, project, staged, scratch, output = site_driver["fresh_case"](root,name,manifest,workload)
        row = dict(run_id=f"{RUN_ID}/{name}",case=name,declared=declared,unstaged=sorted(MISSING))
        try:
            prep = site_driver["prepare"](workload,manifest,project,staged,"mixed",prepare_plan)
            if set(declared)-{item["date"] for item in prep["inputs"]} != MISSING:
                raise ValueError("six-copy preparation contract violated")
            publish(case/"preparation.json",prep)
            row["preparation"] = prep
            start = workload["process_witness"]()
            submitted = site_driver["launch"](case,project,staged,scratch,output,"D","mixed",policy,contract,declared)
            row.update(submission=submitted,dispatch=start,result_return=workload["process_witness"]())
            publish(case/"submission.json",submitted)
            match = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*",submitted["stdout"])
            if not match:
                raise ValueError("submit reply does not establish a job ID; no repeat authorized")
            job = row["job_id"] = match[1]
            row["accounting"] = site_driver["command"]([
                "/usr/bin/sacct","-j",job,"-n","-P","-o","JobIDRaw,State,ExitCode,NTasks,NodeList"
            ],case,timeout=20)
            row["diagnostics"] = {p.name:p.read_text(errors="replace")[-8192:] for p in output.glob("slurm.*")}
            if submitted["rc"]:
                raise ValueError("Slurm reported execution failure")
            row["scientific_verdict"] = workload["validate"](manifest,reference,output,"mixed",8,
                                                              expected_hosts=4,expected_job=job)
        except (OSError,ValueError) as error:
            row["error"] = str(error)
        publish(case/"result.json",row)
        results.append(row)
        if "job_id" not in row or name == "qualification" and "error" in row:
            break
    report = dict(cases=results,qualification_passed=results[0].get("scientific_verdict",{}).get("scientific_result")=="pass")
    publish(root/"controller-result.json",report)
    print(json.dumps(report,sort_keys=True))


if __name__ == "__main__":
    if sys.argv[1:] == ["controller"]:
        controller()
    else:
        run_worker(sys.argv[1:])
