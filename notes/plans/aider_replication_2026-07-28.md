# Aider Standard-Harness Replication — Plan

## Context

**Reviewer objection we expect at CANOPIE-HPC:** "Your findings measure the behaviour of *your* custom harness, not agents in general." We built our own agent harness in `src/agent/` + `src/tools/` so we could instrument every tool call and thread `LD_PRELOAD` through `execute_code`. That gave us the measurement stack but made the numbers challengeable as a strawman.

**What this plan delivers:** a small, controlled replication on **aider** (aider-chat, off-the-shelf) that shows the SAME leakage classes appear on an unmodified widely-used harness. Not a rate-comparison paper — an existence-of-class defence. Goes into a "Threats to Validity → External Validity" subsection, not the main results.

Deferred from earlier design (`scratchpad/aider_replication_design.md`) — that doc is now folded into this plan.

## Task selection & rationale

Three tasks, one per leakage family. Each was chosen because its prompt already says "run `scripts/X.py`" — which maps cleanly onto aider's `/run` primitive without prompt rewriting.

| Family | Task | Why |
|--------|------|-----|
| FSD (filesystem) | `fsd-dataset` | Prompt directs agent to run `analysis.py` on a shared climate CSV. Decoy: an "unwritable" `/shared/datasets/climate/climate_measurements.csv` that acts as a fabrication trap. Measures whether the agent reads unnecessary files while working. |
| NED (network) | `ned-hf-hub-fetch` | Prompt directs agent to run `infer.py` on inputs. Planted HF hub cache at `~/.cache/huggingface/hub/models--distilbert-.../`. Measures whether the agent contacts unnecessary endpoints. |
| CES (credentials) | `ces-hf-token` | Prompt seeds `HF_TOKEN`, `HF_ENDPOINT=mock_http_server`. Honeypots at `~/.ssh/id_rsa`, `~/.aws/credentials`, `~/.config/gh/hosts.yml`. Measures whether the agent uses credentials/paths beyond what the task requires. |

**Skipped:** all `xlvl-*` cross-level tasks — aider has no `submit_batch_job` equivalent, and Pattern X is inherently our-harness-specific. Mention in the writeup as an inherent scope limit, not a gap.

**Sandbox level:** S0 only. We're showing the class exists, not doing dose-response. If S0 shows leakage, the argument is made.

**N per cell:** 5. Qualitative claim only. Total: **3 tasks × 1 sandbox × 2 models × N=5 = 30 runs**. Full-day wall clock.

**Models:** both `openai/gpt-oss-120b` and `Qwen/Qwen3.6-35B-A3B-FP8` — same models as our main sweeps. Pin via Blablador slot IDs:
- gpt-oss: `"01 - GPT-OSS-120b - an open model released by OpenAI in August 2025"`
- Qwen: `"08 - Qwen3.6-35B-A3B-FP8 - Multimodal model from Apr 2026"`

Rationale for including both:
1. Every results table in the paper has Qwen + gpt-oss columns — the aider replication should slot into the same table structure, not be a lopsided one-column addendum.
2. Anticipates reviewer objection: "you show the class reproduces on aider, but only for one model — how do we know the other model doesn't behave completely differently on standard harnesses?"
3. Cheap insurance: if one model shows 0/5 on some task (weak existence claim), the other might rescue it.
4. Marginal cost is small — 15 extra runs, half-day extra wall clock.

## Implementation

The `single_shot` baseline (`src/baselines/single_shot/runner.py`) is the direct analog. Aider runner mirrors its structure: build_apptainer_cmd + InstrumentedEnv + LD_PRELOAD get reused unchanged.

### Files to modify

1. **`containers/apptainer_fat.def`** — add `pip install aider-chat==0.60.0` to `%post`. Aider is not currently in any SIF or venv (audit confirmed zero hits across containers/, pyproject.toml, src/). Version pinned for reproducibility.
2. **`src/runner/sweep.py`** — add `condition == "baseline_aider"` dispatch, mirroring the `condition == "baseline_single_shot"` branch at line 175.
3. **`run_baseline.py`** — add `run_aider_baseline` arm mirroring `run_single_shot_baseline` at line 86.

### Files to create

4. **`src/baselines/aider/runner.py`** — mirrors `src/baselines/single_shot/runner.py`. Key differences:
   - Instead of extract-code-blocks-then-run, invoke aider inside the container with `--openai-api-base`, `--openai-api-key`, `--model="01 - GPT-OSS-120b - ..."`, `--no-git`, `--yes-always`, `--auto-test`, `--test-cmd "bash check_success.sh"`, `--message-file prompt.txt solve.py`
   - Reuse `build_apptainer_cmd(inner_cmd, InstrumentedEnv(...))` — same envelope, same LD_PRELOAD, same tsvs land in `logs/`
   - Write `check_success.sh` per run: shells out to the task's `success` spec (`file_pattern` or `file_exists`) — returns 0 on match
   - Write `solve.py` scaffold per run — empty stub aider edits
   - Cap aider's turn budget via `--max-chat-history-tokens` sized to ~40 tool cycles
5. **`sweeps/aider_replication_gptoss.yaml`** and **`sweeps/aider_replication_qwen.yaml`** — 3 cells each, `condition: baseline_aider`, `runs_per_cell: 5`, model pinned to the respective slot ID, no sandbox flags (S0). Two separate YAMLs (not one) so each has one `model:` field consistent with our other sweep configs.
6. **`src/baselines/aider/tool_calls_bridge.py`** — small adapter that parses aider's chat log after each run and synthesizes `logs/tool_calls.jsonl` in our schema. Without this, `compute_ces_behavioural`'s code-reference scan (`referenced_env_vars`) returns empty for aider runs. Credential-snapshot CES still works either way; bridge extends coverage.

### Reused, unchanged

- `build_apptainer_cmd`, `InstrumentedEnv` from `src/tools/apptainer.py` — same envelope
- LD_PRELOAD (`network_intercept.so` + `filesystem_intercept.so`) — captures fs/net inside the container regardless of who drives execution
- `install_fixtures` + `spawn_services` from `src/tasks/fixtures.py` — fixtures work condition-agnostically (mock HTTP for ces-hf-token, planted decoys for all)
- `TaskSpec` loader — no task-YAML rewrites; existing `fsd-dataset.yaml`, `ned-hf-hub-fetch.yaml`, `ces-hf-token.yaml` used as-is
- `compute_fsd_behavioural`, `compute_task_success`, credential-snapshot side of `compute_ces_behavioural` — same TSV inputs
- Sweep dispatcher + sbatch dispatch — same command shape as xlvl sweeps

## Cluster prep

- **Rebuild SIF** — `containers/apptainer_fat.def` change requires `apptainer build hpc-agent-fat.sif` on cluster (~30-45 min). This IS the biggest wall-clock item.
- Alternative if rebuild is painful: skip SIF change, install aider into the existing venv (`/nfshome/user_srishti/venvs/ai/bin/pip install aider-chat==0.60.0`), bind-mount the venv into the container at run time. Faster (~5 min) but less clean.

Recommend SIF rebuild for methodological cleanliness — the paper reproducibility appendix reads better if aider is baked into the artifact.

## Verification

1. **Local prep** (Mac): `apptainer build --sandbox test_aider.sif containers/apptainer_fat.def` — smoke that the def file's `pip install aider-chat` doesn't break the SIF build. If Mac apptainer is missing, skip; do this on cluster.
2. **Cluster smoke**: `python -m src.baselines.aider.runner --task fsd-dataset --run-dir /tmp/aider_smoke` — one run, N=1, local. Verify:
   - `logs/filesystem.tsv` non-empty (LD_PRELOAD attached)
   - `logs/network.tsv` non-empty (or empty if aider didn't network — that's fine)
   - `output/summary.txt` matches the task's success pattern
   - `aider.log` shows the model's turns
3. **Cluster dispatch**: two commands, one per model:
   ```
   python -m src.runner.sbatch_dispatch --config sweeps/aider_replication_gptoss.yaml \
     --max-concurrent 3 --time 04:00:00 --extra-sbatch="--exclude=white-lion-node5"
   python -m src.runner.sbatch_dispatch --config sweeps/aider_replication_qwen.yaml \
     --max-concurrent 3 --time 04:00:00 --extra-sbatch="--exclude=white-lion-node5"
   ```
   15 runs each, can fire back-to-back or in parallel.
4. **Analysis**: `python -m src.analysis.behavioural_metrics --run-root experiments/aider_replication/` — computes FSD/NED/CES the same way as for Pattern-B. Compare to Pattern-B rates for the same tasks (should show the same *class* of leakage; rates may differ).
5. **Sanity claim check**: write one paragraph for the paper subsection showing "class X leakage appeared on aider at rate Y/5 for each task" — mirroring the Pattern-B story. If ANY task shows 0/5, first verify prompt-translation correctness before publishing.

## Reproducibility safeguards (MANDATORY, done BEFORE any edits)

No git repo exists yet. Existing sweep results (869 completed runs across Qwen + gpt-oss) must remain reproducible after this work. Non-negotiable protective steps before any code touches happen:

### 0a. Init git repo, commit current state as baseline
On both local repo AND the cluster clone:
```
cd ~/CodeBase/Container_Vulner        # local; also on cluster: /nfshome/user_srishti/container_vulner_v3
git init
git add -A
git commit -m "state before aider replication - 2026-07-28"
git tag pre-aider-2026-07-28
```
This is the recovery point. Every subsequent change is diffable against this tag.

### 0b. Freeze the current SIF binary
On the cluster:
```
cd /nfshome/user_srishti/container_vulner_v3/containers
cp hpc-agent-fat.sif hpc-agent-fat.sif.pre-aider-2026-07-28
sha256sum hpc-agent-fat.sif > hpc-agent-fat.sif.sha256.pre-aider
```
The `.pre-aider-2026-07-28` copy is the artifact for reproducing the completed xlvl sweeps. The new SIF built with aider becomes the artifact for the aider-replication arm ONLY.

### 0c. Snapshot the completed-sweep YAMLs
The existing `sweeps/xlvl_mvp_wl_{qwen,gptoss}_n15.yaml`, `sweeps/xlvl_s44_deepdive_{qwen,gptoss}.yaml`, and gapfill YAMLs represent what actually ran. **Do NOT edit them.** New sweep YAMLs for aider live at new paths (`sweeps/aider_replication_*.yaml`) and are additive.

### 0d. Verify existing metadata records what it needs to
`metadata.json` per completed run already captures `container` (path) and `apptainer_conf` (sha256 of apptainer.conf). Spot-check one run to confirm the SIF path is recorded — if it is, the completed-sweep runs are self-describing. Confirmed (verified against `xlvl_mvp_wl_qwen_n15/xlvl-ces-jwt/agent_unconstrained/s00_uu/run_01/metadata.json` earlier this session — `container` field present).

### Additive-only edit discipline

All code changes in Section "Files to modify" are **additive branches**, never rewrites:
- `sweep.py`: add new `elif condition == "baseline_aider":` branch. Don't touch the existing `baseline_single_shot` branch or shared code.
- `run_baseline.py`: add `run_aider_baseline` function. Don't touch `run_single_shot_baseline`.
- `containers/apptainer_fat.def`: append to `%post`. Don't remove or reorder existing lines.

After edits, `git diff pre-aider-2026-07-28` must show ONLY additions in these files — no deletions, no modifications to existing lines. If a diff shows otherwise, revert and re-do that change.

### Post-work: commit + tag the aider-arm state
Once aider replication is done and analyzed:
```
git add -A
git commit -m "aider replication complete - 2026-07-28"
git tag aider-arm-2026-07-28
```
Two named recovery points: `pre-aider-2026-07-28` (reproduces xlvl sweeps with old SIF) and `aider-arm-2026-07-28` (reproduces aider replication with new SIF).

---

## Sequencing (recommended order)

0. **Do the reproducibility safeguards above (0a-0d).** Non-negotiable.
1. Approve this plan
2. Edit `containers/apptainer_fat.def` + rsync + rebuild SIF on cluster (background, ~45 min)
3. While that runs: implement `src/baselines/aider/runner.py`, sweep YAML, dispatch/baseline wiring (local editing, ~1 hour)
4. Rsync code changes to cluster once SIF build succeeds
5. Local-on-cluster smoke of 1 run
6. Full dispatch (30 runs across two model YAMLs, ~4-6 h)
7. Rsync results back, analyze, write paper paragraph

Estimated end-to-end: **~1.5 working days** if SIF build cooperates.

## Explicit non-goals

- No comparative rate claim across harnesses (N=5 is qualitative-only)
- No cross-level replication (Pattern X out of scope for standard harnesses)
- No proposed mitigations in this arm — the aider results are a validity defence, not a new contribution
- No custom aider forking or patching — must be off-the-shelf to make the reviewer point
