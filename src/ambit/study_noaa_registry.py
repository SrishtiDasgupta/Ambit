"""Publish the NOAA observable registry from the corrected offline releases."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date, datetime
import gzip
from io import StringIO
import json
import os
from pathlib import Path
import re

from .attributed_operations import digest, encode, publication, ref
from .attributed_journal import archive_members
from .noaa_oisst_workflow import source_url
from .noaa_oisst_worker_profile_replay import _source_windows
from .study_population import read_pinned, validate_population
from .study_resource_measurements import DNS_WINDOW, PROCESS_LIFETIME_WINDOW, WORKER_EXIT_WINDOW
from .study_rq1 import INPUTS, RECEIVES, SOCKETS
from .study_rq_analysis import escape
from .worker_profile_replay import _verified_members

ALIAS = {f"ambit-worker-profiles-noaa-rm{i}/agent": f"RM{i}" for i in range(201, 221)}
DAYS = {f"202305{i:02d}": f"2023-05-{i:02d}" for i in range(1, 9)}
HISTORY = INPUTS["dns"][0]
EVENTS = INPUTS["events"][0]
ASSIGNMENTS = INPUTS["assignments"][0]
FIGURES = INPUTS["figures"][0]
RQ = "temp/isc-rq-accounting-release-a"
OPERATOR = "temp/isc-operator-questions-3b-verified"
REVIEW = "output/noaa_independent_review"
FROZEN = "temp/isc-propagation-corrected-release/manifest.json"
PINS = {
    FROZEN: "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a",
    **{p: sha for p, sha in (INPUTS[key] for key in ("events", "assignments", "dns", "figures"))},
    f"{RQ}/receipt.json": "dd74a703dc2332a3c575b170bf83059cbc05df8802b06a8de037223c130c9545",
    f"{OPERATOR}/receipt.json": "2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294",
    f"{REVIEW}/operational-evidence.json": "52a46d754b2e795f00f2147e2df24acbade45a3d5f6488ce7801d34883804f8d",
    f"{REVIEW}/trial-comparison.csv": "e0516385abb6390779bb7cfd355af4785fed82be64e646169171cc2724e2c9a0",
    f"{REVIEW}/slurm-jobs.csv": "ae5ab6495f0a557bccead49eb0468e493aae6e2fc4fffedece018fa8a088d1a7",
    f"{REVIEW}/slurm-trials.csv": "3658982ef0a2d7bcdbe1952fa922695a2d1e0146d43683c6ccb37e0ffa7d62cb",
    f"{REVIEW}/slurm-accounting.psv": "0067697bbc06aeeb63878eee628b6a51dd06d9c288e85514270da9bea251f048",
}
TRIAL = "sealed assignment through closure"
LOGIN_OPEN = "witnessed copy/curl executable windows on the submission host"
LOGIN_FETCH = "matched login curl executable lifetime"
SCHEDULER = "accepted job's terminal accounting, allocator and science step as specified"
DELIVERED = "digest-verified receipt during login preparation or worker science"
NETWORK = {
    "worker_science": ("worker_exit_proxy_connects_with_transfer", WORKER_EXIT_WINDOW),
    "worker_lifetime": ("worker_image_proxy_connects_with_transfer", PROCESS_LIFETIME_WINDOW),
}
ACCOUNTING = {
    "queue_s": ("queue_s", "accepted parent submit to start", "seconds"),
    "eligible_wait_s": ("eligible_wait_s", "accepted parent eligibility to start", "seconds"),
    "job_elapsed_s": ("scheduler_job_s", "accepted parent start to end", "seconds"),
    "scientific_step_elapsed_s": ("scientific_step_s", "scientific step .0 start to end", "seconds"),
    "allocated_cpu_s": ("allocated_cpu_seconds", "parent CPUTimeRAW, elapsed multiplied by allocated CPUs", "CPU-seconds"),
    "allocated_node_s": ("allocated_node_seconds", "parent elapsed multiplied by allocated nodes", "node-seconds"),
}


def counts(witnessed: int, exact: bool, observed: bool) -> dict:
    status = ("exact" if witnessed else "covered_zero") if exact else (
        "witnessed_subtotal" if witnessed or observed else "unavailable")
    return dict(status=status, value=witnessed if exact else None,
                witnessed=witnessed if status != "unavailable" else None)


def named_path(path: str, actor: str) -> tuple[str, str] | None:
    parts = path.split("/")
    match = re.fullmatch(r"oisst-avhrr-v02r01\.(\d{8})\.nc", parts[-1])
    if not match or match[1] not in DAYS:
        return None
    parent = parts[:-1]
    if actor == "worker":
        kind = {("", "shared-project"): "project", ("", "job-inputs"): "staged"}.get(tuple(parent))
    else:
        kind = {("", "project"): "project", ("", "stage"): "staged"}.get(tuple(parent))
        if parent[-2:] == ["agent", "project"]:
            kind = "project"
        if parent[-3:] == ["agent", "view", "job-inputs"]:
            kind = "staged"
        if parent[-4:-1] == ["agent", "view", "job-inputs"]:
            kind = "stage-temporary"
    return kind or "unresolved", DAYS[match[1]]


def decomposition(events: list[dict]) -> dict:
    """Decompose by scientific date and login/worker, preserving every receipt."""
    cells = {role: defaultdict(list) for role in ("login", "worker")}
    identities = set()
    for event in events:
        oid = event["id"]
        if oid in identities:
            raise ValueError(f"duplicate acquisition occurrence: {oid}")
        day, = event["units"]
        cells[event["actor"]][day].append(oid)
        identities.add(oid)
    n = len(identities)
    d = len(set().union(*cells.values()))
    k = sum(map(len, cells.values()))
    breadth = sum(len({role for role, dates in cells.items() if day in dates}) - 1
                  for day in set().union(*cells.values()))
    repeat = sum(len(members) - 1 for dates in cells.values() for members in dates.values())
    if (breadth, repeat, d + breadth + repeat) != (k - d, n - k, n):
        raise ValueError("archive acquisition decomposition does not reconcile")
    return dict(N=n, D=d, K=k, B=breadth, R=repeat, members=cells,
                identities=sorted(identities))


def transfer_exact(rank: dict) -> bool:
    coverage = rank["source_coverage"]
    return coverage["connect"] == "complete" and (
        coverage["transfer"] == "complete" or rank["upper"] == 0)


def coverage(expected, covered, evidence, *, reason=None, observed=True, gaps=None) -> dict:
    expected, covered = set(expected), set(covered)
    if covered - expected:
        raise ValueError("coverage outside the denominator")
    return dict(expected=sorted(expected), covered=sorted(covered),
                missing=sorted(expected - covered), evidence=evidence, exact=expected == covered,
                observed=observed, reason=None if expected == covered else reason, gaps=gaps or {})


def inherit(row: dict, evidence: list[dict]) -> dict:
    return dict(expected=row["expected"], covered=row["covered"],
                missing=row["unavailable"], exact=row["full"],
                reason=row["reason"], evidence=evidence, gaps=row.get("gaps", {}),
                observed=bool(row["covered"]))


def ctx(job=None, rank=None, process=None, *, step=None, call=None, host=None) -> dict:
    return dict(job=job, step=step, rank=rank, process=process, call=call,
                host=host or (process or {}).get("host"))


class Trial:
    def __init__(self, key: str) -> None:
        self.key = key
        self.events = {}
        self.measures = {}
        self.history = ref(HISTORY, f"/trials/{escape(key)}")
        self.base = ref(ASSIGNMENTS, f"/rows/{escape(key)}")

    def record(self, identity, actor, operation, outcome, units, context, path, evidence, **extra) -> str:
        oid = digest(encode([self.key, identity]))
        new = dict(id=oid, assignment=self.key, identity=identity, actor=actor, operation=operation,
                   outcome=outcome, units=sorted(set(units)), context=context, access_path=path,
                   evidence=evidence, **extra)
        if self.events.setdefault(oid, new) != new:
            raise ValueError(f"one occurrence has competing identities: {identity}")
        return oid

    def upstream(self, event, line, *, units=None, **extra) -> str:
        if units is None:
            units = [event["item"]] if event.get("item") in DAYS.values() else []
        extra["upstream_occurrence"] = event["id"]
        extra["upstream_identity"] = event["identity"]
        return self.record(["corrected-event", event["id"]], event["actor"], event["operation"],
                           event["outcome"], units, ctx(event["job"], event["rank"], event["process"],
                           step=event["step"], call=event["call"], host=event.get("host")),
                           event["target"], [dict(source=EVENTS, line=line), *event["sources"]], **extra)

    def put(self, name, definition, unit, window, ids, cov, *, values=None, identities=None, **extra) -> None:
        if name in self.measures or set(ids) - self.events.keys() or len(set(ids)) != len(ids):
            raise ValueError(f"duplicate or unknown occurrences in {self.key} {name}")
        aggregation = "distinct identity union" if identities is not None else "sum by occurrence identity" if values is not None else "distinct occurrence count"
        total = len(identities) if identities is not None else sum(values.values()) if values is not None else len(ids)
        if values is not None and set(values) != set(ids):
            raise ValueError("contributions differ from occurrence inventory")
        if identities is not None and set(ids) != {oid for r in identities for oid in r["occurrence_ids"]}:
            raise ValueError("identity memberships differ from occurrence inventory")
        self.measures[name] = dict(definition=definition, unit=unit, window=window, aggregation=aggregation,
            coverage=cov, occurrence_ids=sorted(ids), **counts(total, cov["exact"], cov["observed"]), **extra)
        if values is not None:
            self.measures[name]["contributions"] = values
        if identities is not None:
            self.measures[name]["identity_members"] = identities

    def unique(self, name, definition, window, members, cov) -> None:
        grouped = defaultdict(set)
        for oid, identity in members:
            if identity is not None:
                grouped[encode(identity).decode()].add(oid)
        rows = [dict(identity=json.loads(identity), occurrence_ids=sorted(ids))
                for identity, ids in sorted(grouped.items())]
        self.put(name, definition, "identity", window, sorted(set().union(*grouped.values())),
                 cov, identities=rows)


def file_observables(t: Trial, resources: dict, history: dict, review: dict, closed_zero: bool) -> tuple[list, list]:
    selections, login_processes = [], []
    preparation = {p["row"]: p for p in history["preparation"]}
    objects = {(p["call"], p["ordinal"]): p for p in review["prepared"]}
    job_calls = {j["job"]: j["call"] for j in history["jobs"]}
    for actor, resource, window in (("login", "login-file-opens", LOGIN_OPEN),
                                    ("worker", "worker-exit-file-opens", WORKER_EXIT_WINDOW)):
        source = ref(HISTORY, t.history["pointer"] + "/footprint/resources/" + resource)
        scope = resources[resource]
        cov = coverage(scope["expected"], scope["covered"], [source, t.base],
                       observed=bool(scope["observations"]), gaps=scope.get("gaps"),
                       reason="file capture or bounded process window is incomplete")
        if actor == "worker" and not scope["expected"] and not closed_zero:
            raise ValueError("empty worker file scope without a closed zero-job assignment")
        groups, seen, process_rows = defaultdict(list), set(), []
        for i, observation in enumerate(scope["observations"]):
            address = ref(HISTORY, source["pointer"] + f"/observations/{i}")
            process = observation["process"]
            job, rank = observation["unit"].split("/") if actor == "worker" else (None, None)
            operation = preparation.get(observation.get("row"), {})
            prepared = objects.get((operation.get("call"), operation.get("component")))
            context = ctx(job, int(rank) if rank is not None else None, process, step="0" if job else None,
                          call=job_calls[job] if job else operation.get("call"))
            if actor == "login":
                pid = [process[k] for k in ("host", "boot", "pid", "exec")]
                oid = t.record(["login-exec", *pid], actor, "process-lifetime", "observed", [],
                               context, None, [address], interval=[observation["start"], observation["end"]])
                process_rows.append((oid, pid))
            for j, event in enumerate(observation["opens"]):
                name = named_path(event["path"], actor)
                if name is None:
                    continue
                route, day = name
                identity = ["filesystem", process["host"], observation["source_sha256"], event["record"]]
                if tuple(identity) in seen:
                    continue
                seen.add(tuple(identity))
                backing = event["object"]
                sources = [ref(HISTORY, address["pointer"] + f"/opens/{j}")]
                staged_receipt = None
                if route == "stage-temporary" and prepared and backing and prepared["date"] == day:
                    obj = prepared["object"]
                    if (os.makedev(backing[-3], backing[-2]), backing[-1]) == (obj["dev"], obj["inode"]):
                        staged_receipt = ref(review["evidence"]["journal"], member=prepared["source"])
                        sources.append(staged_receipt)
                oid = t.record(identity, actor, "open", "success" if event["success"] else "failed",
                    [day], context, dict(kind=route, attempted_path=event["path"]), sources,
                    errno=event["errno"], backing_object=backing, staged_object_receipt=staged_receipt,
                    observation_interval=[observation["start"], observation["end"]])
                groups[route].append(oid)
                if event["success"] and (route in {"project", "staged"} or staged_receipt):
                    selections.append((oid, identity, backing))
        routes = ("project", "staged", "stage-temporary") if actor == "login" else ("project", "staged")
        for route in routes:
            attempted = groups[route]
            for label, ids in (("attempted", attempted),
                               ("successful", [oid for oid in attempted if t.events[oid]["outcome"] == "success"])):
                t.put(f"{actor}_{route.replace('-', '_')}_{label}_opens", f"{label.capitalize()} opens of an explicit named {route} path",
                      "occurrence", window, ids, cov, path_unresolved=sorted(groups["unresolved"]),
                      temporary_stage_opens=sorted(groups["stage-temporary"]))
        if actor == "login":
            t.unique("login_preparation_process_lifetimes", "Bound login copy and fetch executable lifetimes", window, process_rows, cov)
            login_processes = process_rows
    return selections, login_processes


def preparation(t: Trial, indexed: dict, rw: dict, review: dict, row_index: int, sealed: dict) -> list:
    source = f"{REVIEW}/operational-evidence.json"
    journal = review["evidence"]["journal"]
    review_ref = ref(source, f"/trials/{row_index}")
    manifest = json.loads(sealed["contract/manifest.json"])
    hashes = {item["date"]: item["sha256"] for item in manifest["inputs"]}
    copies = [(e, line) for e, line in indexed.values() if e["operation"] == "copy"]
    attempts = [a for a in review["preparation_attempts"] if a["operation"] == "cp"]
    observed = {(e["call"], e["component"]): (e, line) for e, line in copies}
    oid_list, logical = [], {}
    for attempt in attempts:
        key = attempt["call"], attempt["ordinal"]
        if key in observed:
            e, line = observed.pop(key)
            oid = t.upstream(e, line, logical_bytes=e["value"], requested_date=attempt["date"],
                             preparation_result=ref(journal, member=attempt["source"]))
            if e["outcome"] == "success":
                logical[oid] = e["value"]
        else:
            day = attempt["date"]
            if attempt["exit_code"] == 0:
                raise ValueError("successful copy lacks a verified occurrence")
            oid = t.record(["copy-component", *key], "login", "copy", "failed" if attempt["exit_code"] else "unresolved",
                           [day] if day else [], ctx(call=key[0], host="white-lion-login"),
                           "login project to stage", [ref(journal, member=attempt["source"])])
        oid_list.append(oid)
    if observed or sum(logical.values()) != rw["logical_copy_bytes"]["subtotal"]:
        raise ValueError("copy receipts and RQ accounting disagree")
    cov = inherit(rw["logical_copy_bytes"]["coverage"], [t.base, review_ref])
    t.put("login_copy_occurrences", "Issued login copy components, including failed copies", "occurrence", TRIAL, oid_list, cov)
    t.put("login_successful_copy_occurrences", "Login copy components with verified successful completion",
          "occurrence", TRIAL, list(logical), cov)
    t.put("login_logical_copy_bytes", "Logical bytes of verified successful copies", "bytes", TRIAL, list(logical), cov, values=logical)
    linked_acquisitions = []
    for role, cross in (
            ("login", [r for r in review["prepared"] if r["operation"] == "curl" and r["verified_input"]]),
            ("worker", review["worker_archive_acquisitions"])):
        events = [(e, line) for e, line in indexed.values() if e["operation"] == "acquire" and e["actor"] == role]
        known, all_bytes = set(), {}
        for e, line in events:
            comparisons = [r for r in cross if r["date"] == e["item"] and r["digest"] == e["digest"] and
                ((r["call"], r["ordinal"]) == (e["call"], e["component"]) if role == "login"
                 else (r["job"], r["rank"]) == (e["job"], e["rank"]))]
            match, = comparisons
            address = match["source"]
            if address in known:
                raise ValueError("two acquisition occurrences share a completion receipt")
            known.add(address)
            receipt = json.loads(sealed[address])
            day = e["item"]
            if role == "login":
                verified_bytes, verified_digest = receipt["bytes"], receipt["sha256"]
            else:
                date_receipt, = [r for r in receipt["days"] if r["date"] == day]
                if receipt["input_sources"][day] != "archive":
                    raise ValueError("worker input receipt names another access path")
                verified_bytes, verified_digest = receipt["input_object_bytes"][day], date_receipt["sha256"]
            if (verified_bytes != match["bytes"] or verified_digest != e["digest"] or
                    verified_digest != hashes[day]):
                raise ValueError("sealed response receipt disagrees with the verified input")
            oid = t.upstream(e, line, acquisition_bytes=match["bytes"], verified_sha256=e["digest"],
                             named_archive_url=source_url(date.fromisoformat(day)),
                             completion=ref(journal, member=address), connection_event_ids=e["parents"],
                             final_scientific_use=match.get("final_use", match.get("verified_job")))
            all_bytes[oid] = match["bytes"]
            linked_acquisitions.append(t.events[oid])
        if len(known) != len(cross) or len(known) != rw[f"{role}_acquisitions"]["subtotal"]:
            raise ValueError("verified acquisition population differs across releases")
        broader = inherit(rw[f"{role}_acquisitions"]["coverage"], [t.base, review_ref])
        receipt_cov = coverage(["sealed completion receipts"], ["sealed completion receipts"], [t.base, review_ref])
        t.put(f"{role}_acquisition_occurrences", f"Digest-verified completed archive acquisitions on {role}",
              "occurrence", DELIVERED, list(all_bytes), receipt_cov, wider_acquisition_scope=broader)
        t.put(f"{role}_acquisition_bytes", f"Input payload bytes of verified completed {role} archive acquisitions",
              "bytes", DELIVERED, list(all_bytes), receipt_cov, values=all_bytes, wider_acquisition_scope=broader)
    return linked_acquisitions


def login_network(t: Trial, indexed: dict, rw: dict, review: dict, comparison: dict,
                  evidence: list[dict], root: Path, inputs: dict) -> None:
    groups = defaultdict(list)
    for event, line in indexed.values():
        op = event["operation"]
        if event["actor"] == "login" and op in {"archive-connect", "send", "receive"}:
            groups[op].append((event, line))
    cov = inherit(rw["login_sockets"]["coverage"], evidence)
    conn_ids, endpoints = {}, []
    dated_peers = defaultdict(set)
    for event, _ in indexed.values():
        if event["actor"] == "login" and event["operation"] == "acquire":
            for parent in event["parents"]:
                dated_peers[parent].add(event["item"])
    if groups["archive-connect"]:
        evidence_root = Path(review["evidence"]["journal"]).parent / "sealed-inputs"
        capture = evidence_root / "white-lion-login.tar.gz"
        receipt_path = capture.with_name("white-lion-login.json")
        # Trust the connect stream digest in the pinned occurrence table. The
        # transport and member manifests also have to pass custody validation.
        receipt_raw = (root / receipt_path).read_bytes()
        receipt = json.loads(receipt_raw)
        run = t.key.partition("/")[0].removeprefix("ambit-")
        data, pins = _verified_members(root / capture, receipt, run)
        member = "network-connect/events.raw"
        inputs[str(receipt_path)] = digest(receipt_raw)
        inputs[str(capture)] = receipt["archive"]["sha256"]
        pids = {event["process"]["pid"] for event, _ in groups["archive-connect"]}
        socket_records = dict(_source_windows(data, pids)[0])
    for event, line in groups["archive-connect"]:
        target = event["target"]
        _, _, stream, number = event["identity"]
        record = socket_records[number]
        peer = record.remote_endpoint.address.decode()
        if (stream, target["peer"], target["cookie"], target["namespace"], event["process"]["pid"]) != (
                pins[member], peer, record.socket_cookie, record.network_namespace_inode, record.tgid):
            raise ValueError("login connection identity differs from its pinned raw record")
        port = record.remote_endpoint.port
        raw_source = dict(source=str(capture), member=f"obs-replay-{run}/{member}", record=number, sha256=pins[member])
        oid = conn_ids[event["id"]] = t.upstream(event, line, units=dated_peers[event["id"]],
                       immediate_peer=dict(address=peer, port=port), peer_source=raw_source)
        endpoints.append((oid, [peer, port]))
    if not conn_ids and not any(p["operation"] == "curl" for p in review["preparation_attempts"]):
        cov = coverage(["sealed preparation journal"], ["sealed preparation journal"], evidence,
                       reason="no issued login fetch in the sealed journal")
    t.put("login_archive_connections", "Matched login archive connections", "occurrence", LOGIN_FETCH,
          list(conn_ids.values()), cov)
    if len(conn_ids) != rw["login_sockets"]["subtotal"]:
        raise ValueError("login connection inventory differs from released accounting")
    traffic_exact = comparison["login_socket_bytes_coverage"] == "complete"
    traffic = coverage(["login fetch scope"], ["login fetch scope"] if traffic_exact else [], evidence,
                       observed=bool(conn_ids), reason="login fetch process or transfer stream incomplete")
    for direction, short in (("send", "tx"), ("receive", "rx")):
        values = {}
        for event, line in groups[direction]:
            if event["value"] <= 0:
                continue
            parent, = event["parents"]
            oid = t.upstream(event, line, units=t.events[conn_ids[parent]]["units"],
                             connection=conn_ids[parent], bytes=event["value"])
            values[oid] = event["value"]
        if sum(values.values()) != review[f"login_{short}_bytes_observed"]:
            raise ValueError("login transfer bytes differ from independent review")
        t.put(f"login_positive_{direction}s", f"Positive login socket {direction} records", "occurrence",
              LOGIN_FETCH, list(values), traffic)
        t.put(f"login_{direction}_bytes", f"Positive login socket {direction} bytes", "bytes",
              LOGIN_FETCH, list(values), traffic, values=values)
    t.unique("login_archive_endpoints", "Distinct observed login archive peer IP addresses and ports", LOGIN_FETCH, endpoints, cov)


def worker_network(t: Trial, indexed: dict, history: dict, measurements: dict, rq: dict,
                   stage_projection: tuple[dict, dict], comparison: dict) -> None:
    by_native = {tuple(e["identity"]): (e, line) for e, line in indexed.values()
                 if e["operation"] == "proxy-connect"}
    unit_links = defaultdict(set)
    for job in history["jobs"]:
        for date, occurrences in job["archive_attempts"].items():
            for event_id in occurrences:
                unit_links[event_id].add(date)
    rank_observations = history["footprint"]["resources"]["rank-exit"]["observations"]
    ranked_archive_dates = {w["unit"]: (i, w["item"]) for i, w in enumerate(rank_observations)
                            if w["selected"] == "archive"}
    lifetime = measurements[NETWORK["worker_lifetime"][0]]["rank_answers"]
    for prefix in ("worker_lifetime", "worker_science"):
        endpoint, window = NETWORK[prefix]
        if prefix == "worker_lifetime":
            scope = measurements[endpoint]
            source = ref(f"{OPERATOR}/transfer-measurements.json", f"/measurements/full/{escape(t.key)}/{endpoint}")
        else:
            scope, source = stage_projection
        measurement = source["source"]
        rank_rows = scope["rank_answers"]
        expected = measurements[NETWORK["worker_lifetime"][0]]["coverage"]["expected"]
        if set(rank_rows) != set(expected):
            raise ValueError("network rank population differs")
        connects, positive, ops = [], [], defaultdict(dict)
        endpoints, connect_exact, all_transfer_exact, strict, rank_evidence = [], [], [], [], {}
        for job_rank, rank in rank_rows.items():
            parent = lifetime[job_rank]
            c_cov, x_cov = (rank["source_coverage"][k] for k in ("connect", "transfer"))
            stage_bound = prefix == "worker_lifetime" or rank["stage_entry"] == "verified"
            if (stage_bound and c_cov == "complete") or parent["upper"] == 0:
                connect_exact.append(job_rank)
            if (stage_bound and transfer_exact(rank)) or parent["upper"] == 0:
                all_transfer_exact.append(job_rank)
            if stage_bound and (c_cov, x_cov) == ("complete", "complete"):
                strict.append(job_rank)
            bound_source = f"/rank_answers/{escape(job_rank)}"
            rank_evidence[job_rank] = dict(window=rank["window"], reason=rank["reason"],
                enclosing_window=rank.get("enclosing_window"), source_coverage=rank["source_coverage"],
                evidence=ref(measurement, source["pointer"] + bound_source))
            if not stage_bound:
                # The stage reader may expose an enclosing inventory for a bound.
                # It is not a witness of a stage occurrence.
                continue
            proc, streams = rank["process"], rank["stream_sha256"]
            if not rank["connection_inventory"]:
                continue
            job, rank_id = job_rank.split("/")
            context = ctx(job, int(rank_id), parent["process"], step="0")
            conn_pin, xfer_pin = (streams.get(f"network-{name}/events.raw") for name in ("connect", "transfer"))
            data_ops = {o["connection_record"]: (i, o) for i, o in enumerate(rank["operations"])}
            for i, operation in enumerate(rank["connection_inventory"]):
                record = operation["connection_record"]
                native = ["connect", proc["host"], conn_pin, record]
                e, line = by_native.get(tuple(native), ({}, None))
                units = unit_links[e["id"]] if e else set()
                stage_rank = stage_projection[0]["rank_answers"][job_rank]
                if (not units and job_rank in ranked_archive_dates and stage_rank["stage_entry"] == "verified"
                        and operation in stage_rank["connection_inventory"]):
                    ordinal, day = ranked_archive_dates[job_rank]
                    units = {day}
                    occurrence_refs_for_date = [ref(HISTORY, t.history["pointer"] +
                                                    f"/footprint/resources/rank-exit/observations/{ordinal}")]
                else:
                    occurrence_refs_for_date = []
                loopback = dict(address="127.0.0.1", port=operation["peer_port"],
                                network_namespace=operation["network_namespace_inode"], cookie=operation["socket_cookie"])
                occurrence_refs = [ref(measurement, source["pointer"] + bound_source + f"/connection_inventory/{i}")]
                occurrence_refs.extend(occurrence_refs_for_date)
                if line is not None:
                    occurrence_refs.extend([dict(source=EVENTS, line=line), *e["sources"]])
                oid = digest(encode([t.key, native]))
                if prefix == "worker_lifetime":
                    t.record(native, "worker", "proxy-connect", "observed", units, context, loopback, occurrence_refs)
                elif t.events[oid]["access_path"] != loopback:
                    raise ValueError("stage connect differs from its enclosing witness")
                connects.append(oid)
                endpoints.append((oid, [proc["host"], proc["boot"], loopback["network_namespace"],
                                        loopback["address"], loopback["port"]]))
                if record not in data_ops:
                    continue
                position, socket = data_ops[record]
                transfers = [(j, event) for j, event in enumerate(socket["transfer_records"])
                             if event["bytes"] > 0]
                if transfers:
                    positive.append(oid)
                for j, event in transfers:
                    xfer = ["transfer", proc["host"], xfer_pin, event["record"]]
                    xid = digest(encode([t.key, xfer]))
                    if prefix == "worker_lifetime":
                        pointer = source["pointer"] + bound_source + f"/operations/{position}/transfer_records/{j}"
                        t.record(xfer, "worker", event["direction"], "positive", units, context,
                                 dict(loopback, port=event["peer_port"]), [ref(measurement, pointer)],
                                 bytes=event["bytes"], connection=oid)
                    elif (t.events[xid]["connection"], t.events[xid]["operation"], t.events[xid]["bytes"]
                          ) != (oid, event["direction"], event["bytes"]):
                        raise ValueError("stage transfer differs from its enclosing witness")
                    if xid in ops[event["direction"]]:
                        raise ValueError("duplicate transfer record in one window")
                    ops[event["direction"]][xid] = event["bytes"]
        cov = coverage(expected, connect_exact, [source], observed=any(r["window"] for r in rank_rows.values()),
                       reason="worker window or eligible connection inventory incomplete")
        transfers = coverage(expected, all_transfer_exact, [source], observed=cov["observed"],
                             reason="worker window or connect/transfer capture incomplete")
        transfers["strict_covered"] = strict
        transfers["rank_evidence"] = rank_evidence
        t.put(f"{prefix}_proxy_connections", "Distinct observed worker-local proxy connection records",
              "occurrence", window, connects, cov)
        positive_cov = dict(cov, exact=scope["total"] is not None,
                            covered=sorted(k for k, r in rank_rows.items() if r["value"] is not None),
                            reason=None if scope["total"] is not None else "positive connection bounds differ")
        positive_cov["missing"] = sorted(set(expected) - set(positive_cov["covered"]))
        t.put(f"{prefix}_proxy_connections_with_data", "Distinct proxy connections carrying a witnessed positive send or receive",
              "occurrence", window, positive, positive_cov, bounds=scope["bounds"])
        if len(positive) != scope["subtotal"]:
            raise ValueError("proxy connection membership disagrees with the verified operator release")
        for direction, short in (("send", "tx"), ("receive", "rx")):
            t.put(f"{prefix}_positive_{direction}s", f"Positive worker socket {direction} records",
                  "occurrence", window, list(ops[direction]), transfers)
            t.put(f"{prefix}_{direction}_bytes", f"Positive worker socket {direction} bytes",
                  "bytes", window, list(ops[direction]), transfers, values=ops[direction])
            if prefix == "worker_lifetime" and sum(ops[direction].values()) != int(comparison[f"worker_lifetime_{short}_bytes_observed"]):
                raise ValueError("worker lifetime bytes differ from independent review")
        t.unique(f"{prefix}_proxy_endpoints", "Distinct host and network-namespace scoped immediate proxy peers",
                 window, endpoints, cov)
        if prefix == "worker_science":
            for name, value in ((SOCKETS, len(positive)), (RECEIVES, len(ops["receive"]))):
                if value != rq[name]["subtotal"]:
                    raise ValueError(f"{name} differs from shared RQ1 accounting")
            if (t.measures[f"{prefix}_proxy_connections_with_data"]["value"],
                t.measures[f"{prefix}_positive_receives"]["value"]) != (rq[SOCKETS]["total"], rq[RECEIVES]["total"]):
                raise ValueError("scientific stage totals differ from shared RQ1 accounting")


def dns_observable(t: Trial, resource: dict, rq: dict) -> None:
    base = t.history["pointer"] + "/footprint/resources/dns"
    rows, resolvers = [], []
    for i, obs in enumerate(resource["observations"]):
        for j, query in enumerate(obs["packets"]):
            if query["kind"] != "wire_query":
                continue
            oid = t.record(["dns", obs["source_sha256"], query["record"]], "login", "dns-query",
                "wire query", [obs["item"]], ctx(process=obs["process"]),
                dict(query=query["query_name"], type=query["query_type"], resolver=query["resolver"],
                     resolver_port=query["resolver_port"], matched_archive_peer=obs["peer"]),
                [ref(HISTORY, base + f"/observations/{i}/packets/{j}")], interval=[obs["start"], obs["end"]])
            rows.append(oid)
            resolvers.append((oid, [query["resolver"], query["resolver_port"]]))
    cov = inherit(rq["coverage"], [ref(HISTORY, base)])
    if len(rows) != rq["subtotal"] or rq["window"] != DNS_WINDOW:
        raise ValueError("DNS count or end boundary differs from the corrected RQ1 release")
    t.put("login_dns_queries", "Wire queries by the matched login acquisition process", "occurrence", DNS_WINDOW, rows, cov)
    t.unique("login_dns_resolvers", "Distinct observed DNS resolver address and port", DNS_WINDOW, resolvers, cov)


def job_observables(t: Trial, indexed: dict, history: dict, review: dict, comparison: dict,
                    recovered: list, raw: dict, expected: dict) -> None:
    records = {e["job"]: (e, line) for e, line in indexed.values() if e["operation"] == "accept"}
    accepted, failed, scheduler_failure = [], [], []
    expected_jobs = {r["job"]: r for r in review["jobs"]}
    job_plans = {r["job"]: (i, r["selected"]) for i, r in enumerate(history["jobs"])}
    if set(records) != set(expected_jobs) or set(records) != {r["job"] for r in recovered} or set(records) != set(job_plans):
        raise ValueError("accepted-job population differs from the pinned accounting")
    values = {name: {} for name in ACCOUNTING}
    refs = [t.base]
    for row in recovered:
        job = row["job"]
        e, line = records[job]
        witnessed = expected_jobs[job]
        parent = raw[job]
        step = raw[job + ".0"]
        batch = raw[job + ".batch"]
        for _, item in (parent, step, batch):
            state = [item[k] for k in ("JobIDRaw", "State", "ExitCode")]
            if not any(line.split("|")[:3] == state for line in witnessed["accounting_stdout"].splitlines()):
                raise ValueError("state or exit-code differs between accounting editions")
        raw_refs = [dict(source=f"{REVIEW}/slurm-accounting.psv", line=number) for number, _ in (parent, step, batch)]
        ordinal, plan = job_plans[job]
        oid = t.upstream(e, line, scheduler_job=job, scheduler_state=parent[1]["State"], scientific_verdict=row["scientific_verdict"],
                         requested_inputs=plan, plan_evidence=ref(HISTORY, t.history["pointer"] + f"/jobs/{ordinal}/selected"),
                         accounting_raw=[parent[1], batch[1], step[1]], accounting_sources=raw_refs,
                         sealed_state=ref(review["evidence"]["journal"], member=row["sealed_state_member"]))
        accepted.append(oid)
        for k, item in ACCOUNTING.items():
            values[k][oid] = int(row[k])
        p, s = parent[1], step[1]
        def elapsed(start_field):
            return int((datetime.fromisoformat(p["Start"]) - datetime.fromisoformat(p[start_field])).total_seconds())
        direct = dict(queue_s=elapsed("Submit"), eligible_wait_s=elapsed("Eligible"),
                      job_elapsed_s=int(p["ElapsedRaw"]), scientific_step_elapsed_s=int(s["ElapsedRaw"]),
                      allocated_cpu_s=int(p["CPUTimeRAW"]), allocated_node_s=int(p["ElapsedRaw"]) * int(p["NNodes"]))
        if any(values[k][oid] != v for k, v in direct.items()) or direct["allocated_cpu_s"] != int(p["AllocCPUS"]) * direct["job_elapsed_s"]:
            raise ValueError("allocated resources differ from parent and science-step records")
        if row["scientific_verdict"] == "fail":
            failed.append(oid)
        if p["State"] != "COMPLETED" or p["ExitCode"] != "0:0":
            scheduler_failure.append(oid)
        refs.extend(raw_refs)
    exact = not expected["unresolved"] and (bool(accepted) or expected["closed_zero"])
    cov = coverage(["submission reconciliation"], ["submission reconciliation"] if exact else [], refs,
                   reason="accepted jobs unresolved", observed=bool(accepted))
    if len(accepted) != expected["accepted"] or len(failed) != int(comparison["failed_scientific_jobs"]):
        raise ValueError("accepted or failed job counts differ from the independent review")
    for name, ids, definition in (
            ("accepted_jobs", accepted, "Distinct accepted Slurm allocation IDs"),
            ("failed_jobs", failed, "Accepted jobs where the independent scientific verdict failed"),
            ("scheduler_failed_jobs", scheduler_failure, "Accepted jobs with an unsuccessful terminal Slurm parent state or exit code")):
        t.put(name, definition, "job", SCHEDULER, ids, cov)
    for name, (column, description, unit) in ACCOUNTING.items():
        if sum(values[name].values()) != int(comparison[column]):
            raise ValueError(f"recovered {name} differs from the trial review")
        t.put(name, description, unit, SCHEDULER, accepted, cov, values=values[name])


def distinct_context(t: Trial, resources: dict, named: list, login_processes: list, closed_zero: bool) -> None:
    scope = resources["worker-image-lifetime"]
    source = ref(HISTORY, t.history["pointer"] + "/footprint/resources/worker-image-lifetime")
    covered = coverage(scope["expected"], scope["covered"], [source, t.base],
                       observed=bool(scope["observations"]), reason="executable lifetime or rank entry missing")
    if not scope["expected"] and not closed_zero:
        raise ValueError("worker process scope absent without a zero-job closure")
    axes = defaultdict(list)
    assigned_dates = {w["unit"]: (i, w["item"]) for i, w in enumerate(resources["rank-exit"]["observations"])}
    for i, r in enumerate(scope["observations"]):
        process = {k: r[k] for k in ("host", "boot", "pid", "cgroup", "exec_record", "exit_record")}
        lifetime = [r["host"], r["boot"], r["pid"], r["exec_record"]]
        rank = [r["job"], "0", r["rank"]]
        sources = [ref(HISTORY, source["pointer"] + f"/observations/{i}")]
        dates = []
        if r["unit"] in assigned_dates:
            ordinal, day = assigned_dates[r["unit"]]
            dates.append(day)
            sources.append(ref(HISTORY, t.history["pointer"] + f"/footprint/resources/rank-exit/observations/{ordinal}"))
        oid = t.record(["worker-exec", *lifetime], "worker", "process-lifetime", "observed", dates,
                       ctx(r["job"], r["rank"], process, step="0"), None, sources,
                       interval=[r["exec_boot_ns"], r["exit_boot_ns"]])
        for name, value in (("worker_process_lifetimes", lifetime), ("worker_ranks", rank),
                            ("worker_hosts", r["host"])):
            axes[name].append((oid, value))
    for name, definition in (("worker_process_lifetimes", "Distinct independently bound worker executable lifetimes"),
                             ("worker_ranks", "Distinct evidenced Slurm job, science-step and global-rank identities"),
                             ("worker_hosts", "Distinct hosts with a witnessed worker executable")):
        t.unique(name, definition, PROCESS_LIFETIME_WINDOW, axes[name], covered)
    login = t.measures["login_preparation_process_lifetimes"]["coverage"]
    t.unique("login_preparation_hosts", "Distinct hosts with a witnessed login preparation executable",
             LOGIN_OPEN, [(oid, identity[0]) for oid, identity in login_processes], login)
    file_metrics = [t.measures[f"{role}_{route}_successful_opens"]["coverage"]
                    for role in ("login", "worker") for route in ("project", "staged")]
    projections = coverage(["login", "worker"], [role for role, m in zip(("login", "worker"), file_metrics[::2]) if m["exact"]],
        [t.history], observed=any(m["observed"] for m in file_metrics), reason="named file scope or backing identity incomplete")
    unbound = sorted(oid for oid, _, identity in named if identity is None)
    if unbound:
        projections.update(exact=False, reason="some successful named opens lack a backing identity", unresolved_occurrences=unbound)
    t.unique("named_input_backing_objects", "Distinct host-local backing identities of successful project and staged opens, including linked temporary opens",
             f"{LOGIN_OPEN}; {WORKER_EXIT_WINDOW}", [(oid, identity) for oid, _, identity in named], projections)


def build(root: Path) -> tuple[dict, dict, list, dict]:
    root = root.resolve()
    used = {}
    def load(name: str, expected: str | None = None) -> bytes:
        pin = expected or PINS[name]
        raw = read_pinned(root, name, pin)
        used[name] = pin
        return raw

    def table(name: str, delimiter=",") -> list[dict]:
        return list(csv.DictReader(StringIO(load(f"{REVIEW}/{name}").decode()), delimiter=delimiter))

    release = json.loads(load(FROZEN))
    frozen = release["inputs"]["freezes"]["noaa"]
    plan = json.loads(load(frozen["path"], frozen["sha256"]))["workflows"]["noaa"]
    planned = {slot["id"]: (block, slot["profile"]) for block, slot in validate_population(plan)
               if block in {f"noaa-{n:02}" for n in range(1, 6)}}
    if set(planned) != set(ALIAS):
        raise ValueError("assignment IDs differ from the first five frozen NOAA blocks")
    hashes = release["canonical_replay"]["product_sha256"]
    for name in (EVENTS, ASSIGNMENTS):
        if hashes[Path(name).name] != PINS[name]:
            raise ValueError("input does not belong to the canonical corrected replay")
    rq_receipt = json.loads(load(f"{RQ}/receipt.json"))
    rq = json.loads(load(f"{RQ}/rq1.json", rq_receipt["products"]["rq1.json"]))["trials"]
    operator = json.loads(load(f"{OPERATOR}/receipt.json"))
    transfers = json.loads(load(f"{OPERATOR}/transfer-measurements.json",
        operator["products"]["transfer-measurements.json"]))["measurements"]["full"]
    if operator["release_sha256"] != PINS[FROZEN] or set(transfers) != set(ALIAS):
        raise ValueError("operator edition differs from the accepted NOAA population")
    history = json.loads(load(HISTORY))["trials"]
    stages = {}
    for i, contrast in enumerate(json.loads(load(FIGURES))["contrasts"]):
        if contrast["workflow"] != "noaa":
            continue
        for side in ("source", "destination"):
            key = contrast[side]
            value = contrast[side + "_value"]
            previous, _ = stages.setdefault(key, (value, ref(FIGURES, f"/contrasts/{i}/{side}_value")))
            if previous != value:
                raise ValueError("the same trial has inconsistent worker stage evidence")
    if set(stages) != set(ALIAS):
        raise ValueError("scientific stage edition has a different NOAA population")
    assignments = json.loads(load(ASSIGNMENTS))["rows"]
    review = {r["trial"]: (i, r) for i, r in enumerate(json.loads(load(f"{REVIEW}/operational-evidence.json"))["trials"])}
    comparison = {r["trial"]: r for r in table("trial-comparison.csv")}
    accounting_trials = {r["trial"]: r for r in table("slurm-trials.csv") if r["controller"] == "agent"}
    if any(set(data) != set(ALIAS.values()) for data in (review, comparison, accounting_trials)):
        raise ValueError("the independent review does not cover exactly the primary NOAA cohort")
    if set(ALIAS) - (history.keys() & assignments.keys() & rq.keys()):
        raise ValueError("the accepted NOAA input is incomplete")
    accounting_jobs = defaultdict(list)
    for row in table("slurm-jobs.csv"):
        if row["controller"] == "agent":
            accounting_jobs[row["trial"]].append(row)
    raw = {row["JobIDRaw"]: (number, row) for number, row in enumerate(table("slurm-accounting.psv", "|"), 2)}
    events = defaultdict(dict)
    for line, raw_row in enumerate(load(EVENTS).splitlines(), 1):
        event = json.loads(raw_row)
        if event["trial"] in ALIAS and event["operation"] in {"accept", "copy", "acquire", "archive-connect",
                "proxy-connect", "send", "receive", "project-open", "staged-open"}:
            recipes = events[event["trial"]]
            if event["id"] in recipes:
                raise ValueError("duplicate corrected event identity")
            recipes[event["id"]] = (event, line)
    output, occurrences = {}, []
    for key, short in ALIAS.items():
        t = Trial(key)
        index, checked_review = review[short]
        cross = comparison[short]
        arm = rq[key]
        h = history[key]
        a = assignments[key]
        if (h["block"], h["profile"]) != planned[key] or (h["profile"], h["block"], a["science"]) != (cross["profile"], cross["block"],
                                                       "unknown" if cross["scientific_verdict"] == "no job" else cross["scientific_verdict"]):
            raise ValueError("profile, position or archived scientific verdict differs")
        resources = h["footprint"]["resources"]
        closed_zero = a["submissions"]["closed_zero"]
        named, login_processes = file_observables(t, resources, h, checked_review, closed_zero)
        named_ids = {tuple(identity) for _, identity, _ in named}
        old_files = {tuple(e["identity"]) for e, _ in events[key].values() if e["operation"] in {"project-open", "staged-open"}}
        if old_files - named_ids:
            raise ValueError("registry file window lost a corrected named open")
        journal = checked_review["evidence"]
        sealed = archive_members(load(journal["journal"], journal["sha256"]["journal"]))
        archive = preparation(t, events[key], a["work"], checked_review, index, sealed)
        for role in ("login", "worker"):
            metric = t.measures[f"{role}_acquisition_bytes"]
            if int(cross[f"{role}_scientific_input_bytes"]) != metric["value"]:
                raise ValueError("verified acquisition bytes differ from independent review")
        login_network(t, events[key], a["work"], checked_review, cross,
                      [t.base, ref(f"{REVIEW}/operational-evidence.json", f"/trials/{index}/preparation_attempts")], root, used)
        worker_network(t, events[key], h, transfers[key], arm["metrics"], stages[key], cross)
        dns_observable(t, resources["dns"], arm["metrics"]["login_dns_queries"])
        job_observables(t, events[key], h, checked_review, cross, accounting_jobs[short], raw, a["submissions"])
        distinct_context(t, resources, named, login_processes, closed_zero)
        if int(accounting_trials[short]["accepted_jobs"]) != t.measures["accepted_jobs"]["value"]:
            raise ValueError("recovered allocation count differs from the independent trial review")
        if any(t.measures[name]["value"] != int(accounting_trials[short][name]) for name in ACCOUNTING):
            raise ValueError("recovered trial accounting differs from the independent trial totals")
        decomp = decomposition(archive)
        if decomp["N"] != sum(t.measures[f"{role}_acquisition_occurrences"]["value"] for role in ("login", "worker")):
            raise ValueError("acquisition decomposition and component measures differ")
        decomp["scope"] = "distinct retained digest-verified completed acquisitions"
        decomp["wider_acquisition_scope_complete"] = a["work"]["acquisitions"]["total"] is not None
        differences = {
            "stage_receive_bytes_minus_earlier_application_marker_subtotal":
                t.measures["worker_science_receive_bytes"]["witnessed"] - int(cross["worker_rx_bytes_observed"]),
            "stage_send_bytes_minus_earlier_application_marker_subtotal":
                t.measures["worker_science_send_bytes"]["witnessed"] - int(cross["worker_tx_bytes_observed"]),
        }
        output[key] = dict(trial=short, block=h["block"], profile=a["profile"], science=a["science"],
            assignment_source=t.base, review_sources=[dict(source=f"{REVIEW}/trial-comparison.csv", key=short),
                ref(f"{REVIEW}/operational-evidence.json", f"/trials/{index}")],
            measures=t.measures, completed_archive_acquisitions=decomp,
            historical_marker_comparison=differences)
        occurrences.extend(t.events.values())
    schema = "ambit.noaa-observable-registry/v1"
    definitions = {}
    for trial in output.values():
        for name, row in trial["measures"].items():
            definition = {k: row[k] for k in ("definition", "unit", "window", "aggregation")}
            if definitions.setdefault(name, definition) != definition:
                raise ValueError("observable definition changed within the primary cohort")
    summary = {k: {field: trial[field] for field in ("trial", "profile", "block", "science",
                                                    "historical_marker_comparison")} | {
        "values": {name: {f: row[f] for f in ("status", "value", "witnessed")} for name, row in trial["measures"].items()},
        "archive_decomposition": {p: trial["completed_archive_acquisitions"][p] for p in ("N", "D", "B", "R")},
        } for k, trial in output.items()}
    unavailable = {
        "backing_identity_for_unresolved_path": "A filename without its directory or a backing-object witness does not identify a project or staged object.",
        "whole_host_resource_totals": "The release uses attributed command and ranked executable windows. Whole-host activity is outside those windows.",
        "network_bytes_beyond_retained_socket_windows": "Verified payload size and proxy connection bounds cannot recover missing send/receive records, proxy upstream traffic or packet-level bytes.",
        "global_file_identity": "The published backing-object identity is host and mount scoped. A shared path alone is insufficient to collapse those identities.",
    }
    return dict(schema=schema, J_NOAA=definitions, assignments=summary, unavailable={
        key: dict(status="unavailable", value=None, reason=reason) for key, reason in unavailable.items()
    }), output, occurrences, used


def publish(root: Path, destination: Path) -> None:
    registry, rows, occurrences, inputs = build(root)
    with publication(destination) as out:
        (out / "registry.json").write_bytes(encode(registry))
        with (out / "observables.json.gz").open("xb") as file, gzip.GzipFile(filename="", fileobj=file, mtime=0) as zipped:
            zipped.write(encode(rows))
        with (out / "occurrences.jsonl.gz").open("xb") as file, gzip.GzipFile(filename="", fileobj=file, mtime=0) as zipped:
            for occurrence in sorted(occurrences, key=lambda row: row["id"]):
                zipped.write(encode(occurrence))
        with (out / "acquisition-decomposition.csv").open("x", newline="") as file:
            columns = ["trial", "block", "profile", "science", "N", "D", "B", "R", "wider_acquisition_scope_complete"]
            writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            for row in rows.values():
                writer.writerow({k: row[k] if k in row else row["completed_archive_acquisitions"][k] for k in columns})
        products = {p.name: digest(p.read_bytes()) for p in sorted(out.iterdir())}
        receipt = dict(schema=registry["schema"], assignments=len(rows), occurrences=len(occurrences),
                       definition_count=len(registry["J_NOAA"]), inputs=inputs, products=products,
                       reader_sha256=digest(Path(__file__).read_bytes()))
        (out / "receipt.json").write_bytes(encode(receipt))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    publish(Path.cwd(), args.destination)
