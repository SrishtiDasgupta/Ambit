"""Verify RF914 arm evidence and report descriptive paired slowdown."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from .isc_scenario_stage_b_recheck import captures
from .study_history_noaa import life_sources, worker_socket_records
from .study_observer_overhead import analyze
from .worker_profile_replay import _native_notices, _rank_process_intervals

DESIGN = Path("docs/ambit/isc_observer_overhead_v1.json")
DESIGN_SHA = "54da19ff1224119c4dce6fd8a6cb4ae0e617933544c63ea470bb660b378044bf"
TEMP = Path("temp")


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def load_design() -> dict:
    data = DESIGN.read_bytes()
    if sha256(data).hexdigest() != DESIGN_SHA:
        raise ValueError("the overhead design differs from its frozen pin")
    return json.loads(data)


def check_window(window: dict, hosts: set[str], now: datetime) -> None:
    start = datetime.fromisoformat(window["start"])
    stop = datetime.fromisoformat(window["end"])
    if (window["operator_confirmed"] is not True or set(window["hosts"]) != hosts
            or not window["authority"] or not start <= now < stop):
        raise ValueError("an operator-confirmed exclusive window is required")


def verify_state(design: dict, baseline: dict, observation: dict) -> dict[str, bool]:
    hosts = set(design["hosts"])
    index = {row["host"]: row for row in baseline["hosts"]}
    actual = {row["host"]: row for row in observation["hosts"]}
    if (len(baseline["hosts"]) != len(hosts) or len(observation["hosts"]) != len(hosts)
            or set(actual) != hosts or set(index) != hosts or observation["scheduler_snapshot"]):
        raise ValueError("unexpected White Lion host scope or a non-empty queue")
    result = {}
    for host in sorted(hosts):
        pins, row, earlier = design["host_releases"][host], actual[host], index[host]
        result[host] = (
            row["release"] == [pins["release"]] and row["runtime_sha256"] == pins["runtime_sha256"]
            and row["policy_stack_sha256"] == design["deployment_pins"]["/etc/slurm/flexcluster-ambit.plugstack.conf"]
            and row["stack_sha256"] == earlier["stack_sha256"]
            and not row["receiver_present"] and not row["owner_present"]
        )
    return result


def native_rank_check(ordinary: dict, observer: Path, hosts: set[str]) -> list[dict]:
    begins = ordinary.get("science_begins", [])
    ends = {row["rank"]: row for row in ordinary.get("science_ends", [])}
    checks = []
    for host in sorted(hosts - {"white-lion-login"}):
        if not (observer / "sealed-inputs" / f"{host}.json").is_file():
            continue
        _, data, _, receipt = captures(observer, host)
        binding, _, lifecycle, executions = life_sources(data)
        notices = _native_notices(data["notices.jsonl"], host, binding["boot_id"])
        intervals, _ = _rank_process_intervals(lifecycle, executions, notices)
        coverage = receipt["replay"]["native_source_audit"]["sources"]
        for marker in (row for row in begins if row["host"] == host and row["rank"] in ends):
            rank = marker["rank"]
            begin, end = marker["process_begin"], ends[rank]["process_end"]
            pid = begin["pid"]
            start, stop = begin["observed_boottime_ns"], end["observed_boottime_ns"]
            task = (int(ordinary["job"]), 0, rank)
            if (begin["boot_id"] != binding["boot_id"] or end["boot_id"] != binding["boot_id"]
                    or end["pid"] != pid or str(task[0]) != marker["job_id"]
                    or not any(lo <= start <= stop <= hi and key == task for lo, hi, key in intervals[pid])):
                continue
            connects = [number for number, item in worker_socket_records(data, "network-connect", pid)
                        if start <= item.entry_boot_ns <= item.exit_boot_ns <= stop
                        and item.operation.value == "connect" and item.remote_endpoint
                        and item.remote_endpoint.address == b"127.0.0.1" and item.remote_endpoint.port == 18380]
            checks.append(dict(host=host, job=str(task[0]), step=0, rank=rank,
                               connect_ordinals=connects, connect_scope=coverage["network-connect"]["status"]))
    return checks


def arm_attempt(arm: dict, design: dict, baseline: dict, temp: Path) -> dict | None:
    root = temp / arm["id"]
    if not root.exists():
        return None
    number = arm["id"][-2:]
    source = root / "ordinary/ordinary.json"
    ordinary = load(source) if source.is_file() else {}
    snapshots = {}
    for key in ("before", "after"):
        path = temp / f"isc-overhead-preflight-c-h{number}-{key}.json"
        snapshots[key] = verify_state(design, baseline, load(path)) if path.is_file() else {}
    hosts = design["hosts"]
    state = {host: "OFF" for host, good in snapshots["before"].items() if good}
    metrics = {}
    native_checks = None
    if arm["mode"] == "ON":
        state = {}
        observer = temp / f"ambit-worker-profiles-noaa-oh{number}"
        label = f"worker-profiles-noaa-oh{number}"
        for host in hosts:
            check = observer / f"observer-check-{host}.json"
            audit_path = temp / f"obs-audit-{label}-{host}.json"
            activation = temp / f"obs-live-{label}-{host}.json"
            if not all(path.is_file() for path in (check, audit_path, activation)):
                continue
            check_data, audit, activation_data = map(load, (check, audit_path, activation))
            terminal = audit["capture_terminal"]
            if (check_data["rc"] == 0 and activation_data["activation"]["rc"] == 0
                    and audit["release_id"] == design["host_releases"][host]["release"]
                    and terminal["raw_sources_finalized"] and terminal["stop_reason"] == "requested"
                    and not terminal["errors"]):
                state[host] = "ON"
            export = observer / "sealed-inputs" / f"{host}.json"
            metrics[host] = dict(
                collector_cpu_seconds=None, collector_peak_rss_bytes=None,
                transport_archive_bytes=load(export)["archive"]["bytes"] if export.is_file() else None,
                streams=terminal["storage"]["streams"],
                source_health=load(export)["replay"]["native_source_audit"]["sources"] if export.is_file() else None,
            )
        native_checks = native_rank_check(ordinary, observer, set(hosts))
    job = ordinary.get("job")
    science = ordinary.get("science", {})
    routes = ordinary.get("sources", {})
    approved = {day: "staged" if day in design["login_fetch_dates"] else "project" for day in design["eight_dates"]}
    workers, views = ordinary.get("workers", []), ordinary.get("views", [])
    observed_routes = {day: route for worker in workers for day, route in worker.get("input_sources", {}).items()}
    targets = set(hosts) - {"white-lion-login"}
    placement = Counter(worker["host"] for worker in workers)
    days = science.get("days", [])
    preparation = ordinary.get("preparation", {}).get("inputs", [])
    scheduler = [line.split("|") for line in ordinary.get("accounting", {}).get("stdout", "").splitlines()]
    steps = [line for line in scheduler if line[0] == f"{job}.0"]
    accepted = [line for line in scheduler if job and line[0] == job and line[1] == "COMPLETED"]
    route_ok = (routes == observed_routes == approved and len(days) == 8
                and placement == dict.fromkeys(targets, design["worker_ranks_per_host"])
                and {item["date"]: item["origin"] for item in preparation}
                == dict.fromkeys(design["login_fetch_dates"], "archive")
                and len(steps) == 1 and steps[0][1] == "COMPLETED" and steps[0][3] == "8")
    if native_checks is not None and any(row["connect_ordinals"] for row in native_checks):
        route_ok = False
    policy_ok = (len(views) == 8 and {item["rank"] for item in views} == set(range(8))
                 and all(item.get("mode") == design["worker_archive_policy"] and not item.get("error")
                         for item in views))
    queue = None
    if len(accepted) == 1 and len(accepted[0]) >= 8:
        try:
            queue = (datetime.fromisoformat(accepted[0][6]) - datetime.fromisoformat(accepted[0][5])).total_seconds()
        except ValueError:
            pass
    total_start, total_stop = ordinary.get("started_ns"), ordinary.get("job_terminal_ns")
    total_minus_queue = ((total_stop - total_start) / 1e9 - queue
                         if queue is not None and total_start is not None and total_stop is not None else None)
    return dict(id=arm["id"], job=job, accepted_jobs=[job] if len(accepted) == 1 else [],
                timer=ordinary.get("timer"), route=design["route"], route_verified=route_ok,
                science=science.get("scientific_result"), policy_verified=policy_ok,
                stage=design["stage"], mode=arm["mode"], state=state,
                restored=snapshots["after"], queue_seconds=queue,
                workflow_excluding_queue_seconds=total_minus_queue, collector_metrics=metrics,
                ordinary=ordinary, native_science_ranks=native_checks)


def summarize(design: dict, attempts: list[dict]) -> tuple[dict, str]:
    result = analyze(design, attempts)
    observed = [pair["percent"] for pair in result["pairs"] if pair["valid"]]
    result["uncertainty"] = {
        "valid_pairs": len(observed), "mean_percent": mean(observed) if observed else None,
        "observed_range_percent": [min(observed), max(observed)] if len(observed) == 2 else None,
    }
    out = ["# RF914 observer overhead", "",
           "Primary duration is scientific-step wall time including launch. Both modes retain the passive SPANK hook and site enforcement.",
           "", "| Arm | Mode | Job | Status | Step wall time (s) |",
           "| --- | --- | --- | --- | ---: |"]
    for row in result["arms"]:
        seconds = f"{row['elapsed_ns'] / 1e9:.6f}" if row["elapsed_ns"] is not None else "—"
        out.append(f"| {row['id']} | {row['mode']} | {row.get('job') or '—'} | {row['status']} | {seconds} |")
    out.extend([
           "", "| Pair | Order | ON (s) | OFF (s) | ON − OFF (s) | Slowdown (%) |",
           "| --- | --- | ---: | ---: | ---: | ---: |"])
    for row in result["pairs"]:
        values = [f"{row[key] / 1e9:.6f}" if row[key] is not None else "—"
                  for key in ("on_ns", "off_ns", "difference_ns")]
        percent = f"{row['percent']:+.3f}" if row["percent"] is not None else "—"
        out.append(f"| {row['pair']} | {' → '.join(row['order'])} | {' | '.join(values)} | {percent} |")
    spread = result["uncertainty"]["observed_range_percent"]
    if spread:
        out.extend(("", f"Across two matched pairs the mean observed slowdown was "
                    f"{mean(observed):+.3f}% and the observed range was {spread[0]:+.3f}% to {spread[1]:+.3f}%. "
                    "Two pairs describe the spread on this route and placement."))
    elif not observed:
        out.extend(("", "No valid pair recorded. Application slowdown and its uncertainty are unavailable."))
    out.extend(("", "CPU and peak RSS are unavailable when absent from the capture receipts.", ""))
    return result, "\n".join(out)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("window", "state", "report"))
    cli.add_argument("input", type=Path)
    cli.add_argument("comparison", nargs="?", type=Path)
    args = cli.parse_args()
    design = load_design()
    if args.action == "window":
        check_window(load(args.input), set(design["hosts"]), datetime.now(timezone.utc))
    elif args.action == "state":
        if args.comparison is None or not all(verify_state(design, load(args.input), load(args.comparison)).values()):
            raise ValueError("the passive hook, site policy, collector absence or predecessor differs")
    else:
        baseline = load(args.comparison) if args.comparison else {}
        attempts = [row for arm in design["arms"] if (row := arm_attempt(arm, design, baseline, TEMP)) is not None]
        result, table = summarize(design, attempts)
        args.input.mkdir(exist_ok=True, parents=True)
        for name, value in (("results.json", result), ("arm_receipts.json", attempts)):
            (args.input / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
        (args.input / "summary.md").write_text(table)


if __name__ == "__main__":
    main()
