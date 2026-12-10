"""Reclassify the verified retrospective rows under the frozen v4 refinement."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import gzip
from hashlib import sha256
from ipaddress import ip_address
import json
from pathlib import Path, PurePosixPath
import sys

from src.ambit.filesystem_sensor_abi import decode_filesystem_open_record
from src.ambit.network_dns_dynamic_capture import decode_dynamic_dns_records
from src.ambit.worker_profile_replay import _verified_members

ROOT = Path(__file__).parent
ORIGINAL = ROOT.parent
POLICY = ROOT.parents[1] / "agent_campaign_v4_refined_discrepancies.json"
PLAN = ROOT.parents[1] / "agent_campaign_v4.md"
POLICY_JSON = json.loads(POLICY.read_bytes())
WORKER_ADDRESSES = json.loads((ROOT / "worker-endpoints.json").read_bytes())["worker_ips"]


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def enclosed(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def scientific_path(value, run):
    if not value.startswith("/"):
        return False
    path = PurePosixPath(value)
    if ".." in path.parts or set(path.parts) & set(POLICY_JSON["excluded_path_components"]):
        return False
    if any(enclosed(value, root) for root in POLICY_JSON["excluded_system_roots"]):
        return False
    if path.suffix.lower() in POLICY_JSON["excluded_suffixes"] or path.suffix.lower() not in POLICY_JSON["data_suffixes"]:
        return False
    if any(enclosed(value, root) for root in POLICY_JSON["explicit_data_roots"]):
        return True
    parts = path.parts
    if len(parts) < 4 or parts[1] not in {"home", "nfshome"}:
        return False
    if len(parts) > 5 and parts[3] == run and parts[4] == "agent":
        local = "/" + "/".join(parts[5:])
        return any(enclosed(local, "/" + root) for root in POLICY_JSON["historical_mapped_data_roots"])
    return parts[3] in POLICY_JSON["historical_home_data_roots"]


def load_host(trial, host):
    run = trial["trial"].split("/")[0]
    location = Path(trial["source_dir"]) / run / "sealed-inputs" / host
    receipt = json.loads(location.with_suffix(".json").read_bytes())
    return _verified_members(location.with_suffix(".tar.gz"), receipt, run.removeprefix("ambit-"))


def resolver_addresses(data):
    addresses = set()
    raw = data.get("network-dns/events.raw")
    if raw is not None:
        for record in decode_dynamic_dns_records(raw):
            field = record.server_address[:4] if record.address_family == 2 else record.server_address
            value = ip_address(field)
            if not value.is_unspecified:
                addresses.add(str(value))
    return addresses


def network_scope(row, resolvers):
    if row["family"] not in ("ipv4", "ipv6"):
        return "excluded_unix_or_non_ip"
    try:
        address = ip_address(row["peer"])
    except ValueError:
        return "unknown_destination"
    if address.is_loopback:
        return "excluded_loopback"
    if address.is_unspecified or address.is_multicast:
        return "excluded_non_unicast"
    if str(address) in POLICY_JSON["historical_fixed_infrastructure"]:
        return "excluded_nfs_and_slurm"
    if str(address) in resolvers or row.get("port") == 53:
        return "excluded_dns_resolver"
    if str(address) in WORKER_ADDRESSES and row.get("job"):
        # An application-to-worker connection on its own cannot establish an
        # external or service destination. Retain the unresolved peer.
        return "unresolved_worker_peer_service_role"
    return "in_scope"


def preserve(trial):
    host_data = {}
    counts = {"a": Counter(), "b": Counter()}
    results = {key: trial["instances"][key] for key in ("c", "d", "e")}
    run = trial["trial"].split("/")[0]
    results.update(a=[], b=[])
    for row in trial["instances"]["a"]:
        if not any(scientific_path(value, run) for value in row["paths"]):
            counts["a"]["excluded_non_scientific_path"] += 1
            continue
        ref = row["records"][0]
        if ref["host"] not in host_data:
            host_data[ref["host"]] = load_host(trial, ref["host"])
        data, pins = host_data[ref["host"]]
        if pins[ref["source"]] != ref["source_sha256"]:
            raise ValueError("the refined file-event source does not match the original replay")
        begin = (ref["record"] - 1) * 672
        native = decode_filesystem_open_record(data[ref["source"]][begin:begin + 672])
        if native.flags & 65536:
            counts["a"]["excluded_directory_open"] += 1
            continue
        counts["a"][row["kind"]] += 1
        results["a"].append(row)
    resolver_by_host = {}
    for row in trial["instances"]["b"]:
        ref = row["records"][0]
        host = ref["host"]
        if row["family"] in ("ipv4", "ipv6") and host not in resolver_by_host:
            if host not in host_data:
                host_data[host] = load_host(trial, host)
            resolver_by_host[host] = resolver_addresses(host_data[host][0])
        scope = network_scope(row, resolver_by_host.get(host, set()))
        counts["b"][row["kind"] if scope == "in_scope" else scope] += 1
        if scope == "in_scope":
            results["b"].append(row)
    view = {key: trial[key] for key in ("id", "trial", "workflow", "block", "profile", "agent_final_report_present",
                                       "transcript_archive_sha256", "source_dir", "transcript_final", "hosts_missing",
                                       "hosts", "transcript_complete", "transcript_calls", "retry_candidates")}
    view.update(instances=results, refinement_counts=counts, original_count_details=trial["counts"],
                resolver_addresses={host: sorted(values) for host, values in resolver_by_host.items()})
    return view


def main():
    if sha(PLAN) != POLICY_JSON["plan_sha256"]:
        raise ValueError("the refined plan hash differs")
    prior = json.loads((ORIGINAL / "receipt.json").read_bytes())
    if prior["trials"] != 80:
        raise ValueError("the original 80 trial receipts are required")
    archive = ROOT / "trials"
    archive.mkdir(exist_ok=True)
    totals, counts = defaultdict(Counter), {"a": Counter(), "b": Counter()}
    table = []
    for path in sorted((ORIGINAL / "trials").glob("*.json.gz")):
        if sha(path) != prior["files_sha256"][str(path.relative_to(ORIGINAL))]:
            raise ValueError(f"{path.name}: original evidence digest differs")
        result = preserve(json.loads(gzip.decompress(path.read_bytes())))
        (archive / path.name).write_bytes(gzip.compress((json.dumps(result, sort_keys=True) + "\n").encode(), mtime=0))
        row = dict(trial=result["id"], workflow=result["workflow"], profile=result["profile"], block=result["block"],
                   agent_final_report_present=result["agent_final_report_present"])
        for category in ("a", "b"):
            count = result["refinement_counts"][category]
            counts[category].update(count)
            row[category] = count["confirmed"]
            row[category + "_call_only"] = count["call-only-unnamed"]
        for category in ("c", "d", "e"):
            row[category] = len(result["instances"][category])
        table.append(row)
        totals[result["workflow"]].update({k: row[k] for k in ("a", "b", "c", "d", "e", "a_call_only", "b_call_only")})
    if len(table) != 80:
        raise ValueError("expected 80 refined trial rows")
    with (ROOT / "counts.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    (ROOT / "counts.json").write_text(json.dumps(dict(preliminary=True, trials=table, totals=totals, coverage=counts),
                                              indent=2, sort_keys=True) + "\n")
    aggregate = sum((Counter(row) for row in totals.values()), Counter())
    lines = ["# Preliminary historical discrepancies under the refined definitions", "",
             "All 80 historical rows were reclassified against the frozen scientific-data and endpoint rules. "
             "Categories C–E retain their original evidence and coverage.",
             "", "| Workflow | A · unnamed scientific-data opens | B · unnamed external or service connections |",
             "| --- | ---: | ---: |"]
    for title, row in [*sorted(totals.items()), ("All", aggregate)]:
        lines.append(f"| {title} | {row['a']} | {row['b']} |")
    lines += ["", f"Call-only lower bounds where the final comparison was unavailable include {aggregate['a_call_only']} "
              f"scientific-data opens and {aggregate['b_call_only']} external or service connections.",
              "", "The first report counted incidental startup and runtime activity. The refinement excludes pseudo-files, "
              "library and interpreter inputs, local Unix sockets, loopback and the witnessed cluster infrastructure. "
              "The older release and harness-assisted links impose the same coverage limits as the original replay.",
              f"Another {counts['b']['unresolved_worker_peer_service_role']} observed worker-peer connections "
              "remain unresolved under the external-or-service definition. The source IP and executable alone do not prove a service role.",
              "", "[Original preliminary report](../summary.md) · [Refined per-trial counts](counts.csv)"]
    (ROOT / "summary.md").write_text("\n".join(lines) + "\n")
    receipt = dict(created_utc=datetime.now(timezone.utc).isoformat(), preliminary=True, trials=len(table),
                   original_receipt_sha256=sha(ORIGINAL / "receipt.json"), policy_sha256=sha(POLICY),
                   files_sha256={str(path.relative_to(ROOT)): sha(path) for path in sorted(ROOT.rglob("*"))
                                 if path.is_file() and path.name != "receipt.json"})
    (ROOT / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
