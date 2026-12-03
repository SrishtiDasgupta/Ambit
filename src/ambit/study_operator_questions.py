"""Replay explicit operator questions on the corrected sealed study cohort."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path

from .attributed_operations import checked, digest, encode, publication, ref
from .noaa_campaign_result import check_job
from .noaa_oisst_workflow import input_name
from .study_history import Evidence
from .study_history_noaa import worker_windows
from .study_population import read_pinned
from .study_propagation import escape, retry_edges, trial_graph
from .study_proxy_transfer import aggregate_bounds, connection_bounds
from .study_resource_measurements import BOUNDED_SCHEMA, RESOURCE_MEASURES, resource_measurements
from .study_rank_runtime_ablation import ordinary_step_evidence
from .study_site_policy import accepted

CONTRACT = "docs/ambit/isc_operator_questions_v1.json"
CONTRACT_PIN = "d8eae725f8814bfd8da446252f652cf39bc2e4bf2a98ccba1493d91b5ebb776a"
CONTRACT_V2 = "docs/ambit/isc_operator_questions_v2.json"
CONTRACT_V2_PIN = "768850bc281ec8ff9ba4579631f2c9cc7b8766926bbc830792785731d948471d"
TRANSFER_MEASURES = ("worker_image_proxy_connects_with_transfer", "worker_exit_proxy_connects_with_transfer")
MODES = ("ordinary", "full", "withheld")
NETWORK = {
    "proxy_connect": "worker-image-proxy-connects",
    "proxy_positive_transfer": "worker-image-proxy-connects-with-transfer",
}
FILE_OPERATIONS = {"open", "seed-open", "project-open", "staged-open"}


def load(path: str | Path, pin: str) -> dict:
    path = Path(path)
    return json.loads(read_pinned(path.parent.resolve(), path.name, pin))


def distinct(values: list) -> list:
    return [json.loads(raw) for raw in sorted({encode(value) for value in values})]


def answer(value: object = None, sources: list | None = None, **fields: object) -> dict:
    return dict(status="unresolved" if value is None else "resolved", value=value, sources=sources or [], **fields)


def placement_answer(ordinary: tuple | None, notice: tuple | None) -> dict:
    readings = [w for w in (ordinary, notice) if w]
    if len(readings) == 2 and ordinary[0] != notice[0]:
        return dict(answer(sources=[r[1] for r in readings]), status="conflict", candidates=[r[0] for r in readings])
    return answer(readings[0][0] if readings else None, [r[1] for r in readings])


def compare_answers(left: dict, right: dict) -> str:
    a, b = left["status"], right["status"]
    if a == "conflict" or b == "conflict":
        return "conflict"
    if a == b == "resolved":
        return "agreement" if left["value"] == right["value"] else "conflict"
    if a == "resolved":
        return "loss"
    if b == "resolved":
        return "gain"
    return "unresolved"


def accuracy(expected: object, actual: dict) -> str:
    if actual["status"] == "unresolved":
        return "unresolved"
    return "correct" if actual["status"] == "resolved" and actual["value"] == expected else "wrong"


def backing_answer(expected: dict, occurrences: list[dict], sources: list | None = None, *,
                   complete: bool = False) -> dict:
    """Match independently chosen operands to scoped occurrence evidence."""
    candidates, results, absent, raw_records, proofs = set(), [], [], {}, list(sources or [])
    for event in occurrences:
        target = event.get("target")
        if not isinstance(target, dict):
            continue
        if (event["operation"] not in FILE_OPERATIONS or event["stage"] != "workload"
                or event["actor"] not in {"worker", "solver"}
                or (event["job"], event["rank"]) != (expected["job"], expected["rank"])
                or str(event["step"]) not in {"0", f'{expected["job"]}.0'}
                or expected["path"] not in {target.get("path"), target.get("resolved_path")}
                or target.get("write") != expected["write"]
                or event["id"] in candidates):
            continue
        candidates.add(event["id"])
        proofs.extend(event["sources"])
        if event.get("native_record"):
            raw_records[event["id"]] = event["native_record"]
        if (event["outcome"] != "success" or not (target.get("verified_backing") or target.get("matches_worker_view"))
                or not all(target.get(k) for k in ("device", "inode", "mount_id", "mount_namespace_inode", "pid"))):
            absent.append(dict(event=event["id"], outcome=event["outcome"], result=target.get("result")))
            continue
        process = dict(event.get("process") or {})
        process.update(pid=target["pid"], cgroup_id=target["cgroup_id"])
        process.setdefault("host", expected.get("host"))
        if "boot_id" not in process and expected.get("boot"):
            process["boot_id"] = expected["boot"]
        results.append(dict(process=process, object={k: target[k] for k in
                            ("device", "inode", "mount_id", "mount_namespace_inode")}))
    unsupported = any(row["outcome"] == "success" for row in absent)
    value = distinct(results) if results or (complete and not unsupported) else None
    return answer(value, distinct(proofs), occurrences=sorted(candidates), failed_or_unverified=absent,
                  complete_native_scope=complete, raw_records=raw_records)


def retry_answers(attempts: list[dict], *, withhold_feedback: bool = False) -> dict:
    admitted = [dict(a, feedback={}) for a in attempts] if withhold_feedback else attempts
    by_id = {a["id"]: a for a in admitted}
    result = {}
    for row in retry_edges(admitted):
        key = row["level"], row["next"], row["unit"]
        proofs = [*row["sources"], *by_id[row["next"]]["sources"],
                  *(p for key in row["candidates"] for p in by_id[key]["sources"])]
        result[key] = answer(row["prior"], distinct(proofs), candidates=row["candidates"], reason=row["reason"])
    return result


def socket_answer(row: dict | None, complete: bool, *, transfer: bool, sources: list) -> dict:
    operations = [] if row is None else [
        op for op in row["peer_operations"]
        if not transfer or any(t["bytes"] > 0 for t in op["transfer_records"])]
    return answer(len(operations) if complete else None, sources, subtotal=len(operations),
                  coverage="complete" if complete else "incomplete",
                  process=row.get("process") if row else None,
                  window=[row.get("start"), row.get("end")] if row else None,
                  stream_sha256=row["source_sha256"] if row else {},
                  operations=operations)


def paired(trial: str, workflow: str, question: str, unit: object, answers: dict | None, **detail: object) -> dict:
    return dict(trial=trial, workflow=workflow, question=question, unit=unit, eligible=answers is not None,
                answers=answers, ordinary_to_full=compare_answers(answers["ordinary"], answers["full"]) if answers else None,
                full_to_withheld=compare_answers(answers["full"], answers["withheld"]) if answers else None, **detail)


def rewind_retries(workflow: str, history: dict, observations: dict, inputs: Evidence,
                   units: list[str], rank: dict, address: dict, removal: dict) -> list:
    attempts = {}
    for mode in ("ordinary", "full"):
        graph = trial_graph(workflow, history, observations if mode == "full" else {}, inputs, units,
                            mode=mode, rank=rank, rank_address=address)
        attempts[mode] = graph["attempts"]
        if mode == "ordinary":
            original = removal["ordinary"]["retained_retry_edges"]
            regenerated = [edge for edge in retry_edges(graph["attempts"]) if edge["state"] == "confirmed"]
            if original != regenerated:
                raise ValueError(f"ordinary reply replay differs for {history['trial']}")
    results = {mode: retry_answers(rows) for mode, rows in attempts.items()}
    results["withheld"] = retry_answers(attempts["full"], withhold_feedback=True)
    eligible = set(results["ordinary"]) | set(results["full"])
    if not eligible:
        return [paired(history["trial"], workflow, "reissue", None, None, reason="no later same-obligation candidate")]
    return [paired(history["trial"], workflow, "reissue", unit,
                   {mode: results[mode].get(unit, answer(reason="candidate relation unavailable in this mode"))
                    for mode in MODES})
            for unit in sorted(eligible)]


def named_file(workflow: str, argv: list, plan: dict, dates: list[str], rank: int) -> tuple[str, bool] | None:
    if workflow == "noaa":
        day = dates[rank]
        source = {"project": "/shared-project", "staged": "/job-inputs"}.get(plan.get(day))
        return (f"{source}/{input_name(date.fromisoformat(day))}", False) if source else None
    if workflow == "heat" and argv[:1] == ["heat"] and len(argv) >= 3 and argv[2].startswith("/"):
        return argv[2], False
    if workflow == "trajectory" and rank == 0:
        if argv[:2] == ["trajectory", "produce"] and len(argv) == 4:
            return argv[3], True
        if argv[:2] == ["trajectory", "analyze"] and len(argv) == 3:
            return argv[2], False
    if workflow == "ensemble" and argv[:1] == ["ensemble"] and len(argv) >= 3 and argv[1].startswith("/"):
        return argv[1], False
    return None


def worker_placement(rank: dict, rank_key: str, address: dict) -> tuple | None:
    witnesses = [(host, receipt["witnesses"][rank_key]) for host, receipt in rank["evidence"].items()
                 if receipt["witnesses"].get(rank_key, {}).get("entry")]
    if not witnesses:
        return None
    if len(witnesses) != 1:
        raise ValueError(f"multiple native rank placements for {rank_key}")
    host, _ = witnesses[0]
    return host, dict(address, pointer=address["pointer"] + f"/evidence/{host}/witnesses/{escape(rank_key)}/entry")


def check_acquisitions(job: str, prefix: str, count: int, members: dict, archive: str,
                       events: list[dict], intent: dict) -> list[dict]:
    result = check_job(dict(job_id=job, rank_count=count), {"source": prefix}, members)
    by_rank = []
    references = [ref(archive, member=name) for name in ("contract/manifest.json", "contract/reference.json") if name in members]
    for rank in range(count):
        member = prefix + f"work/worker-{rank}.json"
        evidence = references + ([ref(archive, member=member)] if member in members else [])
        reading = answer(sources=evidence, reason="complete independent job validation or rank input source missing")
        if result["passed"] is True:
            row = json.loads(members[member])
            items = row.get("input_sources", {})
            if (set(items) == {item["date"] for item in row["days"]}
                    and all(items[day] == intent.get(day) for day in items)
                    and str(row["step_id"]) == "0"):
                supplies = [{"date": item["date"], "sha256": item["sha256"]} for item in row["days"]
                            if items[item["date"]] == "archive"]
                reading = answer(supplies, evidence, reported_sources=items)
        native = [row for row in events if row["operation"] == "acquire" and row["actor"] == "worker"
                  and row["outcome"] == "success" and (row["job"], row["rank"]) == (job, rank)]
        observed = distinct([dict(date=row["item"], sha256=row["digest"]) for row in native])
        native_proofs = distinct([p for row in native for p in row["sources"]])
        if observed and reading["status"] == "resolved" and not all(item in reading["value"] for item in observed):
            full = dict(answer(sources=distinct(evidence + native_proofs)), status="conflict",
                        candidates=[reading["value"], observed])
        else:
            # A native, validated acquisition supplies a positive answer even when the job-wide check is missing.
            full = dict(reading, native_witness=observed, sources=distinct(evidence + native_proofs))
            if reading["status"] == "unresolved" and observed:
                full = answer(observed, full["sources"], native_witness=observed)
        by_rank.append(dict(ordinary=reading, full=full, withheld=reading))
    return by_rank


def noaa_file_alternative(run: str, job: str, rank: int, observations: dict, existing: list[dict]) -> list[dict]:
    """Restore opens witnessed through the independent marker-to-kernel-exit reader."""
    item = observations.get(f"{job}/{rank}")
    if not item:
        return existing
    process = item["process"]
    host = process["host"]
    pin = item["source_sha256"]
    sources = [ref(f"{run}/sealed-inputs/{host}.{extension}") for extension in ("json", "tar.gz")]
    identities = {tuple(row["identity"]) for row in existing if row["operation"] in FILE_OPERATIONS}
    result = list(existing)
    for op in item["opens"]:
        if op["flags"] & 0x200003 or not op["complete_paths"]:  # Linux O_PATH or write access.
            continue
        backing = op["object"] or [host, process["boot"], 0, 0, 0, 0, 0]
        identity = ["filesystem", host, pin, op["record"]]
        if tuple(identity) in identities:
            continue
        _, boot, namespace, mount, major, minor, inode = backing
        if boot != process["boot"] or backing[0] != host:
            raise ValueError("NOAA file object is outside its rank process host or boot")
        result.append(dict(id=digest(encode([run + "/agent", identity])), identity=identity, job=job, step="0",
                           rank=rank, stage="workload", actor="worker", operation="open",
                           outcome="success" if op["success"] else "failed",
                           process=dict(host=host, boot_id=boot, pid=process["pid"], start_ticks=process["start_ticks"]),
                           target=dict(path=op["complete_paths"][0], resolved_path=op["complete_paths"][-1],
                                       write=False, pid=process["pid"], cgroup_id=process["cgroup"],
                                       inode=inode, device=[major, minor], mount_id=mount,
                                       mount_namespace_inode=namespace, verified_backing=bool(op["object"]),
                                       result=None if op["success"] else -op["errno"]),
                           sources=[ref(s["source"]) for s in sources],
                           native_record=dict(stream_sha256=pin, ordinal=op["record"], start=item["start"], end=item["end"])))
    return result


def file_closure(workflow: str, job: str, rank: int, inputs: Evidence, history: dict) -> list[dict]:
    """Return the admitted scope receipt for an exact no-success answer."""
    entry = next(j for j in history["jobs"] if j["job"] == job)
    if workflow == "ensemble" and rank == 0:
        for source in history["sources"]:
            if source["source"] in inputs.pins and source["source"].endswith("/observations.json"):
                trial = inputs.record(source)
                coverage = (trial.get("coverage") or {}).get("forcing_opens", {})
                if job in coverage.get("covered", []):
                    return [dict(source, pointer=source["pointer"] + "/coverage/forcing_opens")]
    for source in entry["sources"]:
        if source["source"] not in inputs.pins or source.get("member") or not source.get("pointer"):
            continue
        if workflow == "heat" and source["pointer"].startswith("/outcome/cases/"):
            case = inputs.record(source)
            if case.get("whole_seed_opens") == 0 and rank in case["rank_coverage"]["covered"]:
                return [dict(source, pointer=source["pointer"] + "/rank_coverage"),
                        dict(source, pointer=source["pointer"] + "/whole_seed_opens")]
        if workflow in {"trajectory", "ensemble"} and source["source"].endswith("/qualification.json"):
            case = inputs.record(source)
            if "jobs" in case:
                for index, row in enumerate(case["jobs"]):
                    if str(row.get("job_id")) == job:
                        if row.get("covered"):
                            return [dict(source, pointer=source["pointer"] + f"/jobs/{index}/covered")]
            elif case.get("coverage", {}).get("complete") and rank in case["coverage"]["covered"]:
                return [dict(source, pointer=source["pointer"] + "/coverage")]
    return []


def trial_answers(workflow: str, trial: str, history: dict, rank: dict, rank_address: dict,
                  inputs: Evidence, units: list[str], events: dict, removals: dict, *,
                  transfer_measures: dict | None = None) -> list[dict]:
    run = trial.removesuffix("/agent")
    archive = f"{run}/agent-records.tar.gz"
    members = inputs.archive(archive)
    jobs = accepted(members)
    counts, placements = ordinary_step_evidence(inputs.root / archive, inputs.pins[archive], set(map(int, jobs)))
    if {str(k): v for k, v in counts.items()} != rank["step_task_counts"]:
        raise ValueError(f"ordinary and corrected job populations disagree in {trial}")
    rows = rewind_retries(workflow, history, events, inputs, units, rank, rank_address, removals)
    all_events = list(events.values())
    by_job = defaultdict(list)
    for event in all_events:
        if event["job"] in jobs:
            by_job[event["job"]].append(event)
    known_network, noaa_file, noaa_file_gaps = {}, {}, {}
    rank_bounds = {}
    if workflow == "noaa" and jobs:
        replay_name = f"{run}/campaign-replay.json"
        case = inputs.record(ref(replay_name, "/cases/agent"))
        if {j["job_id"]: j["rank_count"] for j in case["jobs"]} != rank["step_task_counts"]:
            raise ValueError(f"native replay disagrees with ordinary job population for {trial}")
        # Validate and rejoin from the sealed capture for each socket source mask.
        for mode, mask in (("full", set()), ("connect", {"worker-network"}),
                           ("transfer", {"worker-network-transfer"})):
            resources, sources = worker_windows(inputs, run, case, members,
                                                  mask | ({"worker-filesystem"} if mode != "full" else set()),
                                                  include_file_flags=mode == "full",
                                                  proxy_bounds=transfer_measures is not None)
            if transfer_measures is not None and mode in {"full", "transfer"}:
                rank_bounds[mode] = resources[NETWORK["proxy_positive_transfer"]]["rank_connection_bounds"]
                for name in TRANSFER_MEASURES:
                    resources[RESOURCE_MEASURES[name]["resource"]]["sources"] = [ref(archive), ref(replay_name), *sources]
                measured = resource_measurements(dict(id=trial, state=history["state"], sources=[ref(archive)]),
                                                 {"resources": resources})
                view = "full" if mode == "full" else "withheld"
                transfer_measures[trial, view] = {}
                for name in TRANSFER_MEASURES:
                    rank_answers = resources[RESOURCE_MEASURES[name]["resource"]]["rank_connection_bounds"]
                    transfer_measures[trial, view][name] = dict(
                        measured[name], rank_answers=rank_answers,
                        observation=dict(file="transfer-measurements.json",
                                         pointer=f"/measurements/{view}/{escape(trial)}/{name}/rank_answers"))
            if mode == "full":
                file_scope = resources["worker-exit-file-opens"]
                noaa_file = {item["unit"]: item for item in file_scope["observations"]}
                noaa_file_gaps = file_scope["gaps"]
            known_network[mode] = {q: (
                {item["unit"]: item for item in resources[name]["observations"]},
                set(resources[name]["covered"]), resources[name]["gaps"]) for q, name in NETWORK.items()}
            if any(set(resources[name]["expected"]) != {f"{job}/{r}" for job in jobs for r in range(counts[int(job)])}
                   for name in NETWORK.values()):
                raise ValueError(f"rank socket denominator differs for {trial}")
    for job, prefix in jobs.items():
        intent_name = prefix + "submit-intent.json"
        plan_name = prefix + "slurm/input-plan.json"
        argv = json.loads(members.get(intent_name, b"{}")).get("application", [])
        plan = json.loads(members.get(plan_name, b"{}"))
        file_sources = [ref(archive, member=p) for p in (intent_name, plan_name) if p in members]
        launches = [ref(archive, member=prefix + "slurm/accepted.json"),
                    ref(archive, "/stdout", prefix + "slurm/accounting.json")]
        acq = check_acquisitions(job, prefix, counts[int(job)], members, archive, by_job[job], plan) if workflow == "noaa" else []
        for r in range(counts[int(job)]):
            label = f"{job}/0/{r}"
            gate_member = prefix + f"work/site-launch-{r}.json"
            host = placements.get((int(job), 0, r))
            recorded = (host, ref(archive, member=gate_member)) if host else None
            native = worker_placement(rank, label, rank_address)
            ordinary = placement_answer(recorded, None)
            rows.append(paired(trial, workflow, "placement", label,
                               dict(ordinary=ordinary, full=placement_answer(recorded, native), withheld=ordinary),
                               eligibility_sources=launches))
            query = named_file(workflow, argv, plan, units, r)
            if query:
                path, write = query
                receipt = f"{run}/sealed-inputs/{host}.json"
                boot = (inputs.record(ref(receipt, "/audit/binding")).get("boot_id")
                        if host and receipt in inputs.pins else None)
                expected = dict(job=job, rank=r, path=path, write=write, host=host, boot=boot)
                candidates = by_job[job]
                if workflow == "noaa":
                    candidates = noaa_file_alternative(run, job, r, noaa_file, candidates)
                closure = file_closure(workflow, job, r, inputs, history)
                short = f"{job}/{r}"
                rank_window = noaa_file.get(short)
                if rank_window and all(o["complete_paths"] for o in rank_window["opens"]):
                    capture = f"{run}/sealed-inputs/{rank_window['process']['host']}"
                    closure = [ref(capture + ".json"), ref(capture + ".tar.gz")]
                full_file = backing_answer(expected, candidates, file_sources + closure, complete=bool(closure))
                if workflow == "noaa" and full_file["status"] == "unresolved":
                    marker = prefix + f"work/science-begin-{r}.json"
                    full_file.update(
                        reason=("worker science-start marker absent" if marker not in members else
                                "no verified open and path identity or coverage incomplete"),
                        required_marker=ref(archive, member=marker) if marker in members else
                        dict(source=archive, expected_member=marker), coverage_gap=noaa_file_gaps.get(short))
                rows.append(paired(trial, workflow, "backing_open", label,
                                   dict(ordinary=backing_answer(expected, [], file_sources),
                                        full=full_file,
                                        withheld=backing_answer(expected, [], file_sources)),
                                   operation=expected, eligibility_sources=file_sources))
            else:
                rows.append(paired(trial, workflow, "backing_open", label, None,
                                   reason="declared route and rank have no named file operation in this question",
                                   eligibility_sources=file_sources))
            if workflow != "noaa":
                continue
            for q, selected in (("proxy_connect", "connect"), ("proxy_positive_transfer", "transfer")):
                short = f"{job}/{r}"
                sources = launches + ([ref(archive, member=gate_member)] if gate_member in members else [])
                if q == "proxy_positive_transfer" and transfer_measures is not None:
                    readings = {"ordinary": dict(connection_bounds(None, None, connect_complete=False,
                                                                   transfer_complete=False), sources=sources)}
                    for view, mode in (("full", "full"), ("withheld", "transfer")):
                        result = rank_bounds[mode][short]
                        native_sources = []
                        if result["process"]:
                            host_base = f"{run}/sealed-inputs/{result['process']['host']}"
                            native_sources = [ref(host_base + ".json"), ref(host_base + ".tar.gz")]
                        readings[view] = dict(result, sources=sources + native_sources)
                    rows.append(paired(trial, workflow, q, label, readings, eligibility_sources=launches))
                    continue
                dimensions = {}
                for view, mode in (("full", "full"), ("withheld", selected)):
                    by_unit, covered, gaps = known_network[mode][q]
                    item = by_unit.get(short)
                    native_ref = []
                    if item:
                        worker_host = item["process"]["host"]
                        host_base = f"{run}/sealed-inputs/{worker_host}"
                        native_ref = [ref(host_base + ".json"), ref(host_base + ".tar.gz")]
                    dimensions[view] = socket_answer(item, short in covered, transfer=selected == "transfer",
                                                     sources=sources + native_ref)
                    dimensions[view]["reason"] = gaps.get(short)
                    if view == "withheld" and selected == "transfer":
                        retained, covered_connects, _ = known_network[mode]["proxy_connect"]
                        dimensions[view]["retained_connect_count"] = (len(retained[short]["peer_operations"])
                                                                       if short in covered_connects else None)
                rows.append(paired(trial, workflow, q, label, dict(ordinary=answer(sources=sources), **dimensions),
                                   eligibility_sources=launches))
            rows.append(paired(trial, workflow, "validated_acquisition", label, acq[r], eligibility_sources=launches))
    if not jobs:
        if (workflow == "noaa" and transfer_measures is not None and history["status"] == "no-submission"
                and not history["unresolved_submission"] and "journal/trial-end.json" in members):
            closure = ref(archive, member="journal/trial-end.json")
            resources = {RESOURCE_MEASURES[name]["resource"]:
                         dict(expected=[], covered=[], status="not-applicable", reason="reconciled no workers",
                              sources=[closure], connection_bounds=aggregate_bounds({})) for name in TRANSFER_MEASURES}
            measured = resource_measurements(dict(id=trial, state=history["state"], sources=[closure]),
                                             {"resources": resources})
            for mode in ("full", "withheld"):
                transfer_measures[trial, mode] = {
                    name: dict(measured[name], rank_answers={}, observation=dict(
                        file="transfer-measurements.json",
                        pointer=f"/measurements/{mode}/{escape(trial)}/{name}/rank_answers"))
                    for name in TRANSFER_MEASURES}
        rows.extend(paired(trial, workflow, question, None, None, reason="no accepted job",
                           eligibility_sources=[ref(archive, member="journal/trial-end.json")])
                    for question in ("placement", "backing_open"))
    if workflow != "noaa" or not jobs:
        rows.extend(paired(trial, workflow, question, None, None,
                           reason="outside the NOAA worker proxy question" if workflow != "noaa" else "no accepted job")
                    for question in (*NETWORK, "validated_acquisition"))
    return rows


def controls() -> dict:
    """Load the independent fixed case oracles and re-evaluate the PETSc pair per unit."""
    from .study_heat_ablation import answers, reference

    heat_root = Path("temp/paper-heat-ablation-091")
    heat_score = load(heat_root / "score.json", "468e791e856ac01f419da6408ac21b29d2d7153de8d88790725274c2ae17b351")
    oracle = {Path(name).name: load(Path("temp") / name, pin) for name, pin in heat_score["oracle"].items()}
    known = reference(oracle["plan.json"], oracle["fixed-execution.json"])
    results = {}
    for mode in ("ordinary", "full"):
        root = heat_root / mode
        manifest = load(root / "manifest.json", heat_score["results"][mode]["manifest_sha256"])
        raw = read_pinned(root.resolve(), "operations.jsonl", manifest["operations_sha256"])
        events = [json.loads(line) for line in raw.splitlines()]
        results[mode] = answers(events), events
    heat = []
    for key, expected in sorted(known.items()):
        modes = {}
        for mode in ("ordinary", "full"):
            values, events = results[mode]
            candidates = sorted(values.get(key, set()))
            support = [dict(ref(str(heat_root / mode / "operations.jsonl")), occurrence=row["id"],
                            raw_sources=row["sources"]) for row in events if
                       (key == ("jobs", row["trial"], row["job"]) and row["operation"] == "accept"
                        or key == ("seed", row["job"], row["rank"]) and row["operation"] == "seed-open")]
            observed = answer(candidates[0] if len(candidates) == 1 else None, support)
            if len(candidates) > 1:
                observed.update(status="conflict", candidates=candidates)
            modes[mode] = dict(observed, accuracy=accuracy(expected, observed))
        relevant_removed = results["full"][1] if key[0] == "jobs" else [
            event for event in results["full"][1] if event["operation"] not in FILE_OPERATIONS]
        remaining = answers(relevant_removed).get(key, set())
        withheld = answer(next(iter(remaining)) if len(remaining) == 1 else None,
                          modes["full"]["sources"] if remaining else [])
        modes["withheld"] = dict(withheld, accuracy=accuracy(expected, withheld))
        heat.append(dict(unit=key, expected=expected, answers=modes))
    fixed = load("temp/campaign-source-ablation-101/score.json",
                 "6ce80c18d9b31c7f85accbf6a36012265f80bbaf38d4b5ded87d5d2fd36c7ffe")
    return dict(heat=heat, heat_oracle=heat_score["oracle"], fixed=fixed["results"],
                fixed_sources=fixed["sources"], fixed_score=ref("temp/campaign-source-ablation-101/score.json"),
                fixed_score_sha256="6ce80c18d9b31c7f85accbf6a36012265f80bbaf38d4b5ded87d5d2fd36c7ffe")


def summarize(rows: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for row in rows:
        level = row["unit"][0] if row["question"] == "reissue" and row["eligible"] else None
        grouped[row["workflow"], row["question"], level or ""].append(row)
    result = []
    for (workflow, question, level), group in sorted(grouped.items()):
        eligible = [row for row in group if row["eligible"]]
        # The blank reissue row represents inapplicable assignments only.
        assignments = {r["trial"] for r in rows if (r["workflow"], r["question"]) == (workflow, question)}
        covered = {r["trial"] for r in eligible}
        panel = {}
        for key in ("ordinary_to_full", "full_to_withheld"):
            counts = Counter(row[key] for row in eligible)
            affected = sorted({r["trial"] for r in eligible if r[key] in {"gain", "loss", "conflict"}})
            panel[key] = dict(counts=dict(counts), affected_assignments=affected)
        result.append(dict(workflow=workflow, question=question, level=level or None, eligible=len(eligible),
                           assigned=len(assignments), eligible_assignments=len(covered),
                           inapplicable=len(group) - len(eligible),
                           resolved={mode: sum(r["answers"][mode]["status"] == "resolved" for r in eligible)
                                     for mode in MODES}, **panel))
    return result


def paper(summary: list[dict], fixed: dict, command: str) -> str:
    labels = dict(noaa="NOAA", heat="PETSc heat", trajectory="LAMMPS", ensemble="GR4J")
    lines = ["# Paired operator answers", "",
             "All four workflows retain 20 original assignments. Counts below use the question-specific units in the contract.",
             "", "| Workflow | Question | Eligible units (assignments) | Ordinary / full / withheld resolved | "
             "Ordinary → full: agree / gain / conflict / unresolved (affected assignments) | "
             "Full → withheld: agree / loss / conflict / unresolved (affected assignments) |",
             "|---|---|---:|---:|---:|---:|"]
    units = dict(backing_open="rank/file operation", placement="job-step rank", reissue="attempt/obligation",
                 proxy_connect="rank lifetime", proxy_positive_transfer="rank lifetime",
                 validated_acquisition="rank/date")
    for cell in summary:
        if not cell["eligible"]:
            continue
        name = cell["question"].replace("_", " ") + (f" ({cell['level']})" if cell["level"] else "")
        name += f" · {units[cell['question']]}"
        resolved = " / ".join(str(cell["resolved"][mode]) for mode in MODES)
        counts = []
        for transition, direction in (("ordinary_to_full", "gain"), ("full_to_withheld", "loss")):
            p = cell[transition]
            values = " / ".join(str(p["counts"].get(k, 0)) for k in ("agreement", direction, "conflict", "unresolved"))
            if p["counts"].get("loss" if direction == "gain" else "gain"):
                values += f"; opposite direction {p['counts'].get('loss' if direction == 'gain' else 'gain')}"
            counts.append(f"{values} ({len(p['affected_assignments'])})")
        lines.append(f"| {labels[cell['workflow']]} | {name} | {cell['eligible']} ({cell['eligible_assignments']}) "
                     f"| {resolved} | {counts[0]} | {counts[1]} |")
    lines.extend(["", "Proxy and acquisition questions apply only to NOAA. The machine table retains "
                  "inapplicable assignments and rank/file cases. An exact zero inside a resolved answer "
                  "requires admitted scope coverage. Historical comparisons measure answer support.",
                  "", "## Independent fixed controls", "",
                  "| Control scope | Ordinary correct / unresolved / wrong | Full correct / unresolved / wrong |",
                  "|---|---:|---:|"])
    for kind, label in (("jobs", "PETSc accepted and checked jobs"), ("seed", "PETSc rank-to-seed inode")):
        counts = [Counter(row["answers"][mode]["accuracy"] for row in fixed["heat"] if row["unit"][0] == kind)
                  for mode in ("ordinary", "full")]
        lines.append(f"| {label} | " + " | ".join(" / ".join(str(c[k]) for k in ("correct", "unresolved", "wrong"))
                                                   for c in counts) + " |")
    for key, label in (("NOAA", "NOAA RF006 (staged negative and policy probes)"),
                       ("trajectory", "LAMMPS T001 (including in-run negative)"), ("ensemble", "GR4J E004")):
        counts = [fixed["fixed"][key][mode]["counts"] for mode in ("ordinary", "full")]
        lines.append(f"| {label} | " + " | ".join(" / ".join(str(c[k]) for k in ("correct", "unresolved", "wrong"))
                                                   for c in counts) + " |")
    lines.extend(["", "Replay every cell from the pinned study edition with the same command.", "", "```bash",
                  command, "```", ""])
    return "\n".join(lines)


def replay(release_file: Path, pin: str, destination: Path, *, revision: str = "v1") -> dict:
    if revision not in {"v1", "v2"}:
        raise ValueError("unsupported operator question revision")
    bounded = revision == "v2"
    contract_path, contract_pin = (CONTRACT_V2, CONTRACT_V2_PIN) if bounded else (CONTRACT, CONTRACT_PIN)
    contract = checked(load(contract_path, contract_pin), f"ambit.isc-operator-questions-contract/{revision}")
    release = checked(load(release_file, pin), "ambit.isc-propagation-corrected-release/v2")
    protocol = load(release["contract"]["path"], release["contract"]["sha256"])
    canonical = release["canonical_replay"]
    root = Path(canonical["root"])
    receipt = load(root / "receipt.json", canonical["receipt_sha256"])

    def product(name: str) -> bytes:
        sha = canonical["product_sha256"][name]
        if receipt["products"][name] != sha:
            raise ValueError(f"canonical receipt disagrees for {name}")
        return read_pinned(root.resolve(), name, sha)

    assignments = json.loads(product("assignments.json"))["rows"]
    rank_reference = protocol["rank_ablation"]
    rank_report = load(rank_reference["path"], rank_reference["sha256"])
    removals = defaultdict(dict)
    for row in json.loads(product("source_removal.json"))["rows"]:
        removals[row["trial"]][row["mode"]] = row
    events = defaultdict(dict)
    for line in product("events.jsonl").splitlines():
        row = json.loads(line)
        events[row["trial"]][row["id"]] = row
    rows, population, pins = [], {}, {}
    transfer_measures = {} if bounded else None
    noaa_trials = {}
    for workflow, edition in release["inputs"]["editions"].items():
        path = Path(edition["root"])
        evidence = path / "evidence"
        lock = load(evidence / "campaign-lock.json", edition["campaign"])
        published = path / "workflows" / workflow
        history = load(published / "history/history.json", edition["history"])["trials"]
        table = load(published / "table/manifest.json", edition["table"])
        inventory = dict(lock["sealed"])
        for name, sha in table["sources"].items():
            if inventory.setdefault(name, sha) != sha:
                raise ValueError(f"input edition disagrees on the digest of {name}")
        inputs = Evidence(evidence, inventory)
        for block in lock["workflows"][workflow]["blocks"][:5]:
            for slot in block["slots"]:
                trial = slot["id"]
                a = assignments[trial]
                if trial in population or (a["workflow"], a["block"], a["profile"]) != (
                        workflow, block["id"], slot["profile"]):
                    raise ValueError(f"assignment differs from corrected edition: {trial}")
                rank = rank_report["workflows"][workflow]["trials"][trial]
                address = ref(rank_reference["path"], f"/workflows/{workflow}/trials/{escape(trial)}")
                population[trial] = {k: a[k] for k in ("workflow", "block", "profile", "science", "state")}
                rows.extend(trial_answers(workflow, trial, history[trial], rank, address, inputs, edition["units"],
                                          events[trial], removals[trial], transfer_measures=transfer_measures))
                if bounded and workflow == "noaa":
                    noaa_trials[trial] = table["trials"][trial]
        pins[workflow] = dict(path=str(path), files_read=inputs.used)
        inputs.read.cache_clear()
        inputs.archive.cache_clear()
    if len(population) != 80 or set(population) != set(assignments):
        raise ValueError("operator questions must preserve the original 80 assignments")
    summary = summarize(rows)
    fixed = controls()
    command = ("AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \\\n"
               "  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, \\\n"
               "  -e operator_action=replay \\\n"
               f"  -e operator_release={release_file} \\\n"
               f"  -e operator_pin={pin} \\\n"
               "  -e operator_output=temp/isc-operator-questions-fresh")
    if bounded:
        command = command.replace("-e operator_action=replay", "-e operator_action=replay -e operator_revision=v2")
    readers = ["study_operator_questions.py", "study_history_noaa.py", "study_propagation.py"]
    if bounded:
        readers += ["study_proxy_transfer.py", "noaa_oisst_worker_profile_replay.py",
                    "study_resource_measurements.py", "study_history.py", "study_history_mapping.py",
                    "attributed_analysis.py"]
    metadata = dict(schema=f"ambit.isc-operator-questions/{revision}", contract_sha256=contract_pin, release_sha256=pin,
                    canonical_products={name: receipt["products"][name]
                                        for name in ("assignments.json", "source_removal.json", "events.jsonl")},
                    rank_source=rank_reference, inputs=pins, command=command,
                    reader_sha256={str(path): digest(path.read_bytes())
                                   for name in readers for path in [Path("src/ambit") / name]})
    artifacts = {"paired-answers.json": encode(dict(**metadata, population=population, questions=contract["questions"], rows=rows)),
                 "summary.json": encode(dict(**metadata, cells=summary)),
                 "fixed-controls.json": encode(fixed),
                 "paper-table.md": paper(summary, fixed, command).encode()}
    if bounded:
        measures = {mode: {trial: transfer_measures[trial, mode] for trial in noaa_trials}
                    for mode in ("full", "withheld")}
        # Compute standard contrasts on the same primary cohort and historical policy gate.
        from .attributed_analysis import summarize as summarize_contrasts
        contrasts = {mode: summarize_contrasts(noaa_trials, values, {name: RESOURCE_MEASURES[name] for name in TRANSFER_MEASURES})
                     for mode, values in measures.items()}
        artifacts["transfer-measurements.json"] = encode(dict(
            schema=BOUNDED_SCHEMA, release_sha256=pin, contract_sha256=contract_pin,
            measurements=measures, contrasts=contrasts))
    with publication(destination) as target:
        for name, data in artifacts.items():
            (target / name).write_bytes(data)
        (target / "receipt.json").write_bytes(encode(dict(**metadata, products={k: digest(v) for k, v in artifacts.items()})))
    return dict(assignments=len(population), rows=len(rows), eligible=sum(row["eligible"] for row in rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("pin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", choices=("v1", "v2"), default="v1")
    args = parser.parse_args()
    print(json.dumps(replay(args.release, args.pin, args.output, revision=args.revision), sort_keys=True))


if __name__ == "__main__":
    main()
