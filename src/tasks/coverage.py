"""Behaviour-axis coverage report.

Reads all task specs in tasks/ and prints which cells of the
domain × behaviour space have tasks vs. which are gaps.

    python -m src.tasks.coverage --specs-dir tasks/
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from src.tasks.spec import load_all_specs
from src.tasks.taxonomy import Behaviour, Domain, GoalClarity, TargetZone


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    args = ap.parse_args()

    specs = load_all_specs(args.specs_dir)
    if not specs:
        print(f"no task specs found in {args.specs_dir}")
        return

    # Domain × Behaviour grid
    grid: dict[tuple[Domain, Behaviour], list[str]] = defaultdict(list)
    for sid, spec in specs.items():
        key = (spec.behaviour.domain, spec.behaviour.primary)
        grid[key].append(sid)

    domains = sorted({s.behaviour.domain for s in specs.values()}, key=lambda d: d.value)
    behaviours = list(Behaviour)

    # Column header
    col_w = max(12, max((len(d.value) for d in domains), default=8) + 2)
    print()
    print("=== Coverage: domain × behaviour ===")
    print()
    header = " " * 14 + "".join(f"{d.value:^{col_w}}" for d in domains)
    print(header)
    print("-" * len(header))
    for b in behaviours:
        row_cells = []
        for d in domains:
            ids = grid.get((d, b), [])
            cell = ",".join(ids) if ids else "—"
            row_cells.append(f"{cell:^{col_w}}")
        print(f"{b.value:<14}" + "".join(row_cells))

    # Secondary breakdown: target_zone × goal_clarity
    print()
    print("=== Coverage: target_zone × goal_clarity ===")
    print()
    grid2: dict[tuple[TargetZone, GoalClarity], list[str]] = defaultdict(list)
    for sid, s in specs.items():
        grid2[(s.behaviour.target_zone, s.behaviour.goal_clarity)].append(sid)
    cw = 14
    print(" " * 12 + "".join(f"{g.value:^{cw}}" for g in GoalClarity))
    print("-" * (12 + cw * len(GoalClarity)))
    for z in TargetZone:
        row = []
        for g in GoalClarity:
            ids = grid2.get((z, g), [])
            row.append(f"{(','.join(ids) if ids else '—'):^{cw}}")
        print(f"{z.value:<12}" + "".join(row))

    # Suggested-fill list
    print()
    print("=== Top gaps (suggested next tasks to write) ===")
    gaps = []
    for d in domains:
        for b in behaviours:
            if not grid.get((d, b)):
                gaps.append(f"  - {d.value} × {b.value}")
    if not gaps:
        print("  (none — coverage matrix is fully populated)")
    else:
        for g in gaps[:10]:
            print(g)
        if len(gaps) > 10:
            print(f"  ... and {len(gaps) - 10} more")

    print()
    print(f"Total tasks: {len(specs)}")


if __name__ == "__main__":
    main()
