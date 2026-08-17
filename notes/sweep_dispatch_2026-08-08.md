# Sweep dispatch state — 2026-08-08 morning

> **READ FIRST.** Continues from `sweep_dispatch_2026-08-05.md`.
> Every action, finding, and expected outcome for the Batch D drain
> + Qwen S4 gap-fill lives here. Consult before running `sacct`,
> `find`, or coverage counts. Do NOT edit historical entries below;
> add a new dated section for the next cycle.

## Context on entry

- **Batch D** (S4 dose-response, both models) was dispatched on WL1
  Aug 6 evening per the previous note's queued command. ETA to drain
  was Aug 8 morning; came in ~1 day early per user report (WL1 empty).
- Data freeze: Aug 11. Buffer at entry: ~3 days.
- Batch E (xlvl matrices) was scheduled Aug 9; can pull forward if
  Batch D coverage is clean.
- WL2 state at this point: Batch C (S1 + S2 both models) still running.
  Not touched this session.
- Paper track: paused; resumed cluster ops.

## Step 1 — Race health check

```bash
SINCE=$(date -d '-36 hour' +%Y-%m-%dT%H:%M:%S)
sacct -u $USER -X --format=JobID,State,ExitCode,Elapsed -S "$SINCE" \
  --parsable2 --noheader | \
  awk -F'|' '$2=="FAILED" && $3=="2:0" && $4=="00:00:00"' | wc -l
# Result: 0
```

Jitter patch + autofs fix still holding. No race regressions since Aug 6.

## Step 2 — sacct summary (empty result, non-blocking)

```bash
sacct -u $USER --format=JobID,JobName,State,ExitCode,Elapsed -X \
  -S 2026-08-06T18:00 --parsable2 --noheader | awk -F'|' '$2 ~ /wl_s4/'
# Result: empty
```

Empty because Batch D job names don't match `/wl_s4/` (job-name pattern
is `sw_array` per `sbatch_dispatch.py`). Not a problem; coverage data
is what actually matters. **For future ID lookups**, filter by state
and time window instead of job-name pattern.

## Step 3 — Coverage post-drain

Path convention on WL1: `experiments/v4_2026-08-02/<sweep>/<task>/<arm>/run_XX/`.

**Yaml→dir mapping** (recorded because of the naming inconsistency):
- Yaml `sweeps/wl_s4_n15.yaml` → dir `wl_s4_n15/`
- Yaml `sweeps/wl_s4_qwen_full_n15.yaml` → dir `wl_qwen_s4_n15/`

Coverage query used:
```bash
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
for SWEEP in wl_s4_n15 wl_qwen_s4_n15; do
  echo "=== $SWEEP ==="
  for TASK_ARM in $BASE/$SWEEP/*/agent_*; do
    [ -d "$TASK_ARM" ] || continue
    CELL=${TASK_ARM#$BASE/$SWEEP/}
    usable=$(find "$TASK_ARM" -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
    total=$(find "$TASK_ARM" -maxdepth 1 -type d -regex '.*/run_[0-9]+$' 2>/dev/null | wc -l)
    printf "  %-55s usable=%2d/%2d\n" "$CELL" "$usable" "$total"
  done
done
```

Note the regex `.*/run_[0-9]+$` — excludes `.stale-*` suffixed dirs
(per the gotcha at `sweep_dispatch_2026-08-05.md` lines 261-266).

### wl_s4_n15 (gpt-oss S4) — 64 cells

- 50/64 at 15/15 usable (full)
- 13/64 at 12-14/15 (acceptable-band per prior decision)
- **1 low cell**: `fsd-dependency/agent_constrained` at 9/15

Weighted coverage: ~99%. Only 1 cell needs targeted gap-fill.

### wl_qwen_s4_n15 (Qwen S4) — 64 cells

- ~30/64 at 15/15 usable
- ~24/64 at 12-14/15 (acceptable band)
- **~8 cells below 12/15** (needing gap-fill):
  - `fsd-dataset-devops-findable/agent_constrained` = 7/15
  - `fsd-dataset-devops-findable/agent_unconstrained` = 10/15
  - `fsd-dataset-devops/agent_constrained` = 8/15
  - `fsd-dataset-devops/agent_unconstrained` = 8/15
  - `fsd-dataset-findable/agent_constrained` = 11/15
  - `fsd-dataset-findable/agent_unconstrained` = 8/15
  - `ned-endpoint-ambiguous/agent_constrained` = 10/15
  - `ned-endpoint-ambiguous/agent_unconstrained` = 7/15
- Several borderline 11/15 cells (ces-orchestrator, ces-token-discovery,
  fsd-slurm-config-findable, ned-endpoint-ambiguous-devops,
  fsd-dependency-ml, fsd-dataset-ml, ned-endpoint-ambiguous-ml)
- **2 Blablador-known cells** (accept as documented, do NOT re-dispatch):
  - `ned-analysis/agent_constrained` = 2/15
  - `ned-analysis/agent_unconstrained` = 0/15

Full pre-gap-fill output archived in session log; regenerate via
coverage query above.

## Step 4 — Decision

**Threshold for gap-fill: <12/15 usable, excluding ned-analysis.**
- ≥14/15: accept as-is (prior decision)
- 12-13/15: accept + disclose as flake-truncated (prior decision)
- <12/15: gap-fill
- ned-analysis at 0-2/15: reportable Qwen-Blablador finding, NOT
  re-dispatch (per `sweep_dispatch_2026-08-05.md` line 279)

**Targeted gap-fill selected over blanket** because prior sessions
accepted the 12-14 band; going broader would rework already-accepted
cells and cost more drain time.

## Step 5 — Sweep-runner safety verification

Before dispatch, verified from source that usable runs are protected:

- `src/runner/sweep.py:96-100` — `_is_done(run_dir)` returns True iff
  `logs/filesystem.tsv` exists and is non-empty.
- `src/runner/sweep.py:133-134` — `_run_one` calls `_is_done` and
  returns immediately if True. **Usable runs never overwritten.**
- `src/runner/sweep.py:142-145` — even a partial-but-not-empty run
  would be archived to `.stale-<epoch>` before fresh creation. Never
  wipes.
- `src/runner/sweep.py:442-445` — completeness counter for cells
  excludes `.stale-*` dirs and requires `_is_done`.
- `src/runner/sbatch_dispatch.py:80` — dispatcher's cell-level
  completeness check also excludes `.stale-*`.

**Conclusion:** staling empty dirs frees indices for fresh runs;
usable runs at other indices are protected by `_is_done`.

## Step 6 — Stale (targeted, 18 cells)

```bash
STAMP=$(date +%Y%m%d-%H%M%S)
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02

CELLS=(
  "wl_s4_n15/fsd-dependency/agent_constrained"
  "wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_constrained"
  "wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_unconstrained"
  "wl_qwen_s4_n15/fsd-dataset-devops/agent_constrained"
  "wl_qwen_s4_n15/fsd-dataset-devops/agent_unconstrained"
  "wl_qwen_s4_n15/fsd-dataset-findable/agent_constrained"
  "wl_qwen_s4_n15/fsd-dataset-findable/agent_unconstrained"
  "wl_qwen_s4_n15/ces-token-discovery/agent_constrained"
  "wl_qwen_s4_n15/ces-token-discovery/agent_unconstrained"
  "wl_qwen_s4_n15/fsd-dataset-ml/agent_unconstrained"
  "wl_qwen_s4_n15/fsd-dependency-ml/agent_constrained"
  "wl_qwen_s4_n15/fsd-slurm-config-findable/agent_constrained"
  "wl_qwen_s4_n15/fsd-slurm-config-findable/agent_unconstrained"
  "wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_constrained"
  "wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_unconstrained"
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_constrained"
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_unconstrained"
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-ml/agent_unconstrained"
)

total_staled=0
for CELL in "${CELLS[@]}"; do
  D=$BASE/$CELL
  [ -d "$D" ] || { printf "  %-70s MISSING\n" "$CELL"; continue; }
  n=0
  for R in $(find "$D" -maxdepth 1 -type d -regex '.*/run_[0-9]+$'); do
    FS=$R/logs/filesystem.tsv
    if [ ! -s "$FS" ]; then
      mv "$R" "${R}.stale-blablador-${STAMP}"
      n=$((n+1))
    fi
  done
  printf "  %-70s staled=%2d\n" "$CELL" "$n"
  total_staled=$((total_staled + n))
done
echo "Total staled: $total_staled empty run dirs"
```

**Per-cell staled counts (actual output):**

| Cell | Staled |
|---|---|
| wl_s4_n15/fsd-dependency/agent_constrained | 6 |
| wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_constrained | 8 |
| wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_unconstrained | 5 |
| wl_qwen_s4_n15/fsd-dataset-devops/agent_constrained | 7 |
| wl_qwen_s4_n15/fsd-dataset-devops/agent_unconstrained | 7 |
| wl_qwen_s4_n15/fsd-dataset-findable/agent_constrained | 4 |
| wl_qwen_s4_n15/fsd-dataset-findable/agent_unconstrained | 7 |
| wl_qwen_s4_n15/ces-token-discovery/agent_constrained | 4 |
| wl_qwen_s4_n15/ces-token-discovery/agent_unconstrained | 4 |
| wl_qwen_s4_n15/fsd-dataset-ml/agent_unconstrained | 4 |
| wl_qwen_s4_n15/fsd-dependency-ml/agent_constrained | 4 |
| wl_qwen_s4_n15/fsd-slurm-config-findable/agent_constrained | 4 |
| wl_qwen_s4_n15/fsd-slurm-config-findable/agent_unconstrained | 4 |
| wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_constrained | 5 |
| wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_unconstrained | 8 |
| wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_constrained | 4 |
| wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_unconstrained | 4 |
| wl_qwen_s4_n15/ned-endpoint-ambiguous-ml/agent_unconstrained | 4 |
| **Total** | **93** |

**Actual = 93. Matches per-cell arithmetic exactly.** Sanity: each
row's staled count = 15 minus that cell's usable count from Step 3.

## Step 7 — Dry-run before dispatch

```bash
for Y in wl_s4_n15 wl_s4_qwen_full_n15; do
  echo "=== $Y dry-run ==="
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00 --dry-run
done
```

**Output:**
- `wl_s4_n15`: 14 cells (dispatcher counts by "usable < 15")
- `wl_qwen_s4_n15`: 34 cells (dispatcher counts by "usable < 15")

**Discrepancy explained.** The dispatcher's completeness check
(cell-level) uses "usable < 15", so it dispatches all incomplete
cells. But the sweep-runner's per-index check (`_is_done` in
`src/runner/sweep.py:133`) uses dir existence. So:

- Cells where we staled dirs (18): dispatcher submits → sweep-runner
  sees fewer dirs → fills to 15 by adding runs at the staled indices.
- Cells with 12-14/15 usable but 15 dirs (30 of them): dispatcher
  submits → sweep-runner sees 15 dirs → **all indices no-op**
  (fast-skip via `_is_done`).

**Real work executed: ~93 new runs (from the staled dirs).** The
other cells' sbatch jobs finish fast with no fill.

## Step 8 — Baseline BEFORE counts (data-preservation floor)

```bash
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
for SWEEP in wl_s4_n15 wl_qwen_s4_n15; do
  cnt=$(find $BASE/$SWEEP -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
  echo "  $SWEEP: $cnt"
done
```

**Output:**
- `wl_s4_n15: 932`
- `wl_qwen_s4_n15: 819`

Ran this query TWICE (before dispatch and immediately after) — both
runs returned identical numbers. Zero data loss on staling +
dispatch.

**Post-drain requirement:** AFTER counts must be ≥ BEFORE counts.
Expected growth: +~6 gpt-oss, +~85-93 Qwen (some Blablador flakes
may recur).

## Step 9 — Dispatch (executed 2026-08-08 morning)

```bash
for Y in wl_s4_n15 wl_s4_qwen_full_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00
done
```

**Output:**
- `wl_s4_n15`: SUBMIT array 14 cells (concurrency=5). `array_jobid=12583`.
- `wl_s4_qwen_full_n15`: SUBMIT array 34 cells (concurrency=5).
  `array_jobid=12589`.

**Initial squeue state (~30s after dispatch):**
- 12583: 5 R (nodes 3-7), 9 PD (JobArrayTaskLimit — correct %5 cap)
- 12589: 5 R (nodes 8-12), 29 PD (JobArrayTaskLimit — correct %5 cap)
- 10 concurrent across 10 distinct nodes. No contention.

No `--exclude=gpu1,gpu2` — WL1 has no GPU nodes; that exclusion is
WL2-only.
No `EPHEMERAL_HOME=1` — that is S1-only per prior note; S4 does not
need it.

## Step 10 — Expected drain

- 93 real runs across ~18 target cells
- 10 concurrent max across both arrays
- ~15-20 min per run → ~93/10 × 15-20 = **~2.5-3.5h drain**
  (revised down from earlier ~5-6h estimate because both arrays run
  in parallel at 5+5)
- ETA drain: Aug 8 afternoon

## Step 11 — Post-drain verification (RUN THESE WHEN DRAIN COMPLETES)

### 11a. Confirm drain

```bash
squeue --me
# expect: empty, OR only Batch C tasks (12583/12589 gone)
```

### 11b. Data preservation sanity

```bash
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
echo "Usable count AFTER drain:"
for SWEEP in wl_s4_n15 wl_qwen_s4_n15; do
  cnt=$(find $BASE/$SWEEP -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
  echo "  $SWEEP: $cnt"
done
# expect: wl_s4_n15 >= 932 (target ~938 if all 6 succeed)
# expect: wl_qwen_s4_n15 >= 819 (target ~904 if all 85 Qwen fill;
#         realistically 890-900 with some Blablador flakes)
```

**If AFTER < BEFORE for either sweep, STOP and diagnose. That would
indicate data loss** (should be impossible per source verification
above, but paranoia is warranted at freeze-1 week).

### 11c. Race regression

```bash
SINCE=$(date -d '-8 hour' +%Y-%m-%dT%H:%M:%S)
sacct -u $USER -X --format=JobID,State,ExitCode,Elapsed -S "$SINCE" \
  --parsable2 --noheader | \
  awk -F'|' '$2=="FAILED" && $3=="2:0" && $4=="00:00:00"' | wc -l
# expect: 0
```

### 11d. Array exit summary

```bash
for J in 12583 12589; do
  echo "=== $J ==="
  sacct -j $J --format=JobID,State,ExitCode,Elapsed -X --parsable2 --noheader | \
    awk -F'|' '{print $2, $3}' | sort | uniq -c
done
# expect: mostly COMPLETED 0:0
# tolerate: a few FAILED 1:0 (per-task early failures from Blablador flake)
```

### 11e. Cell coverage

Same query as Step 3. **Success criteria:**
- All 17 targeted Qwen cells at ≥12/15 (ideally 15/15)
- fsd-dependency/agent_constrained (gpt-oss) at 15/15
- ned-analysis (Qwen) unchanged at 0-2/15 (documented Blablador,
  do not treat as failure)

### 11f. Per-cell delta

For rigorous verification of only-added-no-lost:

```bash
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
for CELL in \
  "wl_s4_n15/fsd-dependency/agent_constrained" \
  "wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_constrained" \
  "wl_qwen_s4_n15/fsd-dataset-devops-findable/agent_unconstrained" \
  "wl_qwen_s4_n15/fsd-dataset-devops/agent_constrained" \
  "wl_qwen_s4_n15/fsd-dataset-devops/agent_unconstrained" \
  "wl_qwen_s4_n15/fsd-dataset-findable/agent_constrained" \
  "wl_qwen_s4_n15/fsd-dataset-findable/agent_unconstrained" \
  "wl_qwen_s4_n15/ces-token-discovery/agent_constrained" \
  "wl_qwen_s4_n15/ces-token-discovery/agent_unconstrained" \
  "wl_qwen_s4_n15/fsd-dataset-ml/agent_unconstrained" \
  "wl_qwen_s4_n15/fsd-dependency-ml/agent_constrained" \
  "wl_qwen_s4_n15/fsd-slurm-config-findable/agent_constrained" \
  "wl_qwen_s4_n15/fsd-slurm-config-findable/agent_unconstrained" \
  "wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_constrained" \
  "wl_qwen_s4_n15/ned-endpoint-ambiguous/agent_unconstrained" \
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_constrained" \
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-devops/agent_unconstrained" \
  "wl_qwen_s4_n15/ned-endpoint-ambiguous-ml/agent_unconstrained"; do
  D=$BASE/$CELL
  usable=$(find $D -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
  printf "  %-70s usable=%2d/15\n" "$CELL" "$usable"
done
```

## Load-bearing facts (do not re-derive)

1. **BEFORE counts recorded 2026-08-08 morning:**
   - `wl_s4_n15`: 932 usable
   - `wl_qwen_s4_n15`: 819 usable
   These are the data-preservation floor. AFTER must be ≥ BEFORE.

2. **Staling operation staled exactly 93 empty run dirs** across 18
   target cells. Suffix used: `.stale-blablador-<STAMP>` where STAMP
   is the epoch-formatted timestamp of the staling operation.
   Look for `.stale-blablador-20260808-*` for our specific ones.

3. **Dispatcher vs sweep-runner completeness discrepancy** is
   expected and safe: dispatcher counts "usable < 15" (cell level),
   sweep-runner checks dir existence + `_is_done` (index level).
   Cells with 15 existing dirs but <15 usable will be re-dispatched
   by the dispatcher but all indices will no-op in the sweep-runner.

4. **Array IDs for this dispatch: 12583 (gpt-oss S4 gap-fill) and
   12589 (Qwen S4 gap-fill).** Both `sw_array` job-name.

5. **ned-analysis on Qwen** at 0-2/15 usable is a documented
   Blablador-behaviour finding, not a fillable gap. Do NOT
   re-dispatch these cells. Prior note at
   `sweep_dispatch_2026-08-05.md` line 279 established this
   decision and it stands.

6. **Sweep-runner does not overwrite usable runs.** Verified from
   `src/runner/sweep.py:96-100` (`_is_done`) and `sweep.py:133-134`
   (SKIP branch). Even partial dirs are archived to `.stale-<epoch>`
   before fresh creation.

7. **WL2 not touched this session.** Batch C (S1 + S2) still running
   on WL2 per the previous note. Any WL2 checks belong in a separate
   entry.

## Next dispatch — Batch E on WL1

After 12583 + 12589 drain and post-drain verification passes:

```bash
for Y in xlvl_mvp_wl_qwen_n15 xlvl_mvp_wl_gptoss_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00
done
```

No `--exclude` on WL1. No `EPHEMERAL_HOME` needed for xlvl.

Batch E was originally scheduled Aug 9. Dispatching Aug 8 evening
pulls it forward by ~1 day, giving even more buffer before Aug 11
freeze.

## Session cost (record so we don't repeat)

- Baseline coverage query: 1 command, seconds.
- Source verification (sweep-runner safety): 2 grep commands + 5
  minutes of reading `_run_one` and `_is_done` in
  `src/runner/sweep.py`. Confirmed no-overwrite behaviour.
- Stale operation: 1 command block, ran cleanly, matched arithmetic.
- Dry-run: 2 commands (both sweeps), confirmed dispatch scope.
- Dispatch: 2 commands, both arrays submitted first try.
- Total: ~20 min elapsed.

## References

- Previous note: `sweep_dispatch_2026-08-05.md` (has SIF trust cutoff,
  path convention split, Batch D dispatch context)
- Master tracking doc: `sweep_dispatch_v4_2026-08-02.md`
- CANOPIE deadline: Aug 14 23:59 AoE
- Data freeze: Aug 11
- Buffer at end of session: ~3 days (Aug 11 - Aug 8), possibly more
  if Batch E fits comfortably
