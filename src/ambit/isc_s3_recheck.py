"""Independently verify S3 child submission ancestry from sealed sources."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from .isc_e1_live_plan import S3
from .isc_scenario_stage_b_recheck import captures, document
from .schemas.trusted_successful_exec import TrustedSbatchStdout
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .study_history_noaa import life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals

ROOT = Path("temp/ambit-worker-profiles-isc-s3r1")


def recount(root: Path = ROOT) -> dict:
    cases = document(root / "ordinary/controller-result.json")["cases"]
    _, data, digests, receipt = captures(root, "white-lion-node4")
    native = root.name == S3
    output_by_exec = {}
    if native:
        for event in decode_successful_exec_with_stdout(data["success/events.jsonl"]):
            if isinstance(event, TrustedSbatchStdout):
                output_by_exec[event.tgid, event.exec_boot_ns] = event
    binding, _, lifecycle, execs = life_sources(data)
    notices = _native_notices(data["notices.jsonl"], "white-lion-node4", binding["boot_id"])
    intervals, _ = _rank_process_intervals(lifecycle, execs, notices)
    health = receipt["replay"]["native_source_audit"]["sources"]
    rows = []
    for case in cases:
        row = dict(run_id=case["run_id"], parent=case.get("parent"), child=case.get("child"),
                   science=case.get("science", {}).get("disposition"))
        directory = root / "ordinary" / case["case"]
        artifact = directory / "child-submit.json"
        if not artifact.is_file() or "child" not in case:
            rows.append(dict(row, verified=False, reason="independent child submit receipt absent"))
            continue
        child = document(artifact)
        context = document(directory / "injob-context.json")
        raw_stdout = child["stdout"].strip().split(";", 1)[0]
        expected_argv = tuple(arg.encode() for arg in child["argv"])
        first, last = child["before"]["boot_high"], child["after"]["boot_low"]
        task = (int(case["parent"]), int(context["submit_step"]), 0)
        records = [event for event in execs if event.filename == b"/usr/bin/sbatch"
                   and event.observed_argv == expected_argv and first <= event.boot_ns <= last
                   and any(lo <= event.boot_ns < hi and owner == task
                           for lo, hi, owner in intervals[event.tgid])]
        account_ok = all(document(directory / f"accounting-{job}.json")["rc"] == 0
                         for job in (case["parent"], case["child"]))
        row.update(verified=(len(records) == 1 and raw_stdout == case["child"] and account_ok
                             and child["before"]["boot_id"] == binding["boot_id"]
                             and child["after"]["boot_id"] == binding["boot_id"]
                             and context["parent"] == case["parent"]
                             and f"--dependency=afterok:{case['parent']}" in child["argv"]
                             and all(health[source]["status"] == "clean" for source in ("success", "process"))),
                   parent_submission_rank=task, native_sequences=[event.sequence for event in records],
                   native_submit_member_sha256=digests["success/events.jsonl"], accounting_queries_succeeded=account_ok)
        if native:
            matching_output = []
            for event in records:
                output = output_by_exec.get((event.tgid, event.boot_ns))
                if output is None or output.bytes_written != len(output.prefix):
                    continue
                pattern = re.escape(case["child"].encode("ascii")) + rb"(?:;[A-Za-z0-9._-]+)?\n"
                if re.fullmatch(pattern, output.prefix) and output.boot_ns <= last:
                    matching_output.append(event.sequence)
            row.update(verified=row["verified"] and len(matching_output) == 1,
                       matching_job_id_write_sequences=matching_output)
        rows.append(row)
    return dict(schema="ambit.isc-s3-independent/v1", rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    with args.destination.open("x", encoding="utf-8") as file:
        json.dump(recount(args.root), file, indent=2, sort_keys=True)
        file.write("\n")
