"""Replay host network sources and scientific-rank windows in a sealed trajectory campaign."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from .attributed_operations import publication
from .campaign_observer_release import COMBINED_STAGE, select
from .network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query
from .network_socket_record_decoder import socket_record_bytes
from .pathname_witness import audit as audit_pathnames
from .study_population import validate_population
from .observer_source_health import audit_native_sources
from .seeded_heat_replay import NETWORK_STREAMS, read, verified_file_archive_sources
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .worker_profile_replay import HOSTS, _socket_records_for_pids, _verified_members


def loss_examples(health: dict, stderr: str, count: int) -> list[dict] | None:
    """Accept only fully enumerated unsupported socket types with no other loss in this collector."""
    def entries(label):
        return [dict((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)", line))
                for line in stderr.splitlines() if f": {label} " in line]
    omissions = health["pending_update_failures"]
    examples = entries("unsupported-type")
    details = dict.fromkeys(("entry_capture_failures", "join_misses", "peer_resolution_misses",
                             "detail_missing_socket", "detail_missing_cookie", "detail_missing_namespace",
                             "detail_unsupported_family", "detail_map_update_failures", "peer_connected_state_misses",
                             "peer_user_read_failures", "peer_endpoint_parse_failures"), 0)
    details.update(detail_capture_failures=omissions, detail_unsupported_socket_type=omissions)
    if (not omissions or health["disposition"] != "detected-incomplete"
            or any(health[k] for k in ("runtime_status", "abi_records_rejected", "pending_misses",
                                       "ring_reservation_failures", "userspace_write_failures"))
            or any(health[k] != count for k in ("events_written", "ring_events_submitted", "userspace_events_received",
                                                "kernel_operations_observed", "syscall_entries_observed", "syscall_exits_observed"))
            or entries("loss-detail") != [details]
            or entries("unsupported-type-summary") != [dict(total=omissions, reported=omissions, unreported=0)]
            or len(examples) != omissions or len({tuple(sorted(e.items())) for e in examples}) != omissions):
        return None
    for example in examples:
        if (example.keys() != {"family", "type", "protocol", "operation", "tgid", "tid", "cgroup_id", "entry_boot_ns"}
                or any(example[k] <= 0 for k in ("tgid", "tid", "cgroup_id", "entry_boot_ns"))):
            return None
    return examples


def endpoint(value) -> dict | None:
    if value is None:
        return None
    return dict(family=value.family.value, address_hex=value.address.hex(), port=value.port,
                unix_address_type=value.unix_address_type.value if value.unix_address_type else None,
                truncated=value.truncated)


def replay_trial(evidence: Path, run: str, pins: dict) -> dict:
    folder = evidence / run
    def pinned(relative):
        path = folder / relative
        if sha256(path.read_bytes()).hexdigest() != pins[f"{run}/{relative}"]:
            raise ValueError(f"unbound trial input {relative}")
        return read(path)
    plan = pinned("plan.json")
    release = select(evidence, plan)
    if not release or release["stage"] != COMBINED_STAGE:
        raise ValueError("transfer diagnostic accounting requires the qualified combined release")
    derived = folder / "campaign-derived"
    case_file = derived / "qualification.json"
    admission = read(derived / "admission.json")
    if admission["qualification_sha256"] != sha256(case_file.read_bytes()).hexdigest() or admission["plan_sha256"] != pins[run+"/plan.json"]:
        raise ValueError("rank projection differs from the trial plan or admission")
    qualification = read(case_file)
    case, = qualification["cases"]
    artifacts = {}
    windows = []
    unresolved = [dict(job=job["job"], rank=rank, reason=reason)
                  for job in case["jobs"] for reason in ("missing", "duplicate")
                  for rank in job["coverage"][reason]]
    for host in HOSTS:
        receipt = pinned("sealed-inputs/"+host+".json")
        bundle = folder / "sealed-inputs" / (host+".tar.gz")
        if receipt["archive"]["sha256"] != pins[f"{run}/sealed-inputs/{host}.tar.gz"]:
            raise ValueError("unbound native archive")
        raw, hashes = _verified_members(bundle, receipt, run.removeprefix("ambit-"))
        outer = receipt["replay"]
        binding, terminal, profile = [json.loads(raw[n+".json"]) for n in ("capture-binding", "capture-terminal", "capture-profile")]
        if (binding["source_host"] != host or binding["session_id"] != "obs-live-"+run.removeprefix("ambit-")
                or receipt["audit"]["release_id"] != release["hosts"][host]["release"]
                or profile != read(evidence / f'{plan["stage"]}-{host}.json')["capture_profile"]):
            raise ValueError("capture identity or installed release differs")
        fresh = audit_native_sources(profile, binding, terminal, raw)
        if json.loads(json.dumps(fresh["sources"])) != outer["native_source_audit"]["sources"]:
            raise ValueError("fresh native decode disagrees with archived health")
        verified = verified_file_archive_sources(raw, receipt, streams=NETWORK_STREAMS)
        ranks = {}
        for j in case["jobs"]:
            for r in j["ranks"]:
                if r["host"] != host or "unresolved" in r or r["rank"] not in j["coverage"]["covered"]:
                    continue
                life = r.get("process_lifetime", {})
                lo, hi = r["scientific_interval"]
                if (life.get("boot_id") != binding["boot_id"]
                        or not binding["collectors_ready_boottime_ns"] <= life["start_boot_ns"] <= lo <= hi <= terminal["capture_stopped_boottime_ns"]):
                    raise ValueError("network window needs a fully resolved scientific process")
                window = dict(job=j["job"], rank=r["rank"], host=host, boot=life["boot_id"], pid=r["pid"],
                              cgroup=r["cgroup_id"], begin=lo, end=hi, sources={})
                windows.append(window)
                ranks.setdefault(r["pid"], []).append(window)
        sensors = {}
        for source, _ in NETWORK_STREAMS:
            data = raw[source+"/events.raw"]
            health = fresh["sources"][source]
            h = health["health"]
            reader = terminal["storage"]["recording_readers"][source]
            archived = (source in verified and reader == {"forced":False, "returncode":0}
                        and terminal["stop_reason"] == "requested" and terminal["setup_ready"]
                        and not terminal["budget_exceeded"] and not terminal["collector_failures"] and not terminal["errors"]
                        and (terminal["raw_sources_finalized"] or qualification["hosts"][host].get("verified_delivery_shutdown") is True))
            network_dns = source == "network-dns"
            diagnostics = None
            if network_dns:
                records = list(enumerate(decode_dynamic_dns_records(data), 1))
                count = len(records)
            else:
                width = socket_record_bytes(decode_network_sensor_record(raw[source+"/context.jsonl"]))
                count, tail = divmod(len(data), width)
                if tail:
                    raise ValueError("partial socket record")
                records = _socket_records_for_pids(data, width, set(ranks))
                if source == "network-transfer" and health["status"] == "incomplete" and health["collector_exit_code"] == 1:
                    diagnostics = loss_examples(h, raw[source+"/collector.stderr"].decode(), count)
                    if diagnostics is not None and any(not binding["collectors_ready_boottime_ns"] <= e["entry_boot_ns"] <= terminal["capture_stopped_boottime_ns"] for e in diagnostics):
                        diagnostics = None
            if count != h["events_written"]:
                raise ValueError("terminal count differs from raw events")
            known = archived and health["status"] == "clean" and health["collector_exit_code"] == 0
            sensors[source] = dict(status=health["status"], archived=archived, observed=count,
                archive_sha256=pins[f"{run}/sealed-inputs/{host}.tar.gz"], stream=hashes[source+"/events.raw"],
                terminal=hashes[source+"/terminal.json"], stderr=hashes[source+"/collector.stderr"],
                host_exact=known, diagnostics=diagnostics, reasons={k:h[k] for k in
                ("sender_witness_conflicts","sender_witness_misses","pending_misses","pending_update_failures") if h.get(k)})
            if network_dns:
                sensors[source]["dns_records"] = dict(Counter({1:"response",2:"failed_send",3:"wire_query"}[o.record_type] for _,o in records))
            for group in ranks.values():
                for w in group:
                    excluded = diagnostics is not None and not any(e["tgid"] == w["pid"] and e["cgroup_id"] == w["cgroup"]
                               and w["begin"] <= e["entry_boot_ns"] <= w["end"] for e in diagnostics)
                    w["sources"][source] = dict(exact=known or (archived and excluded), records=[])
            for ordinal, op in records:
                for w in ranks.get(op.tgid, []):
                    begin = op.query_boot_ns if network_dns else op.entry_boot_ns
                    end = op.response_boot_ns if network_dns else op.exit_boot_ns
                    if op.cgroup_id != w["cgroup"] or not w["begin"] <= begin <= end <= w["end"]:
                        continue
                    event = dict(record=ordinal, namespace=op.network_namespace_inode, cookie=op.socket_cookie,
                                 begin=begin, end=end, errno=op.result_errno)
                    if network_dns:
                        event.update(operation={1:"response",2:"failed_send",3:"wire_query"}[op.record_type],
                                     name=parse_query(op.query_payload).query_name.decode("ascii", "backslashreplace"),
                                     server=op.server_address.hex(), server_port=op.server_port)
                    else:
                        event.update(operation=op.operation.value, transport=op.transport.value,
                                     local=endpoint(op.local_endpoint), remote=endpoint(op.remote_endpoint))
                    w["sources"][source]["records"].append(event)
        artifacts[host] = sensors
    expected = {(j["job"], rank) for j in case["jobs"] for rank in j["coverage"]["covered"]}
    observed = {(w["job"], w["rank"]) for w in windows}
    if observed != expected or len(observed) != len(windows):
        raise ValueError("rank evidence disagrees with the qualified job and rank identities")
    result = dict(run=run, profile=case["profile"], hosts=artifacts, windows=windows)
    if unresolved:
        result["unresolved_windows"] = unresolved
    return result


def summarize(result: dict) -> dict:
    """Retain separate host and rank denominators. A partial window contributes an observed subtotal."""
    counts = {}
    jobs = {}
    for name, _ in NETWORK_STREAMS:
        operations = Counter()
        outcomes = Counter()
        identities = set()
        full = 0
        for window in result["windows"]:
            source = window["sources"][name]
            rows = source["records"]
            full += source["exact"]
            per_job = jobs.setdefault(window["job"], {})
            per_job[name] = per_job.get(name, 0) + len(rows)
            for row in rows:
                identity = (window["host"], window["boot"], result["hosts"][window["host"]][name]["stream"], row["record"])
                if identity in identities:
                    raise ValueError("source operation occurs in more than one scientific rank window")
                identities.add(identity)
                operations[row["operation"]] += 1
                outcomes[row["errno"]] += 1
        expected = len(result["windows"]) + len(result.get("unresolved_windows", ()))
        counts[name] = dict(observed=len(identities), exact_windows=full, expected_windows=expected,
                            operations=dict(operations), errno=dict(outcomes),
                            host_exact=sum(v[name]["host_exact"] for v in result["hosts"].values()),
                            host_count=len(result["hosts"]))
    return dict(trial=result["run"], profile=result["profile"], counts=counts, job_observed=jobs)


def publish_network(evidence: Path, study: dict, inventory: dict, campaign_pin: str,
                    trials: dict, destination: Path) -> dict:
    """Write scientific-rank network records and return the covered and unresolved ranks per run."""
    summaries = []
    covered = {}
    with publication(destination) as dest:
        for _, slot in validate_population(study):
            run = slot["id"].partition("/")[0]
            if slot.get("raw") is None:
                summaries.append(dict(trial=run, profile=slot["profile"], state=trials[slot["id"]]["state"]))
                continue
            result = replay_trial(evidence, run, inventory)
            if result["profile"] != slot["profile"]:
                raise ValueError("network trial profile differs from the frozen assignment")
            (dest / (run + ".json")).write_text(json.dumps(result, sort_keys=True) + "\n")
            summaries.append(summarize(result))
            identities = {(w["job"], w["rank"], w["host"]) for w in result["windows"]}
            covered[run] = (identities, result.get("unresolved_windows", []))
        summary = dict(schema="ambit.trajectory-rank-network/v1", campaign_sha256=campaign_pin,
                       reader_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), trials=summaries)
        (dest / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return covered


def publish_study(evidence: Path, study: dict, inventory: dict, campaign_pin: str,
                  trials: dict, destination: Path) -> None:
    """Export network evidence and the failed-open recount for the same assigned study population."""
    with publication(destination) as dest:
        covered = publish_network(evidence, study, inventory, campaign_pin, trials, dest / "rank-network")
        pathnames = {}
        windows = []
        unresolved_count = 0
        for _, slot in validate_population(study):
            run = slot["id"].partition("/")[0]
            if slot.get("raw") is None:
                pathnames[run] = dict(state=trials[slot["id"]]["state"])
                continue
            folder = evidence / run
            result = audit_pathnames(folder, folder / "campaign-derived")
            admitted, unresolved = covered[run]
            rows = [r for r in result["covered_ranks"] if (r["job"], r["rank"], r["host"]) in admitted]
            identities = {(r["job"], r["rank"], r["host"]) for r in rows}
            if identities != admitted or len(identities) != len(rows):
                raise ValueError("pathname and network recounts disagree on covered rank identities")
            pathnames[run] = dict(admission_sha256=result["admission_sha256"], windows=rows)
            if unresolved:
                pathnames[run]["unresolved_windows"] = unresolved
                unresolved_count += len(unresolved)
            windows.extend(rows)
        recount = dict(windows=len(windows), failed_opens=sum(r["failed"] for r in windows),
                       unnamed_failed=sum(r["unnamed_failed"] for r in windows), trials=pathnames)
        if unresolved_count:
            recount["expected_windows"] = len(windows) + unresolved_count
        (dest / "pathnames.json").write_text(json.dumps(recount, indent=2) + "\n")
