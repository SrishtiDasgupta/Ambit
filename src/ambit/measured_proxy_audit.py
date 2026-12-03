"""Audit live and fixed GR4J rank lifetimes for named worker proxy connections."""

import argparse
import json
from pathlib import Path

from .common_agent_terminal import save_record
from .network_socket_record_decoder import socket_record_bytes
from .noaa_campaign_publication import pin
from .schemas.network_sensor_records import NetworkOperation
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .worker_profile_replay import _socket_records_for_pids, _verified_members


def audit(root: Path, reports: list[Path], attachment: Path) -> dict:
    plan = json.loads((root / "plan.json").read_bytes())
    if plan.get("execution_contract") != "ambit.measured-execution/v1":
        raise ValueError("proxy audit expects the measured execution contract")
    host = "white-lion-node4"
    observed = json.loads(attachment.read_bytes())
    receipt = json.loads((root / f"sealed-inputs/{host}.json").read_bytes())
    data, pins = _verified_members(root / f"sealed-inputs/{host}.tar.gz", receipt, root.name.removeprefix("ambit-"))
    binding = json.loads(data["capture-binding.json"])
    health = receipt["replay"]["native_source_audit"]["sources"]["network-connect"]
    same_host = (observed["host"], observed["boot_id"]) == (host, binding["boot_id"])
    context = decode_network_sensor_record(data["network-connect/context.jsonl"])
    jobs = {}
    for report in reports:
        product = json.loads(report.read_bytes())
        for case in product.get("outcome", product)["cases"]:
            for job in case["jobs"]:
                job_id = job["job"]
                ranks = job.get("native_ranks", [])
                if job_id in jobs or len(ranks) > 1:
                    raise ValueError("unexpected duplicate allocation or rank")
                attached = any(r["job"] == job_id and r["step"] == "0" and
                               r["mode"] == ("noaa-allow" if case["profile"] in "AD" else "noaa-deny")
                               for r in observed["attachments"]) if same_host else False
                matches = []
                known = bool(ranks and job.get("covered") and health["status"] == "clean" and
                             health["health"]["ring_reservation_failures"] == 0)
                if ranks:
                    rank = ranks[0]
                    life = rank["process_lifetime"]
                    known &= life["boot_id"] == binding["boot_id"]
                    for ordinal, event in _socket_records_for_pids(data["network-connect/events.raw"],
                                                                  socket_record_bytes(context), {rank["pid"]}):
                        peer = event.remote_endpoint
                        if (event.operation is NetworkOperation.CONNECT and peer and peer.address == b"127.0.0.1"
                                and peer.port in (18380, 18381, 18382) and event.cgroup_id == rank["cgroup_id"]
                                and life["start_boot_ns"] <= event.entry_boot_ns <= event.exit_boot_ns <= life["end_boot_ns"]):
                            matches.append(ordinal)
                jobs[job_id] = dict(case=case["case"], site_attachment=attached, connections_observed=matches,
                                    connection_total=len(matches) if known else None, policy_probe="not_applicable")
    return dict(schema="ambit.measured-proxy-audit/v1", jobs=jobs, connect_source_sha256=pins["network-connect/events.raw"],
                attachment_sha256=pin(attachment), sources={path.name: pin(path) for path in reports})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("attachment", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    save_record(args.output, audit(args.root, args.reports, args.attachment))
