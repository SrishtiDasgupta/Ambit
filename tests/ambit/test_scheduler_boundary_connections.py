"""Lifetime/call evidence must disambiguate replies without ordering guesses."""
from __future__ import annotations

import copy
import hashlib
import json

import pytest

from src.ambit.scheduler_message_boundary_diagnostic import analyze_boundary_records, main


def connection_capture():
    records = [{"kind": "context", "schema": "ambit.scheduler-message-boundary-diagnostic/v0.2",
                "host": "mgmt", "boot_id": "boot-A", "object_sha256": "a" * 64,
                "service_pid": 10}]

    def add(pid, kind, **fields):
        seq = len(records)
        records.append(dict(kind=kind, sequence=seq, pid=pid, tid=pid,
                            process_start_ns=pid, thread_start_ns=pid,
                            monotonic_ns=1000 + seq, error=0, **fields))
        return seq

    def begin(pid, operation, connection_id=0):
        seq = len(records)
        add(pid, "call", phase="begin", operation=operation,
            call_id=seq, connection_id=connection_id, result=0)
        return seq

    def end(pid, operation, call_id, connection_id, result=0):
        add(pid, "call", phase="end", operation=operation,
            call_id=call_id, connection_id=connection_id, result=result)

    def frame(pid, direction, call_id, connection_id, digest):
        add(pid, "frame", direction=direction, call_id=call_id,
            connection_id=connection_id, message_sha256=digest * 64, length=20)

    # Actual server decoding can occur in conmgr before a reply connection is
    # created. Do not fabricate a common server connection lifetime in fixtures.
    conns = {}
    for name, pid in (("c1", 21), ("c2", 22)):
        cid = begin(pid, "create")
        end(pid, "create", cid, cid)
        conns[name] = cid
    for i in (1, 2):
        pid, cid = 20 + i, conns[f"c{i}"]
        call = begin(pid, "send", cid)
        frame(pid, "send", call, cid, "b" if i == 1 else "c")
        end(pid, "send", call, cid, 24)
    # Both client receive calls are active before either reply is observed.
    receives = {i: begin(20 + i, "receive", conns[f"c{i}"]) for i in (1, 2)}
    for i in (2, 1):
        frame(10, "receive", 0, 0, "b" if i == 1 else "c")
        frame(10, "send", 0, 0, "d")  # Identical replies, reverse order.
        frame(20 + i, "receive", receives[i], conns[f"c{i}"], "d")
        end(20 + i, "receive", receives[i], conns[f"c{i}"])
    for name, pid in (("c1", 21), ("c2", 22)):
        call = begin(pid, "destroy", conns[name])
        end(pid, "destroy", call, conns[name])
    records.append(dict(kind="terminal", observed=len(records) - 1, emitted=len(records) - 1,
                        lost=0, read_failures=0, write_failures=0,
                        tracking_failures=0, pending_calls=0, active_connections=0))
    return records


def test_identical_client_replies_link_without_inventing_server_response_attribution():
    result = analyze_boundary_records(connection_capture())
    assert result["ambiguous_frame_groups"] == 1  # Never rewrite the raw ambiguity.
    assert len(result["client_request_reply_links"]) == 2
    assert {r["client_pid"] for r in result["client_request_reply_links"]} == {21, 22}
    assert result["service_response_attribution_established"] is False
    assert result["overlapping_client_exchanges"] == 1
    assert result["scheduler_outcomes_established"] is False
    assert result["causal_attribution_established"] is False
    assert result["platform_qualified"] is False


@pytest.mark.parametrize("failure", ["negative-send", "short-send", "receive-error"])
def test_failed_or_short_transport_does_not_become_a_scheduler_rejection(failure):
    records = connection_capture()
    op = "receive" if failure == "receive-error" else "send"
    row = next(r for r in records if r.get("phase") == "end" and
               r["operation"] == op and r["pid"] == 21)
    row["result"] = 1 if failure == "short-send" else -1
    result = analyze_boundary_records(records)
    assert len(result["client_request_reply_links"]) == 1
    assert result["unresolved_connections"] >= 1
    assert result["scheduler_outcomes_established"] is False


@pytest.mark.parametrize("field", ["pid", "process_start_ns", "tid", "thread_start_ns", "connection_id"])
def test_frame_cannot_be_spliced_into_another_call_or_lifetime(field):
    records = connection_capture()
    row = next(r for r in records if r.get("kind") == "frame")
    row[field] += 100
    with pytest.raises(ValueError, match="call|connection"):
        analyze_boundary_records(records)


@pytest.mark.parametrize("mutation", ["duplicate-return", "missing-return", "frame-outside-call",
                                       "creation-reuse", "tracking-loss", "pending-call"])
def test_broken_tracking_never_produces_a_clean_link(mutation):
    records = connection_capture()
    calls = [r for r in records if r.get("kind") == "call"]
    if mutation == "duplicate-return":
        calls[2].update(phase="end", operation=calls[1]["operation"], call_id=calls[1]["call_id"])
    elif mutation == "missing-return":
        calls[-1]["call_id"] += 1000
    elif mutation == "frame-outside-call":
        next(r for r in records if r.get("kind") == "frame")["call_id"] = calls[-2]["call_id"]
    elif mutation == "creation-reuse":
        calls[3]["connection_id"] = calls[1]["connection_id"]
    elif mutation == "tracking-loss":
        records[-1]["tracking_failures"] = 1
    else:
        records[-1]["pending_calls"] = 1
    with pytest.raises(ValueError):
        analyze_boundary_records(records)


def test_connection_present_before_capture_stays_unresolved():
    records = connection_capture()
    cid = next(r["connection_id"] for r in records if r.get("kind") == "frame")
    for row in records:
        if row.get("connection_id") == cid and row.get("operation") != "create":
            row["connection_id"] = 0
    records[-1]["active_connections"] = 1
    result = analyze_boundary_records(records)
    assert len(result["client_request_reply_links"]) == 1


def test_timestamp_proximity_cannot_resolve_repeated_request_bytes():
    records = connection_capture()
    for row in records:
        if row.get("message_sha256") == "c" * 64:
            row["message_sha256"] = "b" * 64
    result = analyze_boundary_records(records)
    assert result["client_request_reply_links"] == []


def test_replay_is_deterministic_and_does_not_mutate_raw_records():
    records = connection_capture()
    before = copy.deepcopy(records)
    assert analyze_boundary_records(records) == analyze_boundary_records(records)
    assert records == before


def test_v02_cli_replays_pinned_lifetimes_without_modifying_capture(tmp_path, capsys):
    path = tmp_path / "capture.jsonl"
    raw = "".join(json.dumps(r) + "\n" for r in connection_capture()).encode()
    path.write_bytes(raw)
    assert main([str(path), "--sha256", hashlib.sha256(raw).hexdigest()]) == 0
    assert len(json.loads(capsys.readouterr().out)["client_request_reply_links"]) == 2
    assert path.read_bytes() == raw


def test_returned_records_can_arrive_out_of_order_without_changing_call_identity():
    records = connection_capture()
    expected = analyze_boundary_records(records)
    records[1:-1] = reversed(records[1:-1])
    assert analyze_boundary_records(records) == expected


def test_live_call_ids_cannot_be_reused_for_a_new_connection():
    records = connection_capture()
    first, second = [r for r in records if r.get("operation") == "create" and r["phase"] == "begin"]
    second["call_id"] = first["call_id"]
    with pytest.raises(ValueError, match="call"):
        analyze_boundary_records(records)


def test_unknown_schema_cannot_be_treated_as_earlier_capture():
    records = connection_capture()
    records[0]["schema"] = "ambit.scheduler-message-boundary-diagnostic/v99"
    with pytest.raises(ValueError, match="context"):
        analyze_boundary_records(records)


def test_call_interval_cannot_end_before_its_captured_frame():
    records = connection_capture()
    end = next(r for r in records if r.get("operation") == "send" and r["phase"] == "end")
    begin = next(r for r in records if r.get("call_id") == end["call_id"] and r.get("phase") == "begin")
    end["monotonic_ns"] = begin["monotonic_ns"]
    with pytest.raises(ValueError, match="interval"):
        analyze_boundary_records(records)


def test_multiple_exchanges_on_one_connection_are_not_assigned_by_order():
    records = connection_capture()
    extra = [copy.deepcopy(r) for r in records[1:-1] if r["pid"] == 21 and
             (r.get("operation") in ("send", "receive") or r["kind"] == "frame")]
    extra.sort(key=lambda r: r["sequence"])
    # Distinct call IDs, but intentionally the same captured connection.
    call_ids = {r["call_id"]: r["call_id"] + 1000 for r in extra}
    for row in extra:
        row["sequence"] += 1000
        row["call_id"] = call_ids[row["call_id"]]
        if row.get("message_sha256") == "b" * 64:
            row["message_sha256"] = "e" * 64
    at = next(i for i, r in enumerate(records) if r.get("operation") == "destroy")
    records[at:at] = extra
    mapping = {r["sequence"]: i for i, r in enumerate(records[1:-1], 1)}
    for i, row in enumerate(records[1:-1], 1):
        row["sequence"] = i
        row["monotonic_ns"] = 1000 + i
        row["call_id"] = mapping.get(row["call_id"], row["call_id"])
        row["connection_id"] = mapping.get(row["connection_id"], row["connection_id"])
    records[-1].update(observed=len(records) - 2, emitted=len(records) - 2)
    result = analyze_boundary_records(records)
    assert {r["client_pid"] for r in result["client_request_reply_links"]} == {22}
    assert result["unresolved_connections"] == 1


def test_missing_destruction_retains_open_inventory_without_claiming_complete_exchange():
    records = connection_capture()
    # Last two records before terminal destroy client 22's connection.
    del records[-3:-1]
    records[-1].update(observed=len(records) - 2, emitted=len(records) - 2, active_connections=1)
    result = analyze_boundary_records(records)
    assert {r["client_pid"] for r in result["client_request_reply_links"]} == {21}
    assert result["unresolved_connections"] == 1
