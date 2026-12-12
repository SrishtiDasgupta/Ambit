"""Call-level submission evidence independent of a job's subsequent allocation."""
from collections import defaultdict
import re

from .isc_campaign_submission_guard import outside_launches
from .isc_e1_native import JOB_LINE


def printed_submissions(native, operations, job_calls, failures, jobs=()) -> dict:
    """One exact E1 print, one sbatch image, one witnessed origin."""
    if failures:
        return {}
    executions = defaultdict(list)
    for op in operations:
        if op["operation"] == "exec" and op["filename"] == "/usr/bin/sbatch":
            executions[op["job"], op["host"], op["boot"], op["pid"], op["at"]].append(op)
    inventory = {j["job"]: j for j in jobs}
    external = {}
    submissions = {}
    for job, proofs in native.items():
        if len(proofs) != 1:
            continue
        scope, (ctx, event, output) = proofs[0]
        matches = executions[scope, ctx.source_host, ctx.boot_id, event.tgid, event.boot_ns]
        if len(matches) != 1:
            continue
        op, = matches
        if scope is None:
            owners = op["executor_calls"]
        else:
            if not op.get("tree") or op.get("verified_job_scope") != scope or scope not in inventory:
                continue
            if scope not in external:
                external[scope] = outside_launches(inventory[scope], operations)
            owners = job_calls.get(scope, []) if external[scope] == [] else []
        if len(owners) == 1:
            locator = dict(op["evidence"])
            locator.pop("ordinal", None)
            locator.update(record_kind="sbatch_stdout", tgid=event.tgid,
                           exec_boot_ns=event.boot_ns, boot_ns=output.boot_ns,
                           bytes_written=output.bytes_written, printed=output.prefix.decode("ascii").strip())
            submissions[job] = dict(call=owners[0], evidence=[op["evidence"], locator])
    return submissions


def returned_submissions(calls: dict) -> dict:
    claims = defaultdict(set)
    for call, receipt in calls.items():
        stdout = receipt.get("stdout")
        if not isinstance(stdout, str):
            continue
        for line in stdout.splitlines():
            match = JOB_LINE.fullmatch((line.strip() + "\n").encode())
            if not match:
                continue
            # A bare number is also a common result of unrelated terminal commands.
            if match[1] and not re.search(r"\bsbatch\b", receipt.get("command") or ""):
                continue
            claims[(match[1] or match[2]).decode()].add(call)
    return {job: next(iter(calls)) for job, calls in claims.items() if len(calls) == 1}


def submission_status(job: str, accounting: dict | None) -> dict:
    row = accounting or {}
    allocated = row.get("allocated")
    state = row.get("state")
    disposition = "submitted"
    if allocated is True or row.get("hosts"):
        disposition = "allocated"
    elif (allocated is False and (state or "").startswith("CANCELLED")
          and row.get("start") in ("Unknown", "None", "") and row.get("elapsed_raw") == "0"):
        disposition = "cancelled before allocation"
    return dict(job=job, state=state, disposition=disposition,
                hosts=row.get("hosts") if accounting else None)
