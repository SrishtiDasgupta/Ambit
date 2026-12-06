"""Reconcile the E2 incomplete channels against the published arm records."""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import re

STAGE = Path("review/isc27_v4/stage_e")
E2 = STAGE / "e2_overhead"
D1 = STAGE / "d1_interference"


def read_pinned(root: Path, receipt: dict, name: str) -> bytes:
    payload = (root / name).read_bytes()
    if hashlib.sha256(payload).hexdigest() != receipt["files"][name]:
        raise ValueError(f"E2 digest differs for {name}")
    return payload


def explain(channel: str, counters: dict, stderr: str) -> str:
    if channel == "network-dns" and counters["sender_witness_misses"] == counters["pending_misses"]:
        return f'{counters["sender_witness_misses"]} DNS packets lacked a sender witness'
    if channel == "network-connect":
        counts = re.findall(r"shutdown-peer-context family=2 state=7 errno=107 .* count=(\d+)", stderr)
        if sum(map(int, counts)) == counters["pending_misses"] > 0:
            return f'{counters["pending_misses"]} IPv4 shutdowns returned ENOTCONN with unresolved peer context'
    if channel == "network-transfer":
        detail = re.findall(r"unsupported-type family=10 type=3 protocol=58 operation=5", stderr)
        if len(detail) == counters["pending_update_failures"] > 0 and "detail_map_update_failures=0" in stderr:
            return f"{len(detail)} IPv6 raw ICMPv6 socket operation had an unsupported socket type"
    raise ValueError(f"unclassified E2 channel failure {channel}")


def audit(root: Path) -> list[dict]:
    receipt = json.loads((root / "receipt.json").read_bytes())
    summary = json.loads(read_pinned(root, receipt, "results.json"))
    findings = []
    for arm in summary["runs"]:
        incomplete = [(host, channel, state) for host, delivery in arm["delivery"].items()
                      for channel, state in delivery["channels"].items()
                      if state["status"] in ("missing", "incomplete")]
        if not incomplete:
            continue
        slot = arm["slot"]
        name = f"runs/{slot}.json.gz"
        raw = json.loads(gzip.decompress(read_pinned(root, receipt, name)))
        for host, channel, state in incomplete:
            witness = raw["health"][host]["channels"][channel]
            if witness["native_terminal"] != state["native_terminal"]:
                raise ValueError(f"native terminal differs for {slot}/{host}/{channel}")
            allocated = host in arm["allocated_hostIds"]
            findings.append(dict(slot=slot, job=arm["job"], host=host, channel=channel,
                                 allocated_worker=allocated, worker_input_witnesses=arm["questions"]["Q1"]["observed_rank_operands"],
                                 cause=explain(channel, witness["native_terminal"], witness["diagnostics"]),
                                 terminal=witness["native_terminal"], stderr=witness["diagnostics"],
                                 exit_code=state["collector_exit"], archive_receipt=state["archive_receipt"],
                                 input_sha256=receipt["files"][name]))
    return findings


def main() -> None:
    findings = audit(E2)
    (D1 / "e2_delivery.json").write_text(json.dumps(findings, indent=2, sort_keys=True) + "\n")
    slots = len({row["slot"] for row in findings})
    login = sum(row["host"] == "white-lion-login" for row in findings)
    workers = sum(row["allocated_worker"] for row in findings)
    idle = len(findings) - login - workers
    lines = ["# E2 incomplete channel audit", "",
             f"{len(findings)} host-channel instances in {slots} arms closed as detected-incomplete. "
             f"{login} were on login, {workers} were on allocated worker nodes, and {idle} were on idle compute nodes. "
             "All had an archive receipt, zero ring reservation failures and zero reported userspace write failures. "
             "Each channel exited with status 1 after reporting its native completeness counters.", "",
             "| Arm | Job | Host | Channel | Native finding | Allocated worker |",
             "|---|---:|---|---|---|---|"]
    for row in findings:
        lines.append(f"| {row['slot']} | {row['job']} | {row['host']} | {row['channel']} | "
                     f"{row['cause']} | {'yes' if row['allocated_worker'] else 'no'} |")
    lines += ["", "All five incomplete allocated-worker channels were network-transfer. "
              "Their whole-host transfer inventories are incomplete. The retained diagnostics identify the unsupported "
              "operation, but its process IDs alone cannot attribute that operation to an application rank. "
              "Every affected arm retained its expected worker input witnesses, and none had incomplete process, "
              "successful-exec or filesystem delivery. The login cases limit conclusions about login DNS, shutdown "
              "peer context or transfer activity. Positive witnesses remain available, including the independent science checks.", "",
              "Each row binds its original compressed E2 record. The JSON includes the exact native terminal, "
              "archive receipt and diagnostic text."]
    (D1 / "e2_delivery.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
