"""Publish block-level E2b inference without promoting pilot or diagnostic arms."""
from __future__ import annotations

from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

from .isc_e2b_stats import block_deltas, inference


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def publish(root: Path) -> None:
    plan = read(root / "frozen.json")
    rows = []
    groups = defaultdict(list)
    for spec in plan["rows"]:
        slot = spec["slot"]
        folder = "diagnostics" if spec["kind"] == "diagnostic" else "runs"
        record = root / folder / f"{slot}.json.gz"
        if not record.is_file():
            raise ValueError(f"{slot}: outcome or retained failure is missing")
        row = json.loads(gzip.decompress(record.read_bytes()))
        if row["platform_fingerprint_sha256"] != plan["platform_fingerprint_sha256"]:
            raise ValueError(f"{slot}: platform fingerprint differs")
        if any(row[key] != value for key, value in spec.items()):
            raise ValueError(f"{slot}: captured assignment differs from the frozen schedule")
        if folder == "diagnostics":
            continue
        rows.append(row)
        groups[row["route"], row["kind"], row["block"]].append(row)
    blocks = []
    by_route = defaultdict(list)
    for (route, kind, number), members in sorted(groups.items()):
        members.sort(key=lambda member: member["member"])
        if [row["label"] for row in members] != ["A", "B", "B", "A"]:
            raise ValueError(f"{route} {kind} {number}: the block differs from ABBA")
        incomplete = [row["slot"] for row in members if row["diagnostics"] or not row.get("phase_seconds")]
        outcome = dict(route=route, kind=kind, block=number, slots=[row["slot"] for row in members],
                       incomplete=incomplete)
        if not incomplete:
            for timing in ("phase_seconds", "total_seconds"):
                outcome[timing] = block_deltas(tuple(row[timing] for row in members))
        blocks.append(outcome)
        by_route[route, kind].append(outcome)
    comparisons, drift = [], []
    for (route, kind), values in sorted(by_route.items()):
        for metric in ("phase_seconds", "total_seconds"):
            samples = [block[metric]["mean_percent"] for block in values if metric in block]
            if kind == "comparison":
                comparisons.append(dict(route=route, profile=plan["profile"], metric=metric,
                                        incomplete_blocks=len(values) - len(samples), **inference(samples)))
            else:
                drift.append(dict(route=route, metric=metric, complete_blocks=len(samples),
                                  block_deltas_percent=samples))
    bands = defaultdict(Counter)
    for row in rows:
        for host, result in row["hosts"].items():
            before, after = ((result.get(side) or {}).get("band") or "unavailable" for side in ("before", "after"))
            bands[row["route"], row["mode"], host][f"{before} → {after}"] += 1
    summary = dict(comparisons=comparisons, off_off=drift, blocks=blocks,
                   bands=[dict(route=route, mode=mode, host=host, transitions=dict(values))
                          for (route, mode, host), values in sorted(bands.items())],
                   fingerprint=plan["platform_fingerprint_sha256"], timed_arms=len(rows))
    (root / "results.json").write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n")
    lines = ["# E2b overhead on White Lion", "", "| Route | Profile | Timing | Complete blocks | Mean (%) | 95% CI | One-sided 95% upper (%) | Equivalence |",
             "| --- | --- | --- | ---: | ---: | --- | ---: | --- |"]
    for row in comparisons:
        lower_upper = row["two_sided_ci95_percent"]
        interval = f"[{lower_upper[0]:.2f}, {lower_upper[1]:.2f}]" if lower_upper else "Unavailable"
        estimate = "Unavailable" if row["estimate_percent"] is None else f'{row["estimate_percent"]:.2f}'
        upper = "Unavailable" if row["upper95_percent"] is None else f'{row["upper95_percent"]:.2f}'
        lines.append(f"| {row['route'].upper()} | {row['profile'].upper()} | {row['metric']} | {row['n']} | "
                     f"{estimate} | {interval} | {upper} | {row['equivalence']} |")
    lines += ["", "Each inferential sample is a complete ABBA block.",
              "The OFF/OFF blocks, per-host band transitions, and incomplete assignments are retained in the results and arm records.",
              f"Platform fingerprint SHA-256 `{plan['platform_fingerprint_sha256']}`."]
    (root / "summary.md").write_text("\n".join(lines) + "\n")
    files = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted(root.rglob("*")) if path.is_file() and path.name != "receipt.json"}
    (root / "receipt.json").write_text(json.dumps(dict(files_sha256=files, timed_arms=len(rows)),
                                                 indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
