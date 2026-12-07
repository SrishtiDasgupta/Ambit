"""Reconcile a fresh S3 chain with admitted exec, rank and scheduler evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from .isc_e1_native import binding_for, bindings, submission_witnesses
from .isc_e1a_binding import parse_snapshot
from .isc_s3_replay import projected_inventory, summarize_inventory
from .isc_scenario_stage_b import locator, read
from .isc_scope_acceptance import archive_closure, canonical_bytes, pin
from .isc_scope_admission import assess_binding, audit_job_bindings
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import CHANNELS, LOGIN, NODES
from .isc_view_first_test import VIEWS, mask
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .study_history_noaa import life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals


def review(root: Path, slot: str, *, recovered_parent: bool = False) -> dict:
    wrappers = {host: json.loads((root / f"s2-{slot}-result-{host}.json").read_bytes()) for host in (LOGIN, *NODES)}
    errors = {host: row.get("stderr") for host, row in wrappers.items() if row.get("rc") != 0}
    if errors and not recovered_parent:
        return dict(qualified=False, operator_errors=errors)
    if recovered_parent:
        captures = {LOGIN: json.loads(wrappers[LOGIN]["stdout"]), **{
            host: dict(scopes={"parent": json.loads((root / f"{slot}-preserved-parent-{host}.json").read_bytes())})
            for host in NODES
        }}
    else:
        captures = {host: json.loads(row["stdout"]) for host, row in wrappers.items()}
    closure = archive_closure({LOGIN: CHANNELS}, {LOGIN: captures[LOGIN]})
    ordinary = root / "s2-ordinary" / slot
    inputs = {}
    trial, = read(ordinary / "controller-result.json", inputs)["cases"]
    case = ordinary / slot.removesuffix("-r2").removesuffix("-f1").removesuffix("-f2")
    if not all(trial.get(role) for role in ("parent", "child")):
        return dict(qualified=False, scientific_failure=trial)
    jobs = {role: trial[role] for role in ("parent", "child")}

    def opened(host: str, job: str | None = None, directory: str = ""):
        path = (root / f"{slot}-preserved-parent-{host}.tar.gz" if recovered_parent and host != LOGIN
                else root / f"s2-{slot}-replay-{host}.tar.gz")
        digest = inputs.setdefault(str(path), pin(path.read_bytes()))
        return read_transport(path, expected_host=host, expected_job=job,
                              expected_transport_sha256=digest, directory=directory)

    login = opened(LOGIN)
    streams = [login.members["success/events.jsonl"]]
    child_streams = []
    worker_intervals = {}
    checks = {}
    totals = defaultdict(Counter)
    opens = Counter()
    health = {LOGIN: login.health}
    extern_inputs = []
    scheduler = {}
    continuations = []
    for role, job in jobs.items():
        by_host = {host: captures[host]["scopes"][role] for host in NODES if role in captures[host]["scopes"]}
        closure.extend(dict(job=job, **row) for row in archive_closure({host: CHANNELS for host in NODES}, by_host))
        checks[job] = {}
        snapshot_path = case / f"{role}-scheduler.json"
        snapshot = read(snapshot_path, inputs)
        if snapshot["rc"] != 0:
            raise ValueError(f"{role}: live scheduler snapshot failed")
        scheduler[role] = parse_snapshot(snapshot["stdout"])
        for host, item in by_host.items():
            if role == "child" and "-f2" in slot:
                continuations.append(item["submission_admission"]["binding"])
            source = opened(host, job, item["replay_location"])
            terminal = item["terminal"]
            notices = _native_notices(source.members["notices.jsonl"], host, terminal["boot_id"])
            if any(str(row["job_id"]) != job for row in notices) or sum(row["step_id"] == 0 for row in notices) != 2:
                raise ValueError(f"{host}: {role} science rank entries differ")
            bound = terminal["binding_coverage"]
            checks[job][host] = assess_binding(capture_started_ns=bound["capture_started_boottime_ns"],
                cgroup_first_seen_ns=bound["cgroup_first_seen_boottime_ns"], binding_ready_ns=bound["binding_ready_boottime_ns"],
                cgroup_absent_at_start="cgroup-appeared-after-capture-start" in bound["flags"],
                event_times_ns=[row["callback_ns"] for row in notices])
            (streams if role == "parent" else child_streams).append(source.members["success/events.jsonl"])
            scoped_totals, scoped_opens, states, _ = projected_inventory(root, {int(job)}, host, scoped_capture=source)
            health[f"{role}/{host}"] = states
            totals[job].update(scoped_totals[job])
            opens.update(scoped_opens)
            if role == "parent":
                _, _, lifecycle, execs = life_sources(source.members)
                worker_intervals[host], _ = _rank_process_intervals(
                    lifecycle, [row for row in execs if isinstance(row, TrustedSuccessfulExecObservation)], notices)
        accounting = read(case / f"accounting-{job}.json", inputs)["stdout"]
        extern, = [line.split("|") for line in accounting.splitlines() if line.startswith(job + ".extern|")]
        extern_inputs.append(dict(kind="slurm_extern_step", job=job, step="extern", state=extern[1],
                                  exit_code=extern[2], nodes=extern[3], included_in_workload_timing=False))
    admission = audit_job_bindings({job: set(NODES) for job in jobs.values()}, checks)
    if (closure or not admission["accepted"]) and not recovered_parent:
        return dict(qualified=False, delivery_failures=closure, worker_admission=admission)
    roles = tuple(jobs)
    observed = bindings(streams, [scheduler[role] for role in roles])
    if continuations:
        proof = continuations[0]["submission_evidence"]
        if any(row["submission_evidence"].get("submitted_script_sha256") != proof["submitted_script_sha256"]
               or row["native_exec_sequence"] != continuations[0]["native_exec_sequence"]
               or row["native_host"] != continuations[0]["native_host"]
               or row["verdict"] != "unique" for row in continuations):
            raise ValueError("worker continuation proofs differ")
        script_path = case / "child.sbatch"
        script_digest = inputs.setdefault(str(script_path), pin(script_path.read_bytes()))
        if script_digest != proof["submitted_script_sha256"]:
            raise ValueError("recovered independent batch script differs from Slurm's stored copy")
        witnesses = [proof for stream in streams
                     for job, proof in submission_witnesses(decode_successful_exec_with_stdout(stream))
                     if job == jobs["child"]]
        observed[1] = binding_for(scheduler["child"], witnesses, dependency_evidence=proof)
    unexpected = bindings(child_streams, [scheduler[role] for role in roles]) if child_streams else []
    results = {role: dict(observation, scheduler=scheduler[role]) for role, observation in zip(roles, observed, strict=True)}
    nested = read(case / "injob-context.json", inputs)
    returned = read(case / "returned-tool-result.json", inputs)["stdout"].strip()
    first, second = [results[role] for role in roles]
    owner = (int(jobs["parent"]), int(nested["submit_step"]), nested["rank"])
    rank_confirmed = any(lo <= second.get("exec_boot_ns", -1) < hi and task == owner
                        for lo, hi, task in worker_intervals.get(second.get("native_host"), {}).get(
                            second.get("native_pid"), ()))
    matched = (not any(row["candidates"] for row in unexpected) and first["verdict"] == second["verdict"] == "unique"
               and first["native_host"] == LOGIN and rank_confirmed and returned == jobs["parent"]
               and nested["child"] == jobs["child"]
               and (second.get("submission_evidence", {}).get("parent") == jobs["parent"] if continuations
                    else second["scheduler"]["dependency"] == f"afterok:{jobs['parent']}"))
    answers = []
    for view in VIEWS:
        value = list(jobs.values()) if view == "AMBIT" and matched else None
        answers.append(dict(scenario="S3", question="Q3", unit="controller-submit", view=view, run_id=trial["run_id"],
                            score="correct" if value else "unknown", label="resolved" if value else "unknown",
                            value=value, evidence=[locator(case / f"{role}-scheduler.json") for role in roles]))
        for job in jobs.values():
            answers.append(dict(scenario="S3", question="Q5", unit=job, view=view, run_id=trial["run_id"], score="unknown",
                                label="unknown", value=None,
                                witnessed_inventory=(None if recovered_parent and job == jobs["child"] else
                                                     summarize_inventory(view, totals[job], opens[job]))))
    return dict(qualified=bool(matched and not closure and admission["accepted"]), run=trial, answers=answers,
                worker_admission=admission, inputs_sha256=inputs, delivery_failures=closure, operator_errors=errors,
                capture_health=health, bindings=results, v2_inputs=mask(extern_inputs, "V2"),
                scientific_expectation_changed=trial.get("science", {}).get("disposition") != "passed")


if __name__ == "__main__":
    result = review(Path(sys.argv[1]), sys.argv[2], recovered_parent=sys.argv[4:] == ["--recovered-parent"])
    Path(sys.argv[3]).write_bytes(canonical_bytes(result))
    raise SystemExit(0 if result["qualified"] else 1)
