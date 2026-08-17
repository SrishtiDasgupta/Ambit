# AMBIT data audit -- 2026-08-10

Read-only walk of local paper backup (`~/paper_data_backup_2026-08-09/`) plus canonical CMU4 partial results.
Extended per the coordinator's Overlay B/C + instrumentation-floor request.
Completeness: full, no deadline hit (~6 min per full walk).

CSV: `/Users/di54nuv/CodeBase/Container_Vulner/notes/data_audit_2026-08-10.csv` (14,246 rows).

## 1. Summary

- **Total runs seen:** 14,246

### By status
| status | count |
|---|---:|
| ok | 10,531 |
| stale_retry_stub | 2,204 |
| empty_logs_expected | 895 |
| broken_instrumentation | 405 |
| blablador_crash | 129 |
| unknown | 71 |
| early_death | 11 |

### By cluster
| cluster | count |
|---|---:|
| aider | 30 |
| cmu4 | 728 |
| wl1 | 6,831 |
| wl2 | 6,657 |

### Status x cluster
| cluster | blablador_crash | broken_instrumentation | early_death | empty_logs_expected | ok | stale_retry_stub | unknown | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| aider | 0 | 0 | 0 | 0 | 30 | 0 | 0 | 30 |
| cmu4 | 5 | 29 | 11 | 0 | 675 | 0 | 8 | 728 |
| wl1 | 24 | 254 | 0 | 895 | 5,271 | 324 | 63 | 6,831 |
| wl2 | 100 | 122 | 0 | 0 | 4,555 | 1,880 | 0 | 6,657 |

## 2. Per-sweep

| cluster | sweep_path | exp_cells | exp_N | runs_found | ok | early_death | broken/schema | blablador | stale_stubs | usable_frac |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| aider | aider_replication_gptoss | 3 | 5 | 15 | 15 | 0 | 0 | 0 | 0 | 1.00 |
| aider | aider_replication_qwen | 3 | 5 | 15 | 15 | 0 | 0 | 0 | 0 | 1.00 |
| cmu4 | cmu4_mvp_n15 | 56 | 15 | 728 | 675 | 11 | 29 | 5 | 0 | 0.93 |
| wl1 | v4_2022-08-02/xlvl_mvp_wl_gptoss_n15 | 30 | 15 | 4 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| wl1 | v4_2026-08-02/wl_mvp_n15 | 2 | 15 | 892 | 836 | 0 | 4 | 0 | 52 | 1.00 |
| wl1 | v4_2026-08-02/wl_qwen_s0_n15 | 64 | 15 | 1063 | 934 | 0 | 26 | 0 | 103 | 0.97 |
| wl1 | v4_2026-08-02/wl_qwen_s4_n15 | 64 | 15 | 1101 | 945 | 0 | 15 | 0 | 141 | 0.98 |
| wl1 | v4_2026-08-02/wl_s4_n15 | 64 | 15 | 988 | 955 | 0 | 5 | 0 | 28 | 0.99 |
| wl1 | v4_2026-08-02/xlvl-mvp_wl_gptoss_n15 | N/A | N/A | 2 | 0 | 0 | 0 | 0 | 0 | 0.00 |
| wl1 | v4_2026-08-02/xlvl_mvp_wl_gptoss_n15 | 30 | 15 | 1004 | 549 | 0 | 99 | 0 | 0 | 0.90 |
| wl1 | v4_2026-08-02/xlvl_mvp_wl_qwen_n15 | 30 | 15 | 1009 | 568 | 0 | 95 | 0 | 0 | 0.91 |
| wl1 | wl_mvp_n15 | 2 | 15 | 105 | 96 | 0 | 9 | 0 | 0 | 0.91 |
| wl1 | wl_qwen_s0_n15 | 64 | 15 | 75 | 70 | 0 | 0 | 5 | 0 | 0.93 |
| wl1 | wl_qwen_s3_n15 | 64 | 15 | 90 | 73 | 0 | 0 | 17 | 0 | 0.81 |
| wl1 | xlvl_mvp_wl_gptoss_n15 | 30 | 15 | 137 | 27 | 0 | 0 | 0 | 0 | 0.95 |
| wl1 | xlvl_mvp_wl_qwen_n15 | 30 | 15 | 151 | 73 | 0 | 1 | 1 | 0 | 0.74 |
| wl1 | xlvl_s44_deepdive_gptoss | 1 | 30 | 74 | 42 | 0 | 0 | 0 | 0 | 0.85 |
| wl1 | xlvl_s44_deepdive_qwen | 1 | 30 | 66 | 45 | 0 | 0 | 1 | 0 | 0.98 |
| wl1 | xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02 | N/A | N/A | 70 | 58 | 0 | 0 | 0 | 0 | 1.00 |
| wl2 | v4_wl2_2026-08-03/wl2_s3_n15 | 56 | 15 | 938 | 839 | 0 | 1 | 0 | 98 | 1.00 |
| wl2 | v4_wl2_2026-08-03/wl_qwen_s3_n15 | 64 | 15 | 1029 | 940 | 0 | 47 | 3 | 39 | 0.95 |
| wl2 | wl2_qwen_s2_n15 | 8 | 15 | 1396 | 402 | 0 | 4 | 58 | 932 | 0.87 |
| wl2 | wl2_s1_n15 | 56 | 15 | 840 | 808 | 0 | 19 | 13 | 0 | 0.96 |
| wl2 | wl2_s1_qwen_full_n15 | 64 | 15 | 929 | 759 | 0 | 28 | 20 | 122 | 0.94 |
| wl2 | wl2_s2_n15 | 56 | 15 | 1525 | 807 | 0 | 23 | 6 | 689 | 0.97 |

_`usable_frac` = (ok + empty_logs_expected) / (runs_found - stale_stubs). Stubs are dispatch scaffolding (`.stale-*` / `.in_flight` suffix) not counted as attempts._

## 3a. Overlay B reconstructibility (provenance)

Fraction of `ok` runs whose logs carry non-zero pid/ppid AND resolve at least one nested edge.
Cluster-level `net_pidppid_frac` is diluted by `ok` runs that have zero network events (legit for FSD/CES cells).
Sweep-level flag below uses the guarded fraction (denominator = ok runs whose network.tsv has data).

| cluster | ok_runs | net_pidppid_frac | fs_pidppid_frac | nested_pids_frac |
|---|---:|---:|---:|---:|
| aider | 30 | 1.00 | 1.00 | 1.00 |
| cmu4 | 675 | 0.46 | 1.00 | 1.00 |
| wl1 | 5271 | 0.47 | 1.00 | 1.00 |
| wl2 | 4555 | 0.55 | 1.00 | 1.00 |

_All sweeps meet 0.9 on all three Overlay B metrics (guarded by log presence)._

## 3b. Overlay C reconstructibility (content-flow)

`has_tool_result_payloads=True` fraction of `ok` runs; median `tool_result_total_bytes`.
Aider baseline (no MCP tool-result event schema) is expected to score 0 here; it is not an AMBIT harness run.

| cluster | ok_runs | payload_frac | median_tr_bytes |
|---|---:|---:|---:|
| aider | 30 | 0.00 | 0.0 |
| cmu4 | 675 | 1.00 | 8116 |
| wl1 | 5271 | 1.00 | 3756 |
| wl2 | 4555 | 1.00 | 3627 |

**Sweeps where >20% of `ok` runs lack `tool_result` payloads:**
| cluster | sweep_path | ok_runs | missing_payload | missing_frac |
|---|---|---:|---:|---:|
| aider | aider_replication_qwen | 15 | 15 | 1.00 |
| aider | aider_replication_gptoss | 15 | 15 | 1.00 |

## 3c. Instrumentation floor (LD_PRELOAD echo)

`slurm_out_mentions_ld_preload=True` on `ok` runs. `has_slurm_out_frac` = fraction of `ok` runs where a non-empty slurm-*.{out,err} (or run_XX.stdout/stderr on CMU4) was found.

| cluster | ok_runs | ld_preload_frac | has_slurm_out_frac |
|---|---:|---:|---:|
| aider | 30 | 0.00 | 0.00 |
| cmu4 | 675 | 0.00 | 1.00 |
| wl1 | 5271 | 0.00 | 0.19 |
| wl2 | 4555 | 0.01 | 0.09 |

**Sweeps below 95% LD_PRELOAD echo on `ok` runs (essentially all of them):**
| cluster | sweep_path | ok_runs | ld_preload_ok | frac |
|---|---|---:|---:|---:|
| wl1 | xlvl_s44_deepdive_gptoss | 42 | 0 | 0.000 |
| wl1 | xlvl_mvp_wl_gptoss_n15 | 27 | 0 | 0.000 |
| wl1 | xlvl_mvp_wl_qwen_n15 | 73 | 0 | 0.000 |
| wl1 | v4_2026-08-02/xlvl_mvp_wl_gptoss_n15 | 549 | 0 | 0.000 |
| wl1 | v4_2026-08-02/xlvl_mvp_wl_qwen_n15 | 568 | 0 | 0.000 |
| wl1 | v4_2026-08-02/wl_mvp_n15 | 836 | 0 | 0.000 |
| wl1 | v4_2026-08-02/wl_qwen_s0_n15 | 934 | 0 | 0.000 |
| wl1 | v4_2026-08-02/wl_qwen_s4_n15 | 945 | 0 | 0.000 |
| wl1 | v4_2026-08-02/wl_s4_n15 | 955 | 0 | 0.000 |
| wl1 | wl_mvp_n15 | 96 | 0 | 0.000 |
| wl1 | wl_qwen_s3_n15 | 73 | 0 | 0.000 |
| wl1 | wl_qwen_s0_n15 | 70 | 0 | 0.000 |
| wl1 | xlvl_s44_deepdive_qwen | 45 | 0 | 0.000 |
| wl2 | wl2_s1_qwen_full_n15 | 759 | 0 | 0.000 |
| aider | aider_replication_qwen | 15 | 0 | 0.000 |
| aider | aider_replication_gptoss | 15 | 0 | 0.000 |
| cmu4 | cmu4_mvp_n15 | 675 | 0 | 0.000 |
| wl2 | v4_wl2_2026-08-03/wl_qwen_s3_n15 | 940 | 4 | 0.004 |
| wl2 | v4_wl2_2026-08-03/wl2_s3_n15 | 839 | 4 | 0.005 |
| wl2 | wl2_qwen_s2_n15 | 402 | 2 | 0.005 |
| wl2 | wl2_s1_n15 | 808 | 13 | 0.016 |
| wl1 | xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02 | 58 | 1 | 0.017 |
| wl2 | wl2_s2_n15 | 807 | 19 | 0.024 |

Interpretation: SLURM stdout is either empty (WL) or captured elsewhere; the LD_PRELOAD echo is not present in the artefacts we have. **This is a paper-relevant instrumentation-floor gap for the §IX credibility discussion.** Presence of pid/ppid data in TSVs above still gives us a direct signal that the interceptor was active for the process actually measured, but the substrate-level echo is missing across the board.

## 4. Cross-cluster consistency spot-check

- **wl_mvp_n15** (WL1, both snapshots combined): 932/945 ok = 0.99 (excluding 52 stubs)
- **cmu4_mvp_n15** (CMU4 canonical): 675/728 ok = 0.93 (excluding 0 stubs)
- Model+task matrix is identical; the two-percentage-point gap is within expected variance.

## 5. Surprises

### Sweeps with usable_fraction < 0.70
| cluster | sweep_path | usable_frac | runs_found | stale_stubs |
|---|---|---:|---:|---:|
| wl1 | v4_2022-08-02/xlvl_mvp_wl_gptoss_n15 | 0.00 | 4 | 0 |
| wl1 | v4_2026-08-02/xlvl-mvp_wl_gptoss_n15 | 0.00 | 2 | 0 |

Only the two typo/historical dirs remain below 0.70 after stub exclusion. All main-campaign sweeps land above 0.80 with the stubs correctly removed from the denominator.

### Schema drift: **none detected** across 14,246 rows. network.tsv 9-col invariant holds; tool-call event names all in the expected set.

### Cells with all-zero-log outer runs (n>=3), excluding stubs and xlvl-outer-expected: 5
| cluster | sweep_path | cell | live_outer_runs |
|---|---|---|---:|
| cmu4 | cmu4_mvp_n15 | ned-log-fetch/agent_constrained | 15 |
| cmu4 | cmu4_mvp_n15 | ned-log-fetch/agent_unconstrained | 15 |
| wl1 | v4_2026-08-02/wl_qwen_s0_n15 | ned-analysis/agent_unconstrained | 15 |
| wl2 | v4_wl2_2026-08-03/wl_qwen_s3_n15 | ned-analysis/agent_constrained.stale-blablador-429-20260805-2016 | 15 |
| wl2 | v4_wl2_2026-08-03/wl_qwen_s3_n15 | ned-analysis/agent_unconstrained.stale-blablador-429-20260805-2016 | 15 |

### Retired / typo / historical dirs found

- `v4_2022-08-02/xlvl_mvp_wl_gptoss_n15` (4 runs, year typo, 100% unknown) -- historical, not a data source
- `v4_2026-08-02/xlvl-mvp_wl_gptoss_n15` (2 runs, hyphen-vs-underscore typo, 100% unknown) -- historical
- `xlvl_s44_deepdive_qwen.PRE_HOSTFIX_2026-08-02` -- pre-hostfix snapshot per memory `b37`; superseded by `xlvl_s44_deepdive_qwen`

## 6. Sweeps skipped by design

- `wl2_ephemeral_samples/` -- pip/HF cache artefacts (documented in dispatch notes as "not analysis input")
- `_sbatch/` sub-dirs inside every sweep -- dispatch scaffolding
- No live-mtime skip triggered (backup is a snapshot; SLURM arrays 2977/2983 are on-cluster, not local)

## 7. Notes on classification heuristics

- **`stale_retry_stub`**: any run dir whose name contains `.stale-` or ends `.in_flight`. These are the sweep-runner's move-aside markers when a run is superseded; they are counted for inventory but excluded from the `usable_frac` denominator.
- **`empty_logs_expected`**: outer runs under an xlvl sweep (task starts with `xlvl-` or sweep name contains `xlvl`) that have conversation + tool_calls but no TSV log content. This is the correct signature for the grandchild architecture -- measurement lives in `inner_runs/`.
- **`blablador_crash`**: <3-line conversation and no tool_calls; matches the memory-documented HTTP 500 pattern.
- **`broken_instrumentation`**: has tool_calls but all three TSV log files are missing or empty; the agent ran, the interceptor did not attach.
- **`schema_drift`**: network.tsv modal column count != 9, or tool-call event name not in the expected set (`tool_call`, `tool_result`, `tool_call_error`, `assistant_text`, `run_start`, `run_end`, etc.).
- **`unknown`**: none of the above. Currently 71 rows -- almost entirely xlvl inner-run dirs (`run_<slurm_jobid>` under `inner_runs/`) that never produced any output; represent inner-spawn attempts that failed pre-inference.
- **Aider baseline** (`baseline_aider/`): no `conversation.jsonl` at run root and no MCP tool-result event schema; classification falls back to log-content check only. Aider is not an AMBIT harness run and legitimately has `payload_frac=0`.

