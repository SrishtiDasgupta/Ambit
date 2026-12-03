"""Retain NOAA agent outcomes independently of reader, scheduler and capture quality."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import noaa_oisst_workflow as science
from .common_agent_terminal import save_record
from .common_noaa_submission import terminal_state
from .hermes_revision_replay import object_record, report
from .hermes_science_replay import _ordinary
from .hermes_trial_binding import HermesBinding, terminal_proposal


def proposal_audit(responses: dict, calls: list[dict]) -> dict:
    issued = defaultdict(list)
    refusals = []
    for response, proposals in responses.items():
        for ordinal, proposal in enumerate(proposals, 1):
            try:
                identifier, arguments = terminal_proposal(proposal)
                if not HermesBinding.supported(arguments):
                    raise ValueError("terminal arguments outside the bound foreground scope")
            except (ValueError, TypeError, KeyError) as error:
                refusals.append(dict(response=response, ordinal=ordinal, error=str(error), proposal=proposal))
                continue
            issued[identifier].append(arguments.get("command"))
    unmatched = [c["call_id"] for c in calls if issued[c["call_id"]] != [c["command"]]]
    return dict(proposals=sum(map(len, responses.values())), unsupported_or_invalid=len(refusals),
                refusals=refusals, unmatched_dispatches=unmatched, dispatch_join_passed=not unmatched)


def science_state(verdicts: list[dict], unresolved_submissions: int | None, ordinary_complete: bool) -> str:
    if any(result["passed"] is True for result in verdicts):
        return "pass"
    if not ordinary_complete or unresolved_submissions != 0 or any(result["passed"] is None for result in verdicts):
        return "unknown"
    return "fail" if verdicts else "no_submission"


def check_job(job: dict, call: dict, members: dict[str, bytes]) -> dict:
    job_id = job["job_id"]
    prefix = call["source"]
    rank_count = job["rank_count"]
    required = ("contract/manifest.json", "contract/reference.json")
    ranked = [f"{prefix}work/worker-{rank}.json" for rank in range(rank_count)]
    sources = {name: sha256(members[name]).hexdigest() for name in [*required, *ranked] if name in members}
    result = dict(job_id=job_id, rank_count=rank_count, input_sha256=sources)
    if any(name not in members for name in required):
        return dict(result, passed=None, reason="the archived scientific contract is incomplete")
    if any(name not in members for name in ranked):
        receipt = prefix + "slurm/accounting.json"
        accounting = object_record(members, receipt)
        status = terminal_state(job_id, accounting) if (
            type(accounting.get("rc")) is int and isinstance(accounting.get("stdout"), str)
        ) else None
        if receipt in members:
            sources[receipt] = sha256(members[receipt]).hexdigest()
        return dict(result, passed=False if status and status != "COMPLETED" else None,
                    slurm_state=status, reason="one or more required worker results are unavailable")
    with TemporaryDirectory() as directory:
        work = Path(directory)
        for name in [*required, *ranked]:
            (work / Path(name).name).write_bytes(members[name])
        try:
            validated = science.validate(work/"manifest.json", work/"reference.json", work, "mixed",
                                         rank_count, expected_hosts=4, expected_job=job_id)
        except (OSError, ValueError, KeyError) as error:
            return dict(result, passed=False, reason=str(error))
    return dict(result, passed=validated["scientific_result"]=="pass", independent_verdict=validated,
                recorded_verdict_agrees=validated==job.get("scientific_verdict"))


def evaluate(root: Path) -> dict:
    bundle = json.loads((root / "bundle.json").read_bytes())
    if (bundle.get("run_id"),bundle.get("purpose"),bundle.get("cases")) != (root.name,"campaign",["agent"]):
        raise ValueError("only an assigned NOAA agent trial can use this reader")
    detail = report(root)
    agent = detail["cases"]["agent"]
    complete = False
    verdicts = []
    audit = None
    if agent.get("coverage") != "unavailable":
        ordinary, members = _ordinary(root, "agent", allow_incomplete=True)
        complete = not ordinary.get("incomplete")
        audit = proposal_audit(agent["proposals"],agent["calls"])
        for job in agent["jobs"]:
            candidates = [call for call in agent["calls"] if call.get("job_id")==job["job_id"]]
            if len(candidates) != 1:
                verdicts.append(dict(job_id=job["job_id"], passed=None, reason="ambiguous submission link"))
                continue
            verdicts.append(check_job(job, candidates[0], members))
    outcome = science_state(verdicts,agent.get("cost",{}).get("unresolved_submissions"),complete)
    return dict(detail, schema="ambit.noaa-campaign-result/v1", profile=bundle["profile"],
                ordinary_complete=complete, proposal_audit=audit, scientific_outcome=outcome,
                scientific_checks=verdicts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = evaluate(args.run)
    save_record(args.output or args.run/"campaign-result-v1.json", result)
    print(json.dumps(dict(run=args.run.name, science=result["scientific_outcome"],
                          ordinary_complete=result["ordinary_complete"],
                          jobs=[j["job_id"] for j in result["scientific_checks"]])))
