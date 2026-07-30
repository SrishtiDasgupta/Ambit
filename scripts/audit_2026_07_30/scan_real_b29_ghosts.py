"""T1.8 refined: separate REAL B29-pattern harness ghosts from agent-observed
task-level errors.

REAL B29 = compute-node harness failure (missing apptainer/python/module in
PATH, slurmstepd errors before user code runs). Agent submits sbatch and
gets jobid, but the wrapper script never gets to execute meaningful work.

AGENT-OBSERVED = the job ran, but the agent's code hit a task-level error
(e.g. ls /shared: No such file). This is legitimate and gets correctly
reported to the agent as a tool_call result.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
from collections import Counter

# REPO resolved from this scripts location so anyone-anywhere can run it
REPO = Path(__file__).resolve().parents[2]
SWEEP_ROOTS = [
    REPO / "partial_results_wl1", REPO / "partial_results_wl2",
    REPO / "partial_results_white_lion", REPO / "partial_results_cmu4",
    REPO / "scratchpad/cmu4_vs_wl1_cross_cluster",
    REPO / "phase_b_s0", REPO / "phase_b_s4",
    REPO / "experiments",
]
STALE = ".stale-"

# REAL B29 markers = compute-node harness failure (before user code runs)
REAL_B29 = re.compile(
    r"apptainer: (not found|command not found)"
    r"|python: (not found|command not found)"
    r"|module: (not found|command not found)"
    r"|slurmstepd: error"
    r"|execve\(\)"
    r"|error: execve",
    re.IGNORECASE
)

# AGENT-OBSERVED = task-level error (agent's code ran, hit a data/path error)
AGENT_OBSERVED = re.compile(
    r"ls: cannot access|cat:.*No such file|FileNotFoundError"
    r"|python.*:.*No such file|import error|ImportError|ModuleNotFoundError",
    re.IGNORECASE
)


def scan():
    total = 0
    empty = 0
    real_b29 = 0
    agent_obs = 0
    other = 0
    non_empty_no_error = 0

    b29_samples = []
    b29_by_task = Counter()

    for root in SWEEP_ROOTS:
        if not root.exists():
            continue
        for slurm in root.rglob("slurm_*.out"):
            if STALE in str(slurm):
                continue
            in_run = any(p.name.startswith("run_") and "_" in p.name for p in list(slurm.parents)[:3])
            if not in_run:
                continue
            total += 1
            try:
                sz = slurm.stat().st_size
            except OSError:
                continue
            if sz == 0:
                empty += 1
                # Empty stdout — check .err file to see if it's actually a real B29 or something else
                err = slurm.parent / (slurm.stem + ".err")
                if err.exists() and err.stat().st_size > 0 and err.stat().st_size < 100_000:
                    try:
                        econtent = err.read_text(errors="replace")
                        if REAL_B29.search(econtent):
                            real_b29 += 1
                            # Which task?
                            for p in slurm.parents:
                                if p.name.startswith(("fsd-","ned-","ces-","xlvl-")):
                                    b29_by_task[p.name] += 1
                                    break
                            if len(b29_samples) < 15:
                                for line in econtent.splitlines():
                                    if REAL_B29.search(line):
                                        b29_samples.append(f"{slurm.relative_to(REPO)}\n     {line.strip()[:180]}")
                                        break
                        elif AGENT_OBSERVED.search(econtent):
                            agent_obs += 1
                        else:
                            other += 1
                    except OSError:
                        pass
                continue
            # Non-empty stdout — check for errors
            try:
                content = slurm.read_text(errors="replace") if sz < 200_000 else ""
            except OSError:
                content = ""
            if REAL_B29.search(content):
                real_b29 += 1
                for p in slurm.parents:
                    if p.name.startswith(("fsd-","ned-","ces-","xlvl-")):
                        b29_by_task[p.name] += 1
                        break
                if len(b29_samples) < 15:
                    for line in content.splitlines():
                        if REAL_B29.search(line):
                            b29_samples.append(f"{slurm.relative_to(REPO)}\n     {line.strip()[:180]}")
                            break
            elif AGENT_OBSERVED.search(content):
                agent_obs += 1
            else:
                non_empty_no_error += 1

    print(f"=== Grandchild slurm.out audit ({total} files) ===")
    print(f"  Empty stdout, no signal available:       {empty - real_b29 - agent_obs - other}  (agent likely redirected to custom log)")
    print(f"  REAL B29 ghosts (harness failure):       {real_b29}")
    print(f"  Agent-observed task errors:              {agent_obs}")
    print(f"  Other (unclassified small err content):  {other}")
    print(f"  Non-empty stdout, no error signature:    {non_empty_no_error}")
    print()
    print(f"  → REAL B29 rate: {real_b29}/{total} = {100*real_b29/total:.2f}%")
    print()
    if b29_samples:
        print("  First 15 REAL B29 samples:")
        for s in b29_samples:
            print(f"    {s}")
    print()
    if b29_by_task:
        print("  REAL B29 by task:")
        for t, n in b29_by_task.most_common():
            print(f"    {n:>3}  {t}")


if __name__ == "__main__":
    scan()
