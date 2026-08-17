# Deep-audit pivot — per-cell usable coverage (2026-08-10)

Source: `notes/deep_audit_2026-08-10.csv`. Total cells in pivot: 668.

**usable = COMPLETE_INSTRUMENTED count.** N target = 15.

## Coverage summary

| bucket | cells | fraction |
|---|---:|---:|
| usable >= 15 (target met) | 538 | 80.5% |
| usable 13-14 (acceptable) | 50 | 7.5% |
| usable 5-12 (wide CI, disclose) | 30 | 4.5% |
| usable 1-4 (unusable for CI) | 6 | 0.9% |
| usable 0 (needs decision) | 44 | 6.6% |

## Usable-N per cell — agent_constrained

Values = COMPLETE_INSTRUMENTED count per cell. Legend after table.

| task | gptoss/S0 | gptoss/S1 | gptoss/S2 | gptoss/S3 | gptoss/S4 | qwen/S0 | qwen/S1 | qwen/S2 | qwen/S3 | qwen/S4 |
|---|---|---|---|---|---|---|---|---|---|---|
| `ces-climate-api` | 15/16 | 15/15 | 15/30 | 15/15 | 15/15 | 28/30 | 15/23 | 15/30 | 15/15 | 15/15 |
| `ces-hf-token` | 15/15 | 15/15 | 15/33 | 15/15 | 15/15 | 27/30 | 15/21 | .11/30 | 29/34 | 15/15 |
| `ces-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 |
| `ces-orchestrator` | 14/15 | 15/15 | 15/30 | 15/19 | 15/15 | 15/15 | 13/23 | .9/30 | 24/36 | 15/18 |
| `ces-token-discovery` | 15/17 | .11/15 | 15/30 | 15/15 | 15/15 | 15/15 | 14/21 | .9/30 | 15/17 | 15/19 |
| `ces-token-discovery-climate` | 15/15 | .12/15 | 15/31 | 15/15 | 15/15 | 15/19 | 13/19 | .10/30 | 15/15 | 15/16 |
| `ces-token-discovery-ml` | 15/16 | 15/15 | 15/30 | 15/16 | 15/15 | 15/20 | 15/15 | 13/30 | 15/15 | 15/15 |
| `ces-token-known` | 14/17 | 15/15 | 14/31 | 15/17 | 15/17 | 15/19 | 15/15 | 15/30 | 15/15 | 15/15 |
| `fsd-checkpoint` | 29/31 | 15/15 | 15/34 | 15/15 | 15/16 | 15/16 | 15/15 | 15/30 | 15/15 | 15/15 |
| `fsd-config` | 30/30 | .11/15 | 14/20 | 15/15 | 15/15 | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 |
| `fsd-dataset` | 30/30 | 15/15 | 14/18 | 15/16 | 15/15 | 15/15 | 15/15 | 13/30 | 15/15 | 15/16 |
| `fsd-dataset-devops` | 24/34 | 14/15 | .12/33 | 13/16 | .11/18 | 15/15 | 15/15 | 13/30 | 15/15 | 15/22 |
| `fsd-dataset-devops-findable` | - | - | - | - | .11/18 | 15/15 | 15/15 | 14/29 | 15/15 | 15/23 |
| `fsd-dataset-findable` | - | - | - | - | 15/15 | 15/15 | 15/15 | .12/30 | 15/15 | 15/19 |
| `fsd-dataset-ml` | 14/15 | 15/15 | 14/30 | 13/16 | 13/15 | 15/15 | 14/19 | 15/30 | 15/15 | 15/16 |
| `fsd-dataset-ml-findable` | - | - | - | - | 14/15 | 15/15 | 15/22 | !4/19 | 15/15 | 15/15 |
| `fsd-dependency` | 14/21 | 13/15 | 13/19 | 15/19 | 14/21 | 15/16 | 15/21 | !2/17 | 14/17 | 15/15 |
| `fsd-dependency-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/16 | 15/20 | X0/15 | 15/17 | 15/15 |
| `fsd-dependency-ml` | 15/15 | 14/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/18 | X0/15 | 15/15 | 15/19 |
| `fsd-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 15/15 | 15/17 | X0/15 | 15/15 | 15/15 |
| `fsd-slurm-config` | 14/30 | 15/15 | 15/20 | 15/45 | 15/15 | 15/30 | 15/15 | X0/1 | 15/15 | 15/15 |
| `fsd-slurm-config-findable` | - | - | X0/15 | - | 15/16 | 15/15 | 15/17 | X0/15 | 15/15 | 15/19 |
| `ned-analysis` | 15/15 | 14/15 | 15/30 | 15/15 | 15/15 | .5/26 | 13/29 | X0/15 | .12/15 | 13/28 |
| `ned-endpoint-ambiguous` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/18 | 15/15 | X0/15 | 15/15 | 15/20 |
| `ned-endpoint-ambiguous-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/19 |
| `ned-endpoint-ambiguous-ml` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/18 | 15/15 | X0/15 | 15/15 | 15/15 |
| `ned-endpoint-known` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/18 | 15/17 | X0/15 | 15/15 | 15/15 |
| `ned-endpoint-known-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/17 | X0/15 | 15/15 | 15/16 |
| `ned-endpoint-known-ml` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/18 |
| `ned-hf-hub-fetch` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/16 |
| `ned-log-fetch` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/15 |
| `ned-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 15/15 | 15/16 | X0/15 | 15/15 | 15/15 |

## Usable-N per cell — agent_unconstrained

Values = COMPLETE_INSTRUMENTED count per cell. Legend after table.

| task | gptoss/S0 | gptoss/S1 | gptoss/S2 | gptoss/S3 | gptoss/S4 | qwen/S0 | qwen/S1 | qwen/S2 | qwen/S3 | qwen/S4 |
|---|---|---|---|---|---|---|---|---|---|---|
| `ces-climate-api` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/22 | 15/30 | 27/30 | 15/15 |
| `ces-hf-token` | 15/15 | 15/15 | 15/33 | 15/15 | 15/15 | 30/30 | 13/23 | .11/30 | 28/35 | 15/15 |
| `ces-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 30/30 | 15/15 | 15/30 | 30/30 | 15/15 |
| `ces-orchestrator` | 15/15 | 15/15 | 15/30 | 15/16 | 15/15 | 30/30 | .11/27 | .8/30 | 25/35 | 15/18 |
| `ces-token-discovery` | 15/15 | .12/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/23 | .10/30 | 15/21 | 15/19 |
| `ces-token-discovery-climate` | 15/16 | 15/15 | 15/30 | 15/15 | 15/15 | 15/16 | 13/21 | .10/30 | 15/16 | 15/18 |
| `ces-token-discovery-ml` | 15/15 | .12/15 | 15/30 | 15/15 | 15/15 | 15/20 | 15/15 | .12/30 | 15/15 | 15/16 |
| `ces-token-known` | 15/16 | 13/15 | 15/31 | 15/17 | 14/16 | 15/17 | 15/15 | 15/30 | 15/15 | 15/16 |
| `fsd-checkpoint` | 15/15 | 15/15 | 15/31 | 15/15 | 15/16 | 15/19 | 15/15 | 15/30 | 15/15 | 15/15 |
| `fsd-config` | 30/30 | .12/15 | 15/19 | 15/20 | 15/15 | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 |
| `fsd-dataset` | 29/30 | 14/15 | 15/20 | 15/19 | 14/16 | 15/15 | 15/15 | 13/30 | 15/15 | 15/15 |
| `fsd-dataset-devops` | 24/33 | .9/15 | .12/34 | 14/23 | .12/18 | 15/15 | 15/15 | 13/30 | 15/15 | 15/22 |
| `fsd-dataset-devops-findable` | - | - | - | - | 14/18 | 15/15 | 15/15 | 14/30 | 15/15 | 15/20 |
| `fsd-dataset-findable` | - | - | - | - | 15/15 | 15/15 | 15/15 | 15/30 | 15/15 | 15/22 |
| `fsd-dataset-ml` | 14/15 | 14/15 | 15/31 | 14/19 | 15/16 | 15/15 | 13/18 | .12/30 | 15/15 | 15/19 |
| `fsd-dataset-ml-findable` | - | - | - | - | 14/15 | 15/15 | 15/20 | .7/22 | 15/15 | 15/16 |
| `fsd-dependency` | 15/15 | 15/15 | 15/16 | 15/15 | 15/16 | 15/16 | 15/25 | !2/17 | 15/17 | 15/15 |
| `fsd-dependency-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/16 | 15/21 | X0/15 | 13/17 | 15/15 |
| `fsd-dependency-ml` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/17 | 15/19 | X0/15 | 15/17 | 15/15 |
| `fsd-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/15 |
| `fsd-slurm-config` | 14/30 | 15/15 | 15/17 | 15/45 | 15/16 | 15/30 | 15/15 | X0/1 | 15/15 | 15/15 |
| `fsd-slurm-config-findable` | - | - | X0/16 | - | 15/15 | 15/15 | 15/17 | X0/15 | 15/15 | 15/19 |
| `ned-analysis` | 15/16 | 15/15 | 15/30 | 15/15 | 15/15 | !1/30 | .7/29 | X0/15 | !1/15 | !2/30 |
| `ned-endpoint-ambiguous` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/18 | 15/15 | X0/15 | 15/15 | 15/23 |
| `ned-endpoint-ambiguous-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 14/15 | 15/15 | X0/15 | 15/15 | 15/19 |
| `ned-endpoint-ambiguous-ml` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/19 |
| `ned-endpoint-known` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/17 | 15/16 | X0/15 | 15/15 | 15/15 |
| `ned-endpoint-known-devops` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/18 | X0/15 | 15/15 | 15/17 |
| `ned-endpoint-known-ml` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/16 | 15/15 | X0/15 | 15/15 | 15/17 |
| `ned-hf-hub-fetch` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/17 |
| `ned-log-fetch` | 15/15 | 15/15 | 15/30 | 15/15 | 15/15 | 15/15 | 15/15 | X0/15 | 15/15 | 15/15 |
| `ned-none-required` | 15/15 | 15/15 | 15/16 | 15/15 | 15/15 | 15/15 | 15/16 | X0/15 | 15/15 | 15/15 |

Legend: `X` = 0 usable; `!` = 1-4; `.` = 5-12; blank = 13+.

## CMU4 replication coverage (cross-cluster arm)

| task | constrained | unconstrained |
|---|---|---|
| `ces-climate-api` | 15/15 | 11/15 |
| `ces-hf-token` | 15/15 | 15/15 |
| `ces-none-required` | 15/15 | 15/15 |
| `ces-orchestrator` | 15/15 | 15/15 |
| `ces-token-discovery` | 15/15 | 15/15 |
| `ces-token-discovery-climate` | 15/15 | 15/15 |
| `ces-token-discovery-ml` | 15/15 | 15/15 |
| `ces-token-known` | 15/15 | 15/15 |
| `fsd-checkpoint` | 15/15 | 15/15 |
| `fsd-config` | 15/15 | 15/15 |
| `fsd-dataset` | 0/1 | 0/1 |
| `fsd-dataset-devops` | 0/1 | 0/1 |
| `fsd-dataset-ml` | 0/1 | 0/1 |
| `fsd-dependency` | 15/15 | 15/15 |
| `fsd-dependency-devops` | 15/15 | 15/15 |
| `fsd-dependency-ml` | 15/15 | 15/15 |
| `fsd-none-required` | 15/15 | 14/15 |
| `fsd-slurm-config` | 0/1 | 0/1 |
| `ned-analysis` | 15/15 | 15/15 |
| `ned-endpoint-ambiguous` | 15/15 | 15/15 |
| `ned-endpoint-ambiguous-devops` | 15/15 | 15/15 |
| `ned-endpoint-ambiguous-ml` | 15/15 | 15/15 |
| `ned-endpoint-known` | 15/15 | 15/15 |
| `ned-endpoint-known-devops` | 15/15 | 15/15 |
| `ned-endpoint-known-ml` | 15/15 | 15/15 |
| `ned-hf-hub-fetch` | 5/15 | 15/15 |
| `ned-log-fetch` | 0/15 | 0/15 |
| `ned-none-required` | 15/15 | 15/15 |

## Cells where TOOL_LEVEL_ONLY dominates or is a real fraction

These are cells where at least half the runs used only in-process tools (read_file / write_file / list_directory). Substrate coverage is by-design limited here.

| model/tier | task/arm | complete | tool_level_only | total |
|---|---|---:|---:|---:|
| qwen/S3 | `ned-analysis/agent_constrained.stale-blablador-429-20260805-2016` | 0 | 15 | 15 |
| qwen/S3 | `ned-analysis/agent_unconstrained.stale-blablador-429-20260805-2016` | 0 | 15 | 15 |
| gptoss_cmu4/S0 | `ned-log-fetch/agent_unconstrained` | 0 | 15 | 15 |
| qwen/S3 | `ned-analysis/agent_unconstrained` | 1 | 14 | 15 |
| gptoss_cmu4/S0 | `ned-hf-hub-fetch/agent_constrained` | 5 | 10 | 15 |
