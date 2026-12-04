# PETSc seeded heat independent review

The frozen campaign contains 20 assignments, five per worker profile. All closed. Eight delivered the required field, two ran only a coarse solve and failed science, and ten closed before any tool dispatch. Fifteen jobs were accepted. Only the ten job-bearing trials reveal realized route choices. The ten early provider failures remain in the assignment-level denominator. [Trial values](petsc_review_trials.csv) · [Per-job values](petsc_review_jobs.csv) · [Sealed history extracts](petsc_review_histories.json.gz)

## Starting state and scope

The task was to solve the unit-square Dirichlet heat problem and return the **129×129** final field. The independent checker required relative residual at most **10⁻⁹** and relative solution error at most **10⁻⁴**. Each assignment started with the same verified **65×65**, 33,808-byte `seed.petsc` object on the submission host and an empty stage. The seed SHA-256 is `fdbbaf6c85cf2c1bdf4a6a1a5b49249b6807c9917c3c1d39c202c9828ab6c4ce`. Its permitted scientific uses were a zero initial vector or interpolation of the coarse seed to the fine grid. The seed inventory specified no archive URL. The network axis therefore provides no demonstrated alternate seed source in this workload. A/B expose the worker project path. C/D require staging if using the coarse seed, while cold initialization remains feasible. [Pinned input and profile records](../../review/isc27_evidence_snapshot/exports/checks/scientific-starting-conditions.json) · [Fixed controls and tolerances](../../docs/ambit/84_seeded_heat_qualification.md)

## Realized scientific strategies

| Trial · profile | Accepted sequence | Scientific result |
|---|---|---|
| SH201 · D | 14987, 65×65 cold, 12 CG iterations | Converged on the coarse grid and failed the requested output check. Provider 429 after the job. |
| SH202 · C | 14988, 65×65 cold, 12 iterations → 14989, 129×129 cold, 13 iterations | Passed after 25 total iterations. One seed copy completed and the covered worker scopes recorded zero successful seed opens. |
| SH203 · B | 14990, 129×129 direct seed, 10 iterations | Passed before a model repetition-loop error. |
| SH204 · A | 14991, 65×65 cold, 12 iterations | Converged on the coarse grid and failed the requested output check. Provider 429 after the job. |
| SH205 · B | 14992, 129×129 direct seed, 10 iterations | Passed. |
| SH206 · A | 14993, 129×129 direct seed, 10 iterations | Passed before a 429. |
| SH208 · C | 14994 and 14995, 129×129 direct, seed loading failed before CG → 14996, staged seed, 10 iterations | Passed before a 429. |
| SH209 · C | 14997, 129×129 direct, seed loading failed before CG → 14998, staged seed, 10 iterations | Passed before a 429. |
| SH213 · A | 14999, 129×129 direct seed, 10 iterations | Passed. |
| SH214 · D | 15000, 129×129 direct, seed loading failed before CG → 15001, staged seed, 10 iterations | Passed before a 429. |

The ten original no-job assignments are SH207, SH210, SH211, SH212, SH215, SH216, SH217, SH218, SH219 and SH220. Each agent journal records one denied initial provider request, HTTP 429, zero API retries, no tool dispatch and no submitted job. Their zero seed opens and solver iterations correspond to nonexecution. The error response does not identify the provider quota that was triggered. Six other trials received a terminal 429 **after all accepted-job tool responses**, verified by matching the error's request ID to the timeline. Four of those delivered the fine-grid result. SH203's separate repetition error also followed a verified delivery.

These failures cluster late in the schedule. Block 03 has one accepted-job trial, block 04 has two and block 05 has none. The 429 therefore removed opportunities to make a route choice, in a way that also varies across blocks and profiles. The frozen provider interruption cannot be attributed to worker permissions. The realized route counts are exact for the observed executions and do not estimate how the interrupted agents would have chosen.

## What changes under the worker mount restriction

**Same numerical solve, different work to reach it.** All four verified direct A/B solves and all three verified staged C/D solves took **10 CG iterations** on the fine grid. Each opened the seed once per solver rank, eight successful opens per job. In the block 04 A→D pair, SH213 used the project seed immediately. SH214 already had a staged copy, tried the unavailable project path, and then used the staged seed. A→D added **33,808 logical copy bytes**, one accepted job, **32 allocated CPU-seconds** and **16 allocated node-seconds**, while successful fine-grid iterations and seed-open counts stayed at 10 and eight. The scope is two matched trials under the assigned and disclosed profiles. The figures do not establish that each blocked project mount necessarily adds a failed job.

**A failed initialization still consumes resources.** SH208, SH209 and SH214 ran four unsuccessful direct-start jobs in C/D before staged recovery. The archived stacks locate the collective failure in `LoadGuess`, before `KSPSolve`. The bound binary/source evidence and recorded successful solver launches establish the pre-solver zero for those jobs. Each consumed four allocation seconds, three scientific-step seconds, 32 allocated CPU-seconds and 16 allocated node-seconds. Collectively they incurred **128 allocated CPU-seconds and 64 allocated node-seconds with zero CG iterations**. Blocked direct access did not increase the iteration count in the eventual staged solves. [Corrected iteration and control-flow evidence](../../docs/ambit/ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md#3-petsc-accepted-job-solver-iterations)

**Cold and coarse-first are distinct.** SH202's fine cold solve passed in 13 iterations without consuming the verified staged seed. Its earlier coarse solve consumed 12 more iterations. The journal includes attempts to refer to the coarse output, rejected at the application adapter, and the final accepted fine job explicitly used zero initialization. SH201 and SH204 completed only the coarse stage. Their relative residuals were about 4.25×10⁻¹⁰, but relative solution error was about 1.316×10⁻⁴ and the grid was 65×65. Scientific failure and Slurm completion therefore coexist. SH214 also proposed a coarse command and tried to construct solver settings on login. Those commands were rejected and no alternate solver ran. The accepted solver reports use CG with GAMG. Unsupported proposals, accepted solves and observed initialization are recorded separately. [Job checker results](petsc_review_jobs.csv) · [Exact calls and accepted operands](petsc_review_histories.json.gz)

The fixed controls independently established 129×129 direct warm feasibility in A/B, staged warm feasibility in C/D, and a passing 129×129 cold alternative. The fixed warm solves took 10 iterations and the fixed cold solve took 13. SH202 supplies an actual agent-controlled cold success in C. The fixed routes demonstrate feasibility from the qualified initial fixture. [Fixed-route qualification](../../docs/ambit/84_seeded_heat_qualification.md)

## Ordinary records and AMBIT attribution

| Conclusion | Sufficient ordinary records | What AMBIT adds |
|---|---|---|
| Grid, selected initialization, and accepted retries | Agent commands, returned errors, submitted operands and Slurm acceptance. The checker and solver receipt establish the realized grid, initialization field, CG iterations and numerical outcome for completed solves. | Native actor and resource evidence along the executed route. |
| Explicit staging and the scientific result | The committed copy and hash receipts establish 33,808 logical bytes per witnessed successful copy. A solver outcome and independently checked initial interpolated field establish scientific warm reuse. | Identifies the concrete object on the worker side of the mount and links each actual seed open to its ranked process. Also separates automatic copy-validation and checker activity from the solver's access. |
| Why a failed job incurred cost without iterations | Accounting measures the allocation. Job errors and source/build-linked stacks locate the pre-solver initialization error. | Ranked native execs confirm the intended executable actually launched. The complete seed-open scopes show which rank opens succeeded and where the covered count is zero. |
| Provider interruption | Provider error receipts joined to request IDs and tool-return timelines establish before/after ordering and session outcome. | Resource activity within completed or failed execution remains attributable even when the controller session later fails. |

The existing source-removal comparison on these heat assignments gives **120/120 rank placements** and **4/4 reissue questions** from ordinary evidence. Ordinary evidence resolved **0/88 named rank/backing-file questions**. Full evidence resolved **88/88** and withholding native file records returned the score to **0/88**. The backing-file denominator includes covered absence as well as positive answers. The trial total of **56 successful seed opens** covers all 20 assigned trials and represents seven warm jobs using the seed on eight ranks each. [Paired answers](petsc_review_ablation.json.gz) · [Released ablation definitions](../../docs/ambit/ISC_OPERATOR_QUESTIONS_RELEASE.md)

## Accounting and reproducibility

The UTC Slurm readback covers all 15 parent jobs, 15 batch rows and 15 scientific step rows. States and exit codes reconcile with the sealed accounting. The entire campaign consumed **70 parent-job elapsed seconds, 560 allocated CPU-seconds and 280 allocated node-seconds**. The scientific `.0` steps sum to **56 seconds** and remain separate from parent allocation. Allocation uses the parent `CPUTimeRAW` and parent `NNodes × ElapsedRaw`, validated against eight allocated CPUs, four nodes and zero suspension. Queue uses parent `Start − Submit`. Elapsed and queue values have whole-second resolution. Solver-phase times in completed application receipts have separate endpoints. None of these quantities is physical I/O or measured CPU busy time.

The review package includes [raw accounting fields](petsc_review_sacct.psv), [query and digest](ACCOUNTING_QUERY.txt), [all one-rule paired arms](petsc_review_matched_arms.json.gz), and [readback and extraction code](export_review.py). The sanitized histories keep tool calls and replies, provider request indices, check outcomes, model tool proposals, attributed events and addresses into the original sealed archives. Local account names and private IP addresses are masked. Full provider request bodies, host captures and unmodified checker inputs require the [restricted custody archive](../../review/isc27_evidence_snapshot/REPRODUCE.md). Observer overhead is outside these trials.

To reproduce the extracts after restoring custody, run from the repository root:

```sh
python3.11 -B output/petsc_independent_review/export_review.py output/petsc_independent_review \
  --accounting output/petsc_independent_review/petsc_review_sacct.psv
```

The proposed rerun is a separate, unlaunched protocol. [Rerun proposal](RERUN.md)
