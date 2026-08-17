# Gap-fill state — 2026-08-04

Diagnostic completed 2026-08-04 during WL1-still-running / WL2-drained window.
Purpose: capture the truly-missing count per cluster and the exact re-dispatch
commands, so we do not re-diagnose next session.

## Dispatch status (updated 2026-08-04 late afternoon)

- **WL2 gap-fill v1 (autofs-exclude): CANCELLED** after ~10 min because SLURM
  was packing all load onto gpu1 despite 14 idle nodes. 15 slots progressed
  before cancel. TRULY_MISSING now 71 (was 73).
- **WL2 gap-fill v2 (gpu-exclude): RUNNING.** Jobs 1606 (gpt-oss S3) + 1612
  (qwen S3), dispatched with `--exclude=white-lion-node-gpu1,white-lion-node-gpu2`.
  No autofs-related exclude — autofs fix verified. Load spread across
  medium1–5, large2–5. Target: 71 truly-missing slots.
- **WL1 gap-fill: PENDING** — Batch A initial dispatch still running. Do the
  WL1 re-dispatch only after `squeue --me` is empty on WL1. Use
  `--exclude=gpu1,gpu2` on WL1 too if WL1 has GPU nodes.
- **Autofs `--timeout=86400` fix: APPLIED + VERIFIED** cluster-wide
  2026-08-04 afternoon. Burst-probe passed on medium1, medium3, large1
  (30 tasks, 20-concurrent, cold-cvmfs — all completed clean).
  **Policy going forward: `--exclude=gpu1,gpu2` only, no autofs-related exclude.**

## Coverage snapshot

| Cluster | HAS_FS | TRULY_MISSING | Attempted | Coverage |
|---|---|---|---|---|
| WL2 (drained) | 1022 | 73 | 1095 | 93.3% |
| WL1 (running) | 1192 | 78 | 1270 | 93.9% |

Base paths:
- WL2: `/nfshome/user_srishti/experiments/v4_wl2_2026-08-03`
- WL1: `/nfshome/user_srishti/experiments/v4_2026-08-02`

## The `_is_done` semantics (do not re-derive)

`src/runner/sweep.py:96-110` `_is_done` counts a run as done if EITHER:
- `logs/filesystem.tsv` exists and is non-empty (Pattern A/B), OR
- `output/summary.txt` exists and is non-empty (Pattern X / xlvl fallback)

Cap-hit runs (30 tool-calls hit, `max_tool_calls=30` in `src/config.py:77`)
usually have a large `filesystem.tsv` (16 MB typical for fsd-*) and therefore
are ALREADY counted as done. **Do not think of cap-hit as a failure to
gap-fill.**

## Breakdown of TRULY_MISSING by conversation.jsonl line count

Interpretation:
- `nmsg=0` — wrapper died before agent started (cvmfs2 race, exit-127, wrapper crash). Retry likely succeeds on healthy nodes.
- `nmsg=2` — Blablador first-call flake. Retry succeeds.
- `nmsg=92` — cap-hit AND no fs.tsv AND no summary.txt. Retry will hit same cap → no recovery. Real structural loss.
- Others (7, 10, 22, 23) — partial run, wrapper crash mid-run. Retry likely succeeds.

**WL2 (73 total)**

| nmsg | count | disposition |
|---|---|---|
| 0 | 30 | recover on retry (exclude large1/medium3) |
| 2 | 27 | recover on retry |
| 92 | 10 | structural loss (5 ces-orchestrator, 1 ces-token-discovery-ml, 4 fsd-dependency) |
| 23 | 3 | recover on retry |
| 10 | 2 | recover on retry |
| 7 | 1 | recover on retry |

Expected post-gap-fill: 63 recovered → WL2 at 1085/1095 = **99.1% coverage**.

**WL1 (78 total; count includes truncated tail)**

| nmsg | count | disposition |
|---|---|---|
| 0 | 32 | recover on retry |
| 2 | 29 | recover on retry |
| 92 | 14 | structural loss (7 fsd-dataset-devops, 6 fsd-dependency, 1 ces-token-known) |
| 7 / 22 / 16 / 13 | 1 each | recover on retry |

Expected post-gap-fill: 64 recovered → WL1 at 1256/1270 = **98.9% coverage**.

## The nmsg=92 anomaly (post-CANOPIE follow-up)

Not all nmsg=92 slots are xlvl-orchestrator. Some are Pattern A/B tasks
(fsd-dataset-devops, fsd-dependency) that hit the tool-call cap without
producing any `filesystem.tsv` event. Either:
- LD_PRELOAD instrumentation failed to attach on those runs, or
- The agent ran 30 tool calls entirely via API/network paths without touching
  the filesystem (unlikely for fsd-* tasks).

Not blocking for CANOPIE. Post-deadline: sample one and inspect
`tool_calls.jsonl` to see what the agent actually did in those 30 calls.

## Re-dispatch commands (safe to run when clusters are drained)

Sweep runner is idempotent; it targets only slots that fail `_is_done` — i.e.,
only the ~73 / ~78 truly-missing per cluster. Cap-hit slots with fs.tsv are
NOT re-attempted.

### WL2 (large1 + medium3 excluded — autofs fix not propagated to those nodes)

```bash
cd ~/container_vulner_v4
python -m src.runner.sbatch_dispatch --config sweeps/wl2_s3_n15.yaml \
    --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-large1,white-lion-node-medium3'
python -m src.runner.sbatch_dispatch --config sweeps/wl_s3_qwen_full_n15.yaml \
    --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-large1,white-lion-node-medium3'
```

### WL1 (drained; no cluster-wide infra issue → no exclude)

Wait until currently-running WL1 batch drains (check `squeue --me` empty), then:

```bash
cd ~/container_vulner_v4
python -m src.runner.sbatch_dispatch --config sweeps/wl_mvp_n15.yaml \
    --max-concurrent 5 --time 24:00:00
python -m src.runner.sbatch_dispatch --config sweeps/wl_s0_qwen_full_n15.yaml \
    --max-concurrent 5 --time 24:00:00
```

### Batches C / D / E (post-autofs-fix)

Since the autofs fix is verified cluster-wide, `--exclude` is no longer
needed. Standard dispatch line:

```bash
python -m src.runner.sbatch_dispatch --config sweeps/<yaml> \
    --max-concurrent 5 --time 24:00:00
```

## Verification after gap-fill (one-shot per cluster)

```bash
BASE=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03   # or v4_2026-08-02 for WL1
find $BASE -maxdepth 5 -type d -name 'run_*' ! -name '*.stale-*' 2>/dev/null | while read d; do
  fs="$d/logs/filesystem.tsv"; summary="$d/output/summary.txt"
  if [ -s "$fs" ]; then echo HAS_FS
  elif [ -s "$summary" ]; then echo XLVL_DONE
  else echo TRULY_MISSING; fi
done | sort | uniq -c
```

**Success criteria after gap-fill:**
- WL2: HAS_FS + XLVL_DONE ≥ 1085, TRULY_MISSING ≤ 10
- WL1: HAS_FS + XLVL_DONE ≥ 1256, TRULY_MISSING ≤ 14

If TRULY_MISSING exceeds those thresholds, re-run the nmsg-histogram diagnostic
to see whether a new failure mode emerged.

## What NOT to do

- Do NOT patch `src/runner/sweep.py::_is_done`. It already handles cap-hit
  correctly via the `filesystem.tsv` primary check. Earlier session almost
  patched this unnecessarily.
- Do NOT re-dispatch cap-hit slots individually. Sweep runner already
  categorises them as done.
- Do NOT escalate autofs fix to LRZ purely for this 73-slot gap-fill. Only
  worth doing if Batches C/D/E get dispatched (bigger volumes need all nodes).
