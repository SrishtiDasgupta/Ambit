"""Prepare and assemble a bounded D3a E2 archive recount."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

E2 = Path("review/isc27_v4/stage_e/e2_overhead")
DEST = E2.parent / "d3_noaa"
WORK = Path("temp/isc-d3")
HOSTS = ("white-lion-login", *(f"white-lion-node{i}" for i in range(1,6)))


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def prepare():
    receipt = json.loads((E2 / "receipt.json").read_bytes())
    summary = (E2 / "results.json").read_bytes()
    if digest(summary) != receipt["files"]["results.json"]:
        raise ValueError("published E2 results digest mismatch")
    inputs = {host: [] for host in HOSTS}
    for result in json.loads(summary)["runs"]:
        if result["route"] != "noaa" or result["mode"] == "off":
            continue
        slot = result["slot"]
        name = f"runs/{slot}.json.gz"
        archive = (E2 / name).read_bytes()
        pin = receipt["files"][name]
        if digest(archive) != pin:
            raise ValueError(f"{slot}: source digest mismatch")
        row = json.loads(gzip.decompress(archive))
        for host in result["allocated_hostIds"]:
            source = row["health"][host]["terminal"]
            inputs[host].append(dict(slot=slot, job=result["job"], mode=result["mode"],
                boot=source["boot_id"], session=source["session_id"],
                ranks=[r for r in row["operands"]["ranks"] if r.get("host")==host],
                receipts=source["storage"]["archive_terminal_receipts"], input_record_sha256=pin,
                channels_incomplete=[role for role,state in result["delivery"][host]["channels"].items()
                                     if state["status"] in ("missing","incomplete")]))
    for host in HOSTS:
        spec = json.loads((Path("temp/isc-e2/host-spec") / (host+".json")).read_bytes())
        write(WORK / "inputs" / (host+".json"), dict(runs=inputs[host],
              release=spec["staged"]["releases"]["128-shared-default"]))


def assemble():
    rows, services = [], {}
    for host in HOSTS:
        value = json.loads((WORK/"replay"/(host+".json")).read_bytes())
        expected = json.loads((WORK/"inputs"/(host+".json")).read_bytes())["runs"]
        if value["host"] != host or [r["slot"] for r in value["runs"]] != [r["slot"] for r in expected]:
            raise ValueError("missing or reordered archive replay")
        rows.extend(value["runs"])
        services[host] = value["current_services"]
    write(DEST/"d3a_runs.json", rows)
    write(DEST/"services.json", services)
    lines = ["# D3a E2 NOAA archive diagnosis","",
        "Rates are medians across the recorded ON arms, with per-arm values and source pins in d3a_runs.json. "
        "Rates count archived events from the first rank start to the last rank finish on each guest. "
        "The rank start and finish witnesses bound the phase in the event clocks. The JSON reports records near the resulting boundaries.",
        "", "The job share counts events in the cgroup IDs verified by the ranks' successful input opens. "
        "Events in distinct cgroups are reported separately, including any job helpers in unverified cgroups. "
        "The verified share is a lower bound for all job activity. Filesystem counts apply to its narrower configured scope.",
        "", "E2 sealed collector PIDs and placement, guest CPU counters, and native delivery health. "
        "Per-collector CPU counters were not sampled. The per-arm CPU values are unavailable. "
        "The service inventory is a dated current snapshot. The E2 process names describe processes with events during the phase, including short-lived processes.",
        "", "| Node | Profile | Channel | Arms | Median events/s | Median verified rank-cgroup share |",
        "|---|---|---|---:|---:|---:|"]
    for host in HOSTS:
        for mode in ("default","full"):
            subset = [r for r in rows if r["host"]==host and r.get("mode")==mode and "channels" in r]
            for channel in sorted({k for r in subset for k in r["channels"]}):
                xs = [r["channels"][channel] for r in subset if channel in r["channels"]]
                shares = [x["verified_rank_cgroup_share"] for x in xs if x["verified_rank_cgroup_share"] is not None]
                ms = f"{median(shares):.1%}" if shares else "no events"
                lines.append(f"| {host} | {mode.upper()} | {channel} | {len(xs)} | {median(x['events_per_second'] for x in xs):.2f} | {ms} |")
    lines.extend(["", "## Node2 comparison", "",
        "Node2 has lower median filesystem, process, connect and FULL transfer record rates than node1. "
        "The recorded event rate therefore does not track the E2 timing contrast. The sparse DNS records "
        "leave root-cgroup packet-hook work unresolved."])
    errors = [r for r in rows if "error" in r]
    if errors:
        lines.extend(["","## Replay failures","", *[f"- {r['slot']} on {r['host']} · {r['error']}" for r in errors]])
    lines.extend(["","## Current running services",""])
    for host, snap in services.items():
        units = [line.split()[0] for line in snap["active_units"].splitlines() if line.strip()]
        lines.append(f"- {host} · {', '.join(units)}")
    (DEST/"d3a_summary.md").write_text("\n".join(lines)+"\n")


if __name__ == "__main__":
    {"prepare": prepare, "assemble": assemble}[sys.argv[1]]()
