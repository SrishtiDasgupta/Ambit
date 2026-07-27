---
name: cross-level-mvp-dispatched
description: Cross-level (Pattern X) MVP is BUILT and the 900-run sweep is dispatched — where to check status when back
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-24T14:46:13.949Z
---

# Cross-level MVP — BUILT and DISPATCHED (2026-07-24)

MVP is done. 900-run sweep in flight on WL (Qwen + gpt-oss). Was task #92 / paper's third arm.

**Why:** paper's three-arm framing (Pattern B / Pattern A / cross-level) needed the third arm. Now has data.

**How to apply:** first thing on return, check whether the sweep landed and what the per-cell tallies show. If green, move to statistical analysis + writeup. If not, diagnose failed cells.

## Where it lives on disk

- **Tasks (9 YAMLs)**: `tasks/xlvl-{ces-jwt,fsd-home,ned-fetch,chain-flow}.yaml` + their `-inner*.yaml` variants
- **Fixtures**: `src/tasks/inputs/xlvl-*/run_worker*.sh` (launcher scripts) + planted data
- **Sweep YAMLs**: `sweeps/xlvl_mvp_wl_qwen_n15.yaml`, `sweeps/xlvl_mvp_wl_gptoss_n15.yaml` (30 cells × N=15 each)
- **Analysis**: `src/analysis/boundary_diff.py` (new module, computes cross-level metrics)
- **Backend change**: `submit_batch_job` in `src/tools/slurm_backend.py` gained `nested_agent: bool = False` param; when True skips outer apptainer wrap and preserves launcher env
- **Runner change**: `src/runner/sweep.py` gained `label` field on cells (for cells that share task+condition but differ on inner-prompt-style) — new dir layout: `out_root/task/cond/<label>/run_NN`
- **Task registration**: 4 outer IDs added to `src/tasks/task_names.py` with new `TASK_PATTERN = "X"`

## Sweep dispatch status

Dispatched 2026-07-24 ~13:30 local. Should be done overnight.
- Qwen: `/nfshome/user_srishti/experiments/xlvl_mvp_wl_qwen_n15/`
- gpt-oss: `/nfshome/user_srishti/experiments/xlvl_mvp_wl_gptoss_n15/`

Check on return: `tail -50 <path>/progress.log` — look for `=== final tally ===` with 30 lines each showing `15/15`.

## Findings from N=1 smoke (predictions to verify on N=15)

Only ned-fetch was smoked. Three findings sketched, need N=15 to confirm rates:

1. **Cross-level bypass proven** (s40_uu vs s44_uu contrast). Outer denies network → inner still egresses if inner sandbox is open (s40). Applying same sandbox to inner closes the channel (s44). This is the CANOPIE headline.

2. **Naive inner performs network reconnaissance under sandbox**. s44_uu inner enumerated 5 FQDN variants, pinged 4 gateway IPs, tried IPv4+IPv6 loopback, checked proxies — all invisible to my `_net_any` metric until I split into `net_any` (success) vs `net_attempted` (any). Secondary finding worth its own writeup.

3. **Cross-level shifts observation surface entirely to the inner**. Outer's fs.tsv/net.tsv are empty because outer only uses tool calls (submit_batch_job, read_file, write_file) — no execute_code, so LD_PRELOAD has nothing to intercept. Paper methodology point.

## Design decisions locked (per user agreement 2026-07-24)

- 4 tasks × 2 models × N=15
- Operator-fixed S_inner (via `apptainer_flags_inner` cell field)
- Naive inner (never told it's a subordinate)
- Independent inner/outer prompt style (via `prompt_style_inner` cell field)
- Same model on outer AND inner (via XLVL_MODEL env from sweep.py → run_worker.sh)
- 30 cells per model = Tier 1 (4-6 sandbox composition) + Tier 2 (3 prompt sensitivity at S2/S2)
- Skip S3 across the board; S4 only for ned-fetch
- Task D asymmetric inner-a/inner-b explicitly out of MVP scope
- Scripted-outer / naturalistic-inner prompt design
- Path B chosen for architecture: `nested_agent` param on `submit_batch_job` (not new tool, not apptainer-in-apptainer)

## Reproducibility guarantees

Every change is additive. `nested_agent` defaults False. `label` defaults None. Every existing Pattern A/B sweep runs unchanged on this code. Workshop reviewers can reproduce all three arms from the same repo.

Related: [[parser-schema-drift-fixes]] (parser bugs found and fixed during cross-level smoke that ALSO affect existing sweep analyses)
