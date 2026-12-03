"""Replay NOAA block 01 from each scientific start to the independently observed rank process exit."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from src.ambit.attributed_journal import archive_members
from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from src.ambit.noaa_oisst_worker_profile_replay import _file_name, _proxy_operations, _source_windows
from src.ambit.schemas.process_sensor_records import ExitEvent, ProcessLifecycleEvent
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
from src.ambit.study_population import read_pinned
from src.ambit.worker_profile_replay import _fixed_records, _native_notices, _rank_process_intervals, _verified_members


def bound_exit(pid: int, start: int, task: tuple, argv: tuple, execs: list, intervals: dict,
               exits: dict) -> tuple:
    matches = [(exe, end, exits[pid, exe.cgroup_id, end])
               for birth, end, rank in intervals.get(pid, ()) if rank == task
               for exe in execs if exe.tgid == pid and exe.observed_argv == argv
               and birth <= exe.boot_ns <= start < end and (pid, exe.cgroup_id, end) in exits]
    if len(matches) != 1:
        raise ValueError(f"No unique exec and kernel exit for {task}")
    exe, end, _ = matches[0]
    if any(e.tgid == pid and exe.boot_ns < e.boot_ns < end for e in execs):
        raise ValueError(f"Worker executable changed for {task}")
    return matches[0]


def read_trial(evidence: Path, sources: dict, trial: dict) -> list[dict]:
    run = trial["id"].split("/")[0]
    def pinned(name):
        path = f"{run}/{name}"
        return read_pinned(evidence, path, sources[path])

    case = json.loads(pinned("campaign-replay.json"))["cases"]["agent"]
    job, = case["jobs"]
    members = archive_members(pinned("agent-records.tar.gz"))
    call, = [c for c in case["calls"] if c["call_id"] == job["terminal_call"] and c.get("job_id") == job["job_id"]]
    folder = call["source"] + "work/"
    plan = json.loads(members[call["source"] + "slurm/input-plan.json"])
    command = job["launch"]["worker"]
    argv = tuple(s.encode() for s in command[command.index("/usr/bin/python3"):])
    starts = [json.loads(members[f"{folder}science-begin-{r}.json"]) for r in range(job["rank_count"])]
    result = []
    for host, host_replay in case["hosts"].items():
        receipt = json.loads(pinned(f"sealed-inputs/{host}.json"))
        data, pins = _verified_members(evidence/run/"sealed-inputs"/f"{host}.tar.gz", receipt, run.removeprefix("ambit-"))
        binding = json.loads(data["capture-binding.json"])
        terminal = json.loads(data["capture-terminal.json"])
        if (binding["source_host"] != host or binding["boot_id"] != terminal["boot_id"]
                or binding["session_id"] != terminal["session_id"] or not terminal["raw_sources_finalized"]
                or not terminal["storage"]["archive_publication_complete_for_closed_streams"] or terminal["storage"]["errors"]
                or any(host_replay["health"][k]["status"] != "clean" for k in
                       ("process", "success", "filesystem", "network-connect"))):
            raise ValueError(f"Incomplete host, process, open or connect source on {host}")
        boot = binding["boot_id"]
        execs = decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]
        life = decode_process_sensor_stream(data["process/events.jsonl"])
        notices = _native_notices(data["notices.jsonl"], host, boot)
        intervals, _ = _rank_process_intervals(life, execs, notices)
        exits = {(r.event.pid, r.common.cgroup_id, r.common.boot_ns): r.common.sequence for r in life
                 if isinstance(r, ProcessLifecycleEvent) and isinstance(r.event, ExitEvent)}
        selected = [s for s in starts if s["host"] == host]
        sockets, transfers = _source_windows(data, {s["process_begin"]["pid"] for s in selected})
        fs = list(_fixed_records(data["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                 decode_filesystem_open_record))
        for s in selected:
            r = s["rank"]
            view = json.loads(members[f"{folder}view-{r}.json"])
            site = json.loads(members[f"{folder}site-launch-{r}.json"])
            identity = (job["job_id"], "0", r, host, trial["profile"])
            if (any(tuple(x[k] for k in ("job_id", "step_id", "rank", "host", "profile")) != identity
                    for x in (view, site, s)) or site["verdict"] != "released"):
                raise ValueError("Rank identity or site launch differs")
            marker = s["process_begin"]
            pid, start = marker["pid"], marker["observed_boottime_ns"]
            if any(w["host"] != host or w["boot_id"] != boot or w["pid"] != pid
                   or w["start_ticks"] != marker["start_ticks"] for w in (marker, view["begin"], view["end"])):
                raise ValueError("Rank witness differs")
            exe, end, exit_seq = bound_exit(pid, start, (int(job["job_id"]), 0, r), argv, execs, intervals, exits)
            ready, stopped = binding["collectors_ready_boottime_ns"], terminal["capture_stopped_boottime_ns"]
            if not (ready <= exe.boot_ns <= view["begin"]["observed_boottime_ns"]
                    <= view["end"]["observed_boottime_ns"] <= start < end <= stopped):
                raise ValueError("Rank interval outside sealed capture")
            day, = s["input_sources"]
            if s["input_sources"][day] != plan[day]:
                raise ValueError("Rank selected another input")
            stop_name = f"{folder}science-end-{r}.json"
            stop = None
            if stop_name in members:
                record = json.loads(members[stop_name])
                witness = record["process_end"]
                stop = witness["observed_boottime_ns"]
                if (tuple(record[k] for k in ("job_id", "step_id", "rank", "host", "profile")) != identity
                        or any(witness[k] != marker[k] for k in ("host","boot_id","pid","start_ticks"))
                        or not start <= stop <= end):
                    raise ValueError("End marker disagrees with kernel process lifetime")
            opened = [(n,e) for n,e in fs if e.tgid == pid and e.cgroup_id == exe.cgroup_id
                      and start <= e.entry_boot_ns <= e.exit_boot_ns <= end]
            inputs = []
            for n,e in opened:
                if e.result < 0 or not e.object_enriched:
                    continue
                for origin, directory, mount in (("project","/shared-project",view["shared"]),
                                                  ("staged","/job-inputs",view["staged"])):
                    if e.input_path == f"{directory}/{_file_name(day)}".encode():
                        if (not mount or e.mount_namespace_inode != view["mount_namespace_inode"]
                                or e.mount_id != mount["id"] or e.flags & 3):
                            raise ValueError("Opened input outside witnessed mount")
                        inputs.append(dict(record=n, origin=origin, inode=e.inode, mount_id=e.mount_id,
                                           mount_namespace=e.mount_namespace_inode, device=[e.device_major,e.device_minor],
                                           path=e.input_path.decode(), resolved_path=e.resolved_path.decode()))
            peers = _proxy_operations(pid, exe.cgroup_id, view["netns_inode"], start, end, sockets, transfers)
            result.append(dict(job=job["job_id"], step="0", rank=r, host=host, date=day, choice=plan[day],
                               process=dict(boot=boot, pid=pid, exec_sequence=exe.sequence, exit_sequence=exit_seq,
                                            cgroup=exe.cgroup_id, network_namespace=view["netns_inode"]),
                               start=start, marker_end=stop, kernel_exit=end, opens_by_errno=dict(Counter(e.result_errno for _,e in opened)),
                               input_opens=inputs, proxy=peers, transfer_health=host_replay["health"]["network-transfer"]["status"],
                               source_pins={k:pins[k] for k in ("notices.jsonl","success/events.jsonl","process/events.jsonl",
                                            "filesystem/filesystem.raw","network-connect/events.raw","network-transfer/events.raw")}))
    if sorted(x["rank"] for x in result) != list(range(job["rank_count"])):
        raise ValueError("Rank inventory differs from allocation")
    return sorted(result, key=lambda x:x["rank"])


def inspect(root: Path) -> dict:
    table = (root/"workflows/noaa/table").resolve()
    spec = json.loads(read_pinned(table,"manifest.json",(table/"manifest.sha256").read_text().strip()))
    trials = [t for t in spec["trials"].values() if t["block"] == "noaa-01"]
    if sorted(t["profile"] for t in trials) != list("ABCD") or not all(t["policy_valid"] for t in trials):
        raise ValueError("Incomplete or unverified policy block")
    return {t["profile"]:read_trial((root/"evidence").resolve(), spec["sources"], t) for t in trials}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuild", type=Path)
    print(json.dumps(inspect(parser.parse_args().rebuild),indent=2))
