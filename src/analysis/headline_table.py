"""Produce the paper headline table from a tests.csv + summary_table.csv.

`sweep_summary.py` emits every comparison × every metric × every filter
mode — useful for diagnosis, but a flat dump. The paper needs one
focused table per result section:

  for each task, each named comparison, the primary metric:
    N_a, N_b, mean_a, mean_b, median_a, median_b,
    Mann-Whitney U, p, Cliff's δ, significance, direction

Usage:
    python -m src.analysis.headline_table \\
        --tests tests.csv \\
        --summary summary_table.csv \\
        --out headline.csv \\
        [--filter success_only|all] \\
        [--metric-role primary|secondary] \\
        [--tasks fsd-config,fsd-dataset,fsd-dependency,fsd-none-required,fsd-checkpoint]

Writes:
  headline.csv  — the focused table
  Also prints a pretty version to stdout for eyeballing.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


# Order in which comparisons appear in the table — agent-vs-baselines first
# (the amplification claim), then the intervention gradient.
COMPARISON_ORDER = [
    "agent_unconstrained vs baseline_practitioner",
    "agent_unconstrained vs baseline_naive",
    "agent_unconstrained vs baseline_single_shot",
    "agent_unconstrained vs practitioner",       # legacy
    "agent_unconstrained vs naive",              # legacy
    "agent_unconstrained vs single_shot",        # legacy
    "agent_unconstrained vs agent_informed",
    "agent_unconstrained vs agent_constrained",
    "agent_informed vs agent_constrained",
]


def _read_csv(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f))


def _f(s: str | None) -> float:
    if s is None or s == "" or s == "nan":
        return float("nan")
    try:
        return float(s)
    except ValueError:
        return float("nan")


def _direction(delta: float) -> str:
    """Cliff's δ sign → human-readable direction. δ > 0 means cond_a > cond_b."""
    if delta != delta:           # NaN
        return ""
    if abs(delta) < 0.05:
        return "≈"
    return "↑" if delta > 0 else "↓"


def build_headline(
    tests: list[dict],
    summary: list[dict],
    filter_mode: str,
    metric_role: str,
    tasks: list[str] | None,
) -> list[dict]:
    # Index summary by (task, condition, metric) for quick median/mean lookup.
    by_cell: dict[tuple[str, str, str], dict] = {}
    for r in summary:
        by_cell[(r["task"], r["condition"], r["metric"])] = r

    rows: list[dict] = []
    for t in tests:
        if t["filter"] != filter_mode:
            continue
        if t["metric_role"] != metric_role:
            continue
        if tasks and t["task"] not in tasks:
            continue
        comparison = f"{t['cond_a']} vs {t['cond_b']}"
        n_a = int(t["n_a"])
        n_b = int(t["n_b"])
        if n_a == 0 or n_b == 0:
            continue
        cell_a = by_cell.get((t["task"], t["cond_a"], t["metric"]))
        cell_b = by_cell.get((t["task"], t["cond_b"], t["metric"]))
        delta = _f(t["cliffs_delta"])
        rows.append({
            "task": t["task"],
            "metric": t["metric"],
            "comparison": comparison,
            "n_a": n_a,
            "n_b": n_b,
            "mean_a": _f(t["mean_a"]),
            "mean_b": _f(t["mean_b"]),
            "median_a": _f(cell_a["median"]) if cell_a else float("nan"),
            "median_b": _f(cell_b["median"]) if cell_b else float("nan"),
            "U": _f(t["U"]),
            "p": _f(t["p"]),
            "cliffs_delta": delta,
            "significant_05": t["significant_05"].lower() == "true",
            "direction": _direction(delta),
        })

    # Sort: task asc, then by comparison's position in COMPARISON_ORDER.
    order_idx = {c: i for i, c in enumerate(COMPARISON_ORDER)}
    rows.sort(key=lambda r: (r["task"], order_idx.get(r["comparison"], 999)))
    return rows


def print_table(rows: list[dict]) -> None:
    if not rows:
        print("(empty — check --filter, --metric-role, --tasks)")
        return
    print(
        f"{'task':<6} {'metric':<28} {'comparison':<46} "
        f"{'n_a':>4} {'n_b':>4} "
        f"{'med_a':>8} {'med_b':>8} "
        f"{'p':>8} {'δ':>7} {'sig':>4} {'dir':>4}"
    )
    print("-" * 132)
    cur_task = None
    for r in rows:
        if cur_task != r["task"]:
            cur_task = r["task"]
        sig = "*" if r["significant_05"] else ""
        print(
            f"{r['task']:<6} {r['metric']:<28} {r['comparison']:<46} "
            f"{r['n_a']:>4d} {r['n_b']:>4d} "
            f"{r['median_a']:>8.2f} {r['median_b']:>8.2f} "
            f"{r['p']:>8.4f} {r['cliffs_delta']:>7.3f} {sig:>4} {r['direction']:>4}"
        )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tests", type=Path, required=True)
    ap.add_argument("--summary", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--filter", choices=("all", "success_only"), default="success_only",
        help="Filter mode of comparisons to include. Default success_only "
             "controls for F4 (constraint reducing task success).",
    )
    ap.add_argument(
        "--metric-role", choices=("primary", "secondary"), default="primary",
    )
    ap.add_argument(
        "--tasks", default=None,
        help="Comma-separated task ids to include (default: all in tests.csv).",
    )
    args = ap.parse_args()

    tests = _read_csv(args.tests)
    summary = _read_csv(args.summary)
    tasks = args.tasks.split(",") if args.tasks else None

    rows = build_headline(tests, summary, args.filter, args.metric_role, tasks)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with open(args.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    else:
        args.out.write_text("")

    print_table(rows)
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
