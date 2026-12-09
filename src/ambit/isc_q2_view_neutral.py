"""Compare all three Q2 analyses without transferring evidence between views."""
from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

from .isc_e1_native import parse_job_id
from .isc_q2_order import LOGIN, _read_pinned, e2b_answer, producer_open_precedes_submission, scenario_rows
from .isc_scenario_stage_b import source_path
from .isc_scope_acceptance import canonical_bytes
from .isc_scope_replay_source import pin, read_transport
from .isc_view_first_test import call_jobs, login_matches, translate_path
from .schemas.process_sensor_records import ExitEvent, ForkEvent
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _ancestors

VIEWS = ("V1", "V2", "V3", "V4", "AMBIT")
OUTCOME_FIELDS = ("score", "label", "value")


def v4_submission(calls: list[dict], execs: list[dict], job: str) -> dict | None:
    """Resolve J1 from the tool result and J2 from V3 execs."""
    returning = []
    for call in calls:
        result = call["result"]
        line = (result.strip() + "\n").encode()
        if parse_job_id(line, len(line)) == job or call_jobs(result, {job}):
            returning.append(call)
    if len(returning) != 1:
        return None
    call = returning[0]
    matches = [event for event in execs if event["executable"] == "/usr/bin/sbatch"
               and call["boot_id"] and event["boot_id"] == call["boot_id"] and login_matches(call, event)]
    if len(matches) != 1:
        return None
    event = matches[0]
    return dict(job=job, verdict="unique", mechanism="J1+J2", call_id=call["id"],
                dispatch_boot_ns=call["dispatch"], return_boot_ns=call["returned"],
                executor_pid=call["executor_pid"], returned_result=call["result"],
                native_host=event["host"], native_boot_id=event["boot_id"], exec_boot_ns=event["started"],
                pid=event["pid"], sequence=event["sequence"])


def _s1_view4(run: dict, baseline: dict, retained: Path, inputs: dict, prior_inputs: dict) -> tuple[dict, dict | None]:
    slot = run["case"]
    stem = f"s1-{slot}-replay-{LOGIN}.tar.gz"
    original = str(Path("temp/isc-scope/contain") / stem)
    archive_path = retained / stem
    audit_path = retained / f"{slot}-review.json"
    archived = json.loads(_read_pinned(audit_path, run["review_sha256"]))
    inputs[str(audit_path)] = run["review_sha256"]
    transport_pin = prior_inputs[original]
    if transport_pin != archived["inputs_sha256"][original]:
        raise ValueError(f"{slot}: the pinned V3 transport differs from the accepted replay")
    source = read_transport(archive_path, expected_host=LOGIN, expected_job=None,
                            expected_transport_sha256=transport_pin)
    inputs[str(archive_path)] = transport_pin
    start, finish = run["dispatch"], run["result_return"]
    call = dict(id=run["run_id"] + "/submission", host=start["host"], boot_id=start["boot_id"],
                dispatch=start["observed_boottime_ns"], returned=finish["observed_boottime_ns"],
                executor_pid=start["pid"], result=run["submission"]["stdout"])
    call_fields = ("host", "boot_id", "pid", "start_ticks")
    same_executor = all(start[k] == finish[k] for k in call_fields) and start["host"] == LOGIN
    capture, _, process, execs = life_sources(source.members)
    boot = capture["boot_id"]
    births, exits = defaultdict(list), defaultdict(list)
    for event in process:
        if isinstance(event.event, ForkEvent):
            births[event.event.child_pid].append(event)
        elif isinstance(event.event, ExitEvent):
            exits[event.event.pid].append(event.common.boot_ns)

    def ancestry(pid: int, when: int) -> list[int]:
        lineage = _ancestors(pid, when, births, exits)
        pids = [ancestor for ancestor, _, _ in lineage]
        if same_executor and lineage and call["executor_pid"] not in pids:
            child, born, _ = lineage[-1]
            # The executor entered the capture cgroup after its own fork.
            # Its independently witnessed lifetime can terminate the ancestry walk.
            parent_edges = [event for event in births[child] if event.common.boot_ns == born
                            and event.event.parent_pid == call["executor_pid"]]
            if len(parent_edges) == 1 and call["dispatch"] <= born <= call["returned"]:
                pids.append(call["executor_pid"])
        return pids

    # Project V3 process observations and intentionally ignore native stdout records.
    projected_execs = [dict(host=LOGIN, boot_id=boot, started=exe.boot_ns, pid=exe.tgid, sequence=exe.sequence,
                            ancestors=ancestry(exe.tgid, exe.boot_ns), executable=exe.filename.decode(errors="replace"))
                       for exe in execs if not exe.filename_truncated]
    submission = (v4_submission([call], projected_execs, run["job_id"])
                  if same_executor and all(run["capture_health"][LOGIN][name] == "clean"
                                           for name in ("process", "success")) else None)
    if submission is not None:
        submission["exec_evidence"] = source.evidence("success/events.jsonl", record=submission["sequence"])
    opens_by_path = defaultdict(list)
    if run["capture_health"][LOGIN]["filesystem"] == "clean":
        for ordinal, opened in file_records(source.members):
            if (opened.result < 0 or not opened.flags & 3
                    or (opened.tgid != call["executor_pid"]
                        and call["executor_pid"] not in ancestry(opened.tgid, opened.entry_boot_ns))):
                continue
            paths = set()
            if opened.input_path and not opened.input_path_truncated:
                paths.add(opened.input_path)
            if opened.resolved_path and not opened.resolved_path_truncated:
                paths.add(opened.resolved_path)
            for path in paths:
                opens_by_path[path].append((ordinal, opened.exit_boot_ns))
    launch_path = retained / "s1-ordinary" / slot / slot / "launch.json"
    launch_pin = archived["inputs_sha256"][str(Path("temp/isc-scope/contain/s1-ordinary") / slot / slot / "launch.json")]
    launch = json.loads(_read_pinned(launch_path, launch_pin))
    inputs[str(launch_path)] = launch_pin
    units = []
    for before in baseline["units"]:
        unit = dict(before)
        path = translate_path(source_path(unit["day"]), launch["binds"])
        candidates = opens_by_path[path.encode()] if path else []
        if (unit["label"] == "resolved" and unit["value"] is True and len(candidates) == 1
                and producer_open_precedes_submission(host=LOGIN, boot_id=boot, open_exit_ns=candidates[0][1],
                                                      consumer_job=run["job_id"], submission=submission)):
            ordinal, finished = candidates[0]
            unit["order_witness"] = dict(producer=source.evidence("filesystem/filesystem.raw", record=ordinal),
                                         producer_open_exit_boot_ns=finished, boot_id=boot, translated_path=path)
        else:
            unit.update(value=None, score="unknown", label="unknown",
                        order_reason="unique J1/J2 submission or ordered J5 producer open unavailable")
        units.append(unit)
    return dict(baseline, units=units, value=[u["value"] for u in units],
                score=next(value for value in ("wrong", "unknown", "correct") if any(u["score"] == value for u in units)),
                label="unknown" if any(u["label"] == "unknown" for u in units) else "resolved"), submission


def s1_comparison(stage: Path, retained: Path, prior: list[dict], prior_inputs: dict,
                  inputs: dict) -> list[dict]:
    """Compare the five frozen S1 slots, preserving each prior score."""
    receipt = json.loads((stage / "receipt.json").read_bytes())["outputs_sha256"]
    path = stage / "runs.json"
    inputs[str(path)] = receipt["runs.json"]
    runs = {run["run_id"]: run for run in json.loads(_read_pinned(path, receipt["runs.json"]))["rows"]
            if run["scenario"] == "S1"}
    comparison = []
    for row in prior:
        if row["scenario"] != "S1":
            continue
        run = runs[row["run_id"]]
        result = dict(run_id=row["run_id"], job=row["job"], views=[])
        for view in row["views"]:
            previous = view["after"]
            outcome = {key: previous[key] for key in OUTCOME_FIELDS}
            current = outcome
            extra = {}
            if previous["view"] == "V4":
                # The E1-only output retains the old unit locators but nulls their values.
                # Restore the original masked outcome from the pinned stage for J4/J5.
                archived_path = retained / f"{run['case']}-review.json"
                archived = json.loads(_read_pinned(archived_path, run["review_sha256"]))
                baseline, = [a for a in archived["answers"] if a["question"] == "Q2" and a["view"] == "V4"]
                revised, binding = _s1_view4(run, baseline, retained, inputs, prior_inputs)
                current = {key: revised[key] for key in OUTCOME_FIELDS}
                extra = dict(j1_j2_submission=binding, units=revised["units"])
            result["views"].append(dict(view=previous["view"], workflow_order=view["before"],
                                        e1_only=outcome, view_neutral=current, **extra))
        comparison.append(result)
    if {r["run_id"] for r in comparison} != set(runs) or len(comparison) != 5:
        raise ValueError("the five frozen S1 slots must be compared exactly once")
    return comparison


def e2b_comparison(prior: list[dict], stage: Path, prior_inputs: dict, inputs: dict) -> list[dict]:
    """Replay E2b's AMBIT path and mark the unavailable conventional chains."""
    result = []
    for row in prior:
        path = stage / row["archive"]
        digest = prior_inputs[str(path)]
        inputs[str(path)] = digest
        arm = json.loads(gzip.decompress(_read_pinned(path, digest)))
        replay = e2b_answer(arm)
        if replay["before"] != row["before"] or replay["after"] != row["after"]:
            raise ValueError(f"{path}: the retained AMBIT order replay differs")
        available = replay["after"]
        masked = ("no_q2_result" if available is None else
                  "ineligible" if available["status"] == "ineligible" else "unknown")
        outcome = dict(archive=row["archive"], slot=row["slot"], cohort=row["cohort"], mode=row["mode"],
                       job=row["job"], views={})
        for view in VIEWS:
            if view == "AMBIT":
                outcome["views"][view] = dict(workflow_order=row["before"], e1_only=row["after"], view_neutral=available)
            else:
                outcome["views"][view] = dict(workflow_order="not_scored", e1_only="not_scored", view_neutral=masked)
        result.append(outcome)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=Path("review/isc27_v4"))
    parser.add_argument("--scenario-retained", type=Path, default=Path("temp/isc-scope/contain"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    previous = args.review / "stage_h/q2_order"
    raw = (previous / "receipt.json").read_bytes()
    receipt = json.loads(raw)
    inputs = {str(previous / "receipt.json"): pin(raw)}

    def earlier(name: str) -> list[dict]:
        path = previous / name
        digest = receipt["outputs_sha256"][name]
        inputs[str(path)] = digest
        return json.loads(_read_pinned(path, digest))["rows"]

    s1 = s1_comparison(args.review / "stage_f2", args.scenario_retained, earlier("scenarios.json"),
                       receipt["inputs_sha256"], inputs)
    rechecked, replay_inputs = scenario_rows(args.review / "stage_f2", args.scenario_retained)
    for row in s1:
        ambit, = [v for v in row["views"] if v["view"] == "AMBIT"]
        replay, = [v["after"] for r in rechecked if r["run_id"] == row["run_id"]
                   for v in r["views"] if v["after"]["view"] == "AMBIT"]
        if {key: replay[key] for key in OUTCOME_FIELDS} != ambit["view_neutral"]:
            raise ValueError(f"{row['run_id']}: the retained AMBIT order replay differs")
    inputs.update(replay_inputs)
    e2b = e2b_comparison(earlier("e2b.json"), args.review / "stage_g/e2b", receipt["inputs_sha256"], inputs)
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {"comparison_s1.json": s1, "comparison_e2b.json": e2b}
    for name, rows in outputs.items():
        (args.out / name).write_bytes(canonical_bytes(dict(rows=rows)))
    (args.out / "view_neutral_receipt.json").write_bytes(canonical_bytes(dict(
        inputs_sha256=inputs, outputs_sha256={name: pin((args.out / name).read_bytes()) for name in outputs},
        s1_slots=len(s1), e2b_records=len(e2b))))


if __name__ == "__main__":
    main()
