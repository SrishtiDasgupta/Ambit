"""Reconcile user-captured, second-resolution sacct output with the sealed jobs."""

import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_table(name, delimiter=","):
    with (HERE / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file, delimiter=delimiter))


def write_table(name, rows):
    with (HERE / name).open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def difference(row, end, start):
    return int((datetime.fromisoformat(row[end]) - datetime.fromisoformat(row[start])).total_seconds())


def main():
    source = HERE / "slurm-accounting.psv"
    accounting = read_table(source.name, "|")
    by_id = {row["JobIDRaw"]: row for row in accounting}
    evidence = json.loads((HERE / "operational-evidence.json").read_text())
    assignments = evidence["trials"] + evidence["fixed_controls"]
    expected = {job["job"] for trial in assignments for job in trial["jobs"]}
    required = {job + suffix for job in expected for suffix in ("", ".batch", ".0")}
    if len(accounting) != len(by_id) or set(by_id) != required:
        raise ValueError(f"Different or duplicate Slurm IDs. Missing {required - by_id.keys()}. Extra {by_id.keys() - required}.")
    if len(evidence["trials"]) != 20 or len(evidence["fixed_controls"]) != 10 or len(expected) != 32:
        raise ValueError("Unexpected NOAA population")

    all_jobs, all_trials = [], []
    counters = ("queue_s", "eligible_wait_s", "job_elapsed_s", "scientific_step_elapsed_s",
                "allocated_cpu_s", "allocated_node_s")
    for trial in assignments:
        job_rows = []
        for job in trial["jobs"]:
            key = job["job"]
            parent, science = by_id[key], by_id[key + ".0"]
            expected_accounting = job["accounting_stdout"].splitlines()
            for row in (parent, science):
                if not any(line.split("|")[:3] == [row["JobIDRaw"], row["State"], row["ExitCode"]]
                           for line in expected_accounting):
                    raise ValueError(f"State or exit code disagrees with sealed accounting for {row['JobIDRaw']}")
                if difference(row, "End", "Start") != int(row["ElapsedRaw"]) or row["Suspended"] != "00:00:00":
                    raise ValueError(f"Unexpected elapsed or suspension fields for {row['JobIDRaw']}")
            elapsed = int(parent["ElapsedRaw"])
            cpu, nodes = int(parent["AllocCPUS"]), int(parent["NNodes"])
            if int(parent["CPUTimeRAW"]) != elapsed * cpu or (cpu, nodes) != (8, 4):
                raise ValueError(f"Unexpected allocations for {key}")
            job_rows.append(dict(trial=trial["trial"], controller=trial["controller"], profile=trial["profile"],
                job=key, job_state=parent["State"], scientific_verdict="pass" if job["science_pass"] else "fail",
                scientific_step=key + ".0", step_state=science["State"],
                queue_s=difference(parent, "Start", "Submit"), eligible_wait_s=difference(parent, "Start", "Eligible"),
                job_elapsed_s=elapsed, scientific_step_elapsed_s=int(science["ElapsedRaw"]),
                allocated_cpus=cpu, allocated_nodes=nodes, allocated_cpu_s=int(parent["CPUTimeRAW"]),
                allocated_node_s=nodes * elapsed, scheduler_source=source.name, sealed_state_member=job["evidence"]))
        all_jobs.extend(job_rows)
        all_trials.append(dict(trial=trial["trial"], controller=trial["controller"], profile=trial["profile"],
            coverage="complete accepted jobs and science steps" if job_rows else "reconciled no-job closure",
            accepted_jobs=len(job_rows), failed_jobs=sum(j["scientific_verdict"]=="fail" for j in job_rows),
            **{metric:sum(j[metric] for j in job_rows) for metric in counters}))

    write_table("slurm-jobs.csv", all_jobs)
    write_table("slurm-trials.csv", all_trials)
    joined = {row["trial"]: row for row in all_trials}
    for path in ("trial-comparison.csv", "fixed-controls.csv", "matched-comparisons.csv"):
        rows = read_table(path)
        arms = ("reference_", "changed_") if path.startswith("matched") else ("",)
        for row in rows:
            for arm in arms:
                values = joined[row[arm+"trial"]]
                columns = {"queue_s":"queue_s", "eligible_wait_s":"eligible_wait_s", "scheduler_job_s":"job_elapsed_s",
                           "scientific_step_s":"scientific_step_elapsed_s", "allocated_cpu_seconds":"allocated_cpu_s",
                           "allocated_node_seconds":"allocated_node_s","slurm_accounting_coverage":"coverage"}
                row.update({arm+k:values[v] for k,v in columns.items()})
        write_table(path, rows)
    print(f"{len(all_jobs)} jobs and scientific steps, {len(all_trials)} assignments/cases, {len(accounting)} raw rows")
    print(f"Accounting input SHA-256 {hashlib.sha256(source.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
