"""Reconcile an off-paper live agent run without imposing a reference route."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from .common_agent_terminal import save_record
from .hermes_science_replay import _ordinary, trial_cost
from .hermes_revision_replay import object_record, ordered_calls
from .common_noaa_submission import terminal_state
from .noaa_campaign_result import proposal_audit
from .noaa_campaign_publication import pin


def report(root: Path) -> dict:
    plan = json.loads((root / "plan.json").read_bytes())
    if plan["purpose"] != "agent-qualification" or plan["run_id"] != root.name:
        raise ValueError("expected an explicitly marked off-paper agent qualification")
    summary, members = _ordinary(root, "agent", allow_incomplete=True)
    cost = trial_cost(members)
    provider = {name: json.loads(raw).get("assistant_message", {}).get("tool_calls", [])
                for name, raw in members.items() if name.startswith("journal/provider-") and name.endswith("/response.json")}
    calls = ordered_calls(members)
    audit = proposal_audit(provider, calls)
    schema = plan["schema"]
    if not cost["confirmed_job_ids"] and not (
        schema == "ambit.seeded-heat-fixed/v1" and all((root/f"final-state-{host}.json").is_file()
                                                       for host in plan["hosts"])
    ):
        science = dict(passed=False, cases=[], scientific_outcome=(
            "unknown" if summary.get("incomplete") or cost["unresolved_submissions"] else "no_submission"))
    elif schema == "ambit.seeded-heat-fixed/v1":
        from .seeded_heat_replay import recount
        science = recount(root, live=True)
    elif schema == "ambit.trajectory-fixed/v1":
        from .trajectory_replay import recount
        science = recount(root, live=True)
    elif schema == "ambit.ensemble-fixed/v1":
        from .ensemble_replay import replay
        science = replay(root, live=True)
    else:
        raise ValueError("unsupported workload")
    foreground=plan.get("foreground_contract")
    system_context=plan.get("system_context")
    if foreground:
        tools = members["journal/effective-tools.json"]
        if sha256(tools).hexdigest()!=foreground["tools_sha256"]:
            raise ValueError("effective terminal schema differs from the qualification")
        expected = json.loads(tools)
        requests = [name for name in members if name.startswith("journal/provider-") and name.endswith("/request.json")]
        if any(json.loads(members[name]).get("tools")!=expected for name in requests):
            raise ValueError("provider request differs from the bound foreground schema")
        foreground = dict(foreground, provider_request_sources={name:sha256(members[name]).hexdigest() for name in requests})
    if system_context:
        from .workflow_agent import SCOPED_SYSTEM_PROMPT, verify_system_context
        entry = object_record(members, "journal/system-context.json")
        if entry != dict(system_context, text=SCOPED_SYSTEM_PROMPT) or not foreground:
            raise ValueError("missing or changed workflow system context receipt")
        for name in requests:
            verify_system_context(system_context, json.loads(members[name])["messages"])
        system_context = dict(system_context, verified_requests=len(requests))
    jobs = {}
    launches = {}
    for call in calls:
        job = call.get("job_id")
        if job:
            accounting = object_record(members, call["source"]+"slurm/accounting.json")
            jobs[job] = terminal_state(job, accounting) if {"stdout","rc"}<=accounting.keys() else None
            if plan.get("execution_contract"):
                status = object_record(members, call["source"]+"slurm/policy-status.json")
                launches[job] = status.get("site_launch", "unknown")
    completed = not summary.get("incomplete")
    science_rows = [case for case in science["cases"] if schema!="ambit.seeded-heat-fixed/v1" or case.get("grid")==129]
    checked = [(case.get("science") or {}).get("passed") for case in science_rows]
    scientific = ("pass" if True in checked else "no_submission" if not cost["confirmed_job_ids"] and completed
                  and cost["unresolved_submissions"]==0 else "fail" if checked and all(v is False for v in checked)
                  else "unknown")
    provider_result = object_record(members,"journal/hermes-outcome.json")
    provider_error = provider_result.get("error")
    provider_state = "failed" if provider_error else "returned" if provider_result else "unknown"
    return dict(schema="ambit.workflow-agent-qualification-result/v1", run=root.name,
                plan_sha256=pin(root / "plan.json"), archive_sha256=pin(root / "agent-records.tar.gz"),
                cost=cost, calls=calls, proposal_audit=audit, ordinary_complete=not summary.get("incomplete"),
                outcome=science, foreground_contract=foreground,
                **({"system_context": system_context} if system_context else {}),
                **({"execution_contract": plan["execution_contract"], "calibration": plan["calibration"],
                    "site_launches": launches, "policy_probe": "not_applicable"} if plan.get("execution_contract") else {}),
                verdicts=dict(science=scientific, jobs=jobs,
                              assigned_state="uncertain" if cost["unresolved_submissions"] else "closed" if completed else "open",
                              dispatch=summary.get("dispatch_passed"), provider={"state":provider_state,"error":provider_error}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    save_record(args.output, report(args.root))
