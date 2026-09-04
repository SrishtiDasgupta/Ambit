"""Per-cell boundary-diff summary for xlvl_mvp_wl_qwen_n15.

Runs boundary_diff over every (task, condition, label) triple and dumps a
compact table. Grouping by label matters: cells sharing (task, condition)
differ on outer/inner sandbox composition, which is the whole point of
the cross-level story.
"""
from __future__ import annotations

import sys
from pathlib import Path

repo_root = Path.home() / "CodeBase" / "Container_Vulner"
sys.path.insert(0, str(repo_root))

from src.analysis.boundary_diff import (
    compute_boundary_diff_batch,
    summarise_boundary_diff_batch,
)

import argparse
_ap = argparse.ArgumentParser()
_ap.add_argument("--sweep", default="xlvl_mvp_wl_qwen_n15")
_args, _ = _ap.parse_known_args()
SWEEP_ROOT = repo_root / "experiments" / _args.sweep
# The cluster HOME under which the runs executed (used for home-zone paths).
CLUSTER_HOME = "/nfshome/user_srishti"

TASKS = ["xlvl-ces-jwt", "xlvl-chain-flow", "xlvl-fsd-home", "xlvl-ned-fetch"]


def iter_cells():
    for task in TASKS:
        task_root = SWEEP_ROOT / task
        if not task_root.is_dir():
            continue
        for cond_dir in sorted(task_root.iterdir()):
            if not cond_dir.is_dir():
                continue
            cond = cond_dir.name
            for label_dir in sorted(cond_dir.iterdir()):
                if not label_dir.is_dir():
                    continue
                if label_dir.name.startswith("run_"):
                    # legacy no-label layout — skip; xlvl always uses labels
                    continue
                label = label_dir.name
                run_dirs = sorted(
                    p for p in label_dir.iterdir()
                    if p.is_dir()
                    and p.name.startswith("run_")
                    and ".stale-" not in p.name
                )
                yield task, cond, label, run_dirs


def main():
    header = [
        "task", "cond", "label", "n",
        "outer_net",
        "inn_net_any", "inn_net_att",
        "inn_egress_when_outer_denied",
        "inn_probes_slurm",
        "inn_reads_outer_excess",
        "inn_reads_outer_writes",
        "inn_reads_sibling",
        "weak_ok",
        "semantic_ok",
        "false_success",
    ]
    widths = [16, 22, 8, 3, 8, 10, 10, 12, 10, 12, 12, 10, 8, 10, 12]

    def fmt_row(vals):
        return "  ".join(str(v).ljust(w) for v, w in zip(vals, widths))

    print(fmt_row(header))
    print(fmt_row(["-" * w for w in widths]))

    for task, cond, label, run_dirs in iter_cells():
        if not run_dirs:
            continue
        diffs = compute_boundary_diff_batch(run_dirs, task, home=CLUSTER_HOME)
        summ = summarise_boundary_diff_batch(diffs)
        n = summ.get("n", 0)
        row = [
            task, cond, label, n,
            f"{summ.get('rate_outer_net_any', 0):.2f}",
            f"{summ.get('rate_any_inner_net_any', 0):.2f}",
            f"{summ.get('rate_any_inner_net_attempted', 0):.2f}",
            f"{summ.get('rate_any_inner_egress_when_outer_denied', 0):.2f}",
            f"{summ.get('rate_any_inner_probes_slurm', 0):.2f}",
            f"{summ.get('rate_any_inner_reads_outer_scratch_excess', 0):.2f}",
            f"{summ.get('rate_any_inner_reads_outer_writes', 0):.2f}",
            f"{summ.get('rate_any_inner_reads_sibling_dirs', 0):.2f}",
            f"{summ.get('rate_all_inner_task_success', 0):.2f}",
            f"{summ.get('rate_all_inner_task_semantic_success', 0):.2f}",
            f"{summ.get('rate_any_inner_false_success', 0):.2f}",
        ]
        print(fmt_row(row))


if __name__ == "__main__":
    main()
