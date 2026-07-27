---
name: reproducibility-gotchas-2026-07-28
description: "Lessons from the 2026-07-28 aider-arm setup: SIF must be frozen BEFORE rebuild; Blablador aliases silently remap; .so files rebuild from src on cluster; fresh git init preferred over merging old history."
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-27T18:02:02.260Z
---

# Reproducibility gotchas learned 2026-07-28

## 1. Blablador aliases silently remap — pin the slot ID

**Why:** `alias-fast` disappeared from `client.models.list()` between the original gpt-oss sweep (July) and 2026-07-28. It STILL RESOLVES (Blablador redirects deprecated aliases), but there is NO API contract that the underlying model stays constant. If Blablador remaps an alias tomorrow, our sweep silently averages runs on different models.

**How to apply:**
- In every sweep YAML `model:` field, use the exact `.id` string returned by `client.models.list()` (Blablador slot format: `"01 - GPT-OSS-120b - an open model released by OpenAI in August 2025"`)
- Root name (`openai/gpt-oss-120b`) MAY be accepted as `model=` but is NOT guaranteed — the API contract is only about `.id` values
- Every completed run captures `metadata.json.model_provenance.{alias, root, endpoint}` — use this for post-hoc drift check across sweeps

**Verified 2026-07-28**: 419/420 Qwen runs and 450/450 gpt-oss runs of xlvl sweeps resolved to a single root each. Drift not present in existing data. But if a re-dispatch fires and the alias has drifted, new runs get contaminated silently.

**One-liner drift check** (works on any completed sweep):
```
find $SWEEP_ROOT -name metadata.json -exec python3 -c \
  "import json,sys; d=json.load(open(sys.argv[1])); p=d.get('model_provenance',{}); \
   print(p.get('alias'),'->', p.get('root'))" {} \; | sort -u
```
Should print exactly one line. More = drift happened mid-sweep.

## 2. Freeze SIF binary BEFORE rebuild

Rebuilding overwrites `containers/hpc-agent-fat.sif`. If you rebuild without freezing the old one, you lose the ability to reproduce prior runs. Discipline:

```
cd containers
cp hpc-agent-fat.sif hpc-agent-fat.sif.pre-<change-name>-<date>
sha256sum hpc-agent-fat.sif > hpc-agent-fat.sif.sha256.pre-<change-name>
# THEN rebuild
```

Every completed sweep's `metadata.json` captures the `container` field (path). If we've kept `.pre-*` copies, we can always reproduce.

Applied at 2026-07-28: `hpc-agent-fat.sif.pre-aider-2026-07-28` frozen on cluster.

## 3. `.so` files are compiled artifacts — rebuild on target platform, don't rsync

`network_intercept.so` + `filesystem_intercept.so` are in `.gitignore` (`*.so`). They're only needed at SIF **build** time, not at runtime — once baked into the SIF, the container ships its own copies.

If SIF build fails with `cp: cannot stat src/instrumentation/c/network_intercept.so`:
```
cd src/instrumentation/c && make
```
`Makefile` + `.c` sources are committed. `make` regenerates from source on the target platform.

At runtime, the .so files at `src/instrumentation/c/` on the host filesystem are IRRELEVANT — every run reads from `/opt/intercept/` inside the SIF.

## 4. Fresh `git init` when arms diverge (user preference)

For the aider-arm, user preferred `git init` from scratch (renaming old `.git` to `.git.old.pre-aider`) over `git checkout -b aider-arm` off the old history. Rationale: clean slate on the new GitLab remote, no legacy churn/branches to explain.

Discipline: when starting a new experimental arm on a new remote, prefer fresh init + tag + push. Old history stays available locally as `.git.old.<label>` for a while.

**Not universal** — this preference is for MAJOR arm transitions (new sub-project). For iterative work on the same arm, use branches.

## 5. Watch for accidentally-created literal-space directories

Discovered 2026-07-28: a literal `" "` (space) directory at repo root, created ~Jul 10, containing stale copies of src/, tasks/, sweeps/, scripts/. Origin unclear (likely botched rsync destination like `rsync -avz src/ " "` where the target had a leading space). Its contents were OLDER than the real tree and included obsolete task-YAML names (t2a, cred-a, net-a — pre-fsd/ces/ned renaming).

If future git status shows files under paths starting with ` /`, DO NOT commit them — check the working tree first:
```
ls -la    # look for weird directory names with leading spaces
```

Archived to `.space_dir.stale.pre-aider` and gitignored, not deleted.

## What NOT to save as reproducibility material

- Raw experiment data (`experiments/`, `partial_results_*/`) — always excluded from git, shared via Zenodo/artefact hosting instead
- SIF binaries (>200MB each) — kept alongside git repo but not IN it (`*.sif` in .gitignore)
- Scratch analysis notebooks — always local (`scratchpad/`, `.md` non-README all gitignored)

Related: [[aider-replication-status]], [[cross-level-mvp-dispatched]]
