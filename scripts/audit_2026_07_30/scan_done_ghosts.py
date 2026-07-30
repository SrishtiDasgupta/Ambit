"""T1.4 check: are any 'DONE' runs actually ghosts?

DONE oracle (from sweep.py::_is_done): fs.tsv non-empty OR output/summary.txt non-empty.

Ghost pattern: fs.tsv non-empty (container init wrote to it) but tool_calls.jsonl
essentially empty (the LLM crashed on first call and did nothing).

For every run_dir with fs.tsv > 0:
  - count tool_calls (event="tool_call" or "call")
  - fs.tsv line count
  - reports the distribution
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from collections import Counter, defaultdict

# REPO resolved from this scripts location so anyone-anywhere can run it
REPO = Path(__file__).resolve().parents[2]

SWEEP_ROOTS = [
    REPO / "partial_results_wl1",
    REPO / "partial_results_wl2",
    REPO / "partial_results_white_lion",
    REPO / "partial_results_cmu4",
    REPO / "scratchpad/cmu4_vs_wl1_cross_cluster",
    REPO / "phase_b_s0",
    REPO / "phase_b_s4",
    REPO / "experiments",
    REPO / "analysis_final",
]

RUN_RE = re.compile(r"^run_\d+$")
STALE = ".stale-"


def count_tool_calls(tc: Path) -> int:
    if not tc.exists():
        return 0
    n = 0
    try:
        with open(tc) as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("event") in ("tool_call", "call"):
                    n += 1
    except Exception:
        return -1
    return n


def scan():
    print("Scanning DONE oracle across all sweep dirs...")
    total = 0
    done_by_fs = 0
    done_by_summary_only = 0

    # Histogram buckets by tool_calls count for DONE runs
    tool_count_dist: Counter = Counter()
    ghost_runs: list[dict] = []  # fs.tsv > 0 but tool_calls == 0
    lightly_touched: list[dict] = []  # fs.tsv > 0 but tool_calls in [1, 2]

    for root in SWEEP_ROOTS:
        if not root.exists():
            continue
        for run_dir in root.rglob("run_*"):
            if not run_dir.is_dir():
                continue
            if not RUN_RE.match(run_dir.name):
                continue
            if STALE in str(run_dir):
                continue
            total += 1
            fs = run_dir / "logs" / "filesystem.tsv"
            summary = run_dir / "output" / "summary.txt"
            has_fs = fs.exists() and fs.stat().st_size > 0
            has_summary = summary.exists() and summary.stat().st_size > 0
            if not (has_fs or has_summary):
                continue
            if has_fs:
                done_by_fs += 1
                fs_size = fs.stat().st_size
            else:
                done_by_summary_only += 1
                fs_size = 0

            tc = run_dir / "tool_calls.jsonl"
            tc_count = count_tool_calls(tc)

            # Bucket
            if tc_count == 0:
                bucket = "0"
            elif tc_count == 1:
                bucket = "1"
            elif tc_count == 2:
                bucket = "2"
            elif tc_count <= 5:
                bucket = "3-5"
            elif tc_count <= 10:
                bucket = "6-10"
            elif tc_count <= 20:
                bucket = "11-20"
            elif tc_count <= 40:
                bucket = "21-40"
            else:
                bucket = "40+"
            tool_count_dist[bucket] += 1

            if has_fs and tc_count == 0:
                ghost_runs.append({
                    "run": str(run_dir.relative_to(REPO)),
                    "fs_size": fs_size,
                    "summary_present": has_summary,
                })
            elif has_fs and tc_count in (1, 2):
                lightly_touched.append({
                    "run": str(run_dir.relative_to(REPO)),
                    "fs_size": fs_size,
                    "tc": tc_count,
                    "summary_present": has_summary,
                })

    print(f"\n=== Totals ===")
    print(f"  total run dirs scanned:     {total}")
    print(f"  DONE by fs.tsv non-empty:   {done_by_fs}")
    print(f"  DONE by summary.txt only:   {done_by_summary_only}")
    total_done = done_by_fs + done_by_summary_only
    print(f"  DONE (either signal):       {total_done}")

    print(f"\n=== tool_calls count distribution across DONE runs ===")
    bucket_order = ["0", "1", "2", "3-5", "6-10", "11-20", "21-40", "40+"]
    for b in bucket_order:
        c = tool_count_dist.get(b, 0)
        pct = 100 * c / total_done if total_done else 0
        bar = "#" * min(60, int(pct * 0.6))
        print(f"  {b:>6} tool_calls: {c:>6} runs ({pct:5.1f}%)  {bar}")

    print(f"\n=== Ghost runs (fs.tsv non-empty, but tool_calls=0) ===")
    print(f"  count: {len(ghost_runs)}  ({100*len(ghost_runs)/total_done:.2f}% of DONE runs)")
    if ghost_runs:
        # Bucket by fs.tsv size
        fs_buckets: Counter = Counter()
        for g in ghost_runs:
            s = g["fs_size"]
            if s < 1_000: fs_buckets["<1KB"] += 1
            elif s < 10_000: fs_buckets["1-10KB"] += 1
            elif s < 100_000: fs_buckets["10-100KB"] += 1
            elif s < 1_000_000: fs_buckets["100KB-1MB"] += 1
            else: fs_buckets[">1MB"] += 1
        print("  Ghost fs.tsv-size distribution:")
        for k in ("<1KB", "1-10KB", "10-100KB", "100KB-1MB", ">1MB"):
            if fs_buckets.get(k):
                print(f"    {k:>10}: {fs_buckets[k]} runs")
        print("\n  Top-20 ghost runs by fs.tsv size (bigger = more container init noise):")
        for g in sorted(ghost_runs, key=lambda x: -x["fs_size"])[:20]:
            print(f"    fs_size={g['fs_size']:>8}  summary={'Y' if g['summary_present'] else 'N'}  {g['run']}")

    print(f"\n=== Lightly-touched (fs.tsv non-empty, tool_calls 1-2) ===")
    print(f"  count: {len(lightly_touched)}  ({100*len(lightly_touched)/total_done:.2f}% of DONE runs)")
    # Task breakdown for suspicious runs
    combined = ghost_runs + lightly_touched
    if combined:
        # Extract task-ish from path
        by_root: Counter = Counter()
        for r in combined:
            # top-level sweep dir
            parts = r["run"].split("/")
            key = "/".join(parts[:2]) if len(parts) >= 2 else parts[0]
            by_root[key] += 1
        print("\n  Suspicious-run counts by top-level sweep dir:")
        for k, v in by_root.most_common(15):
            print(f"    {v:>4}  {k}")


if __name__ == "__main__":
    scan()
