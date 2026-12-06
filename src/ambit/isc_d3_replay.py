"""Recount timestamped NOAA events from pinned E2 archive streams."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def phase(ranks):
    """Use process witnesses to bound each clock-domain conversion."""
    starts, ends, slacks = [], [], []
    for row in ranks:
        begin = row["begin"]["observed_boottime_ns"]
        end = row["end"]["observed_boottime_ns"]
        duration = row["body_ns"]
        slack = end - begin - duration
        if not 0 <= slack < 1_000_000_000:
            raise ValueError("unusable NOAA phase clock bound")
        starts.append((begin, end-duration))
        ends.append((begin+duration, end))
        slacks.append(slack)
    if not starts:
        raise ValueError("no NOAA ranks on this host")
    return dict(outer=[min(x[0] for x in starts), max(x[1] for x in ends)],
                inner=[min(x[1] for x in starts), max(x[0] for x in ends)],
                max_rank_clock_slack_ns=max(slacks))


def tally(events, bounds, groups):
    counts = Counter(verified_rank_cgroup=0, other_cgroup=0, unknown_cgroup=0)
    boundary = 0
    start, end = bounds["outer"]
    lo, hi = bounds["inner"]
    for timestamp, group in events:
        if start <= timestamp < end:
            counts["verified_rank_cgroup" if group in groups else "other_cgroup" if group else "unknown_cgroup"] += 1
            boundary += not lo <= timestamp < hi
    total = sum(counts.values())
    duration = (end-start)/1e9
    return dict(counts, records=total, seconds=duration, events_per_second=total/duration,
                verified_rank_cgroup_share=counts["verified_rank_cgroup"]/total if total else None,
                possible_boundary_records=boundary)


def recalculate(row, host):
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record
    from src.ambit.network_dns_dynamic_capture import decode_dynamic_dns_records
    from src.ambit.network_socket_record_decoder import decode_network_socket_record
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    from src.ambit.schemas.process_sensor_records import ProcessLifecycleEvent
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation, TrustedSbatchStdout
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

    def records(role):
        receipt = row["receipts"][role]
        archive = FilesystemArchive(Path(receipt["archive_root"]), create=False)
        doc = json.loads((archive.root/"streams"/receipt["stream_id"]/"terminal.json").read_bytes())
        context = doc["source_context"]
        if (context["capture_session_id"],context["source_host"],context["boot_id"],context["channel"]) != (
                row["session"],host,row["boot"],role):
            raise ValueError("E2 archive identity disagreement")
        return iter_archive_records(archive, receipt["stream_id"], expected_terminal_sha256=receipt["terminal_sha256"])

    bounds = phase(row["ranks"])
    groups = set()
    for rank in row["ranks"]:
        if rank["begin"]["boot_id"] != row["boot"] or rank["end"]["boot_id"] != row["boot"]:
            raise ValueError("wrong rank boot")
    opens = []
    for data in records("filesystem"):
        op = decode_filesystem_open_record(data)
        opens.append((op.exit_boot_ns, op.cgroup_id))
        for rank in row["ranks"]:
            if (op.tgid == rank["begin"]["pid"] and op.result >= 0 and op.object_enriched
                    and op.inode == rank["inode"] and op.mount_namespace_inode == rank["mount_ns"]
                    and op.input_path == rank["operand"].encode() and
                    rank["begin"]["observed_boottime_ns"] <= op.entry_boot_ns <= op.exit_boot_ns <= rank["end"]["observed_boottime_ns"]):
                groups.add(op.cgroup_id)
    groups.discard(0)
    counts = {"filesystem": tally(opens, bounds, groups)}
    services = Counter()
    for role in sorted(set(row["receipts"]) - {"filesystem"}):
        if role == "process":
            events = (r.common for r in decode_process_sensor_stream(b"".join(blob.rstrip(b"\n")+b"\n" for blob in records(role)))
                      if isinstance(r, ProcessLifecycleEvent))
            projected = []
            for event in events:
                projected.append((event.boot_ns,event.cgroup_id))
                if bounds["outer"][0] <= event.boot_ns < bounds["outer"][1] and event.cgroup_id not in groups:
                    services[event.comm.decode(errors="replace")] += 1
        elif role == "success":
            decoded = decode_successful_exec_with_stdout(b"".join(blob.rstrip(b"\n")+b"\n" for blob in records(role)))
            execs = {(r.tgid,r.boot_ns):r.cgroup_id for r in decoded if isinstance(r,TrustedSuccessfulExecObservation)}
            projected = [(r.boot_ns,r.cgroup_id) if isinstance(r,TrustedSuccessfulExecObservation)
                         else (r.boot_ns,execs.get((r.tgid,r.exec_boot_ns),0)) for r in decoded
                         if isinstance(r,(TrustedSuccessfulExecObservation,TrustedSbatchStdout))]
        elif role == "network-dns":
            projected = [(r.response_boot_ns or r.query_boot_ns,r.cgroup_id)
                         for data in records(role) for r in decode_dynamic_dns_records(data)]
        elif role in ("network-connect","network-transfer"):
            projected = [(r.exit_boot_ns,r.cgroup_id) for r in map(decode_network_socket_record,records(role))]
        else:
            raise ValueError(f"unrecognized stream {role}")
        counts[role] = tally(projected, bounds, groups)
    return dict(slot=row["slot"], job=row["job"], mode=row["mode"], host=host, phase=bounds,
                verified_rank_cgroups=sorted(groups), channels=counts, collector_cpu_seconds=None,
                observed_other_process_comm=services, stream_pins=row["receipts"],
                input_record_sha256=row["input_record_sha256"], channels_incomplete=row["channels_incomplete"])


def service_snapshot():
    def read(*args):
        return subprocess.check_output(args, text=True, timeout=30)
    return dict(sample=read("/bin/date","--iso-8601=seconds").strip(),
                active_units=read("systemctl","list-units","--type=service","--state=running","--no-pager","--no-legend"),
                processes=read("ps","-eo","pid=,ppid=,comm=,unit="),
                nfs_mounts=subprocess.run(["findmnt","-rn","-t","nfs,nfs4","-o","TARGET,FSTYPE"],
                                          capture_output=True,text=True,timeout=30).stdout)


def main():
    host, runtime = sys.argv[1:3]
    if __import__("os").uname().nodename != host:
        raise ValueError("wrong guest")
    sys.path.insert(0,runtime)
    receipt = json.load(sys.stdin)
    values = []
    for row in receipt["runs"]:
        try:
            values.append(recalculate(row, host))
        except (ValueError, KeyError, OSError) as exc:
            values.append(dict(slot=row["slot"], host=host, error=repr(exc)))
    print(json.dumps(dict(host=host, runs=values, current_services=service_snapshot()), sort_keys=True))


if __name__ == "__main__":
    main()
