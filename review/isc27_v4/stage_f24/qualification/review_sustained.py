"""Audit sustained workload duration and terminal evidence on all five hosts."""
import argparse
import json
from pathlib import Path
import tarfile

from src.ambit.isc_scope_replay_source import pin, read_transport
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream

LOGIN = "white-lion-login"
HOSTS = (LOGIN, *(f"white-lion-node{number}" for number in range(1, 5)))
CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}


def review(root: Path) -> dict:
    try:
        with tarfile.open(root / f"{LOGIN}-evidence.tar.gz") as archive:
            job = archive.extractfile("harness/sustained.job").read().decode().strip()
            accounting = json.load(archive.extractfile(f"scheduler/{job}.json"))
            samples = {}
            for host in HOSTS:
                role = "controller" if host == LOGIN else "worker"
                try:
                    samples[host] = json.load(archive.extractfile(f"harness/publication-{role}-{host}.json"))
                except KeyError:
                    samples[host] = {}
    except (OSError, ValueError, KeyError, tarfile.TarError) as error:
        return dict(passed=False, error=str(error), exported_hosts=[
            host for host in HOSTS if (root / f"{host}-evidence.tar.gz").is_file()])
    rows = {}
    for host in HOSTS:
        path = root / f"{host}-evidence.tar.gz"
        host_job = None if host == LOGIN else job
        try:
            replay = read_transport(path, expected_host=host, expected_job=host_job,
                                    expected_transport_sha256=pin(path.read_bytes()),
                                    directory="" if host_job is None else f"job-{job}")
            terminal = json.loads(replay.members["capture-terminal.json"])
            storage = terminal["storage"]
            profile = json.loads(replay.members["capture-profile.json"])
            workers = storage["delivery_workers"]
            success = storage["recording_readers"]["success"]
            events = decode_trusted_successful_exec_stream(replay.members["success/events.jsonl"])
            execs = [row.boot_ns for row in events if isinstance(row, TrustedSuccessfulExecObservation)
                     and row.filename == b"/usr/bin/true" and not row.filename_truncated]
            span = (max(execs) - min(execs)) / 1e9 if execs else None
            checks = dict(
                advertised_capture_complete=terminal["capture_lifecycle_complete"] is True,
                all_five_terminals=set(storage["archive_terminal_receipts"]) == CHANNELS,
                archive_complete=storage["archive_publication_complete_for_closed_streams"] is True,
                delivery_acknowledged=len(workers) == 2 and all(
                    worker["shutdown_acknowledged"] and worker["returncode"] == 0 and not worker["forced"]
                    for worker in workers),
                no_pending_bytes=storage["backlog"]["unacknowledged_bytes"] == 0,
                clean_channels=set(replay.health) == CHANNELS and all(
                    row["status"] == "clean" for row in replay.health.values()),
                thirty_minute_subject=samples[host].get("seconds", 0) >= 1800,
                observed_activity_spans_subject=span is not None and span >= 1799,
            )
            rows[host] = dict(passed=all(checks.values()), checks=checks, workers=workers, health=replay.health,
                              sample=samples[host], activity_execs=len(execs), activity_span_s=span,
                              success_segments=success["storage_pressure"]["seal_count"],
                              success_interval_s=profile["storage"]["success_segment_seconds"],
                              transport_sha256=pin(path.read_bytes()), archive_terminals=storage["archive_terminal_receipts"])
        except (OSError, ValueError, KeyError, tarfile.TarError) as error:
            rows[host] = dict(passed=False, error=str(error), sample=samples[host])
    completed = any(line.split("|", 9)[0] == job and "|COMPLETED|0:0|" in line
                    for line in accounting["stdout"].splitlines())
    return dict(job=job, scheduler_completed=completed, scheduler=accounting, hosts=rows,
                passed=completed and all(row["passed"] for row in rows.values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    verdict = review(args.archive)
    args.output.write_text(json.dumps(verdict, sort_keys=True, indent=2) + "\n")
    raise SystemExit(0 if verdict["passed"] else 65)
