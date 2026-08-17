# Sweep dispatch audit — 2026-08-10

Freeze is Aug 11 EOD. Today we discovered a silently-missing bulk of runs
and dispatched three gap-fill arrays. This note records what happened,
what is running, and the new pre-declare-done verification protocol
that would have caught this a week ago.

---

## The oversight

`wl2_qwen_s2_n15` (Qwen S2) had **15 tasks (~422 runs) silently missing** since
the 2026-08-05 interceptor rebuild.

**What happened:** on 2026-08-05, the LD_PRELOAD interceptor was rebuilt.
All existing runs in `wl2_qwen_s2_n15/` and `wl2_s2_n15/` were renamed with
suffix `.stale-old-interceptor-20260806-075909`. Re-dispatch was submitted.

**What went wrong:** the re-dispatch was reported "complete" at 1284 runs
in `wl2_qwen_s2_n15` on 2026-08-09 — but this was the TOTAL directory
count including all `.stale-*` dirs. Actual usable count for the second
half of the alphabetical task list (all `ned-*`, all `fsd-dependency*`,
all `fsd-slurm-config*`, `fsd-none-required`) was **zero**. Re-dispatch
had aborted or been killed midway; no monitoring or verification caught it.

**Two adjacent gaps** turned up in the same audit:

- `wl2_s2_n15/fsd-slurm-config-findable` — 31 stale runs, 0 usable (gpt-oss)
- `wl1/wl_qwen_s0_n15/ned-analysis` — 15 stale runs, 0 usable (Qwen S0)

Total missing: ~468 runs across 3 sweeps, 17 cells.

## Dispatched 2026-08-10 to close

Three parallel array jobs. All live.

| Cluster | Array | Config | Cells | Runs (approx) | ETA |
|---|---|---|---:|---:|---|
| WL2 | **3066** | `wl2_s2_qwen_full_n15.yaml` | 52 | ~780 (15 needed + rest re-verify) | ~10-13 h |
| WL2 | **3083** | `wl2_s2_fsd_slurm_config_findable.yaml` | 2 | 30 | ~4 h (queued behind 3066) |
| WL1 | **14052** | `wl_s0_qwen_full_n15.yaml` | 2 | 30 | ~4 h |

Cadence: `--max-concurrent 16` on WL2 (16 nodes), 16 on WL1.

Post-drain steps:
1. Verify with `squeue -j <array_id>` returning header-only (drain).
2. Delta rsync back to `~/paper_data_backup_2026-08-09/`.
3. Re-run `scripts/verify_sweep_completeness.py` to confirm zero
   silently-missing cells remain.
4. Re-render F3 / F4 (`scripts/render_figures.py`) to fill Qwen S2 panels.

## Paper prose placeholders (until drain completes)

Every reference to Qwen S2 in the paper should carry a **`\pending{}`
marker** with an inline TODO citing this note. Specifically:

- §V Setup: task-suite table — leave Qwen S2 cell counts as `\pending{N}`.
- §VI Results: F4 dose-response line plot — the Qwen S2 point is
  currently NULL. Do not commit to a Qwen S2 number until drain.
- §VI Results text: any "Qwen dose-response across S0-S4" claim must
  either wait for drain OR say "S0, S1, S3, S4" and disclose the S2
  gap in §IX.

## The new pre-declare-done verification protocol

Do not say "sweep complete" before running the verification script:

    python3 scripts/verify_sweep_completeness.py

The script queries the audit CSV for every (cluster, sweep, task, arm)
cell and flags any that satisfy `stale_retry_stub > 0 AND ok == 0`.
Those are silently-missing cells. Exit code 1 if any such cell exists.

Run this after:
- any dispatch is declared complete
- any interceptor rebuild
- any SIF version change
- any invalidate-and-redispatch pass

And BEFORE:
- writing "coverage complete" into notes
- writing any per-tier claim in the paper
- rendering any figure that would show a tier as complete when it is
  not

## Root causes and long-term fixes (post-CANOPIE)

1. **Sweep-runner idempotence checks directory existence, not usable
   run count.** A `run_XX/` with any files (even a partial one) is
   treated as done. Fix: `_is_done()` should also verify
   `logs/filesystem.tsv` is non-empty. Task #211 already tracks this.
2. **Dispatch summary logs report total directories, not usable
   runs.** The `1284` count in the 2026-08-09 note conflated the two.
   Fix: dispatcher summary should print `usable / stale / total`
   breakdown, and the sweep-dispatch notes template should require
   the usable count.
3. **No post-dispatch verification hook.** Dispatch → wait → assume
   done. Fix: `verify_sweep_completeness.py` should be added to the
   dispatch protocol (this note establishes it).
4. **`.stale-*` suffix is ambiguous.** A stale dir with no
   corresponding fresh `run_XX/` should be visually distinguishable
   in `ls` output. Post-CANOPIE: consider moving stale dirs to a
   `_stale/` subdirectory instead of using suffixes.

---

## Non-oversight adjacent state (unchanged from 2026-08-09)

For quick reference. Full history in `sweep_dispatch_2026-08-09.md`.

- Local backup root: `~/paper_data_backup_2026-08-09/{wl1,wl2,aider}/`
- CMU4 canonical: `partial_results_cmu4/`
- WL2 path split: S1/S2 top-level, S3/xlvl under `experiments/v4_wl2_2026-08-03/`
- WL1 SSH: `ssh -i ~/.ssh/srishti_HPC_user user_srishti@white-lion.gcs-devcloud.hpc.lrz.de`
- WL2 SSH: `ssh -i ~/.ssh/srishti_HPC_user user_srishti@138.246.238.68`
- macOS rsync: use `/opt/homebrew/opt/rsync/bin/rsync`, not system rsync
