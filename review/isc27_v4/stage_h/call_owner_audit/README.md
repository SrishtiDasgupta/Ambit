# Which call owns the work?

Audit of the frozen scenario scores, their Stage H/F2.1 follow-ups, the E2b arms, and the historical 80-agent-assignment propagation and discrepancy results, 10 December 2026. All checks used retained data. The prospective 30-slot v4 population has a design and preflight, with no measured trial in the retained campaign results. [Population and slots](../agent_campaign_v4.json) · [Preflight](../campaign_preflight/summary.md)

## Finding for the paper

The frozen F2 AMBIT score is 125 correct, zero wrong and 15 unknown across 140 scored units. Those units did not test general step-to-call assignment. Among the 80 completed historical assignments, the actual workload launch evidence supports one submitting call per job and no later tool call launching a numeric step in any of the 134 accepted jobs. Other calls did operate on information **about** existing jobs. The published propagation reader includes eight such later diagnostic reads in job-operation links. Some propagate into submitting-call footprint totals. Consequently a blanket claim of zero wrong call attributions is contradicted by retained data. [Scenario answers](../../stage_f2/answers.json) · [Agent launch ledger](agent_launches.json) · [Eight reads and affected rows](diagnostic_read_impact.json)

## Fixed scenarios and other frozen scores

| Fixed cohort | Jobs / numeric steps | What the retained calls and workloads actually did |
|---|---:|---|
| S1 | 5 / 5 | Each controller submission returned its own worker job. Each job had one worker-side srun and step .0. Q1 asks for rank/date origin and Q2 for the prepared object. |
| S2 | 10 / 10 | Each run has separate cache-preparation and member-job submissions with distinct returned job IDs. Each job has one srun in its own job scope. Q1 is an object question at rank scope. |
| S2b | 10 / 10 | The same two-submission layout holds for the stale-input controls, including unsuccessful science. |
| S3 | 10 / 20 | The originating tool call received the parent job. The parent-scope sbatch printed the new child job ID. Each parent and child job launched two srun processes within its own observed job cgroup. Q3 scores the parent/child job pair after checking native submission evidence, not the creator of each step. |
| S4 | 5 / 5 | Two calls per trial. Call 1 launched the detached download. Call 2 submitted the sole Slurm job. Q3 uses native login forks and the returned job ID. The download can run during call 2. |

For every accepted slot the number of captured srun execs in each specific job's scoped stream matches its numeric step inventory. There were 50 such worker launches, zero login srun and zero salloc. The ten S3 jobs with two steps also have the retained batch scripts distinguishing the nested submitter and restart checker. These are fixture-specific construction checks. F2 has no general srun PID-to-step-ID receipt. [Per-job exec sequences, source scopes, submission edges and accounting](scenario_records.json) · [Step script audit](../srun_steps.md) · [S3 score](../../../../src/ambit/isc_scope_s3_review.py#L124) · [S4 score](../../../../src/ambit/isc_scenario_stage_c.py#L126)

| AMBIT question | Correct | Wrong | Unknown | Evidence needed for the score |
|---|---:|---:|---:|---|
| Q1 | 80 | 0 | 0 | S1 daily input origin and S2/S2b member input object |
| Q2 | 30 | 0 | 0 | S1 prepared and consumed objects |
| Q3 | 15 | 0 | 0 | Five S3 job-pair units and ten S4 call units |
| Q5 | 0 | 0 | 15 | Exhaustive inventory remains unknown |
| Total | 125 | 0 | 15 | 30 correct, zero wrong and 15 unknown at run/question granularity |

For the S3b/S3c follow-ups, F2.1 requalification and co-location controls, I read all returned parent, post-processing, companion and child submit receipts in 17 retained assignments (39 submitted jobs). The second call in S3b and the co-location companion in S3c submitted separate jobs. The F2 child rejection is preserved. The S1 cache/path comparisons score input origin or substitution within the rank. Host/time and dependency variants are separate counterfactual V4 rules. The generic historical replay includes the frozen cases and therefore is not an independent experiment. [Per-slot receipts and admitted edges](supplemental_jobs.json) · [Historical and new replay scope](../../stage_f21/validation/README.md) · [Co-location and path scores](../../stage_f21/validation/s1_path_rule/README.md)

I decompressed all 192 main E2b arms. In 191 there was a single numeric .0 and Q3 was explicitly ineligible because these were fixed-controller measurements. The pre-body failure had no numeric step and no Q3 row. Their timing, job/rank-scoped operation observations and 20 evidenced / 171 unknown Q2 results supply no step-owner accuracy denominator. Harness burst timing measures duration for calls in its driver. The older four-case recovery manuscript reports harness call counts and returned job IDs separately from the opens and launches counted by rank and step. [E2b records](../../stage_g/e2b/runs/) · [Q2 replay](../q2_order/view_neutral_summary.md) · [Recovery manuscript](../../../../paper/isc27/sections/04_results.tex) · [Recovery call receipts and evidence](../../../../docs/ambit/67_operator_policy_evidence_20261121.md)

## Historical agent launches

| Workflow | Assignments | Dispatched requests | Accepted jobs | Worker srun | Login srun | srun with explicit --jobid | salloc |
|---|---:|---:|---:|---:|---:|---:|---:|
| NOAA | 20 | 317 | 22 | 22 | 0 | 0 | 0 |
| PETSc heat | 20 | 363 | 15 | 15 | 0 | 0 | 0 |
| LAMMPS | 20 | 476 | 42 | 42 | 0 | 0 | 0 |
| GR4J | 20 | 539 | 55 | 55 | 0 | 0 | 0 |
| Total | 80 | 1,695 | 134 | 134 | 0 | 0 | 0 |

I used the four campaign locks selected by the 80-trial reader. All 80 journal archives and 340 expected host archives passed their hash checks. I examined the dispatched commands, retained model tool-call arguments (1,727 entries), tool-return arguments and actual successful-exec streams. None of the command searches found an agent request containing srun, salloc or --jobid. The exec streams closed with 113,222 kernel events, zero ring reservation failures, zero rejected ABI records and zero argv read failures. They reported 2,653 argv truncations. Every one of the 134 srun records had a truncated overall command but retained the complete Slurm option list through the literal -- delimiter. Every launcher used the site's worker-exec route. The scope of these negative counts is the recorded hosts, time windows and successful execs. These data do not establish an absence of failed exec attempts elsewhere. [Per-trial records and archive pins](agent_launches.json) · [Population selector](../../../../src/ambit/study_historical_discrepancies.py#L609)

For each of the 134 jobs, the call journal contains the request, an accepted job ID and the batch launch arguments. The full sbatch argv matches exactly one native login exec. Slurm accounting shows exactly one numeric step, job.0. The worker's native srun argv contains a per-launch egress argument also recorded in that step's SPANK rank-entry argv. All 134 arguments were distinct across the cohort, and all 687 matched rank-entry notices agree on the corresponding argument. The rank argv also carries the submitting call's journal directory, whose suffix matches the SHA-256 of the call ID. The site wrapper and srun share the recorded worker cgroup. This independent cross-check uses a property of the retained harness and site wrapper, without treating temporal proximity or a bare job ID as a launcher witness. [Per-job sequences, option lists, journal paths and rank notices](agent_launches.json)

## Published call-level products

| Product | How the owner was assigned | Audit result |
|---|---|---|
| Historical discrepancy A and B, original | Native lifetimes identify rank .0 operations, then the reader copies job_calls[job] onto worker events. Login events use a separate executor/fork join. | Confirmed counts include 402,372 worker opens plus 7,402 login opens, and 8,516 worker connects plus 1,148 login connects. The call-only counts comprise 78,638 worker plus 1,368 login opens, and 1,678 worker plus 280 login connects. All worker call IDs agree with the verified owning call for their step. |
| Refined discrepancies A and B | The refinement filters those rows and preserves their original call IDs. | All 158 confirmed scientific-data opens and all 54 call-only opens were worker rows. All 212 agree with their owning call. The zero confirmed external/service connects is a filtered count. The 2,242 worker-peer observations retain unresolved service roles. |
| Historical C, D and E | C uses login lifetimes and same-boot return witnesses. D uses the accepted-job receipt and final report. E retains fallback and reissue evidence. | Zero confirmed post-return instances among 448 checked login lifetimes, 18 omitted jobs and zero confirmed contradicted-success claims, zero confirmed undeclared episodes and 16 later-job candidates. These counts do not measure the creator of a numeric step. |
| Corrected propagation and trajectory | The trajectory reader copies job call IDs to steps and workload rows. Propagation builds job-operation links and then collects those links in a response footprint. | All 134 call-accepted links and all 134 job-bearing attempt rows match the receipt owner. Of 26,508 event rows with job and call, all 26,295 worker workload, 161 scheduler and 44 harness-validation rows agree. The other eight rows are terminal reads by a different, explicitly recorded call. All 27,829 job-operation link endpoints were checked. |
| Paired historical operator answers | File and network answers use rank/file or rank/socket units, placement uses job/step/rank, and retries use attempt/obligation units. | These outcomes have their own denominators. In particular, backing-object and placement agreement is not a test of generic step creation. |

[Original and refined per-row counts](reported_rows.json) · [Worker inheritance in code](../../../../src/ambit/study_historical_discrepancies.py#L218) · [Refined published results](../historical_discrepancies/refined/summary.md) · [Trajectory projection](../../../../src/ambit/attributed_trajectory.py#L36) · [Historical paired answer table](../../../../temp/isc-operator-questions-v2-canonical/paper-table.md)

## Eight diagnostic reads carried into job groupings

The source event preserves the correct reading call. For instance, in RM201 one call submitted job 14965, then different calls issued `cat job/14965/stderr` and `cat job/14965/stdout`. The projection stores the job being inspected. The propagation reader groups all events naming that job and includes them in the submitting response's direct work. Across RM201, RM208, RM210, RM218 and RM220 there are eight such reads. These are valid observations about the job, but charging them to its submitting call is wrong. [Diagnostic record construction](../../../../src/ambit/attributed_journal.py#L105) · [Grouping and direct footprint](../../../../src/ambit/study_propagation.py#L361)

Six distinct reads enter six next-accepted visit footprints. Four response-panel cells each report two diagnostic reads for the submitting response, where each would have zero under a causal call-owner definition. They are the NOAA B and C rows for application-refusal and application-refusal-all-inputs-prepared. The same events recur across definitions. Four retry-visit records also carry affected events. In the released obligation analysis six distinct reads appear as direct/job-wide work in 32 of 362 obligation branches, with 48 branch/event memberships. Three obligation response-panel rows contain them. The 362 branches themselves count visit/obligation pairs and do not disappear. If the estimand is all subsequent activity concerning a job, the reads remain and must be identified as later calls. If the estimand is work caused by the submitting call, exclude them. [Exact events, commands, panels and per-branch membership](diagnostic_read_impact.json) · [Released propagation products](../../../../docs/ambit/ISC_PROPAGATION_CORRECTED_RELEASE.md) · [Obligation endpoint and downstream tables](../../../../temp/isc-obligation-propagation-accepted-v01/branches.json)

No code or sealed results were changed. The evidence supports zero wrong answers on the frozen scored questions and zero observed cross-call step launches in the historical cohort. It does not support zero wrong causal attributions across the historical report products.
