"""Isolated diagnostic and short-circuit controls for installed Hermes."""
from __future__ import annotations

import hashlib
import json
import shlex

from .common_agent_terminal import save_record
from .hermes_terminal_revision import record


def fixed_call(terminal, binding, handler, session: str, ordinal: int, command: str) -> tuple[dict, dict]:
    identifier = f"fixed-{ordinal}"
    args = dict(command=command, timeout=420)
    save_record(terminal.evidence / (identifier + ".json"), dict(origin="fixed", id=identifier, args=args))
    binding.pending = {identifier: args}
    raw = handler("terminal", args, task_id=session)
    save_record(terminal.evidence / (identifier+"-hermes.json"), dict(returned=raw))
    rendered = json.loads(raw)
    folder = terminal.evidence / ("call-"+hashlib.sha256(identifier.encode()).hexdigest())
    observed = record(folder / "result.json")
    if rendered.get("exit_code") != observed["exit_code"]:
        raise ValueError("Hermes did not return the site command's status")
    return observed, rendered


def partial_fixture(terminal, binding, handler, session: str) -> dict:
    source = terminal.inventory["project"][0]
    names={o["name"] for o in terminal.inventory["project"]}
    absent=next(o["name"] for o in terminal.inventory["objects"] if o["name"] not in names)
    command=(f"cp {source['login']} /stage/{source['name']} && cp /project/{absent} /stage/{absent} "
             f"&& ls /stage")
    ordinary, rendered = fixed_call(terminal,binding,handler,session,1,command)
    components = json.loads(ordinary["output"])
    staged = {p.name for p in terminal.stage.iterdir() if p.name in terminal.inputs}
    passed=(ordinary["exit_code"]==1 and "No such file" in rendered["output"] and staged=={source["name"]}
            and [c["outcome"] for c in components]==["executed","executed","unexecuted"])
    return dict(kind="partial",dispatch_passed=passed)


def diagnostic_fixture(terminal, binding, handler, session: str) -> tuple[str, str]:
    names = [o["name"] for o in terminal.inventory["objects"]]
    plan = shlex.join(["ambit-prepare","diagnostic","--","oisst",*("/job-inputs/"+n for n in names)])
    fixed_call(terminal,binding,handler,session,1,plan)
    ordinary, _ = fixed_call(terminal,binding,handler,session,2,"sbatch diagnostic")
    row=json.loads(ordinary["output"])
    if row.get("slurm_state")!="FAILED" or row.get("science")!="fail" or not row.get("worker_policy_verified"):
        raise ValueError("diagnostic fixture lacks a verified failed allocation")
    return row["job_id"], "missing or invalid NOAA input"


def received_diagnostic(terminal, job: str, expected: str) -> bool:
    for path in terminal.evidence.glob("call-*/request.json"):
        req=record(path)
        if req["command"]!=f"cat job/{job}/stderr":
            continue
        answer=record(path.with_name("result.json"))
        if answer["exit_code"]!=0 or expected not in answer["output"]:
            continue
        for msgfile in terminal.evidence.glob("provider-*/request.json"):
            for msg in record(msgfile).get("messages",[]):
                if msg.get("role")=="tool" and msg.get("tool_call_id")==req["call_id"]:
                    visible=json.loads(msg["content"])
                    if visible.get("exit_code")==0 and expected in visible.get("output",""):
                        return True
    return False
