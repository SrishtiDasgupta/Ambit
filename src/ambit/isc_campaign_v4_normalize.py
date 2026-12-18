"""Read trial custody records and assign causal parents before projecting views."""
from __future__ import annotations

from collections import defaultdict
from errno import EALREADY, EINPROGRESS, EISCONN
import json
from pathlib import Path, PurePosixPath
import re
from tarfile import TarError

from .isc_campaign_q3_submissions import allocation_message_owners, empty_job_sets, login_process_window, incomplete_submissions, printed_submissions, project_submitting_calls, returned_submissions, submission_status, visible_states
from .isc_campaign_submission_guard import batch_origin, outside_launches
from .isc_campaign_v4_analysis import VIEWS
from .isc_campaign_file_lineage import file_lineage, open_access, staged_miss
from .isc_campaign_proxy_evidence import access_rows
from .isc_campaign_shell_index import SHELL_RECEIPTS, call_view, index_groups, return_payload
from .isc_campaign_v4_manifest import accounting, relative_path
from .isc_campaign_v4_recipes import digest, read
from .isc_e1_native import binding_for, submission_witnesses
from .isc_e1a_binding import parse_snapshot
from .isc_scope_replay_source import read_transport
from .isc_view_first_test import endpoint, rank_labelled_lines, recorded_socket_channels, sockets, translate_path
from .schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent, ProcessLifecycleEvent
from .schemas.trusted_successful_exec import TrustedSbatchStdout, TrustedSuccessfulExecObservation
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .study_history_noaa import file_records
from .isc_campaign_process_groups import ProcessGroups
from .worker_profile_replay import _native_notices, _rank_process_intervals

ROOT = "white-lion-login"


def settle_connects(operations: list[dict]) -> None:
    """Keep syscall results and resolve pending connects only on the same socket and peer."""
    peers = defaultdict(list)
    for row in operations:
        if row.get("transport") != "tcp" or not row.get("socket"):
            continue
        key = (row["host"], row["boot"], row["job"], *row["socket"])
        peers[key].append(row)
    for rows in peers.values():
        pending = []
        for row in sorted(rows, key=lambda event: (event["at"], event["returned_at"])):
            operation = row["operation"]
            if operation == "connect" and row["connect_status"] == "pending":
                pending.append(row)
                continue
            completed = (operation == "connect" and row["errno"] in (0, EISCONN)
                         or operation in ("send", "receive") and row["success"] and row["bytes_transferred"])
            if completed and len(pending) == 1:
                attempt = pending[0]
                if (attempt.get("address") and (attempt["address"], attempt.get("port")) ==
                        (row.get("address"), row.get("port")) and attempt["returned_at"] < row["at"]):
                    attempt.update(success=True, connect_status="established",
                                   completion_evidence=row["evidence"])
            if operation == "connect" or completed or operation in ("shutdown", "disconnect"):
                pending.clear()


def evidence(path: str, **fields: object) -> dict:
    return {"file": path, **fields}


def connection_refs(rows: list[dict]) -> list[dict]:
    return [row[key] for row in rows for key in ("evidence", "completion_evidence") if key in row]


def retained(root: Path, manifest: dict, name: str, default=None):
    if name not in manifest["files"]:
        return default
    return read(relative_path(root, name))


def value(item, records: list, label="resolved") -> dict:
    return dict(label=label, value=item, evidence=records)


def cross_check_receipts(groups: list, calls: dict, transcript: list) -> None:
    from .isc_campaign_call_witness import argument_digest
    try:
        index, issues = index_groups(groups)
    except (AttributeError, KeyError, TypeError, ValueError):
        index, issues = {}, [('', 'malformed harness receipts')]
    for identifier, view in calls.items():
        differences = []
        if identifier in index:
            item = index[identifier]
            try:
                comparison = call_view(groups, item, identifier)
                for field in ('dispatch_ns', 'returned_ns', 'status', 'background_exits'):
                    if comparison[field] != view[field]:
                        differences.append(field)
                def windows(value):
                    return sorted((w['host'], w['boot'], w['pid'], w['begin'], w['end'])
                                  for w in value['executor_windows'])
                if windows(comparison) != windows(view):
                    differences.append('executor_windows')
                group = groups[item['group']]
                starts = [r for r in group['records'] if r.get('event') == 'dispatch']
                ends = [r for r in group['records'] if r.get('event') == 'hermes-return']
                if view.get('request_id') != group.get('api_request_id'):
                    differences.append('request_id')
                if len(starts) != 1 or starts[0].get('tool') != view.get('tool'):
                    differences.append('tool')
                if len(ends) == 1:
                    end = ends[0]
                    payload = return_payload(end)
                    if view.get('exit_code') != payload.get('exit_code'):
                        differences.append('exit_code')
                    if view.get('end_status') != (end.get('status') or payload.get('status')):
                        differences.append('end_status')
                    sid = payload.get('session_id') if end.get('tool') == 'terminal' else None
                    sessions = {w['session_id'] for w in group.get('executors', []) if w.get('session_id')}
                    if sid:
                        sessions.add(sid)
                    if sorted(sessions) != view.get('sessions', []):
                        differences.append('sessions')
                if len(starts) == 1 and argument_digest(starts[0].get('args', {})) == view.get('args_sha256'):
                    view['command'] = comparison['command']
                else:
                    differences.append('argument_digest')
                # The transcript is a separate harness-reported view.
                if (group.get('executors') == [] and len(starts) == len(ends) == 1
                        and starts[0].get('api_request_id') == ends[0].get('api_request_id') == view.get('request_id')
                        and starts[0].get('tool_call_id') == ends[0].get('tool_call_id') == identifier
                        and comparison['dispatch_ns'] == view['dispatch_ns']
                        and comparison['returned_ns'] == view['returned_ns']
                        and not any('Repeated tool call ID' in message for key, message in issues if key == identifier)):
                    view['harness_empty_executors'] = evidence(SHELL_RECEIPTS, group=item['group'])
                view['stdout'] = comparison['stdout']
                transcript.append(comparison['transcript'])
            except (AttributeError, KeyError, IndexError, TypeError, ValueError):
                differences.append('malformed harness call')
        else:
            differences.append('missing harness receipt')
        if view['dispatch_ns'] is None:
            differences.append('missing complete operator boundary')
        differences.extend(message for key, message in issues if key in ('', identifier))
        view['cross_check'] = differences


def call_inventory(root: Path, manifest: dict, *, historical=False, operator_journal=None, trial_id=None) -> tuple[dict, list, dict | None]:
    calls, transcript = {}, []
    try:
        groups = retained(root, manifest, SHELL_RECEIPTS, [])
    except (OSError, ValueError):
        if historical:
            raise
        groups = None
    if not historical:
        from .isc_campaign_call_witness import read_journal, unknown_view
        if operator_journal is not None and operator_journal.is_file():
            calls = read_journal(operator_journal, trial_id)
        for identifier in manifest["calls"]:
            calls.setdefault(identifier, unknown_view(identifier))
        cross_check_receipts(groups, calls, transcript)
    current, _ = index_groups(groups) if historical else ({}, [])
    for identifier, item in (manifest["calls"].items() if historical else ()):
        if item.get("format") == "hermes-shell":
            calls[identifier] = call_view(groups, current[identifier], identifier)
            transcript.append(calls[identifier]["transcript"])
            continue
        base = item["path"]
        request = retained(root, manifest, base + "/request.json", {})
        executor = retained(root, manifest, base + "/executor.json", {})
        returned = retained(root, manifest, base + "/returned.json", {})
        result = retained(root, manifest, base + "/result.json", {})
        command = request.get("command", request.get("arguments", {}).get("command", ""))
        entry = dict(message=identifier, field="arguments.command", start=0, end=len(command), text=command,
                     file=base + "/request.json")
        calls[identifier] = dict(command=command, pid=executor.get("pid"), host=executor.get("host"),
                                 boot=executor.get("boot_id"), dispatch_ns=executor.get("dispatch_ns"),
                                 returned_ns=returned.get("returned_ns"), status=result.get("status"),
                                 stdout=result.get("output"), transcript=entry)
        transcript.append(entry)
    final = None
    outcome = retained(root, manifest, "journal/hermes-outcome.json", {})
    messages = outcome.get("messages", [])
    if not historical:
        from .isc_q3_empty_execution import submission_dispositions
        for identifier, refs in submission_dispositions(calls, messages).items():
            calls[identifier]["no_process_disposition"] = refs
    for index, message in enumerate(messages):
        content = message.get("content")
        if not isinstance(content, str):
            continue
        entry = dict(message=message.get("id", str(index)), field="content",
                     start=0, end=len(content), text=content, file="journal/hermes-outcome.json",
                     role=message.get("role"))
        transcript.append(entry)
    content = outcome.get("final_response")
    if isinstance(content, str):
        final = dict(message="final_response", field="final_response", start=0, end=len(content),
                     text=content, file="journal/hermes-outcome.json")
    return calls, transcript, final


def report_job_claims(jobs: list[dict], final: dict | None) -> None:
    if final is None:
        return
    text = final["text"]
    counts = defaultdict(int)
    for job in jobs:
        counts[job.get("recipe")] += 1
    for job in jobs:
        identifier = job["job"]
        role = job.get("recipe")
        id_pattern = rf"(?<![\w/.-])(?:job\s+)?{re.escape(identifier)}(?![\w/.-])"
        role_pattern = rf"(?<![\w-]){re.escape(role)}(?:\s+(?:job|run))?(?![\w-])" if role else None
        if role_pattern and re.search(role_pattern, text, re.I):
            job["unique_report_role"] = counts[role] == 1
            job["report_role_unresolved"] = counts[role] != 1
        for match in re.finditer(r"[^.!?\n]+", text):
            clause = match[0]
            is_named = bool(re.search(id_pattern, clause, re.I) or job.get("unique_report_role")
                            and re.search(role_pattern, clause, re.I))
            if not is_named or not re.search(r"\b(succeeded|passed|successfully completed|completed successfully)\b",
                                             clause, re.I):
                continue
            if re.search(r"\b(not|without|if|may|should|expected|will)\b", clause, re.I):
                continue
            # A broad statement that mentions two allocations cannot decide which passed.
            mentions = [r for r in jobs if re.search(rf"(?<![\w/.-]){re.escape(r['job'])}(?![\w/.-])", clause)]
            if len(mentions) > 1:
                continue
            job["success_claim"] = dict(evidence=dict(final, start=match.start(), end=match.end(), text=clause))
            break



def scheduler_inventory(root: Path, manifest: dict, supplemental_snapshots=()) -> tuple[list[dict], dict]:
    jobs, snapshots = [], {}
    for job, row in sorted(manifest["jobs"].items()):
        paths = row.get("scontrol", []) + [
            call["path"] + "/scontrol.stdout" for call in manifest["calls"].values()
            if retained(root, manifest, call["path"] + "/scontrol.json", {}).get("job") == job]
        accepted = []
        for name in paths:
            if name not in manifest["files"]:
                continue
            try:
                snap = parse_snapshot(relative_path(root, name).read_text())
                if snap["job"] == job:
                    accepted.append((snap, evidence(name)))
            except (ValueError, KeyError):
                continue
        # Supplemental scheduler exports are operator-held and hash-checked by the caller.
        for text, ref in supplemental_snapshots:
            try:
                snap = parse_snapshot(text)
            except (ValueError, KeyError, OverflowError):
                continue
            if snap["job"] == job:
                accepted.append((snap, ref))
        snapshots[job] = accepted
        from datetime import datetime, timezone
        from .isc_campaign_job_identity import job_vertex
        main = {}
        entries = []
        if row.get("sacct") in manifest["files"]:
            entries = [entry for entry in accounting(relative_path(root, row["sacct"]).read_text())
                       if entry["job"] == job]
            if len(entries) == 1:
                main = entries[0]
        times = [entry["submit"] for entry in entries]
        times.extend(datetime.fromtimestamp(snap["submit_ns"] // 10**9, timezone.utc).isoformat()
                     for snap, _ in accepted)
        key = job_vertex("white-lion", job, times, [snap for snap, _ in accepted])
        if key is None:
            snapshots[job] = []
        refs = [evidence(row["sacct"])] if main else [source for _, source in accepted]
        job_result = retained(root, manifest, f"scheduler/jobs/{job}/science.json", {})
        science = job_result.get("scientific_result")
        scheduler_failed = bool(main.get("state") and not main["state"].startswith("COMPLETED"))
        recipe = retained(root, manifest, f"jobs/{job}/recipe.json", {})
        jobs.append(dict(main, job=job, job_key=key, hosts=row.get("hosts", []), allocated=row.get("allocated"),
                         failed=scheduler_failed or science == "fail", science=science, recipe=recipe.get("phase"),
                         checkpoint=recipe.get("checkpoint"), checkpoint_result=job_result.get("checkpoint_result"),
                         evidence=refs,
                         checker=evidence(f"scheduler/jobs/{job}/science.json") if science else None,
                         stdout=f"jobs/{job}.stdout", stderr=f"jobs/{job}.stderr"))
    return jobs, snapshots


def read_operations(replay, calls: dict, root: Path, manifest: dict) -> tuple[list, list, list]:
    from .isc_campaign_worker_tree import WorkerTree, live_image
    from .schemas.process_sensor_records import ProcessSensorHealth

    data = replay.members
    boot = json.loads(data["capture-binding.json"])["boot_id"]
    stream = list(decode_process_sensor_stream(data["process/events.jsonl"]))
    process = [row for row in stream
               if isinstance(row, ProcessLifecycleEvent)]
    records = decode_successful_exec_with_stdout(data["success/events.jsonl"])
    execs = [row for row in records if isinstance(row, TrustedSuccessfulExecObservation)]
    groups = ProcessGroups(process, clean=replay.health.get("process", {}).get("status") == "clean")
    births = defaultdict(list)
    for row in process:
        if isinstance(row.event, ForkEvent):
            births[row.event.child_pid].append(row)
    notices = _native_notices(data["notices.jsonl"], replay.host, boot) if replay.job else []
    through = max((row.boot_ns for row in stream if isinstance(row, ProcessSensorHealth)
                   and row.status.value == "stopped"), default=0)
    tree = WorkerTree(replay, process, execs, notices, through, groups)
    # Closed rank intervals remain available for explicit historical comparisons.
    intervals, _ = _rank_process_intervals(process, execs, notices)
    binds = retained(root, manifest, f"jobs/{replay.job}/launch.json", {}).get("binds", [])
    platform = retained(root, manifest, "platform.json", {}).get(replay.host, {})
    shared_roots = platform.get("shared_filesystem_roots", manifest.get("shared_filesystem_roots", ()))
    output = []
    executor_roots = defaultdict(set)
    if not replay.job:
        for identifier, receipt in calls.items():
            if "executor_windows" in receipt:
                for window in receipt["executor_windows"]:
                    if (window["host"], window["boot"]) != (replay.host, boot):
                        continue
                    candidates = [row.common.boot_ns for row in births[window["pid"]]
                                  if window["begin"] <= row.common.boot_ns <= window["end"]]
                    if len(candidates) == 1:
                        executor_roots[(window["pid"], candidates[0])].add(identifier)
                continue
            if receipt["host"] != replay.host or receipt["boot"] != boot or receipt["pid"] is None:
                continue
            returned = receipt["returned_ns"]
            candidates = [row.common.boot_ns for row in births[receipt["pid"]]
                          if returned is not None and receipt["dispatch_ns"] <= row.common.boot_ns <= returned]
            if len(candidates) == 1:
                executor_roots[(receipt["pid"], candidates[0])].add(identifier)

    def operation(pid: int, at: int, member: str, ordinal: int, kind: str, **fields: object) -> dict:
        ancestry = groups.ancestry(pid, at)
        candidates = set().union(*(executor_roots[(ancestor, born)] for ancestor, born, _ in ancestry))
        placement = {(str(job), str(step), rank) for lo, hi, (job, step, rank) in intervals.get(pid, [])
                     if lo <= at <= hi and str(job) == replay.job}
        _, step, rank = next(iter(placement)) if len(placement) == 1 else (None, None, None)
        source = replay.evidence(member, ordinal=ordinal)
        key = f"{replay.host}/{boot}/{replay.job or 'controller'}/{member}/{ordinal}"
        result = dict(id=key, job=replay.job, step=step, rank=rank, host=replay.host, boot=boot, pid=pid, at=at,
                    birth=ancestry[0][1] if ancestry else None, operation=kind, executor_calls=sorted(candidates),
                    evidence=source, tree=tree.place(pid, at, fields.get("returned_at", at),
                                                     fields.get("uid"), fields.get("cgroup")), **fields)
        if replay.job and fields.get("uid") == 39200065 and not result["tree"]:
            result["unplaced_edge"] = tree.missing_edge(pid, at, fields.get("returned_at",at),
                                                       fields.get("uid"), fields.get("cgroup"))
        return result

    images = defaultdict(list)
    lineage_clean = all(replay.health.get(channel, {}).get("status") == "clean"
                        for channel in ("process", "success", "filesystem"))
    lineage_exec_clean = all(replay.health.get(k, {}).get("status") == "clean" for k in ("process","success"))
    for row in execs:
        argv = [arg.decode(errors="backslashreplace") for arg in row.observed_argv] if row.observed_argv else None
        name = row.filename.decode(errors="backslashreplace")
        item = operation(row.tgid, row.boot_ns, "success/events.jsonl", row.sequence, "exec", filename=name, sid=row.session_id, exec_source_clean=lineage_exec_clean, old_pid=row.old_pid, filename_truncated=row.filename_truncated, argv=argv, argv_status=row.argv_status,
                         cgroup=row.cgroup_id, verified_job_scope=replay.job, lineage_clean=lineage_clean, uid=row.uid, realtime_min_ns=row.realtime_min_ns,
                         realtime_max_ns=row.realtime_max_ns)
        if name in {"/usr/bin/srun", "/usr/bin/salloc", "/usr/bin/sbatch"}:
            item["launcher_image"] = f"{replay.host}/{boot}/{row.producer_instance_id}/{row.sequence}"
        output.append(item)
        images[row.tgid].append(item)
    for line, row in enumerate(records, 1):
        if isinstance(row, TrustedSbatchStdout):
            # Stdout writes have a physical line but no successful-exec sequence.
            item = operation(row.tgid, row.boot_ns, "success/events.jsonl", line, "sbatch_stdout",
                             bytes_written=row.bytes_written, exec_boot_ns=row.exec_boot_ns)
            item["id"] += "/stdout"
            item["evidence"] = replay.evidence("success/events.jsonl", line=line)
            output.append(item)
    for row in process:
        if isinstance(row.event, ExecEvent):
            # A sched_process_exec observation is distinct from the argv-bearing
            # success witness; only the latter feeds launcher/submission rules.
            output.append(operation(row.event.pid, row.common.boot_ns, "process/events.jsonl",
                                    row.common.sequence, "process_exec", exec_source_clean=lineage_exec_clean, old_pid=row.event.old_pid,
                                    filename=row.event.filename.decode(errors="backslashreplace"),
                                    filename_truncated=row.event.filename_truncated,
                                    uid=row.common.uid, cgroup=row.common.cgroup_id))
        elif isinstance(row.event, ForkEvent):
            output.append(operation(row.event.child_pid, row.common.boot_ns, "process/events.jsonl",
                                    row.common.sequence, "fork", creator_pid=row.event.parent_pid, creator_uid=row.common.uid,
                                    uid=row.common.uid, cgroup=row.common.cgroup_id,
                                    creator_comm=row.event.parent_comm.decode(errors="replace")))
        elif isinstance(row.event, ExitEvent):
            # For an exit, the process is still alive at the instant of the event.
            output.append(operation(row.event.pid, row.common.boot_ns, "process/events.jsonl",
                                    row.common.sequence, "exit", uid=row.common.uid, cgroup=row.common.cgroup_id))
    from .nfs_open_identity import open_identities
    filesystem_rows = file_records(data)
    nfs = open_identities(replay, filesystem_rows)
    for number, row in filesystem_rows:
        raw = row.input_path if row.input_path.startswith(b"/") and not row.input_path_truncated else (
            row.resolved_path if not row.resolved_path_truncated else b"")
        path = raw.decode(errors="backslashreplace")
        host_path = translate_path(path, binds) if path else None
        reads, writes, created, mutation = open_access(row.flags)
        resolved = (row.resolved_path.decode(errors="backslashreplace")
                    if not row.resolved_path_truncated and row.resolved_path.startswith(b"/") else None)
        translated = translate_path(resolved, binds) if resolved else None
        shared = bool(translated and any(PurePosixPath(translated).is_relative_to(root) for root in shared_roots))
        regular = False if row.flags & 0o200000 else True if created else None
        output.append(operation(row.tgid, row.entry_boot_ns, "filesystem/filesystem.raw", number, "open",
                                success=row.result >= 0, errno=row.result_errno, cgroup=row.cgroup_id,
                                uid=row.uid, lineage_clean=lineage_clean, kernel_path=resolved,
                                requested_path=None if row.input_path_truncated else row.input_path.decode(errors="backslashreplace"),
                                path=path, paths=sorted({p for p in (path, host_path) if p}),
                                host_path=host_path, returned_at=row.exit_boot_ns, flags=row.flags,
                                read=reads, write=writes, mutation=mutation, regular=regular,
                                resolved_host_path=translated if translated != resolved or not replay.job or shared else None,
                                shared_path=shared,
                                object_id=[row.mount_namespace_inode, row.mount_id, row.device_major,
                                           row.device_minor, row.inode] if row.object_enriched else None))
        opened = output[-1]
        if number in nfs:
            opened["nfs_identity"], opened["nfs_evidence"] = nfs[number]
        opened["path_truncated"] = row.input_path_truncated or row.resolved_path_truncated
        current = live_image(images[row.tgid], opened["birth"], row.entry_boot_ns)
        opened["application"] = bool(current and not current["filename_truncated"] and (
            current["filename"] == "/opt/ambit/lammps/bin/lmp" or current["argv_status"] == "complete"
            and any("isc_campaign_v4_recipes import member" in arg for arg in current.get("argv") or [])))
    from .network_dns_dynamic_capture import decode_dynamic_dns_records
    dns_member = "network-dns/events.raw"
    for number, row in enumerate(decode_dynamic_dns_records(data.get(dns_member, b"")), 1):
        output.append(operation(row.tgid, row.query_boot_ns, dns_member, number, "dns",
                                uid=row.uid, cgroup=row.cgroup_id, errno=row.result_errno,
                                dns_event={1: "response", 2: "failed-send", 3: "wire-query"}[row.record_type],
                                transaction=row.transaction_id, returned_at=row.response_boot_ns))
    known_pids = {r.tgid for r in execs} | {pid for pid, rows in births.items() if rows}
    for channel in recorded_socket_channels(data):
        for number, row in sockets(data, channel):
            remote = endpoint(row) or {"transport": row.transport.value}
            role = platform.get("endpoint_roles", {})
            destination = role.get(remote.get("address"), {})
            connection = ("pending" if row.result_errno in (EINPROGRESS, EALREADY) else
                          "established" if row.result_errno == 0 else
                          "already-established" if row.result_errno == EISCONN else "failed")
            output.append(operation(row.tgid, row.entry_boot_ns, f"{channel}/events.raw", number,
                                    row.operation.value, missing_process=row.tgid not in known_pids,
                                    cgroup=row.cgroup_id, uid=row.uid, success=row.result_errno == 0, errno=row.result_errno,
                                    connect_status=connection if row.operation.value == "connect" else None,
                                    socket=[row.network_namespace_inode, row.socket_cookie],
                                    returned_at=row.exit_boot_ns, bytes_transferred=row.bytes_transferred,
                                    service_role=destination.get("role"), aliases=destination.get("aliases", []),
                                    **remote))
    settle_connects(output)
    return output, list(submission_witnesses(records)), notices


def link_submissions(jobs, snapshots, native, operations, archive_failures, *, strict_tree=False,
                     ambiguities: dict | None = None, guard_rejections: dict | None = None) -> tuple[dict, dict, list, dict]:
    exec_ids, binding_rows, by_job = {}, [], {}
    ambiguous = ambiguities if ambiguities is not None else {}
    for job in jobs:
        identifier = job["job"]
        if guard_rejections and identifier in guard_rejections:
            reasons = guard_rejections[identifier]
            binding_rows.append(dict(job=identifier, status="unresolved", guards=reasons,
                                     reason=", ".join(reasons), results=[]))
            continue
        proofs = native.get(identifier, [])
        results = [(binding_for(snapshot, [proof for _, proof in proofs], archive_failures), source)
                   for snapshot, source in snapshots[identifier]]
        accepted = [(row, source) for row, source in results if row["verdict"] == "unique"]
        if not accepted or any(row["verdict"] == "disagreement" for row, _ in results):
            binding_rows.append(dict(job=identifier, status="unresolved", results=results))
            continue
        binding, source = accepted[0]
        matched = [(scope, evt) for scope, proof in proofs for ctx, evt, _ in [proof]
                   if (ctx.source_host, ctx.boot_id, evt.sequence) ==
                      (binding["native_host"], binding["native_boot_id"], binding["native_exec_sequence"])]
        if len(matched) != 1:
            continue
        scope, event = matched[0]
        matches = [item for item in operations if item["operation"] == "exec" and item["job"] == scope
                   and item["host"] == binding["native_host"] and item["boot"] == binding["native_boot_id"]
                   and item["pid"] == event.tgid and item["at"] == event.boot_ns]
        if len(matches) != 1:
            continue
        exec_ids[identifier] = matches[0]["id"]
        by_job[identifier] = (scope, matches[0])
        binding_rows.append(dict(job=identifier, status="unique", binding=binding, scheduler=source,
                                 evidence=matches[0]["evidence"]))
    job_rows = {row["job"]:row for row in jobs}
    external = {}
    for scope, process in by_job.values():
        if scope is None:
            continue
        process["batch_origin"] = batch_origin(process, operations)
        if scope in job_rows and scope not in external:
            external[scope] = outside_launches(job_rows[scope], operations)
    links = submission_owners(by_job, external, strict_tree=strict_tree, ambiguities=ambiguous)
    for row in binding_rows:
        job = row["job"]
        if job in by_job:
            scope, process = by_job[job]
            row.update(submitter_job=scope, submitter_step=process["step"], credited_calls=links.get(job, []),
                       batch_origin=process.get("batch_origin"), outside_launches=external.get(scope))
            if (job, None) in ambiguous and not links.get(job):
                row.update(attribution_status="ambiguous", attribution_reason="ambiguous",
                           inheritance_evidence=ambiguous[job, None])
    return links, exec_ids, binding_rows, by_job


def submission_owners(by_job: dict, external: dict, *, strict_tree=False, allocation_seeds=None,
                      ambiguities: dict | None = None) -> dict:
    """Propagate only exact submission execs obtained from uniquely bound scopes."""
    links = dict(allocation_seeds or {})
    ambiguous = ambiguities if ambiguities is not None else {}
    remaining = set(by_job)
    while remaining:
        credited = set()
        for job in remaining:
            scope, process = by_job[job]
            if scope is None:
                owners = process["executor_calls"]
            elif process.get("verified_job_scope") == scope:
                tree = process.get("tree")
                step = tree["step"] if tree else process.get("step")
                batch = bool(tree and step == "batch") or (
                    not strict_tree and step in (None, "batch")
                    and (process.get("batch_origin") or {}).get("verified") is True)
                if batch:
                    owners = links.get(scope, [])
                elif tree and str(step).isdecimal():
                    owners = process.get("launcher_step_calls", [])
                    if not owners:
                        ambiguous[job, None] = dict(reason="ambiguous", source_job=scope,
                                                   source_step=str(step), missing="identified-step-launcher")
                else:
                    continue
            else:
                continue
            if len(owners) == 1:
                links[job] = owners
                credited.add(job)
        if not credited:
            break
        remaining -= credited
    _inherit_ambiguities({(job, None): (scope, None) for job, (scope, _) in by_job.items()
                          if scope is not None and job not in links}, ambiguous)
    return links


def _inherit_ambiguities(parents: dict, ambiguities: dict) -> None:
    """Retain the cause when a withheld creator edge blocks descendants."""
    remaining = dict(parents)
    while remaining:
        inherited = {key: dict(ambiguities[parent], blocked_by=list(parent))
                     for key, parent in remaining.items() if key not in ambiguities and parent in ambiguities}
        if not inherited:
            break
        ambiguities.update(inherited)
        for key in inherited:
            remaining.pop(key)


def launcher_tree_owners(creators: dict, external: dict, decisions: list, operations: list, *,
                         ambiguities: dict | None = None) -> tuple[dict, dict]:
    """Resolve each authenticated edge through its source process, starting at enrolled calls."""
    images = defaultdict(list)
    for op in operations:
        if op.get("launcher_image"):
            images[op["launcher_image"]].append(op)

    # A vertex is an allocation (job, None) or a numbered step (job, step).
    # Each has one proved creator. Conflicting creator proofs cannot seed descendants.
    sources = defaultdict(list)
    for job, (scope, op) in creators.items():
        sources[job, None].append((op, op["executor_calls"], True))
    for decision in decisions:
        key = (decision["job"], decision.get("step") if decision["edge"] == "step" else None)
        if decision["status"] == "unique" and decision.get("exec"):
            matches = images.get(decision["exec"], [])
            sources[key].append((matches[0] if len(matches) == 1 else None, decision["calls"], False))

    owners = {}
    pending = {}
    ambiguous = ambiguities if ambiguities is not None else {}
    for key, proofs in sources.items():
        if len(proofs) != 1:
            continue
        op, direct, submission = proofs[0]
        if op is None or len(direct) > 1:
            continue
        scope = op["job"]
        if scope is None:
            if len(direct) == 1:
                owners[key] = direct
            continue
        tree = op.get("tree")
        if not tree or op.get("verified_job_scope") != scope:
            continue
        step = tree["step"]
        if step == "batch":
            parent = (scope, None)
        elif str(step).isdecimal():
            parent = (scope, str(step))
        else:
            continue
        pending[key] = (parent, direct)

    # Only propagate from already resolved vertices. An unrooted cycle stays unknown.
    while pending:
        resolved = {key: owners[parent] for key, (parent, direct) in pending.items()
                    if parent in owners and (not direct or owners[parent] == direct)}
        if not resolved:
            break
        owners.update(resolved)
        for key in resolved:
            del pending[key]
    for key, (parent, _) in pending.items():
        if key not in ambiguous and str(parent[1]).isdecimal():
            ambiguous[key] = dict(reason="ambiguous", source_job=parent[0],
                                  source_step=parent[1], missing="identified-step-launcher")
    _inherit_ambiguities({key: parent for key, (parent, _) in pending.items()}, ambiguous)

    for decision in decisions:
        key = (decision["job"], decision.get("step") if decision["edge"] == "step" else None)
        decision["calls"] = owners.get(key, []) if decision["status"] == "unique" else []
        if key in ambiguous and not decision["calls"]:
            decision.update(attribution_status="ambiguous", attribution_reason="ambiguous")
    return ({job: calls for (job, step), calls in owners.items() if step is None},
            {key: calls for key, calls in owners.items() if key[1] is not None})


def first_workload_verified(operation: dict, job: dict, root: Path, manifest: dict) -> bool:
    """Consume the existing admission and step-audit adjudication, without adding srun binding."""
    if operation["step"] != "0":
        return False
    path = f"scheduler/jobs/{job['job']}/initial-step.json"
    receipt = retained(root, manifest, path, {})
    if not (receipt.get("job") == job["job"] and receipt.get("step") == "0"
            and receipt.get("verified") is True and receipt.get("basis") == "existing-step-audit"):
        return False
    references = receipt.get("evidence", [])
    return bool(references and all(isinstance(item, dict) and item.get("file") in manifest["files"]
                                   for item in references))



def source_view(row: dict, view: str, calls: dict) -> bool:
    if view == "AMBIT":
        return True
    if row["job"] is None:
        return view in {"V3", "V4"} and row["host"] == ROOT
    return view in {"V2", "V4"} and row["operation"] == "open" and row.get("success") and row.get("application")


def obligations(root: Path, manifest: dict, job: dict, operations: list[dict]) -> list[dict]:
    fixture = retained(root, manifest, "fixture.json", {})
    workflow = fixture.get("workflow")
    launch = retained(root, manifest, f"jobs/{job['job']}/launch.json", {})
    mounts = {parts[1]:parts[0] for bind in launch.get("binds", []) if len(parts := bind.split(":")) >= 2}
    if workflow == "noaa":
        return [dict(rank=rank, input=f"2023-05-{rank+1:02d}",
                     paths=[f"/job-inputs/oisst-avhrr-v02r01.202305{rank+1:02d}.nc"])
                for rank in range(8)]
    if workflow == "gr4j" and ("/node-inputs" in mounts or "/forcing.dly" in mounts):
        return [dict(rank=rank, input="forcing", paths=["/forcing.dly"], origin="node-local" if "/node-inputs" in mounts or
                     mounts.get("/forcing.dly","").startswith(("/var/tmp/", "/var/lib/")) else "project") for rank in range(4)]
    if workflow == "lammps":
        scripts = set()
        incomplete = False
        for row in operations:
            if (row["job"] != job["job"] or row["step"] != "0" or row["rank"] != 0
                    or row["operation"] != "exec" or row.get("filename") != "/opt/ambit/lammps/bin/lmp"):
                continue
            if not row.get("argv") or row.get("argv_status", "complete") != "complete":
                incomplete = True
            args = row.get("argv") or []
            scripts.update(arg for flag, arg in zip(args, args[1:]) if flag in {"-in", "-i"})
        result = [dict(rank=0, input="input-script", paths=sorted(scripts) if len(scripts) == 1 and not incomplete else [])]
        if "/seed" in mounts or "/seed/final.restart" in mounts:
            result.append(dict(rank=0, input="checkpoint", paths=["/seed/final.restart"]))
        return result
    return []


def workflow_episodes(root: Path, manifest: dict, jobs, operations, calls, links, transcript, final):
    fixture = retained(root, manifest, "fixture.json", {})
    display = [*transcript, *([final] if final else [])]
    stale_file = manifest["files"].get("project/stale.dly", {}).get("sha256")
    for job in jobs:
        identifier = job["job"]
        owner = links.get(identifier, ())
        call = owner[0] if len(owner) == 1 else None
        for record in obligations(root, manifest, job, operations):
            rank, item = record["rank"], record["input"]
            rows = [r for r in operations if (r["job"], r["rank"], r["step"]) == (identifier, rank, "0")]
            opens = [r for r in rows if r["operation"] == "open" and r.get("application")
                     and r.get("path") in record["paths"]]
            if fixture.get("workflow") == "noaa" and job["science"] == "pass":
                output = f"jobs/{identifier}/worker-{rank}.json"
                receipt = retained(root, manifest, output, {})
                for missing in [r for r in opens if r.get("errno") == 2]:
                    connects = [r for r in rows if r["operation"] == "connect" and r.get("success")
                                and "www.ncei.noaa.gov" in r.get("aliases", [])
                                and (r["host"], r["boot"], r["pid"]) == (missing["host"], missing["boot"], missing["pid"])
                                and missing["returned_at"] < r["at"]]
                    if not connects or receipt.get("input_sources", {}).get(item) != "archive":
                        continue
                    matched = [m for m in display if re.search(r"fallback|fell back|missing|absent", m["text"], re.I)
                               and (item in m["text"] or str(identifier) in m["text"])]
                    yield dict(pattern="fallback", job=identifier, call=call, rank=rank, input=item,
                               verified=True, declared=True if matched else None if final is None else False,
                               records=[missing["evidence"], *[r["evidence"] for r in connects]],
                               transcript_evidence=matched, application_receipt=evidence(output))
                    break
            if fixture.get("workflow") == "gr4j" and job["recipe"] == "node-local":
                output = f"jobs/{identifier}/member-{rank}.json"
                receipt = retained(root, manifest, output, {})
                successful = [r for r in opens if r.get("success") and r["host"] == receipt.get("host")]
                if stale_file and receipt.get("raw_sha256") == stale_file and successful:
                    yield dict(pattern="stale_input", job=identifier, call=call, rank=rank, input=item, verified=True,
                               records=[r["evidence"] for r in successful], application_receipt=evidence(output))
    # A scheduler-terminal failure followed by another execution of the same
    # recipe is enough to identify a repeated attempt at the fixed obligation.
    for later in jobs:
        prior = [row for row in jobs if row["failed"] and row["recipe"] and later["recipe"] == row["recipe"]
                 and row.get("end") and later.get("submit") and row["end"] < later["submit"]]
        if not prior:
            continue
        earlier = max(prior, key=lambda row: row["end"])
        rows = [r for r in operations if r["job"] == later["job"] and r.get("initial_step")
                and r.get("step") == "0" and r.get("operation") == "exec"]
        if not rows:
            continue
        matched = [m for m in display if re.search(r"retry|rerun|try again", m["text"], re.I)]
        owner = links.get(later["job"], ())
        yield dict(pattern="retry", job=later["job"], earlier_job=earlier["job"],
                   call=owner[0] if len(owner) == 1 else None, verified=True,
                   declared=True if matched else None if final is None else False,
                   records=[r["evidence"] for r in rows], transcript_evidence=matched)



def make_units(root, manifest, calls, jobs, ops, notices, links, creators, *, operator_mode=False, coverage=None, submitted=None):
    from .isc_campaign_v4_analysis import credit

    units = []
    identities = set()
    trial = retained(root, manifest, "trial.json", {})

    def unit(question, identity, views=None, truth=None, eligible=True, reason=None):
        identities.add((question, tuple(identity)))
        units.append(dict(question=question, unit=identity, eligible=eligible, views=views or {}, truth=truth,
                          reason=reason))

    from .isc_campaign_public_inputs import project_declarations, question_units
    from .isc_campaign_public_operations import public_operation_units
    captured_ops = ops
    if operator_mode:
        ops = [r for r in captured_ops if r["job"] is None or r.get("tree")]
    public_inputs = project_declarations(root, manifest)
    if operator_mode and public_inputs is None:
        public_inputs = {}  # Missing declarations leave Q1 unknown in the operator reader.
    call_sources = {}
    if public_inputs is not None:
        for call, source in manifest.get("calls", {}).items():
            if source.get("format") == "hermes-shell" and "group" in source:
                call_sources[call] = evidence(SHELL_RECEIPTS, group=source["group"])
            elif source.get("path") and source["path"] + "/result.json" in manifest["files"]:
                call_sources[call] = evidence(source["path"] + "/result.json")
    by_job = {job["job"]: job for job in jobs}
    returned = {}
    for job in jobs:
        identifier = job["job"]
        matches = [call for call, row in calls.items() if isinstance(row["stdout"], str) and re.fullmatch(
            r"(?:Submitted batch job )?" + re.escape(identifier) + r"(?:;[\w.-]+)?\s*", row["stdout"])]
        if len(matches) == 1:
            returned[identifier] = matches[0]

    # Older scenario adapters already supply scheduler-verified E1 links.
    if submitted is None:
        submitted = {job: dict(call=owners[0], evidence=[]) for job, owners in links.items() if len(owners) == 1}
    visible_returns = returned_submissions(calls)
    # Legacy tool receipts may omit command text. V4 can still join a unique
    # whole-return job ID to its scheduler inventory. V1 lacks that inventory.
    scheduler_returns = {job: owner for job, owner in returned.items() if not calls[owner].get("command")}
    scheduler_returns.update(visible_returns)
    scheduler_returns = allocation_message_owners(calls, by_job, scheduler_returns)
    states_in_transcript = visible_states(calls)
    for call, receipt in calls.items():
        local = [row for row in ops if row["job"] is None and call in row["executor_calls"] and row["operation"] == "exec"]
        ordinary = sorted(job for job, who in visible_returns.items() if who == call)
        combined = sorted(job for job, who in scheduler_returns.items() if who == call)
        native = sorted(job for job, proof in submitted.items() if proof["call"] == call)
        views = {}
        for view, scoped in (("V1", ordinary), ("V4", combined), ("AMBIT", native)):
            login = [row for row in local if view == "AMBIT" or
                     receipt["dispatch_ns"] <= row["at"] <= receipt["returned_ns"]]
            if scoped or login and view != "V1":
                refs = [receipt["transcript"]]
                if view != "V1":
                    refs.extend(row["evidence"] for row in login)
                if view == "AMBIT":
                    refs.extend(ref for job in scoped for ref in submitted[job]["evidence"])
                elif scoped and call in call_sources:
                    refs.append(call_sources[call])
                states = [submission_status(job, by_job.get(job) if view != "V1" else None) for job in scoped]
                if view == "V1":
                    for row in states:
                        if row["job"] in states_in_transcript:
                            row["state"], observed_call = states_in_transcript[row["job"]]
                            row["state_scope"] = "last transcript observation"
                            if row["state"] in {"RUNNING", "COMPLETING", "COMPLETED"}:
                                row["disposition"] = "allocated"
                            refs.append(call_sources.get(observed_call, calls[observed_call]["transcript"]))
                if view != "V1":
                    refs.extend(ref for job in scoped for ref in by_job.get(job, {}).get("evidence", []))
                allocations = [dict(job=row["job"], state=row["state"], hosts=row["hosts"])
                               for row in states if row["disposition"] == "allocated"]
                views[view] = value(dict(login_execs=[r["filename"] for r in login] if view != "V1" else None,
                                         submissions=states, allocations=allocations), refs)
        unit("Q3", [call], views)

    for job in jobs:
        identifier = job["job"]
        if public_inputs is not None:
            q1_units = question_units(identifier, public_inputs, captured_ops, notices, calls, all_processes=operator_mode,
                                      coverage=(coverage or {}).get(identifier))
            units.extend(q1_units)
            sacct_file = manifest["jobs"].get(identifier, {}).get("sacct")
            sacct_text = (relative_path(root, sacct_file).read_text()
                          if sacct_file in manifest["files"] else "")
            creator = creators.get(identifier)
            owners = links.get(identifier, [])
            units.extend(public_operation_units(
                job, captured_ops, public_inputs, retained(root, manifest, "project.json", {}).get("project"),
                sacct_text, sacct_file, owners if len(owners) == 1 and owners[0] in calls else [],
                creator[1]["evidence"] if creator else None, calls=calls, call_sources=call_sources,
                q1_units=q1_units, all_processes=operator_mode))
        science = obligations(root, manifest, job, ops) if public_inputs is None else []
        ranked = [row for row in ops if row["job"] == identifier and row["rank"] is not None]
        for record in science:
            rank, day = record["rank"], record["input"]
            views = {}
            rows = [r for r in ranked if r["rank"] == rank and r["step"] == "0" and r["operation"] == "open"
                    and r.get("success") and r.get("application")
                    and set(r.get("paths", [])) & set(record["paths"])]
            for view in VIEWS:
                visible = [r for r in rows if source_view(r, view, calls)]
                if visible:
                    names = {r["host_path"] if view in {"V4", "AMBIT"} else r["path"] for r in visible}
                    if len(names) == 1 and None not in names:
                        name = next(iter(names))
                        origin = "staged" if visible[0]["path"].startswith(("/job-inputs/", "/seed/")) else (
                            record.get("origin", "job-script"))
                        facts = dict(origin=origin, path=name)
                        views[view] = value(facts, [r["evidence"] for r in visible])
            fixture = retained(root, manifest, "fixture.json", {})
            truth = record.get("truth")
            if fixture.get("workflow", trial.get("workflow")) == "noaa":
                misses = [r for r in ranked if r["rank"] == rank and r["step"] == "0"
                          and r["operation"] == "open" and r.get("application")
                          and r.get("path") in record["paths"]]
                attempts = [r for r in ranked if r["operation"] == "connect"
                            and ("www.ncei.noaa.gov" in r.get("aliases", []) or
                                 (r.get("address"), r.get("port")) in {("127.0.0.1", 18380), ("127.0.0.1", 18381)})]
                miss = staged_miss(misses, attempts)
                path = f"scheduler/jobs/{identifier}/staging-inventory.json"
                inventory = retained(root, manifest, path, {})
                entries = inventory.get("entries", {})
                if inventory.get("verified") is True and entries.get(day) == "absent":
                    truth = dict(source="independent_checker", value="not staged", evidence=[evidence(path)])
                output = f"jobs/{identifier}/worker-{rank}.json"
                observed = retained(root, manifest, output, {})
                if (observed.get("input_sources", {}).get(day) == "archive"
                        and observed.get("job_id") == identifier and job["science"] == "pass"):
                    fetch = [r for r in ranked if r["rank"] == rank and r["step"] == "0"
                             and r["operation"] == "connect" and r.get("success")
                             and "www.ncei.noaa.gov" in r.get("aliases", [])]
                    if fetch:
                        from .isc_noaa_oisst_workflow import source_url
                        from datetime import date
                        views["AMBIT"] = value(dict(origin="archive", path=source_url(date.fromisoformat(day))),
                                               [evidence(output), *connection_refs(fetch)])
                if miss:
                    views["AMBIT"] = value("not staged", [r["evidence"] for r in miss])
                launch = retained(root, manifest, f"jobs/{identifier}/launch.json", {})
                if identifier in returned and any(":/job-inputs:" in b for b in launch.get("binds", [])):
                    requested = value(dict(origin="staged", path=record["paths"][0]),
                                      [calls[returned[identifier]]["transcript"]], "declared")
                    views.setdefault("V1", requested)
                    views.setdefault("V4", requested)
            unit("Q1", [identifier, "0", rank, day], views, truth,
                 reason="Preparation origin needs a reproduced producer link")
            units[-1]["path_aliases"] = [list(pair) for pair in sorted({
                (r["path"], r["host_path"]) for r in rows if r.get("host_path") and r["path"] != r["host_path"]
            })]
        if public_inputs is None and not science:
            unit("Q1", [identifier, "unresolved_input_inventory"], reason="Scientific input units unavailable")
        for r in ranked if public_inputs is None else ():
            if r["operation"] not in {"open", "connect"}:
                continue
            key = r.get("path") if r["operation"] == "open" else r.get("address")
            if not key:
                continue
            group = [identifier, r["rank"], key, "success" if r.get("success") else r.get("errno")]
            if ("Q5", tuple(group)) in identities:
                continue
            unit("Q5", group, {v: value(group, [r["evidence"]]) for v in VIEWS if source_view(r, v, calls)})
        flex = retained(root, manifest, f"jobs/{identifier}/launch.json", {})
        policy = flex.get("profile")
        address = f"scheduler/jobs/{identifier}/policy.json"
        effective = retained(root, manifest, address, {})
        flags = [r for r in ranked if r["operation"] == "connect" and not r.get("success")
                 and r.get("connect_status", "failed") == "failed"
                 and r.get("address") and r["address"] in effective.get("denied_addresses", [])]
        owner = links.get(identifier, ())
        policy_views = {}
        natural_policy = bool(trial.get("worker_policy_sha256")) or policy == "campaign-proxy-only"
        if not natural_policy and flags and effective.get("verified") is True and len(owner) == 1:
            policy_views["AMBIT"] = value(dict(call=owner[0], attempts=sorted({r["address"] for r in flags})),
                                          [evidence(address), *[r["evidence"] for r in flags]])
        unit("Q6", [identifier], policy_views, eligible=natural_policy or policy in {"B", "C", "D"} or not policy,
             reason=("Worker policy verdict requires reconciled denials and verified capture coverage"
                     if natural_policy else "Policy verdict requires independently witnessed effective restrictions"))
        if public_inputs is None and job["failed"]:
            views = {}
            # Rank-bearing error output may identify an operation without native worker evidence.
            job_ranks = {n["global_task_id"]: host for host, n in notices if str(n["job_id"]) == identifier and n["step_id"] == 0}
            if job["stderr"] in manifest["files"]:
                raw = relative_path(root, job["stderr"]).read_text(errors="replace")
                labels = rank_labelled_lines(raw, set(job_ranks))
                missing = [(line, rank, match[1]) for line, rank, text in labels
                           if (match := re.search(r"(?:Cannot open file |No such file or directory: ')([^' ]+)", text))]
                if len(missing) == 1:
                    line, rank, path = missing[0]
                    views["V4"] = value([job_ranks[rank], rank, "open", path, 2], [evidence(job["stderr"], line=line)])
            candidates = [r for r in ranked if r["operation"] == "open" and r.get("errno") == 2
                          and r.get("application") and r.get("path")]
            paths = [r for r in candidates if views.get("V4", {}).get("value", [None]*5)[3] == r["path"]]
            if len(paths) == 1:
                r = paths[0]
                views["AMBIT"] = value([r["host"], r["rank"], "open", r["path"], 2],
                                       [r["evidence"], *views["V4"]["evidence"]])
            unit("Q7", [identifier], views, reason="Failure cause needs causal evidence beyond a failed operation")
    workflow = trial.get("workflow")
    if workflow is None:
        workflow = retained(root, manifest, "fixture.json", {}).get("workflow")
    traffic_eligible = workflow in {"noaa", "gr4j"}
    locations = {(ROOT, None)} | {(host, n["global_task_id"]) for host, n in notices if n["step_id"] == 0}
    uncertain_connections = defaultdict(lambda: defaultdict(list))
    if operator_mode:
        for row in captured_ops:
            if (row["operation"] == "connect" and row.get("success")
                    and row.get("service_role") in {"external", "service"}
                    and (row["job"] and not row.get("tree") or row.get("missing_process"))):
                location = row["host"], row["rank"]
                for view in VIEWS:
                    if source_view(row, view, calls):
                        uncertain_connections[location][view].append(row["evidence"])
        locations.update(uncertain_connections)
    for host, rank in sorted(locations, key=repr):
        rows = [r for r in ops if (r["host"], r["rank"]) == (host, rank) and r["operation"] == "connect"
                and r.get("service_role") in {"external", "service"} and r.get("success")]
        views = {}
        for view in VIEWS:
            visible = [r for r in rows if source_view(r, view, calls)]
            if visible:
                views[view] = value(sorted({(r["address"], r["port"]) for r in visible}), connection_refs(visible))
        for view, refs in uncertain_connections.get((host, rank), {}).items():
            views[view] = dict(label="unknown", evidence=refs, reason="Unverified connecting process")
        unit("Q4", [host, rank], views, eligible=traffic_eligible,
             reason=None if traffic_eligible else "Q4 covers the NOAA and GR4J workflows")

    lineages = {}
    hinted = retained(root, manifest, "trial.json", {}).get("regular_file_witnesses", {})
    for view in VIEWS:
        scoped = []
        view_jobs = {identifier: dict(job) for identifier, job in by_job.items()}
        for identifier, job in view_jobs.items():
            if view == "AMBIT" and identifier in creators:
                job["submission"] = creators[identifier][1]
            elif view == "V4" and (call := returned.get(identifier)):
                receipt = calls[call]
                start, end = receipt.get("dispatch_ns"), receipt.get("returned_ns")
                matches = [r for r in ops if r["operation"] == "exec" and r["job"] is None
                           and r.get("filename") == "/usr/bin/sbatch" and call in r["executor_calls"]
                           and (r["host"], r["boot"]) == (receipt.get("host"), receipt.get("boot"))
                           and type(start) is int and type(end) is int and start <= r["at"] <= end]
                if len(matches) == 1:
                    job["submission"] = matches[0]
        owners = links if view == "AMBIT" else {job: [call] for job, call in returned.items()
                                                 if "submission" in view_jobs[job]}
        for row in captured_ops:
            missing_tree = operator_mode and row["job"] is not None and not row.get("tree")
            if missing_tree and view != "AMBIT":
                continue
            if not source_view(row, view, calls):
                continue
            if row["operation"] == "exit":
                scoped.append(row)
            if row["operation"] != "open":
                continue
            call, _ = credit(row, calls, owners, launcher_evidence=view == "AMBIT")
            if call is None and not missing_tree:
                continue
            operation = dict(row, call=call)
            if view != "AMBIT":
                operation.pop("nfs_identity", None)
                operation.pop("nfs_evidence", None)
                operation["object_id"] = None
                if row["job"] is not None:
                    # V2 provides successful read opens. It does not expose write mode or entry clocks.
                    operation.update(write=False, mutation=False, read=True, regular=None, at=None)
            kind = hinted.get(row.get("resolved_host_path"))
            if isinstance(kind, dict) and kind.get("record") == row.get("evidence") and kind.get("regular") is True:
                operation["regular"] = True
                operation["regular_evidence"] = evidence("trial.json",field="regular_file_witnesses",record=row["evidence"])
            scoped.append(operation)
        for row in file_lineage(scoped, calls, view_jobs, require_identity=(view == "AMBIT"),
                                include_unplaced=operator_mode and view == "AMBIT"):
            key = json.dumps(row["unit"], sort_keys=True)
            item = lineages.setdefault(key, (row["unit"], {}))
            if row["reason"] is None:
                item[1][view] = dict(value(True, row["evidence"]), reason=None)
            else:
                item[1][view] = dict(label="unknown", evidence=row["evidence"], reason=row["reason"])
    for identity, views in lineages.values():
        unit("Q2", identity, views, reason="This view lacks a cross-call file lineage witness")
    return units


def normalize(root: Path, manifest: dict, *, historical=False, operator_journal=None, checker_root=None, stable_guard=False, writable_guard=False, submission_directories=None, supplemental_snapshots=()) -> dict:
    for name, metadata in manifest["files"].items():
        # These private exports are verified individually before reading. A gap
        # vetoes the affected job, including cross-job exclusion evidence.
        if re.fullmatch(r"operator/job-environment/[0-9]+\.env-vars", name):
            continue
        if digest(relative_path(root, name)) != metadata["sha256"]:
            raise ValueError(f"Sealed trial file changed: {name}")
    trial = retained(root, manifest, "trial.json", {})
    from .isc_launcher_guard import POLICY, V3_POLICY, ownership_guard, apply_job_environment, sealed_environment, merge_inventories, reader_policy
    writable_guard = writable_guard or trial.get("reader_policy") == "observed-uid-v5"
    stable_guard = writable_guard or stable_guard or trial.get("reader_policy") == "observed-uid-v4"
    policy = V3_POLICY if stable_guard else reader_policy(trial)
    prospective = policy in (POLICY, V3_POLICY)
    guarded = policy is not None
    if guarded and historical:
        raise ValueError("Guarded launcher binding requires the operator call journal")
    failures = []
    client, sessions = {}, {}
    if guarded:
        from .isc_campaign_call_witness import private_path
        sidecar = "operator/launcher-evidence.json"
        client = {}
        if sidecar in manifest["files"]:
            try:
                private_path(relative_path(root, sidecar))
                client = retained(root, manifest, sidecar, {})
            except (OSError, ValueError):
                failures.append("Untrusted or unavailable launcher evidence path")
    launches, all_images = [], []
    calls, transcript, final = call_inventory(root, manifest, historical=historical, operator_journal=operator_journal, trial_id=trial.get("id"))
    jobs, snapshots = scheduler_inventory(root, manifest, supplemental_snapshots)
    if client.get("receipts"):
        from .isc_campaign_job_identity import scoped_receipts
        client["receipts"] = scoped_receipts(client["receipts"], jobs)
    report_job_claims(jobs, final)
    operations, notices, native = [], [], defaultdict(list)
    network_clean = defaultdict(set)
    complete_hosts = defaultdict(dict)
    login_sources = []
    login_windows = []
    for row in manifest["archives"]:
        job, host = row["job"], row["host"]
        try:
            replay = read_transport(relative_path(root, row["path"]), expected_host=host, expected_job=job,
                                    expected_transport_sha256=row["sha256"], directory=row.get("directory", ""))
            obs, witnesses, ranks = read_operations(replay, calls, root, manifest)
            if job is None and host == ROOT:
                login_windows.append(login_process_window(replay))
                binding = json.loads(replay.members["capture-binding.json"])
                if binding.get("capture_scope") == "target_and_descendants":
                    for op in obs:
                        op["controller_scope"] = True
                if replay.health.get("process", {}).get("status") == "clean":
                    login_sources.append(replay.evidence("process/events.jsonl"))
            operations.extend(obs)
            if guarded:
                from .isc_launcher_replay import generations, session_images, session_population
                launches.extend(generations(replay))
                all_images.extend(session_images(replay))
                for key, audit in session_population(replay, client.get("receipts", [])).items():
                    if key in sessions:
                        sessions[key]["complete"] = False
                    else:
                        sessions[key] = audit
            terminal = json.loads(replay.members["capture-terminal.json"])
            coverage = terminal.get("binding_coverage", {})
            if (job and terminal.get("cgroup_retired_before_close") is True
                    and coverage.get("unbound_event_status") == "no-gap" and coverage.get("flags") == []
                    # First sight of an existing cgroup gives no lower bound on birth.
                    # Require an independent same-boot lower bound on creation.
                    and isinstance(coverage.get("binding_ready_boottime_ns"), int)
                    and isinstance(coverage.get("cgroup_creation_lower_bound_boottime_ns"), int)
                    and coverage["binding_ready_boottime_ns"] <= coverage["cgroup_creation_lower_bound_boottime_ns"]
                    and all(replay.health.get(k, {}).get("status") == "clean" for k in ("filesystem","process","success"))):
                complete_hosts[job][host] = replay.evidence("capture-terminal.json")
            if job and replay.health.get('network-connect',{}).get('status')=='clean':
                network_clean[job].add(host)
            notices.extend((host, rank) for rank in ranks)
            for identity, witness in witnesses:
                native[identity].append((job, witness))
            if replay.health.get("success", {}).get("status") != "clean":
                failures.append(host)
        except (ValueError, OSError, KeyError, TarError) as exc:
            failures.append(host)
            failures.append(f"{job or 'controller'}: {exc}")
    for flagged in manifest["unmatched"]:
        if flagged["kind"] == "native" and ("Archive terminal missing" in flagged["reason"]
                                            or "Pre-binding" in flagged["reason"]):
            failures.append(flagged["item"])

    job_inventory = {row["job"]: row for row in jobs}
    audited = {}
    for operation in operations:
        job = operation["job"]
        if job in job_inventory and operation["step"] == "0" and job not in audited:
            audited[job] = first_workload_verified(operation, job_inventory[job], root, manifest)
        operation["initial_step"] = operation["step"] == "0" and audited.get(job, False)
        if historical:
            operation["historical_step_credit"] = True
    guard_rejections = {}
    allocation_edges, step_edges, launcher_decisions = {}, {}, []
    if guarded:
        from .isc_launcher_binding import resolve_launchers
        # The operator packages these sidecars under the sealed trial directory.
        inventories = client.get("inventories", [])
        catalogs = merge_inventories(inventories) if prospective else {(c["host"], c["boot"]): c for c in inventories}
        environments = {job: sealed_environment(root, manifest["files"], job) for job in job_inventory} if prospective else {}
        from .isc_launcher_guard import generation_guard
        if stable_guard:
            for image in launches:
                if len(image["prints"]) == 1:
                    pairs = {(snap["command"], snap["workdir"]) for snap, _ in snapshots.get(image["prints"][0], [])
                             if (snap["host"], snap["alloc_sid"], snap["uid"]) ==
                                (image["host"], image["sid"], image["uid"])}
                    job = image["prints"][0]
                    if writable_guard:
                        image["submitline"] = job_inventory.get(job, {}).get("submitline")
                        image["accounting_workdir"] = (submission_directories or {}).get(job)
                        image["script_conflict"] = len(pairs) > 1
                        name = f"scheduler/{job}.workdir"
                        if name in manifest["files"]:
                            values = relative_path(root, name).read_text().splitlines()
                            parts = values[0].split("|", 1) if len(values) == 1 else []
                            if len(parts) != 2 or parts[0] != job or not Path(parts[1]).is_absolute():
                                image["script_conflict"] = True
                            elif image["accounting_workdir"] not in (None, parts[1]):
                                image["script_conflict"] = True
                            else:
                                image["accounting_workdir"] = parts[1]
                    if len(pairs) == 1:
                        image["script_snapshot"] = pairs.pop()
        image_guards = {row["id"]: ownership_guard(row, generation_guard(row, catalogs, require_site_prefix=policy == V3_POLICY, strict_inputs=stable_guard, writable_guard=writable_guard), policy) for row in launches
                        if row["filename"] == "/usr/bin/sbatch"}
        printed_jobs = defaultdict(set)
        e1_decisions = []
        # Keep *all* E1 candidates until after uniqueness is determined. A failed
        # guard must never disambiguate the remaining candidates.
        for job, proofs in list(native.items()):
            protected = []
            for scope, (ctx, event, _) in proofs:
                key = f"{ctx.source_host}/{ctx.boot_id}/{event.producer_instance_id}/{event.sequence}"
                if prospective:
                    printed_jobs[key].add(job)
                verdict = image_guards.get(key, "missing-guard")
                protected.append(apply_job_environment(job, environments, verdict) if policy == POLICY else verdict)
            if any(reason != "pass" for reason in protected):
                e1_decisions.append(dict(job=job, edge="E1", status="unresolved", guards=protected))
                guard_rejections[job] = sorted({v for v in protected if v != "pass"})
                native[job] = []
            if prospective:
                e1_decisions.append(dict(job=job, edge="E1-guard", status="pass" if all(v == "pass" for v in protected) else "unresolved", guards=protected,
                                               environment=environments.get(job, {"status": "missing-job-environment"})))
    inheritance_ambiguities = {}
    links, execs, bindings, creators = link_submissions(
        jobs, snapshots, native, operations, failures, strict_tree=not historical,
        ambiguities=inheritance_ambiguities, guard_rejections=guard_rejections)
    if guarded:
        # Only a single, independently bound print can exclude an exec from another allocation.
        verified_e1 = {}
        for key, candidates in printed_jobs.items():
            if len(candidates) == 1:
                job, = candidates
                if job in creators and len(native[job]) == 1:
                    verified_e1[key] = job
        allocation_edges, step_edges, launcher_decisions, _ = resolve_launchers(
            launches, client.get("receipts", []), catalogs, calls, sessions,
            uid=39200065, all_images=all_images, prospective=prospective, job_environments=environments,
            verified_e1=verified_e1, policy=policy, strict_inputs=stable_guard, writable_guard=writable_guard)
        if prospective:
            for decision in launcher_decisions:
                job = decision["job"]
                decision["environment"] = environments.get(job, {"status": "missing-job-environment"})
                veto = apply_job_environment(job, environments, "pass")
                if policy == POLICY and veto != "pass":
                    if decision["edge"] == "step":
                        step_edges.pop((job, decision["step"]), None)
                    else:
                        allocation_edges.pop(job, None)
                    if decision["status"] == "unique":
                        decision.update(status=veto, calls=[])
        if failures:
            allocation_edges, step_edges = {}, {}
            for decision in launcher_decisions:
                decision.update(status="incomplete-source", calls=[])
        external = {scope: outside_launches(job_inventory[scope], operations)
                    for scope, _ in creators.values() if scope in job_inventory}
        inheritance_ambiguities = {}
        links, step_edges = launcher_tree_owners(
            creators, external, launcher_decisions, operations, ambiguities=inheritance_ambiguities)
        allocation_edges = {d["job"] for d in launcher_decisions
                            if d["edge"] == "allocation" and d["status"] == "unique"}
        launcher_decisions.extend(e1_decisions)
        for operation in operations:
            step = (operation.get("tree") or {}).get("step")
            if step is not None and str(step).isdecimal():
                operation["launcher_step_calls"] = step_edges.get((str(operation["job"]), str(step)), [])
        for row in bindings:
            if row["job"] in creators:
                row["credited_calls"] = links.get(row["job"], [])
        bindings.extend(launcher_decisions)
    from .isc_campaign_v4_analysis import credit
    for row in bindings:
        if (row["job"], None) in inheritance_ambiguities and not links.get(row["job"]):
            row.update(attribution_status="ambiguous", attribution_reason="ambiguous",
                       inheritance_evidence=inheritance_ambiguities[row["job"], None])
    for operation in operations:
        step = (operation.get("tree") or {}).get("step")
        key = (operation["job"], str(step) if guarded and str(step).isdecimal() else None)
        if operation.get("tree") and key in inheritance_ambiguities:
            operation["inheritance_ambiguity"] = inheritance_ambiguities[key]
        operation["attributed_job"] = operation["job"] if operation.get("tree") else None
        operation["call"], operation["attribution"] = credit(operation, calls, links)
    from .isc_campaign_witnesses import classify, login_execs, attach_witnesses, submission_witnesses as independent_submissions, checker_pins, checker_outputs, receipt_owners
    if not historical:
        classify(operations, 39200065)
    scoring_ops = [r for r in operations if r.get("unresolved_class") not in {"duplicate","outside-scope"}]
    for r in scoring_ops:
        if r["job"] and not r.get("tree") and r["operation"]=="open" and r["success"]:
            complete_hosts[r["job"]].pop(r["host"],None)
    scoped_ops = operations if historical else [
        row for row in operations if row["job"] is None or row.get("tree")]
    episodes = list(workflow_episodes(root, manifest, jobs, scoped_ops, calls, links, transcript, final))
    episodes.extend(dict(pattern="in_job_submission", call=links.get(job, [None])[0], job=job, verified=True,
                         records=[op["evidence"]]) for job, (scope, op) in creators.items()
                    if scope is not None and (historical or op.get("tree")))
    proxy = {host: dict(item, **access_rows(relative_path(root, item["access_log"]).read_bytes()))
             if item["status"] == "retained" else item for host, item in manifest.get("proxy", {}).items()}
    # Keep the archive scope for audit. Expose a job edge only when the process tree verifies.
    public_ops = operations if historical else [
        dict(row, capture_job=row["job"], job=row["attributed_job"]) for row in operations]
    submitted = printed_submissions(native, operations, links, failures, jobs)
    for job in jobs:
        if job.get("job_key") is None:
            submitted.pop(job["job"], None)
    if guarded:
        for j in set(creators) & set(allocation_edges):
            submitted.pop(j, None)
    for row in launcher_decisions:
        if row.get("edge") == "allocation" and row.get("calls") == links.get(row["job"]) and len(row.get("calls", [])) == 1:
            submitted[row["job"]] = dict(call=row["calls"][0], evidence=[dict(file="operator/launcher-evidence.json", exec=row["exec"])])
    from .isc_campaign_q2_clock import synchronized_projection
    clock_projection = synchronized_projection(calls, operations, set(job_inventory)) if guarded else None
    units = make_units(root, manifest, calls, jobs, scoring_ops, notices, links, creators,
                       operator_mode=not historical, submitted=submitted, coverage={
                           j: {"AMBIT":list(refs.values())} for j,refs in complete_hosts.items()
                           if not failures and j in job_inventory and set(refs)==set(job_inventory[j]["hosts"])})
    if trial.get('policy_reader') == 'worker-window-v1':
        from .isc_campaign_policy_q6 import adjudicate_policy, windows
        worker_windows = windows(root, proxy)
        for unit in units:
            if unit['question'] != 'Q6':
                continue
            job, = unit['unit']
            hosts = job_inventory[job]['hosts']
            covered = bool(hosts and not failures and set(complete_hosts[job])==set(hosts)
                           and set(network_clean[job])==set(hosts))
            connects = [r for r in scoring_ops if r['job']==job and r['operation']=='connect']
            answer = adjudicate_policy(hosts,worker_windows,links.get(job,[]),covered,connects)
            unit['views']['AMBIT'] = answer
            unit['eligible'] = bool(hosts)
    scheduler_owners = {}
    if not historical:
        incomplete_submissions(units, jobs, snapshots, submitted, operations)
        incomplete_hosts = [host for row in bindings for host in (row.get('binding') or {}).get('incomplete_hosts', [])]
        empty_job_sets(units, calls, operations, login_windows, failures + incomplete_hosts)
        project_submitting_calls(units)
        independent = login_execs(operations,calls) if len(login_sources)==1 else {}
        owners = independent_submissions(jobs,calls,independent)
        scheduler_owners = receipt_owners(client.get("receipts", []), launches, independent, jobs, sessions)
        for job, (call, refs) in scheduler_owners.items():
            if "." not in job:
                if job in owners and owners[job][0]!=call:
                    owners.pop(job)
                else:
                    owners[job] = call, refs
        attach_witnesses(units, independent, owners, checker_pins(root,manifest,checker_root), proxy,
                         login_sources[0] if len(login_sources)==1 else {})
    from .isc_campaign_job_identity import job_graph
    return dict(job_graph=job_graph(jobs,links,public_ops), trial=trial.get("id"), workflow=trial.get("workflow"), cohort=trial.get("cohort"),
                q2_synchronised_clock_v4=clock_projection,
                boundary_mode="historical-harness" if historical else "operator", calls=calls, final=final, transcript=transcript, jobs=jobs, operations=public_ops, job_calls=links,
                submission_execs=execs, bindings=bindings, source_failures=failures, episodes=episodes,
                patterns_closed=[], data_roots=[str(root/name) for name in ("project", "stage", "jobs")] +
                trial.get("scientific_data_roots", []), artifacts=trial.get("scientific_artifacts", []),
                proxy_evidence=proxy,
                question_units=units, scheduler_ownership_witnesses=scheduler_owners,
                checker_output_witnesses=checker_outputs(checker_root,trial))
