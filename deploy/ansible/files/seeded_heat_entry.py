"""Unprivileged, fresh fixed heat assignment in the bound login cgroup."""
import json
import os
from pathlib import Path
import re
import runpy
import sys
import time
from types import SimpleNamespace


def main():
    plan = json.load(sys.stdin)
    run, name = sys.argv[1:]
    if (os.geteuid()==0 or os.uname().nodename!="white-lion-login" or run!=plan["run_id"]
            or not re.fullmatch(r"ambit-worker-profiles-heat-sh[0-9]{3}",run)):
        raise ValueError("invalid host, user or assignment")
    scope = plan["hosts"]["white-lion-login"]["scope"]
    if Path("/proc/self/cgroup").read_text().strip()!="0::/"+Path(scope).name:
        raise ValueError("outside frozen login scope")
    live = name == "agent"
    assigned, = [plan["agent_assignment"]] if live else [a for a in plan["assignments"] if a["case"]==name]
    deadline = time.monotonic()+plan["deadline_seconds"]
    os.umask(0o077)
    parent=Path("/nfshome/user_srishti")/run
    parent.mkdir(mode=0o700,exist_ok=True)
    if parent.is_symlink() or parent.stat().st_uid!=os.geteuid() or parent.stat().st_mode&0o077:
        raise ValueError("untrusted trial parent")
    case=parent/name
    package=parent/("package-"+name)
    package.mkdir(mode=0o700)
    for filename, content in plan["files"].items():
        path=Path(filename)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("invalid frozen filename")
        target=package/path
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("x") as stream:
            stream.write(content)
            os.fchmod(stream.fileno(),0o400)
    sys.path.insert(0,str(package))
    from src.ambit.hermes_heat_revision import make_site_terminal
    from src.ambit.common_agent_terminal import save_record
    from src.ambit.noaa_oisst_workflow import process_witness
    from src.ambit.seeded_heat_controls import provision_seed, run_installed
    from src.ambit.hermes_terminal_revision import submission_status
    driver=SimpleNamespace(**runpy.run_path(str(package/"driver.py")))
    numerical=package/"solver-plan.json"
    save_record(numerical,plan["scientific"])
    fixture=provision_seed(package,plan["fixture"]["payload"],plan["scientific"]["seed"])
    terminal=make_site_terminal(case,assigned["profile"],package/"contract",numerical,driver,
        build=Path(plan["build"]),probe_url=plan["probe_url"],deadline=deadline,
        initial_seed=fixture, execution_contract=plan.get("execution_contract"))
    save_record(case/"setup.json",dict(assignment=assigned["id"],scope=scope,profile=assigned["profile"],
                route=assigned.get("route"),seed=plan["scientific"]["seed"],input_plan=plan["scientific"],
                fixture=dict(actor="harness",path=str(fixture),archive_sha256=plan["fixture"]["archive_sha256"],
                             member=plan["fixture"]["member"],bytes_written=fixture.stat().st_size)))
    save_record(terminal.evidence/"trial-begin.json",process_witness())
    try:
        result=run_installed(terminal,assigned,package/"plugin",plan["interface"],plan["config"],live=live,
                             system_context=plan.get("system_context"), final_grid=bool(plan.get("adapter_revision")))
    finally:
        save_record(terminal.evidence/"trial-end.json",process_witness())
    save_record(case/"dispatch-report.json",result)
    objects={}
    for location in ("project","stage"):
        path=case/location/"seed.petsc"
        if path.is_file():
            stat=path.stat()
            objects[location]=dict(path=str(path),device=stat.st_dev,inode=stat.st_ino,bytes=stat.st_size)
    jobs=[submission_status(p.parent) for p in terminal.evidence.glob("call-*/submit-intent.json")]
    summary=dict(run=run,kind=name,assignment=assigned["id"],cases=jobs,objects=objects,
                 dispatch_passed=result["dispatch_passed"])
    save_record(case/"ordinary-summary.json", summary)
    print(json.dumps(summary))
    return 0 if result["dispatch_passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
