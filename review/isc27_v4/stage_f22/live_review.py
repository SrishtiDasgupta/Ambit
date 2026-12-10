"""Verify direct live witnesses against the F2.2 candidate."""
from dataclasses import replace
import json
from pathlib import Path
import sys

from build_candidate import OUT, pin

sys.path.insert(0, str(OUT / "release_bundle/runtime.pyz"))
from src.ambit.isc_e1_native import binding_for, submission_argument_checks, submission_witnesses
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout


def review(root: Path) -> dict:
    operator_bytes = (root / "login.json").read_bytes()
    operator = json.loads(operator_bytes)
    if operator["rc"] != 0:
        raise ValueError(f"observer failed, see {root / 'login.json'}")
    report = json.loads(operator["stdout"])
    assert report["setup"]["restored_configuration_sha256"] == report["after"]["restored_configuration_sha256"]
    assert report["release"]["artifacts"]["runtime.pyz"] == json.loads((OUT / "candidate.json").read_bytes())["runtime_sha256"]
    native = (root / "success.jsonl").read_bytes()
    events = decode_successful_exec_with_stdout(native)
    evidence = list(submission_witnesses(events))
    rows = []
    baseline = None
    for case in report["controller"]["cases"]:
        if case.get("live_scheduler"):
            scheduler = parse_snapshot(case["live_scheduler"])
            candidates = [proof for job, proof in evidence if job == scheduler["job"]]
            binding = binding_for(scheduler, candidates, allow_wait=True)
            outcome = binding["verdict"]
            body_completed = bool(case["body"] and case["body"]["job"] == scheduler["job"]
                                  and case["job"] + "|COMPLETED|0:0" in (case["accounting"] or ""))
            passed = (outcome == "unique" and scheduler["job"] == case["job"] and not case["expected_rejection"])
            if baseline is None and passed and case["case"] == "canonical --opt=value":
                baseline = (scheduler, candidates[0])
            rows.append(dict(case=case["case"], passed=passed, binding=binding,
                             parser_checks=submission_argument_checks(tuple(case["argv"])), job=case["job"],
                             body_completed=body_completed, accounting=case["accounting"],
                             observed_argv_status=candidates[0][1].argv_status if len(candidates) == 1 else None))
        else:
            passed = bool(case.get("expected_rejection") and case.get("rc") not in (0, None) and not case.get("job"))
            rows.append(dict(case=case["case"], passed=passed, binding=None,
                             scheduler_rejection=case.get("stderr"), exception=case.get("exception")))
    negatives = [] if baseline is None else rejection_controls(*baseline)
    missing_argv = None
    if baseline:
        scheduler, (context, event, output) = baseline
        unavailable = replace(event, argv=b"", argv_bytes_total=0, argv_status="unavailable")
        missing_argv = binding_for(scheduler, [(context, unavailable, output)])
    terminal = report["terminal"]
    retained = terminal.get("storage", {}).get("archive_terminal_receipts", {})
    return dict(passed=len(rows) == 28 and all(row["passed"] for row in rows)
                and len(negatives) == 13 and all(row["passed"] for row in negatives)
                and "success" in retained and not events[-1].stdout_dropped,
                rows=rows, synthetic_rejection_controls_on_live_witness=negatives,
                original_argv_only_negative_control=missing_argv,
                inputs_sha256={"login.json": pin(operator_bytes), "success.jsonl": pin(native)},
                success_terminal=retained.get("success"), restored=report["after"]["restored_configuration_sha256"])


def rejection_controls(scheduler, candidate):
    context, event, output = candidate
    rows = []

    def check(label, live, candidates):
        result = binding_for(live, candidates)
        rows.append(dict(case=label, passed=result["verdict"] != "unique", binding=result))

    for field, value in dict(host="other-host", alloc_sid=event.session_id + 1, uid=event.uid + 1,
                             name="wrong-name", workdir="/wrong", command="/wrong/job.sh",
                             submit_ns=scheduler["submit_ns"] + 3_600_000_000_000).items():
        check(field, {**scheduler, field: value}, [candidate])
    argv = event.observed_argv
    raw = b"\0".join((*argv[:-1], b"--dependency=afterok:123", argv[-1], b""))
    dependent = replace(event, argv=raw, argv_bytes_total=len(raw))
    check("dependency", dict(scheduler, dependency="afterok:666"), [(context, dependent, output)])
    check("different job ID", dict(scheduler, job=str(int(scheduler["job"]) + 100000)), [candidate])
    check("no observed print", scheduler, [])
    check("wrong exec lifetime", scheduler, [(context, event, replace(output, exec_boot_ns=output.exec_boot_ns-1))])
    competing = replace(event, tgid=event.tgid + 1, exec_pid=event.exec_pid + 1,
                        boot_ns=event.boot_ns + 1, sequence=event.sequence + 1)
    check("duplicate job-ID prints across executions", scheduler, [candidate, (
        context, competing, replace(output, tgid=competing.tgid, exec_boot_ns=competing.boot_ns))])
    # F2.2 intentionally admits unavailable argv when identity is independently proven.
    # Combine the missing argv with a missing print to exercise its fail-closed boundary.
    check("unavailable argv and no print", scheduler, [])
    return rows


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2, sort_keys=True))
