"""Attribute the GR4J forcing access window in a sealed three-source diagnostic."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .common_agent_terminal import save_record
from .ensemble_controls import ARCHIVE_ADAPTER
from .ensemble_replay import NODE, bind_worker, host_archive_available, ordinary, pin, read, replay
from .ensemble_science import OBJECT
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY
from .seeded_heat_replay import NETWORK_STREAMS, verified_file_archive_sources
from .study_history_noaa import image_proxy_operations, worker_channels, worker_socket_records
from .trajectory_replay import file_host
from .worker_profile_replay import _verified_members

CHANNELS = ("network-connect", "network-transfer")


def scoped_input_traffic(pid: int, cgroup: int, window: list[int], connects, transfers, *,
                         connect_complete: bool, transfer_complete: bool) -> dict:
    """Count timestamp- and socket-matched kernel returns at the worker's local proxy."""
    start, stop = window
    operations = image_proxy_operations(pid, cgroup, start, stop, connects, transfers, strict=True)

    def quantity(count: int, complete: bool) -> dict:
        return {"observed": count, "exact": count if complete else None}

    result = {"connects": quantity(len(operations), connect_complete), "operations": operations}
    exact_transfer = connect_complete and (transfer_complete or not operations)
    for direction in ("send", "receive"):
        rows = [row for op in operations for row in op["transfer_records"] if row["direction"] == direction]
        result[direction + "_events"] = quantity(len(rows), exact_transfer)
        result[direction + "_bytes"] = quantity(sum(row["bytes"] for row in rows), exact_transfer)
    return result


def input_window(job: dict, boot: str) -> list[int] | None:
    ranks = job.get("native_ranks", [])
    if len(ranks) != 1 or ranks[0].get("unresolved") or "scientific_interval" not in job:
        return None
    rank = ranks[0]
    begin = job["application_input_begin"]
    result = job["application_input_result"]
    if (not begin or any(result.get(key) != value for key, value in begin.items())
            or (begin.get("source"), begin.get("job"), begin.get("step"), begin.get("rank")) != (
                job["source"], job["job"], "0", 0)):
        return None
    first, last = result.get("begin", {}), result.get("end", {})
    process = (NODE, boot, rank["pid"], first.get("start_ticks"))
    if (type(process[-1]) is not int or rank["process_lifetime"]["boot_id"] != boot
            or any(tuple(record.get(key) for key in ("host", "boot_id", "pid", "start_ticks")) != process
                   for record in (first, last))):
        return None
    start, end = job["scientific_interval"]
    window = [first.get("observed_boottime_ns"), last.get("observed_boottime_ns")]
    if all(type(t) is int for t in window) and start <= window[0] < window[1] <= end:
        return window
    return None


def bind_traffic(root: Path, rows: list[dict]) -> dict:
    """Attach qualified forcing-window traffic to each independently identified job."""
    sealed = root / "sealed-inputs"
    if not host_archive_available(root, NODE):
        return {"source_coverage": {key: {"complete": False, "reason": "worker archive or custody record missing"}
                                    for key in CHANNELS}}
    receipt = read(sealed / (NODE + ".json"))
    raw, pins = _verified_members(sealed / (NODE + ".tar.gz"), receipt, root.name.removeprefix("ambit-"))
    terminal = json.loads(raw["capture-terminal.json"])
    binding = json.loads(raw["capture-binding.json"])
    if terminal != receipt["audit"]["capture_terminal"] or binding["boot_id"] != terminal["boot_id"]:
        raise ValueError("native terminal and worker capture identities disagree")
    replay_receipt = receipt["replay"]
    health = replay_receipt["native_source_audit"]["sources"]
    verified = verified_file_archive_sources(raw, receipt, streams=NETWORK_STREAMS)
    complete = worker_channels(terminal, health, replay_receipt["sources"], verified)
    for case in rows:
        for job in case["jobs"]:
            window = input_window(job, binding["boot_id"])
            traffic, identity = None, None
            if window is not None:
                rank, = job["native_ranks"]
                pid = rank["pid"]
                records = [worker_socket_records(raw, source, pid)
                           if all(source + "/" + key in raw for key in ("events.raw", "context.jsonl"))
                           else () for source in CHANNELS]
                identity = {key: rank[key] for key in ("pid", "host", "step", "rank", "cgroup_id",
                                                       "notice_record", "exec_record", "process_lifetime")}
                traffic = scoped_input_traffic(pid, rank["cgroup_id"], window, *records,
                                               connect_complete=CHANNELS[0] in complete,
                                               transfer_complete=CHANNELS[1] in complete)
            job["forcing_native"] = dict(window=window, process=identity, traffic=traffic)
    return dict(observer_receipt_sha256=pin(sealed / (NODE + ".json")), worker_archive_sha256=receipt["archive"]["sha256"],
                stream_pins={key: pins.get(key + "/events.raw") for key in CHANNELS}, boot_id=binding["boot_id"],
                source_coverage={key: dict(complete=key in complete, health=health.get(key)) for key in CHANNELS})


def acquisition(job: dict, forcing_sha256: str, forcing_bytes: int) -> dict:
    """Keep the checked response distinct from loopback traffic and member completion."""
    witness = job.get("forcing_native", {})
    window = witness.get("window")
    receipt = job["application_input_result"]
    if job["source"] != OBJECT:
        return dict(state="inapplicable", members=[])
    if not window:
        return dict(state="unresolved", members=[])
    if receipt.get("outcome") == "failed":
        return dict(state="refused" if job["proxy_refusal_verified"] else "failed", members=[])
    if (receipt.get("outcome"), receipt.get("response_url"), receipt.get("http_status"),
            receipt.get("proxy"), receipt.get("sha256"), receipt.get("bytes")) != (
            "verified", OBJECT, 200, FLEXCLUSTER_EGRESS_PROXY, forcing_sha256, forcing_bytes):
        return dict(state="unresolved", members=[])
    begin = receipt["begin"]
    members = []
    for attempt in job["attempts"]:
        entry = attempt["begin"]
        process = entry.get("process") or {}
        t = process.get("observed_boottime_ns")
        if (attempt.get("native_verified") and attempt["member"] in job["intended"]
                and (entry.get("member"), entry.get("job"), entry.get("step"), entry.get("source"),
                     entry.get("forcing_sha256")) ==
                (attempt["member"], job["job"], "0", OBJECT, forcing_sha256)
                and type(t) is int and t >= window[1]
                and all(process.get(k) == begin[k] for k in ("host", "boot_id", "pid", "start_ticks"))):
            members.append(attempt["member"])
    return dict(state="success", members=sorted(members), bytes=forcing_bytes, sha256=forcing_sha256)


def verify(root: Path) -> dict:
    plan = read(root / "plan.json")
    if plan.get("adapter_revision") != ARCHIVE_ADAPTER:
        raise ValueError("the native diagnostic requires the three-source adapter")
    fixed = replay(root, include_native=False)
    rows = fixed["cases"]
    if (root / "agent-records.tar.gz").exists():
        truth = read(root.parent / "ambit-ensemble-fixture-001/private-reference.json")
        rows.append(ordinary(root, dict(plan["agent_assignment"], case="agent"), plan, truth, live=True))
    bind_worker(root, rows, file_host(root, NODE, plan))
    source_metadata = bind_traffic(root, rows)
    signals = []
    for case in rows:
        jobs = []
        for job in case["jobs"]:
            witness = job.get("forcing_native", {})
            window, identity, traffic = (witness.get(k) for k in ("window", "process", "traffic"))
            result = job["application_input_result"]
            archive_route = job["source"] == OBJECT
            file_events = [event for event in job.get("opens", []) if event["result"] >= 0
                           and event["verified_backing"] and not event["write"]]
            witnessed_members = sorted(attempt["member"] for attempt in job["attempts"]
                                       if attempt.get("native_verified") and attempt["identity"]
                                       and attempt["verdict"]["passed"])
            positive_proxy = bool(traffic and (traffic["receive_bytes"]["observed"] > 0))
            file_supported = bool(traffic and job.get("covered") and len(file_events) == 1
                                  and traffic["connects"]["exact"] == 0)
            route_verified = positive_proxy if archive_route else file_supported
            jobs.append(dict(job=job["job"], source=job["source"], science_members=witnessed_members,
                             requested_group=job["intended"], state=job["scheduler_state"],
                             process=identity, input_window=window, traffic=traffic, file_opens=file_events,
                             input_result=result,
                             application_members=[job["receipt_prefix"] + "work/" + name for name in
                                                  ("forcing-access-begin.json", "forcing-access.json")],
                             proxy_refusal=job["proxy_refusal_verified"],
                             route_verified=route_verified,
                             scope="same ranked process in the forcing-access marker window at the worker loopback proxy"))
        signals.append(dict(case=case["case"], profile=case["profile"], science=case["science"],
                            ordinary_archive_sha256=case.get("archive_sha256"),
                            fixed_input_check=case.get("fixed_input_check"), jobs=jobs))
    fixed_rows = [case for case in signals if case["case"] != "agent"]
    passed = all(case["fixed_input_check"] and case["jobs"] and all(
        job["route_verified"] and (job["proxy_refusal"] or set(job["science_members"]) == set(job["requested_group"]))
        for job in case["jobs"]) for case in fixed_rows)
    return dict(schema="ambit.ensemble-archive-native-diagnostic/v1", plan_sha256=pin(root / "plan.json"),
                **source_metadata, passed=passed, cases=signals)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.root)
    save_record(args.output, result)
    print(json.dumps({row["case"]: [job["route_verified"] for job in row["jobs"]]
                      for row in result["cases"]}, sort_keys=True))
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
