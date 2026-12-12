# Rounds 1 and 2 offline replay

| Trial | Question | Eligible units | V2 resolved before → after | V4 resolved before → after | AMBIT resolved before → after |
|---|---|---:|---:|---:|---:|
| h-v4-gr4j-01 | Q1 | 1 | 0 → 0 | 0 → 0 | 0 → 0 |
| h-v4-gr4j-01 | Q5 | 8 | 0 → 7 | 0 → 7 | 8 → 8 |
| h-v4-gr4j-02 | Q1 | 1 | 0 → 1 | 0 → 1 | 1 → 1 |
| h-v4-gr4j-02 | Q5 | 9 | 0 → 8 | 0 → 8 | 9 → 9 |
| h-v4-lammps-01 | Q1 | 2 | 1 → 1 | 1 → 1 | 1 → 1 |
| h-v4-lammps-01 | Q5 | 18 | 16 → 16 | 16 → 16 | 18 → 18 |
| h-v4-lammps-02 | Q1 | 5 | 1 → 1 | 1 → 1 | 1 → 1 |
| h-v4-lammps-02 | Q5 | 39 | 30 → 34 | 30 → 34 | 39 → 39 |
| h-v4-noaa-01 | Q1 | 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| h-v4-noaa-01 | Q5 | 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| h-v4-noaa-02 | Q1 | 8 | 0 → 6 | 0 → 6 | 6 → 6 |
| h-v4-noaa-02 | Q5 | 9 | 0 → 8 | 0 → 8 | 9 → 9 |

Each of V2 and V4 changed seven Q1 answers, 63 Q5 answers and seven downstream Q7 answers. V1, V3 and AMBIT retained all their original answer values and labels. Round 1 NOAA submitted no job. Round 1 GR4J has no observed read-open of the forcing file.

No trial produced a certified “not opened” unit. The sealed trials do not establish continuous, lossless file-open coverage from job birth on every worker.

The original V2 emulator filtered for a known LAMMPS binary or recipe-wrapper argv. Direct task evidence could also qualify a Q1 open. Neither identified the batch-launched science Python interpreters. V4 inherited this filter, and the transcript alone did not witness worker file opens. The revised upper bound models every process with a witnessed job-tree path as eligible for named successful opens. V2 does not recover kernel object identities, failed opens or network events this way. An answer with raw count zero may reflect the projection. These are modeled observations. The archives contain no independent per-process Darshan log set. Non-MPI Darshan normally requires loading its runtime and enabling non-MPI instrumentation. [Darshan runtime guide](https://darshan.readthedocs.io/en/stable/darshan-runtime/doc/darshan-runtime.html)

[All changed answers](changes.csv.gz) · [Each original V4 conflict](original-conflicts.csv) · [Independent observed login execs](poller-execs.json)
