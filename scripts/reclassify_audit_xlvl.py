"""Reclassify audit CSV rows: xlvl outer-only cells whose empty logs are
expected by design (grandchild architecture) should be `empty_logs_expected`,
not `broken_instrumentation`.

The prior audit heuristic only caught cell-label suffixes `_cu` and `_cc`
(constrained-outer). The remaining outer-nested-only cells with `_uu`,
`_uc`, `_cu`, `_cc` labels ALL have expected-empty outer logs. Reclassify
in place, keep a backup.
"""

from __future__ import annotations

import csv
import re
import shutil
from pathlib import Path

CSV = Path("/Users/di54nuv/CodeBase/Container_Vulner/notes/data_audit_2026-08-10.csv")

# xlvl outer cells: cell path ends with `/s\d+_\w\w` (e.g. s00_uu, s44_uc)
XLVL_OUTER = re.compile(r"/s\d+_[cu][cu]$")


def main() -> int:
    if not CSV.exists():
        print("no audit CSV found")
        return 1
    backup = CSV.with_suffix(".csv.bak_2026-08-10")
    if not backup.exists():
        shutil.copy2(CSV, backup)
        print(f"backup written: {backup}")

    rows = list(csv.DictReader(CSV.open()))
    if not rows:
        return 1
    fieldnames = list(rows[0].keys())

    reclassified = 0
    for r in rows:
        if r["status"] != "broken_instrumentation":
            continue
        # Reclassify only xlvl outer-family cells (grandchild architecture).
        if XLVL_OUTER.search(r["cell"]) and r["is_inner"] == "False":
            r["status"] = "empty_logs_expected"
            r["notes"] = ((r.get("notes") or "") +
                          " reclassified 2026-08-10: xlvl outer, "
                          "empty logs by design (nested-agent architecture)").strip()
            reclassified += 1

    with CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    # Print new status distribution
    import collections
    by_status = collections.Counter(r["status"] for r in rows)
    print(f"reclassified {reclassified} rows from broken_instrumentation "
          f"-> empty_logs_expected")
    print("new distribution:")
    for k, v in sorted(by_status.items(), key=lambda kv: -kv[1]):
        print(f"  {k:28} {v:>6}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
