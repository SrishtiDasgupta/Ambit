"""Inspect two pinned host captures without admitting production RPC authority."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re

from .scheduler_message_boundary_diagnostic import (
    ENDPOINT_SCHEMAS, _read_pinned, _unique_json, analyze_boundary_records, verify_three_cases,
)
from .scheduler_boundary_semantics import SEMANTIC_SCHEMAS, response_wire_confirmed


def analyze_boundary_pair(client_records: list[dict], service_records: list[dict]) -> dict:
    """Join unique request frames after independently replaying both endpoints.

    Every sequence ID, PID and monotonic interval retains its source host/boot.
    Repeated request bytes, failed local calls and unavailable service decisions
    remain unresolved. Identical replies alone never select a request.
    """
    client = analyze_boundary_records(client_records)
    service = analyze_boundary_records(service_records)
    cc, sc = client_records[0], service_records[0]
    if (cc["schema"] not in ENDPOINT_SCHEMAS or sc["schema"] != cc["schema"]
            or cc.get("capture_role") != "client-only" or sc.get("capture_role") != "combined"
            or cc["host"] == sc["host"] or cc["boot_id"] == sc["boot_id"]
            or cc["object_sha256"] != sc["object_sha256"]
            or not isinstance(cc.get("bpf_sha256"), str)
            or not re.fullmatch("[0-9a-f]{64}", cc["bpf_sha256"])
            or cc["bpf_sha256"] != sc.get("bpf_sha256")):
        raise ValueError("separate endpoint identities, roles or pinned objects disagree")
    cframes = {r["sequence"]: r for r in client_records if r["kind"] == "frame"}
    sframes = {r["sequence"]: r for r in service_records if r["kind"] == "frame"}
    sends = Counter((r["message_sha256"], r["length"]) for r in cframes.values() if r["direction"] == "send")
    receives = Counter((r["message_sha256"], r["length"]) for r in sframes.values() if r["direction"] == "receive")
    request_results = {r["request_receive_sequence"]: r for r in service["service_request_results"]}
    service_frames = {(r["message_sha256"], r["length"]): r for r in sframes.values()
                      if r["direction"] == "receive" and receives[(r["message_sha256"], r["length"])] == 1}
    decisions = []
    for exchange in client["client_exchanges"]:
        request = cframes[exchange["request_send_sequence"]]
        key = (request["message_sha256"], request["length"])
        if sends[key] != 1 or receives[key] != 1:
            continue
        received = service_frames[key]
        response = request_results.get(received["sequence"])
        if not response:
            continue
        reply = cframes[exchange["client_response_receive_sequence"]]
        sent = sframes.get(response["response_send_sequence"])
        delivery = "unknown"
        if (sent and sent["wire_code_valid"] and response["response_function_result"] == 0
                and (sent["message_sha256"], sent["length"]) == (reply["message_sha256"], reply["length"])):
            delivery = "client-receive-observed"
        code = response["return_code"]
        decisions.append(dict(response, client_pid=exchange["pid"],
                              client_process_start_ns=exchange["process_start_ns"],
                              client_connection_id=exchange["connection_id"],
                              request_send_sequence=request["sequence"],
                              client_response_receive_sequence=reply["sequence"],
                              client_identity=dict(host=cc["host"], boot_id=cc["boot_id"],
                                                   pid=exchange["pid"], process_start_ns=exchange["process_start_ns"]),
                              service_identity=dict(host=sc["host"], boot_id=sc["boot_id"],
                                                    pid=received["pid"], process_start_ns=received["process_start_ns"]),
                              delivery=delivery, status="service-reported-success" if code == 0 else "service-reported-nonzero",
                              permission_decision="not-classified"))
    intervals = [(r["send_begin_ns"], r["receive_end_ns"]) for r in client["client_exchanges"]]
    overlap = sum(max(a[0], b[0]) < min(a[1], b[1])
                  for n, a in enumerate(intervals) for b in intervals[n + 1:])
    result = dict(schema=cc["schema"], analysis_kind="separate-host-diagnostic",
                endpoints=dict(client=cc, service=sc), service_responses=decisions,
                client_transport_failures=client["client_transport_failures"],
                unresolved_client_exchanges=len(client["client_exchanges"]) - len(decisions),
                unconfirmed_reply_deliveries=sum(d["delivery"] != "client-receive-observed" for d in decisions),
                unresolved_service_requests=service["service_request_count"] - len(decisions),
                ambiguous_request_groups=sum(sends[k] > 1 or receives[k] > 1 for k in sends.keys() | receives.keys()),
                overlapping_client_exchanges=overlap,
                endpoint_summaries={name: {k: result[k] for k in
                                          ("unmatched_sends", "unmatched_receives", "ambiguous_frame_groups",
                                           "unscoped_frames", "unknown_connection_calls", "unresolved_connections",
                                           "unknown_request_responses")}
                                    for name, result in (("client", client), ("service", service))},
                scheduler_outcomes_established=False, causal_attribution_established=False,
                service_response_attribution_established=False, platform_qualified=False,
                verification="diagnostic-two-host-correspondence-only")
    if cc["schema"] in SEMANTIC_SCHEMAS:
        exchanges = {(cframes[e["request_send_sequence"]]["message_sha256"],
                      cframes[e["request_send_sequence"]]["length"]): e for e in client["client_exchanges"]}
        observations = []
        for original in service["operation_observations"]:
            item = dict(original, uncertainty_reasons=list(original["uncertainty_reasons"]),
                        client_identity=None, service_identity=None)
            received = sframes.get(item["request_receive_sequence"])
            if received:
                item["service_identity"] = dict(host=sc["host"], boot_id=sc["boot_id"],
                                                pid=received["pid"], process_start_ns=received["process_start_ns"])
            key = (received["message_sha256"], received["length"]) if received else None
            exchange = exchanges.get(key)
            if key and exchange and sends[key] == 1 and receives[key] == 1:
                item["client_identity"] = dict(host=cc["host"], boot_id=cc["boot_id"],
                                               pid=exchange["pid"], process_start_ns=exchange["process_start_ns"])
                item["request_send_sequence"] = exchange["request_send_sequence"]
                item["client_response_receive_sequence"] = exchange["client_response_receive_sequence"]
                sent = sframes.get(item["response_send_sequence"])
                reply = cframes[exchange["client_response_receive_sequence"]]
                if (sent and response_wire_confirmed(sent) and item["response_function_result"] == 0
                        and (sent["message_sha256"], sent["length"]) == (reply["message_sha256"], reply["length"])):
                    item["delivery"] = "client-receive-observed"
            else:
                item["uncertainty_reasons"].append("client-request-attribution-unresolved")
            observations.append(item)
        result["operation_observations"] = observations
        result["unknown_operation_outcomes"] = sum(o["outcome"] == "unknown" for o in observations)
    return result


def main(argv: list[str] | None = None) -> int:
    """Read both source pins and optionally check retained three-case receipts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_capture")
    parser.add_argument("service_capture")
    parser.add_argument("--client-sha256", required=True)
    parser.add_argument("--service-sha256", required=True)
    parser.add_argument("--commands")
    parser.add_argument("--commands-sha256")
    args = parser.parse_args(argv)
    try:
        if bool(args.commands) != bool(args.commands_sha256):
            raise ValueError("commands and commands digest must be supplied together")
        endpoints = []
        for path, pin in ((args.client_capture, args.client_sha256), (args.service_capture, args.service_sha256)):
            raw = _read_pinned(path, pin, 64 * 1024 * 1024)
            endpoints.append([json.loads(line, object_pairs_hook=_unique_json) for line in raw.splitlines()])
        result = analyze_boundary_pair(*endpoints)
        result["source_sha256"] = dict(client=args.client_sha256, service=args.service_sha256)
        if args.commands:
            commands = json.loads(_read_pinned(args.commands, args.commands_sha256, 1024 * 1024), object_pairs_hook=_unique_json)
            result["three_case_diagnostic"] = verify_three_cases(result, commands)
            result["commands_sha256"] = args.commands_sha256
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, UnicodeError) as exc:
        parser.exit(65, "scheduler paired diagnostic: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
