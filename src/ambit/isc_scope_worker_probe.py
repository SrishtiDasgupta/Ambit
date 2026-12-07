"""Check exact-job capture and rank-fork coverage on a single Slurm canary."""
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


def run(root: Path, job: str, submit_root: Path, *, two_hosts: bool = False, delay_experiment: bool = False) -> dict:
    from isc_poll100 import wrap, witness
    from src.ambit.isc_e1a_binding import parse_snapshot
    from src.ambit.observed_cgroup_scope import scope_path
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    from src.ambit.schemas.process_sensor_records import ForkEvent, ProcessLifecycleEvent
    from src.ambit.slurm_observer_release import verify_release
    from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
    from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
    from src.ambit import slurm_observer_capture as capture

    host = os.uname().nodename
    participants = ("white-lion-node4", "white-lion-node5") if two_hosts else ("white-lion-node4",)
    if os.geteuid() != 0 or host not in participants or not re.fullmatch(r"[1-9][0-9]{0,9}", job):
        raise ValueError("unexpected worker canary identity")
    allowed_root = r"ambit-isc-scope-contain-[0-9]{2}" if two_hosts else r"ambit-isc-worker-scope-[0-9]{2}"
    if not re.fullmatch(allowed_root, root.name) or submit_root.name != root.name:
        raise ValueError("unexpected canary work directory")
    live = subprocess.check_output(["/usr/bin/scontrol", "--oneliner", "show", "job", job], text=True, timeout=8)
    sched = parse_snapshot(live)
    node = re.search(r"(?:^|\s)NodeList=(\S+)", live)
    nodes = subprocess.check_output(["/usr/bin/scontrol", "show", "hostnames", node[1]],
                                    text=True, timeout=8).splitlines() if node else []
    script = "canary.sbatch" if two_hosts else "worker.sbatch"
    if (sched["state"] != "RUNNING" or sched["job"] != job or sched["host"] != "white-lion-login"
            or sched["uid"] != pwd.getpwnam("user_srishti").pw_uid or sched["name"] != root.name
            or sched["workdir"] != str(submit_root) or sched["command"] != str(submit_root / script)
            or sorted(nodes) != list(participants)):
        raise ValueError("live allocation differs from the submitted canary")
    staged = json.loads((root / "staged.json").read_bytes())
    installed = Path("/opt/ambit/slurm-observer") / staged["releases"]["128-shared-default"]
    manifest = verify_release(installed)
    if manifest["artifacts"] != staged["artifacts"]:
        raise ValueError("parent E2 release artifacts differ")
    adapter = root / "poll100.so"
    cadence = json.loads((root / "cadence.json").read_bytes())
    if hashlib.sha256(adapter.read_bytes()).hexdigest() != cadence["dns_adapter_sha256"]:
        raise ValueError("reference 100 ms adapter differs")

    profile = dict(manifest["capture_profile"])
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    scope = dict(kind="slurm-job", subject=job, host=host, boot_id=boot, cgroup_id=1)
    target = Path(scope_path(scope))
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    capture_started_ns = clock()
    absent_at_start = not target.is_dir()
    wait_until = time.monotonic() + 10
    while not target.is_dir() and time.monotonic() < wait_until:
        time.sleep(.025)
    first_seen_ns = clock()
    arm = root / "arm.json"
    rank = submit_root / (f"rank-start-{host}.json" if two_hosts else "rank.json")
    if delay_experiment and host == participants[-1]:
        (root / "arm.new").write_text(json.dumps({"job": job, "state": "withholding-binding"}))
        (root / "arm.new").replace(arm)
        wait_until = time.monotonic() + 90
        while not rank.is_file() and time.monotonic() < wait_until:
            time.sleep(.025)
        if not rank.is_file():
            raise TimeoutError("delayed binding did not see the independent step witness")
    output = subprocess.check_output([profile["cgroup_probe"], "--cgroup", str(target)], text=True, timeout=5)
    scope["cgroup_id"] = int(output.split()[1])
    profile.update(observed_cgroup=scope, capture_cgroup=str(target))
    profile.pop("filesystem_capture_cgroup", None)
    os.sched_setaffinity(0, profile["recording_policy"]["cpu_affinity"])
    settings = {}
    deadline = time.monotonic() + 120

    def ready(binding: dict) -> None:
        pids = binding["collector_pids"]
        settings.update(witness({role: {"pid": pid} for role, pid in pids.items()}, adapter=adapter))
        for pid in pids.values():
            for task in Path(f"/proc/{pid}/task").iterdir():
                os.setpriority(os.PRIO_PROCESS, int(task.name), -5)
        marker = root / "go"
        with marker.open("x") as gate:
            gate.write(job + "\n")
        marker.chmod(0o644)
        settings["ready_boottime_ns"] = binding["collectors_ready_boottime_ns"]
        if two_hosts and (not delay_experiment or host == participants[0]):
            (root / "arm.new").write_text(json.dumps({"job": job, "state": "ready"}))
            (root / "arm.new").replace(arm)

    def stop() -> bool:
        if time.monotonic() >= deadline:
            return True
        try:
            return "populated 0" in (target / "cgroup.events").read_text().splitlines()
        except FileNotFoundError:
            return True

    original = wrap(capture, profile, adapter=adapter)
    try:
        terminal = capture.run_passive_node_capture(profile, root / "capture", session_id=f"scope-canary-{job}",
                                                   on_ready=ready, stop_requested=stop)
    finally:
        capture.subprocess.Popen = original

    def rows(role: str) -> bytes:
        receipt = terminal["storage"]["archive_terminal_receipts"][role]
        archive = FilesystemArchive(Path(receipt["archive_root"]), create=False)
        return b"".join(record.rstrip(b"\n") + b"\n" for record in iter_archive_records(
            archive, receipt["stream_id"], expected_terminal_sha256=receipt["terminal_sha256"]))

    result = dict(host=host, scope=scope, settings=settings, terminal=terminal, scheduler=sched)
    witnessed = []
    if rank.is_file():
        identity = json.loads(rank.read_bytes())
        expected_cgroup = "0::/" + target.relative_to("/sys/fs/cgroup").as_posix()
        if (identity["job"] != job or identity["boot_id"] != boot
                or not identity["cgroup"].startswith(expected_cgroup + "/step_0/")):
            raise ValueError("independent rank witness is outside the job's first application step")
        witnessed.append(identity["boot_ns"])
        pid = identity["pid"]
        execs = decode_successful_exec_with_stdout(rows("success"))
        process = decode_process_sensor_stream(rows("process"))
        result.update(rank=identity, rank_exec_count=sum(isinstance(row, TrustedSuccessfulExecObservation)
                      and row.tgid == pid for row in execs),
                      rank_fork_count=sum(isinstance(row, ProcessLifecycleEvent)
                      and isinstance(row.event, ForkEvent) and row.event.child_pid == pid for row in process))
    from isc_scope_admission import assess_binding
    result["binding_coverage"] = assess_binding(
        capture_started_ns=capture_started_ns, cgroup_first_seen_ns=first_seen_ns,
        cgroup_absent_at_start=absent_at_start, binding_ready_ns=settings.get("ready_boottime_ns"),
        event_times_ns=witnessed)
    return result


if __name__ == "__main__":
    work = Path(__file__).resolve().parent
    sys.path[:0] = [str(work / "runtime.pyz"), str(work)]
    mode = sys.argv[3:]
    if mode not in ([], ["--observe"], ["--delay"]):
        raise ValueError("unknown worker probe mode")
    print(json.dumps(run(work, sys.argv[1], Path(sys.argv[2]), two_hosts=bool(mode),
                         delay_experiment=mode == ["--delay"]), sort_keys=True))
