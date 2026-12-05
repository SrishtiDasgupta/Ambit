# Common passive hook on the E2 pool

On 5 December 2026 the login guest and nodes 1–5 selected the same passive Slurm observer binary. Nodes 1–3 had previously required the older distributed-launch hook. The DEFAULT and FULL manifests refer to host-specific release directories and contain the same observer binary. Each guest retained its exact original configuration. The operator verified its digest against preflight and checked the idle hook before and after the two scientific launches.

| Control | Slurm job | Observation |
|---|---:|---|
| NOAA RF914, profile B | 15344 | All eight ranks on nodes 1–4 passed the independent scientific and mount checks. |
| LAMMPS T001, profile A | 15345 | All eight ranks on nodes 1, 2, 4 and 5 passed the policy and scientific checks. |
| Named archive, profiles B and A | 15346, 15347 | Each of nodes 1–5 received proxy denial 403 under B and archive response 200 under A. The first job inherited an inaccessible working directory and Slurm used /tmp. The repeat started in /tmp and both steps had empty stderr. |

The setup collectors stopped before the control jobs. The OFF checks found no active qualified sensor program or owned collector. The common hook remains selected for E2. The campaign uses the saved per-guest originals for restoration after E2. The setup reservation was released with an empty queue. These checks consumed zero measured arms. [Qualification receipt](receipt.json) · [Host and worker evidence](evidence.json.gz)
