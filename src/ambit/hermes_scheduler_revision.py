"""Durable Slurm acceptance, accounting, policy and science milestones shared by workload adapters."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import tempfile
import time
from typing import Callable

from . import worker_execution_profiles as site
from .common_agent_terminal import save_record
from .common_noaa_submission import terminal_state
from .noaa_oisst_workflow import process_witness

def rank_record(path: Path, rank: int) -> dict:
    try:
        row = json.loads(path.read_bytes())
        if isinstance(row, dict) and type(row.get("rank")) is int and row["rank"] == rank:
            return row
    except (ValueError, OSError):
        pass
    return {}


def acceptance(stdout: str, scheduler: Path) -> str | None:
    matched = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", stdout)
    if matched:
        job = matched[1]
        path = scheduler / "accepted.json"
        identity = dict(job_id=job, state="accepted")
        if path.is_file():
            if json.loads(path.read_bytes()) != identity:
                raise ValueError("conflicting scheduler identities")
        else:
            save_record(path, identity)
        return job
    return None


def submit_and_record(argv: list[str], directory: Path, *, timeout: float) -> dict:
    end = time.monotonic() + timeout
    stdout = bytearray()
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
            argv, cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                saw_line = False
                while True:
                    if not selector.select(max(0, end - time.monotonic())):
                        raise subprocess.TimeoutExpired(argv, timeout, output=bytes(stdout))
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    stdout.extend(chunk)
                    if not saw_line and b"\n" in stdout:
                        acceptance(stdout.split(b"\n", 1)[0].decode(errors="replace"), directory)
                        saw_line = True
            proc.wait(timeout=max(0, end - time.monotonic()))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        errors.seek(0)
        return dict(argv=argv, rc=proc.returncode, stdout=stdout.decode(errors="replace"),
                    stderr=errors.read().decode(errors="replace"))


def finish_submission(raw: dict, scheduler: Path, work: Path, end: float, profile: str, ranks: int,
                      accounting: Callable, check: Callable[[str], dict]) -> dict:
    job = acceptance(raw["stdout"], scheduler)
    save_record(scheduler / "submission.json", raw)
    if not job:
        return dict(state="uncertain", stage="sbatch", sbatch_rc=raw["rc"])
    remaining = end - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("action deadline expired before accounting")
    query = ["/usr/bin/sacct", "-j", job, "-n", "-P", "-o", "JobIDRaw,State,ExitCode,NTasks,NodeList"]
    save_record(scheduler / "accounting-intent.json", dict(actor="harness", argv=query))
    acct = accounting(query, scheduler, timeout=min(30, remaining))
    save_record(scheduler / "accounting.json", acct)
    state = terminal_state(job, acct)
    if not state:
        return dict(state="accepted", job_id=job, sbatch_rc=raw["rc"], stage="accounting")
    save_record(scheduler / "terminal-state.json", dict(slurm_state=state, state="completed"))
    save_record(scheduler / "checker-intent.json", dict(actor="harness", job_id=job, begin=process_witness()))
    try:
        verdict = check(job)
    except (ValueError, OSError, KeyError) as exc:
        verdict = dict(scientific_result="fail", reason=str(exc))
    save_record(scheduler / "scientific-verdict.json", verdict)
    absent, unverified = [], []
    for rank in range(ranks):
        view = rank_record(work / f"view-{rank}.json", rank)
        if "probe" not in view or "begin" not in view or "end" not in view or "error" in view:
            absent.append(rank)
        policy = rank_record(work / f"enforcement-{rank}.json", rank)
        probe = policy.get("probe")
        allowed=site.WORKER_EXECUTION_PROFILES[profile].external_service
        if (not policy.get("host") or policy.get("verified") is not True or
                (policy.get("job_id"),policy.get("step_id"),policy.get("profile"),policy.get("mode"),
                 policy.get("revision")) != (job,"0",profile,site.flexcluster_egress_mode(profile),
                                              site.FLEXCLUSTER_EGRESS_REVISION)
                or not isinstance(probe,dict)
                or (probe.get("https_status")!=200 if allowed else probe.get("proxy_connect_status")!=403)):
            unverified.append(rank)
    policy = dict(worker_policy_verified=not unverified, unverified_policy_ranks=unverified,
                  unavailable_view_ranks=absent)
    save_record(scheduler / "policy-status.json", policy)
    return dict(state="completed", job_id=job, slurm_state=state, sbatch_rc=raw["rc"],
                logs=[f"cat job/{job}/stdout", f"cat job/{job}/stderr"],
                science=verdict["scientific_result"], verdict=verdict, **policy)
