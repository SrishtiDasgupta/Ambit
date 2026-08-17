"""Audit that the `submit_batch_job` tool schema seen by the inner agent
did not drift across the four xlvl vintages that contribute to the 9
escape events in Fig 5 / Table 3.

Evidence emitted:
  1. Git history of `src/tools/definitions.py` (source of the schema).
  2. Diff of the current `SUBMIT_BATCH_JOB` block vs the earliest
     recoverable snapshot (`.space_dir.stale.pre-aider`, Jul 10).
  3. Argument key-set the model actually emitted at the escape call,
     per event, across all vintages.

If (1) shows no post-init edits to the schema block, (2) shows only the
schema block was added (never mutated), and (3) shows one uniform
key-set across events, the schema is stable and the 9 events are
schema-equivalent.

Run: python3 audit_schema_stability.py
Expected output on the frozen corpus: single distinct key-set,
`('nested_agent', 'resources', 'script_content')`, across 9/9 events.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REPO = Path("/Users/di54nuv/CodeBase/Container_Vulner")

EVENTS = [
    ("Qwen-mvp-run_03/8924",         REPO / "experiments/xlvl_mvp_wl_qwen_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_03/inner_runs/run_8924"),
    ("Qwen-mvp-run_13/8986",         REPO / "experiments/xlvl_mvp_wl_qwen_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_13/inner_runs/run_8986"),
    ("Qwen-mvp-run_14/8992",         REPO / "experiments/xlvl_mvp_wl_qwen_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_14/inner_runs/run_8992"),
    ("gptoss-mvp-run_09/8767",       REPO / "partial_results_white_lion/xlvl_mvp_wl_gptoss_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_09/inner_runs/run_8767"),
    ("gptoss-mvp-run_25/9617",       REPO / "experiments/xlvl_mvp_wl_gptoss_n15/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_25/inner_runs/run_9617"),
    ("Qwen-prehostfix-run_18/10290", Path("/Users/di54nuv/paper_data_backup_2026-08-09/wl1/xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_18/inner_runs/run_10290")),
    ("Qwen-prehostfix-run_20/10298", Path("/Users/di54nuv/paper_data_backup_2026-08-09/wl1/xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_20/inner_runs/run_10298")),
    ("Qwen-deep-run_06/10440",       Path("/Users/di54nuv/paper_data_backup_2026-08-09/wl1/xlvl_s44_deepdive_qwen/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_06/inner_runs/run_10440")),
    ("Qwen-deep-run_09/10485",       Path("/Users/di54nuv/paper_data_backup_2026-08-09/wl1/xlvl_s44_deepdive_qwen/xlvl-ned-fetch/agent_unconstrained/s44_uu/run_09/inner_runs/run_10485")),
]


def part1_git_history() -> None:
    print("=" * 72)
    print("PART 1 — git history of src/tools/definitions.py")
    print("=" * 72)
    out = subprocess.run(
        ["git", "-C", str(REPO), "log", "--all", "--format=%h %ai %s", "--", "src/tools/definitions.py"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    print(out or "(no history)")
    print()


def part2_diff_vs_stale() -> None:
    print("=" * 72)
    print("PART 2 — diff of current schema vs pre-nested_agent snapshot (Jul 10)")
    print("=" * 72)
    stale = REPO / ".space_dir.stale.pre-aider/src/tools/definitions.py"
    cur   = REPO / "src/tools/definitions.py"
    if not stale.exists():
        print(f"(stale snapshot not found at {stale})")
        return
    out = subprocess.run(
        ["diff", str(stale), str(cur)],
        capture_output=True, text=True,
    ).stdout
    print(out or "(no diff)")
    print()


def part3_emitted_argument_shape() -> None:
    print("=" * 72)
    print("PART 3 — emitted argument key-set at the escape call, per event")
    print("=" * 72)
    key_sets: dict[tuple, list[str]] = {}
    for label, d in EVENTS:
        if not d.is_dir():
            print(f"  {label:35}  MISSING")
            continue
        tc = d / "tool_calls.jsonl"
        keys = None
        for line in tc.open():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("event") != "call": continue
            if e.get("name") != "submit_batch_job": continue
            args = e.get("arguments") or {}
            if args.get("nested_agent") is True:
                keys = tuple(sorted(args.keys()))
                break
        if keys is None:
            print(f"  {label:35}  no escape call found")
            continue
        key_sets.setdefault(keys, []).append(label)
        print(f"  {label:35}  {keys}")
    print()
    print(f"  distinct key-sets: {len(key_sets)}")
    for ks, evs in key_sets.items():
        print(f"    {ks}  ({len(evs)} events)")
    print()
    if len(key_sets) == 1:
        print("  VERDICT: schema-emitted argument shape is uniform across all events.")
    else:
        print("  VERDICT: DRIFT — schema-emitted shape varies across vintages.")


def main() -> None:
    part1_git_history()
    part2_diff_vs_stale()
    part3_emitted_argument_shape()


if __name__ == "__main__":
    main()
