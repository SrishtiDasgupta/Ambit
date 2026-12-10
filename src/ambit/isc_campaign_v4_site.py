"""Retain live Slurm evidence and reconcile the independent trial job inventory."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import time

from .common_agent_terminal import save_record
from .isc_campaign_v4_manifest import accounting, TERMINAL_STATES
from .isc_campaign_v4_recipes import check, read

LIVE = {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED"}


def record_command(directory: Path, argv: list[str], timeout: float = 10) -> tuple[str, str, bool]:
    """Retain stdout and stderr independently, including partial timeout output."""
    directory.mkdir(mode=0o700)
    try:
        completed = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
        stdout, stderr, status = completed.stdout, completed.stderr, completed.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, status = exc.stdout or b"", exc.stderr or b"", "timeout"
    except OSError as exc:
        stdout, stderr, status = b"", str(exc).encode(), "not_executed"
    (directory / "stdout").write_bytes(stdout)
    (directory / "stderr").write_bytes(stderr)
    save_record(directory / "command.json", dict(argv=argv, status=status,
                observed_utc=datetime.now(timezone.utc).isoformat()))
    return stdout.decode(errors="replace"), stderr.decode(errors="replace"), status == 0


def custodian(root: Path, owner: str, names: list[str], done: Path, deadline: float) -> None:
    """Poll independently of the launcher. No command in this process submits work."""
    from .isc_campaign_v4_launcher import accounting_command

    out = root / "scheduler"
    out.mkdir(mode=0o700)
    (out / "jobs").mkdir()
    snapshots, live_nodes = {}, {}
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    iteration, ok, pending = 0, False, True
    while time.monotonic() < deadline:
        directory = out / f"poll-{iteration:05d}"
        directory.mkdir()
        queue, _, ok = record_command(directory/"queue", ["/usr/bin/squeue", "--noheader",
                      "--user", owner, "--name", ",".join(names), "--format=%i|%T|%N"])
        pending = False
        for line in queue.splitlines() if ok else []:
            job, state, nodes = line.split("|")
            if not re.fullmatch(r"[1-9][0-9]*", job) or state not in LIVE:
                continue
            pending = True
            response, _, success = record_command(directory/f"job-{job}", ["/usr/bin/scontrol", "-o",
                                                  "show", "job", job])
            if success and re.search(rf"(?:^|\s)JobId={job}(?:\s|$)", response):
                snapshots.setdefault(job, []).append((directory/f"job-{job}"/"stdout").relative_to(root).as_posix())
            if nodes and nodes != "(null)":
                live_nodes[job] = nodes
        if done.exists() and ok and not pending:
            break
        iteration += 1
        time.sleep(0.5)

    listing, _, enumeration = record_command(out/"sacct-discovery", ["/usr/bin/sacct", "--noheader", "--parsable2",
        "--user", owner, "--name", ",".join(names), "--starttime", stamp, "--allocations", "--format=JobIDRaw"])
    listed = {line.strip() for line in listing.splitlines() if re.fullmatch(r"[1-9][0-9]*", line.strip())}
    rows = []
    queue_closed = ok and not pending
    for job in sorted(listed | snapshots.keys() | live_nodes.keys(), key=int):
        folder = out / "jobs" / job
        folder.mkdir()
        raw, _, ok = record_command(folder/"sacct", accounting_command(job))
        main = [record for record in accounting(raw) if record["job"] == job] if ok else []
        nodes = live_nodes.get(job)
        if len(main) == 1 and main[0]["nodelist"] not in {"", "None assigned", "(null)"}:
            nodes = main[0]["nodelist"]
        hosts = []
        if nodes:
            text, _, expanded = record_command(folder/"nodes", ["/usr/bin/scontrol", "show", "hostnames", nodes])
            if expanded:
                hosts = text.splitlines()
        terminal = len(main) == 1 and main[0]["state"].split()[0].rstrip("+") in TERMINAL_STATES
        if terminal:
            try:
                result = check(root, job)
                if "disposition" in result:
                    result["scientific_result"] = "pass" if result["disposition"] == "passed" else "fail"
                if isinstance(result.get("passed"), bool):
                    result["scientific_result"] = "pass" if result["passed"] else "fail"
                save_record(folder / "science.json", result)
            except (OSError, ValueError, KeyError) as exc:
                save_record(folder / "science.json", dict(error=str(exc)))
        rows.append(dict(job=job, allocated=True if nodes else False if terminal else None, hosts=hosts,
                         sacct=(folder/"sacct"/"stdout").relative_to(root).as_posix(),
                         scontrol=snapshots.get(job, [])))
    save_record(out/"index.json", dict(jobs=rows, enumeration_complete=bool(enumeration and done.exists()
                                  and queue_closed), enumerated_utc=datetime.now(timezone.utc).isoformat()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("owner")
    parser.add_argument("done", type=Path)
    parser.add_argument("--timeout", type=int, default=2160)
    args = parser.parse_args()
    fixture = read(args.root/"fixture.json")
    names = [f"ac-{fixture['id']}-{path.stem}" for path in sorted((args.root / "recipes").glob("*.sbatch"))]
    custodian(args.root, args.owner, names, args.done, time.monotonic() + args.timeout)


if __name__ == "__main__":
    main()
