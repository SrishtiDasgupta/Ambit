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


def _integer(value: object, minimum: int = 0) -> bool:
    return type(value) is int and minimum <= value < 2**64


def analyze_boundary_records(records: list[dict]) -> dict:
    """Retain ambiguous/unmatched frames without inventing request outcomes."""
    if (not isinstance(records, list) or not 2 <= len(records) <= 100002
            or any(not isinstance(row, dict) for row in records)):
        raise ValueError("invalid boundary record set")
    context, terminal = records[0], records[-1]
    if (context.get("kind") != "context" or context.get("schema") != SCHEMA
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
    for row in records[1:-1]:
        if (row.get("kind") != "frame" or row.get("direction") not in ("send", "receive")
                or any(not _integer(row.get(k), 1) for k in
                       ("sequence", "pid", "tid", "monotonic_ns", "process_start_ns", "thread_start_ns", "length"))
                or row["length"] > 3072 or row.get("error") != 0
                or type(row.get("error")) is not int
                or not isinstance(row.get("message_sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", row["message_sha256"])):
            raise ValueError("invalid or incomplete frame")
        if row["sequence"] in sequences:
            raise ValueError("duplicate frame sequence")
        sequences.add(row["sequence"])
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
    return {"schema": SCHEMA, "host": context["host"], "boot_id": context["boot_id"],
            "unique_frame_pairs": len(pairs), "pairs": pairs,
            "ambiguous_frame_groups": ambiguous, "unmatched_sends": unmatched_sends,
            "unmatched_receives": unmatched_receives,
            "scheduler_outcomes_established": False, "causal_attribution_established": False,
            "platform_qualified": False, "verification": "diagnostic-correspondence-only"}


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
