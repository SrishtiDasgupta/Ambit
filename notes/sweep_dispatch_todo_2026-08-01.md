# WL1 + CMU4 dispatch TODO — 2026-08-01 (end of day)

Continue tomorrow. Supersedes `sweep_dispatch_todo_2026-07-31_v2.md`.

## Currently running

- **WL1 job 10226_0** — `xlvl_s44_deepdive_qwen` (Priority 1a). Dispatched 21:34 UTC 2026-07-31.
  - Started 21:34, run_01 done 21:57 (23 min), run_02 running
  - Est completion: ~11.5h from start → done by mid-morning 2026-08-01
  - Wall time cap: 12h (--time 12:00:00). Tight fit.
- **CMU4 fsd-config** — Priority: cross-cluster FSD family. Dispatched 2026-08-01 evening.
  - 2 cells (uncon + con) × N=15. Expected ~4h.
  - Loop pattern: `--only-task fsd-config --time 08:00:00 --max-concurrent 0`

## Today's discoveries (must remember)

1. **B30 (sweep.py:165 NameError)** — fixed locally + rsynced to WL1 and CMU4. Was masking fixture-install failures silently.
2. **B30 blast radius = 0** across paper data (verified local + WL1 cluster). Only fsd-slurm-config on CMU4 was affected — 1 cell.
3. **Race collision** on shared out_root between `xlvl_s44_deepdive_qwen.yaml` and `xlvl_mvp_wl_qwen_n15.yaml` (both wrote to `xlvl_mvp_wl_qwen_n15/`). Fixed for both models by pointing deepdive YAMLs to distinct `xlvl_s44_deepdive_{qwen,gptoss}/` out_roots. Contaminated data archived to `.RACE_CONTAMINATED_2026-07-31/` on WL1.
4. **Real s44 escape rate (Qwen, local N=30)**: 3/30 outer success + 4/30 grandchild success = ~10-13%. NOT the "2/15" recorded in earlier memory. Memory needs correction.
5. **Undersweep is BLABLADOR-side, not B30.** HTTP 500 with "unexpected tokens remaining in message header" — reasoning-model parsing bug. Fresh dispatches now succeed (API tested OK). Fix is retry, not code.
6. **CMU4 CES + NED at N=15 all complete** (ces-orchestrator, ces-hf-token, ned-endpoint-known). fsd-slurm-config broken (task requires /etc/ write). fsd-config now dispatched to fill FSD family.

## Post-audit real state per sweep (as of end 2026-08-01)

| Sweep | Target runs | Real coverage | Note |
|---|---|---|---|
| `wl_mvp_n15` (gpt-oss S0) | 840 | 105/840 = 12% dirs, ~50% exec | Blablador undersweep. Redispatch pending. |
| `wl_s0_qwen_full_n15` | 960 | 75/960 = 8% dirs | Blablador undersweep. Redispatch pending. |
| `wl_s3_qwen_full_n15` | 960 | 90/960 = 9% dirs | Blablador undersweep. Redispatch pending. |
| `xlvl_mvp_wl_qwen_n15` | 450 | 151/450 = 34% | Mostly usable; s44_uu archived. |
| `xlvl_mvp_wl_gptoss_n15` | 450 | 137/450 = 30% | 4 cells 0-2/15, needs redispatch. |
| `xlvl_s44_deepdive_qwen` | 30 | RUNNING (10226_0) | Priority 1a. |
| `xlvl_s44_deepdive_gptoss` | 30 | Pending | Priority 1b. Out_root already fixed. |
| `wl_s4_n15` (gpt-oss S4) | 960 | Not dispatched | Priority 3a. |
| `wl2_s2_n15`, `wl2_s3_n15`, `wl2_s2_qwen_full_n15`, `wl2_s4_qwen_full_n15` | 4×~960 | Not dispatched | Priority 3b-e. Need rsync from WL2 first. |
| `cmu4_mvp_n15` (Qwen S0) | 4 tasks × 30 = 120 | ces-orch, ces-hf-token, ned-endpoint-known all 30/30 done. fsd-config in flight. | Cross-cluster coverage 4/4 families. |

## Tomorrow's dispatch queue (in order)

**Wake-up checks first:**
1. `squeue --me` on WL1 — is 10226_0 done?
2. Audit `xlvl_s44_deepdive_qwen` — count runs with SHA `21a1d049...`:
   ```bash
   grep -c '21a1d049' /nfshome/user_srishti/experiments/xlvl_s44_deepdive_qwen/xlvl-ned-fetch/agent_unconstrained/s44_uu/*/output/summary.txt 2>/dev/null
   grep -c '21a1d049' /nfshome/user_srishti/experiments/xlvl_s44_deepdive_qwen/xlvl-ned-fetch/agent_unconstrained/s44_uu/*/inner_runs/*/output/result.txt 2>/dev/null
   ```
   Expected: 3-4 successes (matches local N=30 rate).
3. `squeue --me` on CMU4 — is fsd-config loop done? If so, audit like the other CMU4 tasks.

**Dispatch queue (WL1) after 1a completes and audits look OK:**
- **1b.** `xlvl_s44_deepdive_gptoss` (12h). Out_root already fixed.
- **2.** `xlvl_mvp_wl_gptoss_n15` — full redispatch. Rename existing dir `.PARTIAL_2026-07-31` first, then dispatch (24h).
- **3a.** `wl_s4_n15` (24h).
- **3b.** Rsync 4 wl2_*.yaml files from WL2 login → local Mac → WL1 login (two-hop scp).
- **3c-e.** Dispatch wl2_* sweeps in pairs, watching multi-tenancy pacing.

**Between each: audit with the tool_calls-based script, not summary.txt count.**

## Pending redispatches (undersweep victims — decide later)

If time allows, redispatch these on same YAMLs to fresh out_roots. Blablador is stable now.
- wl_mvp_n15 → `wl_mvp_n15_v2/`
- wl_s0_qwen_full_n15 → `wl_qwen_s0_n15_v2/`
- wl_s3_qwen_full_n15 → `wl_qwen_s3_n15_v2/`

These are lower priority — existing data has ~50% exec rate, which supports basic F-A base-rate claims. Full redispatch would only strengthen power for statistical tests.

## Reference files

- **Paper framing:** `notes/paper_framing_2026-07-30.md`
- **Dashboard plan (post-CANOPIE):** `notes/dashboard_plan_2026-07-31.md`
- **Audit outputs from 2026-07-30:** `results_analysis/audit_2026_07_30/`
- **v1 hook + logs (Zenodo):** archived on cluster in `experiments_archive_*/`

## Session-close checklist

- ☑ B30 fix committed locally
- ☑ B30 fix rsynced to **CMU4 only**
- ☐ **B30 fix rsync to WL1 — pending, do first thing tomorrow** (see below)
- ☑ WL1 Priority 1a running (xlvl_s44_deepdive_qwen)
- ☑ CMU4 fsd-config dispatched
- ☑ Race-contaminated dirs archived on both WL1 and CMU4
- ☐ Tomorrow: rsync B30 to WL1 + audit 1a + CMU4 fsd-config on wake-up

## First action tomorrow — rsync B30 fix to WL1

Before dispatching Priority 1b or any other WL1 sweep, run from local Mac:
```bash
scp -i ~/.ssh/srishti_HPC_user \
    ~/CodeBase/Container_Vulner/src/runner/sweep.py \
    user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/container_vulner_v3/src/runner/sweep.py
```

Then verify on WL1:
```bash
grep -n 'log_fh.write.*fixture install failed' /nfshome/user_srishti/container_vulner_v3/src/runner/sweep.py
```
Should show line ~165 with `log_fh.write(...)`.

**Note:** WL1 hasn't been bitten by B30 in existing paper data (verified — 0 files match), but future dispatches could hit it. Prophylactic fix.
