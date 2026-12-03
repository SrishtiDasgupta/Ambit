"""Native NOAA resource windows for measured trials with sealed host sources."""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from ipaddress import ip_address
import json
from pathlib import Path
from urllib.parse import urlsplit

from .attributed_operations import ref
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query, project_dynamic_dns_record
from .network_socket_record_decoder import socket_record_bytes
from .noaa_oisst_worker_profile_replay import _file_name, _proxy_operations, _source_windows
from .schemas.process_sensor_records import ExitEvent, ForkEvent, ProcessLifecycleEvent
from .seeded_heat_replay import FILE_STREAMS, NETWORK_STREAMS, verified_file_archive_sources
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .study_resource_measurements import DNS_WINDOW, LOGIN_OPEN_WINDOW, PROCESS_LIFETIME_WINDOW, WORKER_EXIT_WINDOW, WORKER_MARKER_WINDOW
from .trajectory_replay import selected_closure
from .worker_profile_replay import _fixed_records, _native_notices, _rank_process_intervals, _socket_records_for_pids, _verified_members


def capture(inputs, run: str, host: str) -> tuple[dict, dict, list[dict]]:
    base = f"{run}/sealed-inputs/{host}"
    if any(base + extension not in inputs.pins for extension in (".json", ".tar.gz")):
        return {}, {}, []
    receipt = json.loads(inputs.read(base + ".json"))
    inputs.read(base + ".tar.gz")
    payload, pins = _verified_members(inputs.root / (base + ".tar.gz"), receipt, run.removeprefix("ambit-"))
    return payload, pins, [ref(base + ".json"), ref(base + ".tar.gz")]


def clean(health: dict, *sources: str) -> bool:
    return all(health.get(name, {}).get("status") == "clean" for name in sources)


def worker_channels(terminal: dict, health: dict, archived: dict, verified: tuple | list) -> set[str]:
    """A late delivery acknowledgement can be recovered only for an individually sealed stream."""
    return {name for name in archived if clean(health, name) and selected_closure(
        terminal, archived, verified_replay=verified, required_sources=(name,))}


def worker_network_counts(windows: list[dict], *, complete: bool, require_transfer: bool) -> dict:
    """Count unique proxy connect records, optionally requiring at least one matching payload transfer."""
    owners = {}
    for row in windows:
        proc = row["process"]
        for op in row["peer_operations"]:
            if require_transfer and not op["transfer_records"]:
                continue
            record = (proc["host"], proc["boot"], row["source_sha256"]["network-connect/events.raw"],
                      op["connection_record"])
            if owners.setdefault(record, row["unit"]) != row["unit"]:
                raise ValueError("one native proxy connect belongs to multiple rank intervals")
    return dict(connections_observed=len(owners), connections_total=len(owners) if complete else None)


def worker_socket_records(data: dict, channel: str, pid: int) -> tuple:
    context = decode_network_sensor_record(data[f"{channel}/context.jsonl"])
    return tuple(_socket_records_for_pids(data[f"{channel}/events.raw"], socket_record_bytes(context), {pid}))


def image_proxy_operations(pid: int, cgroup: int, start: int, end: int, connects: tuple, transfers: tuple, *,
                           strict: bool = False) -> list[dict]:
    """Use each socket's recorded network namespace within the worker executable's lifetime."""
    namespaces = {r.network_namespace_inode for _, r in connects if r.tgid == pid and r.cgroup_id == cgroup
                  and start <= r.entry_boot_ns <= r.exit_boot_ns <= end}
    return sorted((dict(op, network_namespace_inode=ns) for ns in namespaces
                   for op in _proxy_operations(pid, cgroup, ns, start, end, connects, transfers, strict=strict)),
                  key=lambda op: op["connection_record"])


def life_sources(data: dict) -> tuple:
    binding = json.loads(data["capture-binding.json"])
    terminal = json.loads(data["capture-terminal.json"])
    life = [r for r in decode_process_sensor_stream(data["process/events.jsonl"])
            if isinstance(r, ProcessLifecycleEvent)]
    execs = decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]
    return binding, terminal, life, execs


def file_records(data: dict) -> list:
    return list(_fixed_records(data["filesystem/filesystem.raw"], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                               decode_filesystem_open_record))


def file_window(records: list, process: dict, start: int, end: int, pin: str, *, include_flags: bool = False) -> dict:
    events = []
    for ordinal, operation in records:
        if (operation.tgid != process["pid"] or operation.cgroup_id != process["cgroup"]
                or not start <= operation.entry_boot_ns <= operation.exit_boot_ns <= end):
            continue
        backing = [process["host"], process["boot"], operation.mount_namespace_inode, operation.mount_id,
                   operation.device_major, operation.device_minor, operation.inode]
        events.append(dict(record=ordinal, errno=operation.result_errno, success=operation.result >= 0,
                           object=backing if operation.result >= 0 and operation.object_enriched else None,
                           path=(operation.resolved_path or operation.input_path).decode(errors="backslashreplace")))
        if include_flags:
            resolved = operation.resolved_path if not operation.resolved_path_truncated else b""
            supplied = operation.input_path if not operation.input_path_truncated else b""
            events[-1].update(flags=operation.flags,
                              complete_paths=[path.decode(errors="backslashreplace") for path in (resolved, supplied) if path])
    return dict(start=start, end=end, process=process, source_sha256=pin, opens=events,
                counts_by_errno=dict(Counter(e["errno"] for e in events)))


def summarize_files(windows: list[dict], *, complete: bool) -> dict:
    """Use native occurrence identity and host-local backing identity."""
    identities = {}
    memberships = defaultdict(set)
    unbound = []
    for window in windows:
        process = window["process"]
        host, boot = process["host"], process["boot"]
        context = json.dumps([host, boot, process["pid"], process["exec"]], separators=(",", ":"))
        for event in window["opens"]:
            identity = (host, boot, window["source_sha256"], event["record"])
            witness = (context, event)
            if identity in identities:
                if identities[identity] != witness:
                    raise ValueError("one native open disagrees across process witnesses")
                continue
            identities[identity] = witness
            if event["success"]:
                if event["object"] is not None:
                    memberships[context].add(tuple(event["object"]))
                else:
                    unbound.append(identity)
    successful = sum(event["success"] for _, event in identities.values())
    failed = len(identities) - successful
    items = set().union(*memberships.values())
    incidences = sum(map(len, memberships.values()))
    known = successful - len(unbound)
    return dict(unit="occurrence", successful_observed=successful, failed_observed=failed,
                successful_total=successful if complete else None, failed_total=failed if complete else None,
                members={context: sorted(objects) for context, objects in memberships.items()},
                unresolved_objects=unbound, decomposition_complete=complete and not unbound,
                N=known, D=len(items), B=incidences - len(items), R=known - incidences)


def dns_window(packets, connection, process: dict, name: str, ordinal: int) -> list[dict]:
    records = []
    for index, packet in enumerate(packets, 1):
        if (packet.tgid != process["pid"] or packet.cgroup_id != process["cgroup"]
                or packet.network_namespace_inode != connection.network_namespace_inode
                or not process["exec_boot_ns"] <= packet.query_boot_ns
                <= packet.response_boot_ns <= connection.entry_boot_ns):
            continue
        query = parse_query(packet.query_payload)
        if query.query_name.decode().rstrip(".").lower() != name:
            continue
        event = project_dynamic_dns_record(packet, "login-dns", index) if packet.record_type == 1 else None
        resolver = packet.server_address[:4] if packet.address_family == 2 else packet.server_address
        answers = [answer.address.decode() for answer in event.answers] if event else []
        records.append(dict(record=index, query_name=name, query_type=query.query_type,
                            kind={1: "response", 2: "failed_send", 3: "wire_query"}[packet.record_type],
                            resolver=str(ip_address(resolver)), resolver_port=packet.server_port,
                            namespace=packet.network_namespace_inode, query_boot_ns=packet.query_boot_ns,
                            response_boot_ns=packet.response_boot_ns, answers=answers,
                            connected_peer_record=ordinal if connection.remote_endpoint.address.decode() in answers else None))
    return records


def summarize_dns(windows: list[dict], *, complete: bool) -> dict:
    records = {}
    for window in windows:
        process = window["process"]
        for packet in window["packets"]:
            identity = (process["host"], process["boot"], window["source_sha256"], packet["record"])
            if records.setdefault(identity, packet["kind"]) != packet["kind"]:
                raise ValueError("one native DNS record disagrees across matched connection windows")
    by_kind = Counter(records.values())
    counts = dict(unit="occurrence", observed=len(records), total=len(records) if complete else None)
    for name, kind in (("queries", "wire_query"), ("responses", "response"), ("failed_sends", "failed_send")):
        counts[name + "_observed"] = by_kind[kind]
        counts[name + "_total"] = by_kind[kind] if complete else None
    return counts


def login_windows(inputs, run: str, login: dict, rows: list[dict], masks: set[str]) -> tuple[dict, list[dict]]:
    selected = [r for r in rows if r["actor"] == "login" and r["operation"] in {"copy", "acquire"}
                and r["outcome"] == "success"]
    data, pins, addresses = capture(inputs, run, "white-lion-login")
    resources = {name: dict(status="unavailable", expected=[], covered=[], observations=[])
                 for name in ("dns", "login-file-opens")}
    files, dns = resources["login-file-opens"], resources["dns"]
    files["window"] = LOGIN_OPEN_WINDOW
    dns["window"] = DNS_WINDOW
    files["expected"] = [r["id"] for r in selected]
    dns["expected"] = [r["id"] for r in selected if r["operation"] == "acquire"]
    if not data or not clean(login.get("health", {}), "process", "success"):
        for value in resources.values():
            value["reason"] = "login capture or process identity sources unavailable"
        return resources, addresses
    binding, _, life, execs = life_sources(data)
    executions = {e.sequence: e for e in execs}
    timeline = {r.common.sequence: r for r in life}
    health = login["health"]
    filesystem = "login-filesystem" not in masks and clean(health, "filesystem")
    network = "dns" not in masks and clean(health, "network-dns", "network-connect")
    captured_files = file_records(data) if filesystem else []
    packets = decode_dynamic_dns_records(data["network-dns/events.raw"]) if network else []
    pids = {r["process"]["pid"] for r in selected if r.get("process")}
    connect = dict(_source_windows(data, pids)[0]) if network and pids else {}
    for row in selected:
        proc = row.get("process") or {}
        matches = [a for a in login["actions"] if a.get("resolved") and a["call_id"] == row["call"]
                   and a["pid"] == proc.get("pid")]
        if len(matches) != 1:
            continue
        action = matches[0]
        exe = executions.get(action["exec_sequence"])
        fork, end = (timeline.get(action[name]) for name in ("fork_sequence", "exit_sequence"))
        if (not exe or not fork or not end or proc.get("boot_id") != binding["boot_id"]
                or proc.get("host") != binding["source_host"] or not isinstance(end.event, ExitEvent)
                or not isinstance(fork.event, ForkEvent) or fork.event.child_pid != end.event.pid
                or not proc["pid"] == exe.tgid == end.event.pid
                or not exe.cgroup_id == end.common.cgroup_id == action["cgroup_id"]
                or not fork.common.boot_ns <= exe.boot_ns <= end.common.boot_ns
                or tuple(v.encode() for v in action["argv"]) != exe.observed_argv):
            continue
        process = dict(host=proc["host"], boot=proc["boot_id"], pid=exe.tgid, cgroup=exe.cgroup_id,
                       exec=exe.sequence, exit=end.common.sequence, exec_boot_ns=exe.boot_ns)
        if filesystem:
            files["observations"].append(dict(row=row["id"], **file_window(
                captured_files, process, exe.boot_ns, end.common.boot_ns, pins["filesystem/filesystem.raw"])))
            files["covered"].append(row["id"])
        if not network or row["operation"] != "acquire":
            continue
        peers = (row.get("target") or {}).get("observed_peers", [])
        covered = bool(peers)
        for peer in peers:
            ordinal = peer["connect_record"]
            conn = connect.get(ordinal)
            if (not conn or conn.tgid != exe.tgid or conn.cgroup_id != exe.cgroup_id
                    or conn.socket_cookie != peer["cookie"] or conn.network_namespace_inode != peer["namespace"]
                    or conn.remote_endpoint.address.decode() != peer["peer"]
                    or not exe.boot_ns <= conn.entry_boot_ns <= conn.exit_boot_ns <= end.common.boot_ns):
                covered = False
                continue
            name = urlsplit(row["target"]["url"]).hostname
            observed = dns_window(packets, conn, process, name, ordinal)
            dns["observations"].append(dict(row=row["id"], item=row["item"], process=process,
                                            peer=dict(peer, port=conn.remote_endpoint.port),
                                            start=exe.boot_ns, end=conn.entry_boot_ns,
                                            source_sha256=pins["network-dns/events.raw"], packets=observed))
        if covered:
            dns["covered"].append(row["id"])
    for name, value in resources.items():
        available = network if name == "dns" else filesystem
        value.update(status="complete" if available and set(value["expected"]) == set(value["covered"])
                     else "partial" if value["covered"] else "unavailable",
                     reason=None if available and set(value["expected"]) == set(value["covered"]) else
                     "login channel withheld, incomplete or a process/peer could not be bound")
    files["counts"] = summarize_files(files["observations"], complete=files["status"] == "complete")
    dns["counts"] = summarize_dns(dns["observations"], complete=dns["status"] == "complete")
    return resources, addresses


def bound_exit(pid: int, start: int, task: tuple, argv: tuple, execs, intervals: dict, exits: dict) -> tuple | None:
    matches = [(exe, end, exits[(pid, exe.cgroup_id, end)])
               for birth, end, rank in intervals.get(pid, ()) if rank == task
               for exe in execs if exe.tgid == pid and exe.observed_argv == argv
               and birth <= exe.boot_ns <= start < end and (pid, exe.cgroup_id, end) in exits]
    if len(matches) != 1:
        return None
    exe, end, _ = matches[0]
    return None if any(e.tgid == pid and exe.boot_ns < e.boot_ns < end for e in execs) else matches[0]


def worker_image(task: tuple, argv: tuple, intervals: dict, execs: list, exits: dict,
                 ready: int, stopped: int) -> tuple | None:
    """Locate the submitted executable within authenticated rank ancestry, independently of app markers."""
    matches = [(exe, end, exits[(exe.tgid, exe.cgroup_id, end)])
               for exe in execs if exe.observed_argv == argv
               for birth, end, owner in intervals.get(exe.tgid, ())
               if owner == task and ready <= birth <= exe.boot_ns < end <= stopped
               and (exe.tgid, exe.cgroup_id, end) in exits]
    if len(matches) != 1:
        return None
    exe, end, seq = matches[0]
    if any(e.tgid == exe.tgid and exe.boot_ns < e.boot_ns < end for e in execs):
        return None
    return exe, end, seq


def rank_window(job: dict, marker: dict, view: dict, gate: dict, finish: dict, plan: dict,
                boot: str, host: str, argv: tuple, intervals: dict, execs, exits: dict,
                ready: int, stopped: int) -> tuple | None:
    r = marker.get("rank")
    if not isinstance(r, int):
        return None
    identity = (job["job_id"], "0", r, host, job["profile"])
    keys = ("job_id", "step_id", "rank", "host", "profile")
    if (any(tuple(x.get(k) for k in keys) != identity for x in (view, gate, marker))
            or gate.get("verdict") != "released" or view.get("mount_namespace_inode") is None):
        return None
    begin = marker["process_begin"]
    pid, start = begin["pid"], begin["observed_boottime_ns"]
    if any((w.get("host"), w.get("boot_id"), w.get("pid"), w.get("start_ticks")) !=
           (host, boot, pid, begin["start_ticks"]) for w in (begin, view.get("begin", {}), view.get("end", {}))):
        return None
    bound = bound_exit(pid, start, (int(job["job_id"]), 0, r), argv, execs, intervals, exits)
    if not bound:
        return None
    exe, end, seq = bound
    if not ready <= exe.boot_ns <= view["begin"]["observed_boottime_ns"] <= view["end"]["observed_boottime_ns"] <= start < end <= stopped:
        return None
    requested = marker["input_sources"]
    if len(requested) != 1 or any(plan.get(item) != origin for item, origin in requested.items()):
        return None
    mark_end = None
    if finish:
        w = finish.get("process_end") or {}
        mark_end = w.get("observed_boottime_ns")
        if (tuple(finish.get(k) for k in keys) != identity or
                any(w.get(k) != begin[k] for k in ("host", "boot_id", "pid", "start_ticks"))
                or mark_end is None or not start <= mark_end <= end):
            mark_end = None
    process = dict(host=host, boot=boot, pid=pid, exec=exe.sequence, exit=seq, cgroup=exe.cgroup_id,
                   start_ticks=begin["start_ticks"], namespace=view.get("netns_inode"))
    return process, start, mark_end, end, next(iter(requested))


def worker_windows(inputs, run: str, case: dict, members: dict, masks: set[str], *,
                   include_file_flags: bool = False, proxy_bounds: bool = False,
                   scientific_stage_bounds: bool = False) -> tuple[dict, list[dict]]:
    if scientific_stage_bounds and not proxy_bounds:
        raise ValueError("the scientific-stage endpoint requires scoped proxy connection bounds")
    expected = [f"{job['job_id']}/{rank}" for job in case["jobs"] for rank in range(job["rank_count"])]
    resources = {}
    for name in ("rank-exit", "worker-marker-file-opens", "worker-exit-file-opens", "worker-exit-network",
                 "worker-exit-proxy-connects", "worker-image-lifetime", "worker-image-proxy-connects",
                 "worker-image-proxy-connects-with-transfer"):
        resources[name] = dict(expected=expected, covered=[], observations=[], gaps={})
    addresses = []
    image_owners = {}
    for host, native in case["hosts"].items():
        data, pins, sources = capture(inputs, run, host)
        addresses.extend(sources)
        if (not data or "process-exit" in masks or not clean(native["health"], "process", "success")
                or not all(name in data for name in ("success/events.jsonl", "process/events.jsonl", "notices.jsonl"))):
            continue
        binding, terminal, life, execs = life_sources(data)
        boot = binding["boot_id"]
        if (binding["source_host"] != host or boot != terminal["boot_id"] or binding["session_id"] != terminal["session_id"]):
            continue
        receipt = json.loads(inputs.read(f"{run}/sealed-inputs/{host}.json"))
        if (receipt["audit"]["capture_terminal"] != terminal
                or receipt["replay"]["native_source_audit"]["sources"] != native["health"]):
            raise ValueError("NOAA replay health or terminal disagrees with the sealed receipt")
        archived = receipt["replay"]["sources"]
        verified = verified_file_archive_sources(data, receipt, streams=FILE_STREAMS + NETWORK_STREAMS)
        channels = worker_channels(terminal, native["health"], archived, verified)
        if not {"process", "success"} <= channels:
            continue
        notices = _native_notices(data["notices.jsonl"], host, boot)
        intervals, _ = _rank_process_intervals(life, execs, notices)
        exits = {(r.event.pid, r.common.cgroup_id, r.common.boot_ns): r.common.sequence
                 for r in life if isinstance(r.event, ExitEvent)}
        fs_enabled = "worker-filesystem" not in masks and "filesystem" in channels
        conn_complete = "network-connect" in channels
        conn_present = all(f"network-connect/{name}" in data for name in ("context.jsonl", "events.raw"))
        conn_enabled = "worker-network" not in masks and (conn_complete or (proxy_bounds and conn_present))
        transfers_clean = "network-transfer" in channels
        has_transfer = "worker-network-transfer" not in masks and all(
            f"network-transfer/{f}" in data for f in ("context.jsonl", "events.raw"))
        @lru_cache(maxsize=32)
        def socket_rows(channel, pid):
            return worker_socket_records(data, channel, pid)

        files = file_records(data) if fs_enabled else []
        for job in case["jobs"]:
            matching = [call for call in case["calls"] if call.get("job_id") == job["job_id"]
                        and call["call_id"] == job["terminal_call"]]
            if len(matching) != 1:
                continue
            folder = matching[0]["source"]
            plan = json.loads(members.get(folder + "slurm/input-plan.json", b"{}"))
            command = job["launch"]["worker"]
            if not plan or "/usr/bin/python3" not in command:
                continue
            argv = tuple(s.encode() for s in command[command.index("/usr/bin/python3"):])
            for r in range(job["rank_count"]):
                unit = f"{job['job_id']}/{r}"
                task = (int(job["job_id"]), 0, r)
                rank_notices = [n for n in notices if (n["job_id"], n["step_id"], n["global_task_id"]) == task]
                if rank_notices:
                    if unit in image_owners or len(rank_notices) != 1:
                        raise ValueError("multiple SPANK entries for one NOAA job, step and global rank")
                    image_owners[unit] = host
                    bound = worker_image(task, argv, intervals, execs, exits,
                                         binding["collectors_ready_boottime_ns"], terminal["capture_stopped_boottime_ns"])
                    if bound:
                        exe, end, seq = bound
                        resource = resources["worker-image-lifetime"]
                        resource["covered"].append(unit)
                        resource["observations"].append(dict(unit=unit, job=job["job_id"], rank=r, host=host,
                            boot=boot, pid=exe.tgid, cgroup=exe.cgroup_id, argv=command[command.index("/usr/bin/python3"):],
                            exec_record=exe.sequence, exit_record=seq, exec_boot_ns=exe.boot_ns, exit_boot_ns=end,
                            task_pid=rank_notices[0]["task_pid"], task_entry_ns=rank_notices[0]["callback_ns"],
                            source_sha256={key: pins[key] for key in
                                           ("notices.jsonl", "success/events.jsonl", "process/events.jsonl")}))
                        if conn_enabled:
                            traffic = image_proxy_operations(exe.tgid, exe.cgroup_id, exe.boot_ns, end,
                                socket_rows("network-connect", exe.tgid),
                                socket_rows("network-transfer", exe.tgid) if has_transfer else (), strict=proxy_bounds)
                            context = dict(unit=unit, process=dict(host=host, boot=boot, pid=exe.tgid,
                                           cgroup=exe.cgroup_id, exec=exe.sequence, exit=seq),
                                           start=exe.boot_ns, end=end)
                            pin = {"network-connect/events.raw": pins["network-connect/events.raw"]}
                            plain = resources["worker-image-proxy-connects"]
                            plain["observations"].append(dict(context, source_sha256=pin, peer_operations=[
                                {k: v for k, v in op.items() if k != "transfer_records"} for op in traffic]))
                            if conn_complete:
                                plain["covered"].append(unit)
                            joined = resources["worker-image-proxy-connects-with-transfer"]
                            if has_transfer:
                                joined["observations"].append(dict(context, peer_operations=traffic, source_sha256={
                                    **pin, "network-transfer/events.raw": pins["network-transfer/events.raw"]}))
                                if proxy_bounds:
                                    joined["observations"][-1]["transfer_complete"] = transfers_clean
                            if transfers_clean and has_transfer and conn_complete:
                                joined["covered"].append(unit)
                start_name = folder + f"work/science-begin-{r}.json"
                marker = json.loads(members.get(start_name, b"{}"))
                if marker.get("host") != host:
                    continue
                view, gate, finish = [json.loads(members.get(folder + f"work/{stem}-{r}.json", b"{}"))
                                      for stem in ("view", "site-launch", "science-end")]
                window = rank_window(job, marker, view, gate, finish, plan, boot, host, argv, intervals, execs,
                                     exits, binding["collectors_ready_boottime_ns"], terminal["capture_stopped_boottime_ns"])
                if not window:
                    resources["rank-exit"]["gaps"][unit] = "rank, mount view or unique kernel lifetime unavailable"
                    continue
                process, start, stop, end, item = window
                context = dict(unit=unit, job=job["job_id"], rank=r, item=item, selected=plan[item],
                               process=process, start=start, marker_end=stop, kernel_exit=end)
                exit_resource = resources["rank-exit"]
                exit_resource["covered"].append(unit)
                exit_resource["observations"].append(dict(context, source_sha256={k: pins[k] for k in
                    ("success/events.jsonl", "process/events.jsonl", "notices.jsonl")}))
                for name, finish_time in (("worker-marker-file-opens", stop), ("worker-exit-file-opens", end)):
                    if not fs_enabled or finish_time is None:
                        continue
                    resource = resources[name]
                    observation = file_window(files, process, start, finish_time, pins["filesystem/filesystem.raw"],
                                              include_flags=include_file_flags)
                    resource["covered"].append(unit)
                    resource["observations"].append(dict(observation, unit=unit, item=item))
                if conn_enabled and process["namespace"]:
                    sockets = socket_rows("network-connect", process["pid"])
                    transfers = socket_rows("network-transfer", process["pid"]) if has_transfer else ()
                    traffic = _proxy_operations(process["pid"], process["cgroup"], process["namespace"],
                                                start, end, sockets, transfers, strict=proxy_bounds)
                    if proxy_bounds:
                        traffic = [dict(op, network_namespace_inode=process["namespace"]) for op in traffic]
                    connects = resources["worker-exit-proxy-connects"]
                    if conn_complete:
                        connects["covered"].append(unit)
                    connects["observations"].append(dict(context, source_sha256={
                        "network-connect/events.raw": pins["network-connect/events.raw"]},
                        peer_operations=[{k: v for k, v in op.items() if k != "transfer_records"} for op in traffic]))
                    if not has_transfer:
                        continue
                    resource = resources["worker-exit-network"]
                    resource["observations"].append(dict(context, peer_operations=traffic,
                        transfer_complete=transfers_clean, source_sha256={k: pins[k] for k in
                            ("network-connect/events.raw", "network-transfer/events.raw")}))
                    if transfers_clean and conn_complete:
                        resource["covered"].append(unit)
                    else:
                        resource["gaps"][unit] = "transfer source incomplete"
    for name, value in resources.items():
        missing = set(value["expected"]) - set(value["covered"])
        value.update(window=WORKER_MARKER_WINDOW if name == "worker-marker-file-opens" else WORKER_EXIT_WINDOW,
                     status="not-applicable" if not expected else "complete" if not missing else
                     "partial" if value["observations"] else "unavailable",
                     unavailable=sorted(missing))
        for key in sorted(missing):
            value["gaps"].setdefault(key, resources["rank-exit"]["gaps"].get(key,
                "required source withheld, incomplete or marker unavailable"))
        if name == "worker-image-lifetime":
            value["window"] = PROCESS_LIFETIME_WINDOW
            value["gaps"] = {key: "rank entry or unique worker executable lifetime unavailable" for key in sorted(missing)}
        if name.startswith("worker-image-proxy-connects"):
            value["window"] = PROCESS_LIFETIME_WINDOW
            value["gaps"] = {key: "worker executable lifetime or required network source incomplete" for key in sorted(missing)}
            value["counts"] = worker_network_counts(value["observations"], complete=value["status"] == "complete",
                                                    require_transfer=name.endswith("with-transfer"))
        if name.endswith("file-opens"):
            value["counts"] = summarize_files(value["observations"], complete=value["status"] == "complete")
        if name == "worker-exit-network":
            total = sum(len(row["peer_operations"]) for row in value["observations"])
            value["connections"] = dict(observed=total, total=total if value["status"] == "complete" else None,
                                        unit="occurrence")
        if name in ("worker-exit-network", "worker-exit-proxy-connects"):
            value["counts"] = worker_network_counts(value["observations"], complete=value["status"] == "complete",
                                                    require_transfer=name == "worker-exit-network")
    if proxy_bounds:
        from .study_proxy_transfer import aggregate_bounds, connection_bounds

        for prefix, suffix in (("worker-image", "proxy-connects-with-transfer"), ("worker-exit", "network")):
            connect = resources[prefix + "-proxy-connects"]
            joined = resources[f"{prefix}-{suffix}"]
            plain_rows = {row["unit"]: row for row in connect["observations"]}
            joined_rows = {row["unit"]: row for row in joined["observations"]}
            complete = set(connect["covered"])
            answers = {}
            for unit in expected:
                plain, transfer = plain_rows.get(unit), joined_rows.get(unit)
                if prefix == "worker-exit":
                    # The scientific marker row uses kernel_exit as the endpoint.
                    plain = dict(plain, end=plain["kernel_exit"]) if plain else None
                    transfer = dict(transfer, end=transfer["kernel_exit"]) if transfer else None
                answers[unit] = connection_bounds(
                    plain, transfer, connect_complete=unit in complete,
                    transfer_complete=bool(transfer and transfer["transfer_complete"]),
                    transfer_withheld=bool({"worker-network", "worker-network-transfer"} & masks),
                    connect_withheld="worker-network" in masks)
            joined["rank_connection_bounds"] = answers
            joined["connection_bounds"] = aggregate_bounds(answers)
    if scientific_stage_bounds:
        from .study_stage_proxy import MEASURE, stage_bounds

        connect = resources["worker-image-proxy-connects"]
        transfer = resources["worker-image-proxy-connects-with-transfer"]
        stage = resources["worker-exit-network"]["rank_connection_bounds"]
        plain_rows = {row["unit"]: row for row in connect["observations"]}
        transfer_rows = {row["unit"]: row for row in transfer["observations"]}
        complete = set(connect["covered"])
        answers = {}
        for unit in expected:
            row = transfer_rows.get(unit)
            answers[unit] = stage_bounds(
                unit, stage[unit], plain_rows.get(unit), row, bool(row and row["transfer_complete"]),
                lifetime_complete=unit in complete, connect_withheld="worker-network" in masks,
                transfer_withheld=bool({"worker-network", "worker-network-transfer"} & masks))
        resources[MEASURE] = dict(rank_answers=answers, bounds=aggregate_bounds(answers))
    return resources, addresses


def native_windows(trial: dict, rows: list[dict], inputs, masks: set[str], *, proxy_bounds: bool = False) -> dict:
    run, _, kind = trial["id"].partition("/")
    name = f"{run}/campaign-replay.json"
    archive = f"{run}/{kind}-records.tar.gz"
    if name not in inputs.pins or archive not in inputs.pins:
        return {}
    replay = json.loads(inputs.read(name))
    if replay.get("execution_contract") != "ambit.measured-execution/v1" or kind not in replay["cases"]:
        return {}
    case = replay["cases"][kind]
    login, l_refs = login_windows(inputs, run, case["login"], rows, masks)
    worker, w_refs = worker_windows(inputs, run, case, inputs.archive(archive), masks, proxy_bounds=proxy_bounds)
    ordinary = [ref(name), ref(archive)]
    for group, refs in ((login, l_refs), (worker, w_refs)):
        for resource in group.values():
            resource["sources"] = [*ordinary, *refs]
    return dict(resources=dict(login, **worker), sources=[*ordinary, *l_refs, *w_refs])
