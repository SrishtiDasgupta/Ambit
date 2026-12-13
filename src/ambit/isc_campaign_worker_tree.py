"""Place native worker operations in a witnessed Slurm job tree on one host and boot."""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace

from .isc_campaign_process_groups import ProcessGroups
from .schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent


def live_image(images: list, birth: int | None, at: int) -> dict | None:
    """An exec is evidence only for the process lifetime that performed it."""
    if birth is None:
        return None
    latest = None
    tied = False
    for image in images:
        if image["at"] > at:
            continue
        if latest is None or latest["at"] < image["at"]:
            latest, tied = image, False
        elif latest["at"] == image["at"]:
            tied = True
    if latest and not tied and latest.get("birth") == birth and birth <= latest["at"]:
        return latest
    return None


@dataclass(frozen=True)
class Branch:
    root: tuple
    uid: int
    leaf: int
    step: str
    rank: int | None
    evidence: tuple

    def matches(self, uid, leaf):
        return self.uid == uid and self.leaf == leaf


class WorkerTree:
    """Intervals of live membership, bounded by the clean process stream's end."""

    def __init__(self, replay, process, execs, notices, through, groups=None):
        self.through = through
        self.history = defaultdict(list)
        if not replay.job or any(replay.health.get(k, {}).get("status") != "clean"
                                 for k in ("process", "success")):
            return

        groups = groups if groups is not None else ProcessGroups(process)
        handovers = defaultdict(list)
        for native in execs:
            if native.exec_pid != native.old_pid and native.exec_pid == native.tgid and not native.filename_truncated:
                handovers[native.exec_pid, native.old_pid, native.cgroup_id, native.filename].append(native)

        events = [(r.common.boot_ns, 0, r.common.sequence, r) for r in process]
        events.extend((n["callback_ns"], 1, i, n) for i, n in enumerate(notices)
                      if str(n["job_id"]) == replay.job)
        events.extend((r.boot_ns, 2, r.sequence, r) for r in execs)
        seeds, tasks, active, departed, transfers = {}, {}, {}, {}, {}
        script = f"/var/spool/slurmd/job{replay.job}/slurm_script".encode()
        ssh = {b"sshd", b"sshd-session", b"sshd-auth"}

        def change(pid, at, branch):
            if branch is None:
                active.pop(pid, None)
            else:
                active[pid] = branch
            self.history[pid].append((at, branch))

        for at, kind, _, row in sorted(events, key=lambda e: e[:3]):
            if kind == 1:
                pid = row["task_pid"]
                if pid in seeds:
                    if pid in tasks and tasks[pid] != row:
                        seeds.pop(pid)
                    else:
                        tasks[pid] = row
                continue
            if kind == 2:
                pid, uid, leaf = row.tgid, row.uid, row.cgroup_id
                ref = replay.evidence("success/events.jsonl", ordinal=row.sequence)
                if pid != row.exec_pid:
                    continue
                transfer = transfers.pop(pid, None)
                if row.old_pid != row.exec_pid:
                    if transfer and transfer[0] == row.sequence:
                        previous = transfer[1]
                        if previous.matches(uid, leaf):
                            change(pid, at, replace(previous, evidence=(*previous.evidence, ref)))
                if not uid or not leaf or row.filename.rsplit(b"/", 1)[-1] in ssh:
                    change(pid, at, None)
                    seeds.pop(pid, None)
                    continue
                branch = active.get(pid)
                if branch:
                    if not branch.matches(uid, leaf):
                        change(pid, at, None)
                    continue
                if pid not in seeds or row.exec_pid != row.old_pid or row.filename_truncated:
                    continue
                born, birth_ref = seeds[pid]
                if row.filename == script:
                    step, rank, refs = "batch", None, (birth_ref, ref)
                elif pid in tasks:
                    n = tasks[pid]
                    step, rank = str(n["step_id"]), n["global_task_id"]
                    refs = (birth_ref, replay.evidence("notices.jsonl", task_pid=pid,
                                                       callback_ns=n["callback_ns"]), ref)
                else:
                    continue
                change(pid, at, Branch((pid, born), uid, leaf, step, rank, refs))
                seeds.pop(pid)
                continue

            event, common = row.event, row.common
            ref = replay.evidence("process/events.jsonl", ordinal=common.sequence)
            if isinstance(event, ForkEvent):
                pid = event.child_pid
                parent = active.get(event.parent_pid)
                for target, pending in list(transfers.items()):
                    if pending[2] == pid:
                        transfers.pop(target)
                for table in (seeds, tasks, departed, transfers):
                    table.pop(pid, None)
                if common.uid == 0 and event.parent_comm == b"slurmstepd":
                    seeds[pid] = (at, ref)
                if parent and event.parent_comm not in ssh and parent.matches(common.uid, common.cgroup_id):
                    change(pid, at, replace(parent, evidence=(*parent.evidence, ref)))
                else:
                    change(pid, at, None)
            elif isinstance(event, ExitEvent):
                pid = event.pid
                branch = active.get(pid)
                departed.pop(pid, None)
                if branch and branch.matches(common.uid, common.cgroup_id):
                    departed[pid] = (at, branch, ref)
                for table in (seeds, tasks, transfers):
                    table.pop(pid, None)
                # The exit event itself is the last event in this lifetime.
                change(pid, at + 1, None)
            elif isinstance(event, ExecEvent) and event.pid == event.old_pid:
                pid = event.pid
                transfers.pop(pid, None)
                branch = active.get(pid)
                if (event.filename_truncated or event.filename.rsplit(b"/", 1)[-1] in ssh
                        or branch and not branch.matches(common.uid, common.cgroup_id)):
                    change(pid, at, None)
                    seeds.pop(pid, None)
            elif isinstance(event, ExecEvent) and event.pid != event.old_pid:
                pid = event.pid
                leader = departed.pop(pid, None)
                old = active.get(event.old_pid)
                incumbent = active.get(pid)
                old_start = self.history[event.old_pid][-1][0] if old else None
                matches = handovers[pid, event.old_pid, common.cgroup_id, event.filename]
                for key in (pid, event.old_pid):
                    seeds.pop(key, None)
                    transfers.pop(key, None)
                    change(key, at, None)
                if (common.sequence in groups.handovers and old and leader and old_start < leader[0] < at and incumbent is None
                        and old.root == leader[1].root and leader[1].matches(common.uid, common.cgroup_id)
                        and len(matches) == 1 and at <= matches[0].boot_ns
                        and old.matches(common.uid, common.cgroup_id) and common.tgid == pid
                        and not event.filename_truncated):
                    prior = (*old.evidence, leader[2], ref)
                    transfers[pid] = (matches[0].sequence, replace(old, evidence=prior), event.old_pid)

    def missing_edge(self, pid: int, begin: int, end: int, uid: int, leaf: int) -> str:
        """First unproved membership predicate, called only after place returned None."""
        if not uid or not leaf:
            return "operation-to-actor-UID-and-leaf-cgroup"
        if not begin <= end <= self.through:
            return "operation-interval-to-closed-process-stream"
        history = self.history.get(pid, ())
        i = bisect_right(history, begin, key=lambda item: item[0]) - 1
        if i < 0 or history[i][1] is None:
            return "process-to-verified-batch-or-task-root"
        if i + 1 < len(history) and history[i + 1][0] <= end:
            return "single-process-branch-through-operation"
        if history[i][1].uid != uid:
            return "actor-UID-to-branch-UID"
        return "event-leaf-to-branch-cgroup"

    def place(self, pid: int, begin: int, end: int, uid: int, leaf: int) -> dict | None:
        if not uid or not leaf or not begin <= end <= self.through:
            return None
        history = self.history.get(pid, ())
        i = bisect_right(history, begin, key=lambda item: item[0]) - 1
        if i < 0 or i + 1 < len(history) and history[i + 1][0] <= end:
            return None
        branch = history[i][1]
        if branch is None or not branch.matches(uid, leaf):
            return None
        tree = dict(step=branch.step, evidence=list(branch.evidence))
        if branch.rank is not None:
            tree["rank"] = branch.rank
        return tree
