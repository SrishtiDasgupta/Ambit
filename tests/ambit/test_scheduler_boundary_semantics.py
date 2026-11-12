"""Decoded operation meaning must not come from helper commands or reply timing."""
from __future__ import annotations

import copy

import pytest

from src.ambit.scheduler_message_boundary_diagnostic import analyze_boundary_records, verify_three_cases
from src.ambit.scheduler_boundary_pair_diagnostic import analyze_boundary_pair
from tests.ambit.test_scheduler_service_boundary_diagnostic import service_capture, three_cases
from tests.ambit.test_scheduler_boundary_pair_diagnostic import split_capture


PIN = "764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54"
SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.5"


def upgrade(rows, message_type=2021, job_id=42):
    rows[0].update(schema=SCHEMA, object_sha256=PIN,
                   capture_role="client-only" if rows[0]["service_pid"] == 0 else "combined")
    for row in rows[1:-1]:
        if row["kind"] == "service":
            row.update(request=None, submission=None)
            if row["operation"] == "decode" and row["phase"] == "end" and row["result"] == 0:
                row["request"] = dict(message_type=message_type, protocol_version=11008,
                    target_kind=2 if message_type == 2021 else 1 if message_type in (1008, 4003) else 0,
                    job_id=job_id if message_type == 2021 else 0, step_id=0, het_component=0, sluid=0,
                    signal=0, flags=0, selector_hex="", sibling_hex="", selector_truncated=0,
                    sibling_truncated=0)
        elif row["kind"] == "frame":
            row.update(submission=None, wire_submission=None)
    return rows


def observation(rows):
    return analyze_boundary_records(rows)["operation_observations"][0]


def test_single_job_query_uses_decoded_target_and_keeps_nonzero_separate_from_denial():
    rows = upgrade(service_capture(2017))
    before = copy.deepcopy(rows)
    result = observation(rows)
    assert result["operation"] == "scheduler.query"
    assert result["target"] == {"kind": "job", "job_id": 42}
    assert result["outcome"] == "service-reported-nonzero"
    assert result["permission_decision"] == "unknown"
    assert result["workflow_attribution"] == "unresolved"
    assert rows == before


def test_cancellation_retains_selector_and_signal_without_claiming_job_stopped():
    rows = upgrade(service_capture(), 5032)
    request = next(r["request"] for r in rows if r.get("request"))
    request.update(target_kind=3, selector_hex=b"42_3".hex(), signal=9)
    result = observation(rows)
    assert result["operation"] == "scheduler.signal"
    assert result["target"]["selector_hex"] == b"42_3".hex()
    assert result["outcome"] == "request-accepted"
    assert result["job_terminal_state"] == "unknown"


def test_submit_result_retains_allocated_id_even_with_a_scheduling_warning():
    rows = upgrade(service_capture(), 4003)
    for row in rows:
        if row.get("response_type") == 8001:
            row.update(response_type=4004, code_valid=0, return_code=0,
                       submission=dict(job_id=88, step_id=4294967294, error_code=123))
            if row["kind"] == "frame":
                row.update(wire_code_valid=0, wire_code=0, wire_submission=dict(row["submission"]))
    result = observation(rows)
    assert result["operation"] == "scheduler.submit"
    assert result["outcome"] == "submission-accepted"
    assert result["submitted_job_id"] == 88
    assert result["submission_error_code"] == 123
    assert result["job_terminal_state"] == "unknown"


@pytest.mark.parametrize("change", ["unknown-type", "unknown-protocol", "unknown-response", "truncated-selector"])
def test_unsupported_semantics_remain_unknown(change):
    rows = upgrade(service_capture())
    request = next(r["request"] for r in rows if r.get("request"))
    if change == "unknown-type":
        request.update(message_type=5040, target_kind=0, job_id=0)
    elif change == "unknown-protocol":
        request.update(protocol_version=9999, target_kind=0, job_id=0)
    elif change == "truncated-selector":
        request.update(message_type=5032, target_kind=3, job_id=0,
                       selector_hex=(b"4" * 63).hex(), selector_truncated=1)
    else:
        for row in rows:
            if row.get("response_type") == 8001:
                row.update(response_type=2050, code_valid=0, return_code=0)
                if row["kind"] == "frame":
                    row.update(wire_code_valid=0, wire_code=0)
    result = observation(rows)
    assert result["outcome"] == "unknown"
    assert result["uncertainty_reasons"]


@pytest.mark.parametrize("change", ["missing", "invented-before-decode", "wrong-pin", "bool-id", "wrong-target", "hidden-target"])
def test_invalid_request_metadata_is_rejected(change):
    rows = upgrade(service_capture())
    end = next(r for r in rows if r.get("request"))
    if change == "missing":
        end["request"] = None
    elif change == "invented-before-decode":
        # Locate by semantic role, independent of fixture sequence layout.
        next(r for r in rows if r.get("operation") == "decode" and r["phase"] == "begin")["request"] = dict(end["request"])
    elif change == "wrong-pin":
        rows[0]["object_sha256"] = "f" * 64
    elif change == "bool-id":
        end["request"]["job_id"] = True
    elif change == "wrong-target":
        end["request"]["target_kind"] = 1
    else:
        end["request"]["selector_hex"] = b"another-job".hex()
    with pytest.raises(ValueError):
        analyze_boundary_records(rows)


def test_decoded_request_with_unknown_reply_is_not_dropped_from_pair_report():
    client, service = (upgrade(r) for r in split_capture())
    for r in service:
        if r.get("response_type") == 8001:
            r.update(response_type=2050, code_valid=0, return_code=0)
            if r["kind"] == "frame":
                r.update(wire_code_valid=0, wire_code=0)
    result = analyze_boundary_pair(client, service)
    item, = result["operation_observations"]
    assert item["operation"] == "scheduler.query" and item["outcome"] == "unknown"
    assert item["client_identity"]["host"] == "login"
    assert item["workflow_attribution"] == "unresolved"
    assert result["platform_qualified"] is False


def test_missing_reply_delivery_does_not_erase_service_result():
    client, service = (upgrade(r) for r in split_capture())
    next(r for r in client if r.get("direction") == "receive")["message_sha256"] = "f" * 64
    item, = analyze_boundary_pair(client, service)["operation_observations"]
    assert item["outcome"] == "service-reported-success"
    assert item["delivery"] == "unknown"


def test_submission_wire_disagreement_is_rejected():
    rows = upgrade(service_capture(), 4003)
    for row in rows:
        if row.get("response_type") == 8001:
            row.update(response_type=4004, code_valid=0, return_code=0,
                       submission=dict(job_id=88, step_id=0, error_code=0))
            if row["kind"] == "frame":
                row.update(wire_code_valid=0, wire_code=0,
                           wire_submission=dict(job_id=89, step_id=0, error_code=0))
    with pytest.raises(ValueError, match="submission"):
        analyze_boundary_records(rows)


def test_generic_success_code_is_insufficient_to_claim_a_submitted_job():
    item = observation(upgrade(service_capture(), 4003))
    assert item["outcome"] == "unknown"
    assert item["submitted_job_id"] is None
    assert "submission-job-identity-missing" in item["uncertainty_reasons"]


def test_failed_decode_retains_an_unknown_request_instead_of_dropping_it():
    item = observation(upgrade(service_capture(decode_result=13)))
    assert item["outcome"] == "unknown" and item["operation"] == "unknown"
    assert item["uncertainty_reasons"] == ["request-decode-failed"]


def test_nonzero_service_result_and_failed_delivery_remain_separate():
    item = observation(upgrade(service_capture(2017, response_result=5)))
    assert item["outcome"] == "service-reported-nonzero"
    assert item["response_function_result"] == 5 and item["delivery"] == "unknown"
    assert item["permission_decision"] == "unknown"


def test_ambiguous_client_join_retains_service_observation_without_workflow_claim():
    client, service = (upgrade(r) for r in split_capture())
    next(r for r in client if r.get("direction") == "send")["message_sha256"] = "e" * 64
    item, = analyze_boundary_pair(client, service)["operation_observations"]
    assert item["operation"] == "scheduler.query"
    assert item["client_identity"] is None
    assert item["workflow_attribution"] == "unresolved"
    assert "client-request-attribution-unresolved" in item["uncertainty_reasons"]


def test_signal_zero_keeps_the_actual_signal_without_a_cancellation_claim():
    rows = upgrade(service_capture(), 5005)
    request = next(r["request"] for r in rows if r.get("request"))
    request.update(target_kind=4, job_id=42, step_id=7, het_component=3, sluid=123456789012)
    item = observation(rows)
    assert item["operation"] == "scheduler.signal" and item["signal"] == 0
    assert item["target"]["step_id"] == 7 and item["target"]["het_component"] == 3
    assert item["target"]["sluid"] == 123456789012
    assert item["job_terminal_state"] == "unknown"


@pytest.mark.parametrize("mutation", [None, "target", "type", "pid", "missing"])
def test_v05_query_qualification_checks_native_operation_and_target(mutation):
    result, commands = three_cases()
    result["schema"] = SCHEMA
    result["operation_observations"] = [dict(
        request_id=pid, request_receive_sequence=pid + 100,
        client_identity=dict(pid=pid), operation="scheduler.query",
        decoded_request=dict(message_type=msg, protocol_version=11008),
        target=dict(kind="job", job_id=2147483646) if pid == 24 else dict(kind="scheduler-service"))
        for pid, msg in ((21, 1008), (23, 1008), (24, 2021))]
    for decision, item in zip(result["service_responses"], result["operation_observations"]):
        decision.update(request_id=item["request_id"], request_receive_sequence=item["request_receive_sequence"])
    if mutation == "target":
        result["operation_observations"][-1]["target"]["job_id"] = 42
    elif mutation == "type":
        result["operation_observations"][0]["decoded_request"]["message_type"] = 4003
    elif mutation == "pid":
        result["operation_observations"][0]["client_identity"]["pid"] = 99
    elif mutation == "missing":
        result["operation_observations"] = []
    if mutation:
        with pytest.raises(ValueError, match="decoded query"):
            verify_three_cases(result, commands)
    else:
        assert verify_three_cases(result, commands)["decoded_query_semantics_verified"] is True
