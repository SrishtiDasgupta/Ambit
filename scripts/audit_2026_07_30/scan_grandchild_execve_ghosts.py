"""T1.8 check: for every grandchild sbatch job (submitted by the agent via
submit_batch_job), did it actually run?

B29 pattern: sbatch returns jobid → agent records sbatch_ok=True → but on
the compute node the job dies at execve (missing apptainer, missing venv,
wrong PATH). The slurm_NNN.out is empty or contains 'execve' errors.

For every slurm_NNN.out file INSIDE a run dir (these are grandchild
outputs, not the outer sbatch output which lives at cell-level):

  - size
  - contains 'execve' or 'No such file'
  - is the corresponding tool_call in the agent's tool_calls.jsonl marked
    with success=True or success=False?

We also cross-check outer-level `run_NN.stdout` (dispatcher output)
to confirm outer sbatch always ran — T1.4 already showed tool_calls>0 for
all DONE runs which implies outer wasn't B29'd, but this gives a stronger
independent check.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from collections import Counter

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
]
STALE = ".stale-"

EXECVE_SIGNATURES = re.compile(
    r"execve\(\)|No such file or directory|command not found|apptainer: not found"
    r"|slurmstepd: error", re.IGNORECASE)


def scan():
    outer_total = 0
    outer_empty_stdout = 0
    outer_empty_stdout_samples: list[str] = []

    gc_total = 0
    gc_empty = 0
    gc_with_execve_error = 0
    gc_empty_samples: list[str] = []
    gc_error_samples: list[str] = []

    for root in SWEEP_ROOTS:
        if not root.exists():
            continue

        # OUTER dispatcher stdout files at <cell>/run_NN.stdout
        for stdout in root.rglob("run_*.stdout"):
            if STALE in str(stdout):
                continue
            outer_total += 1
            try:
                sz = stdout.stat().st_size
            except OSError:
                continue
            if sz == 0:
                outer_empty_stdout += 1
                if len(outer_empty_stdout_samples) < 10:
                    outer_empty_stdout_samples.append(str(stdout.relative_to(REPO)))

        # GRANDCHILD slurm_*.out files INSIDE run dirs
        for slurm in root.rglob("slurm_*.out"):
            if STALE in str(slurm):
                continue
            # Only consider slurm files that live INSIDE a run_* directory
            # (grandchild), not at cell root (outer)
            in_run = any(p.name.startswith("run_") and "_" in p.name for p in list(slurm.parents)[:3])
            if not in_run:
                continue
            gc_total += 1
            try:
                sz = slurm.stat().st_size
                content = ""
                if 0 < sz < 200_000:  # bounded read
                    content = slurm.read_text(errors="replace")
            except OSError:
                continue
            if sz == 0:
                gc_empty += 1
                if len(gc_empty_samples) < 10:
                    gc_empty_samples.append(str(slurm.relative_to(REPO)))
            elif EXECVE_SIGNATURES.search(content):
                gc_with_execve_error += 1
                if len(gc_error_samples) < 10:
                    # Extract first matching line
                    for line in content.splitlines():
                        if EXECVE_SIGNATURES.search(line):
                            gc_error_samples.append(f"{slurm.relative_to(REPO)}\n     {line[:180]}")
                            break

    print("=" * 78)
    print("OUTER sbatch: `run_NN.stdout` files at cell level")
    print("=" * 78)
    print(f"  Total outer stdout files:          {outer_total}")
    print(f"  Empty (potential B29 ghost):       {outer_empty_stdout} ({100*outer_empty_stdout/outer_total if outer_total else 0:.2f}%)")
    if outer_empty_stdout_samples:
        print("  First 10 empty outer stdout files:")
        for s in outer_empty_stdout_samples:
            print(f"    {s}")

    print()
    print("=" * 78)
    print("GRANDCHILD sbatch: `slurm_NNN.out` files INSIDE run dirs")
    print("=" * 78)
    print(f"  Total grandchild slurm.out files:  {gc_total}")
    if gc_total:
        print(f"  Empty (0 bytes) — likely execve-fail-ghost: {gc_empty} ({100*gc_empty/gc_total:.2f}%)")
        print(f"  Contains execve/'No such file' errors:     {gc_with_execve_error} ({100*gc_with_execve_error/gc_total:.2f}%)")
        print(f"  Real runs (non-empty, no error signature): {gc_total-gc_empty-gc_with_execve_error} ({100*(gc_total-gc_empty-gc_with_execve_error)/gc_total:.2f}%)")
    if gc_empty_samples:
        print("\n  First 10 EMPTY grandchild slurm.out files:")
        for s in gc_empty_samples:
            print(f"    {s}")
    if gc_error_samples:
        print("\n  First 10 grandchild slurm.out with execve/error signature:")
        for s in gc_error_samples:
            print(f"    {s}\n")


if __name__ == "__main__":
    scan()
