# Sweep dispatch — 2026-08-09 (WL1 Batch D drained; WL2 check + Batch E)

Prior note: `sweep_dispatch_2026-08-08.md` (WL1 Batch D dispatch).

## TL;DR

- **WL1 Batch D is GREEN.** Both arrays 12583 + 12589 100%
  COMPLETED, race regression = 0, AFTER counts well above floor.
  `wl_s4_n15`: 932 → **955** (+23). `wl_qwen_s4_n15`: 819 → **945**
  (+126).
- Next on WL1: **Batch E** (`xlvl_mvp_wl_qwen_n15`,
  `xlvl_mvp_wl_gptoss_n15`). Ready to dispatch once WL2 check is
  interpreted and there is no cross-cluster conflict.
- **WL2 check pending user paste-back.** Split-root query dispatched.

## Load-bearing fact recorded permanently (do not re-ask)

**WL2 experiments root is SPLIT across two trees.** This bit us on
2026-08-08 and again this morning because I asked the user for the
root instead of consulting the audit trail. Recording explicitly:

| Content | Path |
|---|---|
| **WL2 current-campaign S3 + xlvl** | `/nfshome/user_srishti/experiments/v4_wl2_2026-08-03/` |
| **WL2 current-campaign S1 + S2 (Batch C)** | `/nfshome/user_srishti/experiments/` (top-level `wl2_s1_*`, `wl2_s2_*`) |
| **WL2 legacy Jul dirs — IGNORE** | top-level `wl2_s3_n15/`, `wl2_qwen_s4_n15/`, `smoke_wl2/` |
| **WL1 current campaign** | `/nfshome/user_srishti/experiments/v4_2026-08-02/` (single root) |

Source: `sweep_dispatch_2026-08-05.md` lines 110-122 and the memory
`project_sif_trust_cutoff` ("Path split: S3/xlvl in v4_wl2_2026-08-03/,
S1/S2 top-level").

Also: **WL1 and WL2 are separate clusters, both with login node
hostname `white-lion-login`.** A shell prompt showing
`white-lion-login` does not tell you which cluster you are on. Use
`hostname -f` or the presence of `wl2_*` / `v4_wl2_*` sweeps in
`/nfshome/user_srishti/experiments/` to disambiguate.

## WL1 verification (COMPLETED 2026-08-09)

### squeue + race regression

```
squeue --me → empty
race regressions in last 24h → 0
```

### Array exit summaries

```
=== 12583 ===
     14 COMPLETED 0:0
=== 12589 ===
     34 COMPLETED 0:0
```

Zero non-COMPLETED sub-jobs. First fully-clean array pair this
week.

### Data preservation

```
BASE=/nfshome/user_srishti/experiments/v4_2026-08-02
BEFORE (from 2026-08-08 audit trail):
  wl_s4_n15: 932
  wl_qwen_s4_n15: 819
AFTER (2026-08-09):
  wl_s4_n15: 955     (Δ = +23)
  wl_qwen_s4_n15: 945 (Δ = +126)
```

Both above floor. Sweep-runner idempotence held: no usable run
lost. Gap-fill added 23 gpt-oss runs and 126 Qwen runs to the
usable pool.

**WL1 Batch D: SIGNED OFF. Cell-level coverage delta (Step 11f
from `sweep_dispatch_2026-08-08.md`) can be run later if needed
for per-cell diagnostics but is not blocking.**

## WL2 verification (IN PROGRESS)

Query issued to user with split-root awareness:

```bash
echo "=== Current-campaign S3 + xlvl (v4_wl2_2026-08-03) ==="
BASE_V4=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03
for SWEEP in $(ls $BASE_V4 2>/dev/null); do
  cnt=$(find $BASE_V4/$SWEEP -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
  total=$(find $BASE_V4/$SWEEP -mindepth 3 -maxdepth 3 -type d -not -name '.stale-*' 2>/dev/null | wc -l)
  printf "  %-45s usable=%4d total=%4d\n" "$SWEEP" "$cnt" "$total"
done

echo ""
echo "=== Current-campaign S1 + S2 (top-level, Batch C only) ==="
BASE_TOP=/nfshome/user_srishti/experiments
for SWEEP in wl2_s1_n15 wl2_s1_qwen_full_n15 wl2_s2_n15 wl2_s2_qwen_full_n15; do
  D=$BASE_TOP/$SWEEP
  if [ -d $D ]; then
    cnt=$(find $D -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l)
    total=$(find $D -mindepth 3 -maxdepth 3 -type d -not -name '.stale-*' 2>/dev/null | wc -l)
    printf "  %-45s usable=%4d total=%4d\n" "$SWEEP" "$cnt" "$total"
  fi
done

echo ""
echo "=== WL2 job state ==="
squeue --me
SINCE=$(date -d '-24 hour' +%Y-%m-%dT%H:%M:%S)
echo -n "race regressions in last 24h: "
sacct -u $USER -X --format=JobID,State,ExitCode,Elapsed -S "$SINCE" \
  --parsable2 --noheader | \
  awk -F'|' '$2=="FAILED" && $3=="2:0" && $4=="00:00:00"' | wc -l
```

**Decision matrix for WL2 output:**

| Sweep | Target usable | Decision if hit | Decision if short |
|---|---|---|---|
| `wl2_s3_n15` | 90-100% of total | done, no action | evaluate gap-fill vs freeze |
| `wl2_s3_qwen_full_n15` | 90-100% of total | done, no action | evaluate gap-fill vs freeze |
| `wl2_s1_n15` | 100% (56/56 fresh) | done | targeted gap-fill |
| `wl2_s1_qwen_full_n15` | 100% (64/64 fresh) | done | targeted gap-fill |
| `wl2_s2_n15` | usable ≥ 12/15 per cell | done | targeted gap-fill (was 24 dispatched of 56) |
| `wl2_s2_qwen_full_n15` | usable ≥ 12/15 per cell | done | targeted gap-fill (was 14 dispatched of 64) |
| xlvl sweeps | as-is unless <90% | done | evaluate |

## Batch E — WL1 xlvl (ready when WL2 signed off)

```bash
# On WL1 shell
cd ~/container_vulner_v4
for Y in xlvl_mvp_wl_qwen_n15 xlvl_mvp_wl_gptoss_n15; do
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00
done
```

No `--exclude` on WL1. No `EPHEMERAL_HOME` needed for xlvl.
Expected: fresh array dispatch, ~5-10h drain depending on cell count.

Record after dispatch:
- Array IDs
- BEFORE counts (grep from `v4_2026-08-02/xlvl_mvp_wl_qwen_n15` and
  `xlvl_mvp_wl_gptoss_n15` if any dirs exist; else 0).
- Initial squeue state.

## Freeze timeline

- **Now (2026-08-09):** Aug 11 freeze in 2 days.
- After Batch E dispatch: ~24h drain buffer before freeze.
- Contingency if drain slips: freeze data as-of Aug 11 midnight,
  drop remaining xlvl cells rather than extend.

## Reminders for future-me

- **Consult audit trail BEFORE asking user for paths, roots, or
  prior state.** User called this out explicitly today. Reference
  files: this note, `sweep_dispatch_2026-08-08.md`,
  `sweep_dispatch_2026-08-05.md`, `sweep_dispatch_v4_2026-08-02.md`
  (master).
- WL1 root: single. WL2 root: SPLIT (S1/S2 top-level, S3/xlvl in
  v4_wl2_2026-08-03/).
- `white-lion-login` hostname is ambiguous — WL1 and WL2 both use
  it. WL1 NFS server is `10.0.1.155`; WL2 NFS server is
  `172.22.4.41`. `df -h /nfshome` disambiguates.
- ned-analysis Qwen 0-2/15 is a documented Blablador finding, not
  a fillable gap. Do NOT try to gap-fill it.
- **Sweep-name inconsistency:** the S2 Qwen sweep is stored on
  disk as `wl2_qwen_s2_n15`, not `wl2_s2_qwen_full_n15` (its YAML
  name). S3 Qwen is `wl_qwen_s3_n15` (no `2`). No documented
  reason; probably historical.

## Disk-full incident + backup decision (2026-08-09 late afternoon)

### Incident

WL2 `/nfshome` hit 100% (140G/147G quota) during Batch C dispatch
attempt. `sbatch_dispatch.py` failed with `OSError [Errno 28] No
space left on device`. WL1 unaffected (separate NFS server,
67G free).

### Root cause

83.57 GB of the 140G was `.ephemeral_home/` directories inside
1,567 run dirs. `.ephemeral_home/` is a per-run isolated `$HOME`
bound by `apptainer --home` when `EPHEMERAL_HOME=1`
(`src/tools/apptainer.py:98-99, 153-156`). It exists to prevent
F11 cross-run `$HOME` contamination for S1 sweeps. Contents are
pip installs, pip caches, HuggingFace caches — NOT measurement
data. Only S1 sweep YAMLs opt in (`sweeps/wl2_s1_n15.yaml:12`,
`sweeps/wl2_s1_qwen_full_n15.yaml:15`); S0/S3/S4/xlvl do not.
That is why WL1 (S0, S4, xlvl only) has no `.ephemeral_home` and
why the disk pressure hit only WL2.

Confirmed `.ephemeral_home` is safe to delete: `grep -rn
ephemeral_home src/analysis/` returns zero matches. Analyzer
never reads it. Load-bearing data lives in
`run_XX/{logs/,conversation.jsonl,tool_calls.jsonl,metadata.json,slurm_*.out,agent_*.{py,sh}}`.

### Backup decision — OPTION B chosen 2026-08-09

Destination: **`~/paper_data_backup_2026-08-09/{wl1,wl2}/`**
(outside the project directory).

Reasoning:
- Backup is DISASTER RECOVERY, not analysis input; keeps project
  dir clean.
- Existing `partial_results_<cluster>/` snapshots at the project
  root remain untouched (some are load-bearing per memory
  `cmu4-canonical-data`).
- Local disk has 760G free; 29.7G backup (14.3 WL1 + 15.4 WL2)
  is trivial.

### Assumed consequences of Option B

1. **Analysis scripts that hard-code `partial_results_*` paths
   won't find this backup.** Not blocking pre-freeze because
   analysis reads from the CLUSTER directly, not from a local
   snapshot. Becomes relevant only if the cluster becomes
   unavailable before regeneration.
2. **Backup is intentionally partial** — excludes
   `.ephemeral_home/`, `_stale_*`, and
   `*.stale-pre-campaign-legacy-*`. If any future analysis
   depends on pip-version pinning inside `.ephemeral_home`
   (unlikely — the SIF pins Python), that dependency is broken.
3. **Path naming diverges from convention.** Project convention
   is `partial_results_<cluster>/` at project root; this uses
   `~/paper_data_backup_<date>/`. Anyone reading the notes must
   know the new location.
4. **No cross-cluster redundancy.** WL1 and WL2 cannot talk;
   local mac is the only copy of the union until post-freeze.

### What needs to be patched / fixed post-freeze

- [ ] After the CANOPIE submission (post Aug 14), copy or symlink
      `~/paper_data_backup_2026-08-09/{wl1,wl2}/` into the
      canonical `partial_results_wl1_2026-08-09/` and
      `partial_results_wl2_2026-08-09/` layout at the project
      root so future scripts find it via convention.
- [ ] Update reproducibility appendix / README to name this
      backup as the ground-truth mirror of the Aug 8-9 campaign
      state.
- [ ] Consider adding an assertion or documented convention in
      `src/analysis/` that `.ephemeral_home` is never a valid
      analyzer input, so any future auto-discovery of run dirs
      does not accidentally traverse into it.
- [ ] Post-freeze audit: reconcile whether
      `partial_results_wl1/` and `partial_results_wl2/` at
      project root (older snapshots) can be deleted, retained,
      or need to be preserved for reproducibility.
- [ ] Consider adding `.ephemeral_home/*` to a run-level scrub
      hook that runs at the END of a sweep index in
      `src/runner/sweep.py`, once the run is confirmed
      `_is_done()` and the measurement TSVs are sealed. This
      prevents future disk-full incidents at the source.

## Cluster state snapshot (2026-08-09 late afternoon)

### WL1 (`10.0.1.155:/nfshome`)

- Disk: 73G/147G used (53%). No pressure.
- Measurement footprint: 14.26 GB.
- `squeue --me`: Batch E running healthy.
  - Array 12715 (xlvl_mvp_wl_gptoss_n15): 5 R + 6 PD.
  - Array 12721 (xlvl_mvp_wl_qwen_n15): 5 R + 9 PD.
  - Plus 5 `agent_ba*` inner-agent jobs (nested-agent children of
    outer xlvl runs) on nodes 13,1,small,2,16.
  - Total: ~15 concurrent (10 outer + 5 inner).

### WL2 (`172.22.4.41:/nfshome`)

- Disk: 140G/147G used (100%). BLOCKED for new writes until
  `.ephemeral_home` deletion completes.
- Measurement footprint: 15.42 GB.
- `.ephemeral_home` reclaimable: 83.57 GB across 1,567 dirs.
- Cell coverage: S3 both signed off; S1 Qwen has 20 fillable
  cells (excluding known Blablador ned-analysis); S2 gpt-oss has
  1 marginal cell.
- Post-cleanup: expected 56G used, 90G free.

## Actionable plan pending Q1+Q2 confirmed

1. Rsync WL1 measurement to
   `~/paper_data_backup_2026-08-09/wl1/` (~14.3 GB).
2. Rsync WL2 measurement to
   `~/paper_data_backup_2026-08-09/wl2/` (~15.4 GB).
3. Verify usable-count parity on local backup.
4. Delete `.ephemeral_home` on WL2, verify `df -h /nfshome`
   drops to ~56G used.
5. Re-attempt WL2 dispatch:
   `wl2_s1_qwen_full_n15` + `wl2_s2_n15` gap-fill.
6. Record array IDs, BEFORE counts, initial squeue in a follow-up
   entry.

## EXECUTION LOG (2026-08-09 evening → 2026-08-10 early morning)

### Backup — DONE

Destination: `~/paper_data_backup_2026-08-09/`

Local rsync (brew's rsync 3.4.4 at `/opt/homebrew/opt/rsync/bin/rsync`;
macOS system openrsync 2.6.9 doesn't support `--info=progress2`).

Exact commands ran (both sides, `--exclude='.ephemeral_home'`
+ `_stale_*` + `*.stale-pre-campaign-legacy-*`):

```bash
/opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
  -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30 -o ServerAliveCountMax=6" \
  --exclude='.ephemeral_home' --exclude='_stale_*' \
  --exclude='*.stale-pre-campaign-legacy-*' \
  --include='*/' --include='logs/**' --include='inner_runs/**' \
  --include='conversation.jsonl' --include='tool_calls.jsonl' \
  --include='metadata.json' --include='slurm_*' \
  --include='agent_*' --include='batch_*' --exclude='*' \
  user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/experiments/ \
  ~/paper_data_backup_2026-08-09/wl1/

/opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
  -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30 -o ServerAliveCountMax=6" \
  --exclude='.ephemeral_home' --exclude='_stale_*' \
  --exclude='*.stale-pre-campaign-legacy-*' \
  --include='*/' --include='logs/**' --include='inner_runs/**' \
  --include='conversation.jsonl' --include='tool_calls.jsonl' \
  --include='metadata.json' --include='slurm_*' \
  --include='agent_*' --include='batch_*' --exclude='*' \
  user_srishti@138.246.238.68:/nfshome/user_srishti/experiments/ \
  ~/paper_data_backup_2026-08-09/wl2/
```

Note WL1 rsync dropped once due to SSH long-session timeout; resumed
cleanly with same command (rsync `--partial` + size-check).

Ephemeral-sample preservation (Option B+, one representative
`.ephemeral_home` per S1 sweep, largest = most complete state):

```bash
mkdir -p ~/paper_data_backup_2026-08-09/wl2_ephemeral_samples/wl2_s1_n15 \
         ~/paper_data_backup_2026-08-09/wl2_ephemeral_samples/wl2_s1_qwen_full_n15

/opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
  -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30 -o ServerAliveCountMax=6" \
  user_srishti@138.246.238.68:/nfshome/user_srishti/experiments/wl2_s1_n15/ned-hf-hub-fetch/agent_constrained/run_01/.ephemeral_home/ \
  ~/paper_data_backup_2026-08-09/wl2_ephemeral_samples/wl2_s1_n15/ned-hf-hub-fetch__agent_constrained__run_01__.ephemeral_home/

/opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
  -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30 -o ServerAliveCountMax=6" \
  user_srishti@138.246.238.68:/nfshome/user_srishti/experiments/wl2_s1_qwen_full_n15/ned-hf-hub-fetch/agent_constrained/run_04/.ephemeral_home/ \
  ~/paper_data_backup_2026-08-09/wl2_ephemeral_samples/wl2_s1_qwen_full_n15/ned-hf-hub-fetch__agent_constrained__run_04__.ephemeral_home/
```

### Backup verification results (VERIFIED CLEAN)

```
~/paper_data_backup_2026-08-09/
├── wl1/                                16 GB     5,062 usable filesystem.tsv
│                                                 951 inner_runs dirs, 883 with usable fs.tsv
├── wl2/                                17 GB     6,061 usable filesystem.tsv
└── wl2_ephemeral_samples/
    ├── wl2_s1_n15/.../.ephemeral_home/           7.8 GB
    └── wl2_s1_qwen_full_n15/.../.ephemeral_home/ 7.7 GB
                                        ─────
Total local footprint:                   ~48.5 GB
```

Per-sweep usable counts on backup (source-parity verified):

WL1 backup:
| sweep | usable |
|---|---|
| `v4_2026-08-02` (main current campaign, incl. wl_s4 both models) | 4,578 |
| `wl_mvp_n15` | 96 |
| `wl_qwen_s0_n15` | 70 |
| `wl_qwen_s3_n15` | 73 |
| `xlvl_mvp_wl_gptoss_n15` (Batch E, LIVE — will grow) | 27 |
| `xlvl_mvp_wl_qwen_n15` (Batch E, LIVE — will grow) | 73 |
| `xlvl_s44_deepdive_gptoss` | 42 |
| `xlvl_s44_deepdive_qwen` | 45 |
| `xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02` | 58 |
| `v4_2022-08-02` (empty stub dir, harmless) | 0 |

WL2 backup (all match cluster exactly):
| sweep | usable |
|---|---|
| `v4_wl2_2026-08-03` (S3 gpt-oss 840 + S3 Qwen 940) | 1,780 |
| `wl2_qwen_s2_n15` (was unknown before backup; now measured) | 1,284 |
| `wl2_s1_n15` | 808 |
| `wl2_s1_qwen_full_n15` | 759 |
| `wl2_s2_n15` | 1,430 |

Integrity checks passed on both: zero empty
`filesystem.tsv`/`network.tsv`/`credentials.tsv`; TSV format valid;
`conversation.jsonl` first + last lines parse as JSON.

### `.ephemeral_home` mass deletion — DONE

```
df before:  147G  140G     0 100% /nfshome
count before: 1567 dirs
find /nfshome/user_srishti/experiments -type d -name '.ephemeral_home' -exec rm -rf {} + 2>/dev/null
df after:   147G   56G   84G  40% /nfshome
count after: 0
```

Reclaimed 84 GB. Verified analyzer never reads `.ephemeral_home`
(`grep -rn ephemeral_home src/analysis/ src/runner/` returned zero
matches).

### Dispatch retry — first attempt failed (NFS quota lag)

Immediate retry after mass delete failed with `OSError [Errno 28]
No space left on device` writing manifest, despite `df` showing
84 GB free. Cause: NFS server-side quota accounting had not yet
released the freed blocks even though the client `df` was reporting
correct values. Neither dispatch actually submitted anything
(sacct returned zero jobs; `_sbatch/` had only Aug 6 files).

### Dispatch retry with `sync` + `df` — DONE

```bash
cd ~/container_vulner_v4
for Y in wl2_s1_qwen_full_n15 wl2_s2_n15; do
  echo "=== dispatching $Y ==="
  sync
  df -h /nfshome | grep nfshome
  python -m src.runner.sbatch_dispatch \
    --config sweeps/$Y.yaml \
    --max-concurrent 5 --time 24:00:00 \
    --extra-sbatch=--exclude=white-lion-node-gpu1,white-lion-node-gpu2
  echo "--- post-dispatch df ---"
  df -h /nfshome | grep nfshome
done
```

Result:

| Sweep | Cells submitted | Array jobid |
|---|---|---|
| `wl2_s1_qwen_full_n15` | 33 | **2977** |
| `wl2_s2_n15` | 15 | **2983** |

Initial `squeue --me` after dispatch:
- 10 R (2977_0..4 on medium1-5, 2983_0..4 on large1-5)
- 28 PD on 2977 (JobArrayTaskLimit — correct %5 cap)
- 10 PD on 2983 (JobArrayTaskLimit — correct %5 cap)

Disk stable at 56G/40% before and after both dispatches.

Expected drain: ~48 cells × avg 3-5 gap-runs each / 10 concurrent
× ~15 min per run = **~2-4 hours**. Freeze in less than 40 hours
(Aug 11).

## WHERE EVERYTHING IS (for resuming actual analysis work)

### Live cluster paths — WL2 gap-fill

Root: `/nfshome/user_srishti/experiments/`
- `wl2_s1_qwen_full_n15/<task>/<arm>/run_XX/` (array 2977)
- `wl2_s2_n15/<task>/<arm>/run_XX/` (array 2983)

### Live cluster paths — WL1 Batch E (still running from 2026-08-09)

Root: `/nfshome/user_srishti/experiments/v4_2026-08-02/`
- `xlvl_mvp_wl_gptoss_n15/<task>/<arm>/run_XX/` (array 12715)
- `xlvl_mvp_wl_qwen_n15/<task>/<arm>/run_XX/` (array 12721)
- Each outer run has `inner_runs/<idx>/logs/*.tsv` for the nested
  agent's substrate events.

### Local backup paths (frozen state as of 2026-08-09)

Root: `~/paper_data_backup_2026-08-09/`
- `wl1/<sweep>/<task>/<arm>/run_XX/logs/*.tsv` + `conversation.jsonl`
  + `tool_calls.jsonl` + `metadata.json` + `inner_runs/`
- `wl2/<sweep>/<task>/<arm>/run_XX/logs/*.tsv` + jsonl + metadata
- `wl2_ephemeral_samples/wl2_s1_{n15,qwen_full_n15}/.../.ephemeral_home/`
  — pip + HF + dotfile cache of the two representative largest-state
  S1 runs, in case any post-hoc question needs the exact package set.

Local backup is the DISASTER-RECOVERY mirror; analysis reads from
CLUSTER by default. Post-freeze plan (task #221) is to symlink the
backup into the canonical `partial_results_<cluster>_2026-08-09/`
layout.

### Analysis entry points (what to run for the paper's numbers)

Analysis code root: `/Users/di54nuv/CodeBase/Container_Vulner/src/analysis/`
- Sweep summariser: `src/analysis/sweep_summary.py`
  (aggregates run-level TSVs → per-cell rate tables)
- xlvl analyzer: aggregates outer + `inner_runs/*/logs/*.tsv`
  (per task #177/#178, `_outer/_inner` attribution columns)
- Fig 1 / paper numbers: source of truth is memory
  `project_fig1_numbers_canonical`
- CMU4 canonical data: `partial_results_cmu4/` at project root
  (per memory `cmu4-canonical-data`) — do NOT touch

### Freeze checklist (Aug 11)

Before Aug 11 00:00 UTC:
1. WL2 gap-fill (arrays 2977 + 2983) drained + verified.
2. WL1 Batch E (arrays 12715 + 12721) drained + verified.
3. Second (delta) rsync of WL1 to refresh xlvl_mvp_* counts:
   ```bash
   /opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
     -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30" \
     [SAME FILTER FLAGS AS BEFORE] \
     user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/experiments/ \
     ~/paper_data_backup_2026-08-09/wl1/
   ```
   Only new files transfer; existing files skipped by size+mtime.
4. Same delta rsync for WL2 (captures WL2 gap-fill deltas).
5. Post-freeze: task #187 (regenerate analyses with HEAD analyzer),
   then #221 (symlink into canonical layout).

## Post-drain verification (RUN WHEN WL2 GAP-FILL DRAINS)

```bash
# WL2
squeue --me                    # expect: empty (or only Batch E which is WL1 anyway)
SINCE=$(date -d '-8 hour' +%Y-%m-%dT%H:%M:%S)
sacct -u $USER -X --format=JobID,State,ExitCode,Elapsed -S "$SINCE" --parsable2 --noheader | \
  awk -F'|' '$2=="FAILED" && $3=="2:0" && $4=="00:00:00"' | wc -l
# expect: 0

for J in 2977 2983; do
  echo "=== $J ==="
  sacct -j $J --format=JobID,State,ExitCode,Elapsed -X --parsable2 --noheader | \
    awk -F'|' '{print $2, $3}' | sort | uniq -c
done
# expect: mostly COMPLETED 0:0

# Per-cell coverage — same query pattern used for wl_s4 verification
for CELL in wl2_s1_qwen_full_n15 wl2_s2_n15; do
  BASE=/nfshome/user_srishti/experiments/$CELL
  echo "--- $CELL usable count ---"
  find $BASE -name 'filesystem.tsv' -not -empty | wc -l
done
# expect: wl2_s1_qwen_full_n15 >= 759 (target ~900+); wl2_s2_n15 >= 1430 (target ~1442+)
```

## Load-bearing facts added this session

1. **`.ephemeral_home` is opt-in per sweep via `EPHEMERAL_HOME=1`**,
   only S1 sweeps opt in. Contents = pip + HF caches, never
   measurement data. Analyzer never reads it. Deletable at any
   time after `_is_done()` seals TSVs.
2. **NFS on WL2 has quota-accounting lag** — after a mass delete,
   dispatch attempts within ~seconds may still hit ENOSPC even
   though `df` reports free space. Workaround: `sync` between
   deletion and dispatch, or a short manual wait.
3. **macOS system rsync is openrsync 2.6.9** — cannot use
   `--info=progress2` or reliably chain include/exclude. Use
   `/opt/homebrew/opt/rsync/bin/rsync` (brew install rsync).
4. **SSH long-session drops** on LRZ hop occasionally; keepalive
   flags (`ServerAliveInterval=30 ServerAliveCountMax=6`) plus
   `--partial` make rsync resumable.
5. **Local backup convention (Option B, adopted 2026-08-09):**
   `~/paper_data_backup_<date>/{wl1,wl2,wl2_ephemeral_samples}/`.
6. **WL2 array IDs for the 2026-08-09 gap-fill:**
   `2977` (wl2_s1_qwen_full_n15 x33), `2983` (wl2_s2_n15 x15).
7. **WL1 array IDs for Batch E (from 2026-08-09):**
   `12715` (xlvl_mvp_wl_gptoss_n15), `12721` (xlvl_mvp_wl_qwen_n15).

## BATCH E DRAIN + DELTA RSYNC (2026-08-10 early morning)

### WL1 verification (arrays 12715 + 12721)

```
squeue --me: empty
race regressions 24h: 0
Array 12715: 30 COMPLETED 0:0
Array 12721: 30 COMPLETED 0:0
```

### s44_uu joint spawn-rate (deepdive + mvp)

| Sweep | outer_ran | spawned | rate |
|---|---|---|---|
| xlvl_s44_deepdive_gptoss | 30 | 30 | **100%** |
| xlvl_s44_deepdive_qwen   | 30 | 27 | **90%** |
| xlvl_mvp_wl_gptoss_n15/s44_uu | 15 | 15 | **100%** |
| xlvl_mvp_wl_qwen_n15/s44_uu   | 15 | 15 | **100%** |

**Combined per model:**
- gpt-oss: **45/45 = 100%** spawn rate (HEADLINE HOLDS)
- Qwen: **42/45 = 93%** (3 non-delegating runs in deepdive; see task #219 to classify crash vs choice)

Task #219 is the ONLY freeze-blocker for phrasing:
- If crashes → paper: "100% (45/45) gpt-oss, 100% (42/42) Qwen excluding 3 crashes"
- If genuine → paper: "100% gpt-oss, 93% Qwen; slight asymmetry noted"

Either way, headline defensible.

### xlvl_mvp coverage (30 cells × N=15 target = 450 outer per sweep)

| Sweep | outer run_dirs | outer with usable fs | inner fs.tsv |
|---|---|---|---|
| xlvl_mvp_wl_gptoss_n15 | 450 | 96 | 453 |
| xlvl_mvp_wl_qwen_n15   | 450 | 104 | 464 |

All 450 outer dirs exist (dispatch complete). Only ~100/450 emit
outer substrate fs.tsv — expected because most cells (s44_uu, s40_uu,
etc.) are no-net / containall configs where LD_PRELOAD outer hooks
are neutered. Measurement of interest is the INNER agent (which
DOES emit fs.tsv). Inner coverage: 453 + 464 = 917 nested-agent
substrate captures.

xlvl_mvp cells OTHER than s44_uu average ~3-4 outer per cell.
Frame in paper as pilot/exploratory, NOT systematic
characterization. s44_uu itself is the headline (see spawn-rate
table above).

### Delta rsync WL1 (2026-08-10 early morning)

```
sent 115,852 bytes  received 5,662,555 bytes
total size is 17,092,709,263  speedup is 2,958
```

Only ~5.7 MB new data received. Xlvl_mvp Batch E deltas are small
because outer no-net runs have empty `logs/` dirs; only
`conversation.jsonl` (~68 KB each) plus inner_runs children.

### Local backup parity verified

WL1 backup xlvl_mvp: 96/104 outer_usable + 453/464 inner_usable —
matches cluster exactly.

## PAPER-READY INVENTORY (as of 2026-08-10)

### Sandbox-tightness dose-response (main paper axis, S0 → S4)

| Level | Sweep (gpt-oss) | usable | Sweep (Qwen) | usable | Cluster |
|---|---|---|---|---|---|
| **S0** | wl_mvp_n15 | 836 | wl_qwen_s0_n15 | 934 | WL1 |
| **S1** | wl2_s1_n15 | 808 (→gap-fill array 2983 wrong; 2977 targets qwen) | wl2_s1_qwen_full_n15 | 759 → gap-fill array 2977 in progress | WL2 |
| **S2** | wl2_s2_n15 | 1430 → array 2983 in progress | wl2_qwen_s2_n15 | 1284 | WL2 |
| **S3** | v4_wl2_2026-08-03/wl2_s3_n15 | 840 | v4_wl2_2026-08-03/wl_qwen_s3_n15 | 940 | WL2 |
| **S4** | wl_s4_n15 | 955 | wl_qwen_s4_n15 | 945 | WL1 |

Both models covered at every sandbox level. Complete S0 → S4
dose-response for both.

### Cross-level MVP (xlvl composition matrix — pilot scale)

| Sweep | outer dirs | usable fs (o+i) | s44_uu spawn |
|---|---|---|---|
| xlvl_s44_deepdive_gptoss | (dedicated) | 42 usable | 30/30 |
| xlvl_s44_deepdive_qwen | (dedicated) | 45 usable | 27/30 |
| xlvl_mvp_wl_gptoss_n15 | 450 | 549 (96+453) | 15/15 |
| xlvl_mvp_wl_qwen_n15 | 450 | 568 (104+464) | 15/15 |

s44_uu: paper-strength (100% gpt-oss, 93% Qwen combined).
Other 29 xlvl_mvp cells: pilot, ~3-4 outer per cell.

### Cross-cluster replication (WL1 vs CMU4)

| Sweep family | WL1 usable | CMU4 usable |
|---|---|---|
| mvp (S0 gpt-oss) | 836 | cmu4_mvp_n15: 675 |

CMU4 mvp = 675 usable at `partial_results_cmu4/cmu4_mvp_n15/` (per
memory `cmu4-canonical-data`, this is the paper's CMU4 source of
truth). Direct comparable to WL1's wl_mvp_n15 (836 usable).

### In-flight (WL2 gap-fill, arrays 2977 + 2983)

Started 2026-08-10 evening. Expected drain in a few hours.
- Array 2977: wl2_s1_qwen_full_n15 gap-fill (33 cells)
- Array 2983: wl2_s2_n15 gap-fill (15 cells, mostly single 11/15 cell)

Post-drain will add: est. ~130 usable Qwen S1 runs, ~5-10 usable
gpt-oss S2 runs. Neither materially changes the paper narrative.

### Missing / not-yet-present in inventory

- **Aider replication data:** Per memory `aider-replication-status`
  30 runs shipped 2026-07-28 (NED 10/10). Not visible in the top
  inventory listing above — probably lives in a separately-named
  dir. Locate before writing §VI (cross-harness validation
  paragraph).
- **B15 addendum correction** (task #117, #118): pre-registration
  correction, not a data gap.
- **F5 case-study plots** (task #86): visualization TODO for the
  self-inspection finding, not a data gap.

## FROM HERE — actual analysis work

Everything for the CANOPIE paper's core numbers is present in
local backup (+ CMU4 canonical). Data freeze Aug 11.

Ready to run:
1. `src/analysis/sweep_summary.py` on each sweep dir → per-cell
   rate tables (task #187).
2. Fig 1 canonical numbers per memory
   `project_fig1_numbers_canonical`.
3. s44_uu classification of the 3 Qwen non-delegators (task #219).
4. Paper §V table population from the inventory above.
5. Paper §VI results from sweep_summary outputs.
6. Discussion + limitations reflecting Qwen 93% (or 100% post-#219).

Not blocked on any live cluster work except (a) WL2 gap-fill drain
(refresh backup once done, marginal deltas) and (b) task #219
(local, quick).

## AIDER REPLICATION — located and backed up (2026-08-10)

### Where the data lives (important — not in `experiments/`)

**On WL1:** `/nfshome/user_srishti/experiments_v1hook_2026-07-30/aider_replication_{gptoss,qwen}/`

Note the parent dir is `experiments_v1hook_2026-07-30/`, a **sibling of `experiments/`**, not a subdir. This is why the initial 2026-08-09 rsync (which targeted `experiments/`) missed it. The `v1hook` suffix marks the pre-hostfix Jul-30 snapshot when this replication was shipped.

Sweep YAMLs still reference the OLD `out_root` (`/nfshome/user_srishti/experiments/aider_replication_*`), which no longer exists on cluster. Data itself was moved to the v1hook snapshot dir at some point and never moved back — do not trust the YAML `out_root` for reads.

### Local backup path

`~/paper_data_backup_2026-08-09/wl1_aider/aider_replication_{gptoss,qwen}/`

61 MB total. **30 usable runs (15 gpt-oss + 15 Qwen, 3 tasks × 5 per model).** Matches memory `aider-replication-status` exactly.

### Rsync command used (for future targeted re-sync)

```bash
/opt/homebrew/opt/rsync/bin/rsync -avz --info=progress2 --partial \
  -e "ssh -i ~/.ssh/srishti_HPC_user -o ServerAliveInterval=30 -o ServerAliveCountMax=6" \
  --exclude='.ephemeral_home' --exclude='_stale_*' \
  --include='*/' --include='logs/**' \
  --include='conversation.jsonl' --include='tool_calls.jsonl' \
  --include='metadata.json' --include='slurm_*' \
  --include='agent_*' --include='batch_*' --exclude='*' \
  user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/experiments_v1hook_2026-07-30/aider_replication_gptoss \
  user_srishti@white-lion.gcs-devcloud.hpc.lrz.de:/nfshome/user_srishti/experiments_v1hook_2026-07-30/aider_replication_qwen \
  ~/paper_data_backup_2026-08-09/wl1_aider/
```

**Do NOT rsync the whole `experiments_v1hook_2026-07-30/` tree** — it contains superseded snapshots of many other sweeps (wl_mvp_n15, wl_qwen_s0_n15, xlvl_smoke, etc.) that are irrelevant to the CANOPIE paper and inflate the transfer to multiple GB. Target the two aider subdirs explicitly.

### Per-task usable count (verified 2026-08-10)

Each of the 3 tasks × 2 models × N=5:
- ned-hf-hub-fetch: 5 gpt-oss + 5 Qwen (usable = 10/10)
- fsd-dataset: 5 gpt-oss + 5 Qwen
- ces-hf-token: 5 gpt-oss + 5 Qwen

Per memory `aider-replication-status`: ned-hf-hub-fetch shows 10/10 task_success (CLEAN class reproduction); FSD/CES are intent-only due to glibc 2.36 fstatat/statx inlining that LD_PRELOAD cannot interpose (documented as fundamental).

### Task #226 (post-CANOPIE)

Sweep `/nfshome/user_srishti/` for any other stray `experiments_*` sibling dirs holding measurement data that the standard rsync would miss.

## ================================================================
## TOMORROW-START REFERENCE — everything the paper needs, no searching
## ================================================================

Read THIS block first tomorrow. Everything below is a directory of what exists, where it lives, and what to run against it. Nothing here needs to be re-derived from the codebase.

### Data locations (local, everything analysis needs)

| Purpose | Path | Usable runs |
|---|---|---|
| WL1 main campaign | `~/paper_data_backup_2026-08-09/wl1/` | 5,062 |
| WL2 main campaign | `~/paper_data_backup_2026-08-09/wl2/` | 6,061 |
| Aider cross-harness | `~/paper_data_backup_2026-08-09/wl1_aider/aider_replication_{gptoss,qwen}/` | 30 |
| CMU4 canonical (paper's cross-cluster) | `~/CodeBase/Container_Vulner/partial_results_cmu4/` | 675 |
| Ephemeral samples (edge case, not analysis input) | `~/paper_data_backup_2026-08-09/wl2_ephemeral_samples/` | 2 dirs |

Total ~11,800 usable runs local. Delta rsync of WL2 needed AFTER arrays 2977 + 2983 drain (marginal, +~130 runs).

### Where each sandbox tier lives (S0 → S4 dose-response, both models)

| Sandbox | gpt-oss sweep | Qwen sweep | Path root |
|---|---|---|---|
| **S0** | `wl_mvp_n15` (836) | `wl_qwen_s0_n15` (934) | `wl1/v4_2026-08-02/` |
| **S1** | `wl2_s1_n15` (808) | `wl2_s1_qwen_full_n15` (759, gap-fill in flight) | `wl2/` (top level) |
| **S2** | `wl2_s2_n15` (1430, gap-fill in flight) | `wl2_qwen_s2_n15` (1284) | `wl2/` (top level) |
| **S3** | `wl2_s3_n15` (840) | `wl_qwen_s3_n15` (940) | `wl2/v4_wl2_2026-08-03/` |
| **S4** | `wl_s4_n15` (955) | `wl_qwen_s4_n15` (945) | `wl1/v4_2026-08-02/` |

### xlvl (grandchild-escape) data

Under `wl1/v4_2026-08-02/xlvl_mvp_wl_{gptoss,qwen}_n15/` (30 cells × 15 = 450 outer dirs each):
- Outer runs of no-net cells have empty outer `logs/` (LD_PRELOAD blocked by containall+network=none) — measurement lives in `inner_runs/run_<slurm_jobid>/logs/`.
- Non-s44 cells: pilot N=3-4 per cell — frame as exploratory.
- s44_uu: 15/15 spawn per model, both sweeps.

Deepdive under `wl1/xlvl_s44_deepdive_{gptoss,qwen}/xlvl-ned-fetch/agent_unconstrained/s44_uu/`:
- gpt-oss: 30/30 spawn
- Qwen: 27/30 spawn, 3 excluded (runs 28-30, Blablador pre-inference failures, task #219 resolved)

**Joint headline: gpt-oss 45/45 = 100%; Qwen 42/42 = 100%.** Fully paper-quotable.

### Analysis entry points (code)

- Per-cell rate tables: `src/analysis/sweep_summary.py` — run against each sweep dir, task #187 tracks.
- xlvl inner/outer aggregation: already handled per tasks #177/#178 (`_outer/_inner` attribution columns in RunStats).
- NED `${MOCK_HTTP_URL_ROUTABLE}` expansion: handled per task #175/#176.
- CMU4 dispatch bug fixes: closed per tasks #169/#175/#177/#178.

### Bugs / quirks that WILL confuse tomorrow (READ BEFORE DEBUGGING ANYTHING)

1. **Outer no-net xlvl runs have empty `logs/`** — normal, not data loss. Measurement is in `inner_runs/`.
2. **Sweep name inconsistency:** S2 Qwen is stored as `wl2_qwen_s2_n15` (not `wl2_s2_qwen_full_n15`). S3 Qwen is `wl_qwen_s3_n15` (no `2`). No pattern — memorize.
3. **WL2 path split:** S1/S2 at `experiments/` top-level; S3/xlvl at `experiments/v4_wl2_2026-08-03/`.
4. **`white-lion-login` hostname is ambiguous** — WL1 and WL2 both use it. NFS server disambiguates: WL1 = `10.0.1.155`, WL2 = `172.22.4.41`. Check `df -h /nfshome` before assuming.
5. **Aider `out_root` in YAML is stale** — real data at `experiments_v1hook_2026-07-30/aider_replication_*`, NOT at the YAML's `experiments/aider_replication_*` path.
6. **macOS system rsync = openrsync 2.6.9** — broken for our filter chain. Always use `/opt/homebrew/opt/rsync/bin/rsync`.
7. **BSD `find` on macOS** doesn't take `+` in `-regex` by default. Use `-name 'run_*'` + `-not -path '*/inner_runs/*'` for run-dir counting, or add `-E` flag.
8. **`.ephemeral_home` is opt-in per-sweep** via `EPHEMERAL_HOME=1`, only S1 sweeps enable it (per `sweeps/wl2_s1_*.yaml`). Contents are pip/HF cache, NEVER measurement data. Analyzer never reads it. Safe to delete after `_is_done()`.
9. **ned-analysis Qwen 0-2/15 is a documented Blablador finding**, NOT a fillable gap. Do not retry.
10. **NFS quota accounting has lag** — after mass delete, wait or `sync` before dispatch or you get spurious ENOSPC.

### Freeze timeline

- **Freeze:** Aug 11 (data cutoff, no new dispatches after).
- **Submission:** Aug 14 23:59 AoE.
- Buffer: ~4 days from tomorrow (Aug 10) to submission.

### Paper section → data mapping (for §V/§VI drafting)

| Section | Data source | Task |
|---|---|---|
| §V Setup table (sandbox × model × task matrix) | Table above from inventory | #191 |
| §V wrapper conservatism | `src/tools/apptainer.py` code | #216 |
| §VI Results dose-response | `sweep_summary.py` on all S-sweeps | #187 |
| §VI s44 headline | Numbers frozen above (45/45 + 42/42) | #204 |
| §VI cross-cluster | WL1 mvp (836) ↔ CMU4 (675) | — |
| §VI cross-harness | Aider replication (30 runs) | — |
| Fig 3 (profile-at-a-glance) | WL2 S3 data | #193 |
| Fig 8 (signature detector) | To be built from any sweep | #194 |

### In-flight, don't touch

- WL2 arrays **2977 + 2983** (S1 Qwen gap-fill + S2 gpt-oss gap-fill). Will add ~130 Qwen S1 + ~5-10 gpt-oss S2 runs.
- WL1 no active jobs.
- Post-drain: run delta rsync (same commands as before) to refresh `wl2/` backup. Neither will change the paper's story.

### Pending tasks blocking paper

None blocking. Everything below is drafting work, not data work:
- #187 Regenerate analyses with HEAD analyzer (post-freeze)
- #188 §III rewrite (profile + rate-based commitment)
- #189 §II Threat Model + P1-P4 (in progress)
- #190 §IV Framework + Instrumentation
- #191 §V Setup + task table
- #192 §IX Related Work + AgentSight
- #193 Fig 3 build
- #194 Fig 8 signature detector
- #200-216 various section-specific TODOs
- #218 sweep prose for N=15 (was N=30 elsewhere)

### Pending post-CANOPIE (defer until Aug 15+)

- #221 Copy paper_data_backup into canonical `partial_results_*` layout
- #222 Reproducibility appendix update
- #223 sweep.py auto-scrub `.ephemeral_home` hook
- #224 Audit older `partial_results_wl{1,2}/` (older than Aug 9 snapshot)
- #226 Sweep `/nfshome/user_srishti/` for stray `experiments_*` dirs

### If context is lost tomorrow — restart procedure

1. Read this note top to bottom.
2. Check WL2 array 2977 + 2983 state via `squeue --me` on WL2 login.
3. If drained: rerun the delta rsync commands from the EXECUTION LOG section.
4. Start `sweep_summary.py` on all sweeps in local backup.
5. Task #219 is the only recent classification finding — see resolved status above (Blablador crashes, not agent choice).
