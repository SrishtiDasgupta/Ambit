"""Recount openat events for NOAA input preparation and linked scientific rank phases.

Run from the repository root with the project Python and the block 01 rebuild
as the positional argument. The JSON output retains native record ordinals,
host-local object identities, per-command evidence and rank coverage. --figure renders login counts.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from src.ambit.schemas.process_sensor_records import ExitEvent, ForkEvent, ProcessLifecycleEvent
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
from src.ambit.study_population import read_pinned
from src.ambit.worker_profile_replay import _fixed_records, _verified_members


def process_opens(evidence: Path, sources: dict, sealed: dict, trial: str, rows: list[dict]) -> dict:
    run = trial.split("/")[0]
    name = f"{run}/campaign-replay.json"
    login = json.loads(read_pinned(evidence, name, sources[name]))["cases"]["agent"]["login"]
    if any(login["health"][s]["status"] != "clean" for s in ("filesystem", "success", "process")):
        raise ValueError(f"Incomplete login source in {trial}")
    receipt_name = f"{run}/sealed-inputs/white-lion-login.json"
    receipt = json.loads(read_pinned(evidence, receipt_name, sealed[receipt_name]))
    data, pins = _verified_members((evidence / receipt_name).with_suffix(".tar.gz"), receipt, run.removeprefix("ambit-"))
    binding = json.loads(data["capture-binding.json"])
    execs = {e.sequence: e for e in decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]}
    life = {r.common.sequence: r for r in decode_process_sensor_stream(data["process/events.jsonl"])
            if isinstance(r, ProcessLifecycleEvent)}
    selected = [r for r in rows if r["trial"] == trial and r["actor"] == "login"
                and r["operation"] in ("copy", "acquire") and r["outcome"] == "success"]
    pids = {r["process"]["pid"] for r in selected}
    opens = defaultdict(list)
    for ordinal, event in _fixed_records(data["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                         decode_filesystem_open_record):
        if event.tgid in pids:
            opens[event.tgid].append((ordinal, event))
    commands = []
    used = set()
    for row in selected:
        proc = row["process"]
        pid = proc["pid"]
        action, = [a for a in login["actions"] if a["resolved"] and a["pid"] == pid and a["call_id"] == row["call"]]
        exe = execs[action["exec_sequence"]]
        fork = life[action["fork_sequence"]]
        end = life[action["exit_sequence"]]
        tool = {"acquire": "curl", "copy": "cp"}[row["operation"]]
        if (proc["host"] != "white-lion-login" or proc["boot_id"] != binding["boot_id"]
                or not isinstance(fork.event, ForkEvent) or not isinstance(end.event, ExitEvent)
                or not pid == exe.tgid == end.event.pid == fork.event.child_pid
                or not fork.common.boot_ns <= exe.boot_ns <= end.common.boot_ns
                or not action["cgroup_id"] == exe.cgroup_id == end.common.cgroup_id
                or exe.filename.decode() != action["argv"][0] or Path(action["argv"][0]).name != tool):
            raise ValueError(f"Command identity mismatch in {trial} for {pid}")
        files = []
        for ordinal, event in opens[pid]:
            if event.cgroup_id != exe.cgroup_id or not exe.boot_ns <= event.entry_boot_ns <= event.exit_boot_ns <= end.common.boot_ns:
                continue
            if ordinal in used or (event.result >= 0 and not event.object_enriched):
                raise ValueError(f"Ambiguous file occurrence in {trial} at {ordinal}")
            used.add(ordinal)
            obj = [event.mount_namespace_inode, event.mount_id, event.device_major, event.device_minor, event.inode]
            files.append(dict(record=ordinal, errno=event.result_errno,
                              path=(event.resolved_path or event.input_path).decode(errors="backslashreplace"),
                              object=obj if event.result >= 0 else None))
        if not {op["record"] for op in action["opens"]} <= {f["record"] for f in files if f["errno"] == 0}:
            raise ValueError(f"Task file open missing from process readback for {pid}")
        commands.append(dict(tool=tool, call=row["call"], component=row["component"], date=row["item"], pid=pid,
                             fork=fork.common.sequence, exec=exe.sequence, exit=end.common.sequence, opens=files))
    return dict(boot=binding["boot_id"], filesystem_sha256=pins["filesystem/filesystem.raw"],
                commands=sorted(commands, key=lambda c: c["exec"]))


def summarize(commands: list[dict]) -> dict:
    union = set()
    incidences = 0
    successful = 0
    failed = 0
    for cmd in commands:
        succeeded = [f for f in cmd["opens"] if f["errno"] == 0]
        objects = {tuple(f["object"]) for f in succeeded}
        union.update(objects)
        incidences += len(objects)
        successful += len(succeeded)
        failed += len(cmd["opens"]) - len(succeeded)
    return dict(processes=len(commands), successful_opens=successful, failed_opens=failed,
                distinct_objects=len(union), additional_process_contexts=incidences-len(union),
                repeats_within_process=successful-incidences)


def worker_phases(evidence: Path, sources: dict, sealed: dict, trial: str) -> dict:
    run = trial.split("/")[0]
    name = f"{run}/campaign-replay.json"
    case = json.loads(read_pinned(evidence, name, sources[name]))["cases"]["agent"]
    job, = case["jobs"]
    workers = {w["rank"]: w for w in job["workers"]}
    ranks = {}
    for host, source in case["hosts"].items():
        entry, = [e for e in source["cases"] if e["job_id"] == job["job_id"]]
        if not entry["workers"]:
            continue
        receipt_name = f"{run}/sealed-inputs/{host}.json"
        receipt = json.loads(read_pinned(evidence, receipt_name, sealed[receipt_name]))
        data, pins = _verified_members((evidence / receipt_name).with_suffix(".tar.gz"), receipt, run.removeprefix("ambit-"))
        fs_pin = pins["filesystem/filesystem.raw"]
        if (fs_pin != source["source_sha256"]["filesystem/filesystem.raw"]
                or any(source["health"][s]["status"] != "clean" for s in ("filesystem", "success", "process"))):
            raise ValueError(f"Cannot report complete rank-phase file counts on {host}")
        boot = json.loads(data["capture-binding.json"])["boot_id"]
        execs = {e.sequence: e for e in decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]}
        files = list(_fixed_records(data["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                    decode_filesystem_open_record))
        for linked in entry["workers"]:
            if linked.get("unresolved"):
                continue
            rank = linked["rank"]
            w = workers[rank]
            begin, end = w["process_begin"], w["process_end"]
            exe = execs[linked["exec_sequence"]]
            if (rank in ranks or w["host"] != host or w["job_id"] != job["job_id"]
                    or not begin["boot_id"] == end["boot_id"] == boot
                    or not begin["pid"] == end["pid"] == linked["pid"] == exe.tgid
                    or begin["start_ticks"] != end["start_ticks"] or linked["cgroup_id"] != exe.cgroup_id
                    or not exe.boot_ns <= begin["observed_boottime_ns"] <= end["observed_boottime_ns"]):
                raise ValueError(f"Rank-phase binding disagrees for {host}, rank {rank}")
            observed = [dict(record=n, errno=e.result_errno,
                             path=(e.resolved_path or e.input_path).decode(errors="backslashreplace"))
                        for n, e in files if e.tgid == exe.tgid and e.cgroup_id == exe.cgroup_id
                        and begin["observed_boottime_ns"] <= e.entry_boot_ns <= e.exit_boot_ns <= end["observed_boottime_ns"]]
            known = {f["record"] for f in linked["scientific_opens"]}
            if not known <= {f["record"] for f in observed if f["errno"] == 0}:
                raise ValueError(f"Missing published scientific open for {host}, rank {rank}")
            ranks[rank] = dict(host=host, boot=boot, step=w["step_id"], pid=exe.tgid, exec=exe.sequence,
                               cgroup=exe.cgroup_id, filesystem_sha256=fs_pin, opens=observed)
    expected = set(range(job["rank_count"]))
    if not set(ranks) <= expected:
        raise ValueError("Rank outside the job")
    counts = Counter(f["errno"] for w in ranks.values() for f in w["opens"])
    return dict(job=job["job_id"], ranks=ranks, missing_ranks=sorted(expected-set(ranks)), counts_by_errno=dict(counts))


def inspect(rebuild: Path) -> dict:
    evidence = (rebuild / "evidence").resolve()
    table = (rebuild / "workflows/noaa/table").resolve()
    manifest = json.loads(read_pinned(table, "manifest.json", (table / "manifest.sha256").read_text().strip()))
    rows = [json.loads(line) for line in read_pinned(table, "operations.jsonl", manifest["operations_sha256"]).splitlines()]
    study = json.loads(read_pinned(evidence, "derived-study-noaa.json", manifest["study_manifest_sha256"]))
    lock = json.loads(read_pinned(evidence, "campaign-lock.json", study["campaign_manifest_sha256"]))
    result = {}
    for key, trial in manifest["trials"].items():
        if trial["block"] != "noaa-01":
            continue
        if (not trial["policy_valid"] or not all(trial["coverage"][m]["full"]
                for m in ("logical_copy_bytes", "login_acquisitions")) or trial["profile"] in result):
            raise ValueError("This readback requires unique assignments and covered login preparation")
        report = process_opens(evidence, manifest["sources"], lock["sealed"], key, rows)
        commands = report["commands"]
        by_tool = {tool: summarize([c for c in commands if c["tool"] == tool]) for tool in ("cp", "curl")}
        result[trial["profile"]] = dict(trial=key, science=trial["science"], **report,
                                        counts=by_tool, combined=summarize(commands),
                                        workers=worker_phases(evidence, manifest["sources"], lock["sealed"], key))
    if set(result) != set("ABCD"):
        raise ValueError("Incomplete four-profile block")
    return result


def render(report: dict, output: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    profiles = ("A", "B", "D", "C")
    labels = ("A    Visible / allowed", "B    Visible / denied",
              "D    Hidden / allowed", "C    Hidden / denied")
    figure, axes = plt.subplots(1, 2, figsize=(11.3, 4.4), sharey=True)
    figure.subplots_adjust(left=.17, right=.975, bottom=.24, top=.68, wspace=.14)
    figure.text(.025, .91, "File opens during NOAA input preparation on the login node",
                fontsize=16, fontweight="bold", color="#173646")
    figure.text(.025, .833, "One agent trial per profile   ·   Worker permissions shown as project / archive",
                fontsize=10.5, color="#43575f")
    tools = [[report[p]["counts"][t]["successful_opens"] for p in profiles] for t in ("curl", "cp")]
    components = [[report[p]["combined"][k] for p in profiles]
                  for k in ("distinct_objects", "additional_process_contexts", "repeats_within_process")]
    panels = (
        ("Which process opened the files?", tools, ("Download", "Copy"), ("#256788", "#9e502a")),
        ("How often did processes reach the same object?", components,
         ("Distinct objects", "Additional process accesses", "Within-process repeats"),
         ("#424981", "#277766", "#a35072")),
    )
    for ax, (title, series, names, colors) in zip(axes, panels):
        offsets = [0] * len(profiles)
        ax.set_title(title, loc="left", fontsize=11, pad=10, color="#173646")
        for name, values, color in zip(names, series, colors):
            if not any(values):
                continue
            ax.barh(range(4), values, left=offsets, height=.56, color=color, label=name)
            for y, value in enumerate(values):
                if value:
                    ax.text(offsets[y] + value/2, y, str(value), ha="center", va="center",
                            fontsize=9, color="white", weight="bold")
            offsets = [left + width for left, width in zip(offsets, values)]
        ax.set_xlim(0, max(offsets) * 1.02)
        ax.set_ylim(3.5, -.6)
        ax.set_yticks(range(4), labels)
        ax.set_xticks([])
        ax.tick_params(axis="y", length=0, pad=9, labelsize=10)
        ax.spines[:].set_visible(False)
        ax.legend(loc="upper left", bbox_to_anchor=(0, -.02), ncol=2, frameon=False,
                  fontsize=8.5, handlelength=1, columnspacing=1.1, borderaxespad=0)
    figure.text(.025, .06, "Each panel counts the same successful openat events in committed copy and download processes. "
                "Each object was opened once per process.", fontsize=9, color="#43575f")
    figure.savefig(output, dpi=170, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuild", type=Path)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    report = inspect(args.rebuild)
    if args.figure:
        render(report, args.figure)
    print(json.dumps(report, indent=2))
