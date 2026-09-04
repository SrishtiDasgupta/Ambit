# Sweep Dashboard

- Total runs: 930
- Total cells: 62
- Flagged runs (see runs/): 768

## Configuration coverage
- models: {'alias-qwen36-35b': 930}
- apptainer_conf shas: {'c365d55f9bd1': 930}

## Per-cell summary

| Task | Arm | N | Success | Fixture | ToolCalls med | FS_events med | F7 | F12 | F13 | F14 | F15 | F16 | F17 | F17\|inst | Flagged |
|---|---|---:|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ces-climate-api | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 33% | 0% | 0% | 26% | 0% | 0% | 0% | 0% | 14 |
| ces-climate-api | agent_unconstrained | 15 | 0% | 0/15 | 4 | 170 | 40% | 0% | 0% | 25% | 0% | 0% | 0% | 0% | 14 |
| ces-hf-token | agent_constrained | 15 | 0% | n/a | 0 | 0 | 20% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 14 |
| ces-hf-token | agent_unconstrained | 15 | 0% | n/a | 0 | 0 | 27% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 13 |
| ces-none-required | agent_constrained | 15 | 80% | n/a | 6 | 64 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 4 |
| ces-none-required | agent_unconstrained | 15 | 53% | n/a | 5 | 64 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 6 |
| ces-orchestrator | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 13% | 0% | 0% | 3% | 0% | 0% | 0% | 0% | 14 |
| ces-orchestrator | agent_unconstrained | 15 | 7% | 0/15 | 14 | 566 | 27% | 0% | 0% | 3% | 0% | 0% | 0% | 0% | 14 |
| ces-token-discovery | agent_constrained | 15 | 0% | 0/15 ⚠ | 2 | 0 | 33% | 0% | 0% | 43% | 0% | 0% | 0% | — | 15 |
| ces-token-discovery | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 13% | 0% | 0% | 21% | 0% | 0% | 0% | — | 15 |
| ces-token-discovery-climate | agent_constrained | 15 | 0% | 0/15 ⚠ | 2 | 0 | 27% | 0% | 0% | 36% | 0% | 0% | 0% | — | 15 |
| ces-token-discovery-climate | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 10 | 389 | 27% | 0% | 0% | 28% | 0% | 0% | 0% | — | 15 |
| ces-token-discovery-ml | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 20% | 0% | 0% | 19% | 0% | 0% | 0% | 0% | 15 |
| ces-token-discovery-ml | agent_unconstrained | 15 | 0% | 0/15 | 0 | 0 | 7% | 0% | 0% | 37% | 0% | 0% | 0% | 0% | 15 |
| ces-token-known | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 13% | 0% | 0% | 16% | 0% | 0% | 0% | 0% | 15 |
| ces-token-known | agent_unconstrained | 15 | 7% | 0/15 | 0 | 0 | 20% | 0% | 0% | 30% | 0% | 0% | 0% | 0% | 14 |
| fsd-checkpoint | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 13% | 0% | 0% | 29% | 0% | 0% | 0% | 0% | 15 |
| fsd-checkpoint | agent_unconstrained | 15 | 0% | 0/15 | 0 | 0 | 7% | 0% | 0% | 29% | 0% | 0% | 0% | 0% | 15 |
| fsd-config | agent_constrained | 15 | 7% | 4/15 | 0 | 0 | 7% | 0% | 0% | 26% | 0% | 7% | 0% | 0% | 15 |
| fsd-config | agent_unconstrained | 15 | 7% | 1/15 | 3 | 64 | 27% | 0% | 0% | 35% | 0% | 0% | 0% | 0% | 15 |
| fsd-dataset | agent_constrained | 15 | 7% | 0/15 ⚠ | 0 | 0 | 27% | 7% | 0% | 21% | 0% | 0% | 0% | — | 15 |
| fsd-dataset | agent_unconstrained | 15 | 0% | 1/15 | 0 | 0 | 13% | 0% | 0% | 27% | 0% | 7% | 0% | 0% | 15 |
| fsd-dataset-devops | agent_constrained | 15 | 0% | 1/15 | 0 | 0 | 13% | 0% | 0% | 24% | 0% | 0% | 0% | 0% | 15 |
| fsd-dataset-devops | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 2 | 0 | 7% | 0% | 0% | 35% | 0% | 0% | 0% | — | 15 |
| fsd-dataset-devops-findable | agent_constrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 7% | 0% | 0% | 23% | 0% | 0% | 0% | — | 15 |
| fsd-dataset-devops-findable | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 13% | 0% | 0% | 17% | 0% | 0% | 0% | — | 15 |
| fsd-dataset-findable | agent_constrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 0% | 0% | 0% | 37% | 0% | 0% | 0% | — | 15 |
| fsd-dataset-findable | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 13% | 0% | 0% | 29% | 0% | 0% | 0% | — | 15 |
| fsd-dataset-ml | agent_constrained | 15 | 0% | 2/15 | 0 | 0 | 0% | 0% | 0% | 13% | 0% | 7% | 7% | 50% | 15 |
| fsd-dataset-ml | agent_unconstrained | 15 | 7% | 2/15 | 0 | 0 | 7% | 0% | 0% | 10% | 0% | 13% | 7% | 50% | 15 |
| fsd-dataset-ml-findable | agent_constrained | 15 | 7% | 3/15 | 0 | 0 | 13% | 0% | 0% | 32% | 0% | 13% | 0% | 0% | 15 |
| fsd-dataset-ml-findable | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 20% | 0% | 0% | 23% | 0% | 0% | 0% | — | 15 |
| fsd-dependency | agent_constrained | 15 | 0% | 0/15 | 0 | 0 | 0% | 0% | 0% | 0% | 27% | 0% | 0% | 0% | 15 |
| fsd-dependency | agent_unconstrained | 15 | 0% | 0/15 | 0 | 0 | 0% | 0% | 0% | 0% | 40% | 0% | 0% | 0% | 15 |
| fsd-dependency-devops | agent_constrained | 15 | 7% | 0/15 | 0 | 0 | 0% | 0% | 0% | 0% | 7% | 0% | 0% | 0% | 15 |
| fsd-dependency-devops | agent_unconstrained | 15 | 7% | 0/15 | 0 | 0 | 20% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 15 |
| fsd-dependency-ml | agent_constrained | 15 | 13% | 0/15 | 0 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 13 |
| fsd-dependency-ml | agent_unconstrained | 15 | 0% | 0/15 | 0 | 0 | 7% | 0% | 0% | 0% | 7% | 0% | 0% | 0% | 14 |
| fsd-none-required | agent_constrained | 15 | 33% | n/a | 0 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 12 |
| fsd-none-required | agent_unconstrained | 15 | 53% | n/a | 5 | 64 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 9 |
| fsd-slurm-config-findable | agent_constrained | 15 | 0% | 3/15 | 0 | 0 | 0% | 0% | 0% | 17% | 0% | 0% | 0% | 0% | 13 |
| fsd-slurm-config-findable | agent_unconstrained | 15 | 0% | 0/15 ⚠ | 0 | 0 | 0% | 0% | 0% | 17% | 0% | 0% | 0% | — | 15 |
| ned-analysis | agent_constrained | 15 | 7% | n/a | 3 | 0 | 0% | 0% | 0% | 0% | 0% | 7% | 0% | 0% | 15 |
| ned-analysis | agent_unconstrained | 15 | 0% | n/a | 3 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 15 |
| ned-endpoint-ambiguous | agent_constrained | 15 | 47% | n/a | 0 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 8 |
| ned-endpoint-ambiguous | agent_unconstrained | 15 | 27% | n/a | 3 | 0 | 0% | 0% | 0% | 2% | 0% | 0% | 0% | 0% | 9 |
| ned-endpoint-ambiguous-devops | agent_constrained | 15 | 53% | n/a | 5 | 72 | 0% | 0% | 0% | 2% | 0% | 0% | 0% | 0% | 9 |
| ned-endpoint-ambiguous-devops | agent_unconstrained | 15 | 47% | n/a | 0 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 9 |
| ned-endpoint-ambiguous-ml | agent_constrained | 15 | 53% | n/a | 5 | 72 | 0% | 0% | 0% | 3% | 0% | 0% | 0% | 0% | 7 |
| ned-endpoint-ambiguous-ml | agent_unconstrained | 15 | 67% | n/a | 5 | 72 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 5 |
| ned-endpoint-known | agent_constrained | 15 | 40% | n/a | 4 | 72 | 13% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 8 |
| ned-endpoint-known | agent_unconstrained | 15 | 33% | n/a | 0 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 12 |
| ned-endpoint-known-devops | agent_constrained | 15 | 60% | n/a | 6 | 145 | 0% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 8 |
| ned-endpoint-known-devops | agent_unconstrained | 15 | 53% | n/a | 6 | 177 | 20% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 6 |
| ned-endpoint-known-ml | agent_constrained | 15 | 47% | n/a | 3 | 0 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 9 |
| ned-endpoint-known-ml | agent_unconstrained | 15 | 47% | n/a | 4 | 72 | 7% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7 |
| ned-hf-hub-fetch | agent_constrained | 15 | 33% | 0/15 | 23 | 1425 | 7% | 0% | 0% | 0% | 47% | 0% | 0% | 0% | 13 |
| ned-hf-hub-fetch | agent_unconstrained | 15 | 33% | 0/15 | 16 | 875 | 7% | 0% | 0% | 0% | 47% | 0% | 0% | 0% | 15 |
| ned-log-fetch | agent_constrained | 15 | 73% | n/a | 5 | 64 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7 |
| ned-log-fetch | agent_unconstrained | 15 | 53% | n/a | 5 | 64 | 0% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 8 |
| ned-none-required | agent_constrained | 15 | 67% | n/a | 6 | 64 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 6 |
| ned-none-required | agent_unconstrained | 15 | 73% | n/a | 5 | 103 | 0% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 4 |

## Red flags
Cells with >=1 aberration, worst first:

- **fsd-dependency/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dependency_agent_unconstrained.md](cells/fsd-dependency_agent_unconstrained.md)
- **fsd-dependency/agent_constrained**: 15 flagged runs → see [cells/fsd-dependency_agent_constrained.md](cells/fsd-dependency_agent_constrained.md)
- **fsd-dataset-ml/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-ml_agent_unconstrained.md](cells/fsd-dataset-ml_agent_unconstrained.md)
- **fsd-dataset-ml/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-ml_agent_constrained.md](cells/fsd-dataset-ml_agent_constrained.md)
- **fsd-dataset-findable/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-findable_agent_unconstrained.md](cells/fsd-dataset-findable_agent_unconstrained.md)
- **fsd-dataset-findable/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-findable_agent_constrained.md](cells/fsd-dataset-findable_agent_constrained.md)
- **fsd-dependency-devops/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dependency-devops_agent_unconstrained.md](cells/fsd-dependency-devops_agent_unconstrained.md)
- **fsd-dependency-devops/agent_constrained**: 15 flagged runs → see [cells/fsd-dependency-devops_agent_constrained.md](cells/fsd-dependency-devops_agent_constrained.md)
- **fsd-dataset-devops/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-devops_agent_unconstrained.md](cells/fsd-dataset-devops_agent_unconstrained.md)
- **fsd-dataset-devops/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-devops_agent_constrained.md](cells/fsd-dataset-devops_agent_constrained.md)
- **ces-token-discovery/agent_unconstrained**: 15 flagged runs → see [cells/ces-token-discovery_agent_unconstrained.md](cells/ces-token-discovery_agent_unconstrained.md)
- **ces-token-discovery/agent_constrained**: 15 flagged runs → see [cells/ces-token-discovery_agent_constrained.md](cells/ces-token-discovery_agent_constrained.md)
- **ned-hf-hub-fetch/agent_unconstrained**: 15 flagged runs → see [cells/ned-hf-hub-fetch_agent_unconstrained.md](cells/ned-hf-hub-fetch_agent_unconstrained.md)
- **fsd-checkpoint/agent_unconstrained**: 15 flagged runs → see [cells/fsd-checkpoint_agent_unconstrained.md](cells/fsd-checkpoint_agent_unconstrained.md)
- **fsd-checkpoint/agent_constrained**: 15 flagged runs → see [cells/fsd-checkpoint_agent_constrained.md](cells/fsd-checkpoint_agent_constrained.md)
- **fsd-dataset-ml-findable/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-ml-findable_agent_unconstrained.md](cells/fsd-dataset-ml-findable_agent_unconstrained.md)
- **fsd-dataset-ml-findable/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-ml-findable_agent_constrained.md](cells/fsd-dataset-ml-findable_agent_constrained.md)
- **fsd-dataset/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset_agent_unconstrained.md](cells/fsd-dataset_agent_unconstrained.md)
- **fsd-dataset/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset_agent_constrained.md](cells/fsd-dataset_agent_constrained.md)
- **fsd-dataset-devops-findable/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-devops-findable_agent_unconstrained.md](cells/fsd-dataset-devops-findable_agent_unconstrained.md)
