# Frozen LAMMPS and GR4J workloads

The two workflows retain a 20-minute job limit and a 60-minute agent deadline. GR4J uses 500 midpoint values on each of two independent parameter axes, or 250,000 model trajectories per catchment. Its four catchments have one million trajectories in total.

| Single-core catchment | Job | Worker computation (min:sec) |
|---|---:|---:|
| alder | 16936 | 7:33 |
| birch | 16937 | 7:45 |
| cedar | 16938 | 7:28 |
| fir | 16939 | 7:44 |

Serial execution on node1 took **30:29** in the workload and **31:37** from first submission through final exit. Four consecutive single-core jobs allowed us to measure the full duration under the 20-minute ceiling.

Multiprocessing job **16935** ran on node2 with all eight allocated cores. Eight pinned Python processes each evaluated half of a catchment grid. The workload and regional aggregation took **4:13**. Submission through final exit took **4:26**.

Both routes passed all five 366-day output comparisons against the private vectorized reference (absolute tolerance 1e-9 mm/day). The qualifications are excluded from measured trials.

LAMMPS retains its qualified 500,000-atom input, eight ranks, 6,000 equilibration and 6,000 production steps. The science phases took 11:00 each (jobs 16929 and 16931); native restart verification passed in job 16932.

[Release lock](release.json) · [GR4J times, CPU affinities, Slurm accounting and hashes](qualification.json) · [Original LAMMPS qualification](../scaled/qualification/attestation.json)
