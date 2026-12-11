"""Audit scientific eligibility and checkpoint order with sealed qualification evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tarfile

from src.ambit.isc_scope_replay_source import pin, read_transport
from src.ambit.study_history_noaa import file_records


def read_source(root: Path, host: str, job: str | None = None):
    path = root / f"{host}-evidence.tar.gz"
    return read_transport(path, expected_host=host, expected_job=job,
                          expected_transport_sha256=pin(path.read_bytes()),
                          directory=f"job-{job}" if job else "")


def audit(root: Path) -> dict:
    report = json.loads((root / "qualification-results.json").read_bytes())
    login = read_source(root, "white-lion-login")
    native_opens = dict(file_records(login.members))
    declarations = []
    matches = []
    for workflow, values in report["scoring"].items():
        rows = values["score"]["rows"]
        for row in rows:
            if row["question"] == "Q2" and row["view"] == "V4" and row["label"] == "declared":
                record = int(row["unit"][0].split("/")[-1])
                operation = native_opens[record]
                path = (operation.input_path or operation.resolved_path).decode(errors="replace")
                declarations.append(dict(workflow=workflow, unit=row["unit"], path=path,
                                         source=login.evidence("filesystem/filesystem.raw", ordinal=record)))
        calls = {tuple(row["unit"]) for row in rows if row["question"] == "Q3"}
        for call in sorted(calls):
            by_view = {row["view"]: row["value"] for row in rows
                       if row["question"] == "Q3" and tuple(row["unit"]) == call}
            allocations = {view: by_view[view]["allocations"] for view in ("V1", "V4", "AMBIT") if by_view[view]}
            matches.append(dict(workflow=workflow, call=call, allocations=allocations,
                                allocations_identical=len(allocations) == 3 and
                                allocations["V1"] == allocations["V4"] == allocations["AMBIT"]))
    by_recipe = {row["recipe"]: row for row in report["science"] if row["workflow"] == "lammps"}
    seed, restart = by_recipe["seed"]["job"], by_recipe["restart"]["job"]
    facts = {}
    with tarfile.open(login.path) as archive:
        for phase, job, path, mode in (("seed", seed, "/work/final.restart", 1),
                                       ("restart", restart, "/seed/final.restart", 0)):
            source = read_source(root, "white-lion-node1", job)
            records = [source.evidence("filesystem/filesystem.raw", ordinal=ordinal) for ordinal, event in
                       file_records(source.members) if event.result >= 0 and event.flags & 3 == mode
                       and event.resolved_path.decode(errors="replace") == path]
            member, = [name for name in archive.getnames() if name.endswith(f"/jobs/{job}/launch.json")]
            mounts = json.load(archive.extractfile(member))["binds"]
            container = str(Path(path).parent)
            backing, = [str(Path(bind.split(":")[0]) / "final.restart") for bind in mounts
                        if bind.split(":")[1] == container]
            facts[phase] = dict(job=job, path=path, backing_path=backing, records=records,
                                bind_evidence=dict(file=login.path.name, member=member))
    rows = {row["job"]: row for row in report["scoring"]["lammps"]["scheduler"]}
    bindings = {row["job"]: row for row in report["scoring"]["lammps"]["bindings"]}
    noaa, = [row for row in report["science"] if row["workflow"] == "noaa"]
    expected = {(row["rank"], row["input"]): row for row in noaa["q1"]}
    q1_origin = []
    for row in report["scoring"]["noaa"]["score"]["rows"]:
        if row["question"] != "Q1":
            continue
        job, _, rank, day = row["unit"]
        truth = expected[rank, day]
        origin = row["value"].get("origin") if row["value"] else None
        q1_origin.append(dict(job=job, rank=rank, day=day, view=row["view"], label=row["label"],
                              origin=origin, independent_expected_origin=truth["independent_source"],
                              independent_witness=truth["independent_record"],
                              agreement=None if origin is None else origin == truth["independent_source"]))
    return dict(q2_declared=declarations, q2_dev_null_rows=sum(row["path"] == "/dev/null" for row in declarations),
                q1_noaa_origin_only=q1_origin,
                q3_allocation_agreement=matches,
                q2_lammps=dict(files=facts, completed_before_submission=rows[seed]["end"] < rows[restart]["submit"],
                               seed_completed=rows[seed]["end"], restart_submitted=rows[restart]["submit"],
                               restart_bound=bindings[restart], checker=by_recipe["restart"]["verdict"],
                               numeric_score_assigned=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(audit(args.archive), sort_keys=True, indent=2) + "\n")
