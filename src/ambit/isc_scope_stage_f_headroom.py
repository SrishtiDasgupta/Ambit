"""Recount per-host operation peaks from admitted job and rank evidence."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

from .isc_e_headroom import BIN_NS, bin_peaks, job_owner
from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import NODES
from .network_socket_record_decoder import decode_network_socket_record, socket_record_bytes
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _fixed_records, _native_notices, _rank_process_intervals


def host_peaks(source, *, job: str, role: str) -> dict:
    data = source.members
    binding, _, lifecycle, rows = life_sources(data)
    execs = [row for row in rows if isinstance(row, TrustedSuccessfulExecObservation)]
    notices = _native_notices(data["notices.jsonl"], source.host, binding["boot_id"])
    intervals, _ = _rank_process_intervals(lifecycle, execs, notices)
    counts = {name: Counter() for name in ("opens", "execs", "connects")}
    rank_counts = {name: Counter() for name in counts}

    def add(name: str, pid: int, start: int, end: int) -> None:
        counts[name][end // BIN_NS] += 1
        if job_owner(intervals, pid, start, end) == int(job):
            rank_counts[name][end // BIN_NS] += 1

    for _, row in file_records(data):
        add("opens", row.tgid, row.entry_boot_ns, row.exit_boot_ns)
    for row in execs:
        add("execs", row.tgid, row.boot_ns, row.boot_ns)
    context = decode_network_sensor_record(data["network-connect/context.jsonl"])
    for _, row in _fixed_records(data["network-connect/events.raw"], socket_record_bytes(context),
                                 decode_network_socket_record):
        if row.operation.value == "connect":
            add("connects", row.tgid, row.entry_boot_ns, row.exit_boot_ns)
    return dict(job=job, role=role, host=source.host, bin_ns=BIN_NS, boot_id=binding["boot_id"],
                capture_health={name: row["status"] for name, row in source.health.items()},
                job_cgroup_peaks={name: bin_peaks(bins) for name, bins in counts.items()},
                rank_descendant_peaks={name: bin_peaks(bins) for name, bins in rank_counts.items()},
                counts={name: sum(bins.values()) for name, bins in counts.items()},
                archive=str(source.path), input_pins=source.pins)


def publish(root: Path, destination: Path, *, stage_f2: bool = False) -> None:
    base = json.loads((destination / "attempts.json").read_bytes())["rows"]
    live = json.loads((destination / "live_attempts/attempts.json").read_bytes())["rows"]
    accepted = {row["slot"]: (row, "-f1" if stage_f2 and row.get("release_stage") == "F" else "")
                for row in base if row["action"] == "accept"}
    accepted.update({row["slot"]: (row, "-f2" if stage_f2 else "-f1")
                     for row in live if row["action"] == "accept"})
    releases = {"": "Stage E replay-equivalent", "-f1": "Stage F", "-f2": "Stage F2"}
    if len(accepted) != 25:
        raise ValueError("the headroom population does not cover the accepted fixed cohort")
    rows = []
    for slot, (receipt, release) in sorted(accepted.items()):
        key = slot + release + ("-r2" if receipt["attempt"] == 2 else "")
        prefix = "s1" if slot.startswith(("s1-", "s4-")) else "s2"
        for host in NODES:
            result = root / f"{prefix}-{key}-result-{host}.json"
            wrapper = json.loads(json.loads(result.read_bytes())["stdout"])
            archive = root / f"{prefix}-{key}-replay-{host}.tar.gz"
            for role, job in receipt["jobs"].items():
                location = wrapper["scopes"][role]["replay_location"] if "scopes" in wrapper else ""
                source = read_transport(archive, expected_host=host, expected_job=job,
                    expected_transport_sha256=receipt["archives_sha256"][str(archive)], directory=location)
                rows.append(dict(slot=slot, release=releases[release],
                                 **host_peaks(source, job=job, role=role)))
    peaks_by_host = {}
    for host in NODES:
        current = [row for row in rows if row["release"] == ("Stage F2" if stage_f2 else "Stage F") and row["host"] == host]
        peaks_by_host[host] = {}
        for operation in ("opens", "execs", "connects"):
            peak = max(current, key=lambda row: row["job_cgroup_peaks"][operation]["peak_events_per_second"])
            peaks_by_host[host][operation] = dict(
                events_per_second=peak["job_cgroup_peaks"][operation]["peak_events_per_second"],
                job=peak["job"], slot=peak["slot"])
    out = destination / "headroom"
    out.mkdir(exist_ok=True)
    (out / "results.json").write_bytes(canonical_bytes(dict(rows=rows, **{("stage_f2_peaks_by_host" if stage_f2 else "stage_f_peaks_by_host"): peaks_by_host},
        preferred_scope="job cgroup",
        bins="100 ms, host boot clock, operations counted at native completion timestamps",
        limits="Job-cgroup peaks include Slurm infrastructure. Rank peaks require native rank lineage.",
        input_ledger_sha256=pin((destination / "live_attempts/attempts.json").read_bytes()))))


if __name__ == "__main__":
    publish(Path(sys.argv[1]), Path(sys.argv[2]), stage_f2="--stage-f2" in sys.argv[3:])
