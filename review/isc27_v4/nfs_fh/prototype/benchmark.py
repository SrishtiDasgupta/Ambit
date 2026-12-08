"""Paired open-cost experiment with the five frozen DEFAULT collectors."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

from qualify import WORK, enter, utc
from records import handles
from isc_poll100 import collector_launch, witness

FROZEN = "ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab"
ORIGINALS = Path("/opt/ambit/slurm-observer")
FIXTURE = Path("/nfshome/user_srishti/.ambit-nfs-fh-20261208")
RING = 134217728
MODES = ("off-frozen", "frozen-prototype")
ITERATIONS = 100000

sys.path.insert(0, str(WORK / "runtime.pyz"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def authenticate():
    path = WORK / "runtime.pyz"
    assert sha(path) == "a00eb365774a00aa27d4623afd543a02b928949f528f9faedbf80bb7c089ccb3"
    profile = json.loads((WORK / "profile.json").read_bytes())
    for key in [key.removesuffix("_sha256") for key in profile if key.endswith("_sha256")]:
        expected = profile[f"{key}_sha256"]
        candidates = [WORK / "frozen" / key, *sorted(ORIGINALS.glob(f"*/{key}"))]
        verified = next((p for p in candidates if p.is_file() and sha(p) == expected), None)
        if verified is None:
            raise ValueError(f"no local frozen artifact matches {key} {expected}")
        profile[key] = str(verified)
    assert profile["source_selection"] == "benchmark-minus-transfer-v1"
    assert profile["filesystem_ring_capacity_bytes"] == RING
    return profile


def schedule():
    for index in range(4):
        for contrast in MODES[::(-1 if index % 2 else 1)]:
            first, second = contrast.split("-")
            order = (first, second, second, first) if index % 2 == 0 else (second, first, first, second)
            yield contrast, index + 1, order


def run_arm(root, base, mode, slot, reverse):
    from src.ambit import slurm_observer_capture as capture
    from isc_perf_delivery_sweep import native_tails

    case = root / slot
    case.mkdir()
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(exist_ok=True)
    scope_name = f"nfs-fh-{root.name}-{slot}"
    group = parent / scope_name
    group.mkdir()
    out = None
    ordinary = subprocess.Popen
    timed = ("local", "nfs") if reverse else ("nfs", "local")
    steps = [("open", target, group) for target in timed]
    if mode != "off":
        steps += [("pipe", "outside", None), ("tcp", "outside", None)]
    steps = iter(steps)
    output = []
    collectors = {}
    row = dict(slot=slot, mode=mode, start_utc=utc())
    cpus = sorted(os.sched_getaffinity(0))
    profile = dict(base, capture_cgroup=str(group), observed_cgroup={
        "kind": "controller", "subject": scope_name, "host": os.uname().nodename,
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "cgroup_id": group.stat().st_ino,
    })
    profile["storage"] = dict(profile["storage"],
        spool=f"/var/lib/ambit/{scope_name}", archive=f"/nfshome/{scope_name}")
    if mode == "prototype":
        for role, name in (("filesystem_collector", "filesystem-prototype"), ("filesystem_bpf", "filesystem-prototype.bpf.o")):
            profile[role] = str(WORK / name)
            profile[role + "_sha256"] = sha(WORK / name)
    roles = {profile[role]: role for role in (
        "process_collector", "successful_exec_collector", "filesystem_collector",
        "network_dns_collector", "network_connect_shutdown_collector")}
    scratch = case / "timings.jsonl"
    log = case / "workload.stderr"
    handles_path = case / "handle.bin"
    active = None
    stage = None

    def execute():
        nonlocal active, stage
        stage = next(steps, None)
        if stage is None:
            return False
        workload, target, workload_group = stage
        filesystem = FIXTURE if target == "nfs" else Path("/var/tmp")
        argv = ["/usr/bin/taskset", "-c", str(cpus[0]), WORK / "timed-workload",
                workload, str(ITERATIONS), "1000"]
        active = ordinary(argv, preexec_fn=enter(workload_group),
                          env=dict(os.environ, AMBIT_NFS_BENCH_ROOT=str(filesystem)),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        return True

    def finished():
        if active is not None and active.poll() is not None:
            stdout, stderr = active.communicate()
            with scratch.open("a") as outstream, log.open("a") as errors:
                outstream.write(stdout)
                errors.write(stderr)
            if active.returncode:
                raise RuntimeError(f"timed workload failed in {stage[:2]}: {stderr}")
            wanted = {"open": ("existing_open_close", "missing_open"),
                      "pipe": ("pipe_read",), "tcp": ("tcp_send",)}[stage[0]]
            for item in map(json.loads, stdout.splitlines()):
                if item["operation"] in wanted:
                    if item["iterations"] != ITERATIONS:
                        raise ValueError("the timed workload iteration count differs")
                    output.append(dict(item, filesystem=stage[1]))
            return not execute()
        return False

    def ready(binding):
        pids = binding["collector_pids"]
        if set(pids) != {"process", "success", "filesystem", "network-connect", "network-dns"}:
            raise ValueError("benchmark collectors differ from DEFAULT")
        for pid in pids.values():
            for task in (Path("/proc") / str(pid) / "task").iterdir():
                os.setpriority(os.PRIO_PROCESS, int(task.name), -5)
        collectors.update(witness({role: {"pid": pid} for role, pid in pids.items()}, adapter=WORK/"poll100.so"))
        execute()

    def popen(argv, *args, **kwargs):
        role = roles.get(str(argv[0]))
        if role:
            argv, env = collector_launch(argv, role, kwargs["env"], WORK / "poll100.so")
            if role == "filesystem_collector" and mode == "prototype":
                env["AMBIT_NFS_FH_OUTPUT"] = str(handles_path)
            kwargs["env"] = env
        return ordinary(argv, *args, **kwargs)

    try:
        row["before_cpu_ticks"] = Path("/proc/stat").read_text().splitlines()[0]
        if mode == "off":
            execute()
            while not finished():
                time.sleep(.025)
        else:
            assert profile["recording_policy"]["cpu_affinity"] == cpus
            capture.subprocess.Popen = popen
            try:
                terminal = capture.run_passive_node_capture(profile, case/"capture", session_id=scope_name,
                                                             on_ready=ready, stop_requested=finished)
            finally:
                capture.subprocess.Popen = ordinary
            fs = json.loads((case/"capture/filesystem/collector-terminal.json").read_bytes())
            row.update(terminal=terminal, filesystem=fs, cadence=collectors, native_tails=native_tails({"terminal":terminal}))
            if not terminal["capture_lifecycle_complete"] or fs["disposition"] != "clean":
                raise RuntimeError("archive or filesystem capture did not close cleanly")
            if any(not terminal["storage"]["archive_terminal_receipts"][key]
                   for key in ("filesystem", "success", "process", "network-connect", "network-dns")):
                raise RuntimeError("missing source terminal")
            if mode == "prototype":
                row["handle_status"] = dict(Counter(item["status"] for item in handles(handles_path)))
                if row["handle_status"].get("present", 0) < ITERATIONS:
                    raise RuntimeError("the prototype did not record the NFS workload's handles")
    except Exception as error:
        row["error"] = repr(error)
    finally:
        if active is not None and active.poll() is None:
            active.send_signal(signal.SIGTERM)
            active.wait(timeout=10)
        group.rmdir()
        row.update(ended_utc=utc(), measurements=output,
                   after_cpu_ticks=Path("/proc/stat").read_text().splitlines()[0])
        (case/"arm.json").write_text(json.dumps(row, sort_keys=True))
    return row


def main():
    label, = sys.argv[1:]
    host = os.uname().nodename
    if host not in {f"white-lion-node{i}" for i in range(6, 10)}:
        raise ValueError("cost tests are limited to workers 6–9")
    if os.uname().release != "5.15.0-208-generic":
        raise ValueError("wrong worker kernel")
    scheduler = subprocess.check_output(["/usr/bin/scontrol", "show", "node", host, "-o"], text=True).split()
    if "CPUAlloc=0" not in scheduler or not any(setting in scheduler for setting in ("State=IDLE", "State=IDLE+RESERVED")):
        raise ValueError("the prototype worker is not idle")
    root = WORK / label
    root.mkdir()
    profile = authenticate()
    result = dict(host=host, kernel=os.uname().release, release_sha256=FROZEN,
                  prototype_collector_sha256=sha(WORK/"filesystem-prototype"),
                  prototype_bpf_sha256=sha(WORK/"filesystem-prototype.bpf.o"),
                  scheduler=scheduler, arms=[])
    for contrast, block, order in schedule():
        for position, mode in enumerate(order, 1):
            slot = f'{contrast}-{block}-{position}'
            arm = run_arm(root, profile, mode, slot, (block + position) % 2)
            result["arms"].append(dict(arm, contrast=contrast, block=block, position=position))
            (root/"result.json").write_text(json.dumps(result, indent=2, sort_keys=True))
            print(slot, arm.get("error", "passed"), flush=True)
            if "error" in arm:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
