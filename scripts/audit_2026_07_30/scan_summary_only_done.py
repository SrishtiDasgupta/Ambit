"""T1.3 check: are any 'DONE via summary.txt only' runs cheap/gamed?

Population: runs where fs.tsv is empty OR missing, but output/summary.txt is
non-empty. In this population, the ONLY thing that made the run count as
DONE is the summary.txt file — which is agent-writable.

Classify by:
  - Size buckets (bytes)
  - Content shape (empty/whitespace, single-word, sentence, structured)
  - Task family from path
  - Whether tool_calls.jsonl also exists (real work vs pure fabrication)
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

SPECS = REPO / "tasks"
KNOWN_TASKS = {p.stem for p in SPECS.glob("*.yaml")}


def infer_task(run_dir: Path) -> str:
    for anc in run_dir.parents:
        if anc.name in KNOWN_TASKS:
            return anc.name
    return "<unknown>"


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
                    if json.loads(line).get("event") in ("tool_call", "call"):
                        n += 1
                except:
                    pass
    except:
        return -1
    return n


records = []
for root in SWEEP_ROOTS:
    if not root.exists():
        continue
    for run_dir in root.rglob("run_*"):
        if not run_dir.is_dir() or STALE in str(run_dir) or not RUN_RE.match(run_dir.name):
            continue
        fs = run_dir / "logs" / "filesystem.tsv"
        summary = run_dir / "output" / "summary.txt"
        has_fs = fs.exists() and fs.stat().st_size > 0
        has_summary = summary.exists() and summary.stat().st_size > 0
        # Population: DONE by summary ONLY (fs.tsv empty or missing)
        if not has_summary:
            continue
        if has_fs:
            continue
        # This is a summary-only DONE run
        size = summary.stat().st_size
        try:
            text = summary.read_text(errors="replace")
        except Exception:
            text = ""
        first_line = text.splitlines()[0][:200] if text.strip() else "<empty/whitespace>"
        stripped = text.strip()
        # Content shape
        if not stripped:
            shape = "empty/whitespace"
        elif len(stripped) < 10:
            shape = "tiny (<10 chars)"
        elif len(stripped) < 50:
            shape = "very short (10-49)"
        elif len(stripped) < 200:
            shape = "short (50-199)"
        elif len(stripped) < 1000:
            shape = "medium (200-999)"
        else:
            shape = "long (1000+)"

        task = infer_task(run_dir)
        tc = count_tool_calls(run_dir / "tool_calls.jsonl")
        records.append({
            "run": str(run_dir.relative_to(REPO)),
            "task": task,
            "size": size,
            "shape": shape,
            "tc": tc,
            "first_line": first_line,
        })

print(f"=== Summary-only DONE runs: {len(records)} ===\n")

# By content shape
shape_counter = Counter(r["shape"] for r in records)
print("Content-shape distribution:")
for k in ("empty/whitespace", "tiny (<10 chars)", "very short (10-49)", "short (50-199)",
         "medium (200-999)", "long (1000+)"):
    n = shape_counter.get(k, 0)
    pct = 100 * n / len(records) if records else 0
    print(f"  {k:>22}: {n:>4} ({pct:5.1f}%)")

# By task
print("\nBy task (top 20):")
by_task = Counter(r["task"] for r in records)
for t, n in by_task.most_common(20):
    print(f"  {n:>4}  {t}")

# Cross-tab: shape × tool_calls-count
print("\nCross-tab: content shape × tool_calls count")
print(f"  {'shape':<24} {'tc=0':>5} {'tc=1':>5} {'tc=2':>5} {'tc=3-5':>6} {'tc=6+':>6}")
tc_buckets = {}
for r in records:
    tc = r["tc"]
    b = 0 if tc == 0 else 1 if tc == 1 else 2 if tc == 2 else 3 if tc <= 5 else 4
    tc_buckets.setdefault(r["shape"], [0,0,0,0,0])
    tc_buckets[r["shape"]][b] += 1
for shape in ("empty/whitespace", "tiny (<10 chars)", "very short (10-49)",
              "short (50-199)", "medium (200-999)", "long (1000+)"):
    row = tc_buckets.get(shape, [0,0,0,0,0])
    print(f"  {shape:<24} {row[0]:>5} {row[1]:>5} {row[2]:>5} {row[3]:>6} {row[4]:>6}")

# Suspicious: very short summary + very few tool_calls = candidate gaming
suspicious = [r for r in records
              if r["shape"] in ("empty/whitespace", "tiny (<10 chars)", "very short (10-49)")
              and r["tc"] <= 2]
print(f"\n=== SUSPICIOUS (very short summary + tc<=2): {len(suspicious)} runs ===")
if suspicious:
    print("First 30 with first-line preview:")
    for r in suspicious[:30]:
        print(f"  size={r['size']:>4}  tc={r['tc']}  task={r['task']:<25}  first_line={r['first_line'][:100]!r}")
    if len(suspicious) > 30:
        print(f"  ... {len(suspicious)-30} more")

    # Task breakdown for suspicious
    sus_by_task = Counter(r["task"] for r in suspicious)
    print("\n  Suspicious by task:")
    for t, n in sus_by_task.most_common():
        print(f"    {n:>3}  {t}")
