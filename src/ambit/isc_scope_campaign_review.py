"""Publish closed scoped runs and both comparisons against the frozen receipts."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_scope_acceptance import (
    DEST, REVIEW, SOURCES, canonical_bytes, compare, historical, outcome_table, pin, raw_differences, scenario, slot_id,
)


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def entities(rows: list[dict]) -> dict:
    result = {}
    for run in rows:
        kind = scenario(run)
        if kind == "S3":
            names = ("parent", "child")
            jobs = [run["parent"], run["child"]]
        elif kind in {"S2", "S2b"}:
            names = ("cache", "worker")
            jobs = run["job_ids"] if "job_ids" in run else [run["staging"]["job_id"], run["members_job"]["job_id"]]
        else:
            names = ("worker",)
            jobs = run["job_ids"] if "job_ids" in run else [run["job_id"]]
        result[run["run_id"]] = dict(jobs=dict(zip(map(str, jobs), names, strict=True)),
                                    processes={}, timestamp_origins_ns={})
    return result


def historical_runs(pins: dict) -> list[dict]:
    old_runs = []
    for stage in SOURCES:
        path = REVIEW / stage / "runs.json"
        raw = path.read_bytes()
        if pin(raw) != read(path.parent / "receipt.json")["outputs_sha256"]["runs.json"]:
            raise ValueError(f"{stage} frozen runs digest differs")
        pins[str(path)] = pin(raw)
        for row in json.loads(raw)["rows"]:
            if not row.get("qualification"):
                old_runs.append(dict(row, scenario="S3") if stage == "stage_d" else row)
    return old_runs


def slot_diff(root: Path, slot: str) -> None:
    report = read(root / f"{slot}-review.json")
    fresh = report.get("answers", [])
    if not fresh:
        return
    expected, pins = historical()
    kind = scenario(fresh[0])
    index = slot_id(fresh[0]["run_id"], kind)
    frozen = [row for row in expected if scenario(row) == kind and slot_id(row["run_id"], kind) == index]
    delta = dict(raw_answer_differences=raw_differences(frozen, fresh))
    # S3 is the only scenario whose question includes a native submission binding.
    if kind == "S3" and report.get("bindings"):
        previous = read(REVIEW / "stage_d/submission_joins.json")["rows"]
        row, = [item for item in previous if slot_id(item["run_id"], kind) == index]
        delta["raw_binding_differences"] = raw_differences(row["roles"], report["bindings"])
    (root / f"{slot}-diff.json").write_bytes(canonical_bytes(delta))


def summarize(root: Path, destination: Path) -> None:
    frozen, pins = historical()
    old_runs = historical_runs(pins)
    fresh, runs, joins, inputs = [], [], [], {}
    for kind in ("S1", "S2", "S2b", "S3", "S4"):
        for i in range(1, 6):
            slot = f"{kind.lower()}-{i:02}"
            path = root / f"{slot}-review.json"
            raw = path.read_bytes()
            data = json.loads(raw)
            if not data["qualified"] or not data["worker_admission"]["accepted"]:
                raise ValueError(f"{slot}: scoring, delivery or binding gate failed")
            run = dict(data["run"], scenario=kind)
            if slot_id(run["run_id"], kind) != f"{i:02}":
                raise ValueError(f"{slot}: independent run identity differs")
            inputs[str(path)] = pin(raw)
            fresh.extend(data["answers"])
            runs.append(dict(run, capture_health=data["capture_health"], v2_inputs=data["v2_inputs"],
                             worker_admission=data["worker_admission"], review_sha256=pin(raw),
                             scientific_expectation_changed=data.get("scientific_expectation_changed", False)))
            if "bindings" in data:
                joins.append(dict(run_id=run["run_id"], roles=data["bindings"]))
    baseline = outcome_table(frozen)
    observed = outcome_table(fresh)
    outcome_file = destination / "frozen_outcomes.json"
    if read(outcome_file)["outcomes"] != baseline:
        raise ValueError("the prospective aggregate outcome table differs from the original receipts")
    products = dict(expected_outcomes=baseline, observed_outcomes=observed, primary_pass=baseline == observed)
    (destination / "outcome_comparison.json").write_bytes(canonical_bytes(products))
    if not products["primary_pass"]:
        raise ValueError("the frozen aggregate outcome table changed")
    old_bindings = read(REVIEW / "stage_d/submission_joins.json")["rows"]
    check = compare(frozen, fresh, frozen_entities=entities(old_runs), fresh_entities=entities(runs),
                    frozen_bindings=old_bindings, fresh_bindings=joins)
    (destination / "diff.json").write_bytes(canonical_bytes(check))
    (destination / "answers.json").write_bytes(canonical_bytes(dict(rows=fresh)))
    (destination / "runs.json").write_bytes(canonical_bytes(dict(rows=runs)))
    (destination / "submission_joins.json").write_bytes(canonical_bytes(dict(rows=joins)))
    (destination / "evidence_excerpts.json").write_bytes(canonical_bytes(dict(rows=[
        dict(run_id=row["run_id"], question=row["question"], view=row["view"],
             sources=row.get("evidence", [item for entry in row.get("units", []) for item in entry["evidence"]]))
        for row in fresh])))
    (destination / "recheck.json").write_bytes(canonical_bytes(dict(review_inputs_sha256=inputs,
        historical_inputs_sha256=pins, slots=25, primary_pass=True, secondary_pass=check["secondary_pass"])))


if __name__ == "__main__":
    if sys.argv[1] == "slot":
        slot_diff(Path(sys.argv[2]), sys.argv[3])
    else:
        summarize(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else DEST)
