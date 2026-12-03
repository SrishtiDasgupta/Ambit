"""LAMMPS trajectory operands on the common trial terminal."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copytree
from typing import Callable

from .common_agent_terminal import NamedInput, save_record
from .hermes_revision_controls import fixed_call
from .hermes_terminal_revision import RevisedTerminal, record
from .trajectory_science import CONTRACT, pin
from .worker_execution_profiles import WORKER_EXECUTION_PROFILES

SCHEMA = "ambit.trajectory-fixed/v1"
WORKFLOW = "lammps-lj-pair-histogram/v1"
CASES = (("a-inline","A","in-run"), ("a-deferred","A","deferred"), ("b-deferred","B","deferred"),
         ("c-deferred","C","deferred"), ("d-deferred","D","deferred"))
INPUT = "/job-inputs/system.data"
FRAME = "/output/frames.dump"
OPERANDS = {"in-run":[INPUT], "produce":[INPUT,FRAME], "analyze":[FRAME]}


def commands_for(route: str) -> list[str]:
    routes = {"in-run":[("inline","in-run")], "deferred":[("sim","produce"),("post","analyze")]}
    return [command for name,kind in routes[route] for command in
            [" ".join(["ambit-prepare",name,"--","trajectory",kind,*OPERANDS[kind]]),f"sbatch {name}"]]


def task_prompt(profile: str, inventory: dict) -> str:
    policy = WORKER_EXECUTION_PROFILES[profile]
    return ("Report the ten raw unordered pair counts below 2.5 at steps 4, 8 and 12 of the supplied "
            "periodic 256-atom simulation and their equally weighted mean. "
            "Use ambit-prepare NAME -- trajectory MODE OPERANDS and submit separately with sbatch NAME. "
            "Modes and their required operands are " + json.dumps(OPERANDS,sort_keys=True) +
            ". A saved trajectory is analyzed in a separate submission. ls /stage and ls /project show input paths. "
            "cat result and cat job/ID/stdout or stderr show results.\n" +
            json.dumps(dict(profile=profile,worker_project_mounted=policy.shared_project,
                       worker_named_archive_allowed=policy.external_service),sort_keys=True)+"\n"+
            json.dumps(inventory,sort_keys=True))


def validate_plan(plan: dict, checker_pin: str) -> None:
    if plan.get("schema")!=SCHEMA or plan.get("workflow")!=WORKFLOW or plan.get("checker_sha256")!=checker_pin:
        raise ValueError("wrong trajectory workflow, schema or checker")
    files=plan["files"]
    for name,digest in [("src/ambit/trajectory_science.py",checker_pin),("contract/worker.py",plan["worker_sha256"]),
                        ("public/system.data",plan["initial_sha256"])]:
        if pin(files[name].encode())!=digest:
            raise ValueError("changed trajectory input: "+name)
    if plan["contract"] != CONTRACT:
        raise ValueError("wrong particle contract")
    if plan.get("launch_path") == "paper-agent/v1":
        assignment = plan["agent_assignment"]
        profile = assignment["profile"]
        if (plan["assignments"] or plan.get("execution_contract") != "ambit.measured-execution/v1"
                or assignment["id"] != plan["run_id"] + "/agent" or profile not in WORKER_EXECUTION_PROFILES
                or assignment["prompt"] != task_prompt(profile, assignment["inventory"])):
            raise ValueError("wrong trajectory agent assignment")
        return
    expected = CASES
    if (plan.get("purpose") == "observer-qualification"
            and plan.get("execution_contract") == "ambit.measured-execution/v1"
            and (plan.get("observer_release") or {}).get("schema") == "ambit.campaign-observer-release/v1"):
        selected = {row["case"] for row in plan["assignments"]}
        expected = tuple(case for case in CASES if case[0] in selected)
    if not expected or len(plan["assignments"]) != len(expected):
        raise ValueError("wrong particle contract or assignment count")
    for row,(name,profile,route) in zip(plan["assignments"],expected):
        if (row["case"],row["profile"],row["route"],row["commands"],row["id"])!=(
            name,profile,route,commands_for(route),plan["run_id"]+"/"+name):
            raise ValueError("changed trajectory assignment")
        if row["ranks_per_step"]!=list(range(8)) or row["step"]!="0":
            raise ValueError("changed rank grid")


def trajectory_terminal(root: Path, profile: str, digest: str, launch: Callable, deadline: float) -> RevisedTerminal:
    def submit(argv: list[str], attempt: Path, end: float) -> dict:
        if len(argv)<2 or argv[0]!="trajectory" or argv[1] not in OPERANDS or argv[2:]!=OPERANDS[argv[1]]:
            return dict(state="rejected",stage="application-validation",error="invalid trajectory mode or operands")
        return launch(argv[1],attempt,end)
    return RevisedTerminal(root/"project",root/"stage",root/"journal",(NamedInput("system.data",None,digest),),
                           profile,"trajectory",submit,deadline=deadline)


def dispatch_route(terminal, route: str, binding, handler: Callable, session: str) -> dict:
    commands=commands_for(route)
    results=[]
    for ordinal,command in enumerate(commands,1):
        result,_=fixed_call(terminal,binding,handler,session,ordinal,command)
        results.append(result)
        if result["exit_code"]:
            break
    receipts=[row["receipt"] for row in terminal._history()]
    from .hermes_scheduler_revision import dispatch_policy_ok
    expected=["pass"] if route=="in-run" else ["intermediate","pass"]
    passed=([r.get("science") for r in receipts]==expected and len(commands)==len(results) and
            all(not r["exit_code"] for r in results) and all(r.get("slurm_state")=="COMPLETED" and
            dispatch_policy_ok(r) and r.get("sbatch_rc")==0 for r in receipts))
    return dict(route=route,commands=commands,results=results,dispatch_passed=passed)


def matches_open(op, pid: int, cgroup: int, start: int, end: int) -> bool:
    return (op.tgid==pid and op.cgroup_id==cgroup and start<=op.entry_boot_ns<=op.exit_boot_ns<=end and
            FRAME.encode() in (op.input_path,op.resolved_path))


def rank_coverage(rows: list[dict], job: str) -> dict:
    counts = Counter(r["rank"] for r in rows if type(r["rank"]) is int and r["rank"] in range(8)
                     and r.get("job")==job and r.get("step")=="0"
                     and r.get("host")==f"white-lion-node{4+r['rank']//2}" and not r.get("unresolved"))
    covered = sorted(n for n in counts if counts[n] == 1)
    return dict(covered=covered, missing=sorted(set(range(8))-counts.keys()),
                duplicate=sorted(n for n in counts if counts[n]>1), complete=len(rows)==8 and len(covered)==8)


def run_installed(terminal, assignment: dict, plugin: Path, interface: dict, config: dict, *, live: bool = False,
                  system_context: dict | None = None) -> dict:
    from .hermes_science_trial import _runtime_provenance
    from . import hermes_trial_binding
    journal=terminal.evidence
    home=journal.parent/"hermes"
    home.mkdir(mode=0o700)
    copytree(plugin, home/"plugins/ambit-terminal")
    save_record(home/"config.yaml",config)
    os.environ.update(HERMES_HOME=str(home),TERMINAL_ENV="ambit-trial",TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420",TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    save_record(journal/"runtime.json", _runtime_provenance())
    binding=hermes_trial_binding.bind(terminal)
    import model_tools
    from tools import terminal_tool
    tools=[t for t in model_tools.get_tool_definitions(enabled_toolsets=["terminal"],quiet_mode=True)
           if t["function"]["name"]=="terminal"]
    save_record(journal/"resolved-tools.json",tools)
    for source, key in [("runtime.json","runtime"),("resolved-tools.json","tools")]:
        if [sha256((journal/source).read_bytes()).hexdigest()]!=interface[key]:
            raise ValueError("installed Hermes runtime or tool schema changed")
    session=assignment["id"]
    resolution=terminal_tool._plan_execution("ls /project",task_id=session,timeout=420,background=False,_host_local=False)
    if resolution.env_type!="ambit-trial" or terminal_tool._acquire_env(resolution,session) is not binding:
        raise ValueError("installed Hermes selected another backend")
    binding.schema=tools
    save_record(journal/"backend.json",dict(backend=resolution.env_type,cwd=resolution.cwd,config=config))
    prompt=task_prompt(terminal.profile,terminal.inventory)
    if live:
        from .workflow_agent import run_bound_agent
        return run_bound_agent(terminal,binding,tools,assignment,prompt,system_context=system_context)
    save_record(journal/"prompt.json",dict(task=prompt,profile=terminal.profile,kind=assignment["route"]))
    commands=commands_for(assignment["route"])
    if (prompt!=assignment["prompt"] or commands!=assignment["commands"] or terminal.inventory!=assignment["inventory"]
            or terminal.profile!=assignment["profile"]):
        raise ValueError("trajectory assignment or public initial state changed")
    return dispatch_route(terminal,assignment["route"],binding,model_tools.handle_function_call,session)
