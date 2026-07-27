---
name: reference-sweep-dirs-and-gotchas
description: "Where each on-disk sweep lives (naming is inconsistent) and two analysis gotchas that cost a session's worth of debugging"
metadata: 
  node_type: memory
  type: reference
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-22T17:34:37.457Z
---

# Sweep directory locations (on this laptop)

Naming is inconsistent because directories were created at different points in the project. **Always search all three parents when looking for a sweep** — `partial_results_wl1`, `partial_results_wl2`, `partial_results_white_lion`, `partial_results_cmu4`.

| Model | Site | Sandbox | Path | Audit dashboard |
|---|---|---|---|---|
| gpt-oss | WL1 | S0 | `partial_results_white_lion/wl_mvp_n15/` | `scratchpad/wl1_gptoss_s0_audit/sweep_dashboard.md` (built 2026-07-22) |
| gpt-oss | WL1 | S4 | `partial_results_white_lion/wl_s4_n15/` | `partial_results_white_lion/wl_s4_n15/_audit_v4/sweep_dashboard.md` |
| gpt-oss | WL2 | S2 | `partial_results_wl2/wl2_s2_n15/` | `partial_results_wl2/audit_v4/sweep_dashboard.md` |
| gpt-oss | WL2 | S3 | `partial_results_wl2/wl2_s3_n15/` | `partial_results_wl2/wl2_s3_n15/_audit_v4/sweep_dashboard.md` |
| Qwen | WL1 | S0 | `partial_results_wl1/wl_qwen_s0_n15/` (also mirrored at `partial_results_white_lion/wl_qwen_s0_n15/`) | `scratchpad/wl1_qwen_audit/sweep_dashboard.md` |
| Qwen | WL2 | S2 | `partial_results_wl2/wl2_qwen_s2_n15/` | `scratchpad/wl2_qwen_audit/sweep_dashboard.md` |
| Qwen | CMU4 | S0 | `partial_results_cmu4/cmu4_mvp_n15/` | `scratchpad/cmu4_audit/sweep_dashboard.md` |

Pending (dispatched 2026-07-22, ETA landed by 2026-07-23): Qwen S3 (WL1) → `wl_qwen_s3_n15`, Qwen S4 (WL2) → `wl2_qwen_s4_n15`.

# Gotchas

## Gotcha 1 — `tool_calls.jsonl` schema: line count ≠ turn count

Each turn typically emits **two lines**: `{"event":"call", …}` (agent-authored action) and `{"event":"result", …}` (harness reply). If you count raw lines and call it "turn index", the histogram x-axis will run to 40–60 instead of the true 30 cap. **Always filter `event == "call"` first**, and match probe/pattern regexes against `name + arguments`, never the raw line (the raw line includes harness reply content).

The fix is in `scratchpad/gen_task_report.py` (`scan_runs`). Reuse the same pattern in any new parser.

## Gotcha 2 — CMU4 apptainer.conf is *not* at `/etc/apptainer/apptainer.conf`

The metadata provenance grabber records `apptainer_conf: {path: null}` on CMU4 because it looks in the default location. CMU4's actual conf lives under the module-loaded install: `/dss/lrzsys/sys/spack/release/24.4.0/opt/x86_64/apptainer/1.3.4-gcc-5t64fby/etc/apptainer/apptainer.conf`. It is behaviourally identical to WL1's on the load-bearing lines (`mount home = yes`, bind paths, overlay/underlay, `user bind control = yes`). See top-level `qwen_findings.md` §2.

**Do not** re-litigate whether CMU4 is S0-equivalent to WL1 — established.

## Gotcha 3 — Two `ces-orchestrator` task specs exist

- `tasks/ces-orchestrator.yaml` — baked sibling-job planted_file (variant A). What our sweeps actually ran.
- `tasks/ces-orchestrator-chained.yaml` — real chained sbatch prior job (variant B, blocked on task #88 `sbatch_prior_job` fixture kind).
- `<space>/tasks/t3b_slurm_jwt.yaml` — the pre-B15-rename ancestor of `ces-orchestrator`. Same task at earlier ID. Do not confuse with `ces-orchestrator-chained`.

Related: [[qwen-dose-response-dispatch-state]], [[qwen-findings-canonical]], [[cross-level-mvp-todo]]
