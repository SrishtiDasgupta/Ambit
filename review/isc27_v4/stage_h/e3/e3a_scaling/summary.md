# E3a NOAA weak scaling

| Nodes × ranks per node | Blocks | Slowest-rank slowdown (%) | 95% CI | One-sided 95% upper (%) |
| --- | ---: | ---: | --- | ---: |
| 1 × 8 | 2 | 3.31 | [-14.47, 21.09] | 12.15 |
| 2 × 8 | 3 | 0.41 | [-6.81, 7.64] | 5.32 |
| 4 × 8 | 3 | 1.25 | [-5.16, 7.66] | 5.60 |
| 8 × 1 | 3 | 9.61 | [7.58, 11.63] | 10.98 |
| 8 × 8 | 2 | 2.42 | [-43.82, 48.67] | 25.40 |

The results include paired deltas by Slurm rank, VM, and physical Nova host. Physical-host timings use the slowest rank across the guests on that host. Placement effects are descriptive.
Admission timing starts at the worker’s first observation of the job cgroup. Archive ingest spans the first published segment commit through terminal publication. The per-arm records retain the underlying timestamps.
