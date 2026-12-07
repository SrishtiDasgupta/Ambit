"""Recount GR4J cache provenance from separately sealed staging and member jobs."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_scenario_stage_b import native_rows, read, s2_units
from .isc_scope_acceptance import archive_closure, canonical_bytes, historical, pin, scenario
from .isc_scope_admission import assess_binding, audit_job_bindings
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import CHANNELS, LOGIN, NODES
from .isc_view_first_test import VIEWS, mask
from .worker_profile_replay import _native_notices


def review(root: Path, slot: str) -> dict:
    wrappers = {host: json.loads((root / f"s2-{slot}-result-{host}.json").read_bytes()) for host in (LOGIN, *NODES)}
    errors = {host: row.get("stderr") for host, row in wrappers.items() if row.get("rc") != 0}
    if errors:
        return dict(qualified=False, operator_errors=errors)
    captures = {host: json.loads(row["stdout"]) for host, row in wrappers.items()}
    ordinary = root / "s2-ordinary" / slot
    inputs = {}
    trial, = read(ordinary / "controller-result.json", inputs)["cases"]
    kind = "S2b" if slot.startswith("s2b-") else "S2"
    closure = archive_closure({LOGIN: CHANNELS}, {LOGIN: captures[LOGIN]})
    for role, field in (("cache", "staging"), ("members", "members_job")):
        job = (trial.get(field) or {}).get("job_id")
        by_host = {host: captures[host].get("scopes", {}).get(role, {}) for host in NODES}
        closure.extend(dict(job=job, role=role, **row)
                       for row in archive_closure({host: CHANNELS for host in NODES}, by_host))
    science = trial.get("science", {})
    stale_members = [place["member"] for place in trial.get("placement", []) if place["host"] == trial["stale_node"]]
    science_changed = (len(stale_members) != 1 or len(science.get("members", {})) != len(NODES)
        or science.get("passed") != (kind == "S2")
        or any(result["passed"] != (kind == "S2" or member not in stale_members)
               for member, result in science.get("members", {}).items()))
    missing_hosts = sorted(set(NODES) - {place["host"] for place in trial.get("placement", [])})
    if not all((trial.get(role) or {}).get("job_id") for role in ("staging", "members_job")):
        return dict(qualified=False, run=dict(trial, scenario=kind), answers=[], scientific_failure=trial,
                    missing_member_hosts=missing_hosts, delivery_failures=closure,
                    reason="both assigned jobs are required to replay the member outcome")
    jobs = {"cache": trial["staging"]["job_id"], "members": trial["members_job"]["job_id"]}

    def opened(host: str, job: str | None = None, directory: str = ""):
        path = root / f"s2-{slot}-replay-{host}.tar.gz"
        digest = inputs.setdefault(str(path), pin(path.read_bytes()))
        return read_transport(path, expected_host=host, expected_job=job,
                              expected_transport_sha256=digest, directory=directory)

    sources = [opened(LOGIN)]
    checks = {}
    extern_inputs = []
    for role, job in jobs.items():
        by_host = {host: captures[host]["scopes"][role] for host in NODES}
        checks[job] = {}
        for host, item in by_host.items():
            source = opened(host, job, item["replay_location"])
            sources.append(source)
            terminal = item["terminal"]
            notices = _native_notices(source.members["notices.jsonl"], host, terminal["boot_id"])
            if len(notices) != 1 or notices[0]["step_id"] != 0 or str(notices[0]["job_id"]) != job:
                raise ValueError(f"{host}: {role} rank entry differs from scheduler placement")
            binding = terminal["binding_coverage"]
            checks[job][host] = assess_binding(capture_started_ns=binding["capture_started_boottime_ns"],
                cgroup_first_seen_ns=binding["cgroup_first_seen_boottime_ns"],
                binding_ready_ns=binding["binding_ready_boottime_ns"],
                cgroup_absent_at_start="cgroup-appeared-after-capture-start" in binding["flags"],
                event_times_ns=[notice["callback_ns"] for notice in notices])
        accounting = trial["staging" if role == "cache" else "members_job"]["accounting"]["stdout"]
        extern, = [line.split("|") for line in accounting.splitlines() if line.startswith(job + ".extern|")]
        extern_inputs.append(dict(kind="slurm_extern_step", job=job, step="extern", state=extern[1],
                                  exit_code=extern[2], nodes=extern[4], included_in_workload_timing=False))
    admission = audit_job_bindings({job: set(NODES) for job in jobs.values()}, checks)
    if closure or not admission["accepted"]:
        return dict(qualified=False, delivery_failures=closure, worker_admission=admission)
    case = ordinary / trial["case"]
    records, health, _ = native_rows(root, [trial], "s2", inputs, scoped_captures=sources, ordinary_root=ordinary)
    records += extern_inputs
    historical_rows, _ = historical()
    disagreements = []
    answers = []
    for view in VIEWS:
        units = s2_units(view, trial, case, mask(records, view), health)
        for host in missing_hosts:
            units.append(dict(unit=f"{jobs['members']}/0/{NODES.index(host)}/m{NODES.index(host) + 1}",
                              rank=NODES.index(host), host=host, expected=None, value=None, label="unknown",
                              score="unknown", evidence=[], reason="No independent member receipt for this worker."))
        overall = next((name for name in ("wrong", "unknown", "correct") if any(u["score"] == name for u in units)),
                       "not_applicable")
        label = next((name for name in ("unknown", "declared", "resolved") if any(u["label"] == name for u in units)),
                     "not_applicable")
        previous = {row["score"] for row in historical_rows if scenario(row) == kind and row["view"] == view}
        if overall not in previous:
            disagreements.append(dict(question="Q1", view=view, frozen=sorted(previous), observed=overall))
        answers.append(dict(scenario=kind, run_id=trial["run_id"], question="Q1", view=view, score=overall,
                      label=label, value=[unit["value"] for unit in units], units=units))
    return dict(qualified=not disagreements, run=trial, outcome_disagreements=disagreements, answers=answers,
                worker_admission=admission, inputs_sha256=inputs, capture_health=health,
                v2_inputs=mask(extern_inputs, "V2"), scientific_expectation_changed=science_changed,
                missing_member_hosts=missing_hosts)


if __name__ == "__main__":
    result = review(Path(sys.argv[1]), sys.argv[2])
    Path(sys.argv[3]).write_bytes(canonical_bytes(result))
    raise SystemExit(0 if result["qualified"] else 1)
