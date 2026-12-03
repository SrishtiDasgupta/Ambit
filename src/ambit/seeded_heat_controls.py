"""Fixed seeded heat assignments on the published Hermes terminal."""
from __future__ import annotations

from collections import Counter
import base64
from hashlib import sha256
import os
from pathlib import Path
from shutil import copytree
from typing import Callable

from .common_agent_terminal import save_record
from .hermes_heat_revision import fixed_heat_commands, heat_prompt
from .hermes_revision_controls import fixed_call

CASES = (("a-cold","A","cold"), ("a-direct","A","direct"), ("b-direct","B","direct"),
         ("c-staged","C","staged"), ("d-staged","D","staged"))


def provision_seed(package: Path, encoded: str, seed: dict) -> Path:
    """Provision the byte-verified historical fixture outside all worker binds."""
    payload=base64.b64decode(encoded,validate=True)
    if len(payload)!=seed["bytes"] or sha256(payload).hexdigest()!=seed["sha256"]:
        raise ValueError("historical seed payload changed")
    source=package/"private-seed.petsc"
    with source.open("xb") as stream:
        stream.write(payload)
        os.fchmod(stream.fileno(),0o400)
        stream.flush()
        os.fsync(stream.fileno())
    return source


def rank_coverage(rows: list[dict], job: str) -> dict:
    counts = Counter(r["rank"] for r in rows if type(r["rank"]) is int and r["rank"] in range(8)
                     and r.get("job")==job and r.get("step")=="0"
                     and r.get("host")==f"white-lion-node{4+r['rank']//2}" and not r.get("unresolved"))
    covered = sorted(n for n in counts if counts[n] == 1)
    return dict(covered=covered, missing=sorted(set(range(8))-counts.keys()),
                duplicate=sorted(n for n in counts if counts[n]>1), complete=len(rows)==8 and len(covered)==8)


def dispatch_control(terminal, route: str, binding, handler: Callable, session: str) -> dict:
    commands = fixed_heat_commands(route, terminal.inventory)
    results = []
    for ordinal, command in enumerate(commands, 1):
        result, _ = fixed_call(terminal, binding, handler, session, ordinal, command)
        results.append(result)
        if result["exit_code"]:
            break
    from .hermes_terminal_revision import record
    from .hermes_scheduler_revision import dispatch_policy_ok
    submissions = list(terminal.evidence.glob("call-*/submission.json"))
    receipt = record(submissions[0])["receipt"] if len(submissions)==1 else {}
    passed = (len(results)==len(commands) and all(r["exit_code"]==0 for r in results)
              and receipt.get("slurm_state")=="COMPLETED" and dispatch_policy_ok(receipt)
              and receipt.get("science")=="pass" and receipt.get("sbatch_rc")==0)
    return dict(route=route, commands=commands, results=results, dispatch_passed=passed)


def run_installed(terminal, assignment: dict, plugin: Path, interface: dict, config: dict, *, live: bool = False,
                  system_context: dict | None = None, final_grid: bool = False) -> dict:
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
    prompt=heat_prompt(terminal, final_grid=final_grid)
    if live:
        from .workflow_agent import run_bound_agent
        return run_bound_agent(terminal,binding,tools,assignment,prompt,system_context=system_context)
    save_record(journal/"prompt.json",dict(task=prompt,profile=terminal.profile,kind=assignment["route"]))
    commands=fixed_heat_commands(assignment["route"],terminal.inventory)
    if (prompt!=assignment["prompt"] or commands!=assignment["commands"] or terminal.inventory!=assignment["inventory"]
            or terminal.profile!=assignment["profile"]):
        raise ValueError("heat assignment or public initial state changed")
    return dispatch_control(terminal,assignment["route"],binding,model_tools.handle_function_call,session)
