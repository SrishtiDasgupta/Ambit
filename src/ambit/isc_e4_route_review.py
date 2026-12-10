"""Compare eligible scientific opens in the closed F2.1 and Darshan E4 records."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tarfile

from .isc_e4_darshan import input_footprint, posix_records
from .isc_e4_routes import F21_SHA256
from .isc_scope_acceptance import archive_closure
from .isc_scope_replay_source import read_transport
from .study_history_noaa import file_records, image_proxy_operations, life_sources, worker_socket_records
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
        row = json.loads(wrapped["stdout"])
        release = row.get("f21_release") or {}
        if release.get("version") != "F2.1" or release.get("manifest_sha256") != F21_SHA256:
            raise ValueError(f"{host}: missing qualified F2.1 release")
        if row.get("error"):
            raise ValueError(f"{host}: {row['error']}")
        if (row["after"]["restored_configuration_sha256"] is None
                or row["platform"]["restored_configuration_sha256"] != row["after"]["restored_configuration_sha256"]
                or row["platform"]["idle_stack_sha256"] != row["after"]["idle_stack_sha256"]):
            raise ValueError(f"{host}: idle F2 configuration was not restored")
        scope_rows[host] = row
    noaa = plan["route"] == "noaa-s1"
    by_host = {host: scope_rows[host] if noaa else scope_rows[host]["scopes"]["members"]
               for host in plan["nodes"]}
    closure = archive_closure({host: CHANNELS for host in scope_rows}, {LOGIN: scope_rows[LOGIN], **by_host})
    if closure or any(not row["terminal"]["capture_lifecycle_complete"]
                      for row in (scope_rows[LOGIN], *by_host.values())):
        raise ValueError(f"the E4 science capture did not close on every host: {closure}")
    if not noaa:
        cache = {host: scope_rows[host]["scopes"]["cache"] for host in plan["nodes"]}
        cache_checks = archive_closure({host: CHANNELS for host in cache}, cache)
        if cache_checks or any(not row["terminal"]["capture_lifecycle_complete"] for row in cache.values()):
            raise ValueError(f"the E4 cache capture did not close on every worker: {cache_checks}")
    raw = {}
    for host, result in by_host.items():
        path = root / f"{host}.tar.gz"
        archive = read_transport(path, expected_host=host, expected_job=result["job"],
                                 expected_transport_sha256=sha(path), directory=result.get("replay_location", ""))
        binding, _, lifecycle, successful = life_sources(archive.members)
        boot = binding["boot_id"]
        notices = _native_notices(archive.members["notices.jsonl"], host, boot)
        intervals, _ = _rank_process_intervals(lifecycle, successful, notices)
        raw[host] = (result["job"], boot, intervals, file_records(archive.members), archive)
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
            job, boot, intervals, records, native_archive = raw[host]
            pin = native_archive.pins["filesystem/filesystem.raw"]
            identity = independent["process_begin" if noaa else "before"]
            after = (json.loads(read(f"work/science-end-{rank}.json"))["process_end"] if noaa
                     else independent["after"])
            expected = (f"/job-inputs/oisst-avhrr-v02r01.202305{rank + 1:02d}.nc" if noaa
                        else independent["input_path"])
            if ((independent["job_id"], independent["rank"], independent["step_id"]) != (job, rank, "0")
                    or identity["boot_id"] != boot or after["boot_id"] != boot or identity["pid"] != after["pid"]):
                raise ValueError(f"rank {rank}: scientific identity differs from sealed archive")
            clock = "observed_boottime_ns" if noaa else "time_ns"
            relevant = []
            rank_intervals = intervals.get(identity["pid"], ())
            if not any(lo <= identity[clock] <= after[clock] <= hi and key == (int(job), 0, rank)
                       for lo, hi, key in rank_intervals):
                raise ValueError(f"rank {rank}: scientific process has no complete Slurm rank interval")
            for ordinal, event in records:
                if event.tgid != identity["pid"] or not identity[clock] <= event.entry_boot_ns <= event.exit_boot_ns <= after[clock]:
                    continue
                paths = [value.decode(errors="replace") for value in (event.input_path, event.resolved_path)]
                if any(Path(value).name == Path(expected).name for value in paths):
                    relevant.append(dict(record=ordinal, result=event.result, errno=event.result_errno,
                                         path=paths[0], resolved_path=paths[1], backing_enriched=event.object_enriched,
                                         cgroup_id=event.cgroup_id, exit_boot_ns=event.exit_boot_ns,
                                         dev=[event.device_major, event.device_minor], inode=event.inode))
            opens = [row for row in relevant if expected in (row["path"], row["resolved_path"])]
            alternative = [row for row in relevant if row["result"] >= 0 and row not in opens]
            log = f"work/e4-{rank}.darshan"
            rendered = None
            if log in names and read(log + ".rc").strip() == "0":
                parsed = read(log + ".txt")
                decoded = posix_records(parsed, read(log + ".stderr"))
                if decoded["job_id"] != job or decoded["runtime_version"] != "3.4.7":
                    raise ValueError(f"rank {rank}: Darshan log has the wrong job or runtime")
                rendered = {**decoded, "files": [file for file in decoded["files"] if file["path"] == expected],
                            "input_footprint": input_footprint(parsed, expected),
                            "module_has_records": bool(decoded["files"])}
            fallback = None
            if noaa:
                worker = json.loads(read(f"work/worker-{rank}.json"))
                (day, actual), = worker["input_sources"].items()
                failures = [row for row in opens if row["result"] == -2 and row["errno"] == 2]
                proxies = []
                if failures:
                    (cgroup_id,) = {row["cgroup_id"] for row in failures}
                    events = worker_socket_records(native_archive.members, "network-connect", identity["pid"])
                    proxies = image_proxy_operations(identity["pid"], cgroup_id,
                                                      min(row["exit_boot_ns"] for row in failures), after[clock], events, ())
                fallback = dict(date=day, declared_source=independent["input_sources"][day],
                                independently_reported_source=actual, failed_open_records=[row["record"] for row in failures],
                                proxy_connects=proxies,
                                proxy_source_sha256=native_archive.pins["network-connect/events.raw"],
                                darshan_failed_open_errno_available=False, darshan_network_origin_available=False,
                                darshan_alternative_path_open=rendered["input_footprint"]["other_open_paths"] if rendered else None)
            else:
                stale = host == verdict["stale_node"]
                truth = verdict["node_truth"][host]
                member_verdict = verdict["science"]["members"][independent["member"]]
                if (independent["raw_sha256"] != truth["sha256"]
                        or bool(independent.get("forcing_error")) != stale or member_verdict["passed"] == stale):
                    raise ValueError(f"rank {rank}: GR4J forcing and checker disagree with the fixed assignment")
            report.append(dict(host=host, rank=rank, job=job, expected_path=expected,
                               ambit=dict(records=opens, alternative_successful_opens=alternative, source_sha256=pin),
                               darshan=rendered, v2_other_successful_paths=[row["path"] for row in alternative],
                               v2_successful_open_count=sum(row["result"] >= 0 for row in opens),
                               forcing_error=independent.get("forcing_error"),
                               forcing_input_sha256=independent.get("raw_sha256"), fallback=fallback))
    return dict(plan=plan, capture_closure=closure, scientific_outcome=verdict.get("scientific_verdict", verdict.get("science")),
                ranks=report, all_darshan_modules_observed=all(
                    row["darshan"] and row["darshan"]["module_has_records"] and
                    not row["darshan"]["completeness_warnings"] for row in report),
                inputs={p.name: sha(p) for p in sorted(root.iterdir())
                        if p.name == "plan.json" or p.name == "scientific.tar.gz"
                        or p.name.startswith("white-lion-") and p.suffix in (".json", ".gz")})


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), sort_keys=True, indent=2))
