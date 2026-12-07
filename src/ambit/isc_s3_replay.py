"""Reproduce S3 decision attribution and witnessed operation inventories."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import struct

from .isc_e1a_binding import bind, parse_snapshot
from .isc_e1a_replay import candidates, document
from .isc_e1_live_plan import S3
from .isc_e1_native import bindings
from .isc_scenario_stage_b import CATEGORIES, json_bytes
from .isc_scenario_stage_b_recheck import captures
from .isc_scenario_stage_c import frozen_contract
from .isc_view_first_test import VIEWS, recorded_socket_channels, sockets
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals
from .network_dns_dynamic_capture import decode_dynamic_dns_records
from .network_socket_record_decoder import socket_record_bytes
from .storage.jsonl_network_sensor_records import decode_network_sensor_record

ROOT = Path("temp/ambit-worker-profiles-isc-s3r1")
HOSTS = ("white-lion-login", *(f"white-lion-node{n}" for n in range(4, 8)))


def transfer_coordinates(raw: bytes, width: int):
    # Project audited wire frames onto ownership coordinates. The v4 path
    # extension leaves both this header and the operation ID at byte 88 fixed.
    versions = {352: 3, 400: 4}
    if width not in versions or len(raw) % width:
        raise ValueError("unsupported or partial socket transfer source")
    header = struct.Struct(f"<HHIQ36xI32xH{width - 90}x")
    for version, subtype, actual_width, boot_ns, tgid, operation in header.iter_unpack(raw):
        if version != versions[width] or subtype not in (1, 2, 3, 4) or actual_width != width:
            raise ValueError("invalid socket transfer header")
        if (subtype == 1 and operation in (5, 6)) or (subtype == 3 and operation == 5):
            yield tgid, boot_ns


def projected_inventory(root: Path, jobs: set[int], host: str, *, scoped_capture=None) -> tuple[dict, dict, dict, dict]:
    if scoped_capture is None:
        archive, raw, _, receipt = captures(root, host)
        statuses = receipt["replay"]["native_source_audit"]["sources"]
        archive_sha256 = receipt["archive"]["sha256"]
    else:
        archive, raw, statuses = scoped_capture.path, scoped_capture.members, scoped_capture.health
        archive_sha256 = sha256(archive.read_bytes()).hexdigest()
    binding, _, lifecycle, executions = life_sources(raw)
    notices = [notice for notice in _native_notices(raw["notices.jsonl"], host, binding["boot_id"])
               if notice["job_id"] in jobs]
    intervals, _ = _rank_process_intervals(lifecycle, executions, notices)
    health = {key: value["status"] for key, value in statuses.items()}
    full: dict[str, Counter] = defaultdict(Counter)
    application_opens: Counter = Counter()
    app = {}
    for execution in executions:
        if execution.filename != b"/opt/ambit/lammps/bin/lmp" or execution.filename_truncated:
            continue
        eligible = [(lo, hi, task) for lo, hi, task in intervals.get(execution.tgid, [])
                    if lo <= execution.boot_ns < hi]
        if len(eligible) == 1:
            _, end, task = eligible[0]
            key = (execution.tgid, task)
            app.setdefault(key, []).append((execution.boot_ns, end, execution.cgroup_id))

    def owner(pid: int, timestamp: int) -> tuple[int, int, int] | None:
        eligible = {task for lo, hi, task in intervals.get(pid, []) if lo <= timestamp < hi}
        return next(iter(eligible)) if len(eligible) == 1 else None

    for _, item in file_records(raw):
        task = owner(item.tgid, item.entry_boot_ns)
        if task is None:
            continue
        application = any(lo <= item.entry_boot_ns <= item.exit_boot_ns <= hi and group == item.cgroup_id
                          for lo, hi, group in app.get((item.tgid, task), []))
        category = "successful file open" if item.result >= 0 else "failed file open"
        full[str(task[0])][category] += 1
        if application and item.result >= 0:
            application_opens[str(task[0])] += 1
    for _, item in sockets(raw, "network-connect", set(intervals)):
        task = owner(item.tgid, item.entry_boot_ns)
        if task is not None and item.operation.value == "connect":
            full[str(task[0])]["network connect"] += 1
    if "network-transfer" in recorded_socket_channels(raw):
        context = decode_network_sensor_record(raw["network-transfer/context.jsonl"])
        if health["network-transfer"] == "clean":
            transfers = transfer_coordinates(raw["network-transfer/events.raw"], socket_record_bytes(context))
        else:
            transfers = ((item.tgid, item.entry_boot_ns) for _, item in sockets(raw, "network-transfer", set(intervals))
                         if item.operation.value in {"send", "receive"})
        for pid, timestamp in transfers:
            task = owner(pid, timestamp)
            if task is not None:
                full[str(task[0])]["network transfer"] += 1
    else:
        health["network-transfer"] = "not-selected"
    for item in decode_dynamic_dns_records(raw["network-dns/events.raw"]):
        task = owner(item.tgid, item.query_boot_ns)
        if task is not None:
            full[str(task[0])]["DNS"] += 1
    return full, application_opens, health, {str(archive): archive_sha256}


def summarize_inventory(view: str, full: Counter, successful_application_opens: int) -> dict:
    visible = Counter()
    if view == "AMBIT":
        visible = full
    elif view in {"V2", "V4"}:
        visible["successful file open"] = successful_application_opens
    total = sum(visible.values())
    return dict(counts={name: visible[name] for name in CATEGORIES}, total=total,
                ambit_witnessed_counts={name: full[name] for name in CATEGORIES},
                share_of_ambit_witnessed=dict(numerator=total, denominator=sum(full.values())),
                exact_inventory_score="unknown")


def join_chain(root: Path, case: dict, candidates_by_host: dict) -> dict:
    directory = root / "ordinary" / case["case"]
    joined = {}
    for role in ("parent", "child"):
        if role not in case:
            continue
        path = directory / f"{role}-scheduler.json"
        scheduler = document(path)
        fields = parse_snapshot(scheduler["stdout"])
        native, receipt = candidates_by_host[fields["host"]]
        verdict = bind(fields, native, receipt["boot_id"])
        matches = [event for event in native if event["sequence"] in verdict["candidate_sequences"]]
        joined[role] = dict(verdict, fields=fields, native=matches, source=receipt,
                            scheduler=dict(file=str(path), sha256=sha256(path.read_bytes()).hexdigest()))
    return joined


def native_submissions(root: Path, cases: list[dict]) -> tuple[dict, dict, dict]:
    streams = []
    ancestry = {}
    health = {}
    sources = {}
    label = root.name.removeprefix("ambit-")
    releases = document(root / "plan.json")["observer_release"]["hosts"]
    for host in HOSTS:
        audit_path = root.parent / f"obs-audit-{label}-{host}.json"
        try:
            audit = document(audit_path)
            storage = audit["capture_terminal"]["storage"]
            counts = dict(capture_errors=audit["capture_terminal"]["errors"],
                          missing_delivery_terminals=sorted(storage["streams"].keys() -
                                                            storage["archive_terminal_receipts"].keys()))
            health[host] = dict(counts, sources=None)
            sources[str(audit_path)] = sha256(audit_path.read_bytes()).hexdigest()
            archive, raw, pins, receipt = captures(root, host)
            if audit != receipt["audit"] or audit["release_id"] != releases[host]["release"]:
                raise ValueError("capture audit or staged release differs from the exported receipt")
            binding, _, lifecycle, executions = life_sources(raw)
            if binding["source_host"] != host:
                raise ValueError("capture host differs")
            records = receipt["replay"]["native_source_audit"]["sources"]
            health[host]["sources"] = {key: value["status"] for key, value in records.items()}
            sources[str(archive)] = receipt["archive"]["sha256"]
            if records["success"]["status"] == "clean":
                streams.append(raw["success/events.jsonl"])
            if records["process"]["status"] == records["success"]["status"] == "clean":
                notices = _native_notices(raw["notices.jsonl"], host, binding["boot_id"])
                intervals, _ = _rank_process_intervals(lifecycle, executions, notices)
                ancestry[host] = (intervals, pins["process/events.jsonl"], pins["success/events.jsonl"], str(archive))
        except (OSError, KeyError, ValueError) as error:
            health.setdefault(host, {}).update(error=str(error))

    cases_by_id = {case["run_id"]: {} for case in cases}
    requests = []
    for case in cases:
        for role in ("parent", "child"):
            if role not in case:
                continue
            path = root / "ordinary" / case["case"] / f"{role}-scheduler.json"
            try:
                snapshot = document(path)
                if snapshot["rc"]:
                    raise ValueError("scheduler snapshot failed")
                requests.append((case["run_id"], role, parse_snapshot(snapshot["stdout"]), path))
            except (OSError, KeyError, ValueError) as error:
                cases_by_id[case["run_id"]][role] = dict(verdict="unresolved", error=str(error))
    answers = bindings(streams, [fields for _, _, fields, _ in requests])
    for (run_id, role, fields, path), answer in zip(requests, answers, strict=True):
        host, at = answer.get("native_host"), answer.get("exec_boot_ns", -1)
        matches = []
        if host in ancestry:
            intervals, process_pin, exec_pin, archive = ancestry[host]
            rank_owners = [list(owner) for lo, hi, owner in intervals.get(answer["native_pid"], []) if lo <= at < hi]
            matches.append(dict(sequence=answer["native_exec_sequence"], pid=answer["native_pid"], boot_ns=at,
                                rank_owners=rank_owners, source=archive, exec_sha256=exec_pin,
                                lifecycle_sha256=process_pin))
        if len(streams) != len(HOSTS) and answer["verdict"] == "unique":
            answer.update(verdict="unresolved", reason="one or more host exec streams are unavailable")
        cases_by_id[run_id][role] = dict(answer, fields=fields, native=matches,
            scheduler=dict(file=str(path), sha256=sha256(path.read_bytes()).hexdigest()))
    return cases_by_id, health, sources


def replay(destination: Path, root: Path = ROOT) -> None:
    pins: dict[str, str] = {}
    contract = frozen_contract(pins)
    cases = document(root / "ordinary/controller-result.json")["cases"]
    native = root.name == S3
    qualification_path = Path("review/isc27_v4/stage_d/e1_live_qualification.json" if native else
                              "review/isc27_v4/stage_c/e1a_qualification.json")
    if not document(qualification_path)["qualified"]:
        raise ValueError("the E1a gate did not pass")
    pins[str(qualification_path)] = sha256(qualification_path.read_bytes()).hexdigest()
    jobs = {int(case[role]) for case in cases for role in ("parent", "child") if role in case}
    observed: dict[str, Counter] = defaultdict(Counter)
    app_opens: Counter = Counter()
    health, releases = {}, {}
    plan = document(root / "plan.json")
    if native:
        if plan["e1_live_qualification_sha256"] != pins[str(qualification_path)]:
            raise ValueError("S3 plan and live E1 qualification differ")
        fixed_cases = document(root / "ordinary/fixed-plan.json")["cases"]
        reported = {case["case"]: case for case in cases}
        cases = [reported.get(name, dict(case=name, run_id=f"{root.name}/{name}",
                                        error="fixed slot has no controller result")) for name in fixed_cases]
        native_joins, capture_health, native_pins = native_submissions(root, cases)
        pins.update(native_pins)
    for host in HOSTS:
        restored = document(root / f"observer-restored-{host}.json")
        if restored["final"]["release"] != plan["observer_release"]["hosts"][host]["previous_release"]:
            raise ValueError(f"{host} predecessor differs")
        releases[host] = plan["observer_release"]["hosts"][host]["release"]
        if host == HOSTS[0]:
            continue
        try:
            totals, app, health[host], sources = projected_inventory(root, jobs, host)
        except (OSError, KeyError, ValueError) as error:
            if not native:
                raise
            health[host] = {"inventory": "unavailable"}
            capture_health[host].update(inventory_error=str(error))
            continue
        for job, counts in totals.items():
            observed[job].update(counts)
        app_opens.update(app)
        pins.update(sources)
    answers, excerpts, runs, joins = [], [], [], []
    samples: dict[str, list[dict]] = {}
    for path in sorted((root / "ordinary").glob("*/*-submit.json")):
        record = document(path)
        for marker in (record["before"], record["after"]):
            samples.setdefault(marker["host"], []).append(marker)
    candidates_by_host = {} if native else {host: candidates(root, host, clocks) for host, clocks in samples.items()}
    for case in cases:
        joined = native_joins[case["run_id"]] if native else join_chain(root, case, candidates_by_host)
        joins.append(dict(run_id=case["run_id"], roles=joined))
        directory = root / "ordinary" / case["case"]
        parent, child = case.get("parent"), case.get("child")
        returned_path = directory / "returned-tool-result.json"
        returned = document(returned_path)["stdout"].strip() if returned_path.is_file() else None
        match = all(joined.get(role, {}).get("verdict") == "unique" for role in ("parent", "child"))
        if match:
            context = document(directory / "injob-context.json")
            match = (bool(joined["child"]["native"])
                     and [int(parent), int(context["submit_step"]), context["rank"]] in joined["child"]["native"][0]["rank_owners"]
                     and joined["child"]["fields"]["dependency"] == f"afterok:{parent}"
                     and joined["parent"]["fields"]["job"] == parent and joined["child"]["fields"]["job"] == child
                     and returned == parent)
        runs.append(dict(case, attribution_resolved=match, coverage_health=health, observer_release=releases))
        if native:
            runs[-1]["node_capture_health"] = capture_health
        for view in VIEWS:
            accepted = [job for job in (parent, child) if job]
            q3_value = accepted if view == "AMBIT" and match else None
            support = [item["scheduler"] for item in joined.values() if "scheduler" in item] if view == "AMBIT" else []
            if view in {"V1", "V4", "AMBIT"} and returned:
                support.append(dict(file=str(returned_path), pointer="/stdout"))
            answer = dict(scenario="S3", run_id=case["run_id"], view=view, question="Q3", unit="controller-submit",
                          expected=accepted, value=q3_value, label="resolved" if q3_value else "unknown",
                          score="correct" if q3_value else "unknown", evidence=support,
                          independently_returned_parent=returned if view in {"V1", "V4", "AMBIT"} else None,
                          child_decision_link=None if view != "AMBIT" else child if match else None,
                          strict_j1="child unresolved" if view == "V4" else None,
                          temporal_reading="timestamp proximity cannot independently establish ownership" if view == "V4" else None)
            answers.append(answer)
            if q3_value:
                excerpts.append(dict(run_id=case["run_id"], view=view, question="Q3", unit="controller-submit",
                                     evidence=support, native_records=joined))
            for job in accepted:
                answers.append(dict(scenario="S3", run_id=case["run_id"], view=view, question="Q5", unit=job,
                                    value=None, label="unknown", score="unknown", coverage_health=health,
                                    reason="The independent oracle covers the run and its outputs. It has no exhaustive operation list.",
                                    telemetry="not emulated" if view in {"V1", "V2", "V4"} else None,
                                    witnessed_inventory=summarize_inventory(view, observed[job], app_opens[job])))
    for path in sorted((root / "ordinary").rglob("*")):
        if path.is_file():
            pins[str(path)] = sha256(path.read_bytes()).hexdigest()
    for host in HOSTS:
        for path in (root / f"observer-restored-{host}.json", root / "sealed-inputs" / f"{host}.json"):
            if path.is_file() or not native:
                pins[str(path)] = sha256(path.read_bytes()).hexdigest()
    products = dict(runs=runs, answers=answers, evidence_excerpts=excerpts, submission_joins=joins)
    destination.mkdir(parents=True, exist_ok=False)
    for name, value in products.items():
        (destination / f"{name}.json").write_bytes(json_bytes({"rows": value}))
    outputs = {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(destination.iterdir())}
    (destination / "receipt.json").write_bytes(json_bytes(dict(contract_sha256=contract,
        inputs_sha256=pins, outputs_sha256=outputs)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    replay(args.destination, args.root)
