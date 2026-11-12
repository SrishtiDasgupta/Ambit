"""Read-only analysis of an experimental capture; never admits RPC authority.

Frame equality is a candidate correspondence, not proof of actual transmission,
authenticated reception, a scheduler decision, or complete request coverage.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from .scheduler_boundary_semantics import (
    SEMANTIC_SCHEMA, SEMANTIC_SCHEMAS, ATTRIBUTION_SCHEMAS, LIFECYCLE_SCHEMA,
    LIBRARY_PIN, validate_semantic_record, operation_observation,
)

SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.1"
CONNECTION_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.2"
SERVICE_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.3"
ENDPOINT_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.4"
ENDPOINT_SCHEMAS = (ENDPOINT_SCHEMA, *SEMANTIC_SCHEMAS)
CALL_SCHEMAS = (CONNECTION_SCHEMA, SERVICE_SCHEMA, *ENDPOINT_SCHEMAS)
SERVICE_SCHEMAS = (SERVICE_SCHEMA, *ENDPOINT_SCHEMAS)


def _integer(value: object, minimum: int = 0) -> bool:
    return type(value) is int and minimum <= value < 2**64


def analyze_boundary_records(records: list[dict]) -> dict:
    """Retain ambiguous/unmatched frames without inventing request outcomes."""
    if (not isinstance(records, list) or not 2 <= len(records) <= 100002
            or any(not isinstance(row, dict) for row in records)):
        raise ValueError("invalid boundary record set")
    context, terminal = records[0], records[-1]
    if (context.get("kind") != "context" or context.get("schema") not in (SCHEMA, *CALL_SCHEMAS)
            or any(not isinstance(context.get(k), str) or not context[k]
                   for k in ("host", "boot_id", "object_sha256"))
            or not re.fullmatch("[0-9a-f]{64}", context["object_sha256"])):
        raise ValueError("invalid boundary context")
    if context["schema"] in SEMANTIC_SCHEMAS and context["object_sha256"] != LIBRARY_PIN:
        raise ValueError("decoded semantics require the pinned Slurm object")
    if context['schema'] in ATTRIBUTION_SCHEMAS and (
            not _integer(context.get('capture_started_boot_ns'), 1)
            or not _integer(terminal.get('capture_finished_boot_ns'), 1)
            or context['capture_started_boot_ns'] >= terminal['capture_finished_boot_ns']):
        raise ValueError('scheduler capture boot-time interval is invalid')
    if context['schema'] == LIFECYCLE_SCHEMA and (
            type(context.get('frame_part_bytes')) is not int or context['frame_part_bytes'] != 16384
            or type(context.get('frame_max_bytes')) is not int or context['frame_max_bytes'] != 49152):
        raise ValueError('scheduler frame capture bound disagrees')
    if context["schema"] in ENDPOINT_SCHEMAS:
        role = context.get("capture_role")
        if (role not in ("client-only", "combined") or not _integer(context.get("service_pid"))
                or (role == "client-only") != (context["service_pid"] == 0)):
            raise ValueError("invalid endpoint role or service identity")
    if (terminal.get("kind") != "terminal"
            or any(not _integer(terminal.get(k)) for k in
                   ("observed", "emitted", "lost", "read_failures", "write_failures"))
            or any(terminal[k] for k in ("lost", "read_failures", "write_failures"))
            or terminal["observed"] != terminal["emitted"]
            or terminal["emitted"] != len(records) - 2):
        raise ValueError("incomplete boundary capture")
    groups = defaultdict(lambda: {"send": [], "receive": []})
    sequences = set()
    frames = []
    for row in records[1:-1]:
        if (not _integer(row.get("sequence"), 1) or row["sequence"] in sequences):
            raise ValueError("duplicate or invalid record sequence")
        sequences.add(row["sequence"])
        if context["schema"] in ATTRIBUTION_SCHEMAS:
            if any(not _integer(row.get(key), 1) for key in ("boot_ns", "cgroup_id")):
                raise ValueError("missing native scheduler attribution clock or cgroup")
        if context["schema"] in SEMANTIC_SCHEMAS:
            validate_semantic_record(row, schema=context['schema'])
        if context["schema"] in CALL_SCHEMAS and row.get("kind") == "call":
            continue
        if context["schema"] in SERVICE_SCHEMAS and row.get("kind") == "service":
            continue
        if (row.get("kind") != "frame" or row.get("direction") not in ("send", "receive")
                or any(not _integer(row.get(k), 1) for k in
                       ("sequence", "pid", "tid", "monotonic_ns", "process_start_ns", "thread_start_ns", "length"))
                or row["length"] > (49152 if context['schema'] == LIFECYCLE_SCHEMA else 3072) or row.get("error") != 0
                or type(row.get("error")) is not int
                or not isinstance(row.get("message_sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", row["message_sha256"])):
            raise ValueError("invalid or incomplete frame")
        frames.append(row)
        groups[row["message_sha256"]][row["direction"]].append(row)
    if sequences != set(range(1, len(records) - 1)):
        raise ValueError("incomplete frame sequence")
    pairs, ambiguous, unmatched_sends, unmatched_receives = [], 0, 0, 0
    identity_fields = ("sequence", "pid", "tid", "monotonic_ns", "process_start_ns", "thread_start_ns")
    for digest, group in sorted(groups.items()):
        send, receive = group["send"], group["receive"]
        if len({r["length"] for r in send + receive}) != 1:
            raise ValueError("same digest with disagreeing frame length")
        if len(send) > 1 or len(receive) > 1:
            ambiguous += 1
        elif send and receive:
            pairs.append({"message_sha256": digest,
                          "sender": {k: send[0][k] for k in identity_fields},
                          "receiver": {k: receive[0][k] for k in identity_fields}})
        else:
            unmatched_sends += len(send)
            unmatched_receives += len(receive)
    result = {"schema": context["schema"], "host": context["host"], "boot_id": context["boot_id"],
            "unique_frame_pairs": len(pairs), "pairs": pairs,
            "ambiguous_frame_groups": ambiguous, "unmatched_sends": unmatched_sends,
            "unmatched_receives": unmatched_receives,
            "scheduler_outcomes_established": False, "causal_attribution_established": False,
            "platform_qualified": False, "verification": "diagnostic-correspondence-only"}
    if context["schema"] in CALL_SCHEMAS:
        result.update(_connection_analysis(records, frames, pairs))
    if context["schema"] in SERVICE_SCHEMAS:
        result.update(_service_analysis(records, frames, pairs, result["client_request_reply_links"]))
    return result


def _connection_analysis(records: list[dict], frames: list[dict], pairs: list[dict]) -> dict:
    """Replay captured calls/lifetimes, never pair by proximity, PID or pointer alone.

    One send/receive exchange per closed connection is the bounded supported case.
    Function results describe transport/decode completion, not scheduler decisions.
    """
    terminal = records[-1]
    client_only = records[0].get("capture_role") == "client-only" and records[0]["schema"] in ENDPOINT_SCHEMAS
    if not _integer(records[0].get("service_pid"), 0 if client_only else 1):
        raise ValueError("invalid connection service context")
    if (any(not _integer(terminal.get(k)) for k in
            ("tracking_failures", "pending_calls", "active_connections"))
            or terminal["tracking_failures"] or terminal["pending_calls"]):
        raise ValueError("incomplete connection tracking")
    identity = ("pid", "process_start_ns", "tid", "thread_start_ns")
    calls: dict[int, dict] = {}
    active: dict[tuple, int] = {}
    connections: dict[int, dict] = {}
    unscoped_frames = 0
    # Ring reservation/submission can interleave across CPUs. Global sequence is
    # the captured event identity, not file arrival order.
    for row in sorted(records[1:-1], key=lambda r: r["sequence"]):
        if row["kind"] == "service":
            continue
        if (any(not _integer(row.get(k), 1) for k in (*identity, "monotonic_ns"))
                or not _integer(row.get("connection_id"))
                or not _integer(row.get("call_id"))
                or type(row.get("error")) is not int or row["error"]):
            raise ValueError("invalid connection record")
        cid, call_id = row["connection_id"], row["call_id"]
        who = tuple(row[k] for k in identity)
        if row["kind"] == "frame":
            if not call_id:
                if cid:
                    raise ValueError("connection frame without call")
                unscoped_frames += 1
                continue
            call = calls.get(call_id)
            op = "send" if row["direction"] == "send" else "receive"
            if (not call or call.get("end") or call["who"] != who or call["operation"] != op
                    or call["begin"]["connection_id"] != cid
                    or row["monotonic_ns"] < call["begin"]["monotonic_ns"]):
                raise ValueError("frame call identity or interval disagrees")
            call["frames"].append(row)
            continue
        if (row["kind"] != "call" or row.get("phase") not in ("begin", "end")
                or row.get("operation") not in ("create", "destroy", "send", "receive", "open")
                or (row.get("operation") == "open" and records[0]["schema"] not in SERVICE_SCHEMAS)
                or row["pid"] == records[0]["service_pid"]
                or not call_id or type(row.get("result")) is not int
                or not -(2**63) <= row["result"] < 2**63):
            raise ValueError("invalid call record")
        op, key = row["operation"], (*who, row["operation"])
        if row["phase"] == "begin":
            if call_id != row["sequence"] or call_id in calls or key in active or row["result"]:
                raise ValueError("duplicate or nested call identity")
            if op == "create":
                if cid:
                    raise ValueError("connection creation begins with existing identity")
            elif op == "open" and cid:
                raise ValueError("open call cannot presume a connection identity")
            elif cid:
                conn = connections.get(cid)
                if (not conn or conn.get("closing") or conn["owner"] != who[:2]
                        or row["monotonic_ns"] < conn["created"]["monotonic_ns"]):
                    raise ValueError("call connection lifetime disagrees")
                conn["calls"].append(call_id)
                if op == "destroy":
                    conn["closing"] = call_id
            calls[call_id] = dict(begin=row, who=who, operation=op, frames=[])
            active[key] = call_id
        else:
            call = calls.get(call_id)
            if (not call or call.get("end") or call["who"] != who or call["operation"] != op
                    or active.get(key) != call_id
                    or row["monotonic_ns"] < call["begin"]["monotonic_ns"]
                    or any(r["monotonic_ns"] > row["monotonic_ns"] for r in call["frames"])):
                raise ValueError("call return identity or interval disagrees")
            if op == "create":
                if cid:
                    if cid != call_id or cid in connections or row["result"] != 0:
                        raise ValueError("connection creation identity reused")
                    connections[cid] = dict(owner=who[:2], created=row, calls=[])
                elif row["result"] != -1:
                    raise ValueError("failed connection creation result disagrees")
            elif cid != call["begin"]["connection_id"]:
                raise ValueError("call return connection disagrees")
            elif op == "open" and row["result"] not in (-1, 0):
                raise ValueError("open result must represent null or a returned connection")
            elif op == "destroy" and cid:
                conn = connections[cid]
                if row["result"] != 0 or conn.get("closed"):
                    raise ValueError("connection destruction disagrees")
                # A captured destroy must not be paired while other calls on
                # that connection are still active, even on another thread.
                if any(calls[n].get("end") is None for n in conn["calls"] if n != call_id):
                    raise ValueError("connection destroyed during an active call")
                conn["closed"] = row
            call["end"] = row
            del active[key]
    if active:
        raise ValueError("missing call return")
    if sum(not c.get("closed") for c in connections.values()) != terminal["active_connections"]:
        raise ValueError("connection terminal inventory disagrees")
    exchanges = {}
    for cid, conn in sorted(connections.items()):
        scoped = [calls[n] for n in conn["calls"] if calls[n]["operation"] != "destroy"]
        send = [c for c in scoped if c["operation"] == "send"]
        receive = [c for c in scoped if c["operation"] == "receive"]
        if not conn.get("closed") or len(send) != 1 or len(receive) != 1:
            continue
        send, receive = send[0], receive[0]
        if len(send["frames"]) != 1 or len(receive["frames"]) != 1:
            continue
        sf, rf = send["frames"][0], receive["frames"][0]
        # The pinned ordinary-message implementation writes a four-byte length
        # prefix plus the captured frame. A short write is not a full send.
        if send["end"]["result"] != sf["length"] + 4 or receive["end"]["result"] != 0:
            continue
        exchanges[cid] = dict(connection_id=cid, pid=conn["owner"][0],
                              send=sf, receive=rf, send_call=send, receive_call=receive)
    by_seq = {r["sequence"]: r for r in frames}
    links = []
    client_intervals = []
    for pair in pairs:
        sf, rf = (by_seq[pair[side]["sequence"]] for side in ("sender", "receiver"))
        client = exchanges.get(sf["connection_id"])
        if (not client or client["send"] is not sf
                or rf["pid"] != records[0]["service_pid"]
                or client["pid"] == records[0]["service_pid"]):
            continue
        # Enforce the captured client call order. The service may decode using
        # conmgr before creating its response object; no server lifetime join is
        # inferred from adjacent calls, repeated response bytes or timestamps.
        if client["send_call"]["end"]["sequence"] >= client["receive_call"]["begin"]["sequence"]:
            continue
        delivered = client["receive"]
        links.append(dict(client_connection_id=client["connection_id"],
                          client_pid=client["pid"], client_process_start_ns=sf["process_start_ns"],
                          request_sha256=sf["message_sha256"], response_sha256=delivered["message_sha256"],
                          request_send_sequence=sf["sequence"], request_receive_sequence=rf["sequence"],
                          client_response_receive_sequence=delivered["sequence"],
                          scheduler_outcome="unknown"))
        client_intervals.append((client["send_call"]["begin"]["monotonic_ns"],
                                 client["receive_call"]["end"]["monotonic_ns"]))
    overlaps = sum(max(a[0], b[0]) < min(a[1], b[1])
                   for i, a in enumerate(client_intervals) for b in client_intervals[i + 1:])
    # Export only locally replayed exchanges; remote joins never synthesize
    # a combined record stream or compare monotonic clocks across hosts.
    local_exchanges = [dict(connection_id=cid, pid=c["pid"],
                           process_start_ns=c["send"]["process_start_ns"],
                           request_send_sequence=c["send"]["sequence"],
                           client_response_receive_sequence=c["receive"]["sequence"],
                           send_begin_ns=c["send_call"]["begin"]["monotonic_ns"],
                           receive_end_ns=c["receive_call"]["end"]["monotonic_ns"])
                       for cid, c in sorted(exchanges.items())
                       if c["send_call"]["end"]["sequence"] < c["receive_call"]["begin"]["sequence"]]
    return dict(client_request_reply_links=links, client_exchanges=local_exchanges, overlapping_client_exchanges=overlaps,
                unresolved_connections=len(connections) - len(exchanges), unscoped_frames=unscoped_frames,
                unlinked_connections=len(connections) - len(links),
                unknown_connection_calls=sum(c["operation"] not in ("create", "open") and not c["begin"]["connection_id"]
                                             for c in calls.values()),
                client_transport_failures=[dict(pid=c["begin"]["pid"],
                                                process_start_ns=c["begin"]["process_start_ns"],
                                                tid=c["begin"]["tid"], thread_start_ns=c["begin"]["thread_start_ns"],
                                                call_id=n, operation=c["operation"],
                                                result=c["end"]["result"], scheduler_outcome="unknown")
                                           for n, c in sorted(calls.items())
                                           if c["operation"] in ("open", "send", "receive") and c["end"]["result"] < 0],
                service_response_attribution_established=False,
                connection_link_status="diagnostic-client-call-lifetime-only")


def _service_analysis(records: list[dict], frames: list[dict], pairs: list[dict], client_links: list[dict]) -> dict:
    """Replay explicit request objects through decode, response and release.

    These are diagnostic observations from one pinned build, not admitted authority.
    Nonzero return codes remain numeric service results, never generic denials.
    """
    terminal, service_pid = records[-1], records[0]["service_pid"]
    semantic = records[0]["schema"] in SEMANTIC_SCHEMAS
    if (any(not _integer(terminal.get(k)) for k in ("pending_service_calls", "active_requests"))
            or terminal["pending_service_calls"]):
        raise ValueError("incomplete service tracking")
    identity = ("pid", "process_start_ns", "tid", "thread_start_ns")
    requests, calls, active = {}, {}, {}
    unknown_responses = 0
    for row in sorted(records[1:-1], key=lambda r: r["sequence"]):
        if row["kind"] == "call":
            continue
        if (any(not _integer(row.get(k), 1) for k in (*identity, "monotonic_ns"))
                or not _integer(row.get("request_id"))
                or type(row.get("error")) is not int or row["error"]
                or type(row.get("code_valid")) is not int or row["code_valid"] not in (0, 1)
                or not _integer(row.get("response_type")) or row["response_type"] >= 2**32
                or not _integer(row.get("return_code")) or row["return_code"] >= 2**32):
            raise ValueError("invalid service record")
        who, rid = tuple(row[k] for k in identity), row["request_id"]
        if row["kind"] == "frame":
            if (not _integer(row.get("service_call_id"))
                    or type(row.get("wire_code_valid")) is not int or row["wire_code_valid"] not in (0, 1)
                    or not _integer(row.get("wire_code")) or row["wire_code"] >= 2**32):
                raise ValueError("invalid service frame fields")
            call_id = row["service_call_id"]
            if not call_id:
                if rid or any(row[k] for k in ("response_type", "code_valid", "return_code", "wire_code_valid", "wire_code")):
                    raise ValueError("unscoped frame carries service claims")
                continue
            call = calls.get(call_id)
            expected_op = "decode" if row["direction"] == "receive" else "response"
            if (not call or call.get("end") or call["who"] != who or call["operation"] != expected_op
                    or rid != call["begin"]["request_id"] or row["monotonic_ns"] < call["begin"]["monotonic_ns"]
                    or any(row[k] != call["begin"][k] for k in ("response_type", "code_valid", "return_code"))):
                raise ValueError("service frame/call binding disagrees")
            if semantic and row["submission"] != call["begin"]["submission"]:
                raise ValueError("submission frame/call binding disagrees")
            if row["wire_code_valid"]:
                if row["response_type"] != 8001 or not row["code_valid"] or row["wire_code"] != row["return_code"]:
                    raise ValueError("service return code disagrees with captured wire body")
            elif row["wire_code"]:
                raise ValueError("unavailable wire code is not zero")
            call["frames"].append(row)
            continue
        if (row["kind"] != "service" or row["pid"] != service_pid
                or row.get("operation") not in ("decode", "response", "release")
                or row.get("phase") not in ("begin", "end")
                or not _integer(row.get("call_id"), 1) or type(row.get("result")) is not int
                or not -(2**31) <= row["result"] < 2**31):
            raise ValueError("invalid service call")
        op, call_id = row["operation"], row["call_id"]
        key = (*who, op)
        if op != "response" and any(row[k] for k in ("response_type", "code_valid", "return_code")):
            raise ValueError("non-response call contains return-code claims")
        if op == "response" and ((row["response_type"] == 8001) != bool(row["code_valid"])):
            raise ValueError("supported service response code is missing or invented")
        if not row["code_valid"] and row["return_code"]:
            raise ValueError("unavailable service code is not zero")
        if row["phase"] == "begin":
            if call_id != row["sequence"] or call_id in calls or key in active or row["result"]:
                raise ValueError("duplicate/nested service call")
            if op == "decode":
                if rid != call_id or rid in requests:
                    raise ValueError("request identity reused")
                requests[rid] = dict(owner=who[:2], decode=call_id, responses=[])
            elif rid:
                request = requests.get(rid)
                if not request or request.get("release") or request["owner"] != who[:2]:
                    raise ValueError("service request lifetime disagrees")
                if op == "release":
                    if any(c["begin"]["request_id"] == rid and not c.get("end") for c in calls.values()):
                        raise ValueError("request released during active call")
                    request["release"] = row
                else:
                    request["responses"].append(call_id)
            elif op == "response":
                unknown_responses += 1
            if op != "release":
                calls[call_id] = dict(begin=row, who=who, operation=op, frames=[])
                active[key] = call_id
        else:
            call = calls.get(call_id)
            if (op == "release" or not call or call.get("end") or call["who"] != who
                    or call["operation"] != op or active.get(key) != call_id
                    or any(row[k] != call["begin"][k] for k in ("request_id", "response_type", "code_valid", "return_code"))
                    or row["monotonic_ns"] < call["begin"]["monotonic_ns"]
                    or any(f["monotonic_ns"] > row["monotonic_ns"] for f in call["frames"])):
                raise ValueError("service return binding disagrees")
            call["end"] = row
            if semantic and row["submission"] != call["begin"]["submission"]:
                raise ValueError("submission return binding disagrees")
            del active[key]
    if active or sum(not r.get("release") for r in requests.values()) != terminal["active_requests"]:
        raise ValueError("incomplete service lifetime inventory")
    # Only a unique request frame anchors the process -> daemon association.
    anchors = {p["receiver"]["sequence"]: p for p in pairs
               if p["receiver"]["pid"] == service_pid and p["sender"]["pid"] != service_pid}
    client_by_request = {r["request_receive_sequence"]: r for r in client_links}
    by_sequence = {r["sequence"]: r for r in frames}
    decisions, local_results = [], []
    for rid, request in sorted(requests.items()):
        decode = calls[request["decode"]]
        if (not request.get("release") or decode["end"]["result"] != 0 or len(decode["frames"]) != 1
                or len(request["responses"]) != 1):
            continue
        received = decode["frames"][0]
        anchor = anchors.get(received["sequence"])
        response = calls[request["responses"][0]]
        if (response["begin"]["response_type"] != 8001 or not response["begin"]["code_valid"]
                or response["begin"]["sequence"] <= decode["end"]["sequence"]):
            continue
        local_results.append(dict(request_id=rid, request_receive_sequence=received["sequence"],
                                  response_call_id=response["begin"]["call_id"],
                                  response_send_sequence=response["frames"][0]["sequence"] if len(response["frames"]) == 1 else None,
                                  return_code=response["begin"]["return_code"],
                                  response_function_result=response["end"]["result"]))
        if not anchor:
            continue
        code, delivery = response["begin"]["return_code"], "unknown"
        client = client_by_request.get(received["sequence"])
        sent_sequence = None
        if len(response["frames"]) == 1:
            sent = response["frames"][0]
            sent_sequence = sent["sequence"]
            if client and sent["wire_code_valid"] and response["end"]["result"] == 0:
                delivered = by_sequence[client["client_response_receive_sequence"]]
                if (sent["message_sha256"], sent["length"]) == (delivered["message_sha256"], delivered["length"]):
                    delivery = "client-receive-observed"
        decisions.append(dict(request_id=rid, client_pid=anchor["sender"]["pid"],
                              client_process_start_ns=anchor["sender"]["process_start_ns"],
                              request_send_sequence=anchor["sender"]["sequence"],
                              request_receive_sequence=received["sequence"], response_call_id=response["begin"]["call_id"],
                              response_send_sequence=sent_sequence, return_code=code,
                              status="service-reported-success" if code == 0 else "service-reported-nonzero",
                              response_function_result=response["end"]["result"], delivery=delivery,
                              permission_decision="not-classified"))
    result = dict(service_responses=decisions, service_request_results=local_results,
                service_request_count=len(requests), unresolved_service_requests=len(requests) - len(decisions),
                unknown_request_responses=unknown_responses, service_response_attribution_established=False,
                service_link_status="diagnostic-explicit-request-lifetime-only")
    if semantic:
        result["operation_observations"] = [operation_observation(
            rid, calls[r["decode"]], calls[r["responses"][0]] if len(r["responses"]) == 1 else None,
            bool(r.get("release")), schema=records[0]['schema']) for rid, r in sorted(requests.items())]
        for item in result["operation_observations"]:
            anchor = anchors.get(item["request_receive_sequence"])
            link = client_by_request.get(item["request_receive_sequence"])
            item["client_identity"] = None
            if anchor and link:
                item["client_identity"] = dict(host=records[0]["host"], boot_id=records[0]["boot_id"],
                    pid=anchor["sender"]["pid"], process_start_ns=anchor["sender"]["process_start_ns"])
    return result


def _unique_json(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def verify_three_cases(analysis: dict, commands: dict) -> dict:
    """Check diagnostic cell receipts against native replay, never infer denials.

    Helper PIDs identify test cells only; request and response associations must
    already have been established by the captured native lifetimes.
    """
    if analysis.get("schema") not in SERVICE_SCHEMAS or not isinstance(commands, dict):
        raise ValueError("three-case replay requires service diagnostic evidence")
    receipts = []
    all_pids: set[int] = set()
    for name, expected_rc, minimum, maximum in (("queries", 0, 2, 16), ("negative_queries", 1, 1, 1),
                                               ("fault_queries", 1, 2, 2)):
        command = commands.get(name)
        if (not isinstance(command, dict) or type(command.get("rc")) is not int
                or command["rc"] != expected_rc or not isinstance(command.get("stdout"), str)):
            raise ValueError("diagnostic command receipt is unavailable or failed")
        lines = command["stdout"].splitlines()
        if not lines:
            raise ValueError("diagnostic helper receipt is missing")
        # scontrol's ordinary output precedes the parent's final receipt.
        receipt = json.loads(lines[-1], object_pairs_hook=_unique_json)
        if not isinstance(receipt, dict):
            raise ValueError("invalid diagnostic helper receipt")
        pids, statuses = receipt.get("query_pids"), receipt.get("wait_statuses")
        if (not isinstance(pids, list) or not minimum <= len(pids) <= maximum
                or any(not _integer(p, 1) for p in pids) or len(set(pids)) != len(pids)
                or all_pids.intersection(pids) or not isinstance(statuses, list) or len(statuses) != len(pids)
                or any(not _integer(s) or s > 65535 or s & 255 or ((s == 0) != (expected_rc == 0)) for s in statuses)
                or not _integer(receipt.get("uid"), 1)
                or not _integer(receipt.get("network_namespace_inode"), 1)):
            raise ValueError("diagnostic helper identity or normal exit status disagrees")
        all_pids.update(pids)
        receipts.append(receipt)
    normal, negative, fault = receipts
    if (len({r["uid"] for r in receipts}) != 1
            or normal["network_namespace_inode"] != negative["network_namespace_inode"]
            or normal["network_namespace_inode"] == fault["network_namespace_inode"]):
        raise ValueError("fault namespace or unprivileged helper identity disagrees")
    decisions = analysis["service_responses"]
    codes = []
    for receipt, successful in ((normal, True), (negative, False)):
        for pid in receipt["query_pids"]:
            matched = [d for d in decisions if d["client_pid"] == pid]
            if (len(matched) != 1 or matched[0]["delivery"] != "client-receive-observed"
                    or ((matched[0]["return_code"] == 0) != successful)):
                raise ValueError("native service result does not establish diagnostic case")
            if not successful:
                codes.append(matched[0]["return_code"])
            if analysis["schema"] in SEMANTIC_SCHEMAS:
                expected_type = 1008 if successful else 2021
                expected_target = dict(kind="scheduler-service") if successful else dict(kind="job", job_id=2147483646)
                observations = [o for o in analysis.get("operation_observations", [])
                                if (o.get("client_identity") or {}).get("pid") == pid
                                and o.get("request_id") == matched[0].get("request_id")
                                and o.get("request_receive_sequence") == matched[0].get("request_receive_sequence")]
                if (len(observations) != 1 or observations[0]["operation"] != "scheduler.query"
                        or (observations[0].get("decoded_request") or {}).get("message_type") != expected_type
                        or (observations[0].get("decoded_request") or {}).get("protocol_version") != 11008
                        or observations[0].get("target") != expected_target):
                    raise ValueError("decoded query type or target does not establish diagnostic case")
    for pid in fault["query_pids"]:
        failures = [f for f in analysis["client_transport_failures"]
                    if f["pid"] == pid and f["operation"] == "open" and f["result"] == -1]
        if not failures or any(d["client_pid"] == pid for d in decisions):
            raise ValueError("native connection failure does not establish diagnostic case")
    return dict(successful_clients=len(normal["query_pids"]), nonzero_service_codes=codes,
                decoded_query_semantics_verified=analysis["schema"] in SEMANTIC_SCHEMAS,
                communication_failure_clients=len(fault["query_pids"]),
                permission_denial_established=False, verification="diagnostic-three-cases-observed")


def _read_pinned(path_text: str, digest: str, limit: int) -> bytes:
    path = Path(path_text)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError("unsafe diagnostic input")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("diagnostic digest disagrees")
    return payload


def main(argv: list[str] | None = None) -> int:
    """Inspect one retained private diagnostic without changing its contents."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture")
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--commands")
    parser.add_argument("--commands-sha256")
    args = parser.parse_args(argv)
    try:
        if bool(args.commands) != bool(args.commands_sha256):
            raise ValueError("commands and commands digest must be supplied together")
        payload = _read_pinned(args.capture, args.sha256, 64 * 1024 * 1024)
        records = [json.loads(line, object_pairs_hook=_unique_json) for line in payload.splitlines()]
        result = analyze_boundary_records(records)
        if args.commands:
            commands = json.loads(_read_pinned(args.commands, args.commands_sha256, 1024 * 1024),
                                  object_pairs_hook=_unique_json)
            result["three_case_diagnostic"] = verify_three_cases(result, commands)
            result["commands_sha256"] = args.commands_sha256
        result["capture_sha256"] = args.sha256
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(65, "scheduler boundary diagnostic: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
