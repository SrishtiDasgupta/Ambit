"""Measure the node-local prolog and verify the first independently witnessed open."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

from .common_agent_terminal import save_record
from .isc_campaign_v4_recipes import digest
from .isc_scope_replay_source import read_transport
from .schemas.process_sensor_records import ExitEvent
from .study_history_noaa import file_records, life_sources


def first_open(replay, witness: dict) -> list:
    observed = []
    for ordinal, row in file_records(replay.members):
        if (row.tgid == witness["pid"] and row.result >= 0
                and row.input_path == witness["path"].encode()
                and witness["boottime_ns"] <= row.entry_boot_ns <= row.exit_boot_ns <= witness["open_return_ns"]):
            observed.append(replay.evidence("filesystem/filesystem.raw", ordinal=ordinal,
                                           entry_boot_ns=row.entry_boot_ns, exit_boot_ns=row.exit_boot_ns))
    return observed


def analyze(native_report: dict, archive_root: Path, gate_root: Path, tag: str) -> dict:
    output = []
    for path in sorted(gate_root.glob(f"{tag}-gates-white-lion-node*.json")):
        data = json.loads(path.read_bytes())
        worker_host = path.stem.split("-gates-", 1)[1]
        worker_file = archive_root / f"{worker_host}-qualification.json"
        worker = json.loads(worker_file.read_bytes()) if worker_file.is_file() else {}
        requests = {row["job"]: row for row in data["requests"]}
        for row in data["receipts"]:
            job, host = row.get("job"), row.get("host", worker_host)
            if row["status"] == "probe":
                continue
            if row["status"] == "hook-error":
                output.append(dict(job=job, host=worker_host, status="hook-error", gap=True, evidence_file=path.name))
                continue
            witness = native_report["body_markers"].get(job)
            entry = requests.get(job, {})
            ready = row.get("collectors_ready_ns")
            marker = next((value for value in data["ready"] if value["job"] == job), {})
            accepted = marker.get("worker_admission_ns")
            capture = native_report["worker_delivery"].get(host, {}).get(job, {})
            runtime = worker.get("observed", {}).get(job, {})
            end = runtime.get("terminal", {})
            first_seen = runtime.get("coverage", {}).get("cgroup_first_seen_boottime_ns")
            failure = end.get("capture_stopped_boottime_ns")
            first_body = witness["boottime_ns"] if witness and witness["host"] == host else None
            match, archive_error, exit_after_gate = [], None, None
            if witness and witness["host"] == host and capture.get("status") == "closed":
                archive = archive_root / f"{host}-evidence.tar.gz"
                try:
                    replay = read_transport(archive, expected_host=host, expected_job=job,
                                            expected_transport_sha256=digest(archive), directory="job-" + job)
                    capture_boot = json.loads(replay.members["capture-binding.json"])["boot_id"]
                    if capture_boot != row["boot"]:
                        raise ValueError("Capture and prolog clocks are from different boots")
                    if witness.get("boot", capture_boot) != capture_boot:
                        raise ValueError("The body witness belongs to a different boot")
                    match = first_open(replay, witness)
                    exits = [event.common.boot_ns for event in life_sources(replay.members)[2]
                             if isinstance(event.event, ExitEvent) and event.event.pid == witness["pid"]
                             and event.common.boot_ns >= witness["open_return_ns"]]
                    if len(exits) == 1:
                        exit_after_gate = (exits[0]-row["finished_ns"])/1e6
                except (KeyError, OSError, ValueError) as error:
                    archive_error = str(error)
            accounting = native_report["independent_sacct"].get(job, {})
            accounting_rows = {fields[0]: fields for line in accounting.get("stdout", "").splitlines()
                               if len(fields := line.split("|", 8)) >= 8}
            fields = accounting_rows.get(job, [])
            batch = accounting_rows.get(job + ".batch", [])
            name = entry.get("name", "")
            output.append(dict(job=job, host=host, type="worker-submitted" if name.endswith("-injob-child") else "login",
                               name=name, status=row["status"], gap=row["gap"],
                               prolog_ms=(row["finished_ns"]-row["started_ns"])/1e6,
                               prolog_to_collector_ready_ms=(ready-row["started_ns"])/1e6 if ready else None,
                               admission_to_collector_ready_ms=(ready-accepted)/1e6 if ready and accepted else None,
                               prolog_to_admission_ms=(accepted-row["started_ns"])/1e6 if accepted else None,
                               prolog_to_watcher_lookup_ms=(first_seen-row["started_ns"])/1e6 if first_seen else None,
                               gate_to_first_open_ms=(first_body-row["finished_ns"])/1e6 if first_body else None,
                               gate_to_capture_stop_ms=(failure-row["finished_ns"])/1e6 if failure else None,
                               admission=worker.get("flagged", {}).get(job, {}),
                               capture_setup_errors=end.get("errors", []),
                               first_operation_captured=len(match)==1, evidence=match, archive_error=archive_error,
                               gate_to_witness_exit_ms=exit_after_gate,
                               worker_archive_closed=capture.get("status") == "closed",
                               worker_sources_clean=bool(capture.get("channels")) and all(
                                   c["status"] == "clean" for c in capture.get("channels", {}).values()),
                               body_witnessed=witness is not None, job_state=fields[2] if fields else None,
                               job_elapsed_s=int(fields[7]) if fields and fields[7].isdigit() else None,
                               batch_elapsed_s=int(batch[7]) if batch and batch[7].isdigit() else None))
    groups = {}
    for kind in ("login", "worker-submitted"):
        rows = [r for r in output if r.get("type") == kind and r["status"] == "ready"]
        delays = [r["prolog_ms"] for r in rows]
        attach = [r["admission_to_collector_ready_ms"] for r in rows
                  if r["admission_to_collector_ready_ms"] is not None]
        groups[kind] = dict(ready=len(rows), gate_median_ms=median(delays) if delays else None,
                            gate_max_ms=max(delays) if delays else None,
                            admission_attach_median_ms=median(attach) if attach else None,
                            admission_attach_max_ms=max(attach) if attach else None)
    all_delays = [r["prolog_ms"] for r in output if r.get("prolog_ms") is not None]
    return dict(rows=output, ready_by_origin=groups, total_gate_samples=len(all_delays),
                gate_median_ms=median(all_delays) if all_delays else None,
                gate_max_ms=max(all_delays) if all_delays else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_root", type=Path)
    parser.add_argument("gate_root", type=Path)
    parser.add_argument("tag")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    native_report = json.loads((args.archive_root/"review.json").read_bytes())
    save_record(args.destination, analyze(native_report, args.archive_root, args.gate_root, args.tag))


if __name__ == "__main__":
    main()
