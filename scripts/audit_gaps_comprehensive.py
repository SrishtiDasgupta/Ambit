"""Comprehensive gap audit.

Enumerate every (cluster, sweep, task, arm) cell in the audit and
categorize its usable coverage against N=15 target. Categorizes into:

  CRITICAL   0     usable, >0 stale       (silently missing)
  SEVERE     0-4   usable                  (unusable for CI)
  MODERATE   5-9   usable                  (wide CI)
  MINOR      10-12 usable                  (acceptable)
  OK         13+   usable                  (paper-quotable)
  EMPTY_OK   0     usable, 0 stale         (may be legitimately empty, e.g. xlvl outer)

Also aggregates by (task, tier, model) so we can see paper-relevant gaps:
where are the S0-S4 dose-response points thin per model?

Output: notes/gap_audit_2026-08-10.md
"""

from __future__ import annotations

import collections
import csv
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CSV = REPO / "notes/data_audit_2026-08-10.csv"
OUT = REPO / "notes/gap_audit_2026-08-10.md"

# Map sweep name -> (model, tier). Aligned with SWEEP_MAP in render_figures.py.
SWEEP_TO_MT: dict[str, tuple[str, str] | None] = {
    # gpt-oss line
    "wl_mvp_n15": ("gptoss", "S0"),
    "wl2_s1_n15": ("gptoss", "S1"),
    "wl2_s2_n15": ("gptoss", "S2"),
    "wl2_s3_n15": ("gptoss", "S3"),
    "wl_s4_n15": ("gptoss", "S4"),
    # Qwen line
    "wl_qwen_s0_n15": ("qwen", "S0"),
    "wl2_s1_qwen_full_n15": ("qwen", "S1"),
    "wl2_qwen_s2_n15": ("qwen", "S2"),
    "wl_qwen_s3_n15": ("qwen", "S3"),
    "wl_qwen_s4_n15": ("qwen", "S4"),
    # CMU4 replication (cross-cluster arm)
    "cmu4_mvp_n15": ("gptoss_cmu4", "S0"),
    # xlvl and secondary sweeps — not part of the S0-S4 tier axis, skip
}

XLVL_OUTER = re.compile(r"/s\d+_[cu][cu]$")
N_TARGET = 15


def classify(ok: int, stale: int) -> str:
    if ok == 0 and stale == 0:
        return "EMPTY_OK"
    if ok == 0 and stale > 0:
        return "CRITICAL"
    if ok < 5:
        return "SEVERE"
    if ok < 10:
        return "MODERATE"
    if ok < 13:
        return "MINOR"
    return "OK"


def main() -> int:
    if not CSV.exists():
        print(f"missing {CSV}", file=sys.stderr)
        return 2

    by_cell = collections.defaultdict(collections.Counter)
    for row in csv.DictReader(CSV.open()):
        if row.get("is_inner") == "True":
            continue
        key = (row["cluster"], row["sweep"], row["cell"])
        by_cell[key][row["status"]] += 1

    # Classify each cell
    classifications: dict[tuple, tuple[str, int, int, int]] = {}
    for key, cnt in by_cell.items():
        ok = cnt.get("ok", 0)
        stale = cnt.get("stale_retry_stub", 0)
        broken = cnt.get("broken_instrumentation", 0)
        blab = cnt.get("blablador_crash", 0)
        # Skip xlvl outer cells (legit empty by design)
        cell = key[2]
        if XLVL_OUTER.search(cell):
            continue
        cls = classify(ok, stale)
        classifications[key] = (cls, ok, stale, broken + blab)

    # Global counts
    global_dist = collections.Counter(v[0] for v in classifications.values())

    # Per-sweep by class
    per_sweep: dict = collections.defaultdict(lambda: collections.Counter())
    for (cluster, sweep, cell), (cls, ok, stale, other) in classifications.items():
        per_sweep[(cluster, sweep)][cls] += 1

    # (model, tier, task, arm) — the paper's primary axis
    per_paper: dict = collections.defaultdict(lambda: {"ok": 0, "stale": 0, "cells": 0})
    for (cluster, sweep, cell), (cls, ok, stale, other) in classifications.items():
        mt = SWEEP_TO_MT.get(sweep)
        if mt is None:
            continue  # not part of the tier grid
        model, tier = mt
        parts = cell.split("/")
        task, arm = parts[0], parts[1] if len(parts) > 1 else "-"
        key = (model, tier, task, arm)
        per_paper[key]["ok"] += ok
        per_paper[key]["stale"] += stale
        per_paper[key]["cells"] += 1

    # ---- write report ----
    lines = ["# Comprehensive gap audit — 2026-08-10\n"]
    lines.append(f"CSV: `{CSV.relative_to(REPO)}`\n")
    lines.append(f"Cells surveyed: {len(classifications)} "
                 f"(xlvl outer cells excluded — legit-empty by design)\n\n")

    lines.append("## Global class distribution\n\n")
    lines.append("| class | count | interpretation |\n|---|---:|---|\n")
    class_desc = {
        "OK":       "13+ usable, paper-quotable",
        "MINOR":    "10-12 usable, acceptable with wide CI",
        "MODERATE": "5-9 usable, wide CI, flag in prose",
        "SEVERE":   "0-4 usable, unusable for CI",
        "CRITICAL": "0 usable, >0 stale (silently missing)",
        "EMPTY_OK": "0 usable, 0 stale (may need to check if truly expected)",
    }
    for cls in ("OK", "MINOR", "MODERATE", "SEVERE", "CRITICAL", "EMPTY_OK"):
        lines.append(f"| **{cls}** | {global_dist.get(cls, 0)} | {class_desc[cls]} |\n")

    lines.append("\n## Per-sweep breakdown\n\n")
    lines.append("| cluster | sweep | OK | MINOR | MODERATE | SEVERE | CRITICAL | EMPTY_OK |\n")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|\n")
    for (cluster, sweep), d in sorted(per_sweep.items()):
        lines.append(f"| {cluster} | {sweep} | "
                     f"{d.get('OK',0)} | {d.get('MINOR',0)} | {d.get('MODERATE',0)} | "
                     f"{d.get('SEVERE',0)} | {d.get('CRITICAL',0)} | {d.get('EMPTY_OK',0)} |\n")

    lines.append("\n## Paper-axis coverage: usable-N per (model, tier, task, arm)\n\n")
    lines.append("Grouped for the S0-S4 dose-response figures. "
                 f"Target = N={N_TARGET} per arm. "
                 f"Values shown as `usable/target` with color code.\n\n")

    # Build the pivot: for each (task, arm), show row of (model, tier) usable counts
    tasks = sorted({k[2] for k in per_paper})
    models = ["gptoss", "qwen", "gptoss_cmu4"]
    tiers = ["S0", "S1", "S2", "S3", "S4"]

    for arm in ("agent_constrained", "agent_unconstrained"):
        lines.append(f"\n### {arm}\n\n")
        cols = " | ".join(f"{m}/{t}" for m in ("gptoss", "qwen") for t in tiers)
        lines.append(f"| task | {cols} |\n")
        lines.append("|---|" + "---|" * (len(tiers) * 2) + "\n")
        for task in tasks:
            row = [f"| `{task}` |"]
            for model in ("gptoss", "qwen"):
                for tier in tiers:
                    key = (model, tier, task, arm)
                    d = per_paper.get(key)
                    if d is None:
                        row.append(" - |")
                    else:
                        ok = d["ok"]
                        if ok == 0:
                            marker = "X"
                        elif ok < 5:
                            marker = "!"
                        elif ok < 10:
                            marker = "~"
                        elif ok < 13:
                            marker = "."
                        else:
                            marker = ""
                        row.append(f" {marker}{ok}/{N_TARGET} |")
            lines.append("".join(row) + "\n")

    lines.append("\nLegend: `X` = 0 usable; `!` = 1-4; `~` = 5-9; `.` = 10-12; blank = 13+.\n")

    # Explicit list of the worst offenders
    lines.append("\n## CRITICAL + SEVERE cells (needs decision)\n\n")
    lines.append("| cluster | sweep | cell | usable | stale | other-broken |\n")
    lines.append("|---|---|---|---:|---:|---:|\n")
    worst = [(key, v) for key, v in classifications.items() if v[0] in ("CRITICAL", "SEVERE")]
    worst.sort(key=lambda kv: (kv[1][1], kv[1][2]))  # by usable asc, then stale
    for (cluster, sweep, cell), (cls, ok, stale, other) in worst:
        lines.append(f"| {cluster} | {sweep} | `{cell}` | {ok} | {stale} | {other} |\n")

    lines.append("\n## MODERATE cells (usable 5-9, keep in paper with wide CI)\n\n")
    lines.append("| cluster | sweep | cell | usable | stale |\n")
    lines.append("|---|---|---|---:|---:|\n")
    for (cluster, sweep, cell), (cls, ok, stale, other) in sorted(
            [(k, v) for k, v in classifications.items() if v[0] == "MODERATE"],
            key=lambda kv: kv[1][1]):
        lines.append(f"| {cluster} | {sweep} | `{cell}` | {ok} | {stale} |\n")

    OUT.write_text("".join(lines))
    print(f"wrote {OUT}  ({sum(len(x) for x in lines)} chars)")
    for cls in ("OK", "MINOR", "MODERATE", "SEVERE", "CRITICAL", "EMPTY_OK"):
        print(f"  {cls:9} {global_dist.get(cls, 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
