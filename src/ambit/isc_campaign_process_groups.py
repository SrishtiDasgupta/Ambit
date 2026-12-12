"""Reconstruct thread groups within one host, boot and process-event stream."""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass

from .schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent


@dataclass(eq=False)
class Task:
    tid: int
    born: int
    parent: Task | None
    end: int | None = None
    group: Task | None = None
    invalid: bool = False
    observed_tgid: int | None = None


class ProcessGroups:
    """A group's birth and creator survive exec, including a change of leader."""

    def __init__(self, process: list, *, clean: bool = True):
        self.tasks = defaultdict(list)
        self.members = defaultdict(list)
        self.blocks = defaultdict(list)
        self.handovers = set()
        for row in sorted(process, key=lambda x: (x.common.boot_ns, x.common.sequence)):
            c, e = row.common, row.event
            at = c.boot_ns
            if isinstance(e, ExecEvent) and e.old_pid != e.pid:
                old = self._task(e.old_pid, at)
                leader = self._latest(e.pid, at)
                # sched_process_exec identifies the former TID, including when
                # this is its first recorded activity following its birth.
                if (clean and c.pid == c.tgid == e.pid and old and leader
                        and leader.end is not None and old.born <= leader.end < at
                        and self._join(old, leader)):
                    group = leader.group or leader
                    old.end = at - 1
                    replacement = Task(e.pid, at, old.parent, group=group, observed_tgid=e.pid)
                    self._add(replacement)
                    self.members[group].append(replacement)
                    self.handovers.add(c.sequence)
                else:
                    self.blocks[e.pid].append(at)
                    if old:
                        old.end = at - 1
                continue

            actor = self._task(c.pid, at)
            if actor:
                if actor.observed_tgid is not None and actor.observed_tgid != c.tgid:
                    actor.invalid = True
                actor.observed_tgid = c.tgid
            if actor and c.pid != c.tgid:
                leader = self._latest(c.tgid, at)
                if not leader or not self._join(actor, leader):
                    actor.invalid = True
            if isinstance(e, ForkEvent):
                old = self._task(e.child_pid, at)
                if old:
                    old.end = at - 1
                self._add(Task(e.child_pid, at, self._task(e.parent_pid, at), invalid=bool(old)))
            elif isinstance(e, ExitEvent) and actor and c.pid == e.pid:
                actor.end = at

    def _add(self, task):
        self.tasks[task.tid].append(task)

    def _latest(self, tid, at):
        lifetimes = self.tasks.get(tid, ())
        i = bisect_right(lifetimes, at, key=lambda t: t.born) - 1
        return lifetimes[i] if i >= 0 else None

    def _task(self, tid, at):
        task = self._latest(tid, at)
        if task and (task.end is None or at <= task.end) and not self._blocked(task, at):
            return task
        return None

    def _blocked(self, task, at):
        blocks = self.blocks.get(task.tid, ())
        i = bisect_right(blocks, at) - 1
        return task.invalid or (i >= 0 and blocks[i] >= task.born)

    def _join(self, member, leader):
        group = leader.group or leader
        if member.invalid or group.invalid or leader.invalid or group.born > member.born:
            return False
        if member.observed_tgid is not None and member.observed_tgid != group.tid:
            return False
        if member.group:
            return member.group is group
        # The creator must already belong to this particular group lifetime.
        # A TGID reused by an unrelated fork is insufficient.
        parent = member.parent
        if parent is None or (parent.group or parent) is not group:
            return False
        member.group = group
        self.members[group].append(member)
        return True

    def ancestry(self, pid: int, at: int) -> tuple:
        """Return (TGID, group birth, observation time) through witnessed creators."""
        task = self._latest(pid, at)
        if not task or self._blocked(task, at):
            return ()
        group = task.group or task
        if task.end is not None and at > task.end:
            if pid != group.tid or not any(m.born <= at and (m.end is None or at <= m.end)
                                           and not self._blocked(m, at) for m in self.members[group]):
                return ()
        chain = []
        while group and not self._blocked(group, at):
            chain.append((group.tid, group.born, at))
            at = group.born
            parent = group.parent
            group = (parent.group or parent) if parent else None
        return tuple(chain)
