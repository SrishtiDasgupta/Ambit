"""Verify the independently witnessed, allocation-free E1 attachment controls."""
from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from .isc_e1_qualification_probe import BURST, HOSTS, SITE_SBATCH
from .schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1, TrustedSbatchStdout, TrustedSuccessfulExecObservation,
)
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

IDENTITY = ("uid", "gid", "session_id", "session_pid_namespace_inode")


def review(root: Path) -> list[dict]:
    results = []
    for host in sorted(HOSTS):
        output = root / host
        witness_path, capture_path = output / "witness.json", output / "events.jsonl"
        step = dict(host=host, passed=False)
        results.append(step)
        try:
            witness_bytes = witness_path.read_bytes()
            witness = json.loads(witness_bytes)
            capture = capture_path.read_bytes()
            context, *events, terminal = decode_successful_exec_with_stdout(capture)
            if (context.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1
                    or context.source_host != host or context.boot_id != witness["boot_id"]
                    or witness["host"] != host or context.scope_match != "exact"):
                raise ValueError("the E1 capture identity differs")
            if terminal.status.value != "stopped" or witness["collector_rc"] != 0:
                raise ValueError("the sensor reported loss or a runtime error")
            operations = [event for event in events if isinstance(event, TrustedSuccessfulExecObservation)]
            execs = {event.tgid: event for event in operations}
            stdout = {(event.tgid, event.exec_boot_ns): event
                      for event in events if isinstance(event, TrustedSbatchStdout)}
            matched = []
            for command in witness["commands"]:
                point, after = command["before"], command["after"]
                filename = command["argv"][0]
                event = execs[point["pid"]]
                if (command["rc"] != 0 or event.filename != filename.encode()
                        or tuple(item.encode() for item in command["argv"]) != event.observed_argv
                        or any(getattr(event, key) != point[key] for key in IDENTITY)
                        or not point["boot_high"] <= event.boot_ns <= after["boot_low"]
                        or event.realtime_min_ns is None or event.realtime_max_ns is None
                        or event.realtime_max_ns < point["realtime_ns"] or event.realtime_min_ns > after["realtime_ns"]):
                    raise ValueError(f"the exec fields disagree for witnessed PID {point['pid']}")
                captured = stdout.get((event.tgid, event.boot_ns))
                if filename == SITE_SBATCH:
                    expected = bytes.fromhex(command["stdout_hex"])
                    if captured is None or captured.bytes_written != len(expected) or captured.prefix != expected[:64]:
                        raise ValueError(f"the limited stdout record differs for PID {point['pid']}")
                elif captured is not None:
                    raise ValueError("the sensor retained stdout from the negative control")
                matched.append(event.sequence)
            if (witness["burst"] != BURST or len(matched) != BURST + 1 or len(set(matched)) != len(operations)
                    or len(stdout) != BURST or len(operations) != len(matched)):
                raise ValueError("the bounded burst has missing or extra exec or stdout records")
            step.update(passed=True, kernel=witness["kernel"], verified_execs=len(matched),
                        verified_sbatch_first_writes=len(stdout), stdout_scope_negative_verified=True,
                        witness_sha256=sha256(witness_bytes).hexdigest(),
                        successful_exec_sha256=sha256(capture).hexdigest())
        except (OSError, ValueError, KeyError) as error:
            step["error"] = str(error)
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    args = cli.parse_args()
    records = review(args.input)
    print(json.dumps(records, indent=2, sort_keys=True))
    raise SystemExit(0 if all(row["passed"] for row in records) else 1)
