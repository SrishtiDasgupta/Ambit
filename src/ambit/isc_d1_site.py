"""Run one D1 node under the pinned E2 capture runtime."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime

NODES = ("white-lion-node1", "white-lion-node2")
VARIANTS = ("default", "poll", "local", "nice", "detached")
WORK = Path(__file__).resolve().parent
TRACE = Path("/sys/kernel/tracing/instances")


NETWORK_VARIANTS = {
    "no-dns": "benchmark-attribution-core-v1",
    "no-dns-connect": "filesystem-attribution-v1",
}


def schedule(series="base"):
    variants = {"base": VARIANTS, "dns": ("no-dns",), "dns-connect": tuple(NETWORK_VARIANTS)}[series]
    for threads in (1, 8):
        for repeat in range(3):
            offset = repeat % len(variants)
            modes = variants[offset:] + variants[:offset]
            for variant in modes:
                base = "off" if variant == "default" else "default"
                for member, mode in enumerate((base, variant, variant, base)):
                    yield threads, repeat, variant, member, mode


def output(*argv):
    return subprocess.check_output(argv, text=True, timeout=30).strip()


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def task_metrics(pid):
    proc = Path("/proc") / str(pid)
    stat = (proc / "stat").read_text().rsplit(") ", 1)[1].split()
    tasks = {}
    for task in sorted((proc / "task").iterdir()):
        status = dict(line.split(":", 1) for line in (task / "status").read_text().splitlines() if ":" in line)
        tasks[task.name] = dict(voluntary=int(status["voluntary_ctxt_switches"]),
                                involuntary=int(status["nonvoluntary_ctxt_switches"]),
                                wakeups=0)
    return dict(pid=pid, lifetime=int(stat[19]), cpu_ticks=int(stat[11])+int(stat[12]), tasks=tasks)


def snapshot(pids):
    return dict(monotonic_ns=time.monotonic_ns(), clock_ticks=os.sysconf("SC_CLK_TCK"),
                cpu=[int(i) for i in Path("/proc/stat").read_text().splitlines()[0].split()[1:]],
                interrupts=Path("/proc/interrupts").read_text(),
                softirqs=Path("/proc/softirqs").read_text(),
                nfs=Path("/proc/self/mountstats").read_text(),
                rpc=Path("/proc/net/rpc/nfs").read_text(),
                observer={role: task_metrics(pid) for role, pid in pids.items()})


def start_wakeups(trace, processes):
    tids = sorted(int(tid) for proc in processes.values() for tid in proc["tasks"])
    trace.mkdir()
    (trace / "tracing_on").write_text("0")
    (trace / "buffer_size_kb").write_text("8192")
    event = trace / "events/sched/sched_wakeup"
    (event / "filter").write_text(" || ".join(f"pid == {tid}" for tid in tids) or "pid == 0")
    (event / "enable").write_text("1")
    (trace / "tracing_on").write_text("1")


def finish_wakeups(trace, processes):
    (trace / "tracing_on").write_text("0")
    counts = {tid: task for proc in processes.values() for tid, task in proc["tasks"].items()}
    text = (trace / "trace").read_text()
    for tid in re.findall(r"sched_wakeup:.*?\bpid=(\d+)", text):
        if tid in counts:
            counts[tid]["wakeups"] += 1
    stats = {path.parent.name: path.read_text() for path in trace.glob("per_cpu/cpu*/stats")}
    if not stats or any(int(n) for value in stats.values()
                        for n in re.findall(r"(?:overrun|dropped events):\s*(\d+)", value)):
        raise ValueError("scheduler wake-up trace overflowed or lacks loss counters")
    return stats


def descendants():
    pids = {}
    def visit(pid, collector_pids):
        children = Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
        for child in map(int, children):
            if child not in collector_pids:
                path = Path(f"/proc/{child}/cmdline").read_bytes()
                if b"observer_recording_worker" in path or b"observer_delivery_worker" in path:
                    pids[f"storage-{child}"] = child
            visit(child, collector_pids)
    return pids, visit


def profile_setup(profile, mode, capture):
    original = capture.subprocess.Popen
    if mode in NETWORK_VARIANTS:
        profile["source_selection"] = NETWORK_VARIANTS[mode]
    if mode == "local":
        archive = WORK / "local-archive"
        archive.mkdir(mode=0o700, exist_ok=True)
        if output("findmnt", "-n", "-o", "FSTYPE", "--target", str(archive)).startswith("nfs"):
            raise ValueError("local arm has NFS archive")
        original_spool = Path(profile["storage"]["spool"])
        spool = original_spool.with_name(original_spool.name + "-" + WORK.name)
        spool.mkdir(mode=0o700, exist_ok=True)
        if spool.stat().st_dev != original_spool.stat().st_dev:
            raise ValueError("local archive arm would change the spool device")
        profile["storage"] = dict(profile["storage"], archive=str(archive), spool=str(spool))
    collectors = {str(profile[key]): key for key in ("process_collector", "successful_exec_collector",
                                                    "filesystem_collector", "network_dns_collector",
                                                    "network_connect_shutdown_collector")}
    def launch(argv, *args, **kwargs):
        role = collectors.get(str(argv[0]))
        if role and mode in ("poll", "detached"):
            argv = list(argv)
            if mode == "poll":
                if role == "filesystem_collector":
                    argv[6] = "100000"
                for option, value in (("--drain-interval-us", "100000"), ("--poll-ms", "100")):
                    if option in argv:
                        argv[argv.index(option)+1] = value
            if mode == "detached" or role == "network_dns_collector":
                kwargs["env"] = dict(kwargs["env"], LD_PRELOAD=str(WORK / "collector.so"),
                                     AMBIT_D1_COLLECTOR_MODE="detached" if mode == "detached" else "dns-poll")
        return original(argv, *args, **kwargs)
    capture.subprocess.Popen = launch
    return original


def verify_attachment(work, site, pids, mode):
    from isc_perf_probe import bpf_state
    inventory = str(work / "inventory")
    if mode == "off":
        programs = json.loads(output(inventory, "programs"))
        if set(site["qualified_sensor_tags"]) & {p["tag"] for p in programs}:
            raise ValueError("qualified observer program running in OFF")
        return programs
    if mode == "detached":
        # Inspect descriptors rather than calling the link-specific v1 reader,
        # since legacy perf hooks and raw tracepoints must both be absent.
        result = {}
        for role, pid in pids.items():
            fds = sorted(os.readlink(path) for path in Path(f"/proc/{pid}/fd").iterdir())
            if not any("bpf-map" in fd for fd in fds) or any(
                    x in fd for fd in fds for x in ("bpf-link", "perf_event", "bpf-raw-tracepoint")):
                raise ValueError(f"{role} is not a detached running collector")
            result[role] = fds
        return result
    state = bpf_state(pids, inventory)
    for role, sensor in state.items():
        expected = {p["id"] for p in sensor["programs"]}
        attached = {link["prog_id"] for link in sensor["links"] + sensor.get("tracepoint_fds", [])}
        if not expected or attached != expected:
            raise ValueError(f"unverified live E2 attachment for {role}")
    return state


def run_loop(threads, iterations, group=None):
    account = pwd.getpwnam("user_srishti")
    def enter():
        if group is not None:
            (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(account.pw_name, account.pw_gid)
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    child = subprocess.Popen([WORK / "loop", str(threads), str(iterations)], preexec_fn=enter,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    if child.stdout.readline() != "ready\n":
        child.wait(timeout=10)
        raise ValueError("loop failed before readiness")
    return child


def release_loop(child):
    child.stdin.write("\n")
    child.stdin.close()


def loop_result(child):
    rows = [list(map(int, line.split())) for line in child.stdout.read().splitlines()]
    if child.wait(timeout=10) or not rows or any(len(row) != 4 for row in rows):
        raise ValueError("loop failed")
    return rows


def calibrate(threads):
    counts = []
    for _ in range(3):
        iterations = 500_000_000
        child = run_loop(threads, iterations)
        release_loop(child)
        rows = loop_result(child)
        elapsed = max(r[2] for r in rows) - min(r[1] for r in rows)
        counts.append(round(iterations * 60e9 / elapsed))
    return sorted(counts)[1], counts


def run_arm(root, site, profile, capture, slot, threads, repeat, variant, member, mode, count):
    arm = root / slot
    arm.mkdir()
    group = Path(profile["filesystem_capture_cgroup"]) / slot
    group.mkdir()
    trace = TRACE / slot
    benchmark = None
    notices = None
    hook = Path("/etc/slurm/plugstack.conf")
    report = dict(slot=slot, threads=threads, repeat=repeat, comparison=variant, member=member,
                  mode=mode, iterations=count, hook_sha256=hashlib.sha256(hook.read_bytes()).hexdigest())
    def start(binding):
        nonlocal benchmark
        collectors = binding["collector_pids"]
        if set(collectors) != (set() if mode == "off" else set(capture.capture_channels(profile))):
            raise ValueError("unexpected collector set")
        for pid in collectors.values():
            for task in Path(f"/proc/{pid}/task").iterdir():
                tid = int(task.name)
                want = 0 if mode == "nice" else -5
                os.setpriority(os.PRIO_PROCESS, tid, want)
                if (os.getpriority(os.PRIO_PROCESS, tid) != want or
                        sorted(os.sched_getaffinity(tid)) != profile["recording_policy"]["cpu_affinity"]):
                    raise ValueError("native collector placement or priority disagrees")
        if mode == "detached":
            time.sleep(.25)
        report["attachment_before"] = verify_attachment(WORK, site, collectors, mode)
        pids, visit = descendants()
        if collectors:
            pids["capture-owner"] = os.getpid()
            pids["notice-owner"] = notices.pid
            visit(os.getpid(), set(collectors.values()))
        pids.update(collectors)
        benchmark = run_loop(threads, count, group)
        report["before"] = snapshot(pids)
        start_wakeups(trace, report["before"]["observer"])
        release_loop(benchmark)
    def finished():
        if benchmark is None or benchmark.poll() is None:
            return False
        if "after" not in report:
            pids = {r: v["pid"] for r, v in report["before"]["observer"].items()}
            report["after"] = snapshot(pids)
            report["wake_trace_stats"] = finish_wakeups(trace, report["after"]["observer"])
            collectors = {r: p for r, p in pids.items() if not r.startswith("storage-") and not r.endswith("-owner")}
            report["attachment_after"] = verify_attachment(WORK, site, collectors, mode)
        return True
    popen = profile_setup(profile, mode, capture)
    try:
        if mode == "off":
            start({"collector_pids": {}})
            benchmark.wait(timeout=240)
            finished()
        else:
            from src.ambit.observer_capture_storage import module_command
            endpoint = arm / "socket"
            endpoint.mkdir(mode=0o700)
            notices = subprocess.Popen([*module_command("src.ambit.slurm_observer_service"),
                                        "--socket", str(endpoint / "s"),
                                        "--output", str(arm / "notices"),
                                        "--maximum-seconds", "300"],
                                       stdout=subprocess.PIPE, text=True)
            if json.loads(notices.stdout.readline())["status"] != "receiver-ready":
                raise ValueError("notice receiver did not become ready")
            report["terminal"] = capture.run_passive_node_capture(
                profile, arm / "capture", session_id=slot, on_ready=start, stop_requested=finished)
        if not finished():
            raise ValueError(f'loop or capture failed before completion: {report.get("terminal", {}).get("errors")}')
        report["lanes"] = loop_result(benchmark)
        if len(report["lanes"]) != threads:
            raise ValueError("incorrect worker count")
    except Exception as error:
        report["error"] = repr(error)
        report["traceback"] = traceback.format_exc()
    finally:
        if benchmark is not None and benchmark.poll() is None:
            benchmark.kill()
            benchmark.wait(timeout=10)
        if notices is not None:
            notices.terminate()
            report["notice_exit"] = notices.wait(timeout=10)
        capture.subprocess.Popen = popen
        if trace.exists():
            (trace / "tracing_on").write_text("0")
            trace.rmdir()
        group.rmdir()
        if hashlib.sha256(hook.read_bytes()).hexdigest() != report["hook_sha256"]:
            report["error"] = "active hook changed during diagnostic"
        write(arm / "arm.json", report)
    return report


def main():
    host = os.uname().nodename
    if os.geteuid() or host not in NODES or os.cpu_count() != 8:
        raise ValueError("invalid D1 operator or node")
    site = json.loads((WORK / "site.json").read_bytes())
    staged = site["staged"]
    path = Path("/opt/ambit/slurm-observer") / staged["releases"]["128-shared-default"]
    if hashlib.sha256((path / "runtime.pyz").read_bytes()).hexdigest() != staged["artifacts"]["runtime.pyz"]:
        raise ValueError("E2 archive mismatch")
    sys.path[:0] = [str(path / "runtime.pyz"), str(WORK)]
    from src.ambit.slurm_observer_release import verify_release
    from src.ambit import slurm_observer_capture as capture
    verified = verify_release(path)
    if verified["artifacts"] != staged["artifacts"]:
        raise ValueError("E2 release mismatch")
    owner = Path("/run/ambit-slurm-observer")
    if any((owner / name).exists() for name in ("s", "owner.json")) or output("squeue", "-h"):
        raise ValueError("active observer or Slurm job")
    root = WORK / "results"
    root.mkdir()
    action = sys.argv[1] if len(sys.argv) > 1 else "measure"
    if action not in ("qualify", "measure"):
        raise ValueError("unrecognized D1 action")
    series = sys.argv[2] if len(sys.argv) > 2 else "base"
    cells = list(schedule(series))
    if action == "qualify":
        modes = ("off", *VARIANTS) if series == "base" else ("off", *dict.fromkeys(cell[-1] for cell in cells))
        cells = [(1, 0, mode, 0, mode) for mode in modes]
        counts = {1: (1_500_000_000, [])}
    else:
        counts = {threads: calibrate(threads) for threads in (1, 8)}
    write(root / "design.json", dict(host=host, series=series, calibration=counts, cells=cells,
                                    release=verified["release_id"], platform=staged["platform"]))
    for index, cell in enumerate(cells, start=1):
        live = dict(part.split("=", 1) for part in output(
            "scontrol", "show", "reservation", "ambit-d1-20261206", "--oneliner").split()
            if "=" in part)
        if (live.get("State") != "ACTIVE" or live.get("Nodes") != "white-lion-node[1-2]"
                or datetime.fromisoformat(live["EndTime"]).timestamp() < time.time() + 300):
            raise ValueError("insufficient active reservation for the next arm")
        slot = f"d1-{host[-1]}-{WORK.name.split('-')[-1]}-{index:03d}"
        report = run_arm(root, site, dict(verified["capture_profile"]), capture, slot, *cell,
                         counts[cell[0]][0])
        print(slot, cell, report.get("error", "closed"), flush=True)
        if action == "qualify" and (report.get("error") or
                (cell[-1] != "off" and not report["terminal"]["capture_lifecycle_complete"])):
            raise ValueError(f"qualification failed: {slot}")


if __name__ == "__main__":
    main()
