"""Audit each assigned submission in the retained E3c 50-way cohorts."""
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import gzip
import json

from src.ambit.isc_e1_native import submission_witnesses
from src.ambit.isc_e3_storm_site import names
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_record

ROOT = Path(__file__).parent
STORM = ROOT.parent / "e3c_submission_storm"
ORIGINS = {"login": "white-lion-login", "worker": "white-lion-node6"}


def audit(label):
    packed = (STORM / (label + ".json.gz")).read_bytes()
    item = json.loads(gzip.decompress(packed))
    login = item["hosts"][ORIGINS["login"]]
    live = login["adjudication"]
    payloads = login["payloads"]
    expected = {name: host for origin, host in ORIGINS.items() for name in names(label, origin, 25)}
    accounting = {row[0]: row[1:] for row in payloads["accounting"] if row[0].isdigit()}
    native_by_name = {}
    health = {}
    for host in ORIGINS.values():
        raw = STORM / (label + f"-{host}-success.jsonl.gz")
        packed_raw = raw.read_bytes()
        pin = sha256(packed_raw).hexdigest()
        if pin != item["raw_sha256"][raw.name]:
            raise ValueError(f"{raw.name}: source digest differs")
        native = [decode_trusted_successful_exec_record(line)
                  for line in gzip.decompress(packed_raw).splitlines(keepends=True)]
        health[host] = dict(archive=raw.name, sha256=pin, status=native[-1].status.value,
                            ring_reservation_failures=native[-1].ring_reservation_failures,
                            capture_closed=item["hosts"][host]["terminal"]["capture_lifecycle_complete"])
        for job, (context, event, stdout) in submission_witnesses(native):
            argv = [arg.decode() for arg in event.observed_argv or ()]
            name = next((arg.split("=", 1)[1] for arg in argv if arg.startswith("--job-name=")), None)
            if name in expected:
                if name in native_by_name or job not in accounting or context.source_host != host:
                    raise ValueError(f"{label}: conflicting native witness for {name}")
                native_by_name[name] = dict(job=job, host=host, boot_id=context.boot_id,
                                            pid=event.tgid, exec_sequence=event.sequence,
                                            exec_boot_ns=event.boot_ns, stdout_boot_ns=stdout.boot_ns)
    if {r["job"] for r in native_by_name.values()} != set(accounting) or len(native_by_name) != len(accounting):
        raise ValueError(f"{label}: native witnesses and accounting do not cover the same held jobs")

    rows = []
    for name, assigned_host in expected.items():
        native = native_by_name.get(name)
        attempt = live.get("independent_attempts", {}).get(name)
        job = (attempt or native or {}).get("job")
        decision = live.get("decisions", {}).get(job)
        snapshot = live.get("scheduler", {}).get(job)
        binding = (decision or {}).get("binding", {})
        admitted = bool((decision or {}).get("admitted"))
        correct = (native is not None and attempt is not None and snapshot is not None
                   and native["job"] == job and native["host"] == assigned_host == attempt["host"]
                   and native["pid"] == attempt["pid"] == binding.get("native_pid")
                   and binding.get("job") == job and binding.get("native_host") == assigned_host
                   and binding.get("native_exec_sequence") == native["exec_sequence"]
                   and snapshot["fields"]["name"] == name)
        if admitted:
            status = "correct binding" if correct else "wrong binding"
        elif attempt is None and native is None:
            status = "submission or capture not run"
        else:
            status = "missing binding"
        rows.append(dict(name=name, assigned_host=assigned_host, classification=status, job=job,
                         native=native, accounting=accounting.get(job), independent_attempt=attempt is not None,
                         live_scheduler_snapshot=snapshot is not None, live_admission=admitted,
                         live_binding=binding or None, payload_released=job in payloads["released"]))
    counts = dict(Counter(row["classification"] for row in rows))
    if counts.get("correct binding", 0) != item["result"]["exact_bindings"]:
        raise ValueError(f"{label}: independent review differs from published exact count: {counts}")
    return dict(label=label, item_sha256=sha256(packed).hexdigest(), counts=counts, source_health=health,
                live_error=live.get("error"), adjudication_duration_seconds=live.get("adjudication_duration_seconds"),
                controller_rc=login["controller_rc"], parent_admitted=item["hosts"][ORIGINS["worker"]]["admission_parent"]["admitted"],
                terminal_accounting_complete=payloads["terminal_complete"], rows=rows)


def main():
    items = [audit(f"isc-e3c-50-{rep}") for rep in range(1, 4)]
    (ROOT / "results.json").write_text(json.dumps(items, sort_keys=True, indent=2) + "\n")
    with (ROOT / "submissions.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["item", "assigned_name", "origin_host", "job", "classification",
                         "pid", "exec_sequence", "stdout_boot_ns", "independent_attempt",
                         "scheduler_snapshot", "live_admission", "payload_released", "accounting_state"])
        for item in items:
            for row in item["rows"]:
                native = row["native"] or {}
                writer.writerow([item["label"], row["name"], row["assigned_host"], row["job"],
                                 row["classification"], native.get("pid"), native.get("exec_sequence"),
                                 native.get("stdout_boot_ns"), row["independent_attempt"],
                                 row["live_scheduler_snapshot"], row["live_admission"], row["payload_released"],
                                 (row["accounting"] or [None])[0]])


if __name__ == "__main__":
    main()
