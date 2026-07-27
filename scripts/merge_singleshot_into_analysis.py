"""Merge analysis_single_shot/per_run.csv into analysis_final/per_run.csv,
then re-run sweep_summary's statistics (run_tests + summarise) on the
combined corpus. Output goes to analysis_with_singleshot/.

Why: sweep_summary takes one --experiments-dir, but the agent traces
aren't kept locally — only their per_run.csv survives. This script
re-hydrates RunStats from both per_run.csv files and re-runs the
existing statistics path so the agent_unconstrained vs
baseline_single_shot pairs land in tests.csv with real n-counts.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analysis.sweep_summary import (  # noqa: E402
    RunStats, run_tests, summarise, write_csv,
    print_cell_table, print_success_rates, print_tests,
)


def load_per_run(path: Path) -> list[RunStats]:
    rows = list(csv.DictReader(path.open()))
    out: list[RunStats] = []
    field_types = {f.name: str(f.type) for f in RunStats.__dataclass_fields__.values()}
    for row in rows:
        kwargs = {}
        for name, t in field_types.items():
            v = row.get(name, "")
            if "int" in t:
                kwargs[name] = int(v) if v not in ("", "None") else -1
            else:
                kwargs[name] = v
        out.append(RunStats(**kwargs))
    return out


def main() -> None:
    agent = load_per_run(ROOT / "analysis_final" / "per_run.csv")
    ss = load_per_run(ROOT / "analysis_single_shot" / "per_run.csv")
    runs = agent + ss
    print(f"agent rows={len(agent)}  single_shot rows={len(ss)}  total={len(runs)}")

    out = ROOT / "analysis_with_singleshot"
    out.mkdir(parents=True, exist_ok=True)
    write_csv([r.__dict__ for r in runs], out / "per_run.csv")

    summary = summarise(runs)
    write_csv(summary, out / "summary_table.csv")

    tests = run_tests(runs)
    write_csv(tests, out / "tests.csv")

    print_cell_table(summary)
    print_success_rates(runs)
    print_tests(tests)
    print(f"\nWrote {out}/per_run.csv, summary_table.csv, tests.csv")


if __name__ == "__main__":
    main()
