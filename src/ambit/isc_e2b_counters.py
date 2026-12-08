"""Measure cgroup syscall counts and guest network packet deltas for OFF arms."""
from __future__ import annotations

import os
from pathlib import Path
import resource
import select
import signal
import subprocess
import time

TRACE = Path("/sys/kernel/tracing/events")
CGROUP = Path("/sys/fs/cgroup")
OPEN = ("open", "openat", "openat2", "creat")
RAW = "raw_syscalls:sys_enter"
EXEC = "sched:sched_process_exec"


def packets() -> dict[str, tuple[int, int]]:
    result = {}
    for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
        device, counts = line.split(":", 1)
        fields = counts.split()
        result[device.strip()] = int(fields[1]), int(fields[9])
    return result


def event_plan(root: Path = TRACE) -> list[str]:
    opens = [name for name in OPEN if (root / f"syscalls/sys_exit_{name}/id").exists()]
    if not opens:
        raise ValueError("the kernel exposes no successful-open counters")
    result = ["-e", f"{RAW},syscalls:sys_enter_*,{EXEC}"]
    for name in opens:
        result.extend(("-e", f"syscalls:sys_exit_{name}", "--filter", "ret >= 0"))
    return result


def parse(text: str, seconds: float) -> dict:
    if seconds <= 0:
        raise ValueError("invalid event-rate window")
    counts = {}
    for line in text.splitlines():
        fields = line.split("|")
        if len(fields) < 3 or not fields[2].startswith(("syscalls:", "raw_syscalls:", "sched:")):
            continue
        name = fields[2]
        if name in counts:
            raise ValueError(f"duplicate perf event {name}")
        counts[name] = int(fields[0]) if fields[0].isdigit() else None
    named = {k.removeprefix("syscalls:sys_enter_"): v for k, v in counts.items()
             if k.startswith("syscalls:sys_enter_")}
    successful_opens = {k.removeprefix("syscalls:sys_exit_"): v for k, v in counts.items()
                        if k.startswith("syscalls:sys_exit_")}
    raw = counts.get(RAW)
    known = sum(count for count in named.values() if count is not None)

    def combine(values: list[int | None]) -> int | None:
        return sum(values) if values and all(value is not None for value in values) else None

    summary = dict(syscall_entries=raw, named_syscall_entries_count=known, successful_execs=counts.get(EXEC),
                   connect_attempts=named.get("connect"),
                   open_attempts=combine([named.get(name) for name in successful_opens]),
                   successful_opens=combine(list(successful_opens.values())),
                   unresolved_syscall_entries=raw - known if raw is not None else None)
    if summary["unresolved_syscall_entries"] is not None and summary["unresolved_syscall_entries"] < 0:
        raise ValueError("named syscall counts exceed the raw syscall counter")
    return dict(counts=counts, named_syscalls=named, successful_opens_by_type=successful_opens, summary=summary,
                rates_per_second={key: value / seconds if value is not None else None
                                  for key, value in summary.items()})


class Counters:
    def __init__(self, path: Path, cgroup: Path) -> None:
        self.path = path
        self.cgroup = cgroup
        self.process = None
        self.control_fd = self.ack_fd = None

    def send(self, command: str) -> None:
        os.write(self.control_fd, command.encode() + b"\n")
        deadline = time.monotonic() + 30
        ack = bytearray()
        while time.monotonic() < deadline and select.select(
                [self.ack_fd], [], [], max(0, deadline - time.monotonic()))[0]:
            chunk = os.read(self.ack_fd, 32)
            if not chunk:
                break
            ack.extend(chunk.replace(b"\0", b""))
            if ack == b"ack\n":
                return
            if not b"ack\n".startswith(ack):
                raise ValueError(f"invalid perf response to {command}: {bytes(ack)!r}")
        raise TimeoutError(f"perf did not acknowledge {command}: {bytes(ack)!r}")

    def start(self) -> None:
        control_read, self.control_fd = os.pipe()
        self.ack_fd, ack_write = os.pipe()
        relative = self.cgroup.relative_to(CGROUP)
        argv = ["/usr/bin/perf", "stat", "-a", "-D", "-1", "--no-big-num", "-x", "|",
                "-o", str(self.path / "perf.csv"), "--control", f"fd:{control_read},{ack_write}",
                *event_plan(), "--for-each-cgroup", f"^{relative}$", "--", "/usr/bin/sleep", "1500"]
        try:
            _, limit = resource.getrlimit(resource.RLIMIT_NOFILE)
            resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))
            with (self.path / "perf.stderr").open("xb") as stderr:
                self.process = subprocess.Popen(argv, stderr=stderr, pass_fds=(control_read, ack_write),
                                                start_new_session=True)
        finally:
            os.close(control_read)
            os.close(ack_write)
        self.send("enable")
        self.network_begin = packets()
        self.begin = time.monotonic_ns()

    def finish(self) -> dict:
        end = time.monotonic_ns()
        network_end = packets()
        self.send("disable")
        self.close()
        seconds = (end - self.begin) / 1e9
        raw = (self.path / "perf.csv").read_text()
        result = parse(raw, seconds)
        if any(result["summary"][key] is None for key in
               ("syscall_entries", "open_attempts", "successful_opens", "successful_execs", "connect_attempts")):
            raise ValueError("a required cgroup counter was unavailable")
        result["packet_delta"] = {name: dict(rx=end_rx - self.network_begin[name][0],
                                             tx=end_tx - self.network_begin[name][1])
                                  for name, (end_rx, end_tx) in network_end.items()
                                  if name in self.network_begin}
        result["packet_rates_per_second"] = {
            name: dict(rx=delta["rx"] / seconds, tx=delta["tx"] / seconds)
            for name, delta in result["packet_delta"].items()
        }
        return dict(result, begin_monotonic_ns=self.begin, end_monotonic_ns=end,
                    duration_seconds=seconds, cgroup=str(self.cgroup),
                    scope="job cgroup across the gated scientific step, including step startup and teardown",
                    packet_scope="guest interfaces", raw_perf=raw,
                    stderr=(self.path / "perf.stderr").read_text())

    def close(self) -> None:
        if self.process is not None and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGINT)
            self.process.wait(timeout=10)
        for fd in (self.control_fd, self.ack_fd):
            if fd is not None:
                os.close(fd)
        self.control_fd = self.ack_fd = None
