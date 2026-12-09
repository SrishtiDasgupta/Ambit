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


def rank_timings(row: dict, archive: Path, root: Path) -> dict:
    ordinary = row.get("ordinary") or {}
    login = row["hosts"].get("white-lion-login", {})
    operands = login.get("operands") or {}
    if operands and operands["ordinary"] != ordinary:
        raise ValueError(f"{row['slot']}: rank witness belongs to a different execution")
    ranks = []
    for witness in operands.get("ranks", []):
        rank, host, duration = witness["rank"], witness.get("host"), witness.get("body_ns")
        if host is not None and host not in ordinary["hosts"]:
            raise ValueError(f"{row['slot']}: rank outside the job allocation")
        if duration is not None and (type(duration) is not int or duration <= 0 or host is None):
            raise ValueError(f"{row['slot']}: invalid duration for rank {rank}")
        ranks.append(dict(rank=rank, host=host, body_ns=duration,
                          reason=None if duration is not None else witness.get("reason", "rank body timer unavailable")))
    if ordinary.get("science", {}).get("passed") and sorted(r["rank"] for r in ranks) != list(range(ordinary["ranks"])):
        raise ValueError(f"{row['slot']}: rank inventory differs from the scientific receipt")
    measured = [rank["body_ns"] for rank in ranks if rank["body_ns"] is not None]
    scientific_ns = ordinary.get("science", {}).get("body_ns")
    if measured and (len(measured) != len(ranks) or max(measured) != scientific_ns):
        raise ValueError(f"{row['slot']}: rank timing disagrees with the scientific receipt")
    return dict(slot=row["slot"], route=row["route"], mode=row["mode"], kind=row["kind"],
                job_id=ordinary.get("job"), archive=str(archive.relative_to(root)),
                archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                platform_fingerprint_sha256=row["platform_fingerprint_sha256"], scientific_step_body_ns=scientific_ns,
                status="measured" if measured else "no-rank-timer" if ranks else "no-scientific-body",
                ranks=ranks)


def noaa_host_blocks(blocks: list[dict], timings: dict[str, dict]) -> list[dict]:
    output = []
    for block in blocks:
        if block["route"] != "noaa":
            continue
        arms = [timings[slot] for slot in block["slots"]]
        hosts = sorted({rank["host"] for arm in arms for rank in arm["ranks"] if rank["host"]})
        for host in hosts:
            ranks = [{row["rank"]: row["body_ns"] for row in arm["ranks"] if row["host"] == host} for arm in arms]
            durations = [max(values.values()) if values and all(values.values()) else None for values in ranks]
            result = dict(kind=block["kind"], block=block["block"], host=host, slots=block["slots"],
                          host_body_ns=durations, incomplete=block["incomplete"])
            if not block["incomplete"] and all(durations) and all(values.keys() == ranks[0].keys() for values in ranks):
                result.update(block_deltas(tuple(durations)))
            else:
                result["reason"] = "incomplete arm, rank timing, or matched rank placement"
            output.append(result)
    return output


def report_recoveries(root: Path) -> None:
    path = root / "attempts.json"
    attempts = read(path)
    for name in ("continuation.json", "lammpsofo-continuation.json"):
        source = root / "transport_recovery" / name
        recovery = read(source)
        slot, job = recovery["recovered_slot"], recovery["recovered_job_id"]
        data = (root / "runs" / f"{slot}.json.gz").read_bytes()
        row = json.loads(gzip.decompress(data))
        digest = hashlib.sha256(data).hexdigest()
        if (row["ordinary"]["job"] != job or row["diagnostics"] or recovery["status"] != "qualified"
                or digest != (recovery.get("recovered_sha256") or recovery.get("record_sha256"))):
            raise ValueError(f"{slot}: recovery no longer agrees with the archived execution")
        attempts["rows"] = [entry for entry in attempts["rows"] if (entry["slot"], entry["job_id"]) != (slot, job)]
        attempts["rows"].append(dict(slot=slot, job_id=job, attempt=1, host="white-lion-login",
                                     failure_point="local transport after submission", scientific_step_present=True,
                                     record_sha256=digest, recovery=str(source.relative_to(root)),
                                     result="same execution, receipts recovered", disposition="score the original execution"))
    path.write_text(json.dumps(attempts, indent=2, sort_keys=True) + "\n")


def publish(root: Path) -> None:
    plan = read(root / "frozen.json")
    original_pin = plan["platform_fingerprint_sha256"]
    resume_path = root / "resume.json"
    resume = read(resume_path) if resume_path.is_file() else {}
    start = resume.get("first_unstarted_index", len(plan["rows"]))
    resumed_pin = resume.get("platform_fingerprint_sha256")
    if resume and (
        hashlib.sha256((root / "frozen.json").read_bytes()).hexdigest() != resume["frozen_sha256"]
        or hashlib.sha256((root / "platform-fingerprint-resume.json").read_bytes()).hexdigest() != resumed_pin
        or plan["rows"][start]["slot"] != resume["first_unstarted_slot"]
    ):
        raise ValueError("the E2b continuation inputs differ")
    rows = []
    timings = {}
    groups = defaultdict(list)
    for index, spec in enumerate(plan["rows"]):
        slot = spec["slot"]
        folder = "diagnostics" if spec["kind"] == "diagnostic" else "runs"
        record = root / folder / f"{slot}.json.gz"
        if not record.is_file():
            raise ValueError(f"{slot}: outcome or retained failure is missing")
        data = record.read_bytes()
        if resume and index < start and hashlib.sha256(data).hexdigest() != resume["retained_sha256"][slot]:
            raise ValueError(f"{slot}: retained archive differs")
        row = json.loads(gzip.decompress(data))
        if row["platform_fingerprint_sha256"] != (original_pin if index < start else resumed_pin):
            raise ValueError(f"{slot}: platform fingerprint differs")
        if any(row[key] != value for key, value in spec.items()):
            raise ValueError(f"{slot}: captured assignment differs from the frozen schedule")
        timings[slot] = rank_timings(row, record, root)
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
    post_start_bands = defaultdict(Counter)
    thresholds = read(root / "pilot-bands.json")["hosts"]
    for row in rows:
        if row["mode"] != "off":
            continue
        for host, result in row["hosts"].items():
            endpoints = [result.get(side) or {} for side in ("before", "after")]
            before, after = (endpoint.get("band") or "unavailable" for endpoint in endpoints)
            bands[row["route"], row["mode"], host][f"{before} → {after}"] += 1
            cuts = thresholds[host]
            cutoff = 2 * cuts["off_median_ns"] - cuts["slow_min_ns"]
            revised = ["fast (below center − 4 scales)" if endpoint.get("median_ns") is not None
                       and endpoint["median_ns"] < cutoff else label
                       for endpoint, label in zip(endpoints, (before, after))]
            post_start_bands[row["route"], row["mode"], host][" → ".join(revised)] += 1
    summary = dict(comparisons=comparisons, off_off=drift, blocks=blocks,
                   bands=[dict(route=route, mode=mode, host=host, transitions=dict(values))
                          for (route, mode, host), values in sorted(bands.items())],
                   bands_added_after_start=[dict(route=route, mode=mode, host=host, transitions=dict(values))
                                            for (route, mode, host), values in sorted(post_start_bands.items())],
                   fingerprint=original_pin, timed_arms=len(rows))
    if resume:
        summary["resumed_fingerprint"] = resumed_pin
        summary["first_unstarted_slot"] = resume["first_unstarted_slot"]
    for pilot in sorted((root / "pilots").glob("*.json.gz")):
        row = json.loads(gzip.decompress(pilot.read_bytes()))
        timings[row["slot"]] = rank_timings(row, pilot, root)
    rank_export = dict(arms=list(timings.values()), noaa_host_blocks=noaa_host_blocks(blocks, timings))
    (root / "rank-timings.json").write_text(json.dumps(rank_export, indent=2, sort_keys=True, allow_nan=False) + "\n")
    if (root / "transport_recovery/lammpsofo-continuation.json").is_file():
        report_recoveries(root)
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
              "Band labels are reported only for OFF arms. DEFAULT probes ran with DEFAULT active, so their band labels are confounded by the treatment. Raw probe records are retained.",
              "The results also include an OFF-only fast label for probes below the pilot center minus four scales. This label was added after the start and is reported alongside the frozen labels.",
              "[Rank timings and NOAA host-level blocks](rank-timings.json) report the slowest rank on each host as the host duration. LAMMPS retained rank placement and a job-wide loop time. Its individual rank durations are unavailable.",
              f"Initial platform fingerprint SHA-256 `{original_pin}`."]
    if resume:
        lines += [f"Continuation fingerprint SHA-256 `{resumed_pin}` from `{resume['first_unstarted_slot']}`.",
                  "The dated platform diagnosis records the update activity and the retained pre-science failure."]
    (root / "summary.md").write_text("\n".join(lines) + "\n")
    files = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted(root.rglob("*")) if path.is_file() and path.name != "receipt.json"}
    (root / "receipt.json").write_text(json.dumps(dict(files_sha256=files, timed_arms=len(rows)),
                                                 indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
