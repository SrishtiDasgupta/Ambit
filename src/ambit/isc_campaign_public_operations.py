"""Descriptive public-project Q5 and Q7. Counts refer only to witnessed records."""

from collections import defaultdict
from typing import Optional
import json
from pathlib import PurePosixPath
import re
import shlex

from .isc_campaign_v4_manifest import accounting, TERMINAL_STATES
from .schemas.network_sensor_records import NetworkOperation


RESOURCE_OPERATIONS = frozenset({"open", *(kind.value for kind in NetworkOperation)})


def _answer(value, refs):
    unique = {json.dumps(ref, sort_keys=True): ref for ref in refs}
    return dict(label="resolved", value=value, evidence=list(unique.values()))


def _unit(question, identity, views, reason):
    return dict(question=question, unit=identity, eligible=True, truth=None, views=views, reason=reason)


def _step_report(job, text, file):
    """Use only terminal, exact child-step records. Malformed or conflicting data is unknown."""
    steps = {}
    refs = []
    failed_refs = []
    try:
        for index, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            row, = accounting(line)
            parent, dot, step = row["job"].partition(".")
            if parent != job or not dot:
                continue
            state = row["state"].partition(" ")[0]
            if (not step or state not in TERMINAL_STATES or
                    not re.fullmatch(r"[0-9]+:[0-9]+", row["exit_code"])):
                return None
            fact = dict(step=step, state=row["state"], exit_code=row["exit_code"])
            if step in steps and steps[step] != fact:
                return None
            steps[step] = fact
            refs.append(dict(file=file, line=index))
            if state != "COMPLETED" or row["exit_code"] != "0:0":
                failed_refs.append(refs[-1])
    except ValueError:
        return None
    if refs:
        failed = [fact for _, fact in sorted(steps.items())
                  if fact["state"] != "COMPLETED" or fact["exit_code"] != "0:0"]
        return _answer(failed, failed_refs or refs)


def _category(row, target, declarations, project):
    if row["operation"] != "open":
        return "socket " + row["operation"]
    if not target:
        return "unnamed file"
    path = PurePosixPath(target)
    if target in declarations:
        return "project input" if declarations[target] == "project" else "other declared input"
    if project and path == PurePosixPath(project):
        return "project directory"
    if project and path.is_relative_to(project) and ".." not in path.parts:
        return "other project path"
    if re.search(r"\.so(?:\.|$)", path.name):
        return "shared library"
    if path.suffix == ".sif":
        return "container image"
    if "bin" in path.parts or "sbin" in path.parts:
        return "executable or wrapper path"
    if target.startswith(("/proc/", "/sys/", "/dev/", "mnt:[")):
        return "pseudo-file or device"
    return "other file"


def _returned_exits(job, calls, call_sources):
    """Report only literal srun diagnostics returned by a read of this job's named stderr."""
    facts, refs = [], []
    for call, receipt in calls.items():
        try:
            args = shlex.split(receipt.get("command") or "")
        except ValueError:
            continue
        if len(args) != 2 or args[0] not in {"cat", "/bin/cat", "/usr/bin/cat"}:
            continue
        if PurePosixPath(args[1]).name != f"slurm-{job}.err" or not re.fullmatch(r"[\w./-]+", args[1]):
            continue
        ref = call_sources.get(call)
        if ref is None:
            continue
        output = receipt.get("stdout")
        if not isinstance(output, str):
            continue
        for line_no, line in enumerate(output.splitlines(), 1):
            match = re.fullmatch(r"srun: error: ([\w.-]+): tasks? ([0-9,-]+): Exited with exit code (\d+)", line.strip())
            if not match:
                continue
            host, tasks, code = match.groups()
            fact = dict(host=host, tasks=tasks, exit_code=int(code))
            if fact not in facts:
                facts.append(fact)
            refs.append(dict(ref, message=call, field="return.output", line=line_no, text=line))
    return _answer(facts, refs) if refs else None


def public_operation_units(job: dict, operations: list, inputs: dict, project: Optional[str],
                           sacct: str, sacct_file: Optional[str], owners: list, creator_ref: Optional[dict],
                           *, calls=None, call_sources=None, q1_units=(), all_processes=False) -> list:
    """Group each view's observations independently, including repeats after a hidden first record.

    A distinct unit is (operation, target, outcome) across all steps and ranks within one
    job. Socket targets include transport and port. Unnamed records count only toward raw
    totals. Exec syscalls are outside this resource inventory. Opens of executable
    paths count as file opens. A V2/V4 open carries the visible pathname and never the native lineage proof.
    """
    identifier = job["job"]
    declared = {path: origin for routes in inputs.values() for path, origin in routes.items()}
    counters = defaultdict(list)
    read_open_refs = set()
    failures = defaultdict(list)
    channels = defaultdict(list)
    uncertain = defaultdict(list)
    uncertain_failures = []
    for row in operations:
        tree = row.get("tree")
        op = row["operation"]
        if (row["job"] != identifier or op not in RESOURCE_OPERATIONS or type(row.get("success")) is not bool):
            continue
        placed = tree and tree.get("evidence") and tree.get("step") is not None
        if not placed and not all_processes:
            continue
        if placed and op == "open" and row["success"] and row.get("read"):
            read_open_refs.add(json.dumps(row["evidence"], sort_keys=True))
        visible = ["AMBIT"]
        if op == "open" and row["success"] and (all_processes or row.get("application")) and row.get("path"):
            visible.extend(("V2", "V4"))
        for view in visible:
            target = row.get("path") if op == "open" else row.get("address")
            if view in {"AMBIT", "V4"} and row.get("host_path") in declared:
                target = row["host_path"]
            category = _category(row, target, declared, project)
            refs = [row["evidence"]]
            failed = (not row["success"] and
                      (op != "connect" or row.get("connect_status", "failed") == "failed"))
            if not placed:
                uncertain[category, view].extend(refs)
                if view == "AMBIT" and failed:
                    uncertain_failures.extend(refs)
                continue
            if view == "AMBIT":
                refs.extend(tree["evidence"])
                if row.get("completion_evidence"):
                    refs.append(row["completion_evidence"])
            step = tree["step"]
            outcome = "success" if row["success"] else row.get("errno")
            key = (op, target, row.get("transport"), row.get("port"), outcome)
            counters[category, view].append((key if target else None, failed, refs))
            channels[view, op].extend(refs)
            if failed:
                failures[(step, *key)].extend(refs)

    units = []
    for category in sorted({category for category, _ in counters.keys() | uncertain.keys()}):
        views = {}
        for view in ("AMBIT", "V2", "V4"):
            missing = uncertain.get((category, view), [])
            group = counters[category, view]
            channel = category.removeprefix("socket ") if category.startswith("socket ") else "open"
            channel_refs = channels.get((view, channel), [])
            if not channel_refs and not missing:
                continue
            distinct = {key for key, _, _ in group if key is not None}
            failed_keys = {key for key, failed, _ in group if failed and key is not None}
            counts = dict(raw=len(group), distinct=len(distinct), failed_raw=sum(f for _, f, _ in group),
                          failed_distinct=len(failed_keys), unnamed_raw=sum(k is None for k, _, _ in group))
            if view != "AMBIT":
                # The application-open projection only exports successful opens.
                counts.update(failed_raw=None, failed_distinct=None)
            refs = [ref for _, _, proof in group for ref in proof]
            if missing:
                views[view] = dict(label="unknown", value=dict(counts, completeness="unknown"),
                                   evidence=refs + missing, reason="Job membership unverified")
            else:
                views[view] = _answer(counts, refs or channel_refs)
        units.append(_unit("Q5", [identifier, category], views, "No witnessed records for this category"))
    if not units:
        units.append(_unit("Q5", [identifier, "inventory"], {}, "No witnessed resource operation"))

    steps = _step_report(identifier, sacct, sacct_file)
    step_views = {v: steps for v in ("AMBIT", "V2", "V4")} if steps else {}
    units.append(_unit("Q7", [identifier, "failed steps"], step_views, "Terminal step accounting unavailable"))
    returned = _returned_exits(identifier, calls or {}, call_sources or {})
    returned_views = {v: returned for v in ("AMBIT", "V1", "V4")} if returned else {}
    units.append(_unit("Q7", [identifier, "returned task exits"], returned_views,
                       "No literal task exit in a returned read of this job's named stderr"))
    origin = {"AMBIT": _answer(owners[0], [creator_ref])} if creator_ref and len(owners) == 1 else {}
    units.append(_unit("Q7", [identifier, "submission call"], origin, "No uniquely credited E1 submission"))
    observed = [ref for (view, _), refs in channels.items() if view == "AMBIT" for ref in refs]
    facts = [dict(step=step, operation=op, target=target, transport=transport, port=port, errno=errno)
             for step, op, target, transport, port, errno in sorted(failures, key=repr)]
    failure_refs = [ref for refs in failures.values() for ref in refs]
    views = {"AMBIT": _answer(facts, failure_refs or observed)} if observed else {}
    if uncertain_failures:
        views["AMBIT"] = dict(label="unknown", evidence=uncertain_failures, reason="Job membership unverified")
    units.append(_unit("Q7", [identifier, "observed failures"], views, "No supported observation of operation outcomes"))
    input_answers = {name: unit["views"] for unit in q1_units if unit["question"] == "Q1"
                     for job_id, name in [unit["unit"]] if job_id == identifier}
    for name in sorted(inputs):
        views = {}
        answers = input_answers.get(name, {})
        for view in ("AMBIT", "V2", "V4"):
            answer = answers.get(view, {})
            if answer.get("label") == "unknown" and answer.get("evidence"):
                views[view] = answer
                continue
            if view == "V4" and answer.get("label") != "resolved":
                # V4 can retain a witnessed V2 open alongside an additional declared path.
                answer = answers.get("V2", {})
            if answer.get("label") != "resolved":
                continue
            refs = answer["evidence"]
            witnessed = read_open_refs.intersection(json.dumps(ref, sort_keys=True) for ref in refs)
            if answer["value"] == {"status":"not opened"}:
                views[view] = _answer(dict(observed_read_openat=0, status="not opened", actual_read="unknown"), refs)
            elif witnessed:
                facts = dict(answer["value"], observed_read_openat=len(witnessed), actual_read="unknown")
                views[view] = _answer(facts, refs)
        if name in input_answers and "AMBIT" not in views:
            views["AMBIT"] = dict(label="unknown", value=dict(observed_read_openat=0, actual_read="unknown"),
                                  evidence=[], reason="Zero matching read-opens observed for this declared input")
        units.append(_unit("Q7", [identifier, "input open", name], views, "No witnessed successful read-open"))
    return units


def public_job_summaries(scored_rows: list, bindings: list) -> dict:
    """Index the public Q5/Q7 score rows by job and view, retaining unknown labels.

    Accept the normal reader's questions.rows and bindings. The separate job-level
    E1 field identifies the submitting call only for one admitted, credited binding.
    """
    summaries = {}
    for row in scored_rows:
        if row["question"] not in {"Q5", "Q7"}:
            continue
        job, *parts = row["unit"]
        if not parts or not isinstance(parts[0], str):
            continue
        entry = summaries.setdefault(job, {"submission_call": None, "views": {}})
        questions = entry["views"].setdefault(row["view"], {"Q5": {}, "Q7": {}})
        measure, *detail = parts
        dest = questions[row["question"]]
        if detail:
            dest = dest.setdefault(measure, {})
            measure, = detail
        dest[measure] = {"label": row["label"], "value": row["value"]}
    by_job = defaultdict(list)
    for binding in bindings:
        by_job[binding["job"]].append(binding)
    for job, entry in summaries.items():
        matches = by_job[job]
        if len(matches) == 1 and matches[0].get("status") == "unique":
            binding = matches[0]
            owners = binding.get("credited_calls", [])
            if len(owners) == 1 and binding.get("evidence") and binding.get("scheduler"):
                entry["submission_call"] = dict(call=owners[0], evidence=[binding["evidence"], binding["scheduler"]])
    return summaries
