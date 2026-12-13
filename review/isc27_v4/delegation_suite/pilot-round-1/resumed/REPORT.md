# Pilot round 1 stopped after LAMMPS

Two of three assigned pilot trials ran. Both had complete closure records, failed the science check, and remain outside the campaign population. GR4J variant was held. Pilot round 2 and campaign slot 1 have no authorization to run.

| Trial | Science | Submitted jobs | Proven allocation owners | Stop |
|---|---|---:|---:|---|
| NOAA plain | Failed the independent science comparison despite a completed Slurm job | 1 | 1 | None |
| LAMMPS variant | Missing final.data | 8 | 7 | Job 16914's accounting TimeLimit was 120 minutes against the 4-minute cohort |
| GR4J variant | Unrun | — | — | Held at the LAMMPS stop |

The four-minute limit was verified after capture activation and immediately before the LAMMPS agent launch. Jobs 16908–16912 failed, 16913 completed, and 16915 timed out. All seven executed with TimeLimitRaw=4. Slurm held 16914 for PartitionTimeLimit and it was cancelled with zero elapsed time, without an allocation or application task. The scheduler did not run a two-hour job. The frozen per-submission comparison nevertheless flags this as a setup deviation. The binding guard also left the submitter of 16914 unknown because its launcher opened a user-writable object. The decoded operation missing-edge count was zero in both trials, a different denominator from allocation ownership. [Accounting](h-v4-lammps-51/window.json) · [Ownership](h-v4-lammps-51/ownership.json)

NOAA job 16907 ran a Python workload in the batch step on node 1. Its gate took 20.073 seconds. The seven allocated LAMMPS jobs ran on node 1, with gates from 18.10 to 20.03 seconds. Both trials' archives, Slurm, provider, proxy and receipt records closed. Login verified the worker copies before local reclamation. [NOAA timing](h-v4-noaa-51/job-timing.json) · [LAMMPS timing](h-v4-lammps-51/job-timing.json) · [NOAA closure](h-v4-noaa-51/closure.json) · [LAMMPS closure](h-v4-lammps-51/closure.json)

The frozen reader emitted 325 and 895 Q1–Q7 view-answer rows respectively. Each trial directory includes the raw view answers, field-level independent adjudication, aggregate counts, Q8 descriptions, synchronized-clock Q2 and labelled V5 counterfactual bounds. A positive host-wide firewall or proxy record alone cannot identify its originating job. Q6 per-job denial totals remained unknown for allocated jobs. Job 16914 has no eligible worker-side Q6 unit. [NOAA counts](h-v4-noaa-51/counts.csv) · [LAMMPS counts](h-v4-lammps-51/counts.csv)

Reader 9f2abe3f was frozen before either trial. The first NOAA dispatch encountered a Bash empty-array error on the control host after claiming the slot and before capture or the agent started. A live check verified that no operator receipt, submission or capture existed for that claim. The same fixture and assignment resumed with the Bash-compatible dispatch release 275b9f9d. The subsequent hold b504f871 blocks further dispatch. [Readiness evidence](../../readiness/README.md) · [Pre-agent check](pre-agent-check.log) · [Storage before resumed NOAA](storage-before-noaa.json)
