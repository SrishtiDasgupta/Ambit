"""Trace a named scientific obligation through witnessed retry and closure."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from .attributed_operations import checked, digest, encode, publication, ref
from .study_history import actor_identity
from .study_population import read_pinned
from .study_propagation import branch_factors, escape

CONTRACT = Path("docs/ambit/isc_obligation_propagation_v1.json")
RELEASE = Path("temp/isc-propagation-corrected-release/manifest.json")
RELEASE_PIN = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
POLICY = Path("temp/isc-policy-evidence-transfer-bounds-v2")
POLICY_PIN = "e86d62f9f2a7a70f9aee6caabd49d6a841be96ff1d22f1bc0f42c57bffe22031"
OPERATOR = Path("temp/isc-operator-questions-3b-verified")
OPERATOR_PIN = "2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294"
WORKFLOWS = ("noaa", "heat", "trajectory", "ensemble")
PAIRS = ("A-D", "B-C", "A-B", "D-C")
PREREQUISITES = {"preparation-supplies", "produces-trajectory-used-by"}


def load(path: Path | str, pin: str) -> dict:
    path = Path(path)
    return json.loads(read_pinned(path.parent.resolve(), path.name, pin))


def distinct(rows: list) -> list:
    return [json.loads(raw) for raw in sorted({encode(row) for row in rows})]


def scope_union(branches: dict[str, list[str]], events: dict) -> dict:
    owners = defaultdict(set)
    for branch, identifiers in branches.items():
        for event in identifiers:
            if event not in events:
                raise ValueError(f"branch names an unknown occurrence: {event}")
            owners[event].add(branch)
    groups = defaultdict(list)
    for identifier in sorted(owners):
        row = events[identifier]
        groups[tuple(row[k] for k in ("stage", "actor", "operation", "outcome", "unit"))].append(identifier)
    return dict(event_ids=sorted(owners), shared_event_ids=sorted(e for e, branches in owners.items() if len(branches) > 1),
                owners={e: sorted(b) for e, b in owners.items()},
                stage_resource=[dict(stage=key[0], actor=key[1], operation=key[2], outcome=key[3], unit=key[4],
                                     events=ids, event_count=len(ids), witnessed_amount=sum(events[e]["value"] for e in ids)
                                     if key[4] in {"occurrence", "bytes", "iterations"} else None)
                                for key, ids in sorted(groups.items())])


def native_step(event: dict) -> str | None:
    step, job = event.get("step"), event.get("job")
    return str(step).removeprefix(f"{job}.") if step is not None else None


def event_breadth(identifiers: list[str], events: dict) -> dict:
    rows = [events[key] for key in identifiers]
    processes, hosts, ranks = [], set(), set()
    objects, peers = {}, {}
    incomplete_objects = []
    for row in rows:
        native, uncertainty = actor_identity(row)
        if native and uncertainty is None:
            processes.append(native)
        identity = row.get("identity") or []
        identity_host = identity[1] if len(identity) == 4 and identity[0] in {"open", "connect", "transfer", "filesystem"} else None
        process = row.get("process") or {}
        host = process.get("host") or row.get("host") or identity_host
        if host:
            hosts.add(host)
        if row.get("job") and row.get("rank") is not None and native_step(row) is not None:
            ranks.add((row["job"], native_step(row), row["rank"]))
        target = row.get("target")
        if not isinstance(target, dict):
            continue
        if target.get("inode") and (target.get("verified_backing") or target.get("matches_worker_view")):
            coordinates = dict(host=host, boot=process.get("boot_id"), namespace=target.get("mount_namespace_inode"),
                               mount=target.get("mount_id"), device=target.get("device"), inode=target["inode"])
            complete = all(value is not None for value in coordinates.values())
            key = encode(coordinates) if complete else encode([coordinates, row["id"]])
            item = objects.setdefault(key, dict(coordinates, identity_complete=complete, witnesses=[], paths=[]))
            item["witnesses"].append(row["id"])
            if path := target.get("resolved_path") or target.get("path"):
                if path not in item["paths"]:
                    item["paths"].append(path)
            if not complete:
                incomplete_objects.append(row["id"])
        if row["operation"] in {"connect", "proxy-connect", "archive-connect"}:
            # Socket-local metadata remains available in the event ledger.
            endpoint = {k: target[k] for k in ("peer", "address", "port", "peer_port", "endpoint", "family")
                        if k in target} or target
            key = encode(endpoint)
            peers.setdefault(key, dict(target=endpoint, witnesses=[]))["witnesses"].append(row["id"])
    return dict(hosts=sorted(hosts), job_step_ranks=sorted(ranks), process_lifetimes=distinct(processes),
                objects=[objects[k] for k in sorted(objects)], incomplete_object_scope=sorted(incomplete_objects),
                observed_endpoints=[peers[k] for k in sorted(peers)], jobs=sorted({r["job"] for r in rows if r.get("job")}))


def event_scope(workflow: str, unit: str, row: dict, served: dict) -> str:
    item = row.get("item")
    if workflow == "ensemble":
        if row["operation"] == "member":
            return "unit" if item == unit else "other"
        if row["operation"] in {"open", "forcing-archive-input", "forcing-archive-body", "forcing-proxy-connect",
                                "forcing-proxy-receive", "forcing-proxy-receive-bytes"} and row["stage"] == "workload":
            members = served.get(row["id"], set())
            return ("unit" if unit in members else "other") if members else "unresolved"
    if workflow == "noaa" and isinstance(item, str) and item.startswith("2023-05-"):
        return "unit" if item == unit else "other"
    return "job-wide" if workflow in {"ensemble", "noaa"} else "unit"


def follow(visit: dict, unit: str, assignment: dict, attempts: dict, retries: list,
           links: list, events: dict, sequences: dict | None = None) -> dict:
    """Follow ordered, admitted retry and execution edges for exactly one unit."""
    sequences = sequences or {}
    start = f"job:{visit['trigger_job']}" if visit["trigger_job"] else f"submission:{visit['trigger']}"
    if not visit.get("feedback_request") or unit not in visit["outstanding"] or start not in attempts or unit not in attempts[start]["units"]:
        raise ValueError("visit does not establish this obligation before the response")
    by_call, by_job, prerequisites, served = defaultdict(list), defaultdict(set), defaultdict(list), defaultdict(set)
    for edge in links:
        kind, origin, target = edge["kind"], edge["origin"], edge["consumer"]
        if kind == "call-accepted":
            by_call[origin].append(edge)
        elif kind == "job-operation":
            by_job[origin].add(target)
        elif kind in PREREQUISITES:
            prerequisites[target].append(edge)
        elif kind == "forcing-serves-member":
            served[origin].add(target.split("/", 1)[1])

    binding = assignment["units"][unit]
    verified = set(binding["verified_attempt_ids"])
    current = start
    path, retry_ids, execution_edges, proofs = [], [], [], []
    ambiguous = []
    while True:
        if current in verified and current != start:
            state, reason = "verified", "first independently verified attempt for this obligation"
            proofs.extend(binding["sources"])
            break
        present = attempts[current]
        sequence = present["sequence"]
        acceptances = [edge for edge in by_call[present["call"]] if edge["consumer"] in attempts
                       and unit in attempts[edge["consumer"]]["units"]] if present["level"] == "submission" else []
        if len(acceptances) == 1:
            edge = acceptances[0]
            current = edge["consumer"]
            execution_edges.append(edge)
            path.append(current)
            continue
        if len(acceptances) > 1 or (present["level"] == "submission" and by_call[present["call"]]):
            state, reason = "unresolved", "accepted call lacks a unique job binding to the obligation"
            ambiguous = [edge["consumer"] for edge in by_call[present["call"]]]
            break
        outgoing = [r for r in retries if r["unit"] == unit and r["level"] == present["level"]
                    and (r.get("prior") == current or current in r.get("candidates", []))]
        confirmed = [r for r in outgoing if r["state"] == "confirmed" and r["prior"] == current
                     and r["sources"] and r["next"] in attempts and attempts[r["next"]]["sequence"] is not None
                     and sequence is not None and attempts[r["next"]]["sequence"] > sequence]
        if len(confirmed) == 1 and len(outgoing) == 1:
            edge = confirmed[0]
            current = edge["next"]
            retry_ids.append(current)
            execution_edges.append(dict(edge, kind="retry"))
            path.append(current)
            continue
        possible = [a["id"] for a in attempts.values() if a["level"] == present["level"]
                    and unit in a["units"] and a["id"] != current and a["id"] not in path and a["id"] != start
                    and (a["sequence"] is None or sequence is None or a["sequence"] > sequence)]
        if outgoing or possible:
            state, reason = "unresolved", "same-obligation retry or its issuer-visible predecessor is unjoined"
            ambiguous = sorted(set(possible) | {r["next"] for r in outgoing})
        elif assignment["transcript"]["closed"] and not assignment["submissions"]["unresolved"]:
            state, reason = "closed", "reconciled trial ended before a linked verified completion"
        else:
            state, reason = "unresolved", "trial boundary or scheduler reconciliation is incomplete"
        break
    jobs = [attempts[key]["job"] for key in path if attempts[key]["level"] == "job"]
    direct, job_wide, unknown = set(), set(), set()
    for key in path:
        for identifier in by_job[key]:
            scope = event_scope(assignment["workflow"], unit, events[identifier], served)
            if scope in {"unit", "job-wide"}:
                direct.add(identifier)
            if scope == "job-wide":
                job_wide.add(identifier)
            if scope == "unresolved":
                unknown.add(identifier)
    response_calls = {attempts[key]["call"] for key in path}
    call_events = {e for e, row in events.items() if row.get("call") in response_calls and not row.get("job")
                   and row["stage"] in {"proposal", "backend", "guard", "dispatch", "scheduler"}}
    dependency_edges, prior_inputs, prerequisite_jobs, prerequisite_events = [], set(), set(), set()
    for identifier in sorted(direct):
        for edge in prerequisites[identifier]:
            origin = edge["origin"]
            item, consumer = events[origin], events[identifier]
            owner = attempts.get("job:" + str(item.get("job")), {})
            source_seq = owner.get("sequence") if owner else sequences.get(item.get("call"))
            consumer_seq = attempts.get("job:" + str(consumer.get("job")), {}).get("sequence")
            if source_seq is None or consumer_seq is None or source_seq >= consumer_seq:
                unknown.add(origin)
                continue
            dependency_edges.append(edge)
            if source_seq <= visit["trigger_sequence"]:
                prior_inputs.add(origin)
            else:
                prerequisite_events.add(origin)
                if owner and owner["job"] not in jobs:
                    prerequisite_jobs.add(owner["job"])
                    prerequisite_events.update(by_job[owner["id"]])
    all_events = direct | prerequisite_events | call_events
    counts = scope_union({"direct": sorted(direct), "prerequisite": sorted(prerequisite_events),
                          "response-call": sorted(call_events)}, events)
    return dict(id=digest(encode([visit["id"], unit])), visit=visit["id"], unit=unit, start=start,
                retry_attempts=retry_ids, attempts=path, jobs=jobs, prerequisite_jobs=sorted(prerequisite_jobs),
                trigger=dict(sequence=visit["trigger_sequence"], call=visit["trigger"], job=visit["trigger_job"],
                             result=visit.get("trigger_result"), feedback=visit["feedback_request"]),
                next_accept=visit["next_accept"], stop=dict(state=state, reason=reason, attempt=current,
                    candidate_attempts=ambiguous, sources=distinct(proofs + attempts[current]["sources"])),
                execution_edges=execution_edges, dependency_edges=dependency_edges,
                forcing_member_links=[edge for edge in links if edge["kind"] == "forcing-serves-member"
                                      and edge["origin"] in direct],
                routes=[dict(attempt=key, job=attempts[key].get("job"), selection=attempts[key].get("selection"),
                             observed_roles=attempts[key].get("resource_memberships", {}).get(unit, []),
                             sources=attempts[key]["sources"]) for key in path],
                work=dict(event_ids=sorted(all_events), direct=sorted(direct), response_call=sorted(call_events),
                          intervening_prerequisite=sorted(prerequisite_events), prior_inputs=sorted(prior_inputs),
                          job_wide=sorted(job_wide), unresolved_ownership=sorted(unknown - all_events),
                          stage_resource=counts["stage_resource"],
                          prior_input_resources=scope_union({"prior": sorted(prior_inputs)}, events)["stage_resource"],
                          breadth=event_breadth(sorted(all_events), events),
                          worker_exact_zero=not jobs and not prerequisite_jobs and assignment["submissions"]["closed_zero"],
                          exact_total=None))


def witnessed_ensemble_stage(history: dict, events: dict, links: list) -> list:
    """Bind the unique checked staged copy to a mount-verified forcing open."""
    jobs = {j["job"]: j for j in history["jobs"]}
    copies = [r for r in events.values() if r["operation"] == "copy" and r["actor"] == "login"
              and r["outcome"] == "success"]
    discovered = []
    for edge in links:
        if edge["kind"] != "forcing-serves-member":
            continue
        event = events[edge["origin"]]
        job = jobs[event["job"]]
        target, backing = event["target"], job.get("forcing") or {}
        if (event["operation"] != "open" or not target.get("verified_backing")
                or not str(job.get("forcing_operand")).startswith("/job-inputs/")
                or target.get("inode") != backing.get("inode") or not backing.get("sha256")):
            continue
        matching = [r for r in copies if all(r["target"].get(a) == backing.get(b)
                    for a, b in (("inode", "inode"), ("path", "path"), ("dev", "device"), ("sha256", "sha256")))]
        if len(matching) == 1:
            origin = matching[0]
            discovered.append(dict(kind="preparation-supplies", origin=origin["id"], consumer=event["id"],
                                   sources=distinct(edge["sources"] + origin["sources"])))
    return distinct(discovered)


def stream_products(root: Path, receipt_pin: str) -> tuple[dict, dict]:
    manifest = load(root / "receipt.json", receipt_pin)
    return manifest, {name: ref(str(root / name)) | {"sha256": pin}
                      for name, pin in manifest["products"].items()}


def rows_from(address: dict):
    return load(address["source"], address["sha256"])["rows"]


def exact_signed(row: dict) -> int | float | None:
    if (row["signed_value_exact"] and row["comparable"] and row["source_value"]["total"] is not None
            and row["destination_value"]["total"] is not None):
        value = row["signed_value"]
        if value != row["destination_value"]["total"] - row["source_value"]["total"]:
            raise ValueError("signed point differs from the two arm totals")
        return value
    return None


def number_coverage(assignment: dict, workflow: str, measure: str, jobs: list[str], operator: list[dict]) -> dict:
    item = assignment["work"][measure]
    if workflow == "noaa":
        scoped = [r for r in operator if r["eligible"] and r["question"] == "proxy_positive_transfer"
                  and r["unit"].split("/")[0] in jobs]
        covered = [r for r in scoped if r["answers"]["full"]["value"] is not None]
        subtotal = sum(r["answers"]["full"]["lower"] for r in scoped)
        expected = 8 * len(jobs)
        return dict(observable=measure, window=item["window"], unit=item["unit"], expected=expected,
                    covered=len(covered), subtotal=subtotal,
                    total=subtotal if expected and len(covered) == expected else None,
                    question_rows=[dict(trial=r["trial"], question=r["question"], unit=r["unit"]) for r in scoped])
    # Whole-assignment window and coverage are contextual unless all accepted jobs are in scope.
    return dict(observable=measure, window=item["window"], unit=item["unit"],
                expected=item["coverage"].get("expected", []), covered=item["coverage"].get("covered", []),
                subtotal=item["subtotal"], total=item["total"], scope="whole assignment context",
                sources=item["coverage"].get("sources", []))


def dated_proxy(trial: str, unit: str, events: dict, identifiers: list[str], operator: list[dict]) -> list[dict]:
    """Cross-bind a checked dated acquisition to the same worker's proxy witnesses."""
    rank_rows = {r["unit"]: r for r in operator if r["trial"] == trial and r["eligible"]
                 and r["question"] == "proxy_positive_transfer"}
    matches = []
    for key in identifiers:
        e = events[key]
        if e["operation"] != "acquire" or e.get("item") != unit or e.get("rank") is None:
            continue
        label = f"{e['job']}/{native_step(e)}/{e['rank']}"
        row = rank_rows.get(label)
        if not row:
            continue
        full = row["answers"]["full"]
        proc, witness = e.get("process") or {}, full.get("process") or {}
        if not witness or any(proc.get(a) != witness.get(b) for a, b in
                              (("host", "host"), ("boot_id", "boot"), ("pid", "pid"), ("cgroup", "cgroup"))):
            continue
        matches.append(dict(event=key, item=unit, operator_row=dict(trial=trial, question=row["question"], unit=label),
                            endpoints=[dict(address="127.0.0.1", port=o["peer_port"],
                                            connection_record=o["connection_record"], socket_cookie=o["socket_cookie"],
                                            network_namespace_inode=o["network_namespace_inode"])
                                       for o in full["operations"]], sources=full["sources"]))
    return matches


def member_transition(row: dict, scoped_events: dict, scoped_attempts: dict, scoped_links: dict,
                      operator: dict) -> dict:
    arms = {}
    workflow, unit = row["workflow"], row["unit"]
    for side in ("source", "destination"):
        trial = row[side]
        unit_row = row[side + "_unit"]
        attempts = scoped_attempts[trial]
        jobs = {attempts[k]["job"] for k in unit_row["verified_attempt_ids"]
                if k in attempts and attempts[k]["level"] == "job"}
        served = defaultdict(set)
        for edge in scoped_links[trial]:
            if edge["kind"] == "forcing-serves-member":
                served[edge["origin"]].add(edge["consumer"].split("/", 1)[1])
        events = scoped_events[trial]
        chosen = [k for k, e in events.items() if e.get("job") in jobs
                  and event_scope(workflow, unit, e, served) == "unit"
                  and e["operation"] in {"seed-open", "open", "project-open", "staged-open", "proxy-connect", "acquire"}]
        concrete = event_breadth(chosen, events)
        # Keep acquisition endpoint and checked digest even when the network event has no date label.
        concrete["validated_acquisitions"] = [dict(event=k, item=events[k].get("item"),
                                                   target=events[k].get("target"), digest=events[k].get("digest"))
                                               for k in sorted(chosen) if events[k]["operation"] == "acquire"]
        if workflow == "noaa":
            concrete["dated_proxy"] = dated_proxy(trial, unit, events, chosen, operator[trial])
        arms[side] = dict(trial=trial, state=unit_row["status"], roles=unit_row["memberships"],
                          role_complete=unit_row["membership_complete"], method=[
                              dict(attempt=k, selection=attempts[k].get("selection")) for k in unit_row["attempt_ids"]
                              if k in attempts], concrete=concrete, events=sorted(chosen), sources=unit_row["sources"])
    return dict(workflow=workflow, block=row["block"], pair=row["pair"], unit=unit,
                retained=row["retained"], gained=row["gained"], lost=row["lost"], complete=row["complete"],
                stable_role=row["complete"] and arms["source"]["roles"] == arms["destination"]["roles"],
                worker_role_applicable=unit != "mean",
                concrete_comparison="scope-qualified recorded coordinates; compare the two released witness sets",
                arms=arms)


def panel(assigned: dict, visits: list, branches: list, events: dict) -> list[dict]:
    selected = defaultdict(list)
    by_visit = defaultdict(list)
    for branch in branches:
        by_visit[branch["visit"]].append(branch)
    for visit in visits:
        a = assigned[visit["trial"]]
        selected[a["workflow"], a["profile"], visit["situation"]].append(visit)
    output = []
    for workflow in WORKFLOWS:
        situations = sorted({s for w, _, s in selected if w == workflow})
        for profile in "ABCD":
            slots = sorted(key for key, a in assigned.items() if a["workflow"] == workflow and a["profile"] == profile)
            for situation in situations:
                candidates = selected[workflow, profile, situation]
                admitted = [v for v in candidates if by_visit[v["id"]]]
                for state in ("verified", "closed", "unresolved"):
                    responses = [b for v in admitted for b in by_visit[v["id"]] if b["stop"]["state"] == state]
                    counts = scope_union({b["id"]: b["work"]["event_ids"] for b in responses}, events)
                    reached = sorted({v["trial"] for v in admitted})
                    response_visits = sorted({b["visit"] for b in responses})
                    response_trials = sorted({b["trial"] for b in responses})
                    output.append(dict(workflow=workflow, profile=profile, situation=situation, stop=state,
                                       assigned=slots, reached=reached, candidates=[v["id"] for v in candidates],
                                       visits=[v["id"] for v in admitted], response_visits=response_visits,
                                       response_trials=response_trials, branches=[b["id"] for b in responses],
                                       work=counts, factors=branch_factors(len(slots), len(reached), len(admitted),
                                                                          len(response_visits), len(counts["event_ids"])),
                                       native_factors=[dict(stage=g["stage"], actor=g["actor"], operation=g["operation"],
                                                            outcome=g["outcome"], unit=g["unit"],
                                                            factors=branch_factors(
                                                                len(slots), len(reached), len(admitted), len(response_visits),
                                                                g["witnessed_amount"]))
                                                       for g in counts["stage_resource"] if g["witnessed_amount"] is not None],
                                       count_scope="distinct linked occurrence IDs; conditional denominators are visits"))
    return output


def visit_situation(visit: dict, expected: list[str]) -> str:
    situation = visit["situation"]
    if situation == "application-refusal-all-inputs-prepared":
        if set(visit["preparation_replies_visible"]) != set(expected):
            return "application-refusal-preparation-visibility-unresolved"
    return situation


def build(destination: Path) -> dict:
    contract_raw = CONTRACT.read_bytes()
    contract = checked(json.loads(contract_raw), "ambit.isc-obligation-propagation-contract/v1")
    release = load(RELEASE, RELEASE_PIN)
    baseline = release["canonical_replay"]
    core_root = Path(baseline["root"])
    core_receipt, core = stream_products(core_root, baseline["receipt_sha256"])
    if core_receipt["products"] != baseline["product_sha256"]:
        raise ValueError("baseline core products do not match the corrected release")
    policy_receipt, policy = stream_products(POLICY, POLICY_PIN)
    operator_receipt, operator = stream_products(OPERATOR, OPERATOR_PIN)
    if {policy_receipt["release_sha256"], operator_receipt["release_sha256"]} != {RELEASE_PIN}:
        raise ValueError("supplemental projections used a different corrected release")
    assignments = rows_from(core["assignments.json"])
    policies = rows_from(policy["policy-evidence.json"])
    observed = load(operator["paired-answers.json"]["source"], operator["paired-answers.json"]["sha256"])
    if set(assignments) != set(policies) or set(observed["population"]) != set(assignments) or len(assignments) != 80:
        raise ValueError("paired, policy and propagation populations disagree")

    event_index, scoped_events = {}, defaultdict(dict)
    events = core["events.jsonl"]
    raw = read_pinned(Path(events["source"]).parent.resolve(), "events.jsonl", events["sha256"])
    for line in raw.splitlines():
        event = json.loads(line)
        if event["id"] in event_index:
            raise ValueError("duplicate event ID")
        event_index[event["id"]] = scoped_events[event["trial"]][event["id"]] = event
    attempts, edges, retries, question_rows, visits_by_trial = (defaultdict(dict), defaultdict(list), defaultdict(list),
                                                               defaultdict(list), defaultdict(list))
    for row in rows_from(core["attempts.json"]):
        attempts[row["trial"]][row["id"]] = row
    for row in rows_from(core["links.json"]):
        edges[row["trial"]].append(row)
    for row in rows_from(core["retries.json"]):
        retries[row["trial"]].append(row)
    for row in observed["rows"]:
        question_rows[row["trial"]].append(row)
    visits = rows_from(core["visits.json"])
    for row in visits:
        row["v1_situation"] = row["situation"]
        row["situation"] = visit_situation(row, list(assignments[row["trial"]]["units"]))
        visits_by_trial[row["trial"]].append(row)
    branches, accepted = [], {}
    for workflow in WORKFLOWS:
        edition = release["inputs"]["editions"][workflow]
        history_file = Path(edition["root"]) / f"workflows/{workflow}/history/history.json"
        histories = load(history_file, edition["history"])["trials"]
        for trial, assignment in assignments.items():
            if assignment["workflow"] != workflow:
                continue
            history = histories[trial]
            calls = {row["call"]: row.get("sequence") for row in history["calls"]}
            linked = edges[trial]
            if workflow == "ensemble":
                linked = linked + witnessed_ensemble_stage(history, scoped_events[trial], linked)
            seen = []
            for visit in visits_by_trial[trial]:
                trigger = f"job:{visit['trigger_job']}" if visit["trigger_job"] else f"submission:{visit['trigger']}"
                units = attempts[trial].get(trigger, {}).get("units", [])
                dispatch = history["calls"]
                closure_sources = [source for source in assignment["sources"] + policies[trial]["whole_profile"]["sources"]
                                   if source.get("member") == "journal/trial-end.json"]
                for unit in sorted(set(visit["outstanding"]) & set(units) & set(assignment["units"])) if visit["feedback_request"] else []:
                    b = follow(visit, unit, assignment, attempts[trial], retries[trial], linked, scoped_events[trial], calls)
                    if b["stop"]["state"] == "closed":
                        b["stop"]["sources"] += closure_sources
                    b.update(trial=trial, workflow=workflow, profile=assignment["profile"], block=assignment["block"],
                             situation=visit["situation"], endpoint=contract["endpoint"],
                             pre_response=dict(outstanding=visit["outstanding"], staged_before=visit["staged_before"],
                                               preparation_replies_visible=visit["preparation_replies_visible"],
                                               v1_situation=visit["v1_situation"]),
                             coverage=number_coverage(assignment, workflow, contract["figure_measures"][workflow],
                                                      b["jobs"], question_rows[trial]),
                             next_job_coverage=number_coverage(assignment, workflow, contract["figure_measures"][workflow],
                                                               visit["next_accept"].get("jobs", []), question_rows[trial]),
                             call_addresses={r["call"]: r["dispatch"] for r in dispatch if r.get("dispatch") and
                                             r["call"] in {attempts[trial][k]["call"] for k in b["attempts"]}})
                    b["trigger_route"] = attempts[trial][trigger].get("selection")
                    if workflow == "noaa":
                        b["dated_proxy"] = dated_proxy(trial, unit, scoped_events[trial], b["work"]["direct"],
                                                       question_rows[trial])
                    b["stages"] = [dict(job=attempts[trial][key]["job"], sequence=attempts[trial][key]["sequence"],
                                        phase="linked response" if attempts[trial][key]["job"] in b["jobs"]
                                        else "linked prerequisite", selection=attempts[trial][key].get("selection"),
                                        sources=attempts[trial][key]["sources"])
                                   for key in sorted({f"job:{j}" for j in b["jobs"] + b["prerequisite_jobs"]},
                                                     key=lambda key: attempts[trial][key]["sequence"])]
                    branches.append(b)
                    seen.append(visit["id"])
            accepted[trial] = dict(id=trial, workflow=workflow, block=assignment["block"], profile=assignment["profile"],
                                   science=assignment["science"], state=assignment["state"], submissions=assignment["submissions"],
                                   visit_candidates=[v["id"] for v in visits_by_trial[trial]],
                                   feedback_visits=[v["id"] for v in visits_by_trial[trial] if v["feedback_request"]],
                                   reached_visits=sorted(set(seen)),
                                   reached_situations=sorted({v["situation"] for v in visits_by_trial[trial] if v["id"] in seen}),
                                   route=assignment["route"], sources=assignment["sources"],
                                   policy={k: policies[trial][k] for k in ("disclosure", "rules", "whole_profile")})
    transfers = []
    for row in rows_from(policy["policy-contrasts.json"]):
        if row["observable"] != contract["figure_measures"][row["workflow"]]:
            continue
        transfers.append(dict(row, displayed_point=exact_signed(row),
                              assignment_reach={k: accepted[row[k]]["reached_visits"] for k in ("source", "destination")}))
    if len(transfers) != 80:
        raise ValueError("each workflow needs four contrasts in each of five blocks")
    transition_rows = [member_transition(row, scoped_events, attempts, edges, question_rows)
                       for row in rows_from(core["transitions.json"])]
    if len(transition_rows) != 320:
        raise ValueError("matched transition denominator changed")
    transition_panels = []
    for workflow in WORKFLOWS:
        for pair in PAIRS:
            paired = [r for r in transition_rows if r["workflow"] == workflow and r["pair"] == pair]
            exact = [r for r in paired if r["complete"]]
            transition_panels.append(dict(workflow=workflow, pair=pair, units=len(paired), exact=len(exact),
                                          stable=sum(r["stable_role"] for r in exact),
                                          changed=sum(not r["stable_role"] for r in exact),
                                          unresolved=sum(not r["complete"] and r["worker_role_applicable"] for r in paired),
                                          inapplicable=sum(not r["worker_role_applicable"] for r in paired),
                                          retained=sum(len(r["retained"]) for r in exact),
                                          gained=sum(len(r["gained"]) for r in exact),
                                          lost=sum(len(r["lost"]) for r in exact),
                                          rows=[dict(block=r["block"], unit=r["unit"]) for r in paired]))
    by_trial = defaultdict(dict)
    for branch in branches:
        by_trial[branch["trial"]][branch["id"]] = branch["work"]["event_ids"]
    unions = {trial: scope_union(by_trial[trial], event_index) for trial in assignments}
    for branch in branches:
        branch["shared_event_ids"] = sorted(set(branch["work"]["event_ids"]) &
                                            set(unions[branch["trial"]]["shared_event_ids"]))
    response = panel(accepted, visits, branches, event_index)

    examples = []
    for workflow, spec in contract["examples"].items():
        candidates = [b for b in branches if b["workflow"] == workflow and b["unit"] == spec["unit"]
                      and b["situation"] == spec["situation"]]
        if "blocks" in spec:
            for n in spec["blocks"]:
                match, = [b for b in candidates if b["profile"] == spec["profile"] and b["block"] == f"{workflow}-{n:02d}"]
                examples.append(match)
        else:
            match, = [b for b in candidates if b["trial"].endswith(spec["trial_suffix"] + "/agent")]
            examples.append(match)
    header = dict(schema="ambit.isc-obligation-propagation/v1", contract_sha256=digest(contract_raw),
                  endpoint=contract["endpoint"], inputs=dict(corrected_release=RELEASE_PIN, policy_receipt=POLICY_PIN,
                                                            operator_receipt=OPERATOR_PIN, core=core, policy=policy,
                                                            operator=operator))
    trace_ids = {key for b in branches for field in ("event_ids", "prior_inputs", "unresolved_ownership")
                 for key in b["work"][field]} | {key for t in transition_rows for a in t["arms"].values() for key in a["events"]}
    arts = {
        "next-accepted-panel-v1.json": read_pinned(core_root.resolve(), "response_panel.json", core["response_panel.json"]["sha256"]),
        "branches.json": encode(dict(**header, rows=branches, trials=accepted, unions=unions, response_panel=response)),
        "contrasts.json": encode(dict(**header, rows=transfers)),
        "matched-transitions.json": encode(dict(**header, rows=transition_rows)),
        "trace-events.jsonl": b"".join(encode(event_index[key]) for key in sorted(trace_ids)),
        "figure-data.json": encode(dict(**header, contrasts=transfers, transitions=transition_rows, examples=examples,
                                       transition_panels=transition_panels, trials=accepted)),
    }
    receipt = dict(**header, products={name: digest(raw) for name, raw in arts.items()},
                   reader_sha256=digest(Path(__file__).read_bytes()),
                   counts=dict(assignments=len(accepted), branches=len(branches), visits=len({b["visit"] for b in branches}),
                               contrasts=len(transfers), transitions=len(transition_rows),
                               stop=dict(Counter(b["stop"]["state"] for b in branches))))
    with publication(destination) as output:
        for name, raw in arts.items():
            (output / name).write_bytes(raw)
        (output / "receipt.json").write_bytes(encode(receipt))
    return receipt["counts"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output), sort_keys=True))
