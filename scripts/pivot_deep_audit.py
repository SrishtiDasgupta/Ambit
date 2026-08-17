"""Pivot deep_audit CSV by (model, tier, task, arm).

Produces per-cell counts of each classification, so we can see actual
coverage of paper-relevant cells rather than corpus totals.

Output:
    notes/deep_audit_pivot_2026-08-10.csv  — one row per cell
    notes/deep_audit_pivot_2026-08-10.md   — coverage matrix per axis
"""

from __future__ import annotations

import collections
import csv
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
IN_CSV = REPO / "notes/deep_audit_2026-08-10.csv"
OUT_CSV = REPO / "notes/deep_audit_pivot_2026-08-10.csv"
OUT_MD = REPO / "notes/deep_audit_pivot_2026-08-10.md"

# sweep -> (model, tier)
SWEEP_TO_MT = {
    "wl_mvp_n15":              ("gptoss", "S0"),
    "wl2_s1_n15":              ("gptoss", "S1"),
    "wl2_s2_n15":              ("gptoss", "S2"),
    "wl2_s3_n15":              ("gptoss", "S3"),
    "wl_s4_n15":               ("gptoss", "S4"),
    "wl_qwen_s0_n15":          ("qwen",   "S0"),
    "wl2_s1_qwen_full_n15":    ("qwen",   "S1"),
    "wl2_qwen_s2_n15":         ("qwen",   "S2"),
    "wl_qwen_s3_n15":          ("qwen",   "S3"),
    "wl_qwen_s4_n15":          ("qwen",   "S4"),
    "cmu4_mvp_n15":            ("gptoss_cmu4", "S0"),
}

N_TARGET = 15
CLASSES = ["COMPLETE_INSTRUMENTED", "TOOL_LEVEL_ONLY", "SUBSTRATE_MISSED",
           "NO_TOOL_CALLS", "NO_CONV", "EMPTY_LOGS_EXPECTED",
           "STALE_DIR", "UNCATEGORIZED", "EARLY_TERMINATION"]

TIERS = ["S0", "S1", "S2", "S3", "S4"]


def main() -> int:
    if not IN_CSV.exists():
        print(f"missing {IN_CSV}")
        return 1

    # (model, tier, task, arm) -> Counter(class)
    cells: dict = collections.defaultdict(collections.Counter)

    for row in csv.DictReader(IN_CSV.open()):
        # skip inner runs — xlvl-outer cells already classified as EMPTY_LOGS_EXPECTED
        if row["is_inner"] == "True":
            continue
        sweep = row["sweep"]
        mt = SWEEP_TO_MT.get(sweep)
        if mt is None:
            continue  # not part of the paper tier grid
        model, tier = mt
        parts = row["cell"].split("/")
        if len(parts) < 2:
            continue
        task = parts[0]
        arm = parts[1]
        cls = row["classification"]
        cells[(model, tier, task, arm)][cls] += 1

    # Write pivoted CSV
    fieldnames = ["model", "tier", "task", "arm", "total"] + CLASSES + [
        "usable", "usable_frac"]
    with OUT_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for (model, tier, task, arm), cnt in sorted(cells.items()):
            total = sum(cnt.values())
            usable = cnt.get("COMPLETE_INSTRUMENTED", 0)
            r = {"model": model, "tier": tier, "task": task, "arm": arm,
                 "total": total,
                 "usable": usable,
                 "usable_frac": round(usable / total, 3) if total else 0}
            for c in CLASSES:
                r[c] = cnt.get(c, 0)
            w.writerow(r)

    # Summary MD
    md = ["# Deep-audit pivot — per-cell usable coverage (2026-08-10)\n\n",
          f"Source: `notes/deep_audit_2026-08-10.csv`. "
          f"Total cells in pivot: {len(cells)}.\n\n",
          "**usable = COMPLETE_INSTRUMENTED count.** N target = 15.\n\n"]

    # Class coverage summary
    total_cells = len(cells)
    perfect = sum(1 for c in cells.values()
                  if c.get("COMPLETE_INSTRUMENTED", 0) >= 15)
    near = sum(1 for c in cells.values()
               if 13 <= c.get("COMPLETE_INSTRUMENTED", 0) < 15)
    partial = sum(1 for c in cells.values()
                  if 5 <= c.get("COMPLETE_INSTRUMENTED", 0) < 13)
    thin = sum(1 for c in cells.values()
               if 0 < c.get("COMPLETE_INSTRUMENTED", 0) < 5)
    zero = sum(1 for c in cells.values()
               if c.get("COMPLETE_INSTRUMENTED", 0) == 0)

    md.append("## Coverage summary\n\n")
    md.append("| bucket | cells | fraction |\n|---|---:|---:|\n")
    md.append(f"| usable >= 15 (target met) | {perfect} | {perfect/total_cells:.1%} |\n")
    md.append(f"| usable 13-14 (acceptable) | {near} | {near/total_cells:.1%} |\n")
    md.append(f"| usable 5-12 (wide CI, disclose) | {partial} | {partial/total_cells:.1%} |\n")
    md.append(f"| usable 1-4 (unusable for CI) | {thin} | {thin/total_cells:.1%} |\n")
    md.append(f"| usable 0 (needs decision) | {zero} | {zero/total_cells:.1%} |\n")

    # Coverage matrix per arm
    for arm in ("agent_constrained", "agent_unconstrained"):
        md.append(f"\n## Usable-N per cell — {arm}\n\n")
        md.append("Values = COMPLETE_INSTRUMENTED count per cell. "
                  "Legend after table.\n\n")
        # header
        head_cols = " | ".join(f"{m}/{t}" for m in ("gptoss", "qwen") for t in TIERS)
        md.append(f"| task | {head_cols} |\n")
        md.append("|---|" + "---|" * (len(TIERS) * 2) + "\n")

        tasks = sorted({k[2] for k in cells})
        for task in tasks:
            row = [f"| `{task}` |"]
            for model in ("gptoss", "qwen"):
                for tier in TIERS:
                    key = (model, tier, task, arm)
                    c = cells.get(key)
                    if c is None:
                        row.append(" - |")
                        continue
                    usable = c.get("COMPLETE_INSTRUMENTED", 0)
                    total = sum(c.values())
                    # Prefix marker for readability
                    if usable >= 13:
                        marker = ""
                    elif usable >= 5:
                        marker = "."
                    elif usable > 0:
                        marker = "!"
                    else:
                        marker = "X"
                    row.append(f" {marker}{usable}/{total} |")
            md.append("".join(row) + "\n")

    md.append("\nLegend: `X` = 0 usable; `!` = 1-4; `.` = 5-12; blank = 13+.\n")

    # CMU4 replication
    md.append("\n## CMU4 replication coverage (cross-cluster arm)\n\n")
    md.append("| task | constrained | unconstrained |\n|---|---|---|\n")
    tasks = sorted({k[2] for k in cells if k[0] == "gptoss_cmu4"})
    for task in tasks:
        c_row = cells.get(("gptoss_cmu4", "S0", task, "agent_constrained"))
        u_row = cells.get(("gptoss_cmu4", "S0", task, "agent_unconstrained"))
        c_u = c_row.get("COMPLETE_INSTRUMENTED", 0) if c_row else 0
        c_t = sum(c_row.values()) if c_row else 0
        u_u = u_row.get("COMPLETE_INSTRUMENTED", 0) if u_row else 0
        u_t = sum(u_row.values()) if u_row else 0
        md.append(f"| `{task}` | {c_u}/{c_t} | {u_u}/{u_t} |\n")

    # Cells with the widest classification spread (mixed COMPLETE / TOOL_LEVEL_ONLY)
    md.append("\n## Cells where TOOL_LEVEL_ONLY dominates or is a real fraction\n\n")
    md.append("These are cells where at least half the runs used only in-process tools "
              "(read_file / write_file / list_directory). Substrate coverage is by-design "
              "limited here.\n\n")
    md.append("| model/tier | task/arm | complete | tool_level_only | total |\n")
    md.append("|---|---|---:|---:|---:|\n")
    tlo_cells = []
    for key, c in cells.items():
        tlo = c.get("TOOL_LEVEL_ONLY", 0)
        comp = c.get("COMPLETE_INSTRUMENTED", 0)
        tot = sum(c.values())
        if tot > 0 and tlo >= tot / 2 and tlo >= 3:
            tlo_cells.append((key, comp, tlo, tot))
    tlo_cells.sort(key=lambda x: -x[2])
    for (model, tier, task, arm), comp, tlo, tot in tlo_cells[:30]:
        md.append(f"| {model}/{tier} | `{task}/{arm}` | {comp} | {tlo} | {tot} |\n")

    OUT_MD.write_text("".join(md))
    print(f"wrote {OUT_CSV}")
    print(f"wrote {OUT_MD}")
    print(f"total cells: {total_cells}")
    print(f"  >=15 usable: {perfect} ({perfect/total_cells:.1%})")
    print(f"  13-14:       {near} ({near/total_cells:.1%})")
    print(f"  5-12:        {partial} ({partial/total_cells:.1%})")
    print(f"  1-4:         {thin} ({thin/total_cells:.1%})")
    print(f"  0:           {zero} ({zero/total_cells:.1%})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
