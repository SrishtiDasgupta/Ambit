"""Reconcile the scoped E1 live controls against scheduler and native evidence."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_e1_native import bindings
from .isc_e1a_binding import parse_snapshot
from .isc_scope_acceptance import archive_closure, canonical_bytes, pin
from .isc_scope_admission import assess_binding, audit_job_bindings
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .worker_profile_replay import _native_notices, _rank_process_intervals

LOGIN = "white-lion-login"
WORKER = "white-lion-node4"
ROLES = ("login", "parent", "injob", "collision-a", "collision-b")
CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}


def review(root: Path) -> dict:
    pins = {}

    def evidence(name: str) -> bytes:
        data = (root / name).read_bytes()
        pins[name] = pin(data)
        return data

    def document(name: str) -> dict:
        return json.loads(evidence(name))

    wrappers = {host: document(f"e1-result-{host}.json") for host in (LOGIN, WORKER)}
    errors = {host: record.get("stderr") for host, record in wrappers.items() if record.get("rc") != 0}
    if errors:
        return dict(qualified=False, operator_errors=errors, inputs_sha256=pins)
    captures = {host: json.loads(record["stdout"]) for host, record in wrappers.items()}
    closure = archive_closure({LOGIN: CHANNELS, WORKER: CHANNELS}, captures)
    worker = captures[WORKER]
    boot = worker["terminal"]["boot_id"]
    ordinary = document("e1-ordinary-controller-result.json")
    context = document("e1-ordinary-injob-context.json")
    if context["job"] != worker["job"] or ordinary.get("error"):
        raise ValueError("the E1 parent and independent controller disagree")
    snapshots = [parse_snapshot(document(f"e1-ordinary-{role}-scheduler.json")["stdout"]) for role in ROLES]
    streams = {host: evidence(f"e1-{host}-success.jsonl") for host in (LOGIN, WORKER)}
    process = decode_process_sensor_stream(evidence(f"e1-{WORKER}-process.jsonl"))
    successful = [item for item in decode_successful_exec_with_stdout(streams[WORKER])
                  if isinstance(item, TrustedSuccessfulExecObservation)]
    notice_bytes = evidence(f"e1-{WORKER}-notices-notices.jsonl")
    notices = _native_notices(notice_bytes, WORKER, boot)
    if not notices or {str(notice["job_id"]) for notice in notices} != {context["job"]}:
        raise ValueError("the scoped notice journal fails the exact parent job check")
    intervals, _ = _rank_process_intervals(process, successful, notices)
    coverage = worker["terminal"]["binding_coverage"]
    timing = assess_binding(capture_started_ns=coverage["capture_started_boottime_ns"],
        cgroup_first_seen_ns=coverage["cgroup_first_seen_boottime_ns"],
        binding_ready_ns=coverage["binding_ready_boottime_ns"],
        cgroup_absent_at_start="cgroup-appeared-after-capture-start" in coverage["flags"],
        event_times_ns=(notice["callback_ns"] for notice in notices))
    admission = audit_job_bindings({context["job"]: {WORKER}}, {context["job"]: {WORKER: timing}})
    rank = (int(context["job"]), int(context["step"]), context["rank"])
    controls = {}
    for role, snapshot, result in zip(ROLES, snapshots, bindings(streams.values(), snapshots), strict=True):
        submit = document(f"e1-ordinary-{role}-submit.json")
        before, after = submit["before"], submit["after"]
        stamp = result.get("exec_boot_ns", -1)
        source = result.get("native_host")
        independent = (ordinary.get(role) == snapshot["job"] == submit["stdout"].strip().split(";", 1)[0]
                       and before["host"] == after["host"] == source
                       and before["boot_id"] == after["boot_id"] == result.get("native_boot_id")
                       and before["boot_high"] <= stamp <= after["boot_low"])
        attributed = any(begin <= stamp < end and observed == rank for begin, end, observed in
                         intervals.get(result.get("native_pid"), ())) if source == WORKER else False
        controls[role] = dict(result, independent_match=independent, in_job_rank_match=attributed,
                              scheduler_fields=snapshot)

    first, second = (controls[role] for role in ("collision-a", "collision-b"))
    contention = (first["verdict"] == second["verdict"] == "unique" and first["job"] != second["job"]
                  and first["native_exec_sequence"] != second["native_exec_sequence"]
                  and first["scheduler_fields"]["submit_ns"] == second["scheduler_fields"]["submit_ns"]
                  and first["scheduler_fields"]["alloc_sid"] == second["scheduler_fields"]["alloc_sid"]
                  == context["control_session"])
    success = (not closure and admission["accepted"] and contention and worker["stack_restored"]
               and worker["notice_receiver_rc"] == 0 and captures[LOGIN]["controller_rc"] == 0
               and all(capture["terminal"]["capture_lifecycle_complete"] for capture in captures.values())
               and all(r["verdict"] == "unique" and r["independent_match"] for r in controls.values())
               and all(controls[role]["in_job_rank_match"] for role in ROLES[2:])
               and len(ordinary["accounting"]) == len(ROLES)
               and set(ordinary["accounting"].values()) == {"COMPLETED"})
    return dict(qualified=bool(success), controls=controls, contention_verified=contention, closure=closure,
                worker_admission=admission, inputs_sha256=pins, captures=captures)


if __name__ == "__main__":
    result = review(Path(sys.argv[1]))
    Path(sys.argv[2]).write_bytes(canonical_bytes(result))
    raise SystemExit(0 if result["qualified"] else 1)
