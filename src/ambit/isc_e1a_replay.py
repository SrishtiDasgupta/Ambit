"""Reconcile E1a platform qualification with authenticated native exec evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from .isc_e1a_binding import bind, boot_interval, parse_snapshot
from .isc_scenario_stage_b_recheck import captures
from .schemas.process_sensor_records import ExecEvent
from .study_history_noaa import life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals

ROOT = Path("temp/ambit-worker-profiles-isc-e1a")
ROLES = ("login", "parent", "injob", "collision-a", "collision-b")


def document(path: Path) -> dict:
    return json.loads(path.read_bytes())


def candidates(root: Path, host: str, witnesses: list[dict]) -> tuple[list[dict], dict]:
    archive, raw, pins, receipt = captures(root, host)
    binding, _, lifecycle, successful = life_sources(raw)
    health = receipt["replay"]["native_source_audit"]["sources"]
    result = dict(boot_id=binding["boot_id"], host=host, source_sha256=pins["success/events.jsonl"],
                  lifecycle_sha256=pins["process/events.jsonl"], archive=str(archive),
                  process_status=health["process"]["status"], exec_status=health["success"]["status"])
    if (result["process_status"] != "clean" or result["exec_status"] != "clean"
            or binding["source_host"] != host or any(w["boot_id"] != binding["boot_id"] for w in witnesses)):
        return [], result
    before, after = min(witnesses, key=lambda w: w["boot_low"]), max(witnesses, key=lambda w: w["boot_high"])
    notices = _native_notices(raw["notices.jsonl"], host, binding["boot_id"])
    steps, _ = _rank_process_intervals(lifecycle, successful, notices)
    comparable = []
    for event in successful:
        if event.filename != b"/usr/bin/sbatch" or event.filename_truncated:
            continue
        clock = boot_interval(event.boot_ns, before, after)
        if clock is None:
            continue
        # The same exec tracepoint is sampled separately by the two unchanged
        # collectors. Require a unique same-task, same-cgroup occurrence.
        uid_events = [record for record in lifecycle if isinstance(record.event, ExecEvent)
                      and record.event.pid == event.exec_pid and record.common.tgid == event.tgid
                      and record.common.cgroup_id == event.cgroup_id and record.event.filename == event.filename
                      and abs(record.common.boot_ns - event.boot_ns) <= 100_000]
        uid = uid_events[0].common.uid if len(uid_events) == 1 else None
        comparable.append(dict(host=host, boot_id=binding["boot_id"], pid=event.tgid,
            sequence=event.sequence, boot_ns=event.boot_ns, realtime_lo=clock[0], realtime_hi=clock[1],
            argv=tuple(arg.decode("utf-8", "surrogateescape") for arg in event.observed_argv)
            if event.observed_argv is not None else None, uid=uid,
            uid_lifecycle_sequence=uid_events[0].common.sequence if uid is not None else None,
            rank_owners=[list(task) for lo, hi, task in steps.get(event.tgid, []) if lo <= event.boot_ns < hi]))
    return comparable, result


def qualification(root: Path = ROOT) -> dict:
    ordinary = root / "ordinary"
    result = document(ordinary / "controller-result.json")
    context_path = ordinary / "injob-context.json"
    context = document(context_path) if context_path.is_file() else {}
    receipts = {}
    witnesses_by_host: dict[str, list[dict]] = {}
    for role in ROLES:
        submit, capture = (ordinary / f"{role}-{kind}.json" for kind in ("submit", "scheduler"))
        if not submit.is_file() or not capture.is_file():
            continue
        original, snapshot = document(submit), document(capture)
        for record in (original, snapshot):
            for point in (record["before"], record["after"]):
                witnesses_by_host.setdefault(point["host"], []).append(point)
        if snapshot["rc"] == 0:
            try:
                fields = parse_snapshot(snapshot["stdout"])
            except (KeyError, ValueError):
                continue
            receipts[role] = (fields, capture, original)
    platforms = {host: candidates(root, host, witnesses) for host, witnesses in witnesses_by_host.items()}
    joined = {}
    for role, (fields, filename, original) in receipts.items():
        values = platforms.get(fields["host"])
        verdict = bind(fields, values[0], values[1]["boot_id"]) if values else {"verdict": "unresolved", "candidate_sequences": []}
        native = [event for event in values[0] if event["sequence"] in verdict["candidate_sequences"]] if values else []
        # The fixed submit receipt is used only after matching to check the
        # unique association against independently bounded control execution.
        witness_match = bool(len(native) == 1 and
            original["before"]["boot_high"] <= native[0]["boot_ns"] <= original["after"]["boot_low"] and
            tuple(original["argv"]) == native[0]["argv"])
        joined[role] = dict(verdict, independent_match=witness_match, scheduler_fields=fields,
                           live_receipt=str(filename), live_receipt_sha256=sha256(filename.read_bytes()).hexdigest(),
                           native=native, source=values[1] if values else None)
    a, b = (joined.get(role, {}) for role in ("collision-a", "collision-b"))
    collision_ok = (a.get("verdict") == b.get("verdict") == "ambiguous"
                    and len(a["candidate_sequences"]) == 2 and a["candidate_sequences"] == b["candidate_sequences"]
                    and a["scheduler_fields"]["submit_ns"] == b["scheduler_fields"]["submit_ns"]
                    and a["scheduler_fields"]["alloc_sid"] == b["scheduler_fields"]["alloc_sid"] == context.get("control_session"))
    injob, login = joined.get("injob", {}), joined.get("login", {})
    rank_ok = any([int(context["job"]), int(context["step"]), context["rank"]] in item["rank_owners"]
                  for item in injob.get("native", []) if context)
    positive = all(row.get("verdict") == "unique" and row.get("independent_match") for row in (login, injob))
    accountability = len(result["accounting"]) == 5 and set(result["accounting"].values()) == {"COMPLETED"}
    return dict(schema="ambit.isc-e1a-qualification/v1", qualified=bool(positive and rank_ok and collision_ok and accountability),
                login_verified=bool(login.get("independent_match")), injob_parent_rank_verified=rank_ok,
                contention_verified=collision_ok, accounting_complete=accountability,
                controls=joined, controller_result=result,
                successful_exec_uid="absent in successful-exec schema; unique native lifecycle exec UID used when available")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    with args.destination.open("x", encoding="utf-8") as file:
        json.dump(qualification(), file, indent=2, sort_keys=True)
        file.write("\n")
