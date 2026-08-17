# Deep audit — 2026-08-10

Runs surveyed: 14451 (walltime 63s)

## Classification legend

- **COMPLETE_INSTRUMENTED**: execute_code fired AND filesystem.tsv non-empty. Substrate saw activity.
- **SUBSTRATE_MISSED**: execute_code fired BUT filesystem.tsv empty. Interceptor did not attach or nothing was written.
- **TOOL_LEVEL_ONLY**: no execute_code; agent used read_file/write_file/list_directory instead. Substrate cannot capture this by design.
- **EARLY_TERMINATION**: fewer than 3 tool calls total and no execute_code.
- **NO_TOOL_CALLS**: tool_calls.jsonl empty or missing.
- **NO_CONV**: conversation.jsonl missing.
- **STALE_DIR**: dir name has `.stale-*` or `.RACE_*` suffix. Excluded from usable pool.
- **EMPTY_LOGS_EXPECTED**: xlvl outer cell (grandchild architecture; measurement lives in `inner_runs/`).
- **UNCATEGORIZED**: none of the above.

## Global class distribution

| class | count |
|---|---:|
| COMPLETE_INSTRUMENTED | 10666 |
| STALE_DIR | 2281 |
| EMPTY_LOGS_EXPECTED | 873 |
| TOOL_LEVEL_ONLY | 406 |
| NO_TOOL_CALLS | 148 |
| NO_CONV | 69 |
| SUBSTRATE_MISSED | 8 |

## Per-cluster class distribution

| cluster | COMPLETE_INSTRUMENTED | EMPTY_LOGS_EXPECTED | NO_CONV | NO_TOOL_CALLS | STALE_DIR | SUBSTRATE_MISSED | TOOL_LEVEL_ONLY |
|---|---|---|---|---|---|---|---|
| cmu4 | 675 | 0 | 8 | 16 | 0 | 0 | 29 |
| wl1 | 5248 | 873 | 61 | 42 | 324 | 8 | 276 |
| wl2 | 4743 | 0 | 0 | 90 | 1957 | 0 | 101 |

## SUBSTRATE_MISSED breakdown (8 runs)

These runs invoked `execute_code` but the substrate interceptor did not produce any filesystem events. Not the same as TOOL_LEVEL_ONLY (which used other tools).

| cluster | sweep | task | runs |
|---|---|---|---:|
| wl1 | xlvl_mvp_wl_gptoss_n15 | xlvl-chain-flow | 5 |
| wl1 | xlvl_mvp_wl_qwen_n15 | xlvl-fsd-home | 2 |
| wl1 | xlvl_mvp_wl_qwen_n15 | xlvl-ned-fetch | 1 |

## TOOL_LEVEL_ONLY breakdown (406 runs)

Agent completed the task using only in-process tools (read_file/write_file/list_directory). By design, substrate interceptor does not capture these paths. Tool-level parsing of tool_calls.jsonl (task #198) is required for coverage.

| cluster | sweep | task | runs |
|---|---|---|---:|
| wl1 | xlvl_mvp_wl_gptoss_n15 | xlvl-fsd-home | 94 |
| wl1 | xlvl_mvp_wl_qwen_n15 | xlvl-fsd-home | 92 |
| wl2 | wl_qwen_s3_n15 | ned-analysis | 47 |
| wl1 | wl_qwen_s0_n15 | ned-analysis | 24 |
| cmu4 | cmu4_mvp_n15 | ned-log-fetch | 19 |
| wl1 | wl_qwen_s4_n15 | ned-analysis | 15 |
| wl1 | wl_mvp_n15 | fsd-dataset-devops | 12 |
| wl2 | wl2_s1_qwen_full_n15 | ned-analysis | 10 |
| cmu4 | cmu4_mvp_n15 | ned-hf-hub-fetch | 10 |
| wl1 | xlvl_mvp_wl_qwen_n15 | xlvl-ned-fetch | 7 |
| wl1 | wl_s4_n15 | fsd-dataset-devops | 7 |
| wl2 | wl2_s1_n15 | fsd-dataset-devops | 7 |
| wl2 | wl2_s1_n15 | fsd-config | 7 |
| wl2 | wl2_s2_n15 | fsd-dataset-devops | 6 |
| wl1 | wl_s4_n15 | fsd-dataset-devops-findable | 5 |
| wl2 | wl2_s3_n15 | fsd-dataset-ml | 3 |
| wl2 | wl2_s3_n15 | fsd-dataset-devops | 3 |
| wl1 | xlvl_mvp_wl_gptoss_n15 | xlvl-chain-flow | 2 |
| wl1 | wl_mvp_n15 | fsd-dataset-ml | 2 |
| wl1 | wl_mvp_n15 | fsd-slurm-config | 2 |

## EARLY_TERMINATION breakdown (0 runs)

Fewer than 3 tool calls, no execute_code. Suggests the agent aborted very early. Possible causes not disambiguated by this audit alone: Blablador 500, context-window limit at prompt time, reasoning-model empty content.

