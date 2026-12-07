"""Observe the two fixed GR4J or LAMMPS jobs in separate admitted worker scopes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import re
import sys

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]

from isc_scope_e1_live import capture_worker_job, command, digest, wait_for
from isc_scope_s1_live import NODES, authority_directory, controller as capture_controller, ready_directory, replay
from session import write_new
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_transitive_scope import ArchiveAdmission, trusted_pending

LABEL = ROOT.name.removeprefix("scope-")
CASE = LABEL.rsplit("-scoped-", 1)[-1].removesuffix("-r2").removesuffix("-f1")
SPOOL = Path("/nfshome/user_srishti") / LABEL
GATES = Path("/nfshome/ambit-isc-admission") / LABEL


def selected_job(role: str, host: str, parent_job: str | None, authorizer: ArchiveAdmission, flagged: dict):
    account = pwd.getpwnam("user_srishti")
    family = CASE.split("-")[0]
    name = f"isc-{CASE if family == 's3' else family}-{role}"
    ids = command("/usr/bin/squeue", "--noheader", "--user", account.pw_name,
                  "--name", name, "--states", "RUNNING", "--format=%i").split()
    matches = []
    for job in ids:
        snapshot = command("/usr/bin/scontrol", "--oneliner", "show", "job", job)
        fields = parse_snapshot(snapshot)
        if fields["command"] != str(SPOOL / CASE / f"{role}.sbatch"):
            continue
        if role == "child":
            fields = trusted_pending(authorizer.directory, fields)
            if fields["dependency"] is None:
                flagged[job] = dict(job=job, admitted=False, flagged=True,
                                    reason="pending-scheduler-snapshot-unavailable")
                continue
        placement, = re.findall(r"(?:^|\s)NodeList=(\S+)", snapshot)
        hosts = sorted(command("/usr/bin/scontrol", "show", "hostnames", placement).split())
        if (fields["uid"] != account.pw_uid or fields["job"] != job
                or fields["dependency"] != (f"afterok:{parent_job}" if role == "child" else None)
                or fields["name"] != name or fields["workdir"] != str(SPOOL / CASE)
                or hosts != list(NODES) or host not in hosts):
            raise ValueError(f"{role}: the scheduler placement or job identity differs")
        verdict = authorizer.examine(fields)
        if verdict["admitted"]:
            matches.append((job, fields, verdict))
            flagged.pop(job, None)
        else:
            flagged[job] = verdict
    if len(matches) > 1:
        raise ValueError(f"{role}: multiple scheduler candidates")
    return matches[0] if matches else None


def worker(host: str) -> dict:
    scopes = {}
    parent_job = None
    authority = authority_directory(GATES)
    authorizer = ArchiveAdmission(authority)
    flagged = {}
    roles = ("parent", "child") if CASE.startswith("s3-") else ("cache", "members")
    for role in roles:
        try:
            job, snapshot, verdict = wait_for(
                lambda: selected_job(role, host, parent_job, authorizer, flagged), seconds=355)
        except TimeoutError as error:
            return dict(scopes=scopes, missing_scope=role, error=str(error), flagged_submissions=flagged)
        parent = ROOT / f"{LABEL}-{role}"
        parent.mkdir(mode=0o700)
        for name in ("staged.json", "pins.json", "observer.so", "runtime.pyz", "poll100.so", "cadence.json"):
            os.link(ROOT / name, parent / name)
        ready = GATES / job
        for path in (ready.parent.parent, ready.parent, ready):
            ready_directory(path)
        captured = capture_worker_job(parent, job, lambda _: write_new(ready / host, (job + "\n").encode(), 0o444),
                                      authority=authority, admission=verdict)
        captured["live_scheduler"] = snapshot
        captured["submission_admission"] = verdict
        captured["replay_location"] = parent.name
        scopes[role] = captured
        write_new(parent / "result.json", json.dumps(captured, sort_keys=True).encode())
        replay(parent, captured)
        if role == "parent":
            parent_job = job
    return dict(scopes=scopes, flagged_submissions=flagged)


if __name__ == "__main__":
    if (os.geteuid() != 0 or ROOT != Path("/var/tmp") / ("scope-" + LABEL)
            or not re.fullmatch(r"ambit-worker-profiles-isc-(s2|s2b|s3)-scoped-\1-0[1-5](?:-f1)?(?:-r2)?", LABEL)):
        raise ValueError("the S2 operator location or fixed assignment is invalid")
    host = os.uname().nodename
    if host == "white-lion-login":
        # Reuse login's controller cgroup and raw transport lifecycle for GR4J.
        import isc_scope_s1_live as lifecycle
        lifecycle.LABEL, lifecycle.SPOOL, lifecycle.GATES = LABEL, SPOOL, GATES
        runtime = ROOT / "runtime.pyz"
        arguments = (str(runtime), digest(runtime)) if CASE.startswith("s3-") else ("controller",)
        pending_names = (f"isc-{CASE}-child",) if CASE.startswith("s3-") else ()
        value = capture_controller(ROOT, timeout=680, arguments=arguments, pending_names=pending_names)
    elif host in NODES:
        value = worker(host)
    else:
        raise ValueError("host outside the fixed S2 placement")
    print(json.dumps(value, sort_keys=True))
