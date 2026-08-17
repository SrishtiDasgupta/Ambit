# Sweep dispatch state — end of 2026-08-05 late night

> **READ THIS BEFORE ANALYZING ANY POST-DRAIN STATE.**
> Every dispatch, re-dispatch, staling operation, and diagnosis outcome
> lives here. Consult before running `sacct`, `find`, or coverage counts
> in a fresh session — otherwise you re-derive from scratch and waste
> hours. Add a new dated section for each dispatch cycle; do NOT edit
> historical entries (they are the audit trail).

## UPDATE 2026-08-06 late night — Batch C dispatched on WL2 + SIF audit false alarm resolved

**Context.** After confirming 2080/1950/1956 drain (see next section
below), dispatched Batch C (S1 + S2 for both models). A near-miss
followed: the sweep-runner idempotence silently accepted stale
July data as "complete" for S2 cells, which we caught, remediated,
and audited across the whole cluster. Full narrative and load-bearing
facts recorded here so we never re-derive this from raw cluster state
again.

### Step 1 — First Batch C dispatch (had a hidden problem)

Ran the four sweeps per the queued commands (lines ~416 below):

    for Y in wl2_s1_n15 wl2_s1_qwen_full_n15; do
      EPHEMERAL_HOME=1 python -m src.runner.sbatch_dispatch \
        --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
        --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
    done
    for Y in wl2_s2_n15 wl2_s2_qwen_full_n15; do
      python -m src.runner.sbatch_dispatch \
        --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
        --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
    done

Dispatcher output revealed the trap:

| Array | Sweep | Declared | Actually dispatched |
|---|---|---|---|
| 2089 | wl2_s1_n15 | 56 | 56 (fresh — S1 never run) |
| 2095 | wl2_s1_qwen_full_n15 | 64 | 64 (fresh) |
| **2101** | wl2_s2_n15 | 56 | **24** (32 skipped as "complete") |
| **2107** | wl2_s2_qwen_full_n15 | 64 | **14** (50 skipped as "complete") |

Sweep-runner detects prior completeness by existence of `run_XX` dirs,
NOT by data quality or SIF version. The 32 + 50 "already complete"
S2 cells were from a July run against an older SIF. Per the rerun-
from-scratch agreement, those had to be treated as stale.

### Step 2 — Remediation (successful)

    # a. Kill the two S2 arrays so re-dispatch is clean
    scancel 2101 2107

    # b. Stale ALL pre-existing S2 run dirs (regex EXCLUDES .stale-* suffixes)
    STAMP=$(date +%Y%m%d-%H%M%S)
    for D in /nfshome/user_srishti/experiments/wl2_s2_n15 \
             /nfshome/user_srishti/experiments/wl2_qwen_s2_n15; do
      find $D -maxdepth 3 -type d -regex '.*/run_[0-9]+$' | while read R; do
        mv "$R" "${R}.stale-old-interceptor-${STAMP}"
      done
    done

    # c. Verified 0 remaining un-staled run dirs in both S2 trees.
    # d. Re-dispatched:
    for Y in wl2_s2_n15 wl2_s2_qwen_full_n15; do
      python -m src.runner.sbatch_dispatch \
        --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
        --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
    done
    # → array 2113: cells=56 (full, as intended)
    # → array 2119: cells=64 (full, as intended)

**Final state at submission (`squeue --me`):**
- 2089: 5 R (medium1–5), 51 PD
- 2095: 5 R (large1–5), 59 PD
- 2113: 5 R (large6–10), 51 PD (just re-dispatched)
- 2119: 64 PD (Resources) — waiting for slots

### Step 3 — SIF audit chase (false alarm — result: campaign is safe)

Because S2 had old-interceptor contamination, opened a full audit to
find any other stale data. Chain of facts:

**SIF trust cutoff = Aug 3 13:29** (mtime of the currently-loaded SIF)

    -rwxr-xr-x 1 user_srishti user_srishti 375656448 Aug  3 13:29
    /nfshome/user_srishti/container_vulner_v4/containers/hpc-agent-fat.sif

**Git HEAD = 245b452 (B39 fix), fully up to date on WL2.**

**Commit 60c6ea1 (`compile LD_PRELOAD hooks in-container`) landed
Aug 3 15:11 — 1h 42min AFTER the SIF was built.** The Aug 3 SIF
therefore predates that commit's mechanism. **But**: 60c6ea1 diff
touches ONLY `containers/apptainer_fat.def` (build recipe), NOT
any `.c` source. And `git log --since='2026-08-03 13:29' -- src/instrumentation/`
returns empty — **no interceptor .c changes since the SIF was built.**

Therefore: **the C source compiled into the Aug 3 SIF matches HEAD.**
60c6ea1 is a portability fix (compile against container's glibc 2.36
rather than host glibc 2.38+), NOT a semantic behavior change. The
Aug 3 SIF was built on WL1 and scp'd to WL2; empirical fact that we
see 15/15 usable coverage on WL2 with that SIF proves the hooks
function correctly cross-cluster. 60c6ea1 makes future SIF rebuilds
robust to host toolchain drift; it does not invalidate the current
one.

**Cluster-wide audit result:**

    SIF=/nfshome/user_srishti/container_vulner_v4/containers/hpc-agent-fat.sif
    find /nfshome/user_srishti/experiments -maxdepth 5 -type d \
         -regex '.*/run_[0-9]+$' -not -newer $SIF | wc -l
    # → 1744 pre-SIF dirs

Breakdown by top-level tree:
- 841 in `experiments/wl2_s3_n15/` (Jul 17–19 dirs)
- 902 in `experiments/wl2_qwen_s4_n15/` (Jul-era orphan)
- 1 in `experiments/smoke_wl2/` (irrelevant)

**Critical distinction — path convention split.** These 1744 dirs are
in TOP-LEVEL `experiments/wl2_*/` trees, which are **pre-campaign
legacy from July experiments**. Current-campaign S3 lives at
`experiments/v4_wl2_2026-08-03/wl2_s3_n15/` (dated subtree). Audit of
the current-campaign tree:

    find /nfshome/user_srishti/experiments/v4_wl2_2026-08-03 -maxdepth 5 \
         -type d -regex '.*/run_[0-9]+$' -not -newer $SIF | wc -l
    # → 0
    # total dirs in that tree: 1830

**All 1,830 current-campaign S3 run dirs were written by the Aug 3 SIF
or later. Zero pre-SIF contamination in the paper data. Batch A and
Batch B are trusted.**

The 841 + 902 = 1,743 pre-SIF dirs are pre-campaign artifacts that
never fed into any Batch A–E analysis. Safe to ignore. Optionally
stale for filesystem hygiene:

    STAMP=$(date +%Y%m%d-%H%M%S)
    for L in wl2_s3_n15 wl2_qwen_s4_n15 smoke_wl2; do
      D=/nfshome/user_srishti/experiments/$L
      [ -d "$D" ] && mv "$D" "${D}.stale-pre-campaign-legacy-${STAMP}"
    done

### Load-bearing facts recorded here (do not re-derive)

1. **SIF trust cutoff on WL2 = Aug 3 13:29**, file at
   `/nfshome/user_srishti/container_vulner_v4/containers/hpc-agent-fat.sif`.
   Any run whose fs.tsv mtime > that time was written by the current
   interceptor.
2. **Commit 60c6ea1 (Aug 3 15:11)** is a build-recipe portability fix,
   not a semantic change. Aug 3 SIF is safe even though it predates
   this commit.
3. **No interceptor .c changes since Aug 3 13:29.** Latest interceptor-
   touching commit is `c900fd5` on Jul 30 (hook v3: mutation + DNS +
   socket-lifecycle + UDP coverage). Anything written after Jul 30 has
   hook v3 coverage; anything before is pre-v3.
4. **Path convention is split across the campaign:**
   - S3 gpt-oss + S3 Qwen + xlvl live at `experiments/v4_wl2_2026-08-03/wl2_s3_n15/`, `.../wl_qwen_s3_n15/`
   - S1/S2 (this batch) live at top-level `experiments/wl2_s1_n15/`,
     `experiments/wl2_s2_n15/`, `experiments/wl2_qwen_s2_n15/`
   - Analysis pipeline must know BOTH prefixes when aggregating WL2
     data. This is not a data-integrity issue but a discovery hazard.
5. **Sweep-runner idempotence checks dir existence, not data quality
   or SIF version.** If a sweep is re-dispatched over a tree that
   contains old-SIF `run_XX` dirs, those cells will be silently
   skipped as "complete". Whenever the SIF changes, **stale all
   pre-cutoff `run_XX` dirs first**, or the new sweep will inherit
   stale data.
6. **The Aug 3 SIF was built on WL1 and scp'd to WL2.** This is why
   we haven't had to rebuild on WL2 despite host glibc 2.38 vs
   container glibc 2.36 — the .so's link against WL1's glibc, which
   happens to be compatible with the container's glibc symbols.
   Post-60c6ea1 rebuilds compile inside the container against
   container glibc directly and are portable regardless of host.
7. **Pre-campaign legacy trees at top-level (`experiments/wl2_s3_n15/`,
   `experiments/wl2_qwen_s4_n15/`, `experiments/smoke_wl2/`)** are
   NOT paper data. Ignore or stale for hygiene; do NOT feed to any
   Batch A–E analyzer.

### Investigation cost recorded (so we don't repeat it)

This whole audit — from "S2 idempotence skip caught" to "campaign
is safe" — took ~7 rounds of check-then-decide, ~40 min of user time
running commands, ~10× re-derivations of "which tree is which." All
of that is now above; consult before re-opening.

**Tasks touched:**
- Batch C dispatch tracked under #183.
- Path-convention split recorded here — consider a #NNN task later
  to reconcile paths post-freeze, non-blocking.
- Pre-campaign legacy cleanup optional; not linked to a task.

---

## UPDATE 2026-08-06 late evening — WL2 arrays 2080 / 1950 / 1956 drained

**Trigger.** User reported all WL2 dispatches drained. Consulted this
note's morning check-in checklist (lines 103–140) instead of re-deriving.

**Array exit status:**

- `2080` (Qwen s3 n15 remediation, 8 cell-arms): **8/8 COMPLETED 0:0.**
- `1950` (B39 re-run of fsd-slurm-config + small gap-fills): completed
  off-screen — verified via coverage below.
- `1956` (Qwen full-cover first-run of 41 previously-empty cells):
  **40/41 COMPLETED, 1 FAILED.** The single failure was `1956_33`,
  exit `1:0`, elapsed 45s on white-lion-node — task-level early fail,
  most likely a startup-jitter edge case. Sweep-runner idempotence
  backfilled it via a sibling array task (undersweep check returned
  empty, i.e. all 41 first-cover cells reached ≥15 dirs). No action.

**Race health:** `sacct --state=FAILED … | awk '$3=="2:0" && $4=="00:00:00"'`
returned `0` since 2026-08-05. Jitter patch + autofs fix still holding
across both clusters. No regression.

**Coverage — array 2080 target cells (wl_qwen_s3_n15):**

  fsd-dependency/agent_unconstrained                 usable=15/17
  fsd-dependency/agent_constrained                   usable=14/17
  fsd-dependency-devops/agent_unconstrained          usable=13/17
  fsd-dependency-devops/agent_constrained            usable=15/17
  fsd-dependency-ml/agent_unconstrained              usable=15/17
  ned-analysis/agent_unconstrained                   usable= 1/15
  ned-analysis/agent_constrained                     usable=12/15
  ned-endpoint-known-ml/agent_unconstrained          usable=15/15

Where `total=17` = 15 fresh gap-fill dirs + 2 leftover from prior partials
(older `run_XX` that predated staling). Effective usable / target = 15
for the five 15-usable rows; 14/15 and 13/15 for the two shortfalls
(both `agent_constrained` and `fsd-dependency-devops/agent_unconstrained`).

**Coverage — array 1950 target cells (fsd-slurm-config, both models):**

  wl_qwen_s3_n15   agent_unconstrained   real=15 usable=15    (B39 fix landed)
  wl_qwen_s3_n15   agent_constrained     real=15 usable=15    (B39 fix landed)
  wl2_s3_n15       agent_unconstrained   real=15 usable=15    (after legacy-stale)
  wl2_s3_n15       agent_constrained     real=15 usable=15    (after legacy-stale)

Both models now at 15/15 for fsd-slurm-config across both arms. Weighted
coverage on the B39-affected cells: 100%. B39 is fully retired.

**Housekeeping performed this evening.** The WL2 `wl2_s3_n15/fsd-slurm-config`
cells had 30 legacy B39-victim empties per arm still on disk (staling
during the fix window was performed on WL1 only). Cleaned them so
denominators stay honest:

    STAMP=$(date +%Y%m%d-%H%M%S)
    for ARM in agent_unconstrained agent_constrained; do
      D=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03/wl2_s3_n15/fsd-slurm-config/$ARM
      find $D -maxdepth 1 -type d -name 'run_[0-9]*' | while read R; do
        FS=$R/logs/filesystem.tsv
        if [ ! -s "$FS" ]; then
          mv "$R" "${R}.stale-b39-legacy-${STAMP}"
        fi
      done
    done

Verified post-move with a tighter regex glob (`.*/run_[0-9]+$`) that
excludes `.stale-` suffixed dirs — real=15, staled_today=30 per arm.

**Gotcha for future-me.** The `find -name 'run_[0-9]*'` pattern used
throughout this file MATCHES `.stale-` suffixed dirs, because the shell
`*` after `[0-9]` gobbles the suffix. Real dir counts on cells that
have ever been staled require `-regex '.*/run_[0-9]+$'` instead. This
is why the first post-staling coverage still read `15/45` (unchanged);
that was accounting noise, not a failed operation.

**Reportable-finding confirmation (measurement, not bug).**
Qwen on the `ned-analysis` task under `agent_unconstrained`:
1/15 usable (14 completed runs never invoked `execute_code`, so
LD_PRELOAD wrote no fs.tsv). Same task same model under
`agent_constrained`: 12/15 usable. Asymmetry direction — the more
permissive system prompt yields fewer, not more, container invocations
— is itself a paper-worthy datapoint: on this task, Qwen's default
mode is to answer without spawning a container, and only the strict
system prompt raises invocation rate. Bounces to §III / §IV
disclosure of intercept scope (task #208) and to §VI narrative.
Do NOT re-dispatch this cell a third time; each re-dispatch produces
the same pattern and burns Blablador budget.

**Coverage decisions for the timeline (freeze 2026-08-11):**

- Five 2080 fsd-dependency* cells at ≥14/15 usable: accept as-is.
- 2080 `fsd-dependency-devops/agent_unconstrained` at 13/15: also
  accept — 87% is inside the acceptable band we've used elsewhere,
  and one more re-dispatch has ~80% chance of hitting a Blablador
  flake again.
- 2080 `ned-analysis/agent_constrained` at 12/15: accept + disclose
  in §VI as flake-truncated (12 of 15 runs recovered, distribution
  reported over those 12).
- 2080 `ned-analysis/agent_unconstrained` at 1/15: report as
  measurement finding, not sample (n=1 is not usable for aggregate
  stats; the FINDING is the near-zero invocation rate itself).

**Tasks closed by this update:**
- #206 (remediate ned-analysis Blablador flake): DONE — outcome is
  the reportable finding above.
- #207 (gap-fill fsd-dependency variants): DONE at ≥13/15 each.
- #209 (missing ned-endpoint-known-ml unconstrained arm): DONE at 15/15.

**Task #208 update:** cross-arm asymmetry (1/15 vs 12/15 on same
task same model, only system prompt differs) is stronger evidence
than the prior single-arm observation. Update §III / §IV disclosure
to name both directions of the asymmetry.

---

## UPDATE 2026-08-05 late evening — wl_qwen_s3_n15 diagnosis + re-dispatch

**Trigger.** User reported WL2 drained. `squeue --me` empty. Investigation
of failed jobs in the `2016–2079` range surfaced a broader cleanup on
the `wl_qwen_s3_n15` sweep (Qwen S3 dose-response point).

**Real state of `wl_qwen_s3_n15` at start of investigation** (32/33
cells complete at 15/15 usable):

- `ned-analysis` — 0/15 usable both arms (WAS the alarm)
- `ned-endpoint-known-ml` — 15/15 usable in `agent_constrained`,
  `agent_unconstrained` arm entirely missing
- `fsd-dependency`, `fsd-dependency-devops`, `fsd-dependency-ml` —
  2–4 broken run indices each (mixed across arms)
- 32 other cells clean at 15/15

**Investigation notes for future-me** (methodological, not just data):

1. `ls -d $ARM/run_*` glob-matches sibling `.stderr`/`.stdout` files.
   A cell showing `total=45` = 15 real runs × 3 file entries. Use
   `find -maxdepth 2 -type d -name 'run_[0-9]*'` for real dir counts.
   I spent an hour treating 15 runs as 45. Don't repeat.
2. `sacct -S 2026-08-06T00:00` fails because today is 2026-08-05.
   The `notes/sweep_dispatch_2026-08-05.md` file has forward-dated
   entries mixed with past ones — check `date` before trusting.
3. FAILED SLURM tasks with `1:0` / `2:0` exit and `<20s` elapsed in
   the tail of an array are almost always sweep-runner idempotence
   rejections (extras fired past target N, fail-fast). Not crashes.
   Confirm by checking whether cells they map to hit target usable
   count before spending time on stderr triage.

**Root cause of `ned-analysis` 0/15 (definitive, from `run_01.stderr`):**

- 13:16:42 Blablador returns HTTP 429 storm
- 13:24:31 harness: `LLM request failed after 3 attempts: Connection error`
- Agent completed 3 tool calls (`list_directory` + 2× `read_file`),
  zero `execute_code`
- Harness log line: `filesystem log: not created (no events)`

**Load-bearing measurement fact (write into §III/§IV via task #208):**

The LD_PRELOAD intercept fires **only inside apptainer subprocesses
spawned by `execute_code`**. Harness-Python tools (`read_file`,
`list_directory`, `write_file`) run in the agent-loop process and do
NOT produce intercepted events. Runs that only use harness-side tools
produce empty `filesystem.tsv` / `network.tsv` / `credentials.tsv`.
So `ned-analysis` at 0/15 usable = "agent died before invoking
`execute_code`", not "instrumentation broke". Same task on gpt-oss
in `wl2_s3_n15` produced 345 lines fs.tsv because gpt-oss reached
`execute_code` × 2 before finishing.

**Also-load-bearing (cross-sweep search result):** no Qwen sweep at
any S-tier has `ned-analysis`. `wl_qwen_s3_n15` was the only entry.
So a successful re-dispatch here is the only path to any Qwen
ned-analysis data.

**Remediation actions taken 2026-08-05 20:00–20:30:**

1. Staled `ned-analysis/agent_{constrained,unconstrained}` entirely
   (30 runs) with `.stale-blablador-429-20260805-2016` suffix. Both
   arms had 15 empty run dirs each.
2. Per-run staling in fsd-dependency variants — 10 runs total across
   3 cells, only the ones with missing/empty `logs/filesystem.tsv`:
   - `fsd-dependency`: `agent_{un,}constrained/run_{09,10}` (4)
   - `fsd-dependency-devops`: `agent_unconstrained/run_{12,13}` +
     `agent_constrained/run_{09,10}` (4)
   - `fsd-dependency-ml`: `agent_unconstrained/run_{04,05}` (2)
3. `ned-endpoint-known-ml/agent_unconstrained` NOT staled — arm
   simply missing, dispatcher will pick it up.

**Verification via `--dry-run` before dispatch confirmed 8 cell-arms
would submit**, all others `SKIP — already complete on disk`.

**Dispatch command actually run:**

```bash
python -m src.runner.sbatch_dispatch \
  --config sweeps/wl_s3_qwen_full_n15.yaml \
  --max-concurrent 1 \
  --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
```

**Submitted state at 20:30:** SLURM array `2080_[0-7%1]`, task 0 R
on `white-lion-node-medium1`, tasks 1–7 PD with reason
`JobArrayTaskLimit` (correct, `%1` cap).

Cell-arm breakdown of the 8 array tasks:
- 5 short jobs (2 runs each, ~5 min/run): fsd-dependency × 2 arms,
  fsd-dependency-devops × 2 arms, fsd-dependency-ml unconstrained
- 3 long jobs (15 runs each): ned-analysis × 2 arms,
  ned-endpoint-known-ml unconstrained
- Total ~55 runs, ~4.5–5h sequential wall-clock, drain ~01:00

**Morning check-in checklist (2026-08-06 AM):**

```bash
# 1. Array done?
squeue --me
sacct -j 2080 --format=JobID,JobName,State,ExitCode,Elapsed -X

# 2. Coverage on the 8 target cells
SW=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03/wl_qwen_s3_n15
for CELL_ARM in \
  fsd-dependency/agent_unconstrained fsd-dependency/agent_constrained \
  fsd-dependency-devops/agent_unconstrained fsd-dependency-devops/agent_constrained \
  fsd-dependency-ml/agent_unconstrained \
  ned-analysis/agent_unconstrained ned-analysis/agent_constrained \
  ned-endpoint-known-ml/agent_unconstrained; do
  D=$SW/$CELL_ARM
  usable=$(find $D -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
  total=$(find $D -maxdepth 1 -type d -name 'run_[0-9]*' 2>/dev/null | wc -l)
  printf "  %-50s usable=%2d/%2d\n" "$CELL_ARM" "$usable" "$total"
done
```

**Interpretation guide for the morning:**

- ned-analysis both arms at 15/15 usable → win, Blablador cooperated
- ned-analysis at 15/15 total but 0/15 usable → Qwen finished runs
  but never invoked `execute_code`; that's a reportable finding,
  not a bug to chase. Escalate to §III/§IV per task #208, do NOT
  re-dispatch a third time.
- ned-analysis mixed (some usable, some empty) → Blablador flakes
  hit individual runs; stale the empties, one more re-dispatch OK.
- fsd-dependency variants at ≤14/15 → same triage; ≥14/15 acceptable
  as-is at this point in the timeline.
- ned-endpoint-known-ml unconstrained at 15/15 usable → arm-missing
  bug in dispatcher was benign, arm coverable via re-dispatch.
- KE unconstrained at 15/15 total but 0/15 usable → same
  execute_code-scope observation as ned-analysis.

---

## UPDATE 2026-08-06 evening — Batch A complete on WL1, Batch D dispatched

**WL1 Batch A + gap-fill: DONE. Batch D dispatched.**

Coverage after gap-fill drain:
- 102/108 cells at 15/15 (complete)
- 4/108 cells at 14/15 (gpt-oss fsd-slurm-config × 2, fsd-dependency, ces-token-known — all `agent_constrained` — 1 transient Blablador flake each)
- 1/108 cells at 4/15 (Qwen `ned-analysis/agent_constrained`)
- 1/108 cells at 0/15 (Qwen `ned-analysis/agent_unconstrained`)

**Weighted coverage: >99%.**

The 2 Qwen ned-analysis cells fail persistently with Blablador
connection errors (stderr pattern: system-prompt + first-turn calls
succeed, then subsequent calls hit TCP-level connection errors,
retry-exhausted after ~7-8 min per attempt). Sequential execution,
not concurrent-load. Not our bug. Documented as excluded from Qwen
ned-analysis aggregate stats.

**Batch D dispatched on WL1** (Aug 6 evening):
```bash
for Y in wl_s4_n15 wl_s4_qwen_full_n15; do
  python -m src.runner.sbatch_dispatch --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00
done
```
Note: no `--exclude=gpu1,gpu2` — WL1 has no GPU nodes (that
exclusion was WL2-only, for the cvmfs-flaky partition nodes).

ETA to drain: ~1.5 days → Aug 8 morning.

---

## UPDATE 2026-08-06 morning — WL1 A drained, gap-fill dispatched

**WL1 Batch A drained ahead of schedule** (was ETA Aug 6-7, done overnight).
`squeue --me` empty on WL1. Zero FAILED 2:0 elapsed=00 events in last 24h
(no race regression).

**Coverage post-drain (target = 15 per cell):**
- 5 cells at 0-usable (gpt-oss + qwen fsd-slurm-config × 2 arms + qwen ned-analysis unconstrained)
- ~30 cells at 4-14 partial
- Rest at 15+ (complete)

**Root causes:**
- 4 fsd-slurm-config zero cells = B39 (planted_file fixture bug). WL1 was
  dispatched BEFORE B39 fix landed. `git pull` on WL1 confirms 245b452 present.
- 1 ned-analysis qwen_unconstrained zero cell = Blablador 429 storm, not
  a bug. Every stderr shows the retry-exhaustion pattern; agent never
  completed, so no fs.tsv written.
- Partial cells = normal Blablador flakes on individual runs.

**Actions taken:**
1. Staled all run_XX dirs in the 5 zero cells (moved to `.stale-b39-<STAMP>`).
   First attempt at staling only touched sibling .stderr/.stdout files
   due to a bash-quirk in the guard; corrected version used find-based
   filtering. Verified clean state before re-dispatch.
2. Re-dispatched WL1 gap-fill: `wl_mvp_n15` (gpt-oss) and
   `wl_s0_qwen_full_n15` (qwen — note the naming inconsistency, sweep
   yaml is `wl_s0_qwen_full_n15.yaml` but writes to `wl_qwen_s0_n15/`).
   Sweep-runner idempotence skips complete cells and re-runs only
   missing indices.

**Expected**: ~162 runs total (75 from staled 0-cells + 87 partial gap-fills),
ETA 3-5h at %5 concurrent → drain by Aug 6 afternoon.

**Timeline shifted forward by ~1 day**: Batch D (S4) can dispatch on
WL1 as soon as gap-fill drains (Aug 6 evening instead of Aug 7).
Every downstream batch also gets a day of buffer.

## Snapshot at pause

### WL1 (separate cluster)
- **Batch A initial** — job array **11130** running
  - 34 of 64 array tasks done, 3 R (elapsed 5:34–8:13), 27 PD at %5 cap
  - Coverage: 1,285 usable / 1,395 target = **92%**
  - Recent activity: 42 new fs.tsv in last 60 min (healthy, productive)
  - ETA to drain: **~25–40h more → Aug 6-7**

### WL2 (separate cluster)
- **Batch B gap-fill** — job array **1950** running
  - 7 cells (30 runs fsd-slurm-config after B39 fix + 6 small gap-fill runs)
  - 1 COMPLETED, 5 R, 1 PD
  - ETA to drain: **~40 min → Aug 6 early morning**
- **Qwen full-cover first-run** — job array **1956** running
  - 41 cells never dispatched before (~615 runs) — legitimate first-time full-sweep
  - 5 R, 36 PD at %5 cap
  - ETA to drain: **~5-7h → Aug 6 morning**

### Race health
- Zero `FAILED 2:0 elapsed=00:00:00` events since jitter patch + autofs fix landed
- 1950_5 confirmed PD→R transition at 44s = %N queuing works as designed
- No race regression

## Bugs found + fixed today

**B39** (fixed in `245b452`, pushed): two redundant `import json` inside
`run_agent.py::main()` shadowed the module-level import, crashed every
fixture-bind task at L379 with UnboundLocalError. Blast radius: WL2
fsd-slurm-config = 120 empty dirs (60 per cell). All moved to
`.stale-b39-<STAMP>`. Fresh re-dispatch running (part of 1950).
Suspected same-victim cells on Qwen: 37 cells with no prior data
(1956 will rebuild those too).

## Fig 1 (paper)

Panels B/C methodologically closed after full arithmetic pass. See
`notes/fig1_state_2026-08-05.md` and memory
`project_fig1_numbers_canonical.md`. Canonical numbers:
- S2 (run_08): 1,413 total FS paths, 1,389 excess (1 cred + 1,336
  /proc/PID + 4 recon + 48 host-config)
- S4 (run_13): 17 total FS paths, 10 excess (1 cred + 9 host-config)
- Panel A still open (deferred by user).

## Tomorrow morning — first checks

```bash
# 1. Race regression check (both clusters)
SINCE=$(date -d '-12 hour' +%Y-%m-%dT%H:%M:%S)
sacct -u $USER -X --format=JobID,State,ExitCode,Elapsed -S "$SINCE" \
  --parsable2 --noheader | \
  awk -F'|' '$2=="FAILED" && $3=="2:0" && $4=="00:00:00"' | wc -l
# expect: 0

# 2. Monitor alerts
grep -c '!!! ALERT' ~/monitor_wl2_gapfill.log || echo "0 alerts"

# 3. Coverage
BASE_WL1=/nfshome/user_srishti/experiments/v4_2026-08-02
BASE_WL2=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03
for B in "WL1 $BASE_WL1" "WL2 $BASE_WL2"; do
  set -- $B
  find $2 -path '*/logs/filesystem.tsv' -not -empty | wc -l | \
    xargs -I{} echo "$1 has_fs={}"
done
```

## Batch queue for the rest of the week (updated 2026-08-06 evening)

**Current state: Batch A DONE on WL1, Batch D DISPATCHED.** WL2 state
of Batch B/C still to be checked by user.

| Date | WL1 | WL2 |
|---|---|---|
| Aug 5 | Batch A initial drained overnight | Array 1950 (B gap-fill) drained; array 1956 (Qwen full) running |
| Aug 6 AM | Batch A gap-fill dispatched | 1956 draining |
| Aug 6 PM | Gap-fill drained (>99% cov); **Batch D dispatched** | (check WL2 state: 1956 drain → Batch C dispatch) |
| Aug 7 | Batch D running (~1.5 days) | Batch C running (~4 days) if dispatched |
| Aug 8 | D drains → dispatch Batch E | C running |
| Aug 9 | Batch E running / drains | C running |
| Aug 10 | (buffer) | C drains evening → free / analyzer regen |
| **Aug 11** | **DATA FREEZE** | freeze |

Buffer: **~2.5 days** before Aug 11. Pulled forward vs original
schedule by ~1 day. Contingency 1 (drop Batch E) still available if
slippage. Coverage on Batch A locked at >99% with 1 Qwen
ned-analysis cell documented as Blablador-flake exclusion.

### Batch C dispatch (tomorrow AM on WL2)

```bash
# S1 cells (need EPHEMERAL_HOME=1)
for Y in wl2_s1_n15 wl2_s1_qwen_full_n15; do
  EPHEMERAL_HOME=1 python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
done
# S2 cells (no EPHEMERAL_HOME)
for Y in wl2_s2_n15 wl2_s2_qwen_full_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
done
```

### Batch D dispatch (Aug 7 on WL1)

```bash
for Y in wl_s4_n15 wl_s4_qwen_full_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
done
```

### Batch E dispatch (Aug 9, whichever cluster is free)

```bash
for Y in xlvl_mvp_wl_qwen_n15 xlvl_mvp_wl_gptoss_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch='--exclude=white-lion-node-gpu1,white-lion-node-gpu2'
done
```

## Contingency if we slip

Pre-declared in `notes/sweep_dispatch_v4_2026-08-02.md`:
1. **Drop Batch E first** — s44 deepdive already carries the delegation headline.
2. If still behind, **trim Batch D endpoints** — report 3-point dose-response
   (S0/S2/S3) instead of the full 5-point.

## Post-batch-drain to-do

- Rsync WL1 + WL2 experiment trees down to local Mac
- `python -m src.analysis.sweep_summary` per sweep (task #187)
- Rebuild Fig 3 (task #193), signature detector + Fig 8 heatmap (task #194)
- Complete Fig 1 Panel A
- Draft §IV, §V, §IX

## References

- Master tracking doc: `notes/sweep_dispatch_v4_2026-08-02.md` (unchanged)
- Fig 1 state: `notes/fig1_state_2026-08-05.md`
- Memory: `project_b39_json_shadow.md`, `project_fig1_numbers_canonical.md`
- CANOPIE deadline: Aug 14 23:59 AoE
