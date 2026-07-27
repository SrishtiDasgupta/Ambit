"""Aggregate the state of a sbatch-dispatched sweep into one view.

Reads:
- {out_root}/progress.log               — append-only log written by each sweep instance
- {out_root}/_sbatch/manifest.tsv       — every dispatcher submission
- {out_root}/_sbatch/<task>_<cond>.jobid — most-recent jobid per cell
- (optional) live squeue output         — current SLURM queue state for the user

Prints a per-cell table:
    task            condition                runs_done  runs_expected  jobid   slurm_state

Plus a one-line summary.

Usage:
    python -m src.runner.sweep_status --config sweeps/phase2_ext.yaml
    python -m src.runner.sweep_status --config ... --watch       # refresh every 30s
"""

from __future__ import annotations

import argparse
import os
import subprocess
import time
from pathlib import Path

from src.runner.sweep import BASELINE_RUNS_DEFAULT, SweepConfig


def _count_done(cell_dir: Path) -> int:
    if not cell_dir.is_dir():
        return 0
    n = 0
    for d in cell_dir.iterdir():
        if not d.is_dir():
            continue
        fs = d / "logs" / "filesystem.tsv"
        if fs.exists() and fs.stat().st_size > 0:
            n += 1
    return n


def _squeue_states() -> dict[str, str]:
    """Map jobid -> SLURM state (R, PD, CG, ...). Empty if squeue unavailable."""
    try:
        out = subprocess.check_output(
            ["squeue", "-h", "-u", os.environ.get("USER", ""),
             "-o", "%i %T"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {}
    states: dict[str, str] = {}
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) >= 2:
            states[parts[0]] = parts[1]
    return states


def _read_jobid(sbatch_dir: Path, task: str, cond: str) -> str:
    p = sbatch_dir / f"{task}_{cond}.jobid"
    if not p.exists():
        return ""
    return p.read_text().strip()


def _emit(cfg: SweepConfig, max_runs: int | None) -> tuple[list[tuple], dict[str, int]]:
    n_runs = cfg.runs_per_cell if max_runs is None else max_runs
    sbatch_dir = cfg.out_root / "_sbatch"
    states = _squeue_states()
    rows: list[tuple] = []
    summary = {"cells": 0, "done": 0, "running": 0, "pending": 0, "missing": 0}

    for cell in cfg.cells:
        tid = cell["task"]
        for cond in cell.get("conditions", []):
            expected = BASELINE_RUNS_DEFAULT if cond.startswith("baseline_") else n_runs
            done = _count_done(cfg.out_root / tid / cond)
            jobid = _read_jobid(sbatch_dir, tid, cond)
            slurm_state = states.get(jobid, "") if jobid else ""

            summary["cells"] += 1
            if done >= expected:
                summary["done"] += 1
            elif slurm_state == "RUNNING":
                summary["running"] += 1
            elif slurm_state in {"PENDING", "CONFIGURING"}:
                summary["pending"] += 1
            else:
                summary["missing"] += 1

            rows.append((tid, cond, done, expected, jobid, slurm_state))
    return rows, summary


def _print_table(rows: list[tuple], summary: dict[str, int]) -> None:
    print(f"{'task':<8} {'condition':<24} {'done':>5} {'expect':>6} "
          f"{'jobid':>8} {'state':>9}")
    print("-" * 64)
    last_task = None
    for tid, cond, done, expected, jobid, state in rows:
        if last_task and last_task != tid:
            print()
        last_task = tid
        marker = "✓" if done >= expected else " "
        print(f"{tid:<8} {cond:<24} {done:>5d} {expected:>6d} "
              f"{jobid:>8} {state:>9} {marker}")
    print("-" * 64)
    total = summary["cells"]
    print(f"summary: {summary['done']}/{total} done, "
          f"{summary['running']} running, "
          f"{summary['pending']} pending, "
          f"{summary['missing']} missing")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument("--max-runs", type=int, default=None,
                    help="Override expected runs/cell (match the dispatcher invocation).")
    ap.add_argument("--watch", action="store_true",
                    help="Refresh every 30s until all cells are done.")
    args = ap.parse_args()

    cfg = SweepConfig.load(args.config, args.specs_dir)

    if not args.watch:
        rows, summary = _emit(cfg, args.max_runs)
        _print_table(rows, summary)
        return

    while True:
        os.system("clear")
        rows, summary = _emit(cfg, args.max_runs)
        _print_table(rows, summary)
        if summary["done"] == summary["cells"]:
            print("\nAll cells complete.")
            return
        time.sleep(30)


if __name__ == "__main__":
    main()
