"""Reproduce the audited release and derive joint ISC RQ1–RQ3 accounting."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from .attributed_operations import digest, encode, publication, ref
from .study_population import read_pinned
from .study_rq1 import (DESCRIPTIONS, INPUTS, ITERATIONS, RECEIVES, SOCKETS, UNITS, build as historical,
                        build_ensemble_archive, partition)

SCHEMA = "ambit.isc-rq-accounting/v1"
COHORTS = {"ensemble": "ensemble-historical", "noaa": "historical", "heat": "historical",
           "trajectory": "historical"}
RULES = {"A-D": "mount", "B-C": "mount", "A-B": "archive", "D-C": "archive"}
NAMED_ARCHIVE = {"acquire", "forcing-archive-input", "forcing-archive-body"}
MEMBER_NETWORK = {"forcing-proxy-connect", "forcing-proxy-receive", "forcing-proxy-receive-bytes"}
CURRENT = "ensemble-archive"
PRIMARY = dict(noaa="historical", heat="historical", trajectory="historical", ensemble=CURRENT)
ROUTE = Path("docs/ambit/study_routes_regression_v1.json")
ROUTE_PIN = "b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4"

PINS = {
    "temp/isc-propagation-corrected-release/manifest.json": "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a",
    "output/isc27-rq1-v1/receipt.json": "fef56fb170ac6b0951c782db39fb23c4f0d7286e22679c66f1d48db3e4e25a6e",
    "temp/isc-obligation-propagation-accepted-v01/receipt.json": "99c31ae23b7a42f81bd7ead708d976e681a6295f77997d0bf2cd9931f688307b",
    "temp/isc-policy-evidence-transfer-bounds-v2/receipt.json": "e86d62f9f2a7a70f9aee6caabd49d6a841be96ff1d22f1bc0f42c57bffe22031",
    "temp/gr4j-paper-archive-v1/manifest.json": "adf4201ada0c1222314351b4dce77a8f10da407a966b0d0541afef7566d45791",
}


def pinned(path: str | Path, pin: str) -> bytes:
    return read_pinned(Path.cwd(), str(path), pin)


def baseline() -> tuple[dict, dict, dict]:
    records = {name: json.loads(pinned(name, pin)) for name, pin in PINS.items()}
    release = records[next(iter(PINS))]
    canonical = release["canonical_replay"]
    core = Path(canonical["root"])
    receipt = json.loads(pinned(core / "receipt.json", canonical["receipt_sha256"]))
    if receipt["products"] != canonical["product_sha256"]:
        raise ValueError("corrected release inventory differs")
    components = {str(core): receipt["products"]}
    for path, data in records.items():
        if "products" in data:
            components[str(Path(path).parent)] = data["products"]
    for root, products in components.items():
        for name, sha in products.items():
            pinned(Path(root) / name, sha)
    original = historical(Path.cwd())
    raw = json.dumps(original, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    if digest(raw) != components["output/isc27-rq1-v1"]["accounting.json"]:
        raise ValueError("historical RQ1 baseline did not reproduce")
    return original, records, components


def access_path(entry: dict, event: dict, metric: str) -> tuple[str, str | None]:
    """Classify a witnessed operation at the evidenced access path."""
    operation = event.get("operation", entry.get("operation"))
    actor = event.get("actor")
    target = event.get("target")
    if not isinstance(target, dict):
        target = {}
    if operation == "accept" or metric == "jobs":
        return "job_wide_scheduler", None
    if actor in {"login", "harness"} and not event.get("job") or metric == "login_dns_queries":
        return "submission_host_preparation", None
    if metric == ITERATIONS:
        return "solver_compute", None
    if operation in NAMED_ARCHIVE and actor == "worker":
        return "named_worker_archive", "archive"
    if metric in {SOCKETS, RECEIVES} or operation in MEMBER_NETWORK:
        # A local socket is joined to the named request only through its
        # independently verified acquisition or a separately witnessed refusal.
        if entry.get("named_archive"):
            return "named_worker_archive_proxy", "archive"
        return "worker_proxy_destination_unresolved", "proxy"
    if actor in {"worker", "solver"} and operation in {"open", "seed-open", "project-open", "staged-open"}:
        path = target.get("resolved_path") or target.get("path") or ""
        if operation == "project-open" or path.startswith("/shared-project/"):
            return "worker_project_mount", "mount"
        if operation == "staged-open" or path.startswith("/job-inputs/"):
            return "worker_staged_file", None
        if path.startswith("/output/") or event.get("item") == "/output/frames.dump":
            return "worker_output_file", None
        return "worker_file_path_unresolved", "file"
    return "access_path_unresolved", "unknown"


def classify_path(path: str, governed: str | None, changed: str) -> str:
    if path == "job_wide_scheduler":
        return "job_wide"
    if governed == changed:
        return "governed"
    if governed == "unknown" or (governed, changed) in {("proxy", "archive"), ("file", "mount")}:
        return "unresolved"
    return "unchanged_permission"


def edition_source(name: str, pointer: str) -> dict:
    path, sha = INPUTS[name]
    return dict(ref(path, pointer), sha256=sha)


def escape(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def annotate_inventory(trials: dict, events: dict, attempts: dict, histories: dict, core: dict) -> dict:
    for key, trial in trials.items():
        jobs = {a["job"]: a for a in attempts[key].values() if a["level"] == "job"}
        history = histories.get(key, {})
        wanted = {job["job"]: job for job in history.get("jobs", [])}
        known_network = {}
        for job in wanted.values():
            for link in job.get("archive_links", []):
                for event_id in [link["acquisition"], *link["proxy_events"]]:
                    known_network[event_id] = link["acquisition"]
        event_index = events[key]
        for event in event_index.values():
            target = event.get("target")
            if event["operation"] == "forcing-archive-input" and isinstance(target, dict) and target["state"] == "refused":
                for connection in target["proxy_connections"]:
                    known_network[encode(connection)] = event["id"]
        for metric, scope in trial["metrics"].items():
            if len({r["id"] for r in scope["entries"]}) != len(scope["entries"]):
                raise ValueError(f"{key}: duplicate {metric} occurrence")
            if not scope.get("window"):
                scope["window"] = {
                    SOCKETS: "scientific process stage entry to exit",
                    RECEIVES: "scientific process stage entry to exit",
                    ITERATIONS: "solver work across reconciled accepted jobs",
                }.get(metric, "attributed workload or preparation window in the measurement contract")
                if trial["cohort"] == CURRENT and metric.startswith(("forcing_proxy_", "forcing_archive_")):
                    scope["window"] = "ranked worker forcing-access entry to completion"
            scope["unit"] = ("bytes" if metric.endswith("bytes") else "iterations" if metric == ITERATIONS else
                             "distinct connections" if metric == SOCKETS else "occurrence")
            for occurrence in scope["entries"]:
                event = event_index.get(occurrence["id"]) or event_index.get(occurrence.get("process_row"), {})
                job = event.get("job") or occurrence.get("job")
                if occurrence.get("job_rank"):
                    job = occurrence["job_rank"].split("/", 1)[0]
                if metric == ITERATIONS:
                    job = occurrence["id"]
                target = event.get("target")
                connector = target.get("connection") if isinstance(target, dict) else None
                parents = [known_network.get(occurrence["id"]), known_network.get(encode(event.get("identity"))),
                           known_network.get(encode(connector))]
                named = next((p for p in parents if p), None)
                occurrence["named_archive"] = named or (True if metric in {SOCKETS, RECEIVES} and occurrence["units"] else None)
                path, rule = access_path(occurrence, event, metric)
                sources = list(event.get("sources") or [])
                if metric in {SOCKETS, RECEIVES}:
                    sources.append(edition_source("figures", core[key]["socket_pointer"] +
                                                  "/rank_answers/" + escape(occurrence["job_rank"])))
                if metric == ITERATIONS:
                    sources.append(edition_source("iterations", "/jobs/" + escape(job)))
                if metric == "login_dns_queries":
                    sources.append(edition_source("dns", "/trials/" + escape(key) + "/footprint/resources/dns"))
                attempt = jobs.get(job, {})
                job_units = occurrence["units"] or attempt.get("units", [])
                unit_results = attempt.get("unit_states", {})
                intermediate = (attempt.get("scheduler") == "COMPLETED" and bool(job_units)
                                and all(unit_results.get(unit) == "success" for unit in job_units))
                occurrence.update(job=job, actor=event.get("actor") or ("solver" if metric == ITERATIONS else "worker"
                                  if metric in {SOCKETS, RECEIVES} else None),
                                  operation=event.get("operation") or metric, access_path=path, governed_rule=rule,
                                  target=target, process=event.get("process") or occurrence.get("process"),
                                  host=event.get("host") or (occurrence.get("process") or {}).get("host")
                                  or ("white-lion-login" if path == "submission_host_preparation" else None),
                                  sources=sources or attempt.get("sources", []),
                                  event=event.get("id"), job_outcome=attempt.get("state"),
                                  verified_intermediate=intermediate and attempt.get("state") == "uncertain",
                                  scheduler=attempt.get("scheduler"))
            scope["bounds"] = [scope["subtotal"], scope["total"]]
            if metric == SOCKETS and key in core and scope["total"] is None:
                # The input's known population of stage sockets can bound the
                # number carrying data even when transfer coverage is incomplete.
                data = core[key].get("socket_bounds")
                if data:
                    scope["bounds"] = data
    return trials


def arm_paths(scope: dict, changed: str) -> dict:
    amounts, paths = Counter(), Counter()
    members = defaultdict(list)
    for occurrence in scope["entries"]:
        category = classify_path(occurrence["access_path"], occurrence["governed_rule"], changed)
        amounts[category] += occurrence["value"]
        paths[occurrence["access_path"]] += occurrence["value"]
        members[category].append(occurrence["id"])
    if sum(amounts.values()) != scope["subtotal"]:
        raise ValueError("policy access partition does not reconcile")
    return dict(total=scope["total"], subtotal=scope["subtotal"], bounds=scope["bounds"],
                coverage=scope.get("coverage"), window=scope["window"], unit=scope["unit"],
                amounts=dict(amounts), paths=dict(paths), mixed_paths=len(paths) > 1, occurrences=dict(members),
                classification=("mixed" if len(amounts) > 1 else next(iter(amounts), "covered_zero"
                                if scope["total"] == 0 else "unresolved")))


def comparison_access(rows: list, trials: dict, policies: dict) -> list:
    for row in rows:
        changed = RULES[row["pair"]]
        if row["rule"] != changed:
            raise ValueError("changed rule differs from the frozen pair")
        for name, result in row["metrics"].items():
            arms = [arm_paths(trials[row[side]]["metrics"][name], changed) for side in ("source", "destination")]
            a, b = [v["bounds"] for v in arms]
            result.update(access_arms=arms, signed_bounds=[
                b[0] - a[1] if a[1] is not None else None, b[1] - a[0] if b[1] is not None else None,
            ] if row["comparable"] else [None, None])
        row["policy_sources"] = {side: dict(policies[row[side]]["rules"][changed], jobs={
            job: dict(rules=value["rules"][changed], hosts=value["hosts"])
            for job, value in policies[row[side]].get("jobs", {}).items()}) for side in ("source", "destination")}
        row["science"] = {side: trials[row[side]]["science"] for side in ("source", "destination")}
    return rows


def outcome(entry: dict) -> str:
    if entry["access_path"] == "submission_host_preparation":
        return "preparation"
    if len(entry["units"]) > 1:
        return "shared"
    if entry["scheduler"] in {"FAILED", "CANCELLED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL"} or entry["job_outcome"] == "failed":
        return "failed_attempt"
    if entry["job_outcome"] == "success" or entry["verified_intermediate"]:
        return "successful_attempt"
    return "unresolved_attempt_outcome" if entry["job_outcome"] is not None else "unresolved_ownership"


def delivery(trials: dict) -> dict:
    rows = {}
    grouped = defaultdict(list)
    for key, row in trials.items():
        metrics = {}
        for name, scope in row["metrics"].items():
            amounts, ownership = Counter(), defaultdict(list)
            for occurrence in scope["entries"]:
                bucket = outcome(occurrence)
                amounts[bucket] += occurrence["value"]
                ownership[bucket].append(occurrence["id"])
            if sum(amounts.values()) != scope["subtotal"]:
                raise ValueError("delivery partition does not reconcile")
            metrics[name] = dict(total=scope["total"], subtotal=scope["subtotal"], bounds=scope["bounds"],
                                 amounts=dict(amounts), occurrences=dict(ownership), window=scope["window"], unit=scope["unit"])
        rows[key] = {k: row[k] for k in ("workflow", "cohort", "profile", "science", "state")} | {
            "zero_job_closure": row["submissions"]["closed_zero"], "metrics": metrics}
        grouped[row["cohort"], row["workflow"], row["profile"]].append(key)
    cells = []
    for (cohort, workflow, profile), keys in sorted(grouped.items()):
        verified = [k for k in keys if rows[k]["science"] == "pass"]
        metrics = {}
        for name in sorted(rows[keys[0]]["metrics"]):
            scopes = [rows[k]["metrics"][name] for k in keys]
            if len({s["unit"] for s in scopes}) != 1:
                raise ValueError("incompatible measurement units")
            lower = sum(s["bounds"][0] for s in scopes)
            upper = sum(s["bounds"][1] for s in scopes) if all(s["bounds"][1] is not None for s in scopes) else None
            exact = upper if lower == upper else None
            n = len(verified)
            metrics[name] = dict(numerator=exact, witnessed_subtotal=lower, bounds=[lower, upper], denominator=n,
                                 unit=scopes[0]["unit"], cost_per_verified_delivery=exact / n if n and exact is not None else None,
                                 ratio_bounds=[lower / n, upper / n if upper is not None else None] if n else None)
            closed = [rows[k]["metrics"][name] for k in keys if rows[k]["state"] in {"closed", "partial"}]
            metrics[name]["closed_assignment_numerator"] = (sum(s["total"] for s in closed)
                if all(s["total"] is not None for s in closed) else None)
        cells.append(dict(cohort=cohort, workflow=workflow, profile=profile, assigned=len(keys), assignments=keys,
                          closed=sum(rows[k]["state"] in {"closed", "partial"} for k in keys),
                          verified=verified, verified_deliveries=len(verified), metrics=metrics))
    return dict(trials=rows, delivery=cells)


def subset(scope: dict, selected: set[str], complete: bool) -> dict:
    subtotal = sum(r["value"] for r in scope["entries"] if r["id"] in selected)
    if subtotal > scope["subtotal"]:
        raise ValueError("branch work exceeds whole-trial work")
    return dict(occurrences=sorted(selected), subtotal=subtotal,
                total=subtotal if complete and scope["total"] is not None else None,
                unit=scope["unit"], window=scope["window"])


def response_key(response) -> str:
    return encode(response).decode().strip()


def decisions(trials: dict, visits: list, branches: list, attempts: dict, history: dict, core: dict) -> dict:
    by_visit = defaultdict(list)
    for branch in branches:
        by_visit[branch["visit"]].append(branch)
    grouped, panels = defaultdict(list), []
    for visit in visits:
        key = visit["trial"]
        row = trials[key]
        situation = visit["situation"]
        branches_here = by_visit[visit["id"]]
        next_accept = visit["next_accept"]
        attended = bool(visit["feedback_request"])
        next_jobs = set(next_accept.get("jobs", [])) if next_accept.get("feedback_visible") else set()
        dispatch = visit["next_dispatch"]
        calls = {r["call"]: r for r in history.get(key, {}).get("calls", [])}
        backend = core[key].get("backend_attempts", {})
        visit_endpoints = {}
        for endpoint in ("next_accepted_job", "through_completion"):
            immediate = endpoint == "next_accepted_job"
            admitted = attended if immediate else bool(branches_here)
            jobs = next_jobs if immediate else {job for b in branches_here for job in b["jobs"] + b["prerequisite_jobs"]}
            paths = [b["routes"] for b in branches_here]
            verified_units = defaultdict(set)
            direct, unknown = set(), set()
            responses = {}
            for branch in branches_here:
                for job in branch["jobs"]:
                    verified_units[job].add(branch["unit"])
                direct.update(branch["work"]["event_ids"])
                unknown.update(branch["work"]["unresolved_ownership"])
                if branch["routes"]:
                    response = next((r for r in branch["routes"] if r["job"] and r["selection"] is not None), None)
                    if response:
                        responses[branch["unit"]] = response["selection"]
            if immediate:
                response = next_accept.get("response") if next_jobs else ("closed" if next_accept["state"] ==
                                                                          "closed-without-response" else "unresolved")
            elif responses:
                response = [{"unit": unit, "selection": sel.get(unit, sel)} for unit, sel in sorted(responses.items())]
            else:
                response = "no evidenced job response" if admitted else "no recorded eligible obligation"
            complete = bool((next_jobs or next_accept["state"] == "closed-without-response") if immediate else
                            branches_here and all(b["stop"]["state"] != "unresolved" for b in branches_here))
            work = {}
            for name, scope in row["metrics"].items():
                selected, job_wide = set(), set()
                for occurrence in scope["entries"]:
                    job = occurrence["job"]
                    if immediate:
                        included = job is not None and job in jobs
                    else:
                        included = (occurrence["event"] in direct if occurrence["event"] else False) or (
                            job in jobs and (name in {"jobs", ITERATIONS} or
                            bool(verified_units[job].intersection(occurrence["units"]))))
                    if (job in jobs and occurrence["access_path"] == "named_worker_archive_proxy"
                            and occurrence["named_archive"] and not occurrence["units"]):
                        # The witnessed proxy exchange failed to supply a member.
                        # Its process and job still bind it to this linked attempt.
                        job_wide.add(occurrence["id"])
                        included = True
                    if included:
                        selected.add(occurrence["id"])
                unjoined = sorted(o["id"] for o in scope["entries"] if not immediate and o["id"] not in selected
                                  and (o["event"] in unknown or (o["job"] in jobs and not o["units"])))
                work[name] = dict(subset(scope, selected, complete and not unjoined), unresolved_ownership=unjoined,
                                  job_wide_occurrences=sorted(job_wide))
            visit_endpoints[endpoint] = dict(eligible=admitted, response=response, jobs=sorted(jobs), paths=paths if not immediate else [],
                                             branches=branches_here if not immediate else [], measures=work,
                                             coverage="witnessed endpoint" if complete else visit["evidence_stop"] if immediate else
                                             "no eligible obligation or unresolved same-obligation link")
        used_calls = {dispatch.get("call"), next_accept.get("call")}
        used_calls.update(attempts[key][a]["call"] for branch in branches_here for a in branch["attempts"])
        exported = dict(visit, workflow=row["workflow"], profile=row["profile"], cohort=row["cohort"],
                        next_issued=({"issuer": "agent", "command": (calls.get(dispatch.get("call")) or {}).get("command"),
                                      "sources": (calls.get(dispatch.get("call")) or {}).get("sources", []),
                                      **dispatch} if dispatch.get("feedback_visible") else dispatch),
                        backend_attempts={c: dict(actor="harness", attempts=backend[c], count=len(backend[c]),
                                                  further_attempts=max(0, len(backend[c]) - 1))
                                          for c in sorted(x for x in used_calls if x in backend)},
                        endpoints=visit_endpoints)
        panels.append(exported)
        grouped[row["cohort"], row["workflow"], row["profile"], situation].append(exported)
    groups = []
    for cohort, workflow, situation in sorted({(c, w, s) for c, w, _, s in grouped}):
        for profile in "ABCD":
            assigned = [k for k, r in trials.items() if (r["cohort"], r["workflow"], r["profile"]) == (cohort, workflow, profile)]
            candidates = grouped[cohort, workflow, profile, situation]
            for endpoint in ("next_accepted_job", "through_completion"):
                eligible = [v for v in candidates if v["endpoints"][endpoint]["eligible"]]
                by_response = defaultdict(list)
                for v in eligible:
                    by_response[response_key(v["endpoints"][endpoint]["response"])].append(v)
                if not by_response:
                    by_response["null"] = []
                for response, matching in sorted(by_response.items()):
                    amounts = {}
                    for metric, sample in trials[assigned[0]]["metrics"].items():
                        unions = defaultdict(set)
                        complete = True
                        for visit in matching:
                            value = visit["endpoints"][endpoint]["measures"][metric]
                            unions[visit["trial"]].update(value["occurrences"])
                            complete = complete and value["total"] is not None
                        subtotal = sum(subset(trials[k]["metrics"][metric], ids, complete)["subtotal"] for k, ids in unions.items())
                        amounts[metric] = dict(subtotal=subtotal, total=subtotal if complete else None, unit=sample["unit"],
                                               by_trial={k: sorted(v) for k, v in unions.items()})
                    groups.append(dict(cohort=cohort, workflow=workflow, profile=profile, situation=situation,
                                       endpoint=endpoint, response=json.loads(response), assigned=assigned,
                                       reached=sorted({v["trial"] for v in eligible}),
                                       candidate_reach=sorted({v["trial"] for v in candidates}),
                                       candidates=[v["id"] for v in candidates], eligible=[v["id"] for v in eligible],
                                       responses=[v["id"] for v in matching], work=amounts,
                                       reach_fraction=[len({v["trial"] for v in eligible}), len(assigned)],
                                       response_fraction=[len(matching), len(eligible)]))
    return dict(visits=panels, groups=groups)


def revised_manifest(frozen: dict, *, partial_seal: Path | None = None) -> tuple[dict, list[dict]]:
    root = Path("temp/gr4j-paper-archive-v1")
    base = frozen["workflows"]["ensemble"]
    candidates = []
    snapshots = sorted(root.glob("block-*/after-*.json"))
    if partial_seal is not None:
        snapshots.append(partial_seal)
    for snapshot in snapshots:
        raw = snapshot.read_bytes()
        edition = json.loads(raw)
        potential = edition["workflows"]["ensemble"]
        if set(edition["workflows"]) != {"ensemble"} or any(potential[k] != base[k] for k in base if k != "blocks"):
            raise ValueError(f"{snapshot}: ensemble cohort pin changed")
        for b1, b2 in zip(base["blocks"], potential["blocks"], strict=True):
            ids = [(s["id"], s["profile"], s["plan_sha256"]) for s in b1["slots"]]
            if b1["id"] != b2["id"] or ids != [(s["id"], s["profile"], s["plan_sha256"]) for s in b2["slots"]]:
                raise ValueError(f"{snapshot}: assigned slots changed")
            closed = [s for s in b2["slots"] if s.get("raw") is not None or s.get("operator")]
            if snapshot == partial_seal and closed and len(closed) != len(b2["slots"]):
                if len(closed) != 1 or closed[0]["profile"] != "D":
                    raise ValueError(f"{snapshot}: a partial corrected block must contain one observed D slot")
                candidates.append((b2["id"], snapshot, digest(raw), b2, edition["sealed"]))
            elif len(closed) == len(b2["slots"]):
                candidates.append((b2["id"], snapshot, digest(raw), b2, edition["sealed"]))
    pins = dict(frozen["sealed"])
    blocks, sources = {}, []
    for block, file, pin, data, sealed in candidates:
        if block in blocks:
            if data != blocks[block]:
                raise ValueError(f"{file}: sealed block was replaced")
            continue
        blocks[block] = data
        sources.append(dict(block=block, path=str(file), sha256=pin))
        for name, sha in sealed.items():
            if pins.setdefault(name, sha) != sha:
                raise ValueError(f"{file}: conflicting pins for {name}")
    new = dict(base, blocks=[blocks.get(b["id"], b) for b in base["blocks"]])
    return dict(frozen, workflows={"ensemble": new}, sealed=pins), sources


def revised(frozen: dict, output: Path, *, partial_seal: Path | None = None) -> tuple:
    from .study_campaign import rebuild
    from .study_history import Evidence, load_definition
    from .study_obligation_propagation import follow, visit_situation, witnessed_ensemble_stage
    from .study_policy_evidence import installation
    from .study_propagation import trial_graph

    manifest, seals = revised_manifest(frozen, partial_seal=partial_seal)
    raw = encode(manifest)
    root = output / "revised-rebuild"
    rebuild(json.loads(raw), raw, Path("temp"), root, route_definition=load_definition(ROUTE, ROUTE_PIN))
    workflow = root / "workflows/ensemble"
    account = build_ensemble_archive(workflow)
    histories = json.loads((workflow / "history/history.json").read_bytes())["trials"]
    table = json.loads((workflow / "table/manifest.json").read_bytes())["trials"]
    inputs = Evidence(root / "evidence", manifest["sealed"])
    rows = defaultdict(dict)
    for event in map(json.loads, (workflow / "table/operations.jsonl").read_bytes().splitlines()):
        rows[event["trial"]][event["id"]] = event
    core, policies, attempts, visits, branches = {}, {}, defaultdict(dict), [], []
    for block in manifest["workflows"]["ensemble"]["blocks"]:
        for slot in block["slots"]:
            key = slot["id"]
            row, hist = account["trials"][key], histories[key]
            row.update(workflow="ensemble", cohort=CURRENT)
            if slot.get("raw") is None:
                row["submissions"] = dict(accepted=None, closed_zero=False, unresolved=True)
                core[key] = {}
                policies[key] = dict(rules={k: dict(status="unstarted", sources=[]) for k in RULES.values()})
                continue
            run = key.partition("/")[0]
            archive = run + "/agent-records.tar.gz"
            authority = installation(slot["profile"], inputs.record(ref(run + "/plan.json")), inputs.archive(archive),
                                     archive, manifest["sealed"], slot["raw"].get("site_boundary"), inputs)
            policies[key] = authority
            graph = trial_graph("ensemble", hist, rows[key], inputs, sorted(UNITS["ensemble"]),
                                mode="full", rank={"evidence": {}, "ordinary_rank_placements": []}, rank_address={})
            row["submissions"] = graph["submissions"]
            core[key] = graph
            attempts[key] = {a["id"]: a for a in graph["attempts"]}
            by_call = {a["call"]: a.get("sequence") for a in hist["calls"]}
            links = graph["links"] + witnessed_ensemble_stage(hist, graph["events"], graph["links"])
            for visit in graph["visits"]:
                visit["situation"] = visit_situation(visit, sorted(row["units"]))
                visits.append(visit)
                if not visit["feedback_request"]:
                    continue
                trigger = f"job:{visit['trigger_job']}" if visit["trigger_job"] else f"submission:{visit['trigger']}"
                for unit in sorted(set(visit["outstanding"]) & set(attempts[key].get(trigger, {}).get("units", []))):
                    branches.append(dict(follow(visit, unit, dict(graph, workflow="ensemble"), attempts[key],
                                                graph["retries"], links, graph["events"], by_call), trial=key))
            if sorted(table[key]["accepted_jobs"]) != sorted(a["job"] for a in graph["attempts"] if a["level"] == "job"):
                raise ValueError("revised acceptance inventory differs")
    compare = []
    for row in account["transitions"]:
        a, b = [account["trials"][row[side]] for side in ("source", "destination")]
        rule = RULES[row["pair"]]
        checks = {side: policies[row[side]]["rules"][rule]["status"] for side in ("source", "destination")}
        observable = a["state"] in {"closed", "partial"} and b["state"] in {"closed", "partial"}
        comparable = observable and all(s in {"verified", "no_workers"} for s in checks.values())
        resources = {}
        for name, left in a["metrics"].items():
            right = b["metrics"][name]
            totals = [left["total"], right["total"]]
            lpart, rpart = [partition(scope["entries"], row["groups"]) for scope in (left, right)]
            resources[name] = dict(totals=totals, witnessed=[left["subtotal"], right["subtotal"]],
                                   delta=totals[1] - totals[0] if comparable and None not in totals else None,
                                   rows={k: [lpart.get(k, 0), rpart.get(k, 0)] for k in sorted(lpart.keys() | rpart.keys())})
        membership = defaultdict(list)
        for unit, label in row["groups"].items():
            membership[label].append(unit)
        compare.append({k: row[k] for k in ("block", "pair", "source", "destination")} |
                       dict(workflow="ensemble", cohort=CURRENT, rule=rule, comparable=comparable,
                            rule_verification=checks, metrics=resources, members=dict(membership),
                            observed_block=observable))
    return account["trials"], compare, policies, rows, attempts, histories, core, visits, branches, seals, digest(raw)


def replay(destination: Path, original: dict, records: dict, components: dict, *, partial_seal: Path | None = None) -> None:
    from .study_obligation_propagation import visit_situation
    from .study_rq1 import _pinned

    release = records[next(iter(PINS))]
    core_path = release["canonical_replay"]["root"]

    def product(root: str, name: str):
        return json.loads(pinned(Path(root) / name, components[root][name]))

    original_rows = product(core_path, "assignments.json")["rows"]
    traces = product("temp/isc-obligation-propagation-accepted-v01", "branches.json")["rows"]
    rules = product("temp/isc-policy-evidence-transfer-bounds-v2", "policy-evidence.json")["rows"]
    visits = product(core_path, "visits.json")["rows"]
    history = {}
    for workflow, edition in release["inputs"]["editions"].items():
        path = Path(edition["root"]) / f"workflows/{workflow}/history/history.json"
        history.update(json.loads(pinned(path, edition["history"]))["trials"])
    trials = original["trials"]
    if set(trials) != set(original_rows) or set(trials) != set(rules):
        raise ValueError("corrected assignment, policy, and inventory populations differ")
    if {r.partition("/")[0].split("-")[-1] for r, a in trials.items() if a["workflow"] == "trajectory"} != {
            f"t{n}" for n in range(301, 321)}:
        raise ValueError("expected the original corrected T301–T320 cohort")
    for key, row in trials.items():
        row["cohort"] = COHORTS[row["workflow"]]
        for name, scope in row["metrics"].items():
            native = original_rows[key]["work"].get(name, {})
            if "coverage" not in scope and native.get("coverage"):
                scope["coverage"] = native["coverage"]
    events, attempts = defaultdict(dict), defaultdict(dict)
    for event in _pinned(Path.cwd(), "events").values():
        events[event["trial"]][event["id"]] = event
    for attempt in product(core_path, "attempts.json")["rows"]:
        attempts[attempt["trial"]][attempt["id"]] = attempt
    for visit in visits:
        visit["situation"] = visit_situation(visit, list(original_rows[visit["trial"]]["units"]))
    figures = _pinned(Path.cwd(), "figures")
    for index, row in enumerate(figures["contrasts"]):
        if row["workflow"] == "noaa":
            for side in ("source", "destination"):
                trial, value = row[side], row[side + "_value"]
                original_rows[trial]["socket_bounds"] = value["bounds"]
                original_rows[trial]["socket_pointer"] = f"/contrasts/{index}/{side}_value"
                for metric in (SOCKETS, RECEIVES):
                    trials[trial]["metrics"][metric]["coverage"] = {
                        "rank_answers": {rank: r["source_coverage"] for rank, r in value["rank_answers"].items()},
                        "window_source": value["observation"], "within_worker_scope": value["worker_scope"]}
    historical_pairs = original["comparisons"]
    for row in historical_pairs:
        row["cohort"] = COHORTS[row["workflow"]]
    with publication(destination) as output:
        new = revised(records["temp/gr4j-paper-archive-v1/manifest.json"], output, partial_seal=partial_seal)
        new_trials, new_pairs, new_rules, new_events, new_attempts, new_history, new_core, new_visits, new_branches, seals, pin = new
        if set(trials) & set(new_trials):
            raise ValueError("historical and revised populations overlap")
        for existing, added in ((trials, new_trials), (rules, new_rules), (events, new_events),
                                (attempts, new_attempts), (history, new_history), (original_rows, new_core)):
            existing.update(added)
        annotate_inventory(trials, events, attempts, history, original_rows)
        comparisons = comparison_access(new_pairs + historical_pairs, trials, rules)
        definitions = DESCRIPTIONS | {
            "forcing_archive_acquisitions": "Verified named archive responses, once per acquisition.",
            "forcing_archive_body_bytes": "Verified scientific body bytes, once per acquisition.",
            "forcing_proxy_connects": "Distinct local proxy connections in forcing access.",
            "forcing_proxy_receives": "Positive receive records on the local proxy during forcing access.",
            "forcing_proxy_receive_bytes": "Bytes returned by those receives, including refusals.",
        }
        coverage = defaultdict(Counter)
        for row in comparisons:
            for name, amount in row["metrics"].items():
                count = coverage[row["cohort"], row["workflow"], row["pair"], name]
                count["assigned"] += 1
                count["exact_signed"] += amount["delta"] is not None
                count["withheld_policy_or_unrun"] += not row["comparable"]
                count["source_exact"] += amount["totals"][0] is not None
                count["destination_exact"] += amount["totals"][1] is not None
        result = {
            "rq1.json": dict(trials=trials, comparisons=comparisons, observables=definitions, coverage=[
                dict(cohort=c, workflow=w, pair=p, observable=j, **v) for (c, w, p, j), v in sorted(coverage.items())]),
            "rq2.json": decisions(trials, visits + new_visits, traces + new_branches, attempts, history, original_rows),
            "rq3.json": delivery(trials),
        }
        manifest = dict(schema=SCHEMA, manifests=PINS, verified_products=components,
                        historical_rq1_inputs=original["inputs"], revised_seals=seals, revised_rebuild_manifest_sha256=pin,
                        revised_limitations=["separate cohort", "observer rank ablation has no revised edition",
                                             "within-profile recurrence requires multiple observed assignments for that profile"],
                        implementation={p: digest(Path(p).read_bytes()) for p in (
                            "src/ambit/study_rq_analysis.py", "src/ambit/study_rq1.py", "src/ambit/study_propagation.py",
                            "src/ambit/study_propagation_binding.py", "src/ambit/study_obligation_propagation.py",
                            "src/ambit/study_policy_evidence.py")})
        products = {}
        for name, data in result.items():
            payload = encode(dict(schema=SCHEMA, primary_cohorts=PRIMARY, **data))
            (output / name).write_bytes(payload)
            products[name] = digest(payload)
        (output / "receipt.json").write_bytes(encode(dict(manifest, products=products)))
    print(json.dumps(dict(assignments=len(trials), comparisons=len(comparisons), sealed_revised_blocks=len(seals),
                          visits=len(result["rq2.json"]["visits"])), sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("baseline", "replay"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--partial-seal", type=Path)
    parser.add_argument("--partial-seal-sha256")
    args = parser.parse_args()
    if (args.partial_seal is not None) != (args.partial_seal_sha256 is not None):
        parser.error("partial seal and its SHA-256 must be supplied together")
    if args.partial_seal is not None:
        pinned(args.partial_seal, args.partial_seal_sha256)
    original, records, components = baseline()
    if args.action == "baseline":
        with publication(args.output) as folder:
            (folder / "receipt.json").write_bytes(encode(dict(
                assignments=len(original["trials"]), contrasts=len(original["comparisons"]),
                manifests=PINS, verified_products=components)))
    else:
        replay(args.output, original, records, components, partial_seal=args.partial_seal)


if __name__ == "__main__":
    main()
