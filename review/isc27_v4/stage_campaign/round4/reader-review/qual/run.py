"""Run the accepted 25+10 driver and retain Q3 projections alongside its output."""
import contextlib
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[2]
ROOT = next(p for p in HERE.parents if (p / "src/ambit").is_dir())
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(CAMPAIGN / "scorer_v5_review")]
import scenarios
import s3c


def dump(name, data):
    (HERE / name).write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def q3(rows):
    return [{k: row[k] for k in ("unit", "view", "label", "value", "outcome") if k in row}
            for row in rows if row["question"] == "Q3"]


def observe(module, key, rows_field, dest):
    replay = module.replay
    def recorded(*args, **kwargs):
        case = replay(*args, **kwargs)
        dest[case[key]] = q3(case[rows_field])
        print(case[key], file=sys.stderr, flush=True)
        return case
    module.replay = recorded


def indexed(rows):
    result = {(json.dumps(r["unit"]), r["view"]): r for r in rows}
    assert len(result) == len(rows)
    return result


def main():
    old = CAMPAIGN / "scorer_v5"
    driver = CAMPAIGN / "outcome_freeze/regression.py"
    accepted = CAMPAIGN / "round1/tree_reader/historical-regression.json"
    baseline = {r["case"]: q3(r["projection"])
                for r in json.loads(gzip.decompress((old / "campaign25.json.gz").read_bytes()))}
    baseline.update({r["slot"]: q3(r["rows"]) for r in json.loads((old / "s3c.json").read_bytes())["runs"]})
    paths = [*sorted((ROOT / "src/ambit").glob("isc_campaign*.py")), driver, accepted,
             Path(scenarios.__file__), Path(s3c.__file__), old/"campaign25.json.gz", old/"s3c.json"]
    pins = {str(p.relative_to(ROOT)): pin(p) for p in paths}
    dump("source-pins.json", pins)
    observed = {}
    observe(scenarios, "case", "projection", observed)
    observe(s3c, "slot", "rows", observed)
    try:
        with (HERE/"regression.json").open("w") as out, contextlib.redirect_stdout(out):
            runpy.run_path(str(driver), run_name="__main__")
    finally:
        dump("q3-rows.json", observed)
        differences = []
        for slot, rows in observed.items():
            previous, current = indexed(baseline[slot]), indexed(rows)
            for identity in sorted(previous.keys() | current.keys()):
                if previous.get(identity) != current.get(identity):
                    differences.append(dict(slot=slot, previous=previous.get(identity), current=current.get(identity)))
        dump("q3-differences.json", differences)
    assert pins == {name: pin(ROOT/name) for name in pins}, "Source changed during replay"
    assert len(observed) == 35 and observed.keys() == baseline.keys()
    assert json.loads((HERE/"regression.json").read_bytes()) == json.loads(accepted.read_bytes()), "Per-case baseline changed"
    print(f"35 cases replayed; {len(differences)} Q3 view-row differences")
    if differences:
        raise SystemExit("Review Q3 differences")


if __name__ == "__main__":
    main()
