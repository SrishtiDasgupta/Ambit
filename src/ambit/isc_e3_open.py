"""Qualify and run the prescribed E3b OFF/DEFAULT open-rate pairs."""
from __future__ import annotations

import argparse
from collections import defaultdict
from functools import partial
import gzip
import json
from pathlib import Path
import time

from . import isc_e2b_scoped as operator
from .isc_e3_open_site import RATE, RATE_TOLERANCE, MAX_SYNC_RTT_NS, MAX_RELATIVE_DRIFT_PPM, MIN_COMMON_SECONDS
from .isc_e3_scaling import ASSIGNMENTS, DEST as SCALING, placement
from .isc_e3_qualify import COHORT, DEST as QUALIFICATION, LOGIN, PLAYBOOK, ROOT, WORKERS

DEST = SCALING.parent / "e3b_open_rate"
FINGERPRINT = SCALING / "platform-fingerprint.json"
FIXTURE = ROOT / "open-fixture"
STAGE = "/var/tmp/isc-e3-open-tools-v01"
LOSS_FIELDS = {"ring_reservation_failures", "abi_records_rejected", "userspace_write_failures",
               "runtime_failures", "pending_misses", "pending_update_failures", "stdout_dropped",
               "events_lost", "pending_map_update_failures", "incomplete_events", "identity_read_failures",
               "sender_witness_misses", "sender_witness_conflicts", "sender_payload_mismatches"}


def schedule(assignments: list[dict], hashes: dict[str, str]) -> list[dict]:
    rows = []
    groups = defaultdict(list)
    for assigned in assignments:
        nodes, pair, member = (assigned[key] for key in ("nodes", "pair", "member"))
        if nodes not in (1, 2, 4, 8) or pair not in (1, 2) or assigned["offered_per_node_per_second"] != RATE:
            raise ValueError("unapproved E3b cell")
        row = dict(assigned, slot=f"arm-b208-e3b-{nodes}-{pair}-{member}", kind="open-rate",
                   route="open-rate", e3_nodes=list(WORKERS[:nodes]), ranks_per_node=1, units=RATE,
                   fixture_hashes=hashes)
        rows.append(row)
        groups[nodes, pair].append((member, assigned["mode"]))
    if len(rows) != 16 or len(groups) != 8 or any(
            rows != ([(1, "off"), (2, "default")] if pair == 1 else [(1, "default"), (2, "off")])
            for (_, pair), rows in groups.items()):
        raise ValueError("the E3b design is not the prescribed opposite-order pairs")
    return rows


def loss_report(row: dict) -> list[dict]:
    issues = []
    if row["mode"] == "off":
        return issues
    for host, capture in row["hosts"].items():
        terminal = capture["terminal"]
        codes = terminal.get("collector_exit_codes", {})
        native = row.get("native_evidence", {}).get(host, {})
        end = native.get("native_terminal", {})
        for channel in sorted(operator.DEFAULT_CHANNELS):
            counters = end.get(channel)
            if (not counters or codes.get(channel) != 0
                    or any(counters.get(field, 0) for field in LOSS_FIELDS)
                    or counters.get("runtime_status", 0) != 0
                    or counters.get("disposition", "clean") != "clean"
                    or counters.get("status", "stopped") != "stopped"
                    or counters.get("error_code") not in (None, 0)):
                issues.append(dict(host=host, channel=channel, issue="native loss or closure failed",
                                   exit_code=codes.get(channel), terminal=counters))
        output = terminal.get("filesystem_output_health") or {}
        if output.get("clean") is not True:
            issues.append(dict(host=host, channel="filesystem", issue="writer failed", output=output))
        if host == LOGIN:
            continue
        found = native.get("source", {}).get("observed")
        expected = row["ordinary"]["science"]["by_host"][host]
        if found != {key: expected[key] for key in ("present", "missing")} | {"unexpected": 0}:
            issues.append(dict(host=host, channel="filesystem", issue="opens differ from independent witness",
                               observed=found, expected=expected))
    return issues


def stage() -> None:
    FIXTURE.mkdir(exist_ok=True)
    tag = time.time_ns()
    if operator.launch((LOGIN, *WORKERS), PLAYBOOK / "isc_e2b_scoped.yml",
                       dict(action="stage", e3_experiment=True, e3_open_workload=True, stage=STAGE),
                       FIXTURE / f"stage-{tag}.log"):
        raise RuntimeError(f"E3b staging failed; see {FIXTURE / f'stage-{tag}.log'}")


def run(*, staged: bool = False) -> None:
    e3a = operator.load(SCALING / "receipt.json")
    seal = operator.load(QUALIFICATION / "receipt.json")
    if (e3a["attempted"] != 60 or not seal["passed"]
            or any(operator.sha(QUALIFICATION / name) != checksum for name, checksum in seal["files_sha256"].items())):
        raise ValueError("E3a completion and verified eight-node F2 qualification are required")
    frozen = operator.load(FINGERPRINT)
    if frozen["release_sha256"] != operator.sha(operator.F2):
        raise ValueError("F2 release pin has changed")
    if not staged:
        stage()
    hashes = {host: operator.load(FIXTURE / f"{host}.json")["sha256"] for host in (LOGIN, *WORKERS)}
    plan = schedule(operator.load(ASSIGNMENTS)["e3_open_rate"], hashes)
    pilots = [
        dict(plan[0], e3_nodes=list(WORKERS), nodes=8, slot="pilot-b208-e3b-8-off-r2", kind="qualification"),
        dict(plan[1], slot="pilot-b208-e3b-1-on", kind="qualification"),
    ]
    tag = time.time_ns()
    state = DEST
    state.mkdir(parents=True, exist_ok=True)
    (state / "runs").mkdir(exist_ok=True)
    (state / "pilots").mkdir(exist_ok=True)
    pinned = dict(release_sha256=operator.sha(operator.F2), fingerprint_sha256=operator.sha(FINGERPRINT),
                  fixture_binary_sha256=hashes, source_sha256={name: operator.sha(Path("src/ambit") / name) for name in
                  ("isc_e3_open_rate.c", "isc_e3_open_site.py", "isc_e3_open.py")},
                  offered_per_node_per_second=RATE, rate_tolerance_fraction=RATE_TOLERANCE,
                  max_clock_round_trip_ns=MAX_SYNC_RTT_NS, max_relative_clock_drift_ppm=MAX_RELATIVE_DRIFT_PPM,
                  min_common_seconds=MIN_COMMON_SECONDS, arms=plan, pilots=pilots)
    freeze = state / "frozen.json"
    if freeze.is_file() and operator.load(freeze) != pinned:
        raise ValueError("the current E3b design differs from the frozen schedule")
    if not freeze.is_file():
        operator.save(freeze, pinned)
    verify = partial(placement, frozen=frozen)
    verify(operator.prior.live_layout(f"probe-{tag}", ROOT, expected_hosts=COHORT))

    def reservation(action: str) -> None:
        if operator.launch((LOGIN,), PLAYBOOK / "isc_e3_reservation.yml", dict(e3_reservation_action=action),
                           FIXTURE / f"reservation-{tag}-{action}.log"):
            raise RuntimeError(f"E3b reservation {action} failed")

    def execute(spec: dict, directory: Path) -> dict:
        path = directory / (spec["slot"] + ".json.gz")
        if path.is_file():
            return json.loads(gzip.decompress(path.read_bytes()))
        row = operator.arm(spec, FINGERPRINT, placement_check=verify)
        if not row["diagnostics"]:
            row["diagnostics"].extend(loss_report(row))
        path.write_bytes(gzip.compress((json.dumps(row, sort_keys=True, allow_nan=False) + "\n").encode(), mtime=0))
        print(row["slot"], row.get("ordinary", {}).get("job"),
              str(row["diagnostics"])[:1000] if row["diagnostics"] else "passed", flush=True)
        if not row.get("layout_after") or set(row["hosts"]) != {LOGIN, *spec["e3_nodes"]}:
            raise RuntimeError(f"reconcile capture and placement before advancing from {row['slot']}")
        verify(row["layout_after"])
        return row

    rows = []
    reservation("reserve")
    try:
        for pilot in pilots:
            row = execute(pilot, state / "pilots")
            if row["diagnostics"]:
                raise RuntimeError(f"E3b qualification failed at {pilot['slot']}")
        for spec in plan:
            rows.append(execute(spec, state / "runs"))
    finally:
        try:
            reservation("release")
        finally:
            lines = ["# E3b Simultaneous open rate", "",
                     f"Recorded {len(rows)} of {len(plan)} measured arms.",
                     "Qualification arms are stored separately and excluded.",
                     "", "| Nodes | Pair | Mode | Job | Min opens/s per node | Result |",
                     "| ---: | ---: | --- | --- | ---: | --- |"]
            for row in rows:
                ordinary = row["ordinary"]
                rates = ordinary.get("science", {}).get("by_host", {})
                rate = min((node["opens_per_second"] for node in rates.values()), default=None)
                lines.append(f"| {row['nodes']} | {row['pair']} | {row['mode']} | {ordinary.get('job') or '—'} "
                             f"| {round(rate) if rate is not None else '—'} | "
                             f"{'Failed; see retained diagnostics' if row['diagnostics'] else 'Passed'} |")
            (state / "summary.md").write_text("\n".join(lines) + "\n")
            receipt = dict(assigned=len(plan), attempted=len(rows), passed=sum(not row["diagnostics"] for row in rows),
                           files_sha256={str(path.relative_to(state)): operator.sha(path) for path in sorted(state.rglob("*"))
                                         if path.is_file() and path != state / "receipt.json"})
            temporary = state / f"receipt-{tag}.json"
            operator.save(temporary, receipt)
            temporary.replace(state / "receipt.json")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--staged", action="store_true")
    args = cli.parse_args()
    run(staged=args.staged)
