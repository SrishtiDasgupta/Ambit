"""Call-level submission evidence independent of a job's subsequent allocation."""
from collections import defaultdict
import re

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
            step = op["tree"]["step"]
            if step == "batch":
                owners = job_calls.get(scope, [])
            elif str(step).isdecimal():
                owners = op.get("launcher_step_calls", [])
            else:
                owners = []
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


def allocation_message_owners(calls: dict, inventory, existing: dict) -> dict:
    """Match launcher diagnostics to scheduler jobs for the combined V4 view."""
    claims = defaultdict(set)
    for job, call in existing.items():
        claims[job].add(call)
    for call, receipt in calls.items():
        command = (receipt.get("command") or "").strip()
        launcher = re.match(r"^(?:/usr/bin/)?(srun|salloc)(?:\s|$)", command)
        if not launcher or re.search(r"(?:^|\s)--jobid(?:=|\s)", command):
            continue
        for line in (receipt.get("stdout") or "").splitlines():
            match = re.fullmatch(launcher[1] + r": (?:job (\d+) queued and waiting for resources|"
                                 r"Granted job allocation (\d+)|job (\d+) has been allocated resources)", line.strip())
            if match:
                job = next(value for value in match.groups() if value is not None)
                if job in inventory:
                    claims[job].add(call)
    return {job: next(iter(owners)) for job, owners in claims.items() if len(owners) == 1}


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

_SHORT_STATES = {"R":"RUNNING", "PD":"PENDING", "CG":"COMPLETING", "CD":"COMPLETED",
                 "F":"FAILED", "CA":"CANCELLED", "TO":"TIMEOUT"}
_STATES = set(_SHORT_STATES.values()) | {"CONFIGURING","SUSPENDED","PREEMPTED","NODE_FAIL",
                                         "BOOT_FAIL","OUT_OF_MEMORY","REQUEUED","DEADLINE"}


def visible_states(calls: dict) -> dict:
    """Last explicit job-specific scheduler state in the agent-visible transcript."""
    observed = {}
    for call, row in sorted(calls.items(), key=lambda item: item[1].get("returned_ns") or 0):
        cmd = (row.get("command") or "").strip()
        output = row.get("stdout")
        if not isinstance(output, str):
            continue
        selected = re.match(r"^(?:/usr/bin/)?(sacct|squeue)\s+-j\s+(\d+)\b", cmd)
        control = re.fullmatch(r"(?:/usr/bin/)?scontrol show job (\d+)(?: *\| *grep JobState)?", cmd)
        if control:
            job = control[1]
            states = re.findall(r"\bJobState=(\w+)",output)
        elif selected:
            program, job = selected.groups()
            lines = [line.split() for line in output.splitlines() if line.strip()]
            if program == "sacct":
                header = next((fields for fields in lines if "JobID" in fields and "State" in fields), [])
                if not header:
                    continue
                i, j = header.index("JobID"), header.index("State")
                states = [fields[j] for fields in lines if len(fields)>max(i,j) and fields[i]==job]
            elif re.fullmatch(r"""(?:/usr/bin/)?squeue -j \d+ -h -o ["']%T["']""",cmd):
                states = [output.strip()]
            elif re.fullmatch(r"""(?:/usr/bin/)?squeue -j \d+ -h -o ["']%i %t["']""",cmd):
                states = [v for k,v in (f for f in lines if len(f)==2) if k==job]
            else:
                continue
        else:
            continue
        if len(states)==1 and (state := _SHORT_STATES.get(states[0],states[0])) in _STATES:
            observed[job] = state,call
    return observed


def incomplete_submissions(units: list, jobs: list, snapshots: dict, submitted: dict,
                           operations: list) -> None:
    """A compatible launcher is a reason to withhold completeness, never proof of ownership."""
    possible = defaultdict(dict)
    launchers = [op for op in operations if op["operation"] == "exec"
                 and op.get("uid") == 39200065
                 and op.get("filename") in {"/usr/bin/sbatch", "/usr/bin/salloc", "/usr/bin/srun"}]
    for job in jobs:
        number = job["job"]
        if number in submitted:
            continue
        records = snapshots.get(number, [])
        if records and all(s["uid"] != 39200065 for s, _ in records):
            continue
        sessions = {(s["host"], s["alloc_sid"]) for s, _ in records if s["uid"] == 39200065}
        for op in launchers:
            if sessions and not any(op["host"] == host and op.get("sid") in (None, 0, sid)
                                    for host, sid in sessions):
                continue
            candidates = set(op.get("executor_calls", []))
            if op.get("call"):
                candidates.add(op["call"])
            for call in candidates:
                refs = possible[call].setdefault(number, list(job["evidence"]))
                refs.append(op["evidence"])
    for unit in units:
        if unit["question"] != "Q3":
            continue
        gaps = possible.get(unit["unit"][0])
        if gaps:
            answer = unit["views"].get("AMBIT", {})
            value = dict(answer.get("value") or {"submissions": [], "allocations": []})
            value.update(completeness="unknown", possible_jobs=sorted(gaps))
            unit["views"]["AMBIT"] = dict(label="unknown", value=value,
                                          reason="Possible submission without a proven submitter",
                                          evidence=answer.get("evidence", []) + [
                                              ref for refs in gaps.values() for ref in refs])


def project_submitting_calls(units: list[dict]) -> None:
    """Invert positive Q3 submissions per view, including proved members of partial lists."""
    claims = defaultdict(lambda: defaultdict(list))
    for unit in units:
        if unit["question"] != "Q3" or not unit["eligible"]:
            continue
        call, = unit["unit"]
        for view, answer in unit["views"].items():
            value = answer.get("value") or {}
            if not isinstance(value, dict) or not answer.get("evidence"):
                continue
            if answer["label"] not in ("resolved", "declared") and value.get("completeness") != "unknown":
                continue
            for submission in value.get("submissions", []):
                claims[submission["job"], view][call].extend(answer["evidence"])
    for unit in units:
        if unit["question"] != "Q7" or unit["unit"][1:] != ["submission call"]:
            continue
        for (job, view), owners in claims.items():
            if job != unit["unit"][0]:
                continue
            prior = unit["views"].get(view, {})
            if prior.get("label") in ("declared", "resolved"):
                owners[prior["value"]].extend(prior["evidence"])
            refs = [ref for sources in owners.values() for ref in sources]
            if len(owners) == 1:
                unit["views"][view] = dict(label="resolved", value=next(iter(owners)), evidence=refs)
            else:
                unit["views"][view] = dict(label="unknown", evidence=refs, reason="Conflicting submitting calls")


def login_process_window(replay) -> dict | None:
    """Bound absence by audited process lifecycle coverage of the controller scope."""
    import json
    binding = json.loads(replay.members['capture-binding.json'])
    terminal = json.loads(replay.members['capture-terminal.json'])
    if (replay.job is not None or binding.get('capture_scope') != 'target_and_descendants'
            or binding.get('ready_clock_kind') != 'boottime'
            or terminal.get('boot_id') != binding.get('boot_id')
            or terminal.get('capture_lifecycle_complete') is not True
            or replay.health.get('process', {}).get('status') != 'clean'):
        return None
    marks = defaultdict(list)
    member = 'process/events.jsonl'
    for raw in replay.members[member].splitlines():
        record = json.loads(raw)
        if record['record_kind'] == 'health':
            mark = record['payload']
            marks[mark['status']].append(mark['boot_ns'])
    if len(marks['started']) != 1 or len(marks['stopped']) != 1:
        return None
    ready = binding.get('collectors_ready_boottime_ns')
    stop = terminal.get('capture_stopped_boottime_ns')
    if type(ready) != int or type(stop) != int:
        return None
    return dict(host=replay.host, boot=binding['boot_id'], start=max(ready, marks['started'][0]),
                end=min(stop, marks['stopped'][0]), evidence=[replay.evidence(f) for f in
                ('capture-binding.json', member, 'capture-terminal.json')])


def empty_job_sets(units: list, calls: dict, operations: list, windows: list, failures: list) -> None:
    """Project negative job-set evidence only; an empty set makes no Q3 execution claim."""
    _candidate_empty_job_sets(units, calls, operations, windows, failures)
    for unit in units:
        if unit['question'] != 'Q3' or not unit['eligible']:
            continue
        call = calls[unit['unit'][0]]
        for answer in unit['views'].values():
            require_submission_scope(answer, call)


def require_submission_scope(answer: dict, call: dict) -> None:
    """Withhold only the negative submission claim when the process scope is unproven."""
    value = answer.get('value') or {}
    if value.get('submissions') != [] or value.get('completeness') == 'unknown':
        return
    if call.get('executor_windows') or call.get('no_process_disposition'):
        return
    del value['submissions']
    value['completeness'] = 'unknown'
    answer.update(label='unknown', reason='no journal executor or explicit no-process disposition')


def _candidate_empty_job_sets(units: list, calls: dict, operations: list, windows: list, failures: list) -> None:
    if failures or len(windows) != 1 or not windows[0]:
        return
    window = windows[0]
    process = [r for r in operations if r.get('job') is None and r['host'] == window['host']
               and r['boot'] == window['boot'] and r['operation'] in ('fork','process_exec','exec')]
    owners = {c for r in process for c in r.get('executor_calls', [])}
    owners.update(r['call'] for r in operations if r.get('call'))
    for unit in units:
        if unit['question'] != 'Q3' or not unit['eligible']:
            continue
        identifier, = unit['unit']
        call = calls[identifier]
        start, end = call.get('dispatch_ns'), call.get('returned_ns')
        seq = call.get('boundary_sequences') or ()
        if (len(seq) != 2 or not all(type(n) == int for n in seq) or not 0 < seq[0] < seq[1]
                or type(start) != int or type(end) != int or not window['start'] <= start <= end <= window['end']
                or (call.get('host'), call.get('boot')) != (window['host'], window['boot'])):
            continue
        journal = dict(call['transcript'], dispatch_seq=seq[0], return_seq=seq[1])
        busy = any(start <= r['at'] <= end for r in process)
        # V1 and V2 have no login lifecycle channel. V3 can exclude new work in
        # a quiet window. V4 can also identify executor-free calls in its agent log.
        for view in ('V3', 'V4', 'AMBIT'):
            previous = unit['views'].get(view, {})
            if previous.get('value') is not None or previous.get('reason') or previous.get('evidence'):
                continue
            refs = [journal, *window['evidence'], *call.get('no_process_disposition', [])]
            if view == 'AMBIT':
                if identifier in owners or call.get('executor_windows') or 'executor_windows' not in call:
                    continue
            else:
                if view == 'V4' and call.get('stdout') and any(
                        JOB_LINE.fullmatch((line.strip() + '\n').encode()) for line in call['stdout'].splitlines()):
                    continue
                if busy:
                    ref = call.get('harness_empty_executors') if view == 'V4' else None
                    if not ref:
                        continue
                    refs.append(ref)
            unit['views'][view] = dict(label='resolved', value={'submissions': []},
                                       reason='complete window, none credited', evidence=refs)
