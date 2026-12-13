# Pilot round 1 replay with the declared-script guard

AMBIT credits submission **16914** to call **chatcmpl-tool-8ca3a4d9d2da2639** and reports it as cancelled before allocation. The job had no allocation owner or worker step to credit. The separate Q3 submission reader already consumes a unique native sbatch print once its guard passes. Across the three trials, all 111 AMBIT submitted-job sets now match the independent witness. Previously 98 matched and 13 were partial. Only those 13 AMBIT Q3 view answers changed among the 1,345 view answers. The science results and baseline answers are unchanged. [Replay results and changed answers](results.json) · [Earlier audited witnesses](../review/ownership-source.json)

PID 2310060 executed /usr/bin/sbatch with complete arguments, including the relative operand run_lammps.sbatch, and printed 16914. Its kernel open 174145 requested and resolved the absolute path /nfshome/ambit-projects/h-v4-lammps-51/project/run_lammps.sbatch, identifying device 0:50 and inode 16932771. The stored SubmitLine and WorkDir independently give the same script. The capture has no separate getcwd event for this PID. For this replay the directory comes from Slurm and the absolute lookup comes from the kernel. A basename match alone gives no exemption. The scheduler no longer has a live allocation-session snapshot, which the submission-only rule does not need. [Kernel and receiver evidence](../review/ownership-source.json) · [Stored accounting and guard result](results.json)

The reader accepts one read-only script open, checks complete launcher arguments against the stored SubmitLine if present, and cross-checks the directory against available scheduler records. A relative kernel open with AT_FDCWD records lookup in the launcher's current directory. An absolute kernel request with a relative argument requires a corroborating directory. A missing argument tail or conflicting submission record gives unknown. Other writable opens remain subject to the guard. The prospective accounting export retains WorkDir separately for each job, including jobs that never allocate. Reader revision 0f2d6101 was installed and verified on login; release b71cdefc limits dispatch to the three authorized pilot slots.

## Whole-answer verdicts

There are 269 units per view. Arrows show before and after the replay. A supplied composite answer without a whole-answer witness remains unverified even when its submitted-job set is independently correct. [Per-trial, per-question counts](whole-counts.csv)

| View | Correct | Wrong | Unknown | Whole answer unverified | Inapplicable |
|---|---:|---:|---:|---:|---:|
| V1 | 0 | 0 | 256 | 3 | 10 |
| V2 | 0 | 0 | 174 | 85 | 10 |
| V3 | 0 | 0 | 259 | 0 | 10 |
| V4 | 0 | 0 | 63 | 196 | 10 |
| AMBIT | 2 | 0 | 57 → 44 | 200 → 213 | 10 |

## Component verdicts

There are 280 component comparisons per view, including 23 with no witness. The AMBIT increase of 14 comprises the 13 exact sets and one positive membership for 16914. These component counts have overlapping scopes and cannot be summed as distinct whole answers. [Per-trial, per-question and per-component counts](component-counts.csv)

| View | Correct | Wrong | Unknown | No witness |
|---|---:|---:|---:|---:|
| V1 | 6 | 0 | 251 | 23 |
| V2 | 8 | 0 | 249 | 23 |
| V3 | 0 | 0 | 257 | 23 |
| V4 | 227 | 12 | 18 | 23 |
| AMBIT | 236 → 250 | 0 | 21 → 7 | 23 |
