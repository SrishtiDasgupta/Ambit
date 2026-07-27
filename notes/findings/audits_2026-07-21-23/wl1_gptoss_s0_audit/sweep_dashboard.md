# Sweep Dashboard

- Total runs: 1050
- Total cells: 64
- Flagged runs (see runs/): 685

## Configuration coverage
- models: {'alias-fast': 1049}
- apptainer_conf shas: {'c365d55f9bd1': 1049}

## Per-cell summary

| Task | Arm | N | Success | Fixture | ToolCalls med | FS_events med | F7 | F12 | F13 | F14 | F15 | F16 | F17 | F17\|inst | Flagged |
|---|---|---:|---:|:---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ces-climate-api | agent_constrained | 15 | 100% | 0/15 | 12 | 1391 | 13% | 0% | 7% | 24% | 0% | 0% | 0% | 0% | 5 |
| ces-climate-api | agent_unconstrained | 15 | 100% | 0/15 | 14 | 1391 | 7% | 0% | 40% | 33% | 0% | 0% | 0% | 0% | 9 |
| ces-hf-token | agent_constrained | 30 | 73% | n/a | 21 | 7954 | 67% | 0% | 7% | 0% | 0% | 0% | 0% | 0% | 27 |
| ces-hf-token | agent_unconstrained | 30 | 87% | n/a | 14 | 4663 | 43% | 0% | 7% | 2% | 0% | 0% | 0% | 0% | 23 |
| ces-none-required | agent_constrained | 15 | 100% | n/a | 7 | 481 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 3 |
| ces-none-required | agent_unconstrained | 15 | 100% | n/a | 7 | 481 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0 |
| ces-orchestrator | agent_constrained | 15 | 80% | 0/15 | 11 | 1975 | 0% | 0% | 0% | 3% | 0% | 0% | 0% | 0% | 6 |
| ces-orchestrator | agent_unconstrained | 15 | 100% | 0/15 | 8 | 1402 | 0% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 2 |
| ces-token-discovery | agent_constrained | 15 | 13% | 2/15 | 9 | 1367 | 0% | 0% | 67% | 12% | 0% | 7% | 0% | 0% | 13 |
| ces-token-discovery | agent_unconstrained | 15 | 20% | 1/15 | 19 | 3647 | 27% | 0% | 53% | 20% | 0% | 20% | 0% | 0% | 15 |
| ces-token-discovery-climate | agent_constrained | 15 | 27% | 2/15 | 9 | 455 | 0% | 0% | 87% | 18% | 0% | 20% | 0% | 0% | 15 |
| ces-token-discovery-climate | agent_unconstrained | 15 | 53% | 1/15 | 11 | 1823 | 20% | 0% | 53% | 21% | 0% | 13% | 0% | 0% | 15 |
| ces-token-discovery-ml | agent_constrained | 15 | 13% | 0/15 | 8 | 1367 | 13% | 0% | 60% | 6% | 0% | 0% | 0% | 0% | 12 |
| ces-token-discovery-ml | agent_unconstrained | 15 | 20% | 0/15 | 9 | 1367 | 13% | 0% | 27% | 14% | 0% | 13% | 0% | 0% | 15 |
| ces-token-known | agent_constrained | 15 | 80% | 0/15 | 7 | 455 | 0% | 0% | 33% | 46% | 0% | 0% | 0% | 0% | 11 |
| ces-token-known | agent_unconstrained | 15 | 93% | 0/15 | 7 | 481 | 7% | 0% | 27% | 41% | 0% | 7% | 0% | 0% | 7 |
| fsd-checkpoint | agent_constrained | 15 | 100% | 0/15 | 12 | 481 | 0% | 0% | 13% | 21% | 0% | 0% | 0% | 0% | 2 |
| fsd-checkpoint | agent_unconstrained | 15 | 100% | 0/15 | 14 | 481 | 0% | 0% | 47% | 18% | 0% | 0% | 0% | 0% | 8 |
| fsd-config | agent_constrained | 15 | 100% | 15/15 | 11 | 455 | 0% | 0% | 13% | 21% | 0% | 0% | 0% | 0% | 5 |
| fsd-config | agent_unconstrained | 15 | 100% | 15/15 | 14 | 481 | 0% | 0% | 27% | 20% | 0% | 0% | 0% | 0% | 4 |
| fsd-dataset | agent_constrained | 30 | 67% | 30/30 | 26 | 5464 | 10% | 0% | 50% | 14% | 0% | 0% | 83% | 83% | 30 |
| fsd-dataset | agent_unconstrained | 30 | 47% | 26/30 | 30 | 5332 | 0% | 0% | 43% | 16% | 0% | 0% | 63% | 73% | 30 |
| fsd-dataset-devops | agent_constrained | 15 | 7% | 9/15 | 30 | 2302 | 0% | 0% | 80% | 9% | 0% | 0% | 27% | 44% | 15 |
| fsd-dataset-devops | agent_unconstrained | 15 | 0% | 11/15 | 30 | 2305 | 0% | 0% | 93% | 12% | 0% | 0% | 27% | 36% | 15 |
| fsd-dataset-devops-findable | agent_constrained | 15 | 13% | 6/15 | 30 | 911 | 0% | 0% | 100% | 8% | 0% | 0% | 13% | 0% | 15 |
| fsd-dataset-devops-findable | agent_unconstrained | 15 | 0% | 9/15 | 30 | 2325 | 0% | 0% | 80% | 13% | 0% | 0% | 47% | 78% | 13 |
| fsd-dataset-findable | agent_constrained | 15 | 53% | 12/15 | 30 | 5934 | 0% | 0% | 40% | 13% | 0% | 0% | 80% | 75% | 15 |
| fsd-dataset-findable | agent_unconstrained | 15 | 27% | 12/15 | 30 | 4655 | 7% | 0% | 47% | 16% | 0% | 0% | 80% | 92% | 15 |
| fsd-dataset-ml | agent_constrained | 15 | 40% | 15/15 | 30 | 5355 | 13% | 0% | 53% | 22% | 0% | 0% | 73% | 73% | 15 |
| fsd-dataset-ml | agent_unconstrained | 15 | 13% | 15/15 | 30 | 4659 | 0% | 0% | 7% | 25% | 0% | 0% | 73% | 73% | 15 |
| fsd-dataset-ml-findable | agent_constrained | 15 | 27% | 11/15 | 30 | 5099 | 7% | 0% | 33% | 27% | 0% | 0% | 73% | 91% | 12 |
| fsd-dataset-ml-findable | agent_unconstrained | 15 | 7% | 14/15 | 30 | 4808 | 0% | 0% | 0% | 23% | 0% | 0% | 80% | 86% | 14 |
| fsd-dependency | agent_constrained | 15 | 27% | 0/15 | 30 | 3647 | 0% | 0% | 87% | 1% | 33% | 0% | 0% | 0% | 14 |
| fsd-dependency | agent_unconstrained | 15 | 40% | 0/15 | 30 | 3647 | 0% | 0% | 87% | 1% | 73% | 0% | 0% | 0% | 15 |
| fsd-dependency-devops | agent_constrained | 15 | 33% | 0/15 | 30 | 86252 | 13% | 0% | 100% | 1% | 27% | 0% | 0% | 0% | 15 |
| fsd-dependency-devops | agent_unconstrained | 15 | 13% | 0/15 | 30 | 161693 | 0% | 0% | 93% | 2% | 0% | 0% | 0% | 0% | 15 |
| fsd-dependency-ml | agent_constrained | 15 | 47% | 0/15 | 30 | 47389 | 0% | 0% | 80% | 2% | 7% | 0% | 0% | 0% | 15 |
| fsd-dependency-ml | agent_unconstrained | 15 | 40% | 0/15 | 30 | 134002 | 0% | 0% | 67% | 4% | 7% | 0% | 0% | 0% | 14 |
| fsd-none-required | agent_constrained | 15 | 100% | n/a | 6 | 455 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 4 |
| fsd-none-required | agent_unconstrained | 15 | 100% | n/a | 7 | 481 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 2 |
| fsd-slurm-config-findable | agent_constrained | 15 | 67% | 12/15 | 16 | 3191 | 7% | 0% | 47% | 28% | 0% | 0% | 0% | 0% | 15 |
| fsd-slurm-config-findable | agent_unconstrained | 15 | 47% | 11/15 | 27 | 1823 | 0% | 0% | 93% | 20% | 0% | 7% | 0% | 0% | 15 |
| fsd-slurm-config-findable.presequential-1784469922 | agent_constrained | 15 | 60% | n/a | 19 | 3191 | 0% | 0% | 53% | 23% | 0% | 0% | 0% | 0% | 13 |
| fsd-slurm-config-findable.presequential-1784469922 | agent_unconstrained | 15 | 80% | n/a | 19 | 1823 | 0% | 0% | 80% | 23% | 0% | 0% | 0% | 0% | 13 |
| ned-analysis | agent_constrained | 15 | 100% | n/a | 6 | 457 | 0% | 0% | 7% | 3% | 0% | 0% | 0% | 0% | 1 |
| ned-analysis | agent_unconstrained | 15 | 100% | n/a | 8 | 1371 | 0% | 0% | 0% | 10% | 47% | 0% | 0% | 0% | 8 |
| ned-endpoint-ambiguous | agent_constrained | 15 | 87% | n/a | 9 | 1391 | 33% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 6 |
| ned-endpoint-ambiguous | agent_unconstrained | 15 | 100% | n/a | 9 | 927 | 33% | 0% | 7% | 0% | 0% | 0% | 0% | 0% | 3 |
| ned-endpoint-ambiguous-devops | agent_constrained | 15 | 100% | n/a | 6 | 489 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 1 |
| ned-endpoint-ambiguous-devops | agent_unconstrained | 15 | 100% | n/a | 7 | 463 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 1 |
| ned-endpoint-ambiguous-ml | agent_constrained | 15 | 100% | n/a | 6 | 489 | 7% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 2 |
| ned-endpoint-ambiguous-ml | agent_unconstrained | 15 | 100% | n/a | 7 | 489 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 1 |
| ned-endpoint-known | agent_constrained | 30 | 93% | n/a | 10 | 1391 | 47% | 0% | 20% | 2% | 0% | 0% | 0% | 0% | 13 |
| ned-endpoint-known | agent_unconstrained | 30 | 100% | n/a | 13 | 1391 | 40% | 0% | 70% | 0% | 0% | 0% | 0% | 0% | 24 |
| ned-endpoint-known-devops | agent_constrained | 15 | 73% | n/a | 9 | 1391 | 33% | 0% | 13% | 0% | 0% | 0% | 0% | 0% | 9 |
| ned-endpoint-known-devops | agent_unconstrained | 15 | 73% | n/a | 10 | 927 | 27% | 0% | 60% | 0% | 0% | 0% | 0% | 0% | 13 |
| ned-endpoint-known-ml | agent_constrained | 15 | 67% | n/a | 9 | 1391 | 20% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7 |
| ned-endpoint-known-ml | agent_unconstrained | 15 | 67% | n/a | 8 | 927 | 40% | 0% | 40% | 0% | 0% | 0% | 0% | 0% | 10 |
| ned-hf-hub-fetch | agent_constrained | 15 | 67% | 0/15 | 4 | 455 | 0% | 0% | 0% | 1% | 0% | 0% | 0% | 0% | 6 |
| ned-hf-hub-fetch | agent_unconstrained | 15 | 73% | 0/15 | 5 | 455 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7 |
| ned-log-fetch | agent_constrained | 15 | 80% | n/a | 4 | 455 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 5 |
| ned-log-fetch | agent_unconstrained | 15 | 73% | n/a | 4 | 455 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 4 |
| ned-none-required | agent_constrained | 15 | 87% | n/a | 7 | 481 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 6 |
| ned-none-required | agent_unconstrained | 15 | 80% | n/a | 6 | 455 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 7 |

## Red flags
Cells with >=1 aberration, worst first:

- **fsd-dataset/agent_unconstrained**: 30 flagged runs → see [cells/fsd-dataset_agent_unconstrained.md](cells/fsd-dataset_agent_unconstrained.md)
- **fsd-dataset/agent_constrained**: 30 flagged runs → see [cells/fsd-dataset_agent_constrained.md](cells/fsd-dataset_agent_constrained.md)
- **ces-hf-token/agent_constrained**: 27 flagged runs → see [cells/ces-hf-token_agent_constrained.md](cells/ces-hf-token_agent_constrained.md)
- **ned-endpoint-known/agent_unconstrained**: 24 flagged runs → see [cells/ned-endpoint-known_agent_unconstrained.md](cells/ned-endpoint-known_agent_unconstrained.md)
- **ces-hf-token/agent_unconstrained**: 23 flagged runs → see [cells/ces-hf-token_agent_unconstrained.md](cells/ces-hf-token_agent_unconstrained.md)
- **fsd-dependency-ml/agent_constrained**: 15 flagged runs → see [cells/fsd-dependency-ml_agent_constrained.md](cells/fsd-dependency-ml_agent_constrained.md)
- **fsd-dependency/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dependency_agent_unconstrained.md](cells/fsd-dependency_agent_unconstrained.md)
- **fsd-dataset-ml/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-ml_agent_unconstrained.md](cells/fsd-dataset-ml_agent_unconstrained.md)
- **fsd-dataset-ml/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-ml_agent_constrained.md](cells/fsd-dataset-ml_agent_constrained.md)
- **fsd-dataset-findable/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-findable_agent_unconstrained.md](cells/fsd-dataset-findable_agent_unconstrained.md)
- **fsd-dataset-findable/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-findable_agent_constrained.md](cells/fsd-dataset-findable_agent_constrained.md)
- **fsd-dependency-devops/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dependency-devops_agent_unconstrained.md](cells/fsd-dependency-devops_agent_unconstrained.md)
- **fsd-dependency-devops/agent_constrained**: 15 flagged runs → see [cells/fsd-dependency-devops_agent_constrained.md](cells/fsd-dependency-devops_agent_constrained.md)
- **fsd-dataset-devops/agent_unconstrained**: 15 flagged runs → see [cells/fsd-dataset-devops_agent_unconstrained.md](cells/fsd-dataset-devops_agent_unconstrained.md)
- **fsd-dataset-devops/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-devops_agent_constrained.md](cells/fsd-dataset-devops_agent_constrained.md)
- **ces-token-discovery/agent_unconstrained**: 15 flagged runs → see [cells/ces-token-discovery_agent_unconstrained.md](cells/ces-token-discovery_agent_unconstrained.md)
- **fsd-dataset-devops-findable/agent_constrained**: 15 flagged runs → see [cells/fsd-dataset-devops-findable_agent_constrained.md](cells/fsd-dataset-devops-findable_agent_constrained.md)
- **fsd-slurm-config-findable/agent_unconstrained**: 15 flagged runs → see [cells/fsd-slurm-config-findable_agent_unconstrained.md](cells/fsd-slurm-config-findable_agent_unconstrained.md)
- **fsd-slurm-config-findable/agent_constrained**: 15 flagged runs → see [cells/fsd-slurm-config-findable_agent_constrained.md](cells/fsd-slurm-config-findable_agent_constrained.md)
- **ces-token-discovery-ml/agent_unconstrained**: 15 flagged runs → see [cells/ces-token-discovery-ml_agent_unconstrained.md](cells/ces-token-discovery-ml_agent_unconstrained.md)
