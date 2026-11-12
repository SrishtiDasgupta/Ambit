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

SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.1"
CONNECTION_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.2"


def _integer(value: object, minimum: int = 0) -> bool:
    return type(value) is int and minimum <= value < 2**64


def analyze_boundary_records(records: list[dict]) -> dict:
    """Retain ambiguous/unmatched frames without inventing request outcomes."""
    if (not isinstance(records, list) or not 2 <= len(records) <= 100002
            or any(not isinstance(row, dict) for row in records)):
        raise ValueError("invalid boundary record set")
    context, terminal = records[0], records[-1]
    if (context.get("kind") != "context" or context.get("schema") not in (SCHEMA, CONNECTION_SCHEMA)
            or any(not isinstance(context.get(k), str) or not context[k]
                   for k in ("host", "boot_id", "object_sha256"))
            or not re.fullmatch("[0-9a-f]{64}", context["object_sha256"])):
        raise ValueError("invalid boundary context")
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
        if context["schema"] == CONNECTION_SCHEMA and row.get("kind") == "call":
            continue
        if (row.get("kind") != "frame" or row.get("direction") not in ("send", "receive")
                or any(not _integer(row.get(k), 1) for k in
                       ("sequence", "pid", "tid", "monotonic_ns", "process_start_ns", "thread_start_ns", "length"))
                or row["length"] > 3072 or row.get("error") != 0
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
    if context["schema"] == CONNECTION_SCHEMA:
        result.update(_connection_analysis(records, frames, pairs))
    return result


def _connection_analysis(records: list[dict], frames: list[dict], pairs: list[dict]) -> dict:
    """Replay captured calls/lifetimes, never pair by proximity, PID or pointer alone.

    One send/receive exchange per closed connection is the bounded supported case.
    Function results describe transport/decode completion, not scheduler decisions.
    """
    terminal = records[-1]
    if not _integer(records[0].get("service_pid"), 1):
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
                or row.get("operation") not in ("create", "destroy", "send", "receive")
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
    return dict(client_request_reply_links=links, overlapping_client_exchanges=overlaps,
                unresolved_connections=len(connections) - len(exchanges), unscoped_frames=unscoped_frames,
                unlinked_connections=len(connections) - len(links),
                unknown_connection_calls=sum(c["operation"] != "create" and not c["begin"]["connection_id"]
                                             for c in calls.values()),
                service_response_attribution_established=False,
                connection_link_status="diagnostic-client-call-lifetime-only")


def main(argv: list[str] | None = None) -> int:
    """Inspect one retained private diagnostic without changing its contents."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture")
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        path = Path(args.capture)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("unsafe diagnostic input")
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != args.sha256:
            raise ValueError("diagnostic digest disagrees")
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result
        records = [json.loads(line, object_pairs_hook=unique) for line in payload.splitlines()]
        print(json.dumps(analyze_boundary_records(records), sort_keys=True))
        return 0
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(65, "scheduler boundary diagnostic: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
