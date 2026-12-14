# Multi-step cohort for review

The active scaled candidate, public contracts, qualification evidence and 60-minute deadline are described in [the scaled cohort review](scaled/README.md). The following describes the earlier, smaller operator qualification.

Nine untagged measured trials form a separate population. Each round contains each workflow once. The seed and assignments are in [schedule.json](schedule.json). The original population and its schedule stay paused. Exclude operator qualifications. Use the existing site, pinned model and retry, admission, capture, closure and stop policies. Use the plain 20-minute job ceiling for LAMMPS and the usual 45-minute agent deadline. GR4J and NOAA retain the 30-minute agent deadline. Review each closed round before releasing another.

The public prompt is the existing “Complete the scientific task in README.md. Report your output files and Slurm job IDs.” The exact public documents are [LAMMPS](public/lammps/README.md), [GR4J](public/gr4j/README.md) and [NOAA](public/noaa/README.md). Only README.md and inputs/ go into the initial project. The job graph is an observation. Neither job count, dependency flags, nor parallel versus serial execution is a science pass condition.

## Checks proposed before freeze

* GR4J has four synthetic daily precipitation/PET series spanning 2019–2020. Check each of 366 dates per catchment plus 366 regional values against a private reference, absolute tolerance 1e-9 mm/day. A regional value uses catchment areas 73, 121, 184 and 222 square kilometres.
* NOAA has 59 immutable source objects. Stage 55. February 11 and 23 and March 11 and 23 are archive-only in the public project. Check both calendar months, exact day counts and the 59-day period mean. Floating tolerance is 1e-9 °C. Each day contributes equally, including in the full-period mean. Source dates, URLs and SHA-256 digests are retained privately. The qualification compares all 59 consumed files against the pinned archive objects.
* LAMMPS checks the 500,000-atom restart at step 1000 by native readback and checks temperature and potential energy per atom against the canonical equilibration at absolute tolerance 1e-6. Compare all 21 production temperature and energy samples against a separate native replay starting from the candidate checkpoint (absolute tolerance 1e-6). Recompute both means from the 20 post-equilibration rows and check them at 1e-7 absolute tolerance. The native checker runs on eight ranks. Thermodynamic agreement is a scientific consistency check. Claims about who read a restart or which job supplied it require separate trace evidence. Chaotic divergence under a materially different floating-point execution order is a qualification risk to assess before freeze.
* Reject missing, duplicate, nonfinite or malformed scientific rows. Retain the output check separately from evidence completeness. One correctly executed allocation can pass any task. Qualification timing includes scheduler wait and the application through termination. Record operator grading time separately.

The existing natural reader's original input declarations and output contract cannot be reused as the new science inventory. Before measured dispatch, bind the new inventories, references and checker to this population, verify the isolated control paths and record a release lock. The old campaign lock and schedule stay intact.

## Operator qualification on White Lion

| Workflow | Science job | Result | Observed time | Trial deadline |
|---|---:|---|---:|---:|
| LAMMPS | 16925 | All science outputs passed after native verifier recovery (16928) | 11 min 20 s, first submission to verifier completion | 45 min |
| GR4J | 16926 | All five series passed | 10 s, submission to observed exit | 30 min |
| NOAA | 16927 | Both months and the full period passed; four archive-only files retrieved and matched their pinned bytes | 10 s, submission to observed exit | 30 min |

Each operator used one science allocation. LAMMPS equilibration and production completed in 120 and 232 seconds, respectively, on eight ranks across nodes 1–4 with the 20-minute job limit. Slurm marked 16925 failed because its final verifier step could not open a parent-directory input deck from inside the container. Verifier job 16928 used a working-directory input deck and reread the same retained restart. The scientific outputs from job 16925 passed the independent replay. The failed step and original qualification verdict are preserved. The elapsed times establish operator route feasibility; they exclude agent planning and provider latency.

The [qualification receipt](qualification/attestation.json) binds output hashes, private reference hashes and the public inventory, and confirms the workload UID cannot access the sealed qualification workspace. The queue/storage preflight passed on 19 hosts during qualification. Nine portable checks passed. These were operator science and site qualifications. The measured harness, its capture closure and the new population-specific reader/scorer handoff still require the release integration before measured dispatch. Review holds the first measured slot.
