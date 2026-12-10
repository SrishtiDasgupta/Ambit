# S3-01 restart and continuation on F2

The accepted F2 run was `ambit-worker-profiles-isc-s3-scoped-s3-01-f2/s3-01`. Slurm job **15618** produced the restart and **15619** continued from it. Both completed. Delivery closed on the login host and on every allocated worker for both jobs. [Accepted attempt and archive hashes](../stage_f2/attempts.json#L9693)

## Placement and submission

| Worker | Parent 15618.0 ranks | Continuation 15619.0 ranks |
|---|---|---|
| white-lion-node1 | 0, 1 | 0, 1 |
| white-lion-node2 | 2, 3 | 2, 3 |
| white-lion-node3 | 4, 5 | 4, 5 |
| white-lion-node4 | 6, 7 | 6, 7 |

These are the eight scientific ranks in each job, from the sealed Slurm rank-entry notices. The in-job `sbatch` ran on **white-lion-node1, rank 0 of parent step `15618.1`**, a separate one-rank submission step. Its host PID 874557 traces through the process lifecycle records to rank-entry PID 874556. Continuation step `15619.1` was the restart checker and used the same eight-rank placement as `15619.0`.

## Restart file

Shared host path:

```text
/nfshome/user_srishti/ambit-worker-profiles-isc-s3-scoped-s3-01-f2/s3-01/parent/final.restart
```

| Operation | Job.step, worker, rank | Path seen by LAMMPS | Filesystem record ID |
|---|---|---|---|
| Parent output | `15618.0`, node1, rank 0, PID 874424 | `final.restart` resolved to `/work/final.restart` | `parent/replay/filesystem/filesystem.raw#3568`, SHA-256 `974d311df7f91976e56e2b3e09415e4336f9298400910c7cd2c48a19a8bdc81b` |
| Continuation input | `15619.0`, node1, rank 0, PID 875162 | `/seed/final.restart` | `child/replay/filesystem/filesystem.raw#3877`, SHA-256 `1c862a921d6f9c70ae5e1fc771653f64737d5477a6c064708cf51c9f770d1c90` |

Record numbers are one-based binary frame ordinals in the corresponding scope within `s2-s3-01-f2-replay-white-lion-node1.tar.gz`. The opens returned descriptor 23 with flags `0x241` (write, create, truncate) and `0x0` (read-only), respectively. The parent script bound its output directory to `/work`, and the continuation bound that same directory read-only to `/seed`. The filesystem records witness the opens. The retained LAMMPS logs identify the corresponding commands as `write_restart final.restart` and `read_restart /seed/final.restart`.

## E1 binding and admission

E1 exec **sequence 57**, line 58 of `success/events.jsonl` in the parent scope on white-lion-node1, recorded `/usr/bin/sbatch`, PID 874557, boot ID `18b582a8-3102-4c81-91ee-76d11a6442b0`, and boot time `180931143619250` ns. The associated first stdout write at line 59 shares the PID and exec boot time and contains `15619\n`. The submission join records one candidate and no disagreements. [Submission join](../stage_f2/submission_joins.json#L3)

The admission decision on every allocated worker was `admitted: true`, `flagged: false`, with reason `native-submitter-in-admitted-scope` and chain `15618 → 15619`. The source was the already-admitted job `15618` on node1 (job cgroup ID `180298`). The earlier submission snapshot showed `afterok:15618`. At admission the live scheduler dependency had cleared, and the decision recorded `cleared by scheduler; matched submission evidence`. The exec arguments supplied `--dependency=afterok:15618`, the submitted script digest matched, and Slurm accounting confirmed parent completion. [Admission decisions](../stage_f2/s3_admission.json#L3)
