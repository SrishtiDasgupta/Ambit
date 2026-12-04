"""Reconcile and record parent and step accounting before advancing a PETSc block."""

import argparse
import csv
from datetime import datetime, timezone
from io import StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.ambit.attributed_journal import ordinary_records
from src.ambit.common_agent_terminal import save_record
from src.ambit.hermes_science_replay import trial_cost
from src.ambit.study_site_policy import accepted


FIELDS = ("JobIDRaw", "State", "ExitCode", "Submit", "Eligible", "Start", "End", "ElapsedRaw",
          "AllocCPUS", "NNodes", "CPUTimeRAW", "TotalCPU", "Suspended")


def parse(raw: str) -> dict:
    reader = csv.DictReader(StringIO(raw), delimiter="|")
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Unexpected Slurm accounting fields")
    rows = {}
    for row in reader:
        key = row["JobIDRaw"]
        if key in rows or None in row or None in row.values():
            raise ValueError(f"Malformed or duplicate accounting row: {key}")
        rows[key] = row
    return rows


def state(raw: str) -> str:
    pieces = raw.split()
    if not pieces:
        raise ValueError("Empty Slurm state")
    return pieces[0].rstrip("+")


def reconcile(new: dict, sealed: dict) -> dict:
    """Require the same parent population and the same recorded step outcomes."""
    if set(new["job_ids"]) != set(sealed) or len(new["job_ids"]) != len(sealed):
        raise ValueError("Accounting query covered different accepted IDs")
    rows = parse(new["stdout"])
    if {key for key in rows if "." not in key} != set(sealed):
        raise ValueError("Accounting parent rows differ from accepted IDs")
    if any(key.split(".", 1)[0] not in sealed for key in rows):
        raise ValueError("Accounting contains an unrelated job step")
    for job, prior in sealed.items():
        required = {key: pair for key, pair in prior.items() if key == job or key.startswith(job + ".")}
        if job not in required:
            raise ValueError(f"Missing sealed Slurm parent: {job}")
        for key, (old_state, exit_code) in required.items():
            row = rows.get(key)
            if row is None or (state(row["State"]), row["ExitCode"]) != (state(old_state), exit_code):
                raise ValueError(f"Accounting state or exit code disagrees for {key}")
    return rows


def capture(trial: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(destination)
    if not re.fullmatch(r"ambit-worker-profiles-heat-sh[0-9]{3}", trial.name):
        raise ValueError("Not a seeded heat assignment directory")
    _, members = ordinary_records(trial, "agent")
    if "journal/trial-end.json" not in members:
        raise ValueError("Assignment is still open")
    parents = accepted(members)
    costs = trial_cost(members)
    if costs["unresolved_submissions"] or set(costs["confirmed_job_ids"]) != set(parents):
        raise ValueError("Accepted jobs need reconciliation before collecting accounting")
    envelope = dict(schema="ambit.petsc-slurm-accounting/v1", assignment=trial.name,
                    recorded_utc=datetime.now(timezone.utc).isoformat(), fields=FIELDS, job_ids=sorted(parents, key=int))
    if not parents:
        save_record(destination, dict(envelope, rows=[], scope="verified no accepted jobs"))
        return
    prior = {}
    for job, prefix in parents.items():
        raw = json.loads(members[prefix + "slurm/accounting.json"])
        if raw["rc"]:
            raise ValueError(f"Failed sealed accounting query for {job}")
        prior[job] = {fields[0]: fields[1:3] for line in raw["stdout"].splitlines()
                      if len(fields := line.split("|")) >= 3}
    with TemporaryDirectory(prefix="petsc-accounting-") as work:
        result = Path(work) / "accounting.json"
        subprocess.run(
            [str(ROOT / "deploy/ansible/run_white_lion_ansible.sh"),
             str(ROOT / "deploy/ansible/seeded_heat_slurm_accounting.yml"), "-e",
             json.dumps(dict(heat_accounting_jobs=sorted(parents, key=int),
                             heat_accounting_destination=str(result)))],
            cwd=ROOT, env=dict(os.environ, AMBIT_ANSIBLE_LIMIT="white-lion-login"), check=True,
        )
        receipt = json.loads(result.read_bytes())
        rows = reconcile(receipt, prior)
        save_record(destination, dict(envelope, receipt=receipt, rows=list(rows.values())))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trial", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    capture(args.trial, args.destination)
