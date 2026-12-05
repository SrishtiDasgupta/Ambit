"""White Lion Stage P measurements using the released continuous capture path."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

STAGE = "obs-stage-isc-e1-native-001"
HOSTS = ("white-lion-login", "white-lion-node4")
SELECTION = {"off": None, "full": None, "minus-transfer": "benchmark-minus-transfer-v1",
             "minus-dns": "benchmark-minus-dns-v1", "core": "benchmark-attribution-core-v1"}
MODES = ("local", "pipe", "tcp", "udp", "unix", "open", "connect", "exec")
ZONE = ZoneInfo("Europe/Berlin")
START = datetime(2026, 12, 5, 9, 15, tzinfo=ZONE).timestamp()
STOP = datetime(2026, 12, 5, 16, tzinfo=ZONE).timestamp()


def save(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, sort_keys=True)
        file.write("\n")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def proc_metrics(pid: int) -> dict:
    root = Path("/proc") / str(pid)
    stat = (root / "stat").read_text().rsplit(") ", 1)[1].split()
    rss = next(line for line in (root / "status").read_text().splitlines() if line.startswith("VmHWM:"))
    tasks = {}
    for task in sorted((root / "task").iterdir()):
        sched = dict(line.split(":", 1) for line in (task / "sched").read_text().splitlines() if ":" in line)
        values = {key.strip(): value.strip() for key, value in sched.items()}
        tasks[task.name] = {key: int(values[key]) if key in values else None
                            for key in ("se.statistics.nr_wakeups", "nr_switches")}
    io = {key: int(value) for key, value in (line.split(":") for line in (root / "io").read_text().splitlines())}
    return dict(pid=pid, start_ticks=int(stat[19]), cpu_ticks=int(stat[11])+int(stat[12]),
                peak_rss_kib=int(rss.split()[1]), tasks=tasks, io=io)


def bpf_state(pids: dict, bpftool: str) -> dict:
    def inspect(*argv):
        return json.loads(subprocess.check_output([bpftool, *argv]))
    programs = {item["id"]: item for item in inspect("programs")}
    result = {}
    for role, pid in pids.items():
        owned = {"prog_id": set(), "map_id": set(), "link_id": set()}
        for entry in (Path("/proc") / str(pid) / "fdinfo").iterdir():
            for line in entry.read_text().splitlines():
                key, _, value = line.partition(":")
                if key in owned:
                    owned[key].add(int(value))
        if not owned["prog_id"] or not owned["map_id"]:
            raise ValueError(f"{role} has no owned BPF program or map")
        maps = inspect("maps", role, *(str(i) for i in sorted(owned["map_id"])))
        result[role] = dict(programs=[programs[i] for i in sorted(owned["prog_id"])],
                            maps=maps, links=[inspect("link", str(i)) for i in sorted(owned["link_id"])])
        if role == "success" and owned["prog_id"] - {link["prog_id"] for link in result[role]["links"]}:
            descriptors = Path("/proc") / str(pid) / "fd"
            result[role]["tracepoint_fds"] = [
                inspect("write-tracepoint", str(pid), entry.name) for entry in sorted(descriptors.iterdir())
                if str(entry.readlink()) == "anon_inode:[perf_event]"]
    return result


def _start_ticks(pid: int) -> int | None:
    try:
        # A zombie has no running executable. The session owner can reap it
        # while a diagnostic snapshot is in progress.
        stat = (Path("/proc") / str(pid) / "stat").read_text().rsplit(") ", 1)[1].split()
        return None if stat[0] in ("Z", "X") else int(stat[19])
    except (FileNotFoundError, ProcessLookupError):
        return None


def live_snapshot(pids: dict, starts: dict, bpftool: str) -> tuple[dict, dict]:
    def surviving(candidates):
        return {r: pid for r, pid in candidates.items() if starts[r] is not None and _start_ticks(pid) == starts[r]}
    live = surviving(pids)
    while live:
        try:
            metrics = {r: proc_metrics(pid) for r, pid in live.items()}
            native = bpf_state(live, bpftool)
        except (OSError, ValueError, KeyError, StopIteration, subprocess.CalledProcessError):
            remaining = surviving(live)
            if live == remaining:
                raise
            live = remaining
            continue
        remaining = surviving(live)
        return ({r: native[r] for r in remaining}, {r: metrics[r] for r in remaining})
    return {}, {}


def block_deadlines(work_deadline: float | None) -> tuple[float, float]:
    if work_deadline is None:
        return STOP - 600, STOP - 180
    if not math.isfinite(work_deadline) or work_deadline <= START:
        raise ValueError("invalid experiment workload deadline")
    return work_deadline, work_deadline


def benchmark_families(offered_rate: int | None, families: tuple[str, ...] | None) -> tuple[str, ...]:
    if families is None:
        return MODES if offered_rate is None else ('rate',)
    if offered_rate is not None or not families or len(set(families)) != len(families) or set(families)-set(MODES):
        raise ValueError('invalid fixed timing benchmark selection')
    return families


def block(root: Path, group: Path, arm: Path, affinity: list[int], bpftool: str,
          offered_rate: int | None = None, *, work_deadline: float | None = None,
          families: tuple[str, ...] | None = None) -> None:
    last_start, hard_stop = block_deadlines(work_deadline)
    pids = json.loads((arm / "pids.json").read_bytes())
    lifetimes = arm / "lifetimes.json"
    starts = json.loads(lifetimes.read_bytes()) if lifetimes.exists() else None
    def snapshot():
        if starts is not None:
            return live_snapshot(pids, starts, bpftool)
        return bpf_state(pids, bpftool) if pids else {}, {n:proc_metrics(pid) for n,pid in pids.items()}
    account = pwd.getpwnam("user_srishti")
    def child_setup():
        (group / "cgroup.procs").write_text(str(os.getpid()))
        os.sched_setaffinity(0, affinity)
        if sorted(os.sched_getaffinity(0)) != affinity:
            raise ValueError("workload CPU placement differs")
        os.initgroups(account.pw_name, account.pw_gid)
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    modes = benchmark_families(offered_rate, families)
    single = root / "single-workload.json"
    if single.exists():
        name = json.loads(single.read_bytes())
        if families is not None or offered_rate is not None or name not in MODES or not root.name.startswith("ambit-p3-s-"):
            raise ValueError("invalid supplemental workload")
        modes = (name,)
    for mode in modes:
        path = arm / (mode + ".json")
        if not START <= time.time() < last_start:
            raise TimeoutError("window closed to new benchmark cells")
        before_bpf, before = snapshot()
        start = time.monotonic_ns()
        args = [mode, "100000", "1000"] if offered_rate is None else [str(offered_rate), "5000"]
        proc = subprocess.run([root / "bench", *args], cwd="/tmp", env={"LC_ALL": "C"},
                              preexec_fn=child_setup, capture_output=True, timeout=min(600, max(0,hard_stop-time.time())))
        end = time.monotonic_ns()
        after_bpf, after = snapshot()
        if offered_rate is not None:
            bins = json.loads(proc.stdout) if proc.returncode == 0 else []
            save(path, dict(offered_round_trips_per_second=offered_rate, bins=bins,
                            bpf_before=before_bpf, bpf_after=after_bpf, rc=proc.returncode,
                            stderr=proc.stderr.decode(errors="replace")))
            if proc.returncode or len(bins) != 3 or any(
                    b["elapsed_ns"] < 5_000_000_000 or b["round_trips"] <= 0 for b in bins):
                raise ValueError("incomplete rate workload")
            continue
        rows = [json.loads(line) for line in proc.stdout.splitlines()]
        save(path, dict(mode=mode, start_ns=start, end_ns=end, operations=rows,
                        collector_before=before, collector_after=after, bpf_before=before_bpf,
                        bpf_after=after_bpf, rc=proc.returncode, stderr=proc.stderr.decode(errors="replace")))
        if proc.returncode:
            raise RuntimeError(f"{mode} benchmark returned {proc.returncode}")
        if len(rows) != (1 if mode in ("connect", "exec") else 2) or any(row["iterations"] != 100000 for row in rows):
            raise ValueError("benchmark count differs")


def run(root: Path, variant: str, host: str, bpftool: str, offered_rate: int | None = None) -> None:
    if (os.geteuid() != 0 or host != os.uname().nodename or host not in HOSTS or
            not START <= time.time() < STOP - 600):
        raise ValueError("benchmark host, identity or window differs")
    baseline = json.loads((root / "baseline.json").read_bytes())
    installed = Path("/opt/ambit/slurm-observer") / baseline["release_id"]
    original = installed / "runtime.pyz"
    selected = baseline if variant in ("off", "full") else json.loads((root / (variant + ".json")).read_bytes())
    release_dir = installed.parent / selected["release_id"]
    runtime = release_dir / "runtime.pyz"
    if digest(original) != baseline["artifacts"]["runtime.pyz"]:
        raise ValueError("installed E1 runtime changed")
    sys.path.insert(0, str(runtime))
    from src.ambit.slurm_observer_release import verify_release
    from src.ambit.slurm_observer_capture import capture_channels, run_passive_node_capture
    if verify_release(installed) != baseline or verify_release(release_dir) != selected:
        raise ValueError("Stage D manifest differs")
    profile = selected["capture_profile"]
    delivery = root.name.startswith("ambit-p3-")
    selection = "benchmark-minus-transfer-v1" if delivery and variant == "default" else SELECTION[variant]
    if (profile.get("source_selection") != selection or
            any(base_pin != selected["artifacts"][role] for role, base_pin in baseline["artifacts"].items()
                if role != "runtime.pyz")):
        raise ValueError("benchmark sensor bytes or source set differs")
    arm = root / variant
    arm.mkdir(mode=0o700)
    original_affinity = sorted(os.sched_getaffinity(0))
    app_cpus = [0] if delivery else original_affinity
    reserved = profile.get("recording_policy", {}).get("cpu_affinity", [])
    if delivery and (reserved != ([15] if host == HOSTS[0] else [1]) or
                     not set(app_cpus + reserved) <= set(original_affinity) or set(app_cpus) & set(reserved)):
        raise ValueError("P3 placement differs")
    session = f"{root.name}-{variant}"
    group = Path(profile["filesystem_capture_cgroup"]) / session
    active_hook = Path("/etc/slurm/plugstack.conf")
    before_hook = digest(active_hook)
    owner = Path("/run/ambit-slurm-observer")
    if any((owner / name).exists() for name in ("owner.json", "s")):
        raise ValueError("an observer already owns the host")
    group.mkdir()
    proc = None
    def ready(binding):
        nonlocal proc
        pids = binding["collector_pids"]
        if set(pids) != (set() if variant == "off" else set(capture_channels(profile))):
            raise ValueError("live collector set differs from planned arm")
        if delivery:
            starts = {role:_start_ticks(pid) for role,pid in pids.items()}
            if any(v is None for v in starts.values()):
                raise ValueError("collector exited before readiness")
            save(arm / "lifetimes.json", starts)
            thread_masks = {role: {t.name: sorted(os.sched_getaffinity(int(t.name)))
                                   for t in (Path("/proc") / str(pid) / "task").iterdir()} for role, pid in pids.items()}
            if any(mask != reserved for threads in thread_masks.values() for mask in threads.values()):
                raise ValueError("live collector CPU placement differs from the release")
            save(arm / "placement.json", dict(collector_threads=thread_masks, workload=app_cpus, observer=reserved))
        save(arm / "pids.json", pids)
        proc = subprocess.Popen([sys.executable, "-I", "-S", "-B", __file__, "block", str(root),
                                 str(group), str(arm), json.dumps(app_cpus), bpftool,
                                 *([] if offered_rate is None else [str(offered_rate)])],
                                start_new_session=True)
    report = dict(host=host, mode=variant, base_release=baseline["release_id"], release=selected["release_id"],
                  artifacts=selected["artifacts"],
                  runtime_sha256=digest(runtime), profile=profile, workload_uid=pwd.getpwnam("user_srishti").pw_uid,
                  workload_sha256=digest(root / "bench"), workload_source_sha256=digest(root / "bench.c"),
                  workload_affinity=app_cpus, workload_cgroup=str(group), tick_hz=os.sysconf("SC_CLK_TCK"),
                  boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(), kernel=os.uname().release)
    try:
        if variant == "off":
            save(arm / "bpf-off.json", json.loads(subprocess.check_output([bpftool, "programs"])))
            ready({"collector_pids": {}})
        else:
            if "recording_policy" in profile:
                os.sched_setaffinity(0, profile["recording_policy"]["cpu_affinity"])
            terminal = run_passive_node_capture(profile, arm / "capture", session_id=session, trusted_uid=0,
                on_ready=ready, stop_requested=lambda: (proc is not None and proc.poll() is not None)
                or time.time() >= STOP-180)
            report["terminal"] = terminal
        if proc is None or proc.wait(timeout=max(1, STOP-time.time()-120)) != 0:
            raise ValueError("workload block failed or never started")
    except Exception as exc:
        report["error"] = repr(exc)
        raise
    finally:
        if proc is not None and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=10)
        os.sched_setaffinity(0, original_affinity)
        group.rmdir()
        report.update(predecessor_before=before_hook, predecessor_after=digest(active_hook))
        save(arm / "report.json", report)
        if report["predecessor_after"] != before_hook:
            raise ValueError("predecessor hook changed")


if __name__ == "__main__":
    if sys.argv[1] == "snapshot":
        identities = json.loads(sys.argv[3])
        pids = {role: row["pid"] for role, row in identities.items()}
        bpf = bpf_state(pids, sys.argv[2])
        metrics = {role: proc_metrics(pid) for role, pid in pids.items()}
        if any(metrics[role]["start_ticks"] != row["start_ticks"] for role, row in identities.items()):
            raise ValueError("collector lifetime differs from live readiness witness")
        print(json.dumps(dict(metrics=metrics, bpf=bpf, host=os.uname().nodename,
                              tick_hz=os.sysconf("SC_CLK_TCK"), monotonic_ns=time.monotonic_ns())))
    elif sys.argv[1] == "block":
        _, _, work, scope, out, cpus, tool, *rate = sys.argv
        block(Path(work), Path(scope), Path(out), json.loads(cpus), tool, int(rate[0]) if rate else None)
    else:
        _, _, work, mode, host_name, tool, *rate = sys.argv
        run(Path(work), mode, host_name, tool, int(rate[0]) if rate else None)
