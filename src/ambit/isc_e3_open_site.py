"""One synchronized E3b fixture and its independent workload witness."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

RATE = 64_000
BINS = 300
RATE_TOLERANCE = 0.02
MAX_SYNC_RTT_NS = 20_000_000
MAX_RELATIVE_DRIFT_PPM = 1_000
MIN_COMMON_SECONDS = 29.8
FILES = ("p3b-present", "p3b-missing")
TERMINAL = {"BOOT_FAIL", "CANCELLED", "COMPLETED", "DEADLINE", "FAILED", "NODE_FAIL",
            "OUT_OF_MEMORY", "PREEMPTED", "REVOKED", "TIMEOUT"}


def save(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".e3b-", delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write((json.dumps(value, sort_keys=True) + "\n").encode())
            out.flush()
            os.link(temporary, path)
        finally:
            temporary.unlink()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def wait_for(predicate, seconds: int):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value is not None:
            return value
        time.sleep(0.1)
    raise TimeoutError("E3b barrier or accounting deadline elapsed")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def boot_time() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def serve_clock(listener: socket.socket, token: bytes, stop: threading.Event) -> None:
    listener.settimeout(0.25)
    while not stop.is_set():
        try:
            peer, _ = listener.accept()
        except TimeoutError:
            continue
        with peer:
            peer.settimeout(1)
            try:
                with peer.makefile("rb") as request:
                    if request.readline(65) == token + b"\n":
                        peer.sendall(f"{boot_time()}\n".encode())
            except OSError:
                continue


def clock_sample(marker: dict, host: str) -> list[int]:
    if marker["clock_host"] == host:
        at = boot_time()
        return [at, at, at]
    samples = []
    for _ in range(5):
        begin = boot_time()
        with socket.create_connection((marker["clock_host"], marker["clock_port"]), timeout=2) as peer:
            peer.sendall((marker["clock_token"] + "\n").encode())
            with peer.makefile("rb") as reply:
                remote = int(reply.readline(32))
                end = boot_time()
        samples.append([begin, remote, end])
    return min(samples, key=lambda row: row[2] - row[0])


def worker(root: Path, case: Path) -> None:
    spec = read(root / "arm.json")
    work = case / "work"
    hosts = spec["e3_nodes"]
    host = socket.gethostname()
    rank = int(os.environ["SLURM_PROCID"])
    job = os.environ["SLURM_JOB_ID"]
    binary = root / "e3-opens"
    if (rank not in range(len(hosts)) or host not in hosts or os.environ["SLURM_STEP_ID"] != "0"
            or int(os.environ["SLURM_NTASKS"]) != len(hosts) or sha(binary) != spec["fixture_hashes"][host]):
        raise ValueError("unexpected E3b rank, step or binary")
    tmp = Path(tempfile.mkdtemp(prefix=f"ambit-e3b-{job}-", dir="/var/tmp"))
    listener = None
    thread = None
    stop = threading.Event()
    try:
        (tmp / FILES[0]).touch(exist_ok=False)
        save(work / f"ready-{host}.json", {"job": job, "rank": rank, "host": host})
        if rank == 0:
            def ready():
                try:
                    rows = [read(work / f"ready-{item}.json") for item in hosts]
                except FileNotFoundError:
                    return None
                if ({(row["job"], row["host"]) for row in rows} != {(job, item) for item in hosts}
                        or {row["rank"] for row in rows} != set(range(len(hosts)))):
                    raise ValueError("E3b barrier rank inventory differs")
                return rows
            wait_for(ready, 90)
            listener = socket.create_server(("", 0))
            token = secrets.token_hex(16)
            thread = threading.Thread(target=serve_clock, args=(listener, token.encode(), stop))
            thread.start()
            save(work / "release.json", {"job": job, "realtime_ns": time.time_ns() + 5_000_000_000,
                                         "clock_host": host, "clock_port": listener.getsockname()[1],
                                         "clock_token": token})

        def release():
            path = work / "release.json"
            return read(path) if path.is_file() else None

        start = wait_for(release, 100)
        if start["job"] != job:
            raise ValueError("E3b barrier belongs to a different job")
        before = clock_sample(start, host)
        result = json.loads(subprocess.check_output([str(binary), str(start["realtime_ns"])], cwd=tmp, timeout=40))
        after = clock_sample(start, host)
        result.update(host=host, job=job, rank=rank, step=0, directory=str(tmp), fixture_sha256=sha(binary),
                      clock_reference=start["clock_host"], clock_round_trips=[before, after],
                      boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip())
        save(work / f"opens-{host}.json", result)
        if rank == 0:
            wait_for(lambda: True if all((work / f"opens-{item}.json").is_file() for item in hosts)
                     else None, 45)
    finally:
        if thread is not None:
            stop.set()
            thread.join()
        if listener is not None:
            listener.close()
        shutil.rmtree(tmp)


def reference_interval(row: dict, start: int, stop: int) -> tuple[int, int]:
    (before, reference_before, before_end), (after, reference_after, after_end) = row["clock_round_trips"]
    if (not before <= before_end <= start < stop <= after <= after_end
            or max(before_end - before, after_end - after) > MAX_SYNC_RTT_NS):
        raise ValueError(f"{row['host']}: invalid clock round trip")
    drift = (after_end - before) * MAX_RELATIVE_DRIFT_PPM // 1_000_000
    low_before, high_before = reference_before - before_end, reference_before - before
    low_after, high_after = reference_after - after_end, reference_after - after
    low = max(low_before, low_after) - drift
    high = min(high_before, high_after) + drift
    if low > high or max(low_before, low_after) - min(high_before, high_after) > drift:
        raise ValueError(f"{row['host']}: clock changed beyond the recorded interval")
    return start + high, stop + low


def summarize_workers(rows: dict[str, dict], hosts: tuple[str, ...], job: str, release: int,
                      fixture_hashes: dict[str, str]) -> dict:
    if set(rows) != set(hosts) or {row["rank"] for row in rows.values()} != set(range(len(hosts))):
        raise ValueError("independent E3b rank inventory differs")
    fleet = {}
    starts, ends = [], []
    leader = next(host for host, row in rows.items() if row["rank"] == 0)
    for host in hosts:
        row = rows[host]
        if (row["job"], row["host"], row["step"], row["release_realtime_ns"], row["fixture_sha256"]) != (
                job, host, 0, release, fixture_hashes[host]):
            raise ValueError(f"{host}: workload witness identity differs")
        bins = row["bins"]
        before, _, after = row["clock_sample"]
        if (len(bins) != BINS or not before <= after or row["clock_state"] != 0
                or row["clock_reference"] != leader
                or row["start_boottime_ns"] > bins[0]["start_ns"]
                or any(not 0 <= item["start_ns"] < item["end_ns"] or
                       min(item["present"], item["missing"]) < 0 for item in bins)
                or any(a["end_ns"] > b["start_ns"] for a, b in zip(bins, bins[1:]))):
            raise ValueError(f"{host}: invalid timing bins or realtime discipline")
        present = sum(item["present"] for item in bins)
        missing = sum(item["missing"] for item in bins)
        if abs(present - missing) > 1:
            raise ValueError(f"{host}: fixture success/missing mix differs")
        elapsed = (bins[-1]["end_ns"] - row["start_boottime_ns"]) / 1e9
        rate = (present + missing) / elapsed
        start, stop = reference_interval(row, row["start_boottime_ns"], bins[-1]["end_ns"])
        starts.append(start)
        ends.append(stop)
        fleet[host] = dict(present=present, missing=missing, elapsed_seconds=elapsed, opens_per_second=rate,
                           within_tolerance=abs(rate - RATE) <= RATE_TOLERANCE * RATE,
                           latest_start_reference_ns=start, earliest_end_reference_ns=stop)
    overlap = max(0, min(ends) - max(starts)) / 1e9
    return dict(by_host=fleet, common_seconds_lower_bound=overlap,
                passed=overlap >= MIN_COMMON_SECONDS and all(row["within_tolerance"] for row in fleet.values()))


def workload(spec: dict, root: Path, case: Path, gates: Path, hosts: tuple[str, ...], reservation: str) -> None:
    from isc_e2b_gate import submission_plan, timer_source

    workers = hosts[1:]
    case.mkdir(mode=0o700, parents=True)
    work = case / "work"
    work.mkdir(mode=0o700)
    job = None
    ordinary = dict(slot=spec["slot"], route="open-rate", job=job, total_begin_ns=time.monotonic_ns())
    try:
        (case / "timer.py").write_text(timer_source(gates, hosts))
        batch = case / "work.sbatch"
        shape = [f"--nodes={len(workers)}", f"--ntasks={len(workers)}", "--ntasks-per-node=1", "--cpus-per-task=1"]
        step = ["/usr/bin/srun", *shape, "--cpu-bind=cores", "--mpi=none", "--",
                "/usr/bin/python3.10", "-I", "-B", str(root / "isc_e3_open_site.py"), str(root), str(case)]
        options = ["--parsable", "--exclusive", "--export=NIL", *shape, "--time=00:08:00", "--mem=3072M",
                   "--nodelist=" + ",".join(workers), "--reservation=" + reservation,
                   "--job-name=e2-" + spec["slot"], "--chdir=" + str(work),
                   "--output=" + str(work / "slurm.out"), "--error=" + str(work / "slurm.err")]
        submitted, directives = submission_plan(options, str(batch), scoped=True)
        batch.write_text("#!/bin/bash\n" + directives + "set -eu\nexec " +
                         shlex.join(["/usr/bin/python3.10", str(case / "timer.py"), *step]) + "\n")
        save(case / "e2b-submit.json", dict(submitted_argv=submitted, step_argv=step, script_sha256=sha(batch)))
        reply = subprocess.run(submitted, text=True, capture_output=True, timeout=30)
        save(case / "reply.json", dict(rc=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        match = re.fullmatch(r"([1-9][0-9]*)(?:;[^;\s]+)?\s*", reply.stdout)
        if reply.returncode or not match:
            raise ValueError("no accepted scheduler reply")
        job = ordinary["job"] = match[1]

        def accounted():
            report = subprocess.run(["/usr/bin/sacct", "-j", job, "-n", "-P", "-o",
                                     "JobIDRaw,State,ExitCode,NTasks,NodeList,Start,End"], text=True,
                                    capture_output=True, timeout=10)
            rows = [line.split("|") for line in report.stdout.splitlines()]
            parent_terminal = any(row[0] == job and row[1].split()[0] in TERMINAL for row in rows)
            step_terminal = any(row[0] == job + ".0" and row[1].split()[0] in TERMINAL for row in rows)
            if report.returncode == 0 and parent_terminal and (step_terminal or not any(
                    row[:3] == [job, "COMPLETED", "0:0"] for row in rows)):
                return rows
            return None

        rows = wait_for(accounted, 510)
        ordinary.update(accounting=rows, total_end_ns=time.monotonic_ns())
        timer = read(work / "scientific-timing.json")
        if (timer["job"] != job or timer["rc"] != 0 or not any(row[:3] == [job, "COMPLETED", "0:0"] for row in rows)
                or not any(row[:4] == [job + ".0", "COMPLETED", "0:0", str(len(workers))] for row in rows)):
            raise ValueError("E3b timed step failed")
        release = read(work / "release.json")
        if release["job"] != job:
            raise ValueError("release marker belongs to a different job")
        runs = {host: read(work / f"opens-{host}.json") for host in workers}
        verdict = summarize_workers(runs, workers, job, release["realtime_ns"], spec["fixture_hashes"])
        ordinary["science"] = dict(verdict, body_ns=timer["end_ns"] - timer["start_ns"])
        save(case / "e2b-operands.json", dict(workers=runs, release=release, ordinary=ordinary))
    except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as error:
        ordinary["error"] = repr(error)
        for name in ("slurm.out", "slurm.err"):
            path = work / name
            if path.is_file():
                ordinary[name] = path.read_text(errors="replace")[-4096:]
    save(case / "ordinary.json", ordinary)


def recount_opens(root: Path, operands: dict, host: str) -> dict:
    from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records

    terminal = read(root / "capture" / "terminal.json")
    receipt = terminal["storage"]["archive_terminal_receipts"]["filesystem"]
    if terminal["source_host"] != host or terminal["session_id"] != root.name:
        raise ValueError("archive capture identity differs")
    worker = operands["workers"].get(host)
    if worker is None:
        if host != "white-lion-login":
            raise ValueError("missing workload witness for worker")
        return {"worker_fixture": False}
    if worker["boot_id"] != terminal["boot_id"]:
        raise ValueError("the worker and filesystem archive have different boot IDs")
    archive = FilesystemArchive(Path(receipt["archive_root"]), create=False)
    path = archive.root / "streams" / receipt["stream_id"] / "terminal.json"
    identity = read(path)["source_context"]
    if ((identity["source_host"], identity["boot_id"], identity["capture_session_id"], identity["channel"])
            != (host, worker["boot_id"], root.name, "filesystem")):
        raise ValueError("filesystem stream is from a different host, boot or capture")
    start = worker["start_boottime_ns"]
    stop = worker["bins"][-1]["end_ns"]
    expected = {name.encode(): key for name, key in zip(FILES, ("present", "missing"))}
    counts = dict(present=0, missing=0, unexpected=0)
    archive_started = time.monotonic_ns()
    for data in iter_archive_records(archive, receipt["stream_id"], expected_terminal_sha256=receipt["terminal_sha256"]):
        record = decode_filesystem_open_record(data)
        if record.tgid != worker["pid"] or not start <= record.entry_boot_ns <= record.exit_boot_ns <= stop:
            continue
        kind = expected.get(record.input_path) if not record.input_path_truncated else None
        if kind == "present" and record.result >= 0 or kind == "missing" and record.result_errno == 2:
            counts[kind] += 1
        else:
            counts["unexpected"] += 1
    return dict(observed=counts, archive_review_seconds=(time.monotonic_ns() - archive_started) / 1e9)


if __name__ == "__main__":
    worker(Path(sys.argv[1]), Path(sys.argv[2]))
