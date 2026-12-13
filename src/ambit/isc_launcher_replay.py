"""Enumerate native launcher lifetimes and their resolved opens in a closed capture."""
from collections import defaultdict
import json

from .isc_campaign_process_groups import ProcessGroups
from .isc_e1_native import submission_witnesses
from .isc_scope_replay_source import ScopedReplay
from .schemas.process_sensor_records import ExitEvent, ProcessLifecycleEvent
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .study_history_noaa import file_records


def image_end(process_end: int | None, later_execs: list[int]) -> int | None:
    """The first replacement exec or final process exit retires this image."""
    return min(later_execs + ([] if process_end is None else [process_end]), default=None)


def generations(replay: ScopedReplay) -> list[dict]:
    data = replay.members
    records = decode_successful_exec_with_stdout(data["success/events.jsonl"])
    images = [row for row in records if isinstance(row, TrustedSuccessfulExecObservation)]
    launches = [row for row in images if row.filename.rsplit(b"/", 1)[-1] in (b"srun", b"salloc", b"sbatch")]
    if not launches:
        return []
    processes = [row for row in decode_process_sensor_stream(data["process/events.jsonl"])
                 if isinstance(row, ProcessLifecycleEvent)]
    clean = all(replay.health.get(k, {}).get("status") == "clean" for k in ("success", "process", "filesystem"))
    groups = ProcessGroups(processes, clean=clean)
    # Task.end can also be synthesized from a PID reuse or an exec handover.
    exits = {(r.common.tgid, r.common.pid, r.common.boot_ns): r.common.sequence for r in processes
             if isinstance(r.event, ExitEvent) and r.common.pid == r.event.pid}
    pids = {r.tgid for r in launches}
    files = defaultdict(list)
    for ordinal, row in file_records(data):
        if row.tgid in pids and row.result >= 0:
            files[row.tgid].append((ordinal,row))
    outputs = defaultdict(list)
    for job, (_, image, _) in submission_witnesses(records):
        outputs[image.sequence].append(job)
    boot = json.loads(data["capture-binding.json"])["boot_id"]
    result = []
    for image in launches:
        start = image.boot_ns
        ancestry = groups.ancestry(image.tgid, start)
        leader = next((t for t in groups.tasks[image.tgid] if ancestry and t.born == ancestry[0][1]), None)
        task_ends = [t.end for t in [leader, *groups.members[leader]]] if leader else []
        end = max(task_ends) if task_ends and None not in task_ends else None
        following = [r.boot_ns for r in images if r.tgid == image.tgid and r.boot_ns > start]
        stop = image_end(end, following)
        exit_sequence = None
        if leader and end is not None and stop == end and end >= start:
            members = [leader, *groups.members[leader]]
            if all(not t.invalid and (image.tgid, t.tid, t.end) in exits
                   and not any(t.born <= at <= t.end for at in groups.blocks.get(t.tid, ()))
                   for t in members):
                last = max(members, key=lambda t: t.end)
                exit_sequence = exits[image.tgid, last.tid, end]
        opens = [dict(ordinal=i, dirfd=r.dirfd, flags=r.flags, mount_ns=r.mount_namespace_inode,
                      requested=None if r.input_path_truncated else r.input_path.decode(errors="surrogateescape"),
                      path=None if r.resolved_path_truncated else r.resolved_path.decode(errors="surrogateescape"),
                      object=[r.device_major,r.device_minor,r.inode] if r.object_enriched else None)
                 for i,r in files[image.tgid] if r.exit_boot_ns >= start and (stop is None or r.entry_boot_ns < stop)]
        result.append(dict(id=f"{replay.host}/{boot}/{image.producer_instance_id}/{image.sequence}", host=replay.host,
                           boot=boot, pid=image.tgid, sid=image.session_id, pidns=image.session_pid_namespace_inode,
                           uid=image.uid, start=start, stop=stop, exit_sequence=exit_sequence, ancestry=ancestry, job=replay.job,
                           executable=[image.device_major,image.device_minor,image.inode],
                           filename=image.filename.decode(errors="replace"), truncated=image.filename_truncated,
                           earliest=image.realtime_min_ns,latest=image.realtime_max_ns, complete=bool(clean and ancestry and stop),
                           filesystem_evidence=replay.evidence("filesystem/filesystem.raw"),
                           argv=[a.decode(errors="surrogateescape") for a in image.observed_argv]
                           if image.argv_status == "complete" and image.observed_argv else None,
                           opens=opens, prints=outputs[image.sequence]))
    return result


def session_images(replay: ScopedReplay) -> list[dict]:
    """Record every native image with an observed session, including nonstandard Slurm clients."""
    records = decode_successful_exec_with_stdout(replay.members["success/events.jsonl"])
    return [dict(id=f"{replay.host}/{records[0].boot_id}/{r.producer_instance_id}/{r.sequence}",
                 host=replay.host, boot=records[0].boot_id, pid=r.tgid, sid=r.session_id, uid=r.uid,
                 start=r.boot_ns, earliest=r.realtime_min_ns, filename=r.filename.decode(errors="replace"))
            for r in records if isinstance(r, TrustedSuccessfulExecObservation)]


def session_population(replay: ScopedReplay, receipts: list[dict]) -> dict:
    """Upper bound possible creators from the session leader's entire observed fork subtree."""
    boot = json.loads(replay.members["capture-binding.json"])["boot_id"]
    claims = [r for r in receipts if r.get("status") == "received" and
              (r.get("host"), r.get("boot")) == (replay.host, boot)]
    if not claims:
        return {}
    clean = all(replay.health.get(k, {}).get("status") == "clean" for k in ("success", "process"))
    process = [r for r in decode_process_sensor_stream(replay.members["process/events.jsonl"])
               if isinstance(r, ProcessLifecycleEvent)]
    groups = ProcessGroups(process, clean=clean)
    images = session_images(replay)
    audits = {}
    for claim in claims:
        key = (replay.host,boot,claim["sid"],str(claim["job"]))
        stop = min(claim["received_ns"], claim["job_snapshot"].get("end",0))
        if not stop or not clean:
            continue
        leaders = groups.tasks[claim["sid"]]
        if len(leaders) != 1:
            continue
        leader = leaders[0]
        if not any(i["pid"] == i["sid"] == leader.tid and i["start"] >= leader.born and i["start"] <= stop
                   for i in images):
            continue
        included = []
        complete = True
        for lifetimes in groups.tasks.values():
            for task in lifetimes:
                if task.born > stop:
                    continue
                parent = task
                while parent is not None and parent is not leader:
                    parent = parent.parent
                if parent is None:
                    continue
                group = task.group or task
                complete &= not task.invalid and task.end is not None and not groups.blocks.get(task.tid)
                if group is not task:
                    continue
                matching = [i["id"] for i in images if i["pid"] == group.tid and group.born <= i["start"] <= stop
                            and (group.end is None or i["start"] <= group.end)]
                if not matching:
                    matching = [f"fork/{replay.host}/{boot}/{group.tid}/{group.born}"]
                included.extend(matching)
        # Multiple snapshots for the same object cannot shrink its set without
        # independent evidence. Missing/unclosed forks prevent a unique verdict.
        prior = audits.get(key, {})
        audits[key] = dict(complete=bool(complete and prior.get("complete",True)),
                           possible_execs=sorted(set(included) | set(prior.get("possible_execs",[]))),
                           evidence=replay.evidence("process/events.jsonl",session_leader=leader.tid,birth=leader.born))
    return audits
