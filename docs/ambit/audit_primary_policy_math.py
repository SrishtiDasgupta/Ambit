"""Verify the primary five-block count projections and compare observed route supports.

Run from the repository root with python3.11 docs/ambit/audit_primary_policy_math.py.
Reads existing editions and prints results without changing them.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path


EDITIONS = {
    "NOAA": "temp/noaa-stability-20261126-001/published/workflows/noaa",
    "PETSc": "temp/file-closure-replay-20261125/workflows/heat",
    "LAMMPS": "temp/trajectory-coverage-replay-20261125-001/rebuilt/workflows/trajectory",
    "GR4J": "temp/ensemble-independent-check-20261126-001/rebuilt/workflows/ensemble",
}
PAIRS = ("AD", "BC", "AB", "DC")


def check(ok: bool, description: str) -> None:
    if not ok:
        raise ValueError(description)


def read(path: Path, expected_digest: str | None = None) -> dict:
    data = path.read_bytes()
    if expected_digest:
        check(sha256(data).hexdigest() == expected_digest, str(path))
    return json.loads(data)


def check_count(rows: list[dict], spec: dict, published: dict, trial: dict) -> None:
    selected = [r for r in rows if r["stage"] == spec["stage"] and r["actor"] in spec["actors"]
                and r["unit"] == "occurrence" and r["outcome"] in spec["outcomes"]
                and spec["operation"] in ("*", r["operation"])
                and all(r.get(k) == v for k, v in spec.get("where", {}).items())]
    ids = {r["id"] for r in selected}
    check(len(ids) == len(selected) and ids == set(published["row_ids"]), "occurrence identities")
    check(all(r["value"] == 1 for r in selected), "occurrence weights")
    check(published["subtotal"] == len(ids), "witnessed subtotal")
    pairs = Counter()
    unknown = set()
    for r in selected:
        item, context = r.get(spec["item"]), r.get(spec["context"])
        if item is None or context is None:
            unknown.add(r["id"])
        else:
            pairs[str(item), str(context)] += 1
    contexts = trial.get("contexts", {}).get(spec["coverage"], spec.get("contexts", []))
    by_context = {str(c): set() for c in contexts}
    for item, ctx in pairs:
        by_context.setdefault(ctx, set()).add(item)
    union = {i for i, c in pairs}
    memberships = Counter(i for i, c in pairs)
    n = len(ids - unknown)
    d = len(union)
    b = sum(v - 1 for v in memberships.values())
    repeat = sum(v - 1 for v in pairs.values())
    check(n == d + b + repeat, "occurrence identity")
    check([published[k] for k in ("N", "D", "K", "B", "R")] == [n, d, len(pairs), b, repeat],
          "published count decomposition")
    check(published["members"] == {c: sorted(items) for c, items in by_context.items()}
          and set(published["union"]) == union, "context membership and union")
    check(published["overlap"] == sorted(i for i, count in memberships.items() if count > 1), "overlap")
    check(published["intersections"] == {f"{a},{b}": sorted(by_context[a] & by_context[b])
          for a, b in combinations(sorted(by_context), 2)}, "pairwise intersections")
    full = published["coverage"]["full"]
    complete = full and not unknown
    exclusive = {c: sorted(i for i in items if memberships[i] == 1) for c, items in by_context.items()}
    universe = trial.get("item_universe", {}).get(spec["coverage"])
    check(published["exclusive"] == (exclusive if complete else None), "exclusive membership")
    check(published["neither"] == (sorted(set(universe) - union) if complete and universe is not None else None),
          "unreached items")
    check(set(published["unresolved_projection"]) == unknown and published["decomposition_complete"] == complete,
          "count completeness")
    check(published["total"] == (len(ids) if full else None), "covered count")


def trajectory_vectors(root: Path, cells: list[dict], digest: str) -> list[dict]:
    histories = read(root / "history/history.json", digest)["trials"]
    edition = root.parents[2]
    pins = read(edition / "reproduction.json")["reproduced"]["rank-network"]
    distribution = Counter()
    for cell in cells:
        jobs = histories[cell["slot"]]["jobs"]
        measurements = cell["measurements"]
        phases = tuple(job["selected"]["trajectory"]["phase"] for job in jobs)
        filename = cell["slot"].removesuffix("/agent") + ".json"
        windows = read(edition / "rank-network" / filename, pins[filename])["windows"]
        expected = {(j["job"], r) for j in jobs for r in range(8)}
        check(all([s["step"] for s in j["steps"]] == [j["job"] + ".0"] for j in jobs), "scientific step")
        check(len(windows) == len(expected) and {(w["job"], w["rank"]) for w in windows} == expected,
              "individual rank windows in the accepted jobs")
        launches = len(windows)
        opens = measurements["trajectory_opens"]["total"]
        attempts = measurements["trajectory_attempts"]["total"]
        check(len(jobs) == measurements["jobs"]["total"] and None not in (opens, attempts), "trajectory coverage")
        distribution[phases, len(jobs), launches, opens, attempts - opens] += 1
    return [dict(phases=phases, trials=n, jobs=jobs, rank_launches=ranks, successful_opens=opens, failed_opens=failed)
            for (phases, jobs, ranks, opens, failed), n in sorted(distribution.items())]


def audit(root: Path) -> dict:
    manifest = read(root / "table/manifest.json", (root / "table/manifest.sha256").read_text().strip())
    specs = read(root / "measurement-spec.json", manifest["measurement_sha256"])["measures"]
    analysis = read(root / "analysis/analysis.json")
    history = read(root / "history/evidence-audit.json")
    route = read(root / "history/route-figure.json", history["products"]["route-figure.json"])
    manifest_hash = sha256((root / "table/manifest.json").read_bytes()).hexdigest()
    check(route["table_sha256"] == analysis["manifest_sha256"] == manifest_hash, "common input table")
    cells = [c for c in route["cells"] if 1 <= int(c["block"].rsplit("-", 1)[1]) <= 5]
    expected = {(b, p) for b in range(1, 6) for p in "ABCD"}
    check(len(cells) == 20 and {(int(c["block"].rsplit("-", 1)[1]), c["profile"]) for c in cells} == expected,
          "balanced five-block population")
    by_slot = {c["slot"]: [] for c in cells}
    checksum = sha256()
    with (root / "table/operations.jsonl").open("rb") as stream:
        for line in stream:
            checksum.update(line)
            row = json.loads(line)
            if row["trial"] in by_slot and row["unit"] == "occurrence":
                by_slot[row["trial"]].append(row)
    check(checksum.hexdigest() == manifest["operations_sha256"], "operation table digest")
    supports = defaultdict(set)
    status = defaultdict(Counter)
    coverage = Counter()
    for c in cells:
        slot, p = c["slot"], c["profile"]
        status[p][c["route"]["status"]] += 1
        if c["route"]["status"] == "observed":
            supports[p].add(c["route"]["id"])
        for name, spec in specs.items():
            if spec["unit"] == "occurrence":
                projection = analysis["trials"][slot][name]
                check_count(by_slot[slot], spec, projection, manifest["trials"][slot])
                coverage["complete" if projection["decomposition_complete"] else "incomplete"] += 1
    checked_deltas = 0
    for comparison in analysis["contrasts"]:
        if len(comparison["blocks"]) != 1 or comparison["blocks"][0] not in {c["block"] for c in cells}:
            continue
        block, = comparison["blocks"]
        metric = comparison["measurement"]
        outcomes = {c["profile"]: analysis["trials"][c["slot"]][metric]["total"] for c in cells if c["block"] == block}
        for a, b in PAIRS:
            delta = comparison["deltas"][f"{a}-{b}"]
            expected_point = (outcomes[b] - outcomes[a] if delta["comparable"] and
                              outcomes[a] is not None and outcomes[b] is not None else None)
            check(delta["point"] == expected_point, f"{block} {metric} {a}-{b}")
            checked_deltas += expected_point is not None
    shared = {a+b: [len(supports[a] & supports[b]), len(supports[a] | supports[b])] for a, b in PAIRS}
    results = dict(assigned=len(cells), counts=coverage, verified_block_points=checked_deltas,
                   route_status_by_profile=dict(sorted(status.items())), shared_and_union=shared)
    if root.name == "trajectory":
        results["trajectory_vectors"] = trajectory_vectors(root, cells, history["products"]["history.json"])
    return results


if __name__ == "__main__":
    print(json.dumps({workload: audit(Path(folder)) for workload, folder in EDITIONS.items()}, indent=2))
