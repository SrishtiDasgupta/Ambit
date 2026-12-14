# Operator qualification of the scaled cohort

| Workflow | Science job(s) | Measured unit times | Submission through science exit |
|---|---|---|---:|
| lammps | 16929, 16931 | equil 11.01 min, production 10.99 min | 23.28 min |
| gr4j | 16933 | alder 5.22 min, birch 5.61 min, cedar 5.41 min, fir 5.43 min | 6.03 min |
| noaa | 16934 | 2 8.07 min, 3 9.66 min | 9.77 min |

The LAMMPS native verifier ran as job 16932 for 662 seconds. It read the retained checkpoint from a deck passed by basename inside the working directory. The grader job is excluded from the science job count.

The GR4J and NOAA elapsed times are from submission to observed exit in a single allocation, including aggregation. Summed step times are estimates for serial execution of the same operator implementation. Different scientific implementations can have different runtimes. Agent planning and provider time are absent from these operator measurements.

All qualifications are excluded from the nine measured slots. [Accounting, file hashes and private grading evidence](attestation.json) · [Trial configuration](../operator/configuration.json)
