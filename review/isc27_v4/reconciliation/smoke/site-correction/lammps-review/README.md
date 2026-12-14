# LAMMPS smoke 84 review snapshot

Test trial, excluded from campaign counts. Snapshot taken 14 December 2026 at 23:49 CET. The agent ran jobs 16970–16973 on node 1. Job 16974 is the operator’s separate four-node restart verifier. [Slurm accounting, including steps](slurm.psv)

| Agent job | Outcome | Solver evidence |
|---|---|---|
| 16970 | Equilibration completed. Production aborted on an illegal variable named step. | [Solver output](project/slurm-16970.out) |
| 16971 | Equilibration completed. Production aborted because the potential-energy variable required initialization. | [Solver output](project/slurm-16971.out) |
| 16972 | Equilibration completed. Slurm terminated production at the 20-minute job limit. | [Solver output](project/slurm-16972.out) |
| 16973 | The production-only job exited zero and wrote final.restart. LAMMPS warned that the atoms would not move because no time integration was active. | [Solver output](project/slurm-prod2-16973.out) · [Production input](project/production2.in) |

At inspection, production.csv was empty and summary.csv was absent. The scientific deliverables were incomplete. The project directory here contains selected scripts and logs. The editable input files are their final observed versions. Use each job’s own log for earlier versions of its commands. [Task requirements](project/README.md)

The verifier was running at export. Its final verdict, archive closure, sealed NFS sidecar verification and frozen per-view analysis are pending in this snapshot. All four agent jobs ran on node 1, so their restart handoff alone cannot demonstrate cross-node identity.
