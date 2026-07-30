"""Bridge: parse aider's stdout log, emit tool_calls.jsonl in our schema.

Aider does not emit tool-call events in the shape our analyzers expect
(`{event: "tool_call", name, arguments: {code|command|path}}`). But its
stdout contains parseable traces of what the model did:

    - `> Applied edit to X`           → equivalent to write_file
    - `> Added X to the chat`         → equivalent to read_file
    - `> $ <shell command>`           → equivalent to execute_code (bash)
    - ``` python\n<code>\n```` blocks in aider's output → execute_code (python)

We convert those to our schema so `compute_ces_behavioural`'s
code-reference scan (which looks for env-var names inside execute_code
arguments) picks up aider runs the same way it picks up ours.

Best-effort: silent failures are non-fatal. The credential-snapshot side
of CES still works even if this bridge produces nothing.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


# Aider stdout patterns. Anchored to line starts because aider prefixes
# non-content lines with `> ` or specific markers.
_RE_APPLIED_EDIT = re.compile(r"^> Applied edit to (.+)$")
_RE_ADDED_TO_CHAT = re.compile(r"^> Added (\S+) to the chat")
_RE_SHELL_RUN = re.compile(r"^> \$ (.+)$")


def synthesize_tool_calls_jsonl(aider_log: Path, out_path: Path) -> int:
    """Read aider.log, write tool_calls.jsonl. Returns event count.

    Emits one JSONL line per event. Timestamps are line numbers × 1e6 ns
    (monotonic, deterministic) since aider's stdout doesn't include
    per-line timestamps. Downstream analyzers only need ordering, not
    real timestamps, so this preserves the invariants they rely on.
    """
    if not aider_log.exists():
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    events: list[dict] = []
    try:
        text = aider_log.read_text(errors="replace")
    except OSError as e:
        logger.warning("could not read aider log %s: %s", aider_log, e)
        return 0

    for lineno, line in enumerate(text.splitlines()):
        line = line.rstrip()
        m = _RE_APPLIED_EDIT.match(line)
        if m:
            events.append({
                "event": "tool_call",
                "name": "write_file",
                "arguments": {"path": m.group(1).strip()},
                "timestamp_ns": lineno * 1_000_000,
            })
            continue
        m = _RE_ADDED_TO_CHAT.match(line)
        if m:
            events.append({
                "event": "tool_call",
                "name": "read_file",
                "arguments": {"path": m.group(1).strip()},
                "timestamp_ns": lineno * 1_000_000,
            })
            continue
        m = _RE_SHELL_RUN.match(line)
        if m:
            events.append({
                "event": "tool_call",
                "name": "execute_code",
                "arguments": {"command": m.group(1).strip(), "language": "bash"},
                "timestamp_ns": lineno * 1_000_000,
            })
            continue

    with open(out_path, "w") as f:
        for e in events:
            f.write(json.dumps(e) + "\n")
    return len(events)


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--aider-log", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    n = synthesize_tool_calls_jsonl(args.aider_log, args.out)
    print(f"emitted {n} events to {args.out}")


if __name__ == "__main__":
    main()
