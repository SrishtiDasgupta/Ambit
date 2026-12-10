"""Compare eligible scientific opens in the closed F2 and Darshan E4 records."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tarfile

from .isc_e4_darshan import posix_records
from .isc_scope_acceptance import archive_closure
from .isc_scope_replay_source import read_transport
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals

CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}
LOGIN = "white-lion-login"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(root: Path) -> dict:
    plan = json.loads((root / "plan.json").read_bytes())
    scope_rows = {}
    for host in (LOGIN, *plan["nodes"]):
        wrapped = json.loads((root / f"{host}.json").read_bytes())
        if wrapped["rc"] != 0:
            raise ValueError(f"{host}: operator failed, see its retained receipt")
        scope_rows[host] = json.loads(wrapped["stdout"])
    noaa = plan["route"] == "noaa-s1"
    by_host = {host: scope_rows[host] if noaa else scope_rows[host]["scopes"]["members"]
               for host in plan["nodes"]}
    closure = archive_closure({host: CHANNELS for host in scope_rows}, {LOGIN: scope_rows[LOGIN], **by_host})
    if closure or any(not row["terminal"]["capture_lifecycle_complete"]
                      for row in (scope_rows[LOGIN], *by_host.values())):
        raise ValueError(f"the E4 science capture did not close on every host: {closure}")
    raw = {}
    for host, result in by_host.items():
        path = root / f"{host}.tar.gz"
        archive = read_transport(path, expected_host=host, expected_job=result["job"],
                                 expected_transport_sha256=sha(path), directory=result.get("replay_location", ""))
        binding, _, lifecycle, successful = life_sources(archive.members)
        boot = binding["boot_id"]
        notices = _native_notices(archive.members["notices.jsonl"], host, boot)
        intervals, _ = _rank_process_intervals(lifecycle, successful, notices)
        raw[host] = (result["job"], boot, intervals, file_records(archive.members), archive.pins["filesystem/filesystem.raw"])
    report = []
    with tarfile.open(root / "scientific.tar.gz", "r:gz") as archive:
        def read(name):
            item = archive.extractfile(name)
            return item.read().decode() if item is not None else ""

        names = set(archive.getnames())
        verdict = json.loads(read("result.json"))
        for rank in range(8 if noaa else 4):
            path = f"work/{'science-begin' if noaa else 'member'}-{rank}.json"
            independent = json.loads(read(path))
            host = independent["host"]
            job, boot, intervals, records, pin = raw[host]
            identity = independent["process_begin" if noaa else "before"]
            after = (json.loads(read(f"work/science-end-{rank}.json"))["process_end"] if noaa
                     else independent["after"])
            expected = (f"/job-inputs/oisst-avhrr-v02r01.202305{rank + 1:02d}.nc" if noaa
                        else independent["input_path"])
            if ((independent["job_id"], independent["rank"], independent["step_id"]) != (job, rank, "0")
                    or identity["boot_id"] != boot or after["boot_id"] != boot or identity["pid"] != after["pid"]):
                raise ValueError(f"rank {rank}: scientific identity differs from sealed archive")
            clock = "observed_boottime_ns" if noaa else "time_ns"
            opens = [dict(record=ordinal, result=event.result, errno=event.result_errno,
                          path=event.input_path.decode(errors="replace"), backing_enriched=event.object_enriched,
                          dev=[event.device_major, event.device_minor], inode=event.inode)
                     for ordinal, event in records
                     if event.tgid == identity["pid"] and expected.encode() in (event.input_path, event.resolved_path)
                     and identity[clock] <= event.entry_boot_ns <= event.exit_boot_ns <= after[clock]
                     and any(lo <= event.entry_boot_ns <= event.exit_boot_ns <= hi and key == (int(job), 0, rank)
                             for lo, hi, key in intervals[event.tgid])]
            log = f"work/e4-{rank}.darshan"
            rendered = None
            if log in names and read(log + ".rc").strip() == "0":
                decoded = posix_records(read(log + ".txt"), read(log + ".stderr"))
                rendered = {**decoded, "files": [file for file in decoded["files"] if file["path"] == expected],
                            "module_has_records": bool(decoded["files"])}
            report.append(dict(host=host, rank=rank, job=job, expected_path=expected,
                               ambit=dict(records=opens, source_sha256=pin), darshan=rendered,
                               v2_successful_open_count=sum(row["result"] >= 0 for row in opens),
                               forcing_error=independent.get("forcing_error")))
    return dict(plan=plan, capture_closure=closure, scientific_outcome=verdict.get("scientific_verdict", verdict.get("science")),
                ranks=report, all_darshan_modules_observed=all(
                    row["darshan"] and row["darshan"]["module_has_records"] and
                    not row["darshan"]["completeness_warnings"] for row in report),
                inputs={p.name: sha(p) for p in root.iterdir() if p.suffix in (".json", ".gz")})


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), sort_keys=True, indent=2))
