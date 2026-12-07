"""Estimate E2b archive demand from retained E2 measurements and check the spool floor."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import sys

from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_s1_review import LOGIN


def assess(e2: Path, qualification: Path, inventory: Path) -> dict:
    operator = json.loads(qualification.read_bytes())["captures"][LOGIN]
    policy = operator["release"]["capture_profile"]["storage"]
    reserve = policy["minimum_free_bytes"]
    e2_payload = e2.read_bytes()
    e2_pin = pin(e2_payload)
    if e2_pin != json.loads((e2.parent / "receipt.json").read_bytes())["files"][e2.name]:
        raise ValueError("the E2 results differ from the retained receipt")
    runs = defaultdict(list)
    for row in json.loads(e2_payload)["runs"]:
        mode = row["mode"]
        if mode not in {"default", "full"}:
            continue
        by_host = {}
        for host, delivery in row["delivery"].items():
            channels = [v for v in delivery["channels"].values() if v["status"] != "disabled"]
            by_host[host] = sum(v["delivery_diagnostic"]["reported_bytes"]
                                + 8 * (v.get("records_archived") or 0) for v in channels)
        runs[row["route"], mode].append(dict(slot=row["slot"], hosts=by_host, total_bytes=sum(by_host.values())))
    if set(runs) != {(route, profile) for route in ("noaa", "lammps", "gr4j")
                     for profile in ("default", "full")}:
        raise ValueError("the E2 baseline does not cover the planned routes and profiles")
    estimates = []
    peak = defaultdict(int)
    for (route, mode), samples in sorted(runs.items()):
        if len(samples) != 6:
            raise ValueError(f"{route} {mode}: missing historical samples")
        maximum = max(sample["total_bytes"] for sample in samples)
        for sample in samples:
            for host, written in sample["hosts"].items():
                peak[host, mode] = max(peak[host, mode], written)
        estimates.append(dict(route=route, mode=mode, samples=samples, max_e2_arm_bytes=maximum,
                              planned_on_arms=20, nominal_bytes=20 * maximum, budget_bytes=25 * maximum))
    hosts = {"white-lion-mgmt", "white-lion-node-small", LOGIN,
             *(f"white-lion-node{index}" for index in range(1, 17))}
    measured = {p.stem: json.loads(p.read_bytes()) for p in inventory.glob("*.json")}
    if set(measured) != hosts or any(host != row["host"] for host, row in measured.items()):
        raise ValueError("the spool inventory must cover all 19 White Lion guests")
    observed = {host for host, _ in peak}
    active_archives = [measured[host]["archive"] for host in observed]
    mounts = {archive["source"] for archive in active_archives}
    if not active_archives or len(mounts) != 1 or any(
            not archive["exists"] or not archive["fstype"].startswith("nfs") for archive in active_archives):
        raise ValueError("the E2b archive paths do not share the verified NFS export")
    rows = []
    for host, row in sorted(measured.items()):
        result = dict(row, planned_e2b_host=host in observed, meets_spool_reserve=row["spool"]["available_bytes"] > reserve)
        if host in observed:
            result["full_arm_peak_by_profile"] = {mode: peak[host, mode] for mode in ("default", "full")}
            result["whole_arm_spool_headroom_by_profile"] = {
                mode: row["spool"]["available_bytes"] - reserve - (5 * peak[host, mode] + 3) // 4
                for mode in ("default", "full")}
        rows.append(result)
    archive_free = min(archive["available_bytes"] for archive in active_archives)
    default = sum(row["budget_bytes"] for row in estimates if row["mode"] == "default")
    full = sum(row["budget_bytes"] for row in estimates if row["mode"] == "full")
    return dict(e2_results_sha256=e2_pin, qualification_sha256=pin(qualification.read_bytes()),
                archive_export=next(iter(mounts)), shared_archive_available_bytes=archive_free,
                minimum_spool_free_bytes=reserve, default_budget_bytes=default, additional_full_budget_bytes=full,
                default_fits_shared_archive=archive_free > default,
                default_plus_full_fits_shared_archive=archive_free > default + full,
                all_hosts_above_spool_reserve=all(row["meets_spool_reserve"] for row in rows),
                rows=rows, route_estimates=estimates)


def report(data: dict) -> str:
    def gib(size: int) -> str:
        return f"{size / (1 << 30):.2f}"

    lines = [
        "# E2b spool and archive check", "",
        f"Every White Lion host is listed below. The runtime spool floor is {gib(data['minimum_spool_free_bytes'])} GiB.",
        f"The E2b NFS export had {gib(data['shared_archive_available_bytes'])} GiB free across its six capture hosts.",
        "They share one export, so the free space is counted once.", "",
        "An E2 arm volume is the native collector output bytes plus eight archive framing bytes per archived record. "
        "For each route and profile, the largest of the six E2 ON arms is multiplied by 20 measured ON arms "
        "and a 25% allowance for metadata and variation. OFF pairs and separate OFF diagnostics contribute no "
        "observer record payload. The estimate uses the earlier E2 capture scope.", "",
        f"DEFAULT needs a planning budget of **{gib(data['default_budget_bytes'])} GiB**. "
        f"A separate equally sized FULL schedule adds **{gib(data['additional_full_budget_bytes'])} GiB**.",
        "", "| Route | DEFAULT GiB | Additional FULL GiB |", "| --- | ---: | ---: |",
    ]
    for route in ("noaa", "lammps", "gr4j"):
        planned = {row["mode"]: row["budget_bytes"] for row in data["route_estimates"] if row["route"] == route}
        lines.append(f"| {route.upper()} | {gib(planned['default'])} | {gib(planned['full'])} |")
    lines.extend(["", "Spool margin is free space above the 1 GiB floor. The DEFAULT and FULL buffer columns "
                  "also subtract a full host arm at 125% of the E2 maximum. This represents an entire arm "
                  "accumulating locally without archive progress. Live publication drains the spool during the arm.",
                  "", "| Host | Local free GiB | Spool margin GiB | Paths present (spool / archive) | "
                  "DEFAULT buffer margin GiB | FULL buffer margin GiB |",
                  "| --- | ---: | ---: | --- | ---: | ---: |"])
    for row in data["rows"]:
        free = row["spool"]["available_bytes"]
        present = " / ".join("yes" if row[k]["exists"] else "no" for k in ("spool", "archive"))
        buffer = row.get("whole_arm_spool_headroom_by_profile")
        margins = [gib(buffer[mode]) if buffer else "—" for mode in ("default", "full")]
        lines.append(f"| {row['host']} | {gib(free)} | {gib(free - data['minimum_spool_free_bytes'])} | "
                     f"{present} | {' | '.join(margins)} |")
    full_short = [r["host"] for r in data["rows"]
                  if r.get("whole_arm_spool_headroom_by_profile", {}).get("full", 0) < 0]
    if full_short:
        lines.extend(["", f"FULL depends on live archive drainage at the conservative whole-arm estimate on "
                      f"{', '.join(full_short)}. The recorded spool reserve still governs live capture."])
    lines.extend(["", "Directory availability on guests outside the six planned capture hosts is recorded with "
                  "their nearest existing filesystem. See the JSON for the timestamp, mount source and measured path. "
                  "[Capacity receipt](disk_capacity.json)"])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    e2, qualification, inventory, output = map(Path, sys.argv[1:])
    data = assess(e2, qualification, inventory)
    output.write_bytes(canonical_bytes(data))
    output.with_suffix(".md").write_text(report(data))
