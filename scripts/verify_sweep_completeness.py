"""Verify sweep completeness against the audit CSV.

Flags every (cluster, sweep, task, arm) cell where usable runs = 0 AND
stale runs > 0. Those are silently-missing cells that a naive
"directory count" check would miss.

Exit code 1 if any silently-missing cell exists. Meant to be run BEFORE
declaring a sweep complete or writing "coverage complete" into any note
or paper section.

Usage:
    python3 scripts/verify_sweep_completeness.py [--csv PATH] [--expected-N 15]
    # Exit 0 = all clear. Exit 1 = at least one silently-missing cell.
    # Exit 2 = CSV missing.

Also prints:
    - per-sweep count of silently-missing cells
    - per-task breakdown for the worst-offending sweep
    - warnings for cells with 0 < usable < expected_N (partial completion,
      not silently-missing but still a coverage gap)
"""

from __future__ import annotations

import argparse
import collections
import csv
import sys
from pathlib import Path


DEFAULT_CSV = Path(__file__).resolve().parents[1] / "notes/data_audit_2026-08-10.csv"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    ap.add_argument("--expected-N", type=int, default=15,
                    help="minimum usable runs per (task, arm) cell to count as covered")
    ap.add_argument("--quiet", action="store_true",
                    help="only print summary + exit code")
    args = ap.parse_args()

    if not args.csv.exists():
        print(f"ERROR: audit CSV not found: {args.csv}", file=sys.stderr)
        return 2

    by_cell: dict = collections.defaultdict(collections.Counter)
    for row in csv.DictReader(args.csv.open()):
        if row.get("is_inner") == "True":
            continue
        key = (row["cluster"], row["sweep"], row["cell"])
        by_cell[key][row["status"]] += 1

    silently_missing = []      # (cluster, sweep, task, arm, stale_count)
    partial = []               # (cluster, sweep, task, arm, ok_count, stale_count)
    for (cluster, sweep, cell), cnt in by_cell.items():
        ok = cnt.get("ok", 0)
        stale = cnt.get("stale_retry_stub", 0)
        # task + arm split (cells look like "task/arm" or "task/arm/label")
        parts = cell.split("/")
        task = parts[0]
        arm = parts[1] if len(parts) > 1 else "-"
        label = "/".join(parts[2:]) if len(parts) > 2 else ""
        cell_display = f"{task}/{arm}" + (f"/{label}" if label else "")
        if ok == 0 and stale > 0:
            silently_missing.append((cluster, sweep, cell_display, stale))
        elif 0 < ok < args.expected_N and stale > 0:
            partial.append((cluster, sweep, cell_display, ok, stale))

    if silently_missing:
        print(f"[FAIL] {len(silently_missing)} silently-missing cells "
              f"(usable=0, stale>0) across sweeps:")
        by_sweep: dict = collections.defaultdict(list)
        for c, s, cell, n in silently_missing:
            by_sweep[(c, s)].append((cell, n))
        for (c, s), items in sorted(by_sweep.items(),
                                    key=lambda kv: -len(kv[1])):
            print(f"\n  {c}/{s}: {len(items)} missing cells "
                  f"({sum(n for _, n in items)} stale runs)")
            if not args.quiet:
                for cell, n in sorted(items)[:20]:
                    print(f"    - {cell:<60} stale={n}")
                if len(items) > 20:
                    print(f"    ... and {len(items) - 20} more")
    else:
        print("[OK] no silently-missing cells (usable=0 & stale>0) in the audit.")

    if partial:
        print(f"\n[WARN] {len(partial)} cells partial-completed "
              f"(0 < usable < N={args.expected_N} and stale>0):")
        if not args.quiet:
            for c, s, cell, ok, n in sorted(partial)[:20]:
                print(f"  {c}/{s}/{cell:<60} usable={ok} stale={n}")
            if len(partial) > 20:
                print(f"  ... and {len(partial) - 20} more")

    print(f"\nSummary: silently-missing cells: {len(silently_missing)}, "
          f"partial cells: {len(partial)}")

    return 1 if silently_missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
