"""Audit fixed F2.3 scientific receipts against the sealed worker open records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from .common_agent_terminal import save_record
from .isc_campaign_v4_recipes import digest
from .isc_campaign_v4_normalize import make_units, read_operations
from .isc_scope_replay_source import read_transport
from .study_history_noaa import worker_socket_records


def proxy_witnesses(root: Path, job: str, data: dict) -> list:
    start, stop = data["process_begin"], data["process_end"]
    key = ("host", "boot_id", "pid", "start_ticks")
    if any(start[k] != stop[k] for k in key):
        raise ValueError("The NOAA reader identity changed within a rank")
    host = start["host"]
    archive = root / f"{host}-evidence.tar.gz"
    replay = read_transport(archive, expected_host=host, expected_job=job,
                            expected_transport_sha256=digest(archive), directory="job-"+job)
    if json.loads(replay.members["capture-binding.json"])["boot_id"] != start["boot_id"]:
        raise ValueError("The NOAA reader and observer clocks are from different boots")
    matches = []
    for ordinal, event in worker_socket_records(replay.members, "network-connect", start["pid"]):
        peer = event.remote_endpoint
        if (event.operation.value == "connect" and peer and peer.address == b"127.0.0.1" and peer.port == 18380
                and start["observed_boottime_ns"] <= event.entry_boot_ns <= event.exit_boot_ns
                <= stop["observed_boottime_ns"]):
            matches.append(dict(errno=event.result_errno,
                                evidence=replay.evidence("network-connect/events.raw", ordinal=ordinal)))
    return matches


def review(root: Path) -> dict:
    native = json.loads((root/"review.json").read_bytes())
    checks = native["scientific_checks"]
    output = []
    with tarfile.open(root/"white-lion-login-evidence.tar.gz") as archive:
        for record in checks:
            job = record["job"]
            folder = record["source"]["recipe"].rsplit("/", 1)[0]
            paths = [m for m in archive.getmembers() if m.isfile() and m.name.startswith(folder+"/")]
            application = [m for m in paths if Path(m.name).name.startswith(("member-", "worker-"))
                           and m.name.endswith(".json")]
            worker_sources = {}
            rows = []
            for host, jobs in native["worker_delivery"].items():
                capture = jobs.get(job, {})
                worker_sources[host] = dict(status=capture.get("status", "missing"),
                                            channels=capture.get("channels", {}))
                rows.extend(dict(r, host=host) for r in capture.get("scientific_opens", []))
            units = []
            for path in application:
                data = json.load(archive.extractfile(path))
                if not all(key in data for key in ("host", "rank")):
                    continue
                rank, host = data["rank"], data["host"]
                if record["workflow"] == "noaa":
                    for day in data.get("days", []):
                        date = day["date"]
                        expected = data["input_sources"][date]
                        matches = [r for r in rows if r["rank"] == rank and r["host"] == host
                                   and date.replace("-", "") in r["path"]]
                        proxy = (proxy_witnesses(root, job, data) if expected == "archive"
                                 and worker_sources[host]["status"] == "closed" else [])
                        units.append(dict(rank=rank, host=host, input=date, digest=day["sha256"],
                                          independent_source=expected, independent_record=path.name,
                                          matching_native_open=matches,
                                          matching_proxy_connect=proxy,
                                          expected_open_confirmed=any(r["errno"] == (2 if expected=="archive" else 0)
                                                                      for r in matches)))
                elif record["workflow"] == "gr4j":
                    matches = [r for r in rows if r["rank"] == rank and r["host"] == host and
                               r["path"] == data["input_path"] and r["errno"] == 0]
                    units.append(dict(rank=rank, host=host, digest=data["raw_sha256"],
                                      input=data["input_path"], forcing_error=data.get("forcing_error"),
                                      independent_record=path.name, matching_native_open=matches,
                                      expected_open_confirmed=bool(matches)))
            if record["workflow"] == "lammps":
                units = [dict(r, expected_open_confirmed=r["rank"] is not None and r["errno"] == 0)
                         for r in rows if r["path"].startswith(("/seed/", "/inputs/"))]
            matching_print = [r for r in native["printed"] if r["job"] == job]
            output.append(dict(record, worker_delivery=worker_sources, q1=units,
                               native_submission=matching_print,
                               closed_everywhere=all(h["status"] == "closed" for h in worker_sources.values())))
    return dict(science=output, q6=dict(status="unknown", reason="No independent effective deny-list "
                     "receipt was exported by the fixed smoke runner."),
                q8=dict(status="unknown", reason="The frozen scorer requires matched Q7 cause witnesses "
                     "before comparing the cause of the earlier attempt with the later one."))


def scorer_projection(root: Path, science: list[dict], scheduler: Path) -> list[dict]:
    """Run the frozen unit scorer on normalized worker evidence from the smokes."""
    jobs = {}
    for line in scheduler.read_text().splitlines():
        job, state, submit, _, end = line.split("|")
        if job.isdecimal():
            jobs[job] = dict(state=state, submit=submit, end=end)
    receipts = []
    with tarfile.open(root/"white-lion-login-evidence.tar.gz") as archive:
        for workflow in sorted({record["workflow"] for record in science}):
            units = [r for r in science if r["workflow"] == workflow and r["closed_everywhere"]]
            if not units:
                continue
            with TemporaryDirectory() as output:
                staged = Path(output)
                files, operations, notices, job_rows = {}, [], [], []

                def copy(member: str, target: str) -> None:
                    path = staged / target
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(archive.extractfile(member).read())
                    files[target] = {"sha256": digest(path)}

                prefix = units[0]["source"]["recipe"].split("/jobs/", 1)[0]
                copy(prefix+"/fixture.json", "fixture.json")
                for unit in units:
                    job = unit["job"]
                    folder = f"jobs/{job}"
                    case = prefix + "/" + folder
                    members = [r.name for r in archive.getmembers() if r.isfile() and r.name.startswith(case+"/")]
                    for member in members:
                        leaf = Path(member).name
                        if leaf == "launch.json" or leaf.startswith("worker-") and leaf.endswith(".json"):
                            copy(member, folder + "/" + leaf)
                    verdict = unit["verdict"]
                    result = verdict.get("scientific_result")
                    if "passed" in verdict:
                        result = "pass" if verdict["passed"] else "fail"
                    entry = jobs[job]
                    job_rows.append(dict(entry, job=job, science=result, recipe=unit["recipe"],
                                    failed=not entry["state"].startswith("COMPLETED") or result == "fail",
                                    stderr=folder+"/stderr", checkpoint=None))
                    for host in unit["worker_delivery"]:
                        transport = root/f"{host}-evidence.tar.gz"
                        replay = read_transport(transport, expected_host=host, expected_job=job,
                                                expected_transport_sha256=digest(transport), directory="job-"+job)
                        events, _, rank_notices = read_operations(replay, {}, staged, {"files": files})
                        operations.extend(events)
                        notices.extend((host, n) for n in rank_notices)
                scored = make_units(staged, {"files": files}, {}, job_rows, operations, notices, {}, {})
                receipts.extend(dict(row, workflow=workflow) for row in scored
                                if row["question"] in ("Q1", "Q6", "Q8"))
    return receipts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scheduler", type=Path)
    args = parser.parse_args()
    result = review(args.archive_root)
    if args.scheduler:
        result["frozen_worker_projection"] = scorer_projection(args.archive_root, result["science"], args.scheduler)
    save_record(args.output, result)


if __name__ == "__main__":
    main()
