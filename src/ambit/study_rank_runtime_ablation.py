"""Replay the rank-to-runtime query on the first five archived blocks of each workflow.

From the repository root, with Python 3.11:
python3.11 -m src.ambit.study_rank_runtime_ablation temp > report.json

Counts are positive rank witnesses in step zero of reconciled jobs. An unlinked
rank is unresolved. Withholding a stream here changes only this query.
"""
import argparse
from collections import Counter
from collections.abc import Sequence
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile

from .schemas.process_sensor_records import ExecEvent
from .seeded_heat_replay import FILE_STREAMS, verified_delivery_shutdown, verified_file_archive_sources
from .study_history_noaa import life_sources, worker_channels
from .worker_profile_replay import _native_notices, _rank_process_intervals, _verified_members


EDITIONS = {
    "noaa": ("paper-five-block-noaa-05", "e48c0856ee269a66dcfc83312293657f66128182e486e47008a674258906e2cd"),
    "heat": ("paper-five-block-heat-05", "92e4773c08a681b748dc29f4ba118f6749fb5fa88462706ed421649c43262295"),
    "trajectory": ("paper-five-block-trajectory-combined-20261125-trajectory-05",
                   "d95450b563ff1a7cc31a29af7be533e605d0923a4d4c34101b578768e2958006"),
    "ensemble": ("ensemble-independent-check-20261126-001",
                 "d9789ec37b2b08e014273bec43444f42b7432ab59bd08e662116940c14dba891"),
}
MODES = ("full", "without-rank-entry", "without-lifecycle", "without-successful-exec")
RUNTIME = b"/usr/bin/apptainer"


def pinned(path: Path, expected: str) -> dict:
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"input digest differs for {path}")
    return json.loads(raw)


def ordinary_step_evidence(archive: Path, expected: str, jobs: set[int]) -> tuple[dict, dict]:
    raw = archive.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"ordinary records differ for {archive}")
    counts, placements = {}, {}
    with tarfile.open(fileobj=BytesIO(raw)) as records:
        for member in records:
            if not member.isfile():
                continue
            if "/work/site-launch-" in member.name and member.name.endswith(".json"):
                launch = json.load(records.extractfile(member))
                if (launch.get("actor") == "trusted-launch-payload" and str(launch.get("step_id")) == "0"
                        and str(launch.get("job_id")).isdecimal() and int(launch["job_id"]) in jobs):
                    key = int(launch["job_id"]), 0, int(launch["rank"])
                    if placements.setdefault(key, launch["host"]) != launch["host"]:
                        raise ValueError(f"conflicting ordinary rank placement for {key}")
            if not member.name.endswith("/slurm/accounting.json"):
                continue
            accounting = json.load(records.extractfile(member))
            if accounting.get("rc") != 0:
                continue
            for line in accounting["stdout"].splitlines():
                fields = line.split("|")
                job, _, step = fields[0].partition(".")
                if step == "0" and job.isdecimal() and int(job) in jobs:
                    count = int(fields[3])
                    if count <= 0 or counts.setdefault(int(job), count) != count:
                        raise ValueError(f"conflicting step size for {job}")
    if counts.keys() != jobs:
        raise ValueError(f"incomplete step-zero accounting for {archive}")
    return counts, placements


def rank_witnesses(lifecycle: Sequence, images: Sequence, notices: list[dict],
                   jobs: set[int], ready: int, stopped: int) -> dict:
    """For each proposition, retain one positive witness per distinct (job, step, rank)."""
    entries = {}
    for notice in notices:
        if notice["job_id"] in jobs and notice["step_id"] == 0 and ready <= notice["callback_ns"] <= stopped:
            key = notice["job_id"], notice["step_id"], notice["global_task_id"]
            if key in entries:
                raise ValueError(f"ambiguous scheduler rank entry {key}")
            entries[key] = notice
    intervals, _ = _rank_process_intervals(lifecycle, images, list(entries.values()))
    paths, objects = {}, {}

    def owners(pid, at):
        if ready <= at <= stopped:
            for birth, end, rank in intervals.get(pid, ()):
                if birth <= at < end:
                    yield rank

    for row in lifecycle:
        event = row.event
        if isinstance(event, ExecEvent) and not event.filename_truncated and event.filename == RUNTIME:
            for rank in owners(event.pid, row.common.boot_ns):
                paths.setdefault(rank, ["process", row.common.sequence])
    for image in images:
        if image.filename_truncated or image.filename != RUNTIME:
            continue
        for rank in owners(image.tgid, image.boot_ns):
            paths.setdefault(rank, ["success", image.sequence])
            if image.inode > 0:
                objects.setdefault(rank, [image.sequence, image.device_major, image.device_minor, image.inode])
    return {"entry": {rank: {"task_pid": n["task_pid"], "notice_sequence": n["notice_sequence"]}
                      for rank, n in entries.items()},
            "runtime_path": paths, "runtime_backing_object": objects}


def assess(archive_root: Path, workflow: str) -> dict:
    edition, lock_pin = EDITIONS[workflow]
    rebuilt = archive_root / edition / "rebuilt"
    root = rebuilt / "evidence"
    lock = pinned(root / "campaign-lock.json", lock_pin)
    pins = lock["sealed"]
    history = json.loads((rebuilt / "workflows" / workflow / "history/history.json").read_bytes())
    if history["campaign_manifest_sha256"] != lock_pin:
        raise ValueError("scheduler history belongs to another edition")
    blocks = {block["id"]: block["slots"] for block in lock["workflows"][workflow]["blocks"]}
    trials = {}
    channels = Counter()
    for number in range(1, 6):
        for slot in blocks[f"{workflow}-{number:02d}"]:
            key = slot["id"]
            run, kind = key.split("/")
            ordinary_path = f"{run}/{kind}-ordinary.json"
            ordinary = pinned(root / ordinary_path, pins[ordinary_path])
            jobs = {int(case["job_id"]) for case in ordinary["cases"] if case.get("job_id")}
            if jobs != {int(job["job"]) for job in history["trials"][key]["jobs"]}:
                raise ValueError(f"ordinary job inventory differs for {key}")
            records_path = f"{run}/{kind}-records.tar.gz"
            sizes, placements = ordinary_step_evidence(root / records_path, pins[records_path], jobs)
            expected = {(job, 0, rank) for job, count in sizes.items() for rank in range(count)}
            if placements.keys() - expected:
                raise ValueError(f"ordinary placement outside scheduler step for {key}")
            prefix = f"{run}/sealed-inputs/"
            hosts = sorted(path for path in pins if path.startswith(prefix) and path.endswith(".json"))
            if not hosts:
                raise ValueError(f"missing capture inventory for {key}")
            evidence = {}
            counts = {mode: Counter(entry=0, runtime_path=0, runtime_backing_object=0) for mode in MODES}
            seen = set()
            placement_matches = 0
            for source in hosts:
                receipt = pinned(root / source, pins[source])
                host = receipt["archive"]["host"]
                health = receipt["replay"]["native_source_audit"]["sources"]
                channels.update(health.keys())
                if host == "white-lion-login" or not jobs:
                    continue
                path = Path(source).with_suffix(".tar.gz")
                if pins[path.as_posix()] != receipt["archive"]["sha256"]:
                    raise ValueError(f"archive and receipt disagree for {path}")
                data, _ = _verified_members(root / path, receipt, run.removeprefix("ambit-"))
                binding, terminal, lifecycle, images = life_sources(data)
                if (binding != receipt["audit"]["binding"] or terminal != receipt["audit"]["capture_terminal"]
                        or binding["source_host"] != host or binding["boot_id"] != terminal["boot_id"]
                        or binding["session_id"] != terminal["session_id"]):
                    raise ValueError(f"host capture identity differs for {source}")
                if not lifecycle and health["process"].get("event_count", 0) > 0:
                    raise ValueError(f"nonempty process stream decoded without lifecycle events for {source}")
                verified = verified_file_archive_sources(data, receipt, streams=FILE_STREAMS)
                usable = worker_channels(terminal, health, receipt["replay"]["sources"], verified)
                recovered = verified_delivery_shutdown(data, receipt, verified)
                if recovered:
                    usable.update(("process", "success"))
                notices = _native_notices(data["notices.jsonl"], host, binding["boot_id"])
                if "process" not in usable:
                    lifecycle = []
                if "success" not in usable:
                    images = []
                for mode in MODES:
                    result = rank_witnesses(lifecycle if mode != "without-lifecycle" else [],
                                            images if mode != "without-successful-exec" else [],
                                            notices if mode != "without-rank-entry" else [], jobs,
                                            binding["collectors_ready_boottime_ns"], terminal["capture_stopped_boottime_ns"])
                    counts[mode].update({name: len(ranks) for name, ranks in result.items()})
                    if mode == "full":
                        if seen.intersection(result["entry"]):
                            raise ValueError(f"rank claimed by multiple nodes for {key}")
                        for rank in result["entry"].keys() & placements.keys():
                            if placements[rank] != host:
                                raise ValueError(f"ordinary and native rank placement disagree for {key}, {rank}")
                            placement_matches += 1
                        seen.update(result["entry"])
                        evidence[host] = {
                            "receipt": source, "receipt_sha256": pins[source], "usable_sources": sorted(usable),
                            "delivery_shutdown_verified": recovered,
                            "witnesses": {"/".join(map(str, rank)): {name: rows.get(rank) for name, rows in result.items()}
                                          for rank in sorted(result["entry"])},
                        }
            if seen - expected:
                raise ValueError(f"rank entry outside scheduler step size for {key}")
            trials[key] = dict(profile=slot["profile"], jobs=sorted(jobs), step_task_counts=sizes,
                               ordinary_rank_placements=len(placements), matching_rank_placements=placement_matches,
                               missing_rank_entries=sorted(expected - seen), host_receipts=len(hosts),
                               counts=counts, evidence=evidence)
    totals = {mode: Counter() for mode in MODES}
    for trial in trials.values():
        for mode in MODES:
            totals[mode].update(trial["counts"][mode])
    return dict(campaign_sha256=lock_pin, receipt_stream_families=channels, trials=trials, totals=totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    args = parser.parse_args()
    sources = ["study_rank_runtime_ablation", "study_history_noaa", "worker_profile_replay", "seeded_heat_replay",
               "trajectory_replay", "storage/jsonl_process_sensor_records", "storage/json_trusted_successful_exec"]
    reader_pins = {name: sha256((Path(__file__).parent / f"{name}.py").read_bytes()).hexdigest() for name in sources}
    report = dict(schema="ambit.study-rank-runtime-ablation/v1", runtime_path=RUNTIME.decode(), slurm_step=0,
                  reader_sha256=reader_pins, workflows={name: assess(args.archives, name) for name in EDITIONS})
    print(json.dumps(report, sort_keys=True, indent=2))
