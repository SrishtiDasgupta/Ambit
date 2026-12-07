"""Reapply the fixed detached-work masks to one scope-qualified S4 assignment."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_scenario_stage_c import extract_login, read, s4_units
from .isc_scope_acceptance import archive_closure, canonical_bytes, historical, pin, scenario
from .isc_scope_admission import assess_binding, audit_job_bindings
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import CHANNELS, LOGIN, NODES
from .isc_view_first_test import VIEWS, mask
from .worker_profile_replay import _native_notices


def review(root: Path, slot: str) -> dict:
    wrappers = {host: json.loads((root / f"s1-{slot}-result-{host}.json").read_bytes()) for host in (LOGIN, *NODES)}
    errors = {host: value.get("stderr") for host, value in wrappers.items() if value.get("rc") != 0}
    if errors:
        return dict(qualified=False, operator_errors=errors)
    captures = {host: json.loads(value["stdout"]) for host, value in wrappers.items()}
    closure = archive_closure({host: CHANNELS for host in captures}, captures)
    if closure:
        return dict(qualified=False, delivery_failures=closure)
    ordinary = root / "s1-ordinary" / slot
    inputs = {}
    trial, = read(ordinary / "controller-result.json", inputs)["cases"]
    if not trial.get("job_id"):
        return dict(qualified=False, scientific_failure=trial)
    job = trial["job_id"]
    sources = {}
    checks = {}
    for host in (LOGIN, *NODES):
        path = root / f"s1-{slot}-replay-{host}.tar.gz"
        digest = pin(path.read_bytes())
        inputs[str(path)] = digest
        source = read_transport(path, expected_host=host, expected_job=None if host == LOGIN else job,
                                expected_transport_sha256=digest)
        sources[host] = source
        if host == LOGIN:
            continue
        terminal = captures[host]["terminal"]
        notices = _native_notices(source.members["notices.jsonl"], host, terminal["boot_id"])
        if len(notices) != 2 or any(str(row["job_id"]) != job or row["step_id"] != 0 for row in notices):
            raise ValueError(f"{host}: rank entries differ from the qualified S4 step")
        bound = terminal["binding_coverage"]
        checks[host] = assess_binding(capture_started_ns=bound["capture_started_boottime_ns"],
            cgroup_first_seen_ns=bound["cgroup_first_seen_boottime_ns"], binding_ready_ns=bound["binding_ready_boottime_ns"],
            cgroup_absent_at_start="cgroup-appeared-after-capture-start" in bound["flags"],
            event_times_ns=[row["callback_ns"] for row in notices])
    admission = audit_job_bindings({job: set(NODES)}, {job: checks})
    if not admission["accepted"]:
        return dict(qualified=False, worker_admission=admission)
    health, _, login = extract_login(root, [trial], inputs, scoped_captures=sources, ordinary_root=ordinary)
    answers = []
    disagreements = []
    history, _ = historical()
    for view in VIEWS:
        units = s4_units(view, trial, ordinary / trial["case"], login, health[LOGIN]["process"] == "clean")
        overall = next((name for name in ("wrong", "unknown", "correct") if any(u["score"] == name for u in units)),
                       "not_applicable")
        label = "unknown" if overall == "unknown" else "resolved"
        previous = {row["score"] for row in history if scenario(row) == "S4" and row["view"] == view}
        if overall not in previous:
            disagreements.append(dict(question="Q3", view=view, frozen=sorted(previous), observed=overall))
        answers.append(dict(scenario="S4", run_id=trial["run_id"], question="Q3", view=view, score=overall,
                      label=label, value=[unit["value"] for unit in units], units=units))
    extern, = [line.split("|") for line in trial["accounting"]["stdout"].splitlines() if line.startswith(job + ".extern|")]
    v2_input = dict(kind="slurm_extern_step", job=job, step="extern", state=extern[1],
                    exit_code=extern[2], nodes=extern[4], included_in_workload_timing=False)
    return dict(qualified=not disagreements, run=trial, outcome_disagreements=disagreements, answers=answers,
                worker_admission=admission, inputs_sha256=inputs, capture_health=health,
                v2_inputs=mask([v2_input], "V2"),
                scientific_expectation_changed=trial.get("science", {}).get("scientific_result") != "pass")


if __name__ == "__main__":
    result = review(Path(sys.argv[1]), sys.argv[2])
    Path(sys.argv[3]).write_bytes(canonical_bytes(result))
    raise SystemExit(0 if result["qualified"] else 1)
