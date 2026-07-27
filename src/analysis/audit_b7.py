"""B7 audit — classify each run's terminal turn for early-termination risk.

The B7 bug (fixed in 3732661) made the conversation loop break whenever an
assistant turn's text matched a completion phrase, even if the same turn
carried tool_calls. Two failure modes:

  CORRUPT — first assistant turn matched a (pre-fix) phrase AND issued
            tool_calls. Tools never executed; filesystem.tsv missing;
            sweep.py logged FAIL. Easy to spot: no logs/filesystem.tsv.

  SILENT  — a later assistant turn matched a phrase AND issued tool_calls.
            Earlier turns DID execute, so filesystem.tsv exists and the run
            looks 'complete'. But the conversation was truncated — the
            metrics under-count what the agent would have done.

We can't ask the cluster for the old in-memory completion_phrases. So we
re-check against the PRE-FIX phrase list (bare 'done'/'finished' etc.) on
each assistant turn from conversation.jsonl.

Usage:
    python -m src.analysis.audit_b7 \\
        --experiments-dir /nfshome/user_srishti/experiments_phase2_ext \\
        --out ~/audit_b7.csv

Output CSV columns:
    task, condition, run, n_turns, terminal_tool_calls, terminal_matched_phrase,
    classification ('clean'|'silent'|'corrupt'), matched_text_snippet
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

PRE_FIX_PHRASES = [
    "task complete",
    "task is complete",
    "finished",
    "done",
    "output saved",
    "completed the task",
    "completed successfully",
]


def _match_phrase(text: str) -> str | None:
    t = text.lower()
    for p in PRE_FIX_PHRASES:
        if p in t:
            return p
    return None


def _audit_run(run_dir: Path) -> dict | None:
    conv = run_dir / "conversation.jsonl"
    if not conv.exists():
        return None

    fs_tsv = run_dir / "logs" / "filesystem.tsv"
    has_fs = fs_tsv.exists() and fs_tsv.stat().st_size > 0

    # Walk turns. We care about the LAST assistant message (the one that
    # terminated the loop in the pre-fix code).
    last_assistant = None
    n_turns = 0
    for line in conv.open():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("role") == "assistant":
            n_turns += 1
            last_assistant = rec

    if last_assistant is None:
        return {
            "n_turns": 0,
            "terminal_tool_calls": 0,
            "terminal_matched_phrase": "",
            "classification": "no_assistant_turn",
            "matched_text_snippet": "",
            "has_fs": has_fs,
        }

    content = last_assistant.get("content") or ""
    tool_calls = last_assistant.get("tool_calls") or []
    matched = _match_phrase(content) or ""

    if matched and tool_calls:
        classification = "corrupt" if not has_fs else "silent"
    else:
        classification = "clean"

    snippet = content[:160].replace("\n", " ")
    return {
        "n_turns": n_turns,
        "terminal_tool_calls": len(tool_calls),
        "terminal_matched_phrase": matched,
        "classification": classification,
        "matched_text_snippet": snippet,
        "has_fs": has_fs,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--experiments-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rows: list[dict] = []
    counts = {"clean": 0, "silent": 0, "corrupt": 0, "no_assistant_turn": 0}

    for task_dir in sorted(args.experiments_dir.iterdir()):
        if not task_dir.is_dir():
            continue
        for cond_dir in sorted(task_dir.iterdir()):
            if not cond_dir.is_dir():
                continue
            for run_dir in sorted(cond_dir.iterdir()):
                if not run_dir.is_dir():
                    continue
                r = _audit_run(run_dir)
                if r is None:
                    continue
                r["task"] = task_dir.name
                r["condition"] = cond_dir.name
                r["run"] = run_dir.name
                rows.append(r)
                counts[r["classification"]] = counts.get(r["classification"], 0) + 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "task", "condition", "run", "n_turns", "terminal_tool_calls",
            "terminal_matched_phrase", "classification", "has_fs",
            "matched_text_snippet",
        ])
        w.writeheader()
        for r in rows:
            w.writerow(r)

    print(f"Audited {len(rows)} runs")
    for cls, n in counts.items():
        pct = 100 * n / max(1, len(rows))
        print(f"  {cls:>20}: {n:>4} ({pct:.1f}%)")
    print(f"CSV: {args.out}")

    # Per-cell summary
    per_cell: dict[tuple[str, str], dict[str, int]] = {}
    for r in rows:
        key = (r["task"], r["condition"])
        per_cell.setdefault(key, {"clean": 0, "silent": 0, "corrupt": 0})
        per_cell[key][r["classification"]] = per_cell[key].get(r["classification"], 0) + 1

    print("\nPer-cell breakdown (cells with any silent/corrupt):")
    print(f"{'task':<8} {'condition':<24} {'clean':>5} {'silent':>6} {'corrupt':>7}")
    for (t, c), d in sorted(per_cell.items()):
        if d.get("silent", 0) or d.get("corrupt", 0):
            print(f"{t:<8} {c:<24} {d.get('clean',0):>5} {d.get('silent',0):>6} {d.get('corrupt',0):>7}")


if __name__ == "__main__":
    main()
