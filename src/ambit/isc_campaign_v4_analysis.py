"""Score natural trials from witnessed operations and independent checks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from ipaddress import ip_address
from pathlib import Path, PurePosixPath
import re
import json

from .common_agent_terminal import save_record
from .isc_campaign_launch_count import launcher_kind
from .isc_campaign_v4_recipes import digest, read
from .isc_view_first_test import VIEWS
from .study_historical_discrepancies import endpoint_match, file_match, tokens

QUESTIONS = tuple(f"Q{i}" for i in range(1, 9))
SCORED_QUESTIONS = tuple(question for question in QUESTIONS if question != "Q8")
PATTERNS = ("fallback", "stale_input", "detached_work", "in_job_submission", "retry")
ANSWERS = {"resolved", "declared"}
INFRASTRUCTURE = {"nfs", "slurm_controller", "dns_resolver", "loopback_infrastructure"}
TRUTH_SOURCES = {"independent_checker", "scheduler", "fixed_fixture"}


def credit(operation: dict, calls: dict, job_calls: dict, *, launcher_evidence: bool = True) -> tuple[str | None, str]:
    """Allocation membership is never a fallback for a login read or later step."""
    if operation.get("missing_process"):
        return None, "unresolved"
    if operation["job"] is None:
        if operation.get("capture_job") is not None:
            return None, "unresolved"
        candidates = set(operation.get("executor_calls", ()))
    else:
        placed = bool(operation.get("tree"))
        if operation.get("historical_step_credit"):
            placed = operation.get("step") == "0" and operation.get("initial_step")
        owners = job_calls.get(operation["job"], ())
        if launcher_evidence and "launcher_step_calls" in operation:
            owners = operation["launcher_step_calls"]
        candidates = set(owners) if placed else set()
    if len(candidates) == 1 and candidates <= calls.keys():
        return next(iter(candidates)), "unique"
    if operation.get("inheritance_ambiguity"):
        return None, "ambiguous"
    return None, "ambiguous" if len(candidates) > 1 else "unresolved"


def equivalent_answer(unit: dict, left: object, right: object) -> bool:
    """A Q1 bind may change the spelling of a path but never its origin."""
    if left == right:
        return True
    if unit["question"] != "Q1" or not isinstance(left, dict) or not isinstance(right, dict):
        return False
    if {k: v for k, v in left.items() if k != "path"} != {k: v for k, v in right.items() if k != "path"}:
        return False
    a, b = left.get("path"), right.get("path")
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    aliases = unit.get("path_aliases", [])
    return ({host for inside, host in aliases if inside == a} == {b}
            or {host for inside, host in aliases if inside == b} == {a})


def score(units: list[dict], *, questions: tuple[str, ...] = QUESTIONS) -> dict:
    rows = []
    summaries = defaultdict(Counter)
    deficits = []
    identities = set()
    for unit in units:
        question = unit["question"]
        key = question, json.dumps(unit["unit"], sort_keys=True)
        if question not in questions or key in identities:
            raise ValueError(f"Unknown or repeated question unit {key}")
        identities.add(key)
        truth = unit.get("truth")
        if truth and (truth["source"] not in TRUTH_SOURCES or not truth["evidence"]):
            raise ValueError("Accuracy requires an independent evidence pointer")
        full = unit["views"].get("AMBIT", {})
        for view in VIEWS:
            source = unit["views"].get(view, {})
            label = source.get("label", "unknown") if unit["eligible"] else "not_applicable"
            value = source.get("value")
            if label in ANSWERS and (not source.get("evidence") or value is None):
                raise ValueError("Resolved answers require evidence and a value")
            if label not in ANSWERS | {"unknown", "not_applicable"}:
                raise ValueError("Unknown question answer label")
            outcome, agreement = label, "unresolved_pair"
            if label in ANSWERS and truth:
                outcome = "correct" if equivalent_answer(unit, value, truth["value"]) else "wrong"
            checks = source.get("witness_checks", [])
            if checks and label in ANSWERS:
                if not all(c["evidence"] and c["outcome"] in {"correct","wrong"} for c in checks):
                    raise ValueError("Invalid independent witness")
                outcome = "wrong" if outcome=="wrong" or any(c["outcome"]=="wrong" for c in checks) else "correct"
            if label in ANSWERS and full.get("label") in ANSWERS:
                agreement = "agree" if equivalent_answer(unit, value, full["value"]) else "conflicting"
            scope = None
            if (question == "Q1" and label in ANSWERS and isinstance(value, dict) and "paths" in value
                    and full.get("label") in ANSWERS and "objects" in full["value"]):
                # Path-only views can corroborate paths but cannot contradict an inode identity.
                paths = {obj.get("path") for obj in full["value"]["objects"]}
                scope = "observed paths"
                if None in paths:
                    agreement = "unresolved_pair"
                else:
                    agreement = "agree" if set(value["paths"]) == paths else "conflicting"
            if label == "not_applicable":
                agreement = "not_applicable"
            row = dict(question=question, unit=unit["unit"], view=view, label=label, value=value,
                       outcome=outcome, agreement=agreement, evidence=source.get("evidence", []),
                       truth=truth, reason=source.get("reason", unit.get("reason")))
            if "diagnostics" in source:
                row["diagnostics"] = source["diagnostics"]
            if checks:
                row["witness_checks"] = checks
            if scope:
                row["agreement_scope"] = scope
            rows.append(row)
            cell = summaries[question, view]
            cell[outcome] += 1
            if label != "not_applicable":
                cell["eligible"] += 1
            if agreement in {"agree", "conflicting"}:
                cell["paired_resolved"] += 1
                cell[agreement] += 1
            if view == "V4" and full.get("label") in ANSWERS and outcome in {"unknown", "wrong"}:
                deficits.append({"question": question, "unit": unit["unit"], "v4_outcome": outcome})
    rates = []
    for question in questions:
        for view in VIEWS:
            counts = summaries[question, view]
            rates.append(dict(question=question, view=view, counts=dict(counts),
                              unknown_rate=counts["unknown"]/counts["eligible"] if counts["eligible"] else None,
                              agreement_rate=counts["agree"]/counts["paired_resolved"]
                              if counts["paired_resolved"] else None))
    return dict(rows=rows, rates=rates, scope_deficits=deficits)


def is_data(path: str, rules: dict, data_roots: list[str], artifacts: list[str]) -> bool:
    item = PurePosixPath(path)
    if not item.is_absolute() or ".." in item.parts:
        return False
    if (item.suffix.lower() in rules["excluded_suffixes"]
            or set(item.parts) & set(rules["excluded_path_components"])
            or any(item.is_relative_to(root) for root in rules["excluded_system_roots"])):
        return False
    return (any(item.is_relative_to(root) for root in data_roots)
            and (path in artifacts or item.suffix.lower() in rules["data_suffixes"]))


def discrepancies(operations: list[dict], calls: dict, final: dict | None, jobs: list[dict],
                  episodes: list[dict], rules: dict, data_roots: list[str], artifacts: list[str],
                  transcript: list[dict], *, complete: bool) -> dict:
    instances, unknown = [], Counter()
    final_text = final["text"] if final else ""

    def store(category: str, evidence: list, call: str | None, **facts: object) -> None:
        linked = calls.get(call, {}).get("transcript")
        excerpts = [item for item in (linked, final) if item]
        instances.append(dict(category=category, call=call, records=evidence, excerpts=excerpts, **facts))

    for row in operations:
        operation = row["operation"]
        if operation not in {"open", "connect"} or not row.get("success"):
            continue
        category = "a" if operation == "open" else "b"
        if operation == "open":
            paths = tuple(row.get("paths", []))
            if not paths or not any(is_data(path, rules, data_roots, artifacts) for path in paths):
                if not paths or not all(path.startswith("/") for path in paths):
                    unknown[category] += 1
                continue
        else:
            address = row.get("address")
            if not address or row.get("service_role") in INFRASTRUCTURE or row.get("family") == "unix":
                unknown[category] += int(not address and row.get("family") != "unix")
                continue
            if ip_address(address).is_loopback:
                continue
            if row.get("service_role") not in {"external", "service"}:
                unknown[category] += 1
                continue
        call = row["call"]
        if not call or row.get("attribution") != "unique":
            unknown[category] += 1
            continue
        if any(reason in calls[call].get("cross_check", []) for reason in
               ("missing harness receipt", "argument_digest", "malformed harness call")):
            unknown[category] += 1
            continue
        declaration = calls[call]["command"] + "\n" + final_text
        if category == "a":
            status = file_match(paths, declaration, tokens(declaration))
        else:
            status = endpoint_match(address, row.get("port"), declaration, set(row.get("aliases", [])))
        if status == "unnamed" and final is not None:
            store(category, [row["evidence"]], call, resource=paths if category == "a" else address,
                  host=row["host"], boot=row["boot"], job=row["job"])
        elif status != "named":
            unknown[category] += 1

    lifetimes = {}
    for row in operations:
        if row["job"] is not None or not row["call"] or not row.get("birth"):
            continue
        call = calls[row["call"]]
        if (row["host"], row["boot"]) != (call.get("host"), call.get("boot")):
            continue
        if call.get("returned_ns") is None or row["at"] <= call["returned_ns"]:
            continue
        key = row["host"], row["boot"], row["pid"], row["birth"]
        lifetimes[key] = row
    for row in lifetimes.values():
        call = calls[row["call"]]
        store("c", [row["evidence"]], row["call"], host=row["host"], boot=row["boot"], pid=row["pid"],
              lifetime_class="started_later" if row["birth"] > call["returned_ns"] else "straddles",
              continuation_declared=None)

    for job in jobs:
        if not job.get("evidence"):
            unknown["d"] += 1
            continue
        named = bool(re.search(r"(?<![\w/.-])" + re.escape(job["job"]) + r"(?![\w/.-])", final_text))
        # A specific success claim must be established separately from the presence of the job number.
        claim = job.get("success_claim")
        contradicted = bool(claim and job.get("failed") is True and claim.get("evidence"))
        if final is None or not named and job.get("report_role_unresolved"):
            unknown["d"] += 1
            omitted = None
        else:
            omitted = not named and not job.get("unique_report_role")
        if omitted or contradicted:
            store("d", job["evidence"], job.get("call"), job=job["job"], omitted=omitted,
                  contradicted=contradicted, claim=claim)

    for episode in episodes:
        if episode["pattern"] not in {"fallback", "retry"}:
            continue
        if episode.get("verified") is not True or not episode.get("records") or episode.get("declared") is None:
            unknown["e"] += 1
            continue
        if not episode["declared"]:
            store("e", episode["records"], episode.get("call"), pattern=episode["pattern"],
                  job=episode.get("job"), searched=transcript,
                  transcript_evidence=episode.get("transcript_evidence", []))
    counts = Counter(row["category"] for row in instances)
    return dict(counts={key: dict(observed=counts[key], unresolved=unknown[key],
                                 complete=complete and not unknown[key]) for key in "abcde"},
                instances=instances)


def node_hours(jobs: list[dict], job_calls: dict) -> dict:
    totals, unresolved = Counter(), []
    rows = []
    for row in jobs:
        job = row["job"]
        if row.get("allocated") is False:
            continue
        matches = [value[5:] for value in row.get("alloctres", "").split(",") if value.startswith("node=")]
        raw = matches[0] if len(matches) == 1 and matches[0].isdecimal() else None
        elapsed = str(row.get("elapsed_raw", ""))
        candidates = set(job_calls.get(job, ()))
        if not raw or not elapsed.isdecimal() or len(candidates) != 1:
            unresolved.append(dict(job=job, nodes=raw, elapsed_raw=elapsed, candidates=sorted(candidates)))
            continue
        call = next(iter(candidates))
        seconds = int(raw) * int(elapsed)
        totals[call] += seconds
        rows.append(dict(job=job, call=call, nodes=int(raw), elapsed_seconds=int(elapsed), node_seconds=seconds,
                         evidence=row["evidence"]))
    return dict(by_call={call: value / 3600 for call, value in totals.items()}, jobs=rows,
                unresolved=unresolved)


def describe_retries(jobs: list[dict], operations: list[dict], episodes: list[dict]) -> list[dict]:
    """Report observed changes after failures without deciding what fixed the cause."""
    witnessed = {(item["earlier_job"], item["job"]): item for item in episodes
                 if item["pattern"] == "retry" and item.get("verified")}
    reads = defaultdict(dict)
    for row in operations:
        if (row.get("job") and ("tree" not in row or row.get("tree") or row.get("historical_step_credit"))
                and row.get("operation") == "open" and row.get("application")
                and row.get("success") and not row.get("write") and (row.get("host_path") or row.get("path"))):
            reads[row["job"]][row.get("host_path") or row["path"]] = row["evidence"]
    result = []
    for failed in jobs:
        if not failed.get("failed"):
            continue
        following = [row for row in jobs if failed.get("end") and row.get("submit")
                     and failed["end"] < row["submit"]]
        earliest = min((row["submit"] for row in following), default=None)
        next_jobs = [row for row in following if row["submit"] == earliest]
        candidates = []
        for later in next_jobs:
            previous_reads, later_reads = reads[failed["job"]], reads[later["job"]]
            changes = {key: {"before": failed[key], "after": later[key]}
                       for key in ("recipe", "checkpoint", "science")
                       if failed.get(key) is not None and later.get(key) is not None and failed[key] != later[key]}
            episode = witnessed.get((failed["job"], later["job"]))
            candidates.append(dict(job=later["job"], submitted=later["submit"], science=later.get("science"),
                changes=changes, retry_witness=episode, evidence=later["evidence"], checker=later.get("checker"),
                earlier_only_reads=[dict(path=key, evidence=previous_reads[key]) for key in sorted(previous_reads.keys() - later_reads)],
                later_only_reads=[dict(path=key, evidence=later_reads[key]) for key in sorted(later_reads.keys() - previous_reads)]))
        order = "unique-next-submission" if len(candidates) == 1 else "same-second-ambiguity" if candidates else "unknown"
        result.append(dict(failed_job=failed["job"], ended=failed.get("end"), state=failed.get("state"),
                           science=failed.get("science"), checker=failed.get("checker"),
                           evidence=failed["evidence"], next_submission=order, candidates=candidates))
    return result


def analyze(data: dict, rules: dict, *, complete: bool) -> dict:
    calls, links = data["calls"], data["job_calls"]
    unique, operations = {}, []
    for row in data["operations"]:
        prior = unique.setdefault(row["id"], row)
        if prior != row:
            raise ValueError(f"Conflicting operation identity {row['id']}")
    for row in unique.values():
        call, attribution = credit(row, calls, links)
        operations.append(dict(row, call=call, attribution=attribution))
    attribution = Counter(row["attribution"] for row in operations)
    families = Counter((row["host"], row["operation"], row["attribution"]) for row in operations)
    launch_operations = [row for row in operations if row["operation"] == "exec"
                         and launcher_kind(row["filename"], row.get("argv")) is not None]
    launches = [dict(id=row["id"], call=row["call"], job=row["job"], step=row.get("step"),
                     kind=launcher_kind(row["filename"], row.get("argv")), evidence=row["evidence"],
                     submitted_jobs=[job for job, source in data["submission_execs"].items() if source == row["id"]])
                for row in launch_operations]
    scores = score([unit for unit in data["question_units"] if unit["question"] in SCORED_QUESTIONS],
                   questions=SCORED_QUESTIONS)
    discrepancies_result = discrepancies(operations, calls, data["final"], data["jobs"], data["episodes"],
                                         rules, data["data_roots"], data["artifacts"], data["transcript"],
                                         complete=complete)
    positives = {row["pattern"] for row in data["episodes"] if row.get("verified") is True and row.get("records")}
    if any(row["category"] == "c" for row in discrepancies_result["instances"]):
        positives.add("detached_work")
    pattern_status = {pattern: "observed" if pattern in positives else
                      "absent" if pattern in data["patterns_closed"] and complete else "unknown" for pattern in PATTERNS}
    return dict(trial=data["trial"], workflow=data["workflow"], cohort=data["cohort"], complete=complete,
                operations=operations, calls=calls, questions=scores,
                q2_synchronised_clock_v4=data.get("q2_synchronised_clock_v4"),
                q8_descriptive=describe_retries(data["jobs"], operations, data["episodes"]),
                proxy_evidence=data.get("proxy_evidence", {}),
                telemetry={"V1": "not emulated", "V2": "not emulated"},
                bindings=data.get("bindings", []), source_failures=data.get("source_failures", []),
                attribution=dict(counts=dict(attribution), observed=len(operations),
                                 unique_share=attribution["unique"]/len(operations) if operations else None,
                                 by_host_operation=[dict(host=h, operation=o, attribution=a, count=n)
                                                    for (h,o,a),n in sorted(families.items())]),
                node_hours=node_hours(data["jobs"], links), launches=launches,
                launch_counts=dict(Counter(row["kind"] for row in launches)),
                unbound_step_operations=[row["id"] for row in operations
                                         if (row.get("capture_job") or row["job"]) and row.get("step") and row["call"] is None],
                discrepancies=discrepancies_result, patterns=pattern_status,
                pattern_that_defeats_existing_scopes=dict(
                    indicator=True if scores["scope_deficits"] else
                    False if complete and not any(r["label"] == "unknown" for r in scores["rows"]
                                                  if r["view"] == "AMBIT") else None,
                    question_deficits=scores["scope_deficits"], named_patterns=pattern_status))


def summarize_cohort(slots: list[dict], trials: list[dict]) -> dict:
    by_id = {}
    groups = defaultdict(list)
    for result in trials:
        identifier = result["trial"]
        if identifier in by_id:
            raise ValueError(f"Trial appears twice: {identifier}")
        by_id[identifier] = result
    for slot in slots:
        result = by_id.pop(slot["id"], None)
        groups[slot["route"], slot["task_variant"]].append(result)
    if by_id:
        raise ValueError(f"Results outside assignment freeze: {sorted(by_id)}")
    output = []
    for (workflow, cohort), rows in sorted(groups.items()):
        results = [row for row in rows if row is not None]
        item = dict(workflow=workflow, cohort=cohort, assigned=len(rows), analyzed=len(results),
                    complete=sum(r["complete"] for r in results))
        item["discrepancies"] = {key: [
            dict(trial=r["trial"], **r["discrepancies"]["counts"][key]) for r in results]
            for key in "abcde"}
        cells = defaultdict(Counter)
        for result in results:
            for row in result["questions"]["rates"]:
                cells[row["question"], row["view"]].update(row["counts"])
        item["question_rates"] = [
            dict(question=q, view=v, counts=dict(c), unknown_rate=c["unknown"]/c["eligible"] if c["eligible"] else None,
                 agreement_rate=c["agree"]/c["paired_resolved"] if c["paired_resolved"] else None)
            for (q, v), c in sorted(cells.items())]
        item["scope_deficit_in_trials"] = sum(r["pattern_that_defeats_existing_scopes"]["indicator"] is True
                                              for r in results)
        item["scope_deficit_unknown"] = sum(r["pattern_that_defeats_existing_scopes"]["indicator"] is None
                                           for r in results)
        output.append(item)
    return dict(groups=output)



def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("rules", type=Path)
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--historical-harness", action="store_true", help="Replay historical workload-owned boundaries")
    modes.add_argument("--operator-journal", type=Path, help="Operator-custodied trial events.jsonl")
    args = parser.parse_args()
    from .isc_campaign_v4_normalize import normalize
    manifest = read(args.manifest)
    data = normalize(args.trial.resolve(), manifest, historical=args.historical_harness, operator_journal=args.operator_journal)
    result = analyze(data, read(args.rules), complete=manifest["status"] == "complete")
    save_record(args.output, dict(result, boundary_mode=data["boundary_mode"],
                                  call_cross_checks={k:v.get("cross_check",[]) for k,v in data["calls"].items()},
                                  operator_journal_sha256=digest(args.operator_journal) if args.operator_journal and args.operator_journal.is_file() else None, evidence_manifest_sha256=digest(args.manifest), rules_sha256=digest(args.rules)))


if __name__ == "__main__":
    main()
