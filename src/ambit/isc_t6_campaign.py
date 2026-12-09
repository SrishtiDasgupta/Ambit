"""Run the node2 NOAA DNS-channel comparison with the qualified F2 observer."""
from __future__ import annotations

from functools import partial
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable

from . import isc_e2b_scoped as campaign
from .isc_e2b_stats import block_deltas, calibrate

STAGE = Path("review/isc27_v4/stage_h")
DEST = STAGE / "t6"
WORK = Path("temp/isc-t6")
LOGIN = "white-lion-login"
NODE = "white-lion-node2"
HOSTS = (LOGIN, NODE)
WORKERS = tuple(f"white-lion-node{index}" for index in range(1, 6))
PROFILES = ("default", "default-minus-dns")
FINGERPRINT = campaign.DEST / "platform-fingerprint-resume.json"


def placement(layout: dict, frozen: dict) -> None:
    if any(layout["hosts"][host]["hostId"] != frozen["hosts"][host]["hostId"] for host in (LOGIN, *WORKERS)):
        raise ValueError("a T6 guest differs from the qualified platform placement")


def schedule(units: int) -> list[dict]:
    rows = []
    for number in range(1, 5):
        profiles = PROFILES if number % 2 else tuple(reversed(PROFILES))
        for profile in profiles:
            tag = "d" if profile == "default" else "n"
            for member, mode in enumerate(("off", profile, profile, "off"), 1):
                rows.append(dict(block=number, profile=profile, member=member, mode=mode,
                                 route="noaa", kind="dns-comparison", units=units, t6_node=NODE,
                                 slot=f"arm-b208-t6-{number}-{tag}-{member}"))
    return rows


def verify_rank_times(row: dict) -> list[dict]:
    witnesses = row["hosts"][LOGIN]["operands"]["ranks"]
    ranks = [{key: value[key] for key in ("rank", "host", "body_ns")} for value in witnesses]
    if ([rank["rank"] for rank in ranks] != [0, 1]
            or any(rank["host"] != NODE or not rank["body_ns"] for rank in ranks)
            or max(rank["body_ns"] for rank in ranks) != row["ordinary"]["science"]["body_ns"]):
        raise ValueError("T6 needs two verified rank body timers on node2")
    return ranks


def traffic(row: dict, device: str) -> dict:
    output = {}
    for host, receipts in row["hosts"].items():
        before, after = receipts["before"], receipts["after"]
        seconds = (after["counters_monotonic_ns"] - before["counters_monotonic_ns"]) / 1e9
        if seconds <= 0 or before["packets"].keys() != after["packets"].keys():
            raise ValueError(f"{host}: counter window or interface inventory changed")
        rates = {}
        for interface, start in before["packets"].items():
            end = after["packets"][interface]
            if any(x < y for x, y in zip(end, start)):
                raise ValueError(f"{host}: packet counters reset")
            rates[interface] = dict(rx=(end[0] - start[0]) / seconds, tx=(end[1] - start[1]) / seconds)
        output[host] = dict(window_seconds=seconds, packets_per_second=rates)
        if host == NODE:
            begin, end = before["nfs"], after["nfs"]
            if begin["source"] != end["source"] or device not in rates:
                raise ValueError("NFS source or route interface changed")
            keys = ("normal_read_bytes", "direct_read_bytes", "server_read_bytes")
            deltas = {key: end[key] - begin[key] for key in keys}
            if min(deltas.values()) < 0:
                raise ValueError("NFS byte counters reset")
            output[host].update(nfs_source=begin["source"], nfs_read_bytes=deltas, nfs_device=device,
                                nfs_device_packets_per_second=rates[device])
    return output


def launch(hosts: tuple[str, ...], play: str, arguments: dict, label: str) -> None:
    if campaign.launch(hosts, Path("deploy/ansible") / play, arguments, WORK / f"{label}.log"):
        raise RuntimeError(f"{label} failed, see {WORK}/{label}.log")


def measure(spec: dict, check: Callable[[dict], None], device: str) -> dict:
    row = campaign.arm(spec, FINGERPRINT, placement_check=check)
    try:
        check(row["layout_after"])
        if not row["diagnostics"]:
            row["rank_body_times"] = verify_rank_times(row)
            row["traffic"] = traffic(row, device)
    except (ValueError, KeyError) as error:
        row["diagnostics"].append(dict(issue=str(error)))
    folder = DEST / ("pilots" if spec["kind"] == "pilot" else "runs")
    folder.mkdir(exist_ok=True)
    with (folder / f"{row['slot']}.json.gz").open("xb") as stream:
        stream.write(gzip.compress((json.dumps(row, sort_keys=True, allow_nan=False) + "\n").encode(), mtime=0))
    if set(row["hosts"]) != set(HOSTS) or not row.get("layout_after"):
        raise RuntimeError("reconcile delivery or Nova receipts before advancing")
    check(row["layout_after"])
    return row


def intervals(samples: dict[str, list[float]]) -> dict:
    result = subprocess.run(["/usr/bin/python3", "-B", "-c",
        "import json,sys; from src.ambit.isc_e2b_stats import inference; "
        "json.dump({k: inference(v) for k,v in json.load(sys.stdin).items()},sys.stdout)"],
        input=json.dumps(samples), text=True, capture_output=True, check=True)
    estimates = json.loads(result.stdout)
    for row in estimates.values():
        del row["equivalence"], row["tost_pvalues"]
    return estimates


def blocks(rows: list[dict], plan: list[dict]) -> tuple[list[dict], dict[str, list[float]], list[dict]]:
    records = {row["slot"]: row for row in rows}
    blocks, samples, differences = [], {profile: [] for profile in PROFILES}, []
    for number in range(1, 5):
        effects = {}
        for profile in PROFILES:
            slots = [r["slot"] for r in plan if r["block"] == number and r["profile"] == profile]
            incomplete = [slot for slot in slots if slot not in records or records[slot]["diagnostics"]]
            block = dict(round=number, profile=profile, slots=slots, incomplete=incomplete)
            if not incomplete:
                values = [max(rank["body_ns"] for rank in records[slot]["rank_body_times"]) for slot in slots]
                block.update(block_deltas(tuple(values)), body_ns=values)
                samples[profile].append(block["mean_percent"])
                effects[profile] = block["mean_percent"]
            blocks.append(block)
        if len(effects) == 2:
            differences.append(dict(round=number, percentage_points=effects[PROFILES[0]] - effects[PROFILES[1]]))
    return blocks, samples, differences


def summarize(rows: list[dict], plan: list[dict]) -> None:
    quartets, samples, differences = blocks(rows, plan)
    estimates = intervals(dict(samples, **{"default-minus-default-minus-dns":
                                           [row["percentage_points"] for row in differences]}))
    campaign.save(DEST / "results.json", dict(blocks=quartets, matched_rounds=differences, estimates=estimates))
    lines = ["# T6 NOAA DNS comparison on node2", "", "Each arm ran the same two-rank NOAA fixture.", "",
             "| Comparison | Complete blocks | Estimate | Two-sided 95% CI | One-sided 95% upper |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for key, row in estimates.items():
        ci = row["two_sided_ci95_percent"]
        estimate = row["estimate_percent"]
        upper = row["upper95_percent"]
        cells = [f"{estimate:.2f}" if estimate is not None else "Unavailable",
                 f"[{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "Unavailable",
                 f"{upper:.2f}" if upper is not None else "Unavailable"]
        lines.append(f"| {key} | {row['n']} | " + " | ".join(cells) + " |")
    lines += ["", "Effects are percentages against each quartet’s OFF arms. The matched difference is DEFAULT minus DEFAULT without DNS, in percentage points.",
              "Packet and NFS counters cover the whole guest or client mount during the fenced scientific window.",
              "The NFS endpoint is white-lion-mgmt at 10.0.1.155. The platform record retains each client route. Its physical Nova placement was unavailable to this watcher."]
    (DEST / "summary.md").write_text("\n".join(lines) + "\n")
    for name in ("platform-verified", "stage-revised", "reservation-reserve", "reservation-release",
                 "reservation-reserve-r2", "reservation-release-r2", "storage-recovery"):
        path = WORK / f"{name}.log"
        if path.is_file():
            (DEST / f"{name}.log.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    campaign.save(DEST / "receipt.json", dict(timed_arms=len(rows), files_sha256={
        str(path.relative_to(DEST)): campaign.sha(path) for path in sorted(DEST.rglob("*")) if path.is_file()}))


def run(*, resume: bool = False) -> None:
    d3 = campaign.prior.DEST.parent / "d3_noaa" / "frozen.json"
    fixture = campaign.load(d3)
    if campaign.sha(campaign.prior.WORK / "workload-d31.tar.gz") != fixture["package_sha256"]:
        raise ValueError("the D3 workload package differs")
    bound = campaign.binding()
    frozen = campaign.load(FINGERPRINT)
    check = partial(placement, frozen=frozen)
    first = campaign.prior.live_layout(f"probe-{time.time_ns()}", campaign.LAYOUT)
    check(first)
    (WORK / "platform").mkdir(exist_ok=True)
    if not resume:
        launch(WORKERS, "isc_t6_platform.yml", {}, "platform-verified")
    inventory = {host: campaign.load(WORK / "platform" / f"{host}.json") for host in WORKERS}
    for host, platform in inventory.items():
        if (platform["host"] != host or not platform["cpu_models"] or not platform["microcode"]
                or not platform["vulnerabilities"] or platform["nfs_server_address"] != "10.0.1.155"):
            raise ValueError(f"{host}: incomplete CPU or NFS platform record")
        platform["nova"] = first["hosts"][host]
    route, = inventory[NODE]["nfs_route"]
    plan = schedule(fixture["units"])
    if not resume:
        DEST.mkdir()
        campaign.save(DEST / "platform.json", dict(hosts=inventory, nova_layout=first,
                      nfs_endpoint=dict(host="white-lion-mgmt", address="10.0.1.155", location_source="FlexCluster cluster.yml")))
    pin = dict(rows=plan, design_sha256=campaign.sha(STAGE / "t6_dns_design.md"),
               fixture_sha256=fixture["package_sha256"], package_manifest_sha256=fixture["manifest_sha256"],
               platform_sha256=campaign.sha(DEST / "platform.json"),
               platform_fingerprint_sha256=campaign.sha(FINGERPRINT), release_sha256=bound["release_sha256"])
    passed_pilots = []
    pending = tuple(enumerate(("off", *PROFILES), 1))
    suffix = ""
    if resume:
        receipt = campaign.load(DEST / "receipt.json")
        if (campaign.load(DEST / "frozen.json") != pin or receipt["timed_arms"] != 0
                or any((DEST / "runs").glob("*.json.gz"))
                or any(campaign.sha(DEST / path) != digest for path, digest in receipt["files_sha256"].items())):
            raise ValueError("cannot resume a changed T6 plan or replace any timed arm")
        for index, mode in pending:
            raw = (DEST / "pilots" / f"pilot-b208-t6-{index}.json.gz").read_bytes()
            row = json.loads(gzip.decompress(raw))
            if row["mode"] != mode or (index < 3 and row["diagnostics"]):
                raise ValueError("the completed T6 pilots did not verify")
            if index < 3:
                passed_pilots.append(row)
        errors = row["hosts"][LOGIN]["terminal"]["errors"]
        if row["ordinary"].get("job") or "process segmented recording readiness failed" not in {e["detail"] for e in errors}:
            raise ValueError("the failed DNS-disabled pilot differs from the pre-submission storage failure")
        recovery = DEST / "qualification-interruption"
        recovery.mkdir()
        for name in ("results.json", "summary.md", "receipt.json"):
            (DEST / name).rename(recovery / name)
        campaign.save(recovery / "diagnosis.json", dict(slot=row["slot"], job_id=None,
                      reason="login local spool fell below the 1 GiB reserve", initial_available="980 MiB",
                      recording_error="physical local storage reserve reached before recording",
                      fresh_layout=first, retry_slot="pilot-b208-t6-3-r2"))
        pending = ((3, "default-minus-dns"),)
        suffix = "-r2"
    else:
        campaign.save(DEST / "frozen.json", pin)
        launch(HOSTS, "isc_e2b_scoped.yml", dict(action="stage", stage="/var/tmp/isc-t6-tools-v02"), "stage-revised")
    rows = []
    launch((LOGIN,), "isc_d3_reservation.yml", dict(d3_action="reserve", d3_t6=True, d3_minutes=720), "reservation-reserve" + suffix)
    try:
        pilots = passed_pilots + [measure(dict(slot=f"pilot-b208-t6-{i}{suffix}", route="noaa", t6_node=NODE, kind="pilot",
                              units=25_000, mode=mode), check, route["dev"])
                  for i, mode in pending]
        if any(row["diagnostics"] for row in pilots):
            raise RuntimeError("T6 science, platform, or capture pilot failed")
        bands = calibrate(pilots)
        campaign.save(DEST / "pilot-bands.json", dict(hosts=bands))
        for spec in plan:
            rows.append(measure(dict(spec, bands=bands if spec["mode"] == "off" else {}), check, route["dev"]))
    finally:
        try:
            launch((LOGIN,), "isc_d3_reservation.yml", dict(d3_action="release", d3_t6=True), "reservation-release" + suffix)
        finally:
            summarize(rows, plan)


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--resume-qualification"]):
        raise SystemExit("usage: isc_t6_campaign [--resume-qualification]")
    run(resume=bool(sys.argv[1:]))
