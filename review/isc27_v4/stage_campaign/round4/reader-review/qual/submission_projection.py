"""Reproject the historical Q3 questions, supplying retained tool argv to the current reader."""
import csv
import gzip
import json
from pathlib import Path
import shlex
import tempfile

import run as setup
from src.ambit.isc_campaign_v4_normalize import make_units
from src.ambit.isc_campaign_v4_analysis import VIEWS
import review_io

cases = setup.scenarios.read(setup.scenarios.F2/"runs.json")["rows"]
refs = json.loads(gzip.decompress((setup.CAMPAIGN/"scorer_v3/scenarios-rescore.json.gz").read_bytes()))["rows"]
truth = {r["case"]: {tuple(u["unit"]): u["truth"]["value"] for u in r["units"] if u["question"] == "Q3"}
         for r in refs}
inventories, comparisons = [], []
raw_legacy = json.loads((setup.HERE/"q3-rows.json").read_bytes())


def replay(slot, module, commands, fn):
    collected = {}
    def with_command(root, manifest, calls, *args, **kwargs):
        assert calls.keys() == commands.keys()
        enriched = {}
        for call, receipt in calls.items():
            source, argv = commands[call]
            assert isinstance(argv, list) and all(isinstance(s, str) for s in argv)
            enriched[call] = dict(receipt, command=shlex.join(argv))
        units = make_units(root, manifest, enriched, *args, **kwargs)
        for u in units:
            if u["question"] != "Q3":
                continue
            call, = u["unit"]
            collected[call] = {}
            for v in VIEWS:
                val = u["views"].get(v, {}).get("value", {})
                collected[call][v] = val
                inventories.append(dict(slot=slot, call=call, view=v, argv_source=str(commands[call][0]),
                                        argv_sha256=setup.pin(commands[call][0]), returned=calls[call]["stdout"],
                                        submissions=val.get("submissions"), allocations=val.get("allocations")))
        return units
    module.make_units = with_command
    try:
        run = fn()
    finally:
        module.make_units = make_units
    return run, collected


def record(slot, row, answer, expected):
    def result(label, value):
        return dict(label=label, value=value, outcome="unknown" if label=="unknown" else
                    "correct" if value==expected else "wrong")
    original, = [r for r in raw_legacy[slot] if (r["unit"], r["view"]) == (row["unit"], row["view"])]
    comparisons.append(dict(slot=slot, unit=row["unit"], view=row["view"], truth=expected,
                            frozen_adapter=result(original["label"], original["value"]),
                            corrected=result("resolved" if answer is not None else "unknown", answer)))


with tempfile.TemporaryDirectory() as work:
    review_io.OUT = Path(work)
    for case in cases:
        slot, family = case["case"], case["scenario"]
        if not truth[slot]:
            continue
        pins = setup.scenarios.read(setup.scenarios.DATA/(slot+"-review.json"))["inputs_sha256"]
        folder, = [Path(p).parent/slot for p in pins if p.endswith("/controller-result.json")]
        if family == "S4":
            sources = {"A":folder/"download-tool-call.json","B":folder/"submit-tool-call.json"}
            commands = {}
            for (call, path), event in zip(sources.items(),case["calls"],strict=True):
                retained = json.loads(path.read_bytes())["tool_result"]
                assert retained == event["tool_result"]
                commands[call] = (path, retained["argv"])
        else:
            assert family == "S3"
            path = folder/"parent-submit.json"
            commands = {"controller-submit": (path, json.loads(path.read_bytes())["argv"])}
        with tempfile.TemporaryDirectory() as tmp:
            run, links = replay(slot, setup.scenarios, commands, lambda: setup.scenarios.replay(case,Path(tmp)))
        for row in setup.q3(run["projection"]):
            view = row["view"]
            if family == "S3":
                ids = [r["job"] for r in links["controller-submit"][view].get("submissions", [])]
                value = ids if case["child"] in ids else None
            else:
                # The historical S4 unit also requires attribution of the detached write.
                # Preserve that requirement, including unknown when it is unsupported.
                value = row["value"]
                if value is not None:
                    call = list(commands)[int(row["unit"][0])]
                    submitted = links[call][view].get("submissions", [])
                    assert len(submitted) <= 1
                    value = dict(value, job=submitted[0]["job"] if submitted else None)
            record(slot,row,value,truth[slot][tuple(row["unit"])])
    with (setup.s3c.VALIDATION/"host_time_population.psv").open() as stream:
        population = list(csv.DictReader(stream,delimiter="|"))
    with Path("temp/f21-validation/accounting.psv").open() as stream:
        accounts = {r["JobIDRaw"]:r for r in csv.DictReader(stream,delimiter="|")}
    for slot in setup.s3c.SLOTS:
        base = setup.s3c.DATA/"s2-ordinary"/slot
        case, = setup.s3c.read(base/"controller-result.json")["cases"]
        commands = {}
        for role in ("parent","overlap"):
            if role in case:
                path = base/case["case"]/(role+"-submit.json")
                commands[setup.s3c.role_call(role)] = (path, setup.s3c.read(path)["argv"])
        with tempfile.TemporaryDirectory() as tmp:
            run, links = replay(slot, setup.s3c, commands, lambda: setup.s3c.replay(slot,Path(tmp),accounts,population))
        for row in setup.q3(run["rows"]):
            value = row["value"]
            if row["view"] in VIEWS:
                owners = [call for call, views in links.items() if any(
                    s["job"] == run["child"] for s in views[row["view"]].get("submissions", []))]
                value = owners[0] if len(owners)==1 else None
            record(slot,row,value,"parent-call")

assert len(comparisons) == 155
setup.dump("submission-inventories.json", inventories)
setup.dump("submission-comparison.json", comparisons)
print("Projected rows:",len(comparisons))
print("Changed against post-correction frozen adapter:",sum(r["corrected"] != r["frozen_adapter"] for r in comparisons))
