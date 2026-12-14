"""Compare retained scenarios with and without wall-time candidate exclusion."""
from __future__ import annotations

from contextlib import ExitStack
import copy
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.ambit import isc_campaign_submission_guard as guard
from src.ambit import isc_campaign_v4_normalize as normalizer
from src.ambit.isc_campaign_v4_analysis import credit, score

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[3]
ADAPTER = REPO / "review/isc27_v4/stage_campaign/scorer_v5_review"
sys.path.insert(0, str(ADAPTER))
import review_io
import scenarios
import s3c

INPUTS = {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_guard():
    source = subprocess.check_output(
        ["git", "show", "47d124f9:src/ambit/isc_campaign_submission_guard.py"], text=True)
    namespace = {}
    exec(compile(source, "baseline-submission-guard.py", "exec"), namespace)
    return namespace["outside_launches"], hashlib.sha256(source.encode()).hexdigest()


def run_adapter(adapter, args, folder, outside):
    observed = {}
    ambiguities = {}
    original_units = normalizer.make_units
    original_links = normalizer.link_submissions
    original_operations = adapter.read_operations

    def read_operations(replay, *a, **kw):
        name = str(replay.path)
        if name not in INPUTS:
            INPUTS[name] = digest(replay.path)
        return original_operations(replay, *a, **kw)

    def links(*a, **kw):
        kw["ambiguities"] = ambiguities
        result = original_links(*a, **kw)
        observed["bindings"] = copy.deepcopy(result[2])
        return result

    def units(*a, **kw):
        calls, jobs, operations, owners = a[2], a[3], a[4], a[6]
        for operation in operations:
            key = operation["job"], None
            if operation.get("tree") and key in ambiguities:
                operation["inheritance_ambiguity"] = ambiguities[key]
        observed.update(calls=calls, jobs=jobs, operations=operations, owners=owners)
        result = original_units(*a, **kw)
        observed["units"] = result
        return result

    with ExitStack() as stack:
        stack.enter_context(patch.object(normalizer, "outside_launches", outside))
        stack.enter_context(patch.object(guard, "outside_launches", outside))
        stack.enter_context(patch.object(adapter, "link_submissions", links))
        stack.enter_context(patch.object(adapter, "make_units", units))
        stack.enter_context(patch.object(adapter, "read_operations", read_operations))
        stack.enter_context(patch.object(review_io, "OUT", folder))
        adapter.replay(*args)
    operations = {}
    for row in observed["operations"]:
        call, status = credit(row, observed["calls"], observed["owners"])
        operations[row["id"]] = dict(call=call, attribution=status, job=row["job"],
                                     operation=row["operation"], evidence=row["evidence"])
    questions = score(observed["units"])["rows"]
    return dict(operations=operations, owners=observed["owners"], questions=questions,
                bindings=observed.get("bindings", []))


def compare(name, family, before, after):
    if before["operations"].keys() != after["operations"].keys():
        raise ValueError(f"{name}: operation inventory changed")
    changes, switches = [], []
    for key, old in before["operations"].items():
        new = after["operations"][key]
        if old["call"] and new["call"] and old["call"] != new["call"]:
            switches.append(dict(id=key, before=old, after=new))
        if (old["call"], old["attribution"]) != (new["call"], new["attribution"]):
            changes.append(dict(id=key, before=old, after=new))
    for job, old in before["owners"].items():
        new = after["owners"].get(job, [])
        if old and new and old != new:
            switches.append(dict(job=job, before=old, after=new))
    def cells(rows):
        return {(r["question"], r["view"], json.dumps(r["unit"], sort_keys=True)): r for r in rows}
    old_cells, new_cells = cells(before["questions"]), cells(after["questions"])
    cell_changes = []
    for key in sorted(old_cells.keys() | new_cells.keys()):
        old, new = old_cells.get(key), new_cells.get(key)
        value = lambda r: None if r is None else {k:r.get(k) for k in ("label", "value", "outcome")}
        if value(old) != value(new):
            cell_changes.append(dict(question=key[0], view=key[1], unit=json.loads(key[2]),
                                     before=value(old), after=value(new)))
    return dict(case=name, scenario=family, operations=len(before["operations"]),
                scored_rows=len(before["questions"]),
                attributed_to_ambiguous=sum(c["before"]["call"] is not None
                                            and c["after"]["attribution"] == "ambiguous" for c in changes),
                operation_changes=changes, question_changes=cell_changes,
                tool_call_switches=switches, before_owners=before["owners"], after_owners=after["owners"])


def main():
    code = (Path(normalizer.__file__), Path(guard.__file__),
            Path(sys.modules[credit.__module__].__file__), Path(__file__))
    code_pins = {str(p.relative_to(REPO)):digest(p) for p in code}
    baseline, baseline_sha = legacy_guard()
    cases = json.loads((scenarios.F2/"runs.json").read_bytes())["rows"]
    with (s3c.VALIDATION/"host_time_population.psv").open() as stream:
        population = list(csv.DictReader(stream, delimiter="|"))
    with Path("temp/f21-validation/accounting.psv").open() as stream:
        accounts = {r["JobIDRaw"]:r for r in csv.DictReader(stream, delimiter="|")}
    reports = []
    for name, family, adapter, make_args in [
        *[(c["case"], c["scenario"], scenarios, lambda p,c=c: (c,p)) for c in cases],
        *[(s,"S3c",s3c,lambda p,s=s: (s,p,accounts,population)) for s in s3c.SLOTS],
    ]:
        try:
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                before = run_adapter(adapter, make_args(folder), folder, baseline)
                after = run_adapter(adapter, make_args(folder), folder, guard.outside_launches)
            report = compare(name, family, before, after)
        except Exception as error:
            report = dict(case=name, scenario=family, failed=type(error).__name__, reason=str(error))
        reports.append(report)
        (OUT/"scenario_results.json").write_text(json.dumps(reports, indent=2)+"\n")
        print(name, report.get("failed", report.get("attributed_to_ambiguous")), flush=True)
    result = dict(baseline_commit="47d124f9", baseline_guard_sha256=baseline_sha,
                  reports=reports, failures=[r for r in reports if "failed" in r],
                  tool_call_switches=[r for r in reports if r.get("tool_call_switches")],
                  inputs_sha256=INPUTS, code_sha256=code_pins)
    if any(digest(REPO/name) != pin for name,pin in code_pins.items()):
        raise ValueError("Analysis sources changed during replay")
    (OUT/"scenario_receipt.json").write_text(json.dumps(result, indent=2)+"\n")
    if result["failures"] or result["tool_call_switches"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
