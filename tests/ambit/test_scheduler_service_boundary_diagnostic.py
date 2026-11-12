"""Service decisions need captured request lifetimes, not equal replies or timing."""
from __future__ import annotations

import copy
import hashlib
import json

import pytest

from src.ambit.scheduler_message_boundary_diagnostic import analyze_boundary_records, verify_three_cases, main


def service_capture(code=0, response_result=0, decode_result=0):
    rows = [dict(kind="context", schema="ambit.scheduler-message-boundary-diagnostic/v0.3",
                 host="mgmt", boot_id="boot-A", object_sha256="a" * 64, service_pid=10)]

    def add(pid, kind, **kw):
        seq = len(rows)
        row = dict(kind=kind, sequence=seq, monotonic_ns=1000 + seq, pid=pid, tid=pid,
                   process_start_ns=pid, thread_start_ns=pid, error=0)
        if kind == "frame":
            row.update(service_call_id=0, request_id=0, response_type=0, code_valid=0,
                       return_code=0, wire_code_valid=0, wire_code=0)
        row.update(kw)
        rows.append(row)
        return seq

    def call(pid, op, phase, cid, call_id=None, result=0):
        return add(pid, "call", operation=op, phase=phase, connection_id=cid,
                   call_id=call_id or len(rows), result=result)

    cid = call(21, "create", "begin", 0)
    call(21, "create", "end", cid, cid)
    send = call(21, "send", "begin", cid)
    add(21, "frame", direction="send", call_id=send, connection_id=cid,
        message_sha256="b" * 64, length=20)
    call(21, "send", "end", cid, send, 24)
    receive = call(21, "receive", "begin", cid)
    request = len(rows)
    add(10, "service", operation="decode", phase="begin", request_id=request,
        call_id=request, result=0, response_type=0, code_valid=0, return_code=0)
    add(10, "frame", direction="receive", call_id=0, connection_id=0,
        service_call_id=request, request_id=request, message_sha256="b" * 64, length=20)
    add(10, "service", operation="decode", phase="end", request_id=request,
        call_id=request, result=decode_result, response_type=0, code_valid=0, return_code=0)
    response = len(rows)
    # Another daemon worker responds to the same captured request object.
    add(10, "service", tid=12, thread_start_ns=12, operation="response", phase="begin",
        request_id=request, call_id=response, response_type=8001, code_valid=1, return_code=code, result=0)
    add(10, "frame", tid=12, thread_start_ns=12, direction="send", call_id=0, connection_id=0,
        service_call_id=response, request_id=request, response_type=8001, code_valid=1,
        return_code=code, wire_code_valid=1, wire_code=code, message_sha256="c" * 64, length=20)
    add(10, "service", tid=12, thread_start_ns=12, operation="response", phase="end",
        request_id=request, call_id=response, response_type=8001, code_valid=1,
        return_code=code, result=response_result)
    add(10, "service", tid=12, thread_start_ns=12, operation="release", phase="begin",
        request_id=request, call_id=len(rows), response_type=0, code_valid=0, return_code=0, result=0)
    add(21, "frame", direction="receive", call_id=receive, connection_id=cid,
        message_sha256="c" * 64, length=20)
    call(21, "receive", "end", cid, receive)
    destroy = call(21, "destroy", "begin", cid)
    call(21, "destroy", "end", cid, destroy)
    # An independently observed failed connection opening has no service reply.
    opening = call(22, "open", "begin", 0)
    call(22, "open", "end", 0, opening, -1)
    rows.append(dict(kind="terminal", observed=len(rows) - 1, emitted=len(rows) - 1,
                     lost=0, read_failures=0, write_failures=0, tracking_failures=0,
                     pending_calls=0, active_connections=0, pending_service_calls=0, active_requests=0))
    return rows


@pytest.mark.parametrize("code, label", [(0, "service-reported-success"), (2017, "service-reported-nonzero")])
def test_decision_crosses_worker_threads_and_stays_separate_from_transport(code, label):
    result = analyze_boundary_records(service_capture(code))
    decision, = result["service_responses"]
    assert decision["status"] == label
    assert decision["return_code"] == code
    assert decision["delivery"] == "client-receive-observed"
    assert decision["request_id"] > 0
    failure, = result["client_transport_failures"]
    assert failure["operation"] == "open"
    assert failure["scheduler_outcome"] == "unknown"
    assert result["platform_qualified"] is False
    assert result["causal_attribution_established"] is False


def test_failed_response_function_does_not_claim_delivery_or_erase_observed_code():
    result = analyze_boundary_records(service_capture(2017, response_result=5))
    decision, = result["service_responses"]
    assert decision["return_code"] == 2017
    assert decision["response_function_result"] == 5
    assert decision["delivery"] == "unknown"


def test_open_result_cannot_be_an_invented_connection_status():
    rows = service_capture()
    next(r for r in rows if r.get("operation") == "open" and r["phase"] == "end")["result"] = 2
    with pytest.raises(ValueError, match="open result"):
        analyze_boundary_records(rows)


def test_failed_decode_is_not_promoted_to_a_service_decision():
    result = analyze_boundary_records(service_capture(2017, decode_result=13))
    assert result["service_responses"] == []
    assert result["unresolved_service_requests"] == 1


@pytest.mark.parametrize("mutation", ["foreign-request", "foreign-worker-process", "missing-return",
                                       "reuse-after-release", "wire-code", "missing-code", "pending-service"])
def test_invalid_lifetime_or_changed_result_cannot_be_replayed(mutation):
    rows = service_capture()
    response = next(r for r in rows if r.get("operation") == "response" and r["phase"] == "begin")
    if mutation == "foreign-request":
        response["request_id"] += 100
    elif mutation == "foreign-worker-process":
        response["process_start_ns"] += 100
    elif mutation == "missing-return":
        next(r for r in rows if r.get("operation") == "response" and r["phase"] == "end")["call_id"] += 100
    elif mutation == "reuse-after-release":
        release = next(r for r in rows if r.get("operation") == "release")
        release["sequence"], response["sequence"] = response["sequence"], release["sequence"]
    elif mutation == "wire-code":
        next(r for r in rows if r.get("wire_code_valid"))["wire_code"] = 99
    elif mutation == "missing-code":
        response["code_valid"] = 0
    else:
        rows[-1]["pending_service_calls"] = 1
    with pytest.raises(ValueError):
        analyze_boundary_records(rows)


def test_unknown_response_type_stays_unresolved_instead_of_becoming_success():
    rows = service_capture()
    for r in rows:
        if r.get("response_type") == 8001:
            r.update(response_type=9999, code_valid=0, return_code=0)
            if r["kind"] == "frame":
                r.update(wire_code_valid=0, wire_code=0)
    result = analyze_boundary_records(rows)
    assert result["service_responses"] == []
    assert result["unresolved_service_requests"] == 1


def test_repeated_request_digest_is_not_resolved_by_same_uid_or_timing():
    rows = service_capture()
    # Reuse the unrelated client frame as another possible request sender.
    client_reply = next(r for r in rows if r["kind"] == "frame" and r["pid"] == 21 and r["direction"] == "receive")
    client_reply["message_sha256"] = "b" * 64
    result = analyze_boundary_records(rows)
    assert result["service_responses"] == []


def test_cli_replay_binds_source_and_never_rewrites_service_records(tmp_path, capsys):
    rows = service_capture()
    original = copy.deepcopy(rows)
    path = tmp_path / "capture.jsonl"
    raw = "".join(json.dumps(r) + "\n" for r in rows).encode()
    path.write_bytes(raw)
    assert main([str(path), "--sha256", hashlib.sha256(raw).hexdigest()]) == 0
    assert len(json.loads(capsys.readouterr().out)["service_responses"]) == 1
    assert path.read_bytes() == raw and rows == original


def three_cases():
    def receipt(pids, statuses, namespace, rc):
        return dict(rc=rc, stdout=json.dumps(dict(query_pids=pids, wait_statuses=statuses,
                                               uid=1000, network_namespace_inode=namespace)))
    commands = dict(queries=receipt([21, 23], [0, 0], 10, 0),
                    negative_queries=receipt([24], [256], 10, 1),
                    fault_queries=receipt([25, 26], [256, 256], 11, 1))
    result = dict(schema="ambit.scheduler-message-boundary-diagnostic/v0.3",
                  service_responses=[dict(client_pid=p, return_code=c, delivery="client-receive-observed")
                                     for p, c in [(21, 0), (23, 0), (24, 2017)]],
                  client_transport_failures=[dict(pid=p, operation="open", result=-1,
                                                  scheduler_outcome="unknown") for p in [25, 26]])
    return result, commands


def test_three_cases_require_native_results_and_isolated_fault_namespace():
    result, commands = three_cases()
    commands["queries"]["stdout"] = "Slurmctld(primary) is UP\n" + commands["queries"]["stdout"]
    checked = verify_three_cases(result, commands)
    assert checked["successful_clients"] == 2
    assert checked["nonzero_service_codes"] == [2017]
    assert checked["communication_failure_clients"] == 2
    assert checked["permission_denial_established"] is False


@pytest.mark.parametrize("mutation", ["missing-response", "unknown-delivery", "zero-error", "missing-fault",
                                       "fault-response", "shared-namespace", "signal", "duplicate-pid", "uid"])
def test_exit_codes_alone_cannot_pass_three_cases(mutation):
    result, commands = three_cases()
    if mutation == "missing-response":
        result["service_responses"].pop(0)
    elif mutation == "unknown-delivery":
        result["service_responses"][0]["delivery"] = "unknown"
    elif mutation == "zero-error":
        result["service_responses"][-1]["return_code"] = 0
    elif mutation == "missing-fault":
        result["client_transport_failures"].pop()
    elif mutation == "fault-response":
        result["service_responses"].append(dict(client_pid=25, return_code=1, delivery="unknown"))
    else:
        receipt = json.loads(commands["fault_queries"]["stdout"])
        if mutation == "shared-namespace":
            receipt["network_namespace_inode"] = 10
        elif mutation == "signal":
            receipt["wait_statuses"][0] = 14
        elif mutation == "duplicate-pid":
            receipt["query_pids"][0] = 21
        else:
            receipt["uid"] = 0
        commands["fault_queries"]["stdout"] = json.dumps(receipt)
    with pytest.raises(ValueError):
        verify_three_cases(result, commands)


def test_commands_need_their_own_digest_and_cannot_be_silently_ignored(tmp_path):
    path = tmp_path / "capture.jsonl"
    raw = "".join(json.dumps(r) + "\n" for r in service_capture()).encode()
    path.write_bytes(raw)
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--sha256", hashlib.sha256(raw).hexdigest(), "--commands", str(tmp_path / "commands.json")])
    assert exc.value.code == 65
