"""Score the retained fixed heat pair using replay with and without native evidence."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from .attributed_operations import digest, encode, export, publication
from .study_population import read_pinned


def answers(rows: list[dict]) -> dict[tuple, set]:
    observed = defaultdict(set)
    for row in rows:
        if row["outcome"] != "success":
            continue
        if row["operation"] == "accept":
            observed["jobs", row["trial"], row["job"]].add(row["scheduler_state"])
        elif row["operation"] == "seed-open":
            observed["seed", row["job"], row["rank"]].add(row["target"]["inode"])
    return dict(observed)


def score(known: dict[tuple, object], observed: dict[tuple, set]) -> dict:
    counts = {query: dict(known=0, correct=0, false=0, unresolved=0, unsupported=0)
              for query in ("jobs", "seed")}
    for key, expected in known.items():
        stats = counts[key[0]]
        stats["known"] += 1
        candidates = observed.get(key, set())
        category = "unresolved" if not candidates else "correct" if candidates == {expected} else "false"
        stats[category] += 1
    for key in observed.keys() - known.keys():
        counts[key[0]]["unsupported"] += 1
    return counts


def reference(plan: dict, receipt: dict) -> dict[tuple, object]:
    """Use fixed control inputs, ordinary scheduler rows and the independent checker as the oracle."""
    ordinary = json.loads(receipt["stdout"])
    if receipt["rc"] or ordinary["plan"] != plan or plan["kind"] != "heat-pair":
        raise ValueError("unexpected fixed heat fixture")
    known = {}
    for assigned, row in zip(plan["cases"], ordinary["cases"], strict=True):
        job = row["job_id"]
        scheduler, = [record for record in row["accounting"] if record["JobIDRaw"] == job]
        if not row["verdict"]["passed"] or scheduler["State"] != "COMPLETED":
            raise ValueError("the selected control lacks confirmed science or scheduler completion")
        name = {"direct": "project", "staged": "staged"}[assigned["route"]]
        expected = row["input_objects"][name]
        if expected["sha256"] != plan["seed"]["sha256"] or expected["inode"] <= 0:
            raise ValueError("unverified fixed backing object")
        known["jobs", f'{plan["run_id"]}/{assigned["case"]}', job] = scheduler["State"]
        for rank in range(plan["allocation"]["ranks"]):
            known["seed", job, rank] = expected["inode"]
    return known


def run(selection: Path, pin: str, evidence: Path, output: Path) -> None:
    evidence = evidence.resolve()
    raw = read_pinned(evidence, selection.resolve().relative_to(evidence).as_posix(), pin)
    plan = json.loads(raw)
    group, = plan["groups"]
    if group["adapter"] != "heat-fixed/v1":
        raise ValueError("heat ablation requires the retained fixed heat pair")
    truth = [json.loads(read_pinned(evidence, group[key], plan["sources"][group[key]]))
             for key in ("plan", "receipt")]
    known = reference(*truth)
    with publication(output) as target:
        results = {}
        for mask in ("ordinary", "full"):
            table = target / mask
            export(selection, evidence, table, evidence=mask)
            manifest = (table / "manifest.json").read_bytes()
            if mask == "ordinary" and group["native"] in json.loads(manifest)["sources"]:
                raise ValueError("ordinary replay read the withheld native source")
            observed = answers([json.loads(line) for line in (table / "operations.jsonl").read_bytes().splitlines()])
            results[mask] = dict(measurements=score(known, observed), manifest_sha256=digest(manifest))
        (target / "score.json").write_bytes(encode(dict(schema="ambit.study-heat-ablation/v1",
            selection_sha256=pin, oracle={group[k]: plan["sources"][group[k]] for k in ("plan", "receipt")},
            results=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", type=Path)
    parser.add_argument("pin")
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.selection, args.pin, args.evidence, args.output)
