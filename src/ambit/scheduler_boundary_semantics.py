"""Bounded decoded-field semantics for the pinned scheduler diagnostic.

These are service observations, not production authority or workflow admission.
No helper command, UID, clock proximity or client intent supplies operation meaning.
"""
from __future__ import annotations

import re

SEMANTIC_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.5"
ATTRIBUTION_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.6"
LIFECYCLE_SCHEMA = "ambit.scheduler-message-boundary-diagnostic/v0.7"
ATTRIBUTION_SCHEMAS = (ATTRIBUTION_SCHEMA, LIFECYCLE_SCHEMA)
SEMANTIC_SCHEMAS = (SEMANTIC_SCHEMA, *ATTRIBUTION_SCHEMAS)
LIBRARY_PIN = "764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54"
PROTOCOL = 43 << 8
_NUMBERS = ("message_type", "protocol_version", "target_kind", "job_id", "step_id",
            "het_component", "signal", "flags", "selector_truncated", "sibling_truncated")
_STRINGS = ("selector_hex", "sibling_hex")


def _uint(value: object, bits: int = 32) -> bool:
    return type(value) is int and 0 <= value < 2**bits


def validate_request(value: object, *, schema: str = SEMANTIC_SCHEMA) -> None:
    """Reject invented fields, unavailable target claims and truncated encodings."""
    if (not isinstance(value, dict) or set(value) != set((*_NUMBERS, *_STRINGS, "sluid"))
            or not _uint(value["sluid"], 64)
            or any(not _uint(value[k]) for k in _NUMBERS)
            or any(not _uint(value[k], 16) for k in ("message_type", "protocol_version", "signal", "flags"))
            or any(value[k] not in (0, 1) for k in ("selector_truncated", "sibling_truncated"))
            or any(not isinstance(value[k], str) or not re.fullmatch(r"(?:[0-9a-f]{2}){0,63}", value[k])
                   or "00" in [value[k][i:i+2] for i in range(0, len(value[k]), 2)] for k in _STRINGS)):
        raise ValueError("invalid decoded request metadata")
    for prefix in ("selector", "sibling"):
        if value[prefix + "_truncated"] and len(value[prefix + "_hex"]) != 126:
            raise ValueError("invalid truncated request selector")
    msg, protocol = value["message_type"], value["protocol_version"]
    expected = 0
    if protocol == PROTOCOL:
        if msg in (1008, 4003) or (schema == LIFECYCLE_SCHEMA and msg == 2049):
            expected = 1
        elif msg == 2021:
            expected = 2
        elif msg in (5032, 5005):
            expected = 3 if value["selector_hex"] else 4
    if value["target_kind"] != expected:
        raise ValueError("request target kind disagrees with native message type")
    allowed = {"message_type", "protocol_version", "target_kind"}
    if expected == 2:
        allowed.add("job_id")
    elif expected in (3, 4):
        allowed.update((*_STRINGS, "selector_truncated", "sibling_truncated", "job_id",
                        "step_id", "het_component", "sluid", "signal", "flags"))
    if any(value[k] for k in value.keys() - allowed):
        raise ValueError("unsupported or unrelated request target fields")


def validate_semantic_record(row: dict, *, schema: str = SEMANTIC_SCHEMA) -> None:
    """Enforce the v0.5 producer's exact locations for decoded fields."""
    if row.get("kind") not in ("call", "service", "frame"):
        raise ValueError("invalid semantic record kind")
    if schema == LIFECYCLE_SCHEMA and row['kind'] == 'frame':
        valid = row.get('wire_data_response_valid')
        if (type(valid) is not int or valid not in (0, 1) or (valid and (
                row.get('direction') != 'send' or not row.get('service_call_id')
                or row.get('response_type') not in (2004, 2050) or row.get('error') != 0
                or row.get('code_valid') != 0 or row.get('return_code') != 0))):
            raise ValueError('invalid typed data response wire confirmation')
    elif 'wire_data_response_valid' in row:
        raise ValueError('typed data response outside native v0.7 frame')
    if row["kind"] == "call":
        if any(k in row for k in ("request", "submission", "wire_submission")):
            raise ValueError("client call carries service semantic claims")
        return
    if "submission" not in row:
        raise ValueError("missing submission field")
    submission = row["submission"]
    if submission is not None:
        if (not isinstance(submission, dict) or set(submission) != {"job_id", "step_id", "error_code"}
                or any(not _uint(v) for v in submission.values()) or row.get("response_type") != 4004):
            raise ValueError("invalid submission response")
    elif row.get("response_type") == 4004:
        raise ValueError("missing submission response fields")
    if row["kind"] == "service":
        if "request" not in row:
            raise ValueError("missing decoded request field")
        decoded = row.get("operation") == "decode" and row.get("phase") == "end" and row.get("result") == 0
        if decoded:
            validate_request(row["request"], schema=schema)
        elif row["request"] is not None:
            raise ValueError("request metadata outside successful decode return")
    else:
        if "request" in row or "wire_submission" not in row:
            raise ValueError("invalid semantic frame fields")
        wire = row["wire_submission"]
        if wire is not None:
            if (submission is None or type(wire) is not dict or set(wire) != set(submission)
                    or any(not _uint(v) for v in wire.values()) or wire != submission
                    or row.get("direction") != "send" or not row.get("service_call_id")):
                raise ValueError("submission response disagrees with captured wire body")


def operation_observation(request_id: int, decode: dict, response: dict | None, released: bool,
                          *, schema: str = SEMANTIC_SCHEMA) -> dict:
    """Derive one observation per request; missing result/target stays unknown."""
    metadata = decode["end"]["request"]
    item = dict(request_id=request_id, decode_return_sequence=decode["end"]["sequence"],
                request_receive_sequence=decode["frames"][0]["sequence"] if len(decode["frames"]) == 1 else None,
                decoded_request=metadata, operation="unknown", target=None, outcome="unknown",
                response_type=None, return_code=None, response_send_sequence=None,
                submitted_job_id=None, submission_error_code=None, response_function_result=None,
                delivery="unknown", permission_decision="unknown", job_terminal_state="unknown",
                workflow_attribution="unresolved", uncertainty_reasons=[])
    reasons = item["uncertainty_reasons"]
    if metadata is None:
        reasons.append("request-decode-failed")
        return item
    msg = metadata["message_type"]
    if metadata["protocol_version"] != PROTOCOL:
        reasons.append("unsupported-protocol")
    elif msg in (1008, 2021):
        item["operation"] = "scheduler.query"
        item["target"] = {"kind": "scheduler-service"} if msg == 1008 else {"kind": "job", "job_id": metadata["job_id"]}
        if msg == 2021 and not 0 < metadata["job_id"] < 0xffffff00:
            reasons.append("unsupported-job-selector")
    elif msg == 4003:
        item.update(operation="scheduler.submit", target={"kind": "scheduler-service"})
    elif schema == LIFECYCLE_SCHEMA and msg == 2049:
        item.update(operation='scheduler.query', target={'kind': 'scheduler-federation'})
    elif msg in (5005, 5032):
        # A signal request is not necessarily a cancellation (signal=0, USR1, etc.).
        item["operation"] = "scheduler.signal"
        item["target"] = {k: metadata[k] for k in ("job_id", "step_id", "het_component", "sluid", "selector_hex", "sibling_hex")}
        item["target"]["kind"] = "job-selector" if metadata["target_kind"] == 3 else "job-step"
        item.update(signal=metadata["signal"], signal_flags=metadata["flags"])
        if metadata["selector_truncated"] or metadata["sibling_truncated"]:
            reasons.append("truncated-target-selector")
    else:
        reasons.append("unsupported-request-type")
    if not released:
        reasons.append("request-lifetime-incomplete")
    if len(decode["frames"]) != 1:
        reasons.append("request-frame-not-unique")
    if not response:
        reasons.append("response-not-unique-or-missing")
        return item
    begin, end = response["begin"], response["end"]
    item.update(response_type=begin["response_type"], response_function_result=end["result"])
    if begin["sequence"] <= decode["end"]["sequence"]:
        reasons.append("response-before-decode-completion")
    frame = response["frames"][0] if len(response["frames"]) == 1 else None
    if frame:
        item["response_send_sequence"] = frame["sequence"]
    if begin["response_type"] == 8001:
        item["return_code"] = begin["return_code"]
        if not reasons:
            if begin["return_code"]:
                item["outcome"] = "service-reported-nonzero"
            elif msg == 4003:
                reasons.append("submission-job-identity-missing")
            else:
                item["outcome"] = "request-accepted" if msg in (5005, 5032) else "service-reported-success"
    elif begin["response_type"] == 4004 and msg == 4003:
        submission = begin["submission"]
        item.update(submitted_job_id=submission["job_id"], submission_error_code=submission["error_code"])
        if not 0 < submission["job_id"] < 0xffffff00:
            reasons.append("submission-job-identity-missing")
        if not reasons:
            # Slurm may return an allocated job and a scheduling warning together.
            item["outcome"] = "submission-accepted"
    elif schema == LIFECYCLE_SCHEMA and (msg, begin['response_type']) in ((2021, 2004), (2049, 2050)):
        # Exact native reply type plus verified serialized header/body length.
        # This establishes returned data, not its contents, permission, or job state.
        if not frame or frame.get('wire_data_response_valid') != 1:
            reasons.append('query-reply-wire-unconfirmed')
        if not reasons:
            item['outcome'] = 'query-response-returned'
    else:
        reasons.append("unsupported-response-type")
    return item


def response_wire_confirmed(frame: dict) -> bool:
    """A typed result must also agree with the captured serialized response."""
    return bool(frame.get("wire_code_valid") or frame.get("wire_submission") is not None
                or frame.get('wire_data_response_valid') == 1)
