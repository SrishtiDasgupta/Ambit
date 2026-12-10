"""Orchestrate the frozen E3c submission-storm assignment and audit its joins."""
from __future__ import annotations

import argparse
from functools import partial
import gzip
import hashlib
import json
from pathlib import Path
import time

from . import isc_e2b_scoped as operator
from .isc_e3_qualify import COHORT, PLAYBOOK, ROOT
from .isc_e3_scaling import ASSIGNMENTS, DEST as SCALING, placement
from .isc_e3_storm_site import LOGIN, ORIGIN, PAYLOAD, names
from .isc_e1_native import bindings, submission_witnesses
from .isc_scope_acceptance import archive_closure
from .schemas.process_sensor_records import ExitEvent, ProcessLifecycleEvent
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

EXPORT = ROOT / "storm"
BASE = SCALING.parent
DEST = BASE / "e3c_submission_storm"
FINGERPRINT = SCALING / "platform-fingerprint.json"
HOSTS = (LOGIN, ORIGIN)


def schedule(assigned: list[dict]) -> list[dict]:
    expected = {(replication, concurrency) for replication in range(1, 4) for concurrency in (10, 50, 100)}
    ordered = [(row["replication"], row["concurrency"]) for row in assigned]
    if set(ordered) != expected or len(ordered) != 9:
        raise ValueError("the E3c assignment does not contain every frozen cell")
    rows = []
    for row in assigned:
        count = row["concurrency"]
        if (row["inside_admitted_jobs"], row["login"], row["required_exact_e1_and_admission"]) != (count // 2, count // 2, count):
            raise ValueError("the frozen E3c ledger needs equal submission origins")
        rows.append(dict(row, label=f"isc-e3c-{count}-{row['replication']}"))
    return rows


def peak(intervals: list[tuple[int, int]]) -> int:
    events = sorted((point, change) for start, stop in intervals if start < stop for point, change in ((start, 1), (stop, -1)))
    active = maximum = 0
    for _, change in events:
        active += change
        maximum = max(maximum, active)
    return maximum


def overlap(rows: list[dict], release: dict) -> dict:
    low = release["send_ns"] - release["remote_release_ns"]
    high = release["receive_ns"] - release["remote_release_ns"]
    lower, upper = [], []
    for row in rows:
        start, end = row["native_exec_boot_ns"], row["native_exit_boot_ns"]
        if row["host"] == LOGIN:
            lower.append((start, end))
            upper.append((start, end))
        else:
            drift_ns = max(abs(start - release["remote_release_ns"]), abs(end - release["remote_release_ns"])) // 1000
            lower.append((start + high + drift_ns, end + low - drift_ns))
            upper.append((start + low - drift_ns, end + high + drift_ns))
    return dict(observed_peak_min=peak(lower), observed_peak_max=peak(upper),
                release_round_trip_ns=release["receive_ns"] - release["send_ns"],
                release_offset_bounds_ns=[low, high],
                exit_lifetimes_used=len(rows), clock_drift_bound_ppm=1000)


def assess(spec: dict, hosts: dict, source: Path, frozen: dict) -> dict:
    label, half = spec["label"], spec["concurrency"] // 2
    coverage = archive_closure(dict.fromkeys(HOSTS, operator.DEFAULT_CHANNELS), hosts)
    login = hosts.get(LOGIN) or {}
    origin = hosts.get(ORIGIN) or {}
    proof = login.get("adjudication", {})
    parent = proof.get("worker_parent")
    payloads = login.get("payloads", {})
    live = proof.get("scheduler", {})
    launch = proof.get("independent_attempts", {})
    expected = {name: host for role, host in (("login", LOGIN), ("worker", ORIGIN))
                for name in names(label, role, half)}
    issues = list(coverage)
    if set(launch) != set(expected) or set(proof.get("intent", {})) != set(expected):
        issues.append(dict(issue="independent intended and attempted names differ"))
    if (login.get("controller_rc") != 0 or proof.get("error")
            or proof.get("worker_rank") != 0 or proof.get("worker_step") != "0"
            or (origin.get("admission_parent") or {}).get("chain") != [parent] or not parent
            or not origin.get("stack_restored") or origin.get("notice_receiver_rc") != 0):
        issues.append(dict(issue="origin controller or parent release did not verify", error=proof.get("error")))
    for host in HOSTS:
        capture = hosts.get(host, {})
        if ((capture.get("release") or {}).get("artifacts") != frozen["hosts"][host]["artifact_hashes"]
                or set((capture.get("cadence") or {}).get("nominal_milliseconds", {}).values()) != {100}
                or not (capture.get("terminal") or {}).get("capture_lifecycle_complete")
                or capture.get("archive_export_error")):
            issues.append(dict(host=host, issue="F2 origin capture, cadence or archive does not verify"))

    streams = []
    exits = {}
    seen = []
    for host in HOSTS:
        try:
            raw = (source / f"{host}-success.jsonl").read_bytes()
            records = decode_successful_exec_with_stdout(raw)
            if records[0].source_host != host or records[-1].status.value != "stopped":
                raise ValueError("native success source did not close cleanly")
            streams.append(raw)
            seen.extend((job, ctx.source_host) for job, (ctx, _, _) in submission_witnesses(records))
            process_records = decode_process_sensor_stream((source / f"{host}-process.jsonl").read_bytes())
            if process_records[0].node_name != host or process_records[0].boot_id != records[0].boot_id:
                raise ValueError("native process and success sources have different identity")
            for row in process_records:
                if isinstance(row, ProcessLifecycleEvent) and isinstance(row.event, ExitEvent):
                    exits.setdefault((host, row.event.pid), []).append(row.common.boot_ns)
        except (OSError, ValueError) as error:
            issues.append(dict(host=host, issue="native origin replay failed", error=str(error)))
    offline = {row["job"]: row for row in bindings(streams, [w["fields"] for w in live.values()])}
    item_rows = []
    verified_ids = set()
    for name, host in expected.items():
        attempt = launch.get(name, {})
        job = attempt.get("job")
        native = offline.get(job, {})
        admission = proof.get("decisions", {}).get(job, {})
        chain = [parent, job] if host == ORIGIN else [job]
        row = dict(name=name, host=host, job=job, independent=attempt, scheduler=live.get(job),
                   archived_binding=native, live_admission=admission)
        item_rows.append(row)
        binding = admission.get("binding", {})
        intended = proof.get("intent", {}).get(name, {})
        fields = (row["scheduler"] or {}).get("fields", {})
        if (not job or job in verified_ids or seen.count((job, host)) != 1
                or native.get("verdict") != "unique" or native.get("native_host") != host
                or native.get("native_pid") != attempt.get("pid") or binding != native
                or attempt.get("host") != host or attempt.get("argv") != intended.get("argv")
                or fields.get("state") != "PENDING" or fields.get("name") != name
                or admission.get("admitted") is not True or admission.get("chain") != chain):
            issues.append(dict(name=name, job=job, issue="wrong, duplicate or missing binding or admission"))
            continue
        verified_ids.add(job)
        row["verified"] = True
        row["native_exec_boot_ns"] = native["exec_boot_ns"]
        possible = [end for end in exits.get((host, native["native_pid"]), []) if end >= row["native_exec_boot_ns"]]
        if possible:
            row["native_exit_boot_ns"] = min(possible)
        else:
            issues.append(dict(name=name, job=job, issue="missing same-host sbatch process exit"))
    allowed = verified_ids | ({parent} if parent else set())
    extras = [(job, host) for job, host in seen if job not in allowed]
    if extras:
        issues.append(dict(issue="extra or unmatched observed submissions", rows=extras))
    accounted = {line[0] for line in payloads.get("accounting", []) if line[1:3] == ["COMPLETED", "0:0"]
                 and line[4] == PAYLOAD}
    if set(payloads.get("released", ())) != verified_ids or not verified_ids <= accounted or not payloads.get("terminal_complete"):
        issues.append(dict(issue="held payload release or Slurm accounting was incomplete"))
    lifetimes = [row for row in item_rows if "native_exit_boot_ns" in row]
    timing = overlap(lifetimes, proof["login_release"]) if proof.get("login_release") else None
    return dict(passed=not issues, issues=issues, exact_bindings=len(verified_ids), launches=item_rows,
                expected_submissions=len(expected), peak=timing)


def run(qualification: bool = False) -> None:
    receipt = operator.load(BASE / "e3b_open_rate" / "receipt.json")
    if receipt["attempted"] != 16:
        raise ValueError("E3b must finish before E3c starts")
    pin = operator.load(FINGERPRINT)
    if operator.sha(operator.F2) != pin["release_sha256"]:
        raise ValueError("frozen F2 release manifest has changed")
    plan = schedule(operator.load(ASSIGNMENTS)["e3_submission_storm"])
    stage = DEST / "qualification" if qualification else DEST
    if qualification:
        plan = [dict(concurrency=2, label="isc-e3c-2-1-q1")]
    EXPORT.mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)
    verify = partial(placement, frozen=pin)
    platform = {host: dict(pin["hosts"][host],
                          packages_sha256=hashlib.sha256(json.dumps(pin["hosts"][host]["packages"], sort_keys=True).encode()).hexdigest())
                for host in HOSTS}
    nonce = time.time_ns()
    rows = []
    for spec in plan:
        label = spec["label"]
        folder = EXPORT / label
        archived = stage / f"{label}.json.gz"
        if archived.is_file():
            rows.append(json.loads(gzip.decompress(archived.read_bytes())))
            continue
        folder.mkdir()
        before = operator.prior.live_layout(f"probe-{time.time_ns()}", ROOT, expected_hosts=COHORT)
        verify(before)
        reserved = operator.launch((LOGIN,), PLAYBOOK / "isc_e3_reservation.yml", dict(e3_reservation_action="reserve"),
                                   folder / "reserve.log")
        if reserved:
            raise RuntimeError(f"E3c could not reserve an idle cluster for {label}")
        try:
            rc = operator.launch(HOSTS, PLAYBOOK / "isc_e3_storm.yml",
                                 dict(item_spec=dict(spec, platform=platform)), folder / "ansible.log")
            hosts = {}
            wrap_errors = []
            for host in HOSTS:
                path = folder / f"{host}.json"
                wrapper = operator.load(path) if path.is_file() else {}
                if wrapper.get("rc") == 0:
                    hosts[host] = json.loads(wrapper["stdout"])
                else:
                    wrap_errors.append(dict(host=host, issue=wrapper.get("stderr") or "operator response missing"))
            result = assess(spec, hosts, folder, pin)
            result["issues"].extend(wrap_errors)
            result["passed"] = not result["issues"]
        finally:
            released = operator.launch((LOGIN,), PLAYBOOK / "isc_e3_reservation.yml", dict(e3_reservation_action="release"),
                                        folder / "release.log")
        after = operator.prior.live_layout(f"probe-{time.time_ns()}", ROOT, expected_hosts=COHORT)
        verify(after)
        logs = {}
        for file in sorted(folder.iterdir()):
            if file.is_file():
                packed = stage / f"{label}-{file.name}.gz"
                packed.write_bytes(gzip.compress(file.read_bytes(), mtime=0))
                logs[packed.name] = operator.sha(packed)
        row = dict(spec, result=result, hosts=hosts, ansible_rc=rc, reservation_release_rc=released,
                   layout_before=before, layout_after=after, raw_sha256=logs)
        archived.write_bytes(gzip.compress((json.dumps(row, sort_keys=True) + "\n").encode(), mtime=0))
        rows.append(row)
        verdict = "passed" if result["passed"] else "failed"
        print(label, verdict, result["exact_bindings"], "/", spec["concurrency"], flush=True)
        if released or (qualification and not result["passed"]):
            break
    lines = ["# E3c submission storm", "",
             "F2 captured the submitting processes on login and node6. Held jobs were adjudicated while live.",
             "The fixed no-op payloads on node7 were checked with Slurm accounting.",
             "", "| Item | Assigned submissions | Verified bindings | Result |", "| --- | ---: | ---: | --- |"]
    for row in rows:
        result = row["result"]
        lines.append(f"| {row['label']} | {row['concurrency']} | {result['exact_bindings']} "
                     f"| {'Passed' if result['passed'] else 'Failed'} |")
    (stage / "summary.md").write_text("\n".join(lines) + "\n")
    output = dict(assigned=len(plan), attempted=len(rows), passed=sum(row["result"]["passed"] for row in rows),
                  release_sha256=operator.sha(operator.F2), frozen_assignment_sha256=operator.sha(ASSIGNMENTS),
                  fingerprint_sha256=operator.sha(FINGERPRINT),
                  files_sha256={str(path.relative_to(stage)): operator.sha(path) for path in sorted(stage.rglob("*"))
                                if path.is_file() and path.name != "receipt.json"})
    new = stage / f"receipt-{nonce}.json"
    operator.save(new, output)
    new.replace(stage / "receipt.json")
    if (qualification and output["passed"] != 1) or output["attempted"] != len(plan) or any(row["reservation_release_rc"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qualification", action="store_true")
    args = cli.parse_args()
    run(args.qualification)
