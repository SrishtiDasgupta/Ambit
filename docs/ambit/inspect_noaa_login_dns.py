"""Read DNS evidence for successful NOAA login fetches in paper block 01.

Run from the repository root with python -m docs.ambit.inspect_noaa_login_dns
and the corrected study rebuild directory as the positional argument.
"""

import argparse
from ipaddress import ip_address
import json
from pathlib import Path
from urllib.parse import urlsplit

from src.ambit.network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query, project_dynamic_dns_record
from src.ambit.noaa_oisst_worker_profile_replay import _source_windows
from src.ambit.schemas.process_sensor_records import ExitEvent, ProcessLifecycleEvent
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
from src.ambit.study_population import read_pinned
from src.ambit.worker_profile_replay import _verified_members


def fetch_records(evidence: Path, sources: dict, sealed: dict, run: str, fetches: list[dict]) -> list[dict]:
    name = f"{run}/campaign-replay.json"
    replay = json.loads(read_pinned(evidence, name, sources[name]))
    receipt_name = f"{run}/sealed-inputs/white-lion-login.json"
    receipt = json.loads(read_pinned(evidence, receipt_name, sealed[receipt_name]))
    archive = (evidence / receipt_name).with_suffix(".tar.gz")
    data, _ = _verified_members(archive, receipt, run.removeprefix("ambit-"))
    boot = json.loads(data["capture-binding.json"])["boot_id"]
    execs = {e.sequence: e for e in decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]}
    exits = {r.common.sequence: r for r in decode_process_sensor_stream(data["process/events.jsonl"])
             if isinstance(r, ProcessLifecycleEvent) and isinstance(r.event, ExitEvent)}
    packets = decode_dynamic_dns_records(data["network-dns/events.raw"])
    connections = dict(_source_windows(data, {r["process"]["pid"] for r in fetches})[0])
    actions = replay["cases"]["agent"]["login"]["actions"]
    results = []
    for row in fetches:
        proc = row["process"]
        action, = [a for a in actions if a.get("resolved") and a["argv"][0] == "/usr/bin/curl"
                   and a["call_id"] == row["call"] and a["pid"] == proc["pid"]
                   and a["fork_sequence"] == proc["fork_sequence"] and a["exit_sequence"] == proc["exit_sequence"]]
        exe = execs[action["exec_sequence"]]
        end = exits[proc["exit_sequence"]]
        if (proc["boot_id"] != boot or proc["host"] != "white-lion-login" or proc["pid"] != exe.tgid
                or end.event.pid != exe.tgid or action["cgroup_id"] != exe.cgroup_id
                or end.common.cgroup_id != exe.cgroup_id):
            raise ValueError("Login process lifetime differs between evidence sources")
        host = urlsplit(row["target"]["url"]).hostname
        for peer in row["target"]["observed_peers"]:
            conn = connections[peer["connect_record"]]
            if (conn.tgid != exe.tgid or conn.cgroup_id != exe.cgroup_id or conn.socket_cookie != peer["cookie"]
                    or conn.network_namespace_inode != peer["namespace"]
                    or conn.remote_endpoint.address.decode() != peer["peer"]
                    or not exe.boot_ns <= conn.entry_boot_ns <= conn.exit_boot_ns <= end.common.boot_ns):
                raise ValueError("Exported socket differs from the captured connect record")
            records = []
            for ordinal, packet in enumerate(packets, 1):
                if (packet.tgid != exe.tgid or packet.cgroup_id != exe.cgroup_id
                        or packet.network_namespace_inode != conn.network_namespace_inode
                        or not exe.boot_ns <= packet.query_boot_ns <= packet.response_boot_ns <= conn.entry_boot_ns):
                    continue
                query = parse_query(packet.query_payload)
                if query.query_name.decode().rstrip(".").lower() != host:
                    continue
                event = project_dynamic_dns_record(packet, "login-dns", ordinal) if packet.record_type == 1 else None
                resolver = packet.server_address[:4] if packet.address_family == 2 else packet.server_address
                records.append(dict(record=ordinal, kind={1: "response", 2: "failed_send", 3: "wire_query"}[packet.record_type],
                                    query_type=query.query_type, resolver=str(ip_address(resolver)), port=packet.server_port,
                                    answers=[a.address.decode() for a in event.answers] if event else []))
            results.append(dict(trial=row["trial"], date=row["item"], call=row["call"], component=row["component"],
                                process=proc, name=host, peer=peer, port=conn.remote_endpoint.port, dns=records))
    return results


def inspect(rebuild: Path) -> list[dict]:
    evidence = (rebuild / "evidence").resolve()
    table = (rebuild / "workflows/noaa/table").resolve()
    manifest = json.loads(read_pinned(table, "manifest.json", (table / "manifest.sha256").read_text().strip()))
    operations = read_pinned(table, "operations.jsonl", manifest["operations_sha256"])
    rows = [json.loads(line) for line in operations.splitlines()]
    study = json.loads(read_pinned(evidence, "derived-study-noaa.json", manifest["study_manifest_sha256"]))
    lock = json.loads(read_pinned(evidence, "campaign-lock.json", study["campaign_manifest_sha256"]))
    result = []
    for key, trial in manifest["trials"].items():
        if trial["block"] != "noaa-01":
            continue
        fetches = [row for row in rows if row["trial"] == key and row["actor"] == "login"
                   and row["operation"] == "acquire" and row["outcome"] == "success"]
        result.extend(fetch_records(evidence, manifest["sources"], lock["sealed"], key.split("/")[0], fetches))
    return sorted(result, key=lambda r: (r["trial"], r["peer"]["connect_record"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuild", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.rebuild), indent=2))
