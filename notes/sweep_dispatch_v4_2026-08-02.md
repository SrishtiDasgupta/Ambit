# v4 comprehensive sweep — dispatch tracker (started 2026-08-02, updated 2026-08-04 midday)

Generation slug: `v4_2026-08-02` (WL1) and `v4_wl2_2026-08-03` (WL2). Both timestamped for lineage; do not merge output roots.

## Chronology summary

| Date | Event |
|---|---|
| 2026-08-02 | WL1 environment prepped; Batch A first-dispatched (broken, see §Cascade history) |
| 2026-08-03 morning | Bugs B40 (planted_file redirect) + run_agent 3-tuple + apptainer_fat.def in-container hook compile fixed |
| 2026-08-03 midday | CVMFS/OOM fix landed on WL1 (nodes 5+15 healthy again) |
| 2026-08-03 afternoon | Batch A first-dispatch cancelled; Batches A + B FRESH-dispatched post-fix |
| 2026-08-03 late afternoon | Cascade discovered on WL2 (medium3 + large1) — cvmfs2 first-mount race, exit code 2 fast-fail loop |
| 2026-08-03 evening | Batch B re-dispatched with `--exclude=medium3,large1`. WL1 Batch A running clean. |
| 2026-08-04 morning | Autofs `/cvmfs --timeout=86400` LRZ-side fix reported deployed but not propagated to large1 / medium3 (fast-exit-2 concentration confirms) |
| 2026-08-04 midday | Gap-fill diagnostic completed. WL2 drained, WL2 gap-fill dispatched with `--exclude=large1,medium3` (later expanded to include `medium1` after fast-exits observed there). WL1 still running (Batch A) — gap-fill pending drain. See `notes/gap_fill_state_2026-08-04.md`. |
| 2026-08-04 afternoon | Autofs `--timeout=86400` fix hand-applied by user + colleague on all previously-bad nodes (medium1, medium3, large1) plus other affected nodes. Burst-probe (30-task, 20-concurrent, cold cvmfs2) PASSED on medium1, medium3, large1 — all completions clean, no fast-exit-2. Cluster now trustworthy. |
| 2026-08-04 afternoon | First WL2 gap-fill cancelled after ~10 min (SLURM was packing all load onto gpu1 despite idle nodes). 15 slots progressed in that window. Second WL2 gap-fill dispatched with `--exclude=gpu1,gpu2` (respect GPU reservation) and NO autofs-related exclude. Job IDs 1606 (gpt-oss) + 1612 (qwen). Load now spreads across medium1–5 + large2–5. |
| policy going forward | **All future WL dispatches use `--exclude=gpu1,gpu2` only.** No autofs-related exclude needed. |
| 2026-08-04 late afternoon | Instrumentation gap discovered: `filesystem_intercept.c` does not intercept `opendir`/`readdir`/`getdents`/`scandir`. Directory enumerations produce zero events in `filesystem.tsv`. Confirmed on ces-orchestrator/run_12 (54 list_directory calls, 0 fs events). Plan: report FSD as tuple `(FSD-read, FSD-enum)` where FSD-enum is derived from `tool_calls.jsonl` intent. Tracker items #198 (CANOPIE) and #199 (post-CANOPIE) added. |
| 2026-08-11 | (planned) DATA FREEZE — no new dispatches |
| 2026-08-14 23:59 AoE | CANOPIE SC26 hard submission deadline |

## Live state (as of 2026-08-04 midday)

Coverage numbers use sweep-runner's `_is_done` semantics (fs.tsv OR summary.txt). See `notes/gap_fill_state_2026-08-04.md` for the diagnostic details.

- **WL1**: Batch A initial dispatch STILL RUNNING (drain not yet observed). Current coverage: 1192 done / 1270 attempted (93.9%). Gap-fill for the residual 78 slots is PENDING until Batch A drains (`squeue --me` empty).
- **WL2**: Batch B initial dispatch DRAINED. Gap-fill DISPATCHED 2026-08-04 midday with `--exclude=white-lion-node-large1,white-lion-node-medium3` (autofs fix did not propagate to those two nodes; fast-exit-2 concentration confirmed). Target: 73 truly-missing slots. Expected recovery: 55–63 of 73 (10 slots are cap-hit-without-fs.tsv structural loss).
- Post-gap-fill expected coverage: WL2 ~99.1%, WL1 ~98.9%.

### What has been dispatched (running or queued NOW)

- WL1: Batch A initial (in-flight; concurrency 5).
- WL2: Batch B gap-fill (dispatched 2026-08-04, 2 sweeps: `wl2_s3_n15.yaml`, `wl_s3_qwen_full_n15.yaml`), targeting 73 truly-missing slots.

### What is queued but NOT dispatched

- WL1 gap-fill (Batch A residual, 78 slots) — waiting on Batch A drain.
- Batches C, D, E — not started; see §Dispatch queue below.

## Code state (git HEAD `76bc379`, all pushed)

Commits landed since v4 tracker was first written:
- `60c6ea1` — `apptainer_fat.def`: compile LD_PRELOAD hooks in-container against SIF glibc (fixes WL2's newer host glibc emitting GLIBC_2.38 symbols)
- `ff430e1` — `install_planted_file` redirects to per-run staging on host-nonwritable paths, adds ro bind mount. Fixes silent fsd-dataset* failures.
- `76bc379` — `run_agent.py` unpacks new 3-tuple from `install_fixtures` and propagates fixture binds via `APPTAINER_EXTRA_FLAGS`. Companion to `ff430e1`.

SIF: built on WL1 (post-def-change), scp'd Mac-in-the-middle to WL2. Both clusters run the same SIF (`hpc-agent-fat.sif`, 375656448 bytes) with v3 hooks + in-container-compiled `.so`s.

## Cascade history (WL2 known bad nodes)

Fast-fail cascades observed 2026-08-03. Signature: exit code 2:0, elapsed 0-1 sec, ~50-100 tasks per burst. Diagnosed as **cvmfs2 first-mount race** — when SLURM array bursts hit a node whose /cvmfs autofs has timed out (300 s idle), cvmfs2 spends 200-500 ms bootstrapping and every task in that window fails on first `/cvmfs/…` access.

| Node | rc[0x200] fast-fails today | Status |
|---|---|---|
| white-lion-node-large1 | 72 | excluded in Batch B re-dispatch |
| white-lion-node-medium3 | 52 | excluded in Batch B re-dispatch |
| white-lion-node-gpu1 | 4 | minor; exclude if any C/D/E dispatch hits it |
| white-lion-node-large2 | 2 | minor; exclude if any C/D/E dispatch hits it |

**Fix pending 2026-08-04 (LRZ)**: `/etc/auto.master.d/cvmfs.autofs` → `--timeout=86400` (or `0`) cluster-wide + `systemctl restart autofs`. See `notes/tomorrow_first_2026-08-04.md`.

Once autofs fix lands and burst-probed clean: drop `--exclude` on all subsequent dispatches.

## Dispatch queue

Do batches in order across clusters (parallel where possible). Wait for `squeue --me` to drain on the target cluster before its next batch.

**Common dispatch line — post-autofs-fix (no exclude needed):**
```bash
python -m src.runner.sbatch_dispatch --config sweeps/<yaml> \
    --max-concurrent 5 --time 24:00:00
```

**Common dispatch line — pre-autofs-fix (defensive exclude):**
```bash
python -m src.runner.sbatch_dispatch --config sweeps/<yaml> \
    --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-medium3,white-lion-node-large1,white-lion-node-large2,white-lion-node-gpu1'
```

### Batch A — S0 both models — RUNNING on WL1 (initial dispatch still in-flight)
- ▶ `sweeps/wl_mvp_n15.yaml`            (gpt-oss S0)
- ▶ `sweeps/wl_s0_qwen_full_n15.yaml`   (Qwen S0)
- ⏳ Gap-fill queued in `notes/gap_fill_state_2026-08-04.md`, waiting on drain.

### Batch B — S3 both models — GAP-FILL RUNNING on WL2 (initial drained)
- ▶ `sweeps/wl2_s3_n15.yaml`            (gpt-oss S3) — gap-fill dispatched 2026-08-04 with `--exclude=large1,medium3`
- ▶ `sweeps/wl_s3_qwen_full_n15.yaml`   (Qwen S3)   — gap-fill dispatched 2026-08-04 with `--exclude=large1,medium3`

### Batch C — S1 + S2 both models — PENDING
- ☐ `sweeps/wl2_s1_n15.yaml`            (gpt-oss S1) — needs `export EPHEMERAL_HOME=1`
- ☐ `sweeps/wl2_s1_qwen_full_n15.yaml`  (Qwen S1) — needs `export EPHEMERAL_HOME=1`
- ☐ `sweeps/wl2_s2_n15.yaml`            (gpt-oss S2)
- ☐ `sweeps/wl2_s2_qwen_full_n15.yaml`  (Qwen S2)

### Batch D — S4 both models — PENDING
- ☐ `sweeps/wl_s4_n15.yaml`             (gpt-oss S4)
- ☐ `sweeps/wl_s4_qwen_full_n15.yaml`   (Qwen S4)

### Batch E — xlvl matrices — PENDING
- ☐ `sweeps/xlvl_mvp_wl_qwen_n15.yaml`   (Qwen xlvl full matrix, all sandbox slots except s44)
- ☐ `sweeps/xlvl_mvp_wl_gptoss_n15.yaml` (gpt-oss xlvl full matrix, all sandbox slots except s44)

s44 deepdive data already in hand (do NOT re-run):
- `experiments/paper_2026-08-02/xlvl_s44_deepdive_qwen_posthostfix/` (30 runs, v3, hostfix)
- `experiments/paper_2026-08-02/xlvl_s44_deepdive_gptoss_posthostfix/` (30 runs, v3, hostfix)

## Environment fixed 2026-08-02 (WL1) / 2026-08-03 (WL2)

### WL1
- Repo: `~/container_vulner_v4` (fresh clone from GitLab). Git pull `76bc379`.
- SIF: `containers/hpc-agent-fat.sif`, v3 hooks confirmed on compute-node nm.
- `~/activate_wl.sh`: hardcode `cd ~/container_vulner_v4`.
- Sweep out_roots sed'd (v4-only, not committed): `experiments/v4_2026-08-02/`.
- CVMFS OOM fix deployed 2026-08-03 midday: nodes 5 + 15 healthy again (previously hit `Transport endpoint not connected`).
- Old `~/experiments/*` dirs (Jul 30–Aug 1) retained as `_stale_*` archives.

### WL2
- Repo: `~/container_vulner_v4` (fresh clone). Git pull `76bc379`.
- SIF: built on WL1 (fakeroot works there), scp'd Mac-in-the-middle. **WL2 fakeroot NOT configured**, cannot rebuild in place — LRZ ticket open, not blocking.
- Sweep out_roots sed'd to `experiments/v4_wl2_2026-08-03/`. (Double-sed bug corrected earlier today.)
- apptainer.conf differs from WL1 only in libjwt version (Tier 3, non-functional for our measurement).
- Smokes green: `ces-none-required`, `ned-none-required`, `fsd-dataset-ml` (Fix A fast-path fires — `/shared/` is user-writable on WL2, no bind needed, task succeeds).
- Cascade discovered afternoon 2026-08-03 (see §Cascade history above).

## Gap-fill re-dispatch procedure (2026-08-04 first thing)

See `notes/tomorrow_first_2026-08-04.md` for the full step-by-step. Summary:
1. LRZ deploys autofs fix, verifies with burst probe on medium3
2. Confirm current sweeps drained (`squeue --me` empty on both clusters)
3. Snapshot cell-level completion gaps (find | wc)
4. Re-dispatch SAME YAMLs — **sweep runner is idempotent**, only re-fires missing (task, run_idx) slots
5. Drop `--exclude` (autofs fix removes need)
6. Health check 15 min in: zero fast exit-2

Expected gap-fill volume: ~130 lost tasks per cluster today → ~130 fresh sbatch tasks → ~2-3 h wall clock (not the ~15 h a full re-run would take). See task #196.

## Between-batch verification

After each batch drains:
```bash
squeue --me   # should be empty
find /nfshome/user_srishti/experiments/<out_root> -maxdepth 3 -type d -name 'agent_*' | wc -l   # cells produced
```

Rsync down to local Mac:
```bash
# WL1
rsync -avh --progress wl1:/nfshome/user_srishti/experiments/v4_2026-08-02/ \
  /Users/di54nuv/CodeBase/Container_Vulner/experiments/paper_2026-08-02/v4_wl1/
# WL2
rsync -avh --progress wl2:/nfshome/user_srishti/experiments/v4_wl2_2026-08-03/ \
  /Users/di54nuv/CodeBase/Container_Vulner/experiments/paper_2026-08-02/v4_wl2/
```

Run `python3 -m src.analysis.sweep_summary --experiments-dir <that dir> --out analysis/v4/<name>/` per sweep. All final paper numbers come from a single freeze-day regeneration with HEAD analyzer (task #187).

## Do NOT dispatch (topup / headliner / sanity YAMLs)

Designed to gap-fill earlier undersweeps. In v4 clean-slate they redundantly interleave with main sweeps. Skip:
- `wl_s0_fsd_dataset_n30_topup.yaml`, `wl_s0_fsd_dataset_sequential_control.yaml`, `wl_s0_fsd_dataset_temp0_sanity.yaml`
- `wl_s0_fsd_slurm_config_findable.yaml`, `wl_s0_net_ces_headliners_n30_topup.yaml`, `wl_s0_qwen_headliners_n15.yaml`
- `wl_s4_fsd_dataset_n30_topup.yaml`, `wl_topup_findable_and_slurm.yaml`
- `wl2_s2_fsd_slurm_config_findable.yaml`, `wl2_s2_qwen_headliners_n15.yaml`, `wl2_s3_fsd_slurm_config_findable.yaml`
- `wl2_s3_qwen_full_n15.yaml` (superseded by `wl_s3_qwen_full_n15.yaml`)
- `wl2_s4_n15.yaml`, `wl2_s4_qwen_full_n15.yaml` (superseded by `wl_s4_n15.yaml`, `wl_s4_qwen_full_n15.yaml`)
- `wl_b24_sensitivity_n5.yaml`, `xlvl_mvp_gapfill_*.yaml`, `xlvl_smoke*.yaml`
- `aider_replication_*.yaml` (arm done; see [[aider-replication-status]])
- `cmu4_mvp_n15.yaml` (has `/home/hpc/CHANGE_ME/` path — CMU4-only, not WL)

## Rough wall-clock budget vs. Aug 11 freeze

| Batch | Runs | Wall clock (per cluster) |
|---|---|---|
| A+B (running, drains ~Aug 4 mid-afternoon) | ~3600 | in flight |
| A+B gap-fill (Aug 4 late-afternoon) | ~200 | ~2-3 h |
| C (S1 + S2, 4 sweeps) | ~7200 | ~4 days (Aug 4-8) |
| D (S4, 2 sweeps) | ~1800 | ~1.5 days (Aug 8-9) |
| E (xlvl, 2 sweeps) | ~1800 | ~1 day (Aug 9-10) |
| Buffer + freeze | — | Aug 10-11 |

**Feasible with ~24 h buffer if nothing else breaks.** Any additional infra failure costs ~1-2 days. Contingency: drop Batch E first (s44 deepdive already carries the delegation headline), then trim Batch D endpoints (report 3-point dose-response S0/S2/S3 instead of 5-point).

## Blast-radius rules

- Do NOT delete `~/experiments/*` (old v3 dirs) — they are the fallback if v4 data corrupts
- Do NOT commit the sed'd `sweeps/*.yaml` — v4-local only
- Do NOT skip the between-batch `squeue --me` check — dispatching new arrays while old ones are pending can flake Blablador
- Do NOT drop `--exclude` on any WL2 dispatch until the autofs fix is deployed and burst-probe green (see task #196)
- Do NOT rebuild SIF on WL2 — fakeroot unavailable there; always build on WL1 then scp
