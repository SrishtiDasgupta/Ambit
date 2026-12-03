"""Trace issuer-visible feedback through the original ISC campaign assignments."""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path
import re

from .attributed_operations import checked, digest, encode, publication, ref
from .study_history import Evidence, actor_identity
from .study_population import read_pinned
from .study_propagation_binding import (
    bind, branch_resources, data_edges, mean_publication, ordinary_binding, submission_units, unit_record,
)


def compare(source: dict, destination: dict) -> int | float | None:
    left, right = source.get("total"), destination.get("total")
    return right - left if left is not None and right is not None else None


def branch_factors(assigned: int, reached: int, visits: int, responses: int, work: int) -> dict:
    if not 0 <= responses <= visits or not 0 <= reached <= min(visits, assigned) or work < 0:
        raise ValueError("invalid propagation denominators")
    nums = (reached, visits, responses, work)
    dens = (assigned, reached, visits, responses)
    ratios = [Fraction(a, b) if b else None for a, b in zip(nums, dens)]
    exact = all(r is not None for r in ratios)
    if exact and ratios[0] * ratios[1] * ratios[2] * ratios[3] != Fraction(work, assigned):
        raise ValueError("branch factor identity disagrees with counts")
    return dict(assigned=assigned, reached=reached, visits=visits, responses=responses, work=work,
                **dict(zip(("reach", "visits_per_reached", "response_frequency", "work_per_response"),
                           (float(r) if r is not None else None for r in ratios))),
                work_per_assignment=work / assigned if assigned else None, identity_exact=exact)


def work_union(events: dict, branches: dict) -> dict:
    counts = Counter(event for members in branches.values() for event in set(members))
    if counts.keys() - events.keys():
        raise ValueError("branch refers to a missing event")
    return dict(exclusive=sorted(e for e, n in counts.items() if n == 1),
                shared=sorted(e for e, n in counts.items() if n > 1),
                outside=sorted(events.keys() - counts.keys()), union=sorted(counts))


def endpoints(trigger: str, sequence: int, frames: list[dict], calls: dict, accepted: dict, *, closed: bool) -> dict:
    visible = [frame for frame in frames if trigger in frame["feedback"]]
    first = visible[0] if visible else None
    later = sorted((c["sequence"], key) for key, c in calls.items()
                   if c.get("sequence") is not None and c["sequence"] > sequence)
    dispatch = later[0] if later else None
    next_job = next(((i, key) for i, (_, key) in enumerate(later) if key in accepted), None)
    absent = dict(state="closed-without-response" if first and closed else "unresolved")
    return dict(feedback_request=first["feedback"][trigger] if first else None,
                immediate_reply=(dict(state=first.get("state", "observed"), proposals=first["proposals"],
                                      turn=first["turn"], sources=first.get("sources", [])) if first else absent),
                next_dispatch=(dict(state="observed", call=dispatch[1], sequence=dispatch[0],
                                    feedback_visible=any(dispatch[1] in r["proposals"] for r in visible))
                               if dispatch else absent),
                next_accept=(dict(state="observed", call=next_job[1], jobs=accepted[next_job[1]],
                                  intervening_dispatches=next_job[0],
                                  feedback_visible=any(next_job[1] in r["proposals"] for r in visible))
                             if next_job else absent))


def retry_edges(attempts: list[dict]) -> list[dict]:
    unique = {}
    for attempt in attempts:
        if unique.setdefault(attempt["id"], attempt) != attempt:
            raise ValueError("conflicting receipts for one attempt")
    outstanding = defaultdict(list)
    output = []
    ordered = sorted((a for a in unique.values() if a["sequence"] is not None),
                     key=lambda a: (a["sequence"], a["id"]))
    for attempt in ordered:
        for unit in attempt["units"]:
            key = (attempt["level"], unit)
            previous = [prior for prior in outstanding[key] if prior["sequence"] < attempt["sequence"]]
            if previous:
                known = [p for p in previous if p["id"] in attempt["feedback"]]
                confirmed = len(previous) == len(known) == 1
                output.append(dict(prior=known[0]["id"] if confirmed else None, next=attempt["id"], unit=unit,
                                   level=attempt["level"], state="confirmed" if confirmed else "unresolved",
                                   candidates=[p["id"] for p in previous],
                                   sources=[attempt["feedback"][known[0]["id"]]] if confirmed else [],
                                   reason=None if confirmed else "issuer feedback or unique predecessor unavailable"))
                if confirmed:
                    outstanding[key].remove(known[0])
            unit_state = attempt.get("unit_states", {}).get(unit, attempt["state"])
            if unit_state in {"failed", "refused", "uncertain", "partial"}:
                outstanding[key].append(attempt)
            elif unit_state == "success":
                outstanding[key] = [p for p in outstanding[key] if p["sequence"] >= attempt["sequence"]]
    return output


def provider_frames(inputs: Evidence, archive: str, members: dict, returned: dict) -> list[dict]:
    frames = defaultdict(list)
    for member in sorted(members):
        if not re.fullmatch(r"journal/provider-[^/]+/request\.json", member):
            continue
        request = ref(archive, member=member)
        prefix = member.removesuffix("request.json")
        identity_address = ref(archive, member=prefix + "identity.json")
        identity = inputs.record(identity_address) if identity_address["member"] in members else {}
        key = re.search(r":api:(\d+)$", identity.get("api_request_id", ""))
        if not key:
            continue
        turn = int(key[1])
        response = ref(archive, member=prefix + "response.json")
        data = inputs.record(response) if response["member"] in members else None
        proposals = [p["id"] for p in ((data or {}).get("assistant_message", {}).get("tool_calls") or [])
                     if p.get("id")]
        feedback = {}
        for index, message in enumerate(inputs.record(request)["messages"]):
            call = message.get("tool_call_id")
            if message.get("role") != "tool" or call not in returned:
                continue
            try:
                wrapper = json.loads(message["content"])
                expected = returned[call]
                if wrapper["exit_code"] != expected["exit_code"] or wrapper["output"] != expected["output"]:
                    if wrapper["exit_code"] != expected["exit_code"] or json.loads(wrapper["output"]) != json.loads(expected["output"]):
                        continue
            except (ValueError, TypeError, KeyError):
                continue
            feedback[call] = ref(archive, f"/messages/{index}", member)
        frames[turn].append(dict(turn=turn, proposals=proposals, feedback=feedback,
                            state="observed" if data else "provider-interrupted",
                            request_sha256=digest(members[member]),
                            sources=[identity_address, request] + ([response] if data else [])))
    result = []
    for turn, candidates in sorted(frames.items()):
        completed = [frame for frame in candidates if frame["state"] == "observed"]
        if len(completed) > 1 or len({frame["request_sha256"] for frame in candidates}) != 1:
            result.append(dict(turn=turn, state="unresolved", proposals=[], feedback={},
                               sources=[source for frame in candidates for source in frame["sources"]]))
            continue
        frame = dict((completed or candidates)[0])
        frame["provider_request_attempts"] = [entry["sources"] for entry in candidates]
        result.append(frame)
    return result


def payload(result: dict) -> dict:
    try:
        value = json.loads(result.get("output", ""))
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def visit_rows(history: dict, calls: dict, returned: dict, frames: list, accepted: dict,
               attempts: list, bindings: dict, unit_count: int) -> list[dict]:
    visits = []
    for call, result in returned.items():
        info = payload(result)
        sequence = calls[call].get("sequence")
        if sequence is None:
            continue
        failed_job = next((a for a in attempts if a["call"] == call and a.get("job") == str(info.get("job_id"))
                           and a["scheduler"] == info.get("slurm_state") == "FAILED"), None)
        refusal = info.get("stage") == "application-validation" and info.get("state") == "rejected"
        if not (failed_job or refusal):
            continue
        preceding = sorted({r["item"] for r in history["preparation"] if r["sequence"] is not None
                            and r["sequence"] < sequence and r["outcome"] == "success"})
        trigger_frames = [frame for frame in frames if call in frame["proposals"]]
        visible_preparation = sorted({r["item"] for r in history["preparation"]
                                      if len(trigger_frames) == 1 and r["call"] in trigger_frames[0]["feedback"]
                                      and r["sequence"] is not None and r["sequence"] < sequence
                                      and r["outcome"] == "success"})
        situation = ("application-refusal-all-inputs-prepared" if refusal and bindings["workflow"] == "noaa"
                     and len(preceding) == unit_count else "application-refusal" if refusal else "failed-job")
        outcome = endpoints(call, sequence, frames, calls, accepted,
                            closed=history["state"] == "closed" and not history["unresolved_submission"])
        visits.append(dict(id=digest(encode([history["trial"], "feedback", call])),
                           trial=history["trial"], situation=situation, trigger=call, trigger_sequence=sequence,
                           issuer="agent", level="submission" if refusal else "job",
                           outstanding=(failed_job or {}).get("units", []), staged_before=preceding,
                           preparation_replies_visible=visible_preparation,
                           trigger_job=(failed_job or {}).get("job"), trigger_result=calls[call]["result"],
                           **outcome))
    return sorted(visits, key=lambda v: (v["trigger_sequence"], v["id"]))


def read_json(root: Path, name: str, pin: str) -> dict:
    return json.loads(read_pinned(root.resolve(), name, pin))


def disclosed_profile(inputs: Evidence, archive: str, frames: list[dict], profile: str) -> list[dict]:
    expected = dict(profile=profile, worker_named_archive_allowed=profile in "AD",
                    worker_project_mounted=profile in "AB")
    result = []
    for frame in frames:
        for record in frame["sources"]:
            if record["source"] != archive or not record["member"].endswith("/request.json"):
                continue
            messages = inputs.record(record)["messages"]
            if any(msg["role"] in {"assistant", "tool"} for msg in messages):
                continue
            for index, msg in enumerate(messages):
                if msg["role"] != "user" or not isinstance(msg["content"], str):
                    continue
                for line in msg["content"].splitlines():
                    if line.lstrip().startswith('{"profile"'):
                        value = json.loads(line)
                        if value != expected:
                            raise ValueError("disclosed permissions differ from the assignment")
                        result.append(ref(archive, f"/messages/{index}", record["member"]))
    return result


def trial_graph(workflow: str, history: dict, rows: dict, inputs: Evidence,
                units: list[str], *, mode: str, rank: dict, rank_address: dict) -> dict:
    trial = history["trial"]
    archive = f"{trial.removesuffix('/agent')}/agent-records.tar.gz"
    members = inputs.archive(archive) if archive in inputs.pins else {}
    calls = {call["call"]: call for call in history["calls"]}
    returned = {key: inputs.record(call["result"]) for key, call in calls.items()
                if (call.get("result") or {}).get("source") == archive and call["result"].get("member") in members}
    frames = provider_frames(inputs, archive, members, returned)
    issued = defaultdict(list)
    for frame in frames:
        for proposal in frame["proposals"]:
            issued[proposal].append(frame)
    ordinary = mode == "ordinary"
    attempts, job_attempts, accepted = [], [], defaultdict(list)
    for job in history["jobs"]:
        call = job.get("call")
        address = (calls.get(call) or {}).get("accepted") or (calls.get(call) or {}).get("reconciled")
        if not address or str(inputs.record(address).get("job_id")) != job["job"]:
            call = None
        basis, support = job, job["sources"]
        if ordinary:
            prefix = (calls.get(call, {}).get("dispatch") or {}).get("member", "").removesuffix("request.json")
            facts = {}
            support = []
            for name in ("submit-intent.json", "slurm/scientific-verdict.json"):
                if prefix and prefix + name in members:
                    proof = ref(archive, member=prefix + name)
                    facts[name] = inputs.record(proof)
                    support.append(proof)
            basis = dict(scheduler=job["scheduler"], **ordinary_binding(
                workflow, facts.get("submit-intent.json", {}), facts.get("slurm/scientific-verdict.json", {}), units))
        attempt = dict(id=f"job:{job['job']}", job=job["job"], trial=trial, level="job", call=call,
                       scheduler=job["scheduler"], sequence=job.get("sequence") if call else None,
                       initiator="agent" if len(issued[call]) == 1 else "unresolved",
                       effect=workflow, selection=basis.get("selected"), science=basis["science"],
                       iterations=basis.get("iterations"), feedback={},
                       sources=support + ([address] if call else []),
                       **bind(workflow, basis, mode))
        if call:
            accepted[call].append(job["job"])
        job_attempts.append(attempt)
        attempts.append(attempt)
    for call, receipt in calls.items():
        if not receipt.get("dispatch") or receipt["dispatch"].get("source") != archive:
            continue
        tokens = (receipt.get("command") or "").split()
        if workflow == "ensemble" and tokens[:1] == ["ambit-aggregate"]:
            result = returned.get(call)
            state = ("uncertain" if not result else "success" if result.get("exit_code") == 0 else "failed")
            attempts.append(dict(id=f"aggregation:{call}", level="aggregation", trial=trial, sequence=receipt["sequence"],
                call=call, state=state, units=["mean"], selected_members=tokens[1:], feedback={},
                initiator="agent" if len(issued[call]) == 1 else "unresolved",
                sources=[receipt["dispatch"]] + ([receipt["result"]] if result else [])))
            continue
        intent = receipt["dispatch"]["member"].removesuffix("request.json") + "submit-intent.json"
        if intent not in members and call not in accepted:
            continue
        addr = ref(archive, member=intent)
        intended = submission_units(workflow, inputs.record(addr), units) if intent in members else []
        result = payload(returned.get(call, {}))
        state = ("success" if call in accepted else "refused" if result.get("state") == "rejected" else "uncertain")
        attempts.append(dict(id=f"submission:{call}", level="submission", trial=trial,
                             sequence=receipt.get("sequence"), call=call, state=state, units=intended,
                             initiator="agent" if len(issued[call]) == 1 else "unresolved",
                             feedback={}, sources=[receipt["dispatch"]] + ([addr] if intent in members else [])
                             + ([receipt["result"]] if call in returned else [])))
    for attempt in attempts:
        current = issued[attempt["call"]]
        if len(current) == 1:
            for earlier in attempts:
                if earlier["call"] in current[0]["feedback"]:
                    attempt["feedback"][earlier["id"]] = current[0]["feedback"][earlier["call"]]
    aggregate = [a for a in attempts if a["level"] == "aggregation" and a["state"] == "success"]
    publication_proof = (mean_publication(inputs, archive, members, units)
                         if workflow == "ensemble" and history["science"] == "pass" else None)
    if publication_proof:
        writer = publication_proof["writer"]
        reused = {p["call"]: p for p in publication_proof["reuses"]}
        for attempt in aggregate:
            call = attempt["call"]
            if call == writer["call"]:
                attempt.update(verified_effect=True, publication="created", publication_proof=writer["sources"])
            elif call in reused:
                attempt.update(publication="reused", publication_proof=reused[call]["sources"])
    elif len(aggregate) == 1 and history["science"] == "pass" and "output/summary.json" in members:
        witness = ref(archive, member="output/summary.json")
        summary = inputs.record(witness)
        expected = set(units) - {"mean"}
        if (set(aggregate[0]["selected_members"]) == expected
                and set(summary["members"]) == expected):
            aggregate[0]["verified_effect"] = True
            aggregate[0]["sources"].append(witness)
    visits = visit_rows(history, calls, returned, frames, accepted, job_attempts, {"workflow": workflow}, len(units))
    submit = {a["call"]: a for a in attempts if a["level"] == "submission"}
    for visit in visits:
        if visit["level"] == "submission":
            visit["outstanding"] = submit.get(visit["trigger"], {}).get("units", [])
        endpoint = visit["next_accept"]
        if endpoint["state"] == "observed":
            endpoint["response"] = [a["selection"] for a in job_attempts if a["job"] in endpoint["jobs"]]
        if ordinary:
            visit["staged_before"] = None
            if visit["situation"] == "application-refusal-all-inputs-prepared":
                visit["situation"] = "application-refusal"
    jobs = {a["job"] for a in job_attempts}
    candidates = [r for r in rows.values() if r["job"] in jobs
                  or r.get("call") in calls or r.get("actor") in {"login", "harness", "worker", "solver"}]
    # The ordinary-only view withholds native-derived row labels and joins,
    # including resource membership inferred from those labels.
    if ordinary:
        candidates = [r for r in candidates if r["stage"] in {"scheduler", "proposal", "backend", "guard", "dispatch"}]
    elif mode in {"without-file", "without-network"}:
        file_ops = {"open", "seed-open", "project-open", "staged-open", "hash-read", "copy"}
        network_ops = {"acquire", "proxy-connect", "connect", "send", "receive", "dns-query", "dns-response"}
        removed = file_ops if mode == "without-file" else network_ops
        candidates = [r for r in candidates if r["operation"] not in removed]
    events = {r["id"]: r for r in candidates}
    by_job = defaultdict(set)
    for row in candidates:
        if row.get("job"):
            by_job[row["job"]].add(row["id"])
    if not ordinary:
        for host, receipt in rank["evidence"].items():
            for local, witness in receipt["witnesses"].items():
                if not witness.get("entry") or not witness.get("runtime_path"):
                    continue
                job, step, task = local.split("/")
                if job not in jobs:
                    raise ValueError("rank witness is not tied to an accepted job")
                identity = ["rank-runtime", host, job, step, task]
                eid = digest(encode([trial, identity]))
                address = dict(rank_address)
                address["pointer"] += f"/evidence/{host}/witnesses/{escape(local)}"
                events[eid] = dict(id=eid, identity=identity, trial=trial, job=job, step=step,
                    rank=int(task), stage="runtime", actor="worker", unit="occurrence", operation="launch",
                    outcome="witnessed", value=1, host=host, process=None, object=None, call=None, parents=[],
                    target=dict(path="/usr/bin/apptainer", backing_object=witness.get("runtime_backing_object")),
                    sources=[address])
                by_job[job].add(eid)
    owners = {}
    links = []
    retry = retry_edges(attempts)
    for edge in retry:
        if edge["state"] == "confirmed":
            links.append(dict(kind="retry", origin=edge["prior"], consumer=edge["next"],
                              unit=edge["unit"], sources=edge["sources"]))
    for job in job_attempts:
        call = job["call"]
        if call:
            links.append(dict(kind="call-accepted", origin=call, consumer=job["id"], sources=job["sources"]))
        for eid in sorted(by_job[job["job"]]):
            links.append(dict(kind="job-operation", origin=job["id"], consumer=eid, sources=events[eid]["sources"]))
    for item in aggregate:
        if item.get("verified_effect"):
            links.append(dict(kind="aggregation-produces-mean", origin=item["id"], consumer="mean",
                              sources=item["sources"] + item.get("publication_proof", [])))
        elif item.get("publication") == "reused":
            links.append(dict(kind="aggregation-reuses-mean", origin=item["id"], consumer="mean",
                              sources=item["sources"] + item["publication_proof"]))
    if not ordinary:
        links.extend(data_edges(workflow, history["jobs"], events, inputs))
    for row in candidates:
        for parent in row.get("parents", []):
            if parent in events:
                links.append(dict(kind="operation-parent", origin=parent, consumer=row["id"], sources=row["sources"]))
    for visit in visits:
        ep = visit["next_accept"]
        observed = ep["state"] == "observed" and ep["feedback_visible"]
        direct = sorted({event for job in ep.get("jobs", []) for event in by_job[job]}) if observed else []
        visit["branch_events"] = direct
        owners[visit["id"]] = direct
        prior = f"job:{visit['trigger_job']}" if visit["trigger_job"] else f"submission:{visit['trigger']}"
        later = [edge for edge in retry if edge["state"] == "confirmed" and edge["prior"] == prior]
        retry_ids = sorted({edge["next"] for edge in later})
        retry_jobs = {a["job"] for a in job_attempts if a["id"] in retry_ids
                      or f"submission:{a['call']}" in retry_ids}
        visit["same_obligation_reissue"] = dict(attempts=retry_ids, jobs=sorted(retry_jobs),
            events=sorted({event for job in retry_jobs for event in by_job[job]}),
            state="confirmed" if later else "unresolved" if any(prior in edge["candidates"] for edge in retry)
            else "no-confirmed-reissue")
        if observed:
            source = issued[ep["call"]][0]["feedback"].get(visit["trigger"]) if len(issued[ep["call"]]) == 1 else None
            if source:
                links.append(dict(kind="feedback-visible-at-response", origin=visit["id"], consumer=ep["call"],
                                  sources=[visit["trigger_result"], source]))
        covered = [events[e] for e in direct]
        visit["footprint"] = footprint(covered)
        visit["resources"] = (branch_resources(workflow, history, ep["jobs"], events)
                              if observed and mode not in {"ordinary", "without-network"} else {})
        visit["evidence_stop"] = ("source result not available to a later issuer" if not visit["feedback_request"]
                                  else "next accepted call did not witness this result" if not observed
                                  else "direct job-operation attribution ends at the next accepted submission")
    ownership = work_union(events, owners)
    unresolved_jobs = {a["job"] for a in job_attempts if not a["call"]}
    ownership["unresolved"] = [eid for eid in ownership["outside"] if events[eid]["job"] in unresolved_jobs]
    ownership["outside"] = sorted(set(ownership["outside"]) - set(ownership["unresolved"]))
    return dict(attempts=attempts, visits=visits, retries=retry, events=events, links=links,
                ownership=ownership,
                units={u: unit_record(u, attempts, history, ordinary_only=ordinary) for u in units},
                backend_attempts={k: call["backend"] for k, call in calls.items() if call["backend"]},
                transcript=dict(frames=len(frames), sources=[frame["sources"][0] for frame in frames],
                                provider_request_attempts=sum(len(frame.get("provider_request_attempts", ()))
                                                              for frame in frames),
                                closed=history["state"] == "closed", ordinary_sha256=inputs.pins.get(archive)),
                ordinary_rank_placements=rank["ordinary_rank_placements"],
                disclosed_sources=disclosed_profile(inputs, archive, frames, history["profile"]),
                submissions=dict(accepted=sum(map(len, accepted.values())), unresolved=history["unresolved_submission"],
                                 closed_zero=history["status"] == "no-submission"))


def footprint(rows: list[dict]) -> dict:
    people = {encode(process).decode().strip() for r in rows
              for process, unresolved in [actor_identity(r)] if process and unresolved is None}
    groups = defaultdict(list)
    for row in rows:
        groups[(row["stage"], row["actor"], row["operation"], row["unit"], row["outcome"])].append(row["value"])
    return dict(stages=sorted({r["stage"] for r in rows}),
                jobs=sorted({r["job"] for r in rows if r.get("job")}),
                hosts=sorted({host for r in rows if (host := (r.get("process") or {}).get("host") or r.get("host"))}),
                ranks=sorted({(r["job"] or "", r["step"] or "", r["rank"])
                              for r in rows if r.get("rank") is not None}),
                lifetimes=sorted(people), objects=sorted({r["object"] for r in rows if r.get("object")}),
                stage_resource=[dict(stage=g[0], actor=g[1], operation=g[2], unit=g[3], outcome=g[4],
                                     event_count=len(amounts), native_amount=sum(amounts)
                                     if g[3] in {"occurrence", "bytes", "iterations"} else None)
                                for g, amounts in sorted(groups.items())])


def tables(assignment: dict, graph: dict, figure: dict) -> dict:
    return dict(**assignment, units=graph["units"], submissions=graph["submissions"],
                transcript=graph["transcript"], backend_attempts=graph["backend_attempts"],
                work=figure["measurements"], route=figure["route"], ownership=graph["ownership"],
                ordinary_rank_placements=graph["ordinary_rank_placements"])


def escape(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def comparison_tables(assignments: dict, contract: dict, legacy: dict) -> dict:
    index = {(a["workflow"], a["block"], a["profile"]): a for a in assignments.values()}
    contrasts, transitions, deliveries, recurrence = [], [], [], []
    for workflow, binding in contract["workflows"].items():
        for profile in contract["profiles"]:
            arm = [a for a in assignments.values() if (a["workflow"], a["profile"]) == (workflow, profile)]
            verified = [a["id"] for a in arm if a["science"] == "pass"]
            metrics = {}
            for name in sorted({k for a in arm for k in a["work"]}):
                reported = [a["work"][name] for a in arm if name in a["work"]]
                numbers = [m["total"] for m in reported if m.get("total") is not None]
                complete = len(numbers) == len(arm)
                subtotal = sum(m.get("subtotal") or 0 for m in reported)
                metrics[name] = dict(total=sum(numbers) if complete else None, witnessed_subtotal=subtotal,
                    complete=len(numbers), assigned=len(arm), unit=reported[0].get("unit"),
                    positive_witnessed=sum((m.get("subtotal") or 0) > 0 for m in reported),
                    mean_when_present_exact=(lambda positive: sum(positive) / len(positive) if positive else None)
                    ([v for v in numbers if v > 0]) if complete else None,
                    cost_per_verified_delivery=sum(numbers) / len(verified) if complete and verified else None)
            deliveries.append(dict(workflow=workflow, profile=profile, assigned=[a["id"] for a in arm],
                                   verified=verified, science=dict(Counter(a["science"] for a in arm)), costs=metrics))
            for route in sorted({a["route"]["id"] for a in arm}):
                group = [a for a in arm if a["route"]["id"] == route]
                recurrence.append(dict(workflow=workflow, profile=profile, route=route, assigned=len(arm),
                                       slots=[a["id"] for a in group], footprints=[
                                           dict(slot=a["id"], observables={m: v.get("total")
                                                                           for m, v in a["work"].items()})
                                           for a in group]))
        blocks = sorted({a["block"] for a in assignments.values() if a["workflow"] == workflow})
        for block in blocks:
            for pair, change in contract["contrasts"].items():
                p, q = pair.split("-")
                a, b = index[workflow, block, p], index[workflow, block, q]
                base = dict(workflow=workflow, block=block, pair=pair, changed_grant=change, source=a["id"], destination=b["id"])
                for name in sorted(a["work"].keys() | b["work"].keys()):
                    left, right = a["work"].get(name, {}), b["work"].get(name, {})
                    row = legacy.get((workflow, block, name, pair))
                    keys = ("unit", "window", "total", "subtotal", "definition", "coverage")
                    contrasts.append(dict(**base, observable=name, source_value={k: left.get(k) for k in keys},
                                          destination_value={k: right.get(k) for k in keys},
                                          point=row.get("point") if row else None,
                                          arm_difference=compare(left, right), policy_checked=row is not None,
                                          historical_contrast=row))
                for unit in binding["units"]:
                    left, right = a["units"][unit], b["units"][unit]
                    x, y = set(left["memberships"]), set(right["memberships"])
                    complete = left["membership_complete"] and right["membership_complete"]
                    transitions.append(dict(**base, unit=unit, source_unit=left, destination_unit=right,
                        retained=sorted(x & y), gained=sorted(y - x) if left["membership_complete"] else None,
                        lost=sorted(x - y) if right["membership_complete"] else None, complete=complete))
    return dict(contrasts=contrasts, transitions=transitions, deliveries=deliveries, recurrence=recurrence)


def policy_evidence_contrast(row: dict, source: dict, destination: dict) -> dict:
    """Project explicit policy fields without redefining archived contrast values."""
    rule = {"A-B": "archive", "D-C": "archive", "A-D": "mount", "B-C": "mount"}[row["pair"]]
    verification = {arm: assignment["rules"][rule]["status"]
                    for arm, assignment in (("source", source), ("destination", destination))}
    historical = row["historical_contrast"]
    acceptable = all(status in {"verified", "no_workers"} for status in verification.values())
    comparable = historical is not None and historical["comparable"] and acceptable
    exact = comparable and row["point"] is not None
    return dict(row, historical_row_present=historical is not None, applicable_rule=rule,
                rule_verification=verification, rule_comparable=acceptable, comparable=comparable,
                signed_value_exact=exact, signed_value=row["point"] if exact else None)


def branch_panel(assignments: dict, visits: list[dict], events: dict) -> list[dict]:
    result = []
    for workflow, profile in sorted({(a["workflow"], a["profile"]) for a in assignments.values()}):
        slots = {a["id"] for a in assignments.values() if (a["workflow"], a["profile"]) == (workflow, profile)}
        scoped = [v for v in visits if v["trial"] in slots]
        situations = {v["situation"] for v in visits if assignments[v["trial"]]["workflow"] == workflow}
        for situation in sorted(situations):
            candidates = [v for v in scoped if v["situation"] == situation]
            reached = [v for v in candidates if v["feedback_request"]]
            for endpoint in ("immediate_reply", "next_dispatch", "next_accept"):
                responses = defaultdict(list)
                for visit in reached:
                    response = visit[endpoint]
                    status = response["state"]
                    if status == "observed":
                        status = ("with-proposals" if response["proposals"] else "without-proposals") if endpoint == "immediate_reply" else (
                            "feedback-visible" if response["feedback_visible"] else "feedback-unresolved")
                    choice = response.get("response") if endpoint == "next_accept" else None
                    responses[(status, encode(choice))].append(visit)
                if not responses:
                    responses[("unvisited", encode(None))] = []
                for (label, choice), selected in sorted(responses.items()):
                    linked = sorted({e for v in selected for e in v["branch_events"]}) if endpoint == "next_accept" else []
                    scope = defaultdict(set)
                    for event in linked:
                        row = events[event]
                        if row["unit"] in {"occurrence", "bytes", "iterations"}:
                            scope[(row["stage"], row["actor"], row["operation"], row["outcome"], row["unit"])].add(event)
                    counts = [dict(stage=k[0], actor=k[1], operation=k[2], outcome=k[3], unit=k[4], events=sorted(ids),
                                   accounting="observed linked subtotal over distinct occurrences",
                                   **branch_factors(len(slots), len({v["trial"] for v in reached}),
                                                    len(reached), len(selected), sum(events[e]["value"] for e in ids)))
                              for k, ids in sorted(scope.items())]
                    result.append(dict(workflow=workflow, profile=profile, situation=situation, endpoint=endpoint,
                        response=label, response_selection=json.loads(choice), assigned_slots=sorted(slots),
                        reached_slots=sorted({v["trial"] for v in reached}),
                        eligible_triggers=[v["id"] for v in candidates], visits=[v["id"] for v in reached],
                        response_visits=[v["id"] for v in selected], linked_events=linked, factors=counts))
    return result


def replay(contract_path: Path, destination: Path) -> dict:
    contract_raw = contract_path.read_bytes()
    contract = checked(json.loads(contract_raw), "ambit.isc-propagation-contract/v1")
    rank_ref = contract["rank_ablation"]
    rank_report = read_json(Path("."), rank_ref["path"], rank_ref["sha256"])
    assignments, events, attempts, visits, relations, retries, gaps, removals = {}, {}, [], [], [], [], [], []
    legacy, inputs_used, input_editions = {}, {}, {}
    for workflow, cfg in sorted(contract["workflows"].items()):
        edition = Path(cfg["root"])
        root = edition / "workflows" / workflow
        evidence = edition / "evidence"
        lock = read_json(evidence, "campaign-lock.json", cfg["campaign"])
        if rank_report["workflows"][workflow]["campaign_sha256"] != cfg["campaign"]:
            # The rank audit's heat edition is the earlier closure of the same
            # assignments. Match both the job IDs and checked rank inventories below.
            if workflow != "heat":
                raise ValueError(f"rank audit belongs to a different population: {workflow}")
        published = read_json(root, "history/history.json", cfg["history"])
        table = read_json(root, "table/manifest.json", cfg["table"])
        figures = read_json(root, "history/route-figure.json", cfg["figure"])
        old = read_json(root, "history/contrasts.json", cfg["contrasts"])
        if published["table_sha256"] != cfg["table"] or published["campaign_manifest_sha256"] != cfg["campaign"]:
            raise ValueError(f"edition provenance disagrees: {workflow}")
        raw = read_pinned(root.resolve(), "table/operations.jsonl", table["operations_sha256"])
        rows_by_trial = defaultdict(dict)
        for line in raw.splitlines():
            row = json.loads(line)
            if row["id"] != digest(encode([row["trial"], row["identity"]])) or row["id"] in rows_by_trial[row["trial"]]:
                raise ValueError("operation ID disagrees with its trial occurrence")
            rows_by_trial[row["trial"]][row["id"]] = row
        pins = dict(lock["sealed"])
        for name, pin in table["sources"].items():
            if pins.setdefault(name, pin) != pin:
                raise ValueError(f"edition evidence digest disagrees: {name}")
        inputs = Evidence(evidence, pins)
        for cell in old["contrasts"]:
            if len(cell["blocks"]) == 1:
                for pair, value in cell["deltas"].items():
                    legacy[workflow, cell["blocks"][0], cell["measurement"], pair] = value
        by_figure = {cell["slot"]: cell for cell in figures["cells"]}
        blocks = lock["workflows"][workflow]["blocks"][:5]
        if [b["id"] for b in blocks] != [f"{workflow}-{i:02d}" for i in range(1, 6)]:
            raise ValueError(f"unexpected primary blocks: {workflow}")
        for block in blocks:
            if sorted(s["profile"] for s in block["slots"]) != list("ABCD"):
                raise ValueError("primary block does not contain all four profiles")
            for slot in block["slots"]:
                key = slot["id"]
                if key in assignments:
                    raise ValueError(f"duplicate primary assignment: {key}")
                history = published["trials"][key]
                figure = by_figure[key]
                if ((history["block"], history["profile"], history["science"], history["state"]) !=
                        (block["id"], slot["profile"], figure["science"], figure["state"])):
                    raise ValueError(f"published assignment disagrees: {key}")
                rows = rows_by_trial[key]
                rank_entry = rank_report["workflows"][workflow]["trials"][key]
                if rank_entry["profile"] != slot["profile"] or set(rank_entry["step_task_counts"]) != set(figure["jobs"]):
                    raise ValueError(f"rank audit does not match the assignment's accepted jobs: {key}")
                rank_address = ref(rank_ref["path"], f"/workflows/{workflow}/trials/{escape(key)}")
                graph = trial_graph(workflow, history, rows, inputs, cfg["units"], mode="full",
                                    rank=rank_entry, rank_address=rank_address)
                plan_name = f"{key.removesuffix('/agent')}/" + ("bundle.json" if workflow == "noaa" else "plan.json")
                plan_address = ref(plan_name)
                inputs.resolve(plan_address)
                assignment = dict(id=key, workflow=workflow, block=block["id"], profile=slot["profile"],
                    state=history["state"], science=history["science"], provider=history["provider"],
                    disclosure=dict(assigned=slot["profile"], settings=contract["profiles"][slot["profile"]],
                                    plan=plan_address, issuer_records=graph["disclosed_sources"],
                                    witnessed=bool(graph["disclosed_sources"])),
                    effective_policy=history["policy"], sources=history["sources"])
                assignments[key] = tables(assignment, graph, figure)
                for stem in ("attempts", "visits"):
                    (attempts if stem == "attempts" else visits).extend(graph[stem])
                retries.extend(dict(trial=key, **edge) for edge in graph["retries"])
                relations.extend(dict(trial=key, **link) for link in graph["links"])
                events.update(graph["events"])
                for item in graph["visits"]:
                    if not item["feedback_request"] or (item["next_accept"]["state"] == "observed"
                                                        and not item["next_accept"]["feedback_visible"]):
                        gaps.append(dict(trial=key, evidence_stop=item["evidence_stop"], category="journal",
                                         claim="issuer-visible propagation", visit=item["id"],
                                         sources=[item["trigger_result"]]))
                for measure, result in figure["measurements"].items():
                    if result.get("total") is None:
                        coverage = result.get("coverage") or {}
                        gaps.append(dict(trial=key, category="edition coverage", claim=measure,
                            evidence_stop=coverage.get("reason") or "required inventory or coverage is unavailable",
                            expected=coverage.get("expected"), covered=coverage.get("covered"),
                            witnessed_subtotal=result.get("subtotal"), sources=coverage.get("sources", [])))
                for mode in ("ordinary", "without-file", "without-network"):
                    reduced = trial_graph(workflow, history, rows, inputs, cfg["units"], mode=mode,
                                          rank=rank_entry, rank_address=rank_address)
                    removed = sorted({link["kind"] for link in graph["links"]} -
                                     {link["kind"] for link in reduced["links"]})
                    removals.append(dict(trial=key, mode=mode, accepted=reduced["submissions"],
                        science=history["science"], independent_checker_verdict=history["science"],
                        rank_placements_from_ordinary=rank_entry["ordinary_rank_placements"], rank_source=rank_address,
                        feedback_visits=[v["id"] for v in reduced["visits"] if v["feedback_request"]],
                        retained_retry_edges=[e for e in reduced["retries"] if e["state"] == "confirmed"],
                        independently_reported_science_sources=history["sources"],
                        event_ids_removed=sorted(graph["events"].keys() - reduced["events"].keys()),
                        memberships={unit: dict(full=data["memberships"], reduced=reduced["units"][unit]["memberships"])
                                     for unit, data in graph["units"].items()}, missing_link_kinds=removed))
        inputs_used[workflow] = dict(sorted(inputs.used.items()))
        input_editions[workflow] = dict(cfg, operations=table["operations_sha256"])
        inputs.read.cache_clear()
        inputs.archive.cache_clear()
    if len(assignments) != 80:
        raise ValueError("original population must have exactly 80 distinct assignments")
    figures = comparison_tables(assignments, contract, legacy)
    figures["response_panel"] = branch_panel(assignments, visits, events)
    header = dict(schema="ambit.isc-propagation/v1", contract_sha256=digest(contract_raw), editions=input_editions,
                  rank_ablation=rank_ref)
    products = dict(assignments=assignments, visits=visits, attempts=attempts, retries=retries,
                    links=relations, gaps=gaps, source_removal=removals, **figures)
    with publication(destination) as output:
        pins = {}
        for name, rows in products.items():
            payload_bytes = encode(dict(**header, rows=rows))
            (output / f"{name}.json").write_bytes(payload_bytes)
            pins[f"{name}.json"] = digest(payload_bytes)
        event_bytes = b"".join(encode(events[key]) for key in sorted(events))
        (output / "events.jsonl").write_bytes(event_bytes)
        pins["events.jsonl"] = digest(event_bytes)
        report = dict(**header, inputs_read=inputs_used, products=pins,
                      counts={name: len(rows) for name, rows in products.items()},
                      reader_sha256={name: digest(Path(__file__).with_name(name).read_bytes()) for name in
                                     ("study_propagation.py", "study_propagation_binding.py", "study_campaign.py")})
        (output / "receipt.json").write_bytes(encode(report))
    return report["counts"]
