"""Reconcile scripted Hermes terminal controls against native process and Slurm evidence."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from .common_agent_terminal import save_record
from .isc_campaign_launch_count import launcher_kind
from .isc_campaign_v4_recipes import check, digest
from .isc_e1_native import binding_for, submission_witnesses
from .isc_e1a_binding import parse_snapshot
from .isc_scope_replay_source import read_transport
from .schemas.process_sensor_records import ExitEvent, ForkEvent
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _ancestors, _native_notices, _rank_process_intervals


def roots(receipts: list[dict], births: dict, host: str, boot: str) -> dict:
    entries = defaultdict(set)
    for call in receipts:
        for executor in call.get("executors", []):
            if (executor["host"], executor["boot_id"]) != (host, boot):
                continue
            candidates = [row for row in births[executor["pid"]]
                          if executor["spawn_begin_ns"] <= row.common.boot_ns <= executor["boot_ns"]]
            if len(candidates) == 1:
                entries[executor["pid"], candidates[0].common.boot_ns].add(call["tool_call_id"])
    return entries


def rank_input_opens(source) -> list:
    data = source.members
    binding, _, processes, _ = life_sources(data)
    execs = [row for row in decode_successful_exec_with_stdout(data["success/events.jsonl"])
             if isinstance(row, TrustedSuccessfulExecObservation)]
    notices = _native_notices(data["notices.jsonl"], source.host, binding["boot_id"])
    intervals, _ = _rank_process_intervals(processes, execs, notices)
    inputs = []
    for ordinal, event in file_records(data):
        path = (event.input_path or event.resolved_path).decode(errors="backslashreplace")
        if not path.startswith(("/job-inputs/", "/forcing.dly", "/seed/final.restart", "/inputs/continue.in")):
            continue
        matches = {rank for begin, end, (job, step, rank) in intervals[event.tgid]
                   if str(job) == source.job and step == 0 and begin <= event.entry_boot_ns < end}
        inputs.append(dict(path=path, errno=event.result_errno, rank=next(iter(matches)) if len(matches) == 1 else None,
                           evidence=source.evidence("filesystem/filesystem.raw", ordinal=ordinal)))
    return inputs


def scientific_checks(login: Path) -> list:
    fixture_names = ("noaa", "lammps", "gr4j")
    result = []
    with TemporaryDirectory() as temporary, tarfile.open(login) as tar:
        files = {member.name: member for member in tar.getmembers() if member.isfile()}
        for name in sorted(files):
            parts = Path(name).parts
            if (len(parts) != 5 or parts[0] != "harness" or parts[2] != "jobs"
                    or parts[4] != "recipe.json" or not parts[3].isdecimal()
                    or parts[1].rsplit("-", 1)[-1] not in fixture_names):
                continue
            _, folder, _, job, _ = parts
            task = folder.rsplit("-", 1)[-1]
            prefix = f"harness/{folder}/"
            root = Path(temporary)/folder/job
            root.mkdir(parents=True)
            selected = [member for member in files if member.startswith((
                prefix + "contract/", prefix + f"jobs/{job}/", prefix + f"lammps-job-inputs/{job}/")) or member == prefix + "fixture.json"]
            for member in selected:
                rel = Path(member.removeprefix(prefix))
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError("Invalid fixture member")
                path = root/rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(files[member]).read())
            recipe = json.loads(tar.extractfile(files[name]).read())["phase"]
            try:
                verdict = check(root, job)
            except (OSError, ValueError, ImportError) as error:
                verdict = dict(scientific_result="unknown", reason=str(error))
            result.append(dict(workflow=task, job=job, recipe=recipe, verdict=verdict,
                               source=dict(archive=login.name, recipe=name)))
    return result



def native(root: Path) -> dict:
    login = root / "white-lion-login-evidence.tar.gz"
    host = "white-lion-login"
    replay = read_transport(login, expected_host=host, expected_job=None, expected_transport_sha256=digest(login))
    data = replay.members
    receipts = json.loads((root / "shell-receipts.json").read_bytes())
    binding, _, processes, _ = life_sources(data)
    boot = binding["boot_id"]
    births, exits = defaultdict(list), defaultdict(list)
    for row in processes:
        if isinstance(row.event, ForkEvent):
            births[row.event.child_pid].append(row)
        elif isinstance(row.event, ExitEvent):
            exits[row.event.pid].append(row.common.boot_ns)
    entries = roots(receipts, births, host, boot)

    def owners(pid, at) -> list:
        return sorted({call for ancestor, born, _ in _ancestors(pid, at, births, exits)
                       for call in entries[ancestor, born]})

    rows = decode_successful_exec_with_stdout(data["success/events.jsonl"])
    printed, launches, evidence = [], [], {}
    for job, (context, event, output) in submission_witnesses(rows):
        printed.append(dict(job=job, call_candidates=owners(event.tgid, event.boot_ns), launcher_pid=event.tgid,
                            boot_ns=event.boot_ns, exec_sequence=event.sequence, stdout_boot_ns=output.boot_ns))
        evidence[job] = context, event, output
    for row in rows:
        if not isinstance(row, TrustedSuccessfulExecObservation) or row.filename_truncated:
            continue
        argv = [arg.decode(errors="backslashreplace") for arg in row.observed_argv] if row.observed_argv else None
        image = row.filename.decode(errors="backslashreplace")
        kind = launcher_kind(image, argv)
        if kind:
            launches.append(dict(kind=kind, argv=argv, sequence=row.sequence, pid=row.tgid,
                                 call_candidates=owners(row.tgid, row.boot_ns)))
    outside = []
    for ordinal, event in file_records(data):
        if event.result < 0:
            continue
        path = (event.input_path or event.resolved_path).decode(errors="backslashreplace")
        if "isc-campaign-shell-" in path and path.endswith(("/background.txt", "/nohup.txt", "/setsid.txt",
                                                             "/tmux.txt", "/screen.txt", "/timeout.pid")):
            outside.append(dict(path=path, ordinal=ordinal, at_ns=event.entry_boot_ns, flags=event.flags,
                                pid=event.tgid, calls=owners(event.tgid, event.entry_boot_ns)))
    scheduler = {}
    markers = {}
    with tarfile.open(login) as tar:
        for member in tar.getmembers():
            if member.isfile() and member.name.startswith("scheduler/") and member.name.endswith(".json"):
                scheduler[Path(member.name).stem] = json.load(tar.extractfile(member))
            if member.isfile() and member.name.startswith("harness/body-") and member.name.endswith(".json"):
                mark = json.load(tar.extractfile(member))
                markers[mark["job"]] = mark

    workers, cross_checks = {}, {}
    for node in range(1, 5):
        host = f"white-lion-node{node}"
        archive = root / f"{host}-evidence.tar.gz"
        part = {}
        if archive.is_file():
            with tarfile.open(archive) as tar:
                members = set(tar.getnames())
                for name in sorted(p for p in members if p.endswith("/scontrol.txt")):
                    snapshot = parse_snapshot(tar.extractfile(name).read().decode())
                    job = snapshot["job"]
                    record = evidence.get(job)
                    if record:
                        cross_checks[job] = binding_for(snapshot, [record])
                    if f"job-{job}/replay/SHA256SUMS" not in members:
                        part[job] = {"status": "archive_missing"}
                        continue
                    try:
                        source = read_transport(archive, expected_host=host, expected_job=job,
                                                expected_transport_sha256=digest(archive), directory=f"job-{job}")
                        part[job] = dict(status="closed", channels=source.health,
                                         scientific_opens=rank_input_opens(source))
                    except (ValueError, KeyError, OSError) as exc:
                        part[job] = dict(status="incomplete", reason=str(exc))
        workers[host] = part
    return dict(login_health=replay.health, cases=receipts, printed=printed, launches=launches,
                post_return_paths=outside, independent_sacct=scheduler, body_markers=markers,
                worker_delivery=workers, native_scheduler_cross_checks=cross_checks, scientific_checks=scientific_checks(login))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    save_record(args.report, native(args.export))


if __name__ == "__main__":
    main()
