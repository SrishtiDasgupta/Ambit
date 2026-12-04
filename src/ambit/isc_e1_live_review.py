"""Verify live E1 submissions against sealed stdout and scheduler evidence."""
from __future__ import annotations

import json
from pathlib import Path
import argparse

from .isc_e1_live_plan import RETRY, RUN, pin
from .isc_e1_native import bindings
from .isc_e1_qualification_probe import HOSTS
from .isc_e1a_binding import parse_snapshot
from .isc_e1a_replay import ROLES
from .isc_scenario_stage_b_recheck import captures, document
from .study_history_noaa import life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals


def review(root: Path) -> dict:
    plan = document(root / "plan.json")
    ordinary = root / "ordinary"
    result = document(ordinary / "controller-result.json")
    context = document(ordinary / "injob-context.json")
    native, health = [], {}
    rank_intervals = {}
    for host in sorted(HOSTS):
        audit_path = root.parent / f"obs-audit-{root.name.removeprefix('ambit-')}-{host}.json"
        audit = document(audit_path)
        storage = audit["capture_terminal"]["storage"]
        row = dict(missing_delivery_terminals=sorted(storage["streams"].keys() -
                                                    storage["archive_terminal_receipts"].keys()),
                   capture_errors=audit["capture_terminal"]["errors"])
        health[host] = row
        try:
            archive, raw, pins, receipt = captures(root, host)
            binding, _, lifecycle, successful = life_sources(raw)
            if (audit != receipt["audit"] or binding["source_host"] != host or
                    audit["release_id"] != plan["observer_release"]["hosts"][host]["release"]):
                raise ValueError("capture identity or staged release differs")
            sources = receipt["replay"]["native_source_audit"]["sources"]
            row.update(status={name: source["status"] for name, source in sources.items()},
                       archive=str(archive), exec_sha256=pins["success/events.jsonl"])
            if sources["success"]["status"] == "clean":
                native.append(raw["success/events.jsonl"])
            if sources["process"]["status"] == sources["success"]["status"] == "clean":
                notices = _native_notices(raw["notices.jsonl"], host, binding["boot_id"])
                rank_intervals[host], _ = _rank_process_intervals(lifecycle, successful, notices)
        except (OSError, ValueError, KeyError) as error:
            row["error"] = str(error)

    controls = {}
    receipts = []
    for role in ROLES:
        try:
            live = ordinary / f"{role}-scheduler.json"
            snapshot = document(live)
            if snapshot["rc"] or not result.get(role):
                raise ValueError("live scheduler receipt is missing or unsuccessful")
            fields = parse_snapshot(snapshot["stdout"])
            receipts.append((role, fields, live))
        except (OSError, ValueError, KeyError) as error:
            controls[role] = dict(verdict="unresolved", error=str(error))
    answers = bindings(native, [fields for _, fields, _ in receipts])
    for (role, fields, live), row in zip(receipts, answers, strict=True):
        submit_path = ordinary / f"{role}-submit.json"
        submit = document(submit_path)
        before, after = submit["before"], submit["after"]
        at = row.get("exec_boot_ns", -1)
        witness_matches = (fields["job"] == result[role] and fields["job"] == submit["stdout"].strip().split(";", 1)[0]
                           and before["boot_id"] == after["boot_id"] == row.get("native_boot_id")
                           and before["host"] == after["host"] == row.get("native_host")
                           and before["boot_high"] <= at <= after["boot_low"])
        rank = (int(context["job"]), int(context["step"]), context["rank"])
        rank_matches = any(low <= at < high and owner == rank for low, high, owner in
                           rank_intervals.get(row.get("native_host"), {}).get(row.get("native_pid"), []))
        controls[role] = dict(row, independent_match=witness_matches, in_job_rank_match=rank_matches,
                              scheduler_fields=fields, scheduler_sha256=pin(live), submit_sha256=pin(submit_path))
    positives = all(row.get("verdict") == "unique" and row.get("independent_match") for row in controls.values())
    in_job = all(controls[role].get("in_job_rank_match") for role in ("injob", "collision-a", "collision-b"))
    first, second = (controls[role] for role in ("collision-a", "collision-b"))
    a, b = first.get("scheduler_fields", {}), second.get("scheduler_fields", {})
    contention = (first.get("verdict") == second.get("verdict") == "unique" and a["job"] != b["job"]
                  and first["native_exec_sequence"] != second["native_exec_sequence"]
                  and a["submit_ns"] == b["submit_ns"]
                  and a["alloc_sid"] == b["alloc_sid"] == context["control_session"])
    accounting = len(result["accounting"]) == len(ROLES) and set(result["accounting"].values()) == {"COMPLETED"}
    return dict(schema="ambit.isc-e1-live-qualification/v1", run_id=root.name, controls=controls, capture_health=health,
                qualified=bool(len(native) == len(HOSTS) and positives and in_job and contention and accounting),
                contention_verified=contention, in_job_rank_verified=in_job, accounting_complete=accounting,
                controller_result=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", choices=(RUN, RETRY))
    target = Path("review/isc27_v4/stage_d/e1_live_qualification.json")
    result = review(Path("temp") / parser.parse_args().run)
    with target.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(target)
    raise SystemExit(0 if result["qualified"] else 1)
