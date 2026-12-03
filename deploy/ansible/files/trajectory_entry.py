"""Unprivileged, fresh fixed trajectory assignment in the bound login cgroup."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import time
from types import SimpleNamespace


def main():
    data=sys.stdin.buffer.read()
    run,name,expected=sys.argv[1:]
    plan=json.loads(data)
    if (hashlib.sha256(data).hexdigest()!=expected or plan.get("workflow")!="lammps-lj-pair-histogram/v1"
            or plan.get("schema")!="ambit.trajectory-fixed/v1"):
        raise ValueError("wrong trajectory plan digest or workflow")
    if name=="preview":
        from src.ambit.trajectory_controls import validate_plan, trajectory_terminal, task_prompt
        from src.ambit.trajectory_site import initialize
        from tempfile import TemporaryDirectory
        validate_plan(plan,hashlib.sha256(Path(sys.modules[validate_plan.__module__].__file__).with_name("trajectory_science.py").read_bytes()).hexdigest())
        for assignment in plan["assignments"]:
            with TemporaryDirectory() as temp:
                root=Path(temp)/"preview"
                initialize(root,plan["files"]["public/system.data"])
                terminal=trajectory_terminal(root,assignment["profile"],plan["initial_sha256"],None,time.monotonic()+60)
                if terminal.inventory!=assignment["inventory"] or task_prompt(terminal.profile,terminal.inventory)!=assignment["prompt"]:
                    raise ValueError("changed public trajectory inventory or prompt")
        print("five trajectory inventories and worker/checker pins verified")
        return 0
    if (os.geteuid()==0 or os.uname().nodename!="white-lion-login" or run!=plan["run_id"]
            or not re.fullmatch(r"ambit-worker-profiles-traj-t[0-9]{3}",run)):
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
    from src.ambit.trajectory_site import make_site_terminal
    from src.ambit.common_agent_terminal import save_record
    from src.ambit.noaa_oisst_workflow import process_witness
    from src.ambit.trajectory_controls import validate_plan,run_installed
    from src.ambit.hermes_terminal_revision import submission_status
    driver=SimpleNamespace(**runpy.run_path(str(package/"driver.py")))
    validate_plan(plan,hashlib.sha256((package/"src/ambit/trajectory_science.py").read_bytes()).hexdigest())
    terminal=make_site_terminal(case,assigned["profile"],package/"contract",plan,driver,deadline)
    save_record(case/"setup.json",dict(assignment=assigned["id"],profile=assigned["profile"],scope=scope,
                workflow=plan["workflow"],plan_sha256=expected,route=assigned.get("route"),actor="harness",
                initial_input_sha256=plan["initial_sha256"],initial_outputs=[]))
    save_record(terminal.evidence/"trial-begin.json",process_witness())
    try:
        result=run_installed(terminal,assigned,package/"plugin",plan["interface"],plan["config"],live=live,
                             system_context=plan.get("system_context"))
    finally:
        save_record(terminal.evidence/"trial-end.json",process_witness())
    save_record(case/"dispatch-report.json",result)
    jobs=[submission_status(p.parent) for p in terminal.evidence.glob("call-*/submit-intent.json")]
    summary=dict(run=run,kind=name,assignment=assigned["id"],cases=jobs,workflow=plan["workflow"],plan_sha256=expected,
                 dispatch_passed=result["dispatch_passed"])
    save_record(case/"ordinary-summary.json", summary)
    print(json.dumps(summary))
    return 0 if result["dispatch_passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
