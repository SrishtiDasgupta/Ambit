"""Compare two propagation replays and exercise the named sealed witnesses."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from src.ambit.attributed_operations import encode
from src.ambit.study_propagation import read_json
from scripts.prepare_isc_propagation_release_v02 import load_replay, publish_ledgers, semantic_delta


def check(condition: bool, description: str) -> None:
    if not condition:
        raise ValueError(description)


def run(left: Path, right: Path, baseline: Path, output: Path, *,
        receipt_pin: str, previous: Path, previous_pin: str) -> None:
    read = lambda root, name: json.loads((root / name).read_bytes())
    check(left.resolve() != right.resolve(), "verification requires two fresh replay directories")
    receipt, repeated = [load_replay(root, receipt_pin) for root in (left, right)]
    check(receipt == repeated, "reproduction receipts differ")
    change = semantic_delta(previous, left, load_replay(previous, previous_pin), receipt)
    index = {name: read(left, f"{name}.json")["rows"] for name in (
        "assignments", "visits", "attempts", "retries", "links", "source_removal", "transitions", "contrasts",
        "deliveries", "response_panel")}
    assignments = index["assignments"]
    events = {row["id"]: row for line in (left / "events.jsonl").open() for row in [json.loads(line)]}
    visits = defaultdict(list)
    for row in index["visits"]:
        visits[row["trial"]].append(row)
    policy, delivery = Counter(), defaultdict(Counter)
    equivalence = {}
    old_audit = read(baseline, "arithmetic.log")
    labels = dict(noaa="NOAA", heat="PETSc", trajectory="LAMMPS", ensemble="GR4J")
    for workflow, cfg in receipt["editions"].items():
        root = Path(cfg["root"]) / "workflows" / workflow
        old = read(root, "analysis/analysis.json")
        table = read_json(root, "table/manifest.json", cfg["table"])
        spec = read_json(root, "measurement-spec.json", table["measurement_sha256"])["measures"]
        group = {key: a for key, a in assignments.items() if a["workflow"] == workflow}
        decomposition = Counter()
        measures = {k for k, rule in spec.items() if rule["unit"] == "occurrence"}
        for key, trial in group.items():
            policy[(trial["effective_policy"] or {}).get("status", "unknown")] += 1
            delivery[workflow][trial["science"]] += 1
            for name in measures:
                old_measure = old["trials"][key][name]
                new = trial["work"][name]
                comparable = ("total", "subtotal", "N", "D", "K", "B", "R", "decomposition_complete", "row_ids")
                check(all(old_measure[k] == new[k] for k in comparable), f"arithmetic drift: {key}/{name}")
                decomposition["complete" if new["decomposition_complete"] else "incomplete"] += 1
        blocks = {trial["block"] for trial in group.values()}
        prior = {(c["blocks"][0], c["measurement"], pair): v["point"] for c in old["contrasts"]
                 if len(c["blocks"]) == 1 and c["blocks"][0] in blocks for pair, v in c["deltas"].items()}
        for row in index["contrasts"]:
            if row["workflow"] == workflow and (key := (row["block"], row["observable"], row["pair"])) in prior:
                check(row["point"] == prior[key], f"signed block contrast differs: {workflow}/{key}")
        expected = old_audit[labels[workflow]]
        points = sum(v is not None for v in prior.values())
        check(decomposition == expected["counts"] and points == expected["verified_block_points"], workflow)
        equivalence[workflow] = dict(decomposition=decomposition, historical_points=points, compared=len(prior))
    check([delivery[w]["pass"] for w in ("noaa", "heat", "trajectory", "ensemble")] == [11, 8, 20, 16], delivery)
    check(policy == {"verified": 63, "no_workers": 15, "unresolved": 2}, policy)
    first = [next((v for v in group if v["trigger_job"]), None) for group in visits.values()]
    visible = [v for v in first if v and v["feedback_request"]]
    continued = [v for v in visible if v["next_accept"].get("feedback_visible")]
    launch_count = sum(events[e]["operation"] == "launch" and events[e]["stage"] == "runtime"
                       for visit in continued for e in visit["branch_events"])
    check((len(visible), len(continued), launch_count) == (19, 14, 70), "first-failure continuation differs")
    rank_count = sum(row["stage"] == "runtime" and row["operation"] == "launch" for row in events.values())
    check(rank_count == 687 and sum(a["ordinary_rank_placements"] for a in assignments.values()) == 687,
          "rank audit totals differ")
    noaa = {}
    for block in (1, 4, 5):
        a, = [a for a in assignments.values() if a["workflow"] == "noaa" and a["profile"] == "D"
              and a["block"] == f"noaa-{block:02d}"]
        item, = [v for v in visits[a["id"]] if v["situation"] == "application-refusal-all-inputs-prepared"]
        noaa[block] = dict(assignment=a["id"], visit=item["id"], jobs=item["next_accept"]["jobs"],
            intervening=item["next_accept"]["intervening_dispatches"],
            connects=item["resources"]["worker_image_proxy_connects"]["total"])
    check([(v["intervening"], v["connects"]) for v in noaa.values()] == [(1, 0), (2, 8), (1, 8)],
          "NOAA retrospective witnesses differ")
    examples = {}
    for label, name, prior, new, edge_kind in (
        ("PETSc", "heat-sh214", "15000", "15001", "preparation-supplies"),
        ("LAMMPS", "traj-t315", "15078", "15080", "produces-trajectory-used-by"),
        ("GR4J", "ens-e269", "15142", "15143", "forcing-serves-member"),
    ):
        assignment = f"ambit-worker-profiles-{name}/agent"
        visit, = [v for v in visits[assignment] if v["trigger_job"] == prior]
        matches = [e for e in index["retries"] if e["trial"] == assignment and e["state"] == "confirmed"
                   and e["prior"] == f"job:{prior}" and e["next"] == f"job:{new}"]
        native = [e for e in index["links"] if e["trial"] == assignment and e["kind"] == edge_kind]
        check(matches and native and visit["same_obligation_reissue"]["jobs"] == [new], name)
        ordinary, = [r for r in index["source_removal"] if r["trial"] == assignment and r["mode"] == "ordinary"]
        check(edge_kind in ordinary["missing_link_kinds"] and ordinary["retained_retry_edges"], f"source control {name}")
        examples[label] = dict(visit=visit["id"], next_accept=visit["next_accept"]["jobs"], reissue=new,
                              retry_links=matches, native_data_links=native)
    check(len({e["origin"] for e in examples["GR4J"]["native_data_links"]}) == 1
          and len(examples["GR4J"]["native_data_links"]) == 4, "shared forcing open counted twice")
    distances = Counter((r["level"], r["state"]) for r in index["retries"])
    coverage = publish_ledgers(left, receipt, output.parent)
    summary = dict(assignments=len(assignments), equivalent=equivalence, policy=policy, delivery=delivery,
        zero_submissions=sum(r["submissions"]["closed_zero"] for r in assignments.values()),
        unresolved_submissions=sum(r["submissions"]["unresolved"] for r in assignments.values()),
        first_failure=dict(visible=len(visible), continued=len(continued), step_zero_launches=launch_count),
        ranks=rank_count, matched_products=len(receipt["products"]), noaa_witnesses=noaa, examples=examples,
        retry_links={f"{level}/{state}": n for (level, state), n in distances.items()},
        replay=dict(left=str(left), right=str(right), receipt_sha256=receipt_pin,
                    previous=str(previous), previous_sha256=previous_pin, products=receipt["products"]),
        semantic_delta=change, coverage_ledger=coverage)
    with output.open("xb") as stream:
        stream.write(encode(summary))
    print(json.dumps({k: v for k, v in summary.items() if k not in {"examples", "semantic_delta"}}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("left", "right", "baseline", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--receipt-pin", required=True)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--previous-pin", required=True)
    run(**vars(parser.parse_args()))
