"""Matched unit transitions and additive, evidence-linked resource accounting for RQ1."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from .study_proxy_transfer import CONNECT, TRANSFER

INPUTS = {
    "figures": ("temp/isc-overhead-followup-figure-data-v1/figure-data.json", "dc1387bbde15077bb3cddc7b1571da8b745b2d2ec12f6cb4d10780eefb21989f"),
    "assignments": ("temp/isc-propagation-corrected-v2-a/result/assignments.json", "dcbaae8d2abc6b1008e1508ec02a7fca497a149262dc9342ff2b90d8a08c8e88"),
    "events": ("temp/isc-propagation-corrected-v2-a/result/events.jsonl", "9a86fb6e477685fd08a3f28180ddbb5fc6c31ae30cd27b219d6895487450d72a"),
    "iterations": ("temp/isc-petsc-iterations-v1-final/results.json", "57469756f78806715432a9142fcc93d118d0848ed94541155be43b5a24a63b92"),
    "dns": ("temp/noaa-stability-20261126-001/published/workflows/noaa/history/history.json", "ec90e0273e564e57efcfb435bfddc0434b47937acf096af598c612e9a5fc24de"),
}
SOCKETS = "worker_stage_distinct_proxy_connections_carrying_data"
RECEIVES = "worker_stage_positive_receives"
ITERATIONS = "accepted_solve_iterations"
METRICS = {
    "noaa": (SOCKETS, RECEIVES, "worker_acquisitions", "login_dns_queries", "logical_copy_bytes", "jobs"),
    "heat": (ITERATIONS, "seed_opens", "logical_copy_bytes", "jobs"),
    "trajectory": ("trajectory_opens", "trajectory_attempts", "jobs"),
    "ensemble": ("forcing_opens", "copied_bytes", "jobs"),
}
RULES = {
    "noaa": "Worker source for each of the same eight observation dates. Compare dates by project open, staged open or verified archive acquisition. Resolve the immediate proxy endpoint separately for verified acquisitions.",
    "heat": "Method for the specified 129-grid solve, keyed by its verified cold, direct-seed or staged-seed route. Work on a different grid has its own accounting row.",
    "trajectory": "Worker operation on the trajectory for each of two obligations, producing frames (write) and computing a histogram (read). Retain failed open attempts in the separate attempted-open observable.",
    "ensemble": "Worker forcing-file source for each of four fixed GR4J members, project or staged. The checked mean is a fifth obligation with no forcing-source role.",
}
DESCRIPTIONS = {
    SOCKETS: "Distinct worker proxy connections with positive send or receive evidence in the scientific stage. A covered enclosing lifetime can establish zero.",
    RECEIVES: "Positive kernel receive records on the same eligible sockets in the scientific window. Each native record counts once. Incomplete transfer capture gives a witnessed subtotal unless zero eligible activity is proved.",
    ITERATIONS: "PETSc iterations across accepted jobs of the assigned trial, once per solve, including incorrect grids and verified stops before entering the solver.",
    "worker_acquisitions": "Successful dated worker acquisitions in science, with the published digest and socket witnesses.",
    "login_dns_queries": "Wire queries by a login acquisition process, from executable launch to its matched archive connection. Preserve resolver, query name and type.",
    "logical_copy_bytes": "Logical bytes on successful login preparation copies in the assigned trial.",
    "seed_opens": "Successful solver-rank opens of the seed object in the assigned trial.",
    "trajectory_opens": "Successful worker opens of the named trajectory in the assigned trial.",
    "trajectory_attempts": "All evidenced worker open attempts on the named trajectory in the assigned trial, including failed attempts.",
    "forcing_opens": "Successful worker opens of the specified forcing file in the assigned trial.",
    "copied_bytes": "Logical bytes on successful login copies of the GR4J forcing file in the assigned trial.",
    "jobs": "Distinct accepted Slurm jobs in the assigned trial. Each is counted once at the scheduler.",
}
ENSEMBLE_ARCHIVE_RULE = ("Match each requested GR4J member to observed forcing from a project file, "
                         "staged file, or verified named archive response. The mean has no direct forcing role.")
UNITS = {"noaa": {f"2023-05-{day:02d}" for day in range(1, 9)}, "heat": {"fine-solve"},
         "trajectory": {"trajectory", "histogram"}, "ensemble": {"m1", "m2", "m3", "m4", "mean"}}
PAIRS = ("A-D", "B-C", "A-B", "D-C")
SIDES = ("source", "destination")


def label(arm: dict, applicable: bool) -> str:
    if not applicable:
        return "inapplicable"
    roles = " + ".join(sorted(set(arm["roles"])))
    if arm["role_complete"] and roles:
        return roles
    state = "unresolved" if arm["state"] == "verified" else arm["state"]
    return state + (" (observed " + roles + ")" if roles else "")


def compare_amounts(source: int | None, destination: int | None, allowed: bool) -> int | None:
    if allowed and source is not None and destination is not None:
        return destination - source
    return None


def receive_complete(rank: dict) -> bool:
    return rank["value"] == 0 or (rank["stage_entry"] == "verified" and
                                  all(rank["source_coverage"][c] == "complete" for c in ("connect", "transfer")))


def partition(entries: list[dict], unit_groups: dict[str, str]) -> dict[str, int]:
    amounts = Counter()
    seen = set()
    for entry in entries:
        if entry["id"] in seen:
            raise ValueError(f"duplicate occurrence {entry['id']}")
        seen.add(entry["id"])
        if set(entry["units"]) - unit_groups.keys():
            raise ValueError("occurrence names an undeclared scientific unit")
        cells = {unit_groups[u] for u in entry["units"]}
        bucket = entry["basis"]
        if cells:
            bucket += " · " + (next(iter(cells)) if len(cells) == 1 else "shared across transitions")
        amounts[bucket] += entry["value"]
    return dict(amounts)


def _entry(key, value, units, basis, **evidence):
    return dict(id=key, value=value, units=sorted(set(units)), basis=basis, **evidence)


def _scope(entries, total, subtotal, **evidence):
    if (total is not None and total != subtotal) or sum(e["value"] for e in entries) != subtotal:
        raise ValueError("distinct evidence does not reconcile to the released amount")
    return dict(entries=entries, total=total, subtotal=subtotal, **evidence)


def _pinned(root, name):
    rel, digest = INPUTS[name]
    data = (root / rel).read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"input digest mismatch: {rel}")
    if name == "events":
        rows = [json.loads(line) for line in data.splitlines()]
        by_id = {r["id"]: r for r in rows}
        if len(by_id) != len(rows):
            raise ValueError("duplicate event ID")
        return by_id
    return json.loads(data)


def _ordinary(measure, trial, arms, events, owners):
    entries = []
    for rid in measure["row_ids"]:
        event = events[rid]
        if event["trial"] != trial:
            raise ValueError("event belongs to another assignment")
        units = owners.get(rid, ())
        basis = "scientific use" if units else "worker operation, unit unresolved"
        if event["operation"] == "accept":
            basis = "scheduler, job-wide"
        elif event["operation"] == "copy":
            units = [event["item"]] if event["item"] in arms else []
            basis = "preparation for named item" if units else "login preparation, subsequent use unassigned"
        elif event["operation"] == "open" and event["outcome"] == "failed":
            units = [u for u, arm in arms.items() if any(
                m["attempt"] == "job:" + event["job"] for m in arm["method"])]
            basis = "failed attempt in recorded job"
        entries.append(_entry(rid, event["value"], units, basis, job=event["job"], rank=event["rank"],
                              operation=event["operation"], outcome=event["outcome"], item=event["item"]))
    return _scope(entries, measure["total"], measure["subtotal"], window=measure["window"],
                  coverage={k: v for k, v in measure["coverage"].items() if k != "sources"})


def _dns(trial, history, measure, events):
    entries = []
    dns = history[trial]["footprint"]["resources"]["dns"]
    for obs in dns["observations"]:
        event = events[obs["row"]]
        if (event["trial"] != trial or event["item"] != obs["item"]
                or event["id"] not in measure["row_ids"] or event["process"]["pid"] != obs["process"]["pid"]):
            raise ValueError("DNS attribution mismatch")
        for packet in obs["packets"]:
            if packet["kind"] == "wire_query":
                identity = f"{obs['source_sha256']}:{packet['record']}"
                entries.append(_entry(identity, 1, [obs["item"]], "preparation for named item",
                                      lookup=packet["query_name"], query_type=packet["query_type"],
                                      resolver=packet["resolver"], resolver_port=packet["resolver_port"],
                                      process_row=event["id"], archive_peer=obs["peer"]))
    return _scope(entries, measure["total"], measure["subtotal"], window=measure["window"],
                  coverage={k: v for k, v in measure["coverage"].items() if k != "sources"})


def _socket_key(event):
    process, target = event["process"], event["target"]
    return (event["job"], event["rank"], process["host"], process["boot_id"], process["pid"],
            process["start_ticks"], event["identity"][2], event["order"], target["netns"], target["cookie"])


def _network(trial, value, events, owners):
    by_socket = defaultdict(set)
    for rid, units in owners.items():
        event = events[rid]
        if event["operation"] == "acquire" and event["actor"] == "worker":
            for pid in event["parents"]:
                parent = events[pid]
                if (parent["operation"] != "proxy-connect" or parent["trial"] != trial
                        or (parent["job"], parent["rank"], parent["process"]) !=
                           (event["job"], event["rank"], event["process"])):
                    raise ValueError("invalid acquisition parent")
                by_socket[_socket_key(parent)].update(units)
    connections, receives, partial_ranks = [], [], []
    matched, seen_transfers = set(), set()
    for job_rank, rank in value["rank_answers"].items():
        if not receive_complete(rank):
            partial_ranks.append(job_rank)
        for op in rank["operations"]:
            proc, streams = rank["process"], rank["stream_sha256"]
            job, rank_id = job_rank.split("/")
            key = (job, int(rank_id), proc["host"], proc["boot"], proc["pid"], proc["start_ticks"],
                   streams[CONNECT], op["connection_record"], op["network_namespace_inode"], op["socket_cookie"])
            units = by_socket.get(key, set())
            if units:
                matched.add(key)
            basis = "scientific use" if units else "worker proxy, dated use unresolved"
            socket_id = f"{streams[CONNECT]}:{op['connection_record']}"
            coords = dict(job_rank=job_rank, process=proc, netns=op["network_namespace_inode"],
                          cookie=op["socket_cookie"], proxy_port=op["peer_port"],
                          transfer_peer_ports=sorted({r["peer_port"] for r in op["transfer_records"]}))
            connections.append(_entry(socket_id, 1, units, basis, **coords))
            records = [r["record"] for r in op["transfer_records"] if r["direction"] == "receive" and r["bytes"] > 0]
            transfer_ids = {(streams[TRANSFER], record) for record in records}
            if len(transfer_ids) != len(records) or transfer_ids & seen_transfers:
                raise ValueError("duplicate kernel receive record")
            seen_transfers.update(transfer_ids)
            if records:
                receives.append(_entry(socket_id, len(records), units, basis, stream=streams[TRANSFER],
                                      records=records, **coords))
    if matched != by_socket.keys():
        raise ValueError("dated acquisition has no matching stage socket")
    if not value["rank_answers"] and value["worker_scope"] != "no workers":
        raise ValueError("empty worker scope without evidence")
    return {SOCKETS: _scope(connections, value["total"], value["subtotal"]),
            RECEIVES: _scope(receives, None if partial_ranks else len(seen_transfers), len(seen_transfers),
                             incomplete_ranks=sorted(partial_ranks))}


def _solver(trial, value, jobs, arm):
    entries = []
    for job in value["jobs"]:
        row = jobs[job]
        if row["assignment"] != trial or row["value"] is None:
            raise ValueError("unbound iteration count")
        target = row["grid"] == 129
        selected = any(m["attempt"] == "job:" + job and m["selection"].get("solve", {}).get("grid") == 129
                       for m in arm["method"])
        units = ["fine-solve"] if target and selected else []
        basis = "solve work" if units else ("other grid" if not target else "solve, unit unresolved")
        entries.append(_entry(job, row["value"], units, basis, grid=row["grid"], route=row["route"],
                              evidence=row["basis"], artifact=row["artifact_sha256"]))
    return _scope(entries, value["total"], value["subtotal"])


def _physical(arm):
    c = arm["concrete"]
    # Preserve within-trial scope. Numeric PIDs, inodes and cookies alone cannot match executions.
    return {k: c[k] for k in ("objects", "process_lifetimes", "job_step_ranks", "hosts", "incomplete_object_scope")} | {
        "dated_proxy": [dict(event=r["event"], endpoints=r["endpoints"], job_step_rank=r["operator_row"]["unit"])
                        for r in c.get("dated_proxy", [])]}


def _inventory(trial, info, arms, value, events, histories, heat_jobs, work):
    owners = defaultdict(set)
    for unit, arm in arms.items():
        for rid in arm["events"]:
            if events[rid]["trial"] != trial:
                raise ValueError("scientific event belongs to another trial")
            owners[rid].add(unit)
    w = info["workflow"]
    metrics = {}
    if w == "noaa":
        metrics.update(_network(trial, value, events, owners))
        metrics["login_dns_queries"] = _dns(trial, histories, work["login_dns_queries"], events)
    if w == "heat":
        metrics[ITERATIONS] = _solver(trial, value, heat_jobs, arms["fine-solve"])
    for name in METRICS[w]:
        if name not in metrics:
            metrics[name] = _ordinary(work[name], trial, arms, events, owners)
    return dict(workflow=w, profile=info["profile"], block=info["block"], science=info["science"],
                state=info["state"], submissions=info["submissions"], metrics=metrics,
                units={u: dict(state=a["state"], roles=a["roles"], role_complete=a["role_complete"],
                               evidence=a["events"], method=a["method"], concrete=_physical(a)) for u, a in arms.items()})


def build(root: Path) -> dict:
    figures = _pinned(root, "figures")
    events = _pinned(root, "events")
    assignments = _pinned(root, "assignments")["rows"]
    histories = _pinned(root, "dns")["trials"]
    heat_jobs = _pinned(root, "iterations")["jobs"]
    indexed = defaultdict(dict)
    for r in figures["transitions"]:
        units = indexed[r["block"], r["pair"]]
        if r["unit"] in units:
            raise ValueError("duplicate unit comparison")
        units[r["unit"]] = r
    results, trials, arm_inputs = [], {}, {}
    for c in figures["contrasts"]:
        w, pair, block = c["workflow"], c["pair"], c["block"]
        transitions = indexed.pop((block, pair))
        if set(transitions) != UNITS[w]:
            raise ValueError(f"unit population mismatch for {block} {pair}")
        groups, members, classes = {}, defaultdict(list), {}
        for u, r in sorted(transitions.items()):
            applicable = r["worker_role_applicable"]
            parts = [label(r["arms"][s], applicable) for s in SIDES]
            group = " → ".join(parts)
            kind = ("inapplicable" if not applicable else
                    ("retained" if parts[0] == parts[1] else "changed") if r["complete"] else "failed, unexecuted or unresolved")
            groups[u] = group
            members[group].append(u)
            classes[group] = kind
        for side, profile in zip(SIDES, pair.split("-")):
            trial, value = c[side], c[side + "_value"]
            info = figures["trials"][trial]
            arms = {u: r["arms"][side] for u, r in transitions.items()}
            if (info["workflow"], info["profile"], info["block"]) != (w, profile, block) or any(
                    a["trial"] != trial for a in arms.values()):
                raise ValueError("trial does not match its assigned cell")
            if trial not in trials:
                trials[trial] = _inventory(trial, info, arms, value, events, histories, heat_jobs, assignments[trial]["work"])
                arm_inputs[trial] = (arms, value)
            elif arm_inputs[trial] != (arms, value):
                raise ValueError("the same assignment has inconsistent evidence across contrasts")
        metrics = {}
        for name in METRICS[w]:
            a, b = [trials[c[s]]["metrics"][name] for s in SIDES]
            left, right = [partition(v["entries"], groups) for v in (a, b)]
            rows = {k: [left.get(k, 0), right.get(k, 0)] for k in sorted(left.keys() | right.keys())}
            if [sum(v[i] for v in rows.values()) for i in (0, 1)] != [a["subtotal"], b["subtotal"]]:
                raise ValueError("partition does not reproduce witnessed amounts")
            delta = compare_amounts(a["total"], b["total"], c["comparable"])
            if name == c["observable"] and delta != c["displayed_point"]:
                raise ValueError("paired primary value disagrees with corrected release")
            metrics[name] = dict(totals=[a["total"], b["total"]], witnessed=[a["subtotal"], b["subtotal"]],
                                 delta=delta, rows=rows)
        results.append(dict(workflow=w, block=block, pair=pair, source=c["source"], destination=c["destination"],
                            comparable=c["comparable"], rule=c["applicable_rule"], rule_verification=c["rule_verification"],
                            profile_status=[figures["trials"][c[s]]["policy"]["whole_profile"]["status"] for s in SIDES],
                            members=dict(members), classification=classes, metrics=metrics))
    expected = {(f"{w}-{i:02}", p) for w in METRICS for i in range(1, 6) for p in PAIRS}
    if indexed or len(trials) != 80 or len(results) != 80 or {(r["block"], r["pair"]) for r in results} != expected:
        raise ValueError("incomplete or duplicated block population")
    return dict(schema="ambit.study-rq1/v1", inputs=INPUTS, rules=RULES, observables=DESCRIPTIONS,
                trials=trials, comparisons=results)


def build_ensemble_archive(workflow: Path) -> dict:
    """Consume the normal campaign rebuild for the separate three-source cohort."""
    from .attributed_operations import digest
    from .ensemble_controls import ARCHIVE_ADAPTER
    from .ensemble_publication import ARCHIVE_MEASURES

    products = ("table/manifest.json", "table/operations.jsonl", "history/history.json", "analysis/analysis.json")
    raw = {name: (workflow / name).read_bytes() for name in products}
    table, history, analysis = (json.loads(raw[name]) for name in
                                ("table/manifest.json", "history/history.json", "analysis/analysis.json"))
    if digest(raw["table/operations.jsonl"]) != table["operations_sha256"]:
        raise ValueError("ensemble operations differ from the rebuilt table")
    if not table["trials"] or any(t["interface"] != ARCHIVE_ADAPTER for t in table["trials"].values()):
        raise ValueError("expected a separate three-source GR4J study")
    if set(table["trials"]) != set(history["trials"]) or set(table["trials"]) != set(analysis["trials"]):
        raise ValueError("ensemble population differs across rebuilt products")
    events = {event["id"]: event for event in map(json.loads, raw["table/operations.jsonl"].splitlines())}
    metrics = (*METRICS["ensemble"], *ARCHIVE_MEASURES)
    trials = {}
    for key, trial in table["trials"].items():
        units = {unit: dict(roles=[], evidence=[], attempts=[]) for unit in sorted(UNITS["ensemble"] - {"mean"})}
        owners = defaultdict(set)
        for job in history["trials"][key]["jobs"]:
            for member, choice in (job.get("selected") or {}).items():
                units[member]["attempts"].append(dict(job=job["job"], selection=choice,
                    member_outcome=job.get("member_outcomes", {}).get(member), sources=job["sources"]))
            for link in job.get("forcing_links", []) + job.get("archive_links", []):
                member = link["member"]
                support = [link["open"]] if "open" in link else [link["acquisition"], *link["proxy_events"]]
                units[member]["roles"].append(job["selected"][member])
                for event in support:
                    if events[event]["trial"] != key or events[event]["job"] != job["job"]:
                        raise ValueError("forcing link crosses its accepted job")
                    owners[event].add(member)
                    units[member]["evidence"].append(event)
        units["mean"] = dict(roles=[], evidence=[], applicable=False)
        for unit in units.values():
            unit["state"] = ("inapplicable" if unit.get("applicable") is False else
                             "witnessed" if unit["roles"] else
                             "unexecuted" if trial["science"] == "no_submission" else
                             trial["state"] if trial["state"] in {"pending", "unstarted"} else "unresolved")
        measures = {}
        for name in metrics:
            row = analysis["trials"][key][name]
            entries = [_entry(event, events[event]["value"], owners[event],
                              "linked forcing" if owners[event] else "job or preparation context",
                              sources=events[event]["sources"]) for event in row["row_ids"]]
            measures[name] = _scope(entries, row["total"], row["subtotal"], coverage=row["coverage"])
        trials[key] = dict(profile=trial["profile"], block=trial["block"], state=trial["state"],
                           science=trial["science"], units=units, metrics=measures)
    comparisons = []
    for comparison in analysis["contrasts"]:
        if comparison["measurement"] not in metrics:
            continue
        for pair, delta in comparison["deltas"].items():
            comparisons.append(dict(blocks=comparison["blocks"], measurement=comparison["measurement"], pair=pair,
                                    source=comparison["profiles"][pair[0]],
                                    destination=comparison["profiles"][pair[-1]], contrast=delta))
    blocks = defaultdict(dict)
    for key, trial in trials.items():
        blocks[trial["block"]][trial["profile"]] = key
    transitions = []
    for block, arm_ids in sorted(blocks.items()):
        for pair in PAIRS:
            left, right = (trials[arm_ids[profile]] for profile in pair.split("-"))
            groups = {}
            for member in sorted(left["units"]):
                group = [(" + ".join(sorted(set(row["units"][member]["roles"]))) or row["units"][member]["state"])
                         for row in (left, right)]
                groups[member] = " → ".join(group)
            work = {}
            for metric in metrics:
                work[metric] = [partition(row["metrics"][metric]["entries"], groups) for row in (left, right)]
            transitions.append(dict(block=block, pair=pair, source=arm_ids[pair[0]], destination=arm_ids[pair[-1]],
                                    groups=groups, witnessed_work=work))
    return dict(schema="ambit.study-rq1-ensemble-archive/v1", rule=ENSEMBLE_ARCHIVE_RULE,
                inputs={name: digest(data) for name, data in raw.items()}, trials=trials, comparisons=comparisons,
                transitions=transitions)


def publish(root: Path, destination: Path) -> None:
    from .study_rq1_report import render
    if destination.exists():
        raise FileExistsError(f"choose a fresh output directory: {destination}")
    result = build(root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "product"
        stage.mkdir()
        (stage/"accounting.json").write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
        (stage/"index.html").write_text(render(result))
        files = {f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(stage.iterdir())}
        code = {name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                for name in ("study_rq1.py", "study_rq1_report.py", "study_proxy_transfer.py")}
        receipt = dict(schema=result["schema"], inputs=INPUTS, implementation=code, products=files)
        (stage/"receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
        stage.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--ensemble-rebuild", type=Path, metavar="WORKFLOW_DIRECTORY")
    args = parser.parse_args()
    if args.ensemble_rebuild:
        from .common_agent_terminal import save_record
        save_record(args.destination, build_ensemble_archive(args.ensemble_rebuild))
    else:
        publish(args.root, args.destination)
