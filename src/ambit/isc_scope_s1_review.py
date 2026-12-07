"""Score a fixed S1 run from independently witnessed truth and per-job transport."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_scenario_stage_b import inventory, locator, native_rows, read, s1_units, unit
from .isc_scope_acceptance import archive_closure, canonical_bytes, historical, pin, scenario
from .isc_scope_admission import assess_binding, audit_job_bindings
from .isc_scope_replay_source import read_transport
from .isc_view_first_test import VIEWS, mask
from .worker_profile_replay import _native_notices

LOGIN = "white-lion-login"
NODES = tuple(f"white-lion-node{i}" for i in range(1, 5))
CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}


def review(root: Path, slot: str) -> dict:
    wrappers = {host: json.loads((root / f"s1-{slot}-result-{host}.json").read_bytes()) for host in (LOGIN, *NODES)}
    errors = {host: result["stderr"] for host, result in wrappers.items() if result.get("rc") != 0}
    if errors:
        return dict(qualified=False, operator_errors=errors)
    captures = {host: json.loads(value["stdout"]) for host, value in wrappers.items()}
    closure = archive_closure({host: CHANNELS for host in captures}, captures)
    if closure:
        return dict(qualified=False, delivery_failures=closure)
    ordinary = root / "s1-ordinary" / slot
    inputs = {}
    trial, = read(ordinary / "controller-result.json", inputs)["cases"]
    if trial.get("scientific_verdict", {}).get("scientific_result") != "pass":
        return dict(qualified=False, scientific_failure=trial)
    job = trial["job_id"]
    accounting_rows = trial["accounting"]["stdout"].splitlines()
    extern, = [line.split("|") for line in accounting_rows if line.startswith(job + ".extern|")]
    v2_input = dict(kind="slurm_extern_step", job=job, step="extern", state=extern[1],
                    exit_code=extern[2], nodes=extern[4], included_in_workload_timing=False)
    sources = []
    worker_coverage = {}
    for host in (LOGIN, *NODES):
        path = root / f"s1-{slot}-replay-{host}.tar.gz"
        digest = pin(path.read_bytes())
        inputs[str(path)] = digest
        scope = read_transport(path, expected_host=host, expected_job=None if host == LOGIN else job,
                               expected_transport_sha256=digest)
        sources.append(scope)
        if host == LOGIN:
            continue
        terminal = captures[host]["terminal"]
        notices = _native_notices(scope.members["notices.jsonl"], host, terminal["boot_id"])
        if (len(notices) != 2 or {str(notice["job_id"]) for notice in notices} != {job}
                or {notice["step_id"] for notice in notices} != {0}):
            raise ValueError(f"{host}: missing or extra scheduler rank-entry notice")
        current = terminal["binding_coverage"]
        worker_coverage[host] = assess_binding(capture_started_ns=current["capture_started_boottime_ns"],
            cgroup_first_seen_ns=current["cgroup_first_seen_boottime_ns"],
            binding_ready_ns=current["binding_ready_boottime_ns"],
            cgroup_absent_at_start="cgroup-appeared-after-capture-start" in current["flags"],
            event_times_ns=[notice["callback_ns"] for notice in notices])
    admission = audit_job_bindings({job: set(NODES)}, {job: worker_coverage})
    if not admission["accepted"]:
        return dict(qualified=False, worker_admission=admission)
    case = ordinary / trial["case"]
    full, health, raw = native_rows(ordinary.parent.parent, [trial], "s1", inputs,
                                   scoped_captures=sources, ordinary_root=ordinary)
    full.append(v2_input)
    answers = []
    for view in VIEWS:
        projected = mask(full, view)
        q1, q2, named = s1_units(view, trial, case, full, projected, raw, health, inputs,
                                 login_evidence=sources[0].evidence)
        q5 = unit(job, None, None, "unknown", [locator(case / "result.json")], [],
                  reason="The fixed control supplies named-operation truth only, not an exhaustive external oracle.")
        for question, units in {"Q1": q1, "Q2": q2, "Q5": [q5]}.items():
            score = next((value for value in ("wrong", "unknown", "correct") if any(u["score"] == value for u in units)),
                         "not_applicable")
            label = next((value for value in ("unknown", "declared", "resolved") if any(u["label"] == value for u in units)),
                         "not_applicable")
            answer = dict(scenario="S1", run_id=trial["run_id"], question=question, view=view, units=units,
                          score=score, label=label, value=[u["value"] for u in units])
            if question == "Q5":
                answer.update(witnessed_inventory=inventory(projected, full), scoped_named_operations=named)
            answers.append(answer)
    past, _ = historical()
    disagreements = []
    for row in answers:
        former = {item["score"] for item in past if scenario(item) == "S1"
                  and (item["question"], item["view"]) == (row["question"], row["view"])}
        if row["score"] not in former:
            disagreements.append(dict(question=row["question"], view=row["view"],
                                      frozen=sorted(former), observed=row["score"]))
    return dict(qualified=not disagreements, run=trial, outcome_disagreements=disagreements, answers=answers,
                worker_admission=admission, inputs_sha256=inputs, capture_health=health,
                v2_inputs=mask([v2_input], "V2"))


if __name__ == "__main__":
    result = review(Path(sys.argv[1]), sys.argv[2])
    Path(sys.argv[3]).write_bytes(canonical_bytes(result))
    raise SystemExit(0 if result["qualified"] else 1)
