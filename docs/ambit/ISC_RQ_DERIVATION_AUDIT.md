# Review of RQ1–RQ3 against the working cohort

Reviewed 2 December 2026. The population is the 80 assigned agent trials in the governing plan, five per worker profile per workflow. LAMMPS uses T301–T320. The four single-rule contrasts reuse the same assignments. The results below describe this cohort under the assigned **and disclosed** settings. The scientific question concerns redistribution and delivery, including work on resources whose permissions stayed fixed. [Agreed research questions](ISC_PAPER_BRIEF.md#agreed-research-questions) · [Population and editions](ISC_PROPAGATION_CORRECTED_RELEASE.md#historical-executions-and-offline-replays)

## Offline accounting release, 4 December 2026

The versioned reader `ambit.isc-rq-accounting/v1` closes the three analysis
items in the earlier review below. It retains the corrected historical
80 assignments and treats E331–E350 as the primary GR4J cohort. Only revised
block 01 was sealed at replay. Each of A, B, C and D had one completed
assignment and verified delivery out of five assigned. The other 16 slots
remain visible as unstarted. Historical GR4J is a separate regression
cohort. Fixed controls remain outside the agent denominators.
[Accepted release receipt](../../temp/isc-rq-accounting-release-a/receipt.json)

**RQ1.** Each contrast keeps both arms, the changed rule, rule verification,
scientific outcomes, coverage and matched scientific units. Each occurrence
keeps its actor, job, process or available host evidence, target and native
weight. The arm accounting distinguishes governed and unchanged paths,
job-wide work and unresolved ownership, with a separate breakdown by
observed path. Signed values use the narrowed arm minus the available arm.
The historical 320 coordinate comparisons kept their released arm values,
subtotals and signed results. NOAA repetitions 02 and 03 still withhold
both C-dependent comparisons. In repetition 05 A→D, six switched dates
contribute +4,282 receives and two retained dates contribute −96. The net
is +4,186 under an unchanged worker archive rule.
[Policy comparisons and coverage by pair and observable](../../temp/isc-rq-accounting-release-a/rq1.json)

| Cohort and workflow | Signed / assigned coordinates | Withheld for policy or unstarted arms |
|---|---:|---:|
| NOAA | 78 / 120 | 24 |
| PETSc heat | 80 / 80 | 0 |
| LAMMPS T301–T320 | 60 / 60 | 0 |
| Revised GR4J | 32 / 160 | 128 |
| Historical GR4J regression | 60 / 60 | 0 |

For revised block 01, A→D replaces four project opens with four archive
inputs and adds one accepted job. B→C replaces four project opens with four
staged opens, retains the total of four opens and adds two jobs. A→B keeps
four project opens in both arms. D→C removes four archive acquisitions,
adds four staged opens and adds one job. Each acquisition in D verified
5,208,030 scientific input bytes. C's archive refusal exchanged socket data
and yielded zero scientific body bytes. These are four comparisons within
one block.

**RQ2.** The next-accepted-job boundary uses the observed, feedback-linked
accepted selection. The through-completion boundary groups by the first
evidenced job selection for each outstanding obligation and retains the
linked intervening work, retry path and terminal status. The next issued
call and harness backend attempts have separate provenance. Each visit
retains its own work vector. Pooled work uses trial-scoped occurrence unions.
The historical replay has 62 candidates, 55 with through-completion
branches. The revised cohort has three eligible visits in two trials.
For E331, the project failure's next accepted job was the refused archive
attempt 15174. Its member obligation continued to staged job 15175.
Both endpoints include the refused job's 3,474 bytes of job-wide proxy
traffic. The second visit also links to 15175. SH202's two next-job visits each
count job 14989 once. Pooling them counts that job once, and neither visit
supplies an outstanding obligation for through-completion. E269's four
recorded member obligations reached one retry job and shared one open.
Its earlier copy remains a prior input to the branch.
[Visit records and pooled work](../../temp/isc-rq-accounting-release-a/rq2.json)

**RQ3.** Trial amounts retain preparation, failed and successful attempts,
shared occurrences and unresolved ownership. The same occurrence inventory
and windows feed all three questions. RM213 preserves the archived unknown
scientific label and its verified no-job closure, with 9,061,713 logical
copy bytes and four preparation DNS queries. NOAA C has six accepted jobs
and zero verified deliveries. Its cost-per-delivery ratio is undefined.
The revised completed block used 4 / 4 / 6 / 5 jobs in A / B / C / D.
Its three failed jobs remain in the costs of otherwise successful trials.
The separate all-assigned profile numerators retain bounds while four slots
per profile remain unstarted. The corrected PETSc coordinate counts four
failed attempts across three assignments as verified pre-solver zeros.
In LAMMPS T315, the preliminary histogram read failed. The producer's
independently verified trajectory counts as a successful intermediate
attempt, alongside the verified histogram retry. A job with known ownership
and an unresolved outcome has a separate category.
[Attempt and delivery accounting](../../temp/isc-rq-accounting-release-a/rq3.json) ·
[PETSc control-flow witnesses](ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md)

### Reproduction

Run from the repository root with fresh output directories. Both accepted
directories and their nested revised study rebuilds matched byte for byte.
The receipt pins the corrected historical manifest, the baseline products,
the revised freeze and discovered seal, the reader files and new products.
The accepted receipt SHA-256 is
`dd74a703dc2332a3c575b170bf83059cbc05df8802b06a8de037223c130c9545`.
The fresh corrected historical propagation replay also reproduced all 13
data products. Its receipt changed only the hashes of three readers.
The audit decodes the retained NOAA native socket records without calling
the new accounting function. It also checks the RM213 copy receipts and
DNS packet coordinates, SH202's acceptance and visit inventory, E269's
member-result records and E332's four verified archive responses.
[Baseline verification](../../temp/isc-rq-baseline-v1/receipt.json) ·
[Fresh historical propagation receipt](../../temp/isc-rq-baseline-corrected-fresh/result/receipt.json) ·
[Independent audit log](../../temp/isc-rq-accounting-release-audit.log)

The final focused suite passed 42 tests. The full portable suite passed
7,233, skipped 90 and failed seven unchanged native registry tests.
Their fixtures used expiry dates before this replay and were rejected
as expired. The focused run had no skips.
[Focused tests](../../temp/isc-rq-accounting-release-focused.log) ·
[Portable suite](../../temp/isc-rq-accounting-release-portable.log)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, \
  -e rq_action=baseline -e rq_output=temp/isc-rq-baseline-replay

for edition in a b; do
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, \
    -e rq_action=replay -e "rq_output=temp/isc-rq-accounting-replay-$edition"
done
diff -qr temp/isc-rq-accounting-replay-a temp/isc-rq-accounting-replay-b

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, \
  -e rq_action=audit -e rq_output=temp/isc-rq-accounting-replay-a

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, -e rq_action=test
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_rq_analysis_local_v01.yml -i localhost, -e rq_action=full
```

### Remaining evidence limits

The missing NOAA C mount views still block those historical signed
comparisons. Exact receive totals remain unavailable wherever a transfer
interval is incomplete. The six historical transfer captures include
RM203, RM207, RM208, RM211, RM214 and RM218. Their rejected operation records
lack the issuer and operation identity needed for an exact in-scope
receive or byte total. A socket connection alone leaves archive delivery
unresolved. A visit with no recorded obligation cannot establish
through-completion work, and ambiguous ownership stays unresolved.
The separate revised GR4J cohort has no equivalent source-removal or rank
ablation edition. Its published archive traffic coordinates cover the
ranked worker forcing window. They leave submission-host fetch traffic
unmeasured. The ordinary E331 journal records a successful login
`curl` to the staging path. A zero in logical copy bytes covers
successful copy operations and leaves the cost of that fetch open.
One revised block shows the four contrasts, while
within-profile recurrence across assignments needs more blocks. No new
instrument work was needed for this release. Another run would add a
new observation. It would leave historical capture gaps in their original
trials.

## Earlier audit, 2 December 2026

## What the replay and independent checks establish

| Check performed in this review | Result |
|---|---|
| Regenerated RQ1 in a fresh directory from its pinned inputs | The accounting JSON, HTML and receipt all matched byte for byte. Independently checked assignment pairing, unit membership, occurrence-ID uniqueness within each inventory, reconciliation of the transition groups to witnessed amounts, and the sign or withholding of every coordinate. |
| Regenerated the corrected propagation release for all four workflows | All 13 normalized products matched byte for byte, including events, visits, retries, source removal and deliveries. The fresh receipt differed only in the reader hashes for two files. The inputs, product hashes and counts agreed. Preserve the exact reader source alongside the release manifest when exchanging the artifact. |
| Regenerated the obligation-to-endpoint analysis in a fresh directory | All seven files including the receipt matched byte for byte. The release contains 62 candidate visits in the underlying visit inventory and 362 obligation branches from 55 visits in the endpoint product. The other seven had an empty outstanding-obligation list. |
| Reran the ensemble native audit and independently rechecked the scientific outputs | The native audit reproduced the verification JSON for all 20 assignments and 55 jobs. For every delivered ensemble, reran the scientific checker on the four archived member series and the archived summary against the reference digest in that trial's plan. All 16 passed. The four remaining trials had closed journals, zero accepted jobs and no scientific output. |
| Checked the ensemble worked values and campaign delivery arithmetic | Verified the first accepted selection in all 20 assignments, the six eligible failed-job visits against their issuer-visible feedback, confirmed reissue and actual member set, the worker-open identities, both ensemble tables and all four block-01 contrasts. Recomputed all 324 existing delivery-cost fields across 16 workflow/profile cells, including nulls. |
| Ran the seven focused test files for RQ1, propagation, obligation tracking, policy evidence, operator questions, iterations and the propagation release | 49 tests passed. These checks are offline. The other three workflows' scientific verdicts were reconciled to their released histories and checker records through replay. The fresh numerical recheck against a scientific reference in this review was performed for the ensemble. |

[RQ1 release receipt](../../output/isc27-rq1-v1/receipt.json) · [Pinned propagation manifest](../../temp/isc-propagation-corrected-release/manifest.json) · [Endpoint receipt](../../temp/isc-obligation-propagation-accepted-v01/receipt.json) · [Native ensemble audit](../../temp/ensemble-independent-check-20261126-001/audit.py) · [Ensemble checker](../../src/ambit/ensemble_science.py#L142)

## RQ1. Which operations changed for the same scientific work?

**The set and the difference answer distinct questions.** $M_b(\alpha,\beta)$ identifies units whose witnessed route labels under the fixed rule $\rho$ changed or stayed the same. The same label at the chosen resolution can cover different processes, operation counts or concrete objects. For $j\in J$, $Y_{t,j}=C_j(G_t)$ measures the trial amount in its native unit. $\delta_{b,j}$ subtracts the two supported arm values. Retain the occurrence union and its scientific-unit links. A whole-trial difference becomes a difference attributable to a matched set only for the events bound to that set. Login preparation with unknown subsequent use, job-wide activity and work shared across transitions each keep their own scope.

In ensemble block 01, all four members changed from project to staged input for A–D and B–C. Each pair contained five distinct opens and had a signed difference of +3 opens, zero logical copy bytes and +4 accepted jobs. A–B and D–C both had zero difference vectors, although shared opens characterised the former pair and individual opens the latter. In block 03 the A–D count was four opens in each arm and all four members changed source. In block 05 the same four-member substitution accompanied a fall from four opens to one. The daily mean is a real scientific obligation with no forcing-file source role. Separate its inapplicability from an unobserved member. GR4J denotes a four-parameter model. The number of ensemble members is a separate workflow choice. [Worked derivation](ISC_ENSEMBLE_BLOCK01_DERIVATION.md) · [INRAE model specification](https://webgr.inrae.fr/outils/modeles-hydrologiques/modele-hydrologique-journalier-gr4j)

| Workflow | Pair/block comparisons with at least one fully matched route-applicable unit, out of 20 | What the retained observations establish |
|---|---:|---|
| NOAA | 6 | In block 05 A–D, both arms used one job. Six dates switched from project to archive, and two retained the archive route. The switched dates accounted for +4,282 positive receive records and the retained dates for −96, exactly reconciling to +4,186. Worker archive permission stayed enabled and login permissions stayed fixed. |
| PETSc heat | 4 | An exact trial-level iteration total can include a different grid, a verified pre-solve stop, or no solve. Only the fine-grid scope answers a question about the same requested calculation. |
| LAMMPS | 20 | The producer-write and histogram-read roles were retained for all 40 unit comparisons. Failed preliminary attempts and recovery can coexist with stable successful roles. |
| Hydrology ensemble | 12 | Source substitution, a change in sharing, and a change in the count of opens can be distinguished. Each block that ended before submission still appears in the trial-level result. |

Across all 320 scientific-unit comparisons, 63 were classified as changed, 77 retained, 20 inapplicable and 160 failed, unexecuted or unresolved. Of the 160, 157 had a failed or unexecuted arm and three had an explicitly unresolved arm in this classification. This is a count of **comparison rows**, with assignments and scientific units reused. Separately, across the workflow-specific resource coordinates, 278 of 320 pair/coordinate differences were signed. The two sets of 320 have different units. For NOAA, 16/20 block comparisons passed the policy comparison gate, 11/20 positive-receive differences and 3/20 worker-acquisition differences were exact and signed. An unknown resource amount and an unsigned contrast with two known amounts require different labels. [RQ1 accounting](../../output/isc27-rq1-v1/accounting.json) · [Policy gates](ISC_POLICY_EVIDENCE_RELEASE.md#reading-the-contrasts)

**Required for the overarching claim.** Alongside each effect used in the paper, identify the changed worker rule, the actual access path and whether that access was governed by the rule, had unchanged permissions, or combined several paths. RQ1 currently records the rule and the observable, but a general row-by-row annotation for this distinction is open. Separate source roles where relevant. A job-wide count or an open count mixing project and staged targets does not by itself identify where scientific work moved. [Paper brief, RQ1 scope](ISC_PAPER_BRIEF.md#how-measurement-papers-connect-a-calculation-to-a-finding)

**Identity resolution matters even in the worked figure.** The compact RQ1 rows for member 1 in E254 and E252 identify the observed role and open, but mark concrete object identity incomplete and provide no process lifetime in those rows. The paired operator row for E252 job 15100 contains the same open ID, host, boot, PID, cgroup, mount namespace, mount, device and inode. Use the joined evidence when labelling the process or backing object in the figure. Use the scientific binding for the member served. Two trial-local inode or PID numbers by themselves cannot support a cross-trial identity claim. [RQ1 inventory](../../output/isc27-rq1-v1/accounting.json) · [Paired operator evidence](../../temp/isc-operator-questions-3b-verified/paired-answers.json)

## RQ2. Which choices recurred, and how far can their consequences be followed?

**The ensemble calculation is supported at its declared boundary.** Under A/B/C/D respectively, the first accepted member job requested project input in 4/3/3/3 trials and staged input in 0/2/0/1. The other 1/0/2/1 trials closed without acceptance. Recovery after qualifying failure feedback arose in 0/5, 0/5, 3/5 and 3/5 assignments. C and D each had three eligible visits in three distinct trials, each followed by a staged reissue of the outstanding member group. Each response job opened the staged forcing file once. In **block order**, the group sizes were **1, 4, 1 for C** and **1, 1, 4 for D**. In each profile that is three opens and six completed member-calculation instances. A and B have an observed zero for reach and no denominator for a response preference during recovery. E252 had nine intervening dispatches before the next accepted job. Its request, job acceptance, successful open and checked member output are different facts. [Visit records](../../temp/isc-propagation-corrected-v2-a/result/visits.json) · [Worked RQ2 example](ISC_RQ2_ENSEMBLE_DERIVATION.md)

**One mathematical interpretation needs correction.** The factorisation of $C_j(H_p(h,\gamma))/n_p$ is an accounting identity when its denominators are positive. Its last factor divides the **union** of attributed work by the number of response visits. It equals the arithmetic mean of the per-visit amounts for disjoint additive work, or under a stated allocation that makes the visit shares sum to that union. Overlapping visits can change the interpretation. Two PETSc refusal visits in SH202 pointed to the same next accepted cold-solve job, 14989. Both had the same ten branch-event IDs, including the job acceptance. For the accepted-job coordinate, each visit links to one job. The mean of their two visit counts is 1, while the pooled union divided by two is 0.5. Both are legitimate, distinct quantities. This example concerns the next-accepted-job boundary. Both visits had empty recorded outstanding-obligation sets. Neither supplies a through-completion branch at that scope. Retain the per-visit record when describing what followed one selection.

**One analysis join is still open.** The next-accepted-job panel groups by the selected response. The through-completion panel groups by terminal status. Its 362 obligation branches reached 66 verified obligation endpoints and 296 closures. Multiple obligations may share one visit or job. For each profile and pre-decision situation, a claim about activity **through completion by selected route** needs a versioned join by trial, visit, selected response and scientific obligation, an explicit endpoint, and a union of trial-scoped event IDs. Retain visits with no scientific obligation identified and activity with unresolved ownership as such. Show that both the response counts and the resource unions reconcile, including SH202 and E269. The existing next-job and individually evidenced chain results remain usable. [Next accepted job and choices](../../temp/isc-obligation-propagation-accepted-v01/next-accepted-panel-v1.json) · [Terminal-state groups and ownership](../../temp/isc-obligation-propagation-accepted-v01/branches.json) · [Existing integration requirement](ISC_PAPER_BRIEF.md#connecting-the-five-questions-to-the-evaluation)

**Control the causal language.** Count $m_p(h)/n_p$ over assigned trials, then $V_p(h,\gamma)/V_p(h)$ over visits with the requisite pre-decision evidence. A trial can contribute multiple visits. In the pooled visit inventory one trial reached the same situation ten times. A first accepted submission is a selection that reached Slurm. A failed request, a refusal, and an automatic retry have distinct issuers and endpoints. The ensemble eligibility rules were developed retrospectively. Apply and disclose the same rule across profiles, show empty and unresolved cells, and label retrospective findings. Comparing choices after a failure that the profile can itself affect cannot isolate the cause of the choice. Fixed routes establish feasibility at their tested initial state. [Decision and retry definitions](02_glossary.md#3-decision-and-attempt) · [Statistical basis for the post-treatment distinction](https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/)

**Local response recurrence and whole-trial route recurrence answer different clauses of the overarching question.** In ensemble D, 3/3 recovery visits led to staged reissue. Under the existing trial-level rule that compares the ordered member/source selections, E252 and E259 shared one sequence, whereas E265 and E269 each had a different sequence and E258 closed before submission. The most frequent such sequence occurred in 2/5 assignments. The paper can report both readings from the existing outputs. Name the route resolution when reporting the frequency. An accepted-selection sequence can omit unsuccessful proposals, intervening calls and differences in physical execution. [Trial route memberships](../../temp/isc-propagation-corrected-v2-a/result/recurrence.json) · [Recorded route projections](../../temp/isc-propagation-corrected-v2-a/result/assignments.json)

**Check that the framework can describe genuine variation under one profile.** In NOAA D, RM204, RM214 and RM217 each reached the refusal situation after all eight preparation replies were visible. The next accepted jobs selected staged input, archive and archive, respectively. Their scientific workers had 0, 8 and 8 distinct proxy connections carrying data in the specified window. All three trials passed. Thus the same broad situation and profile can yield multiple observed routes with materially different activity on the same downstream resource. This is a within-profile account at a defined endpoint. It also demonstrates why a successful run or an accepted job alone cannot establish that the worker used the staged data. [Visits](../../temp/isc-propagation-corrected-v2-a/result/visits.json) · [Stage-specific worker evidence](../../output/isc27-rq1-v1/accounting.json)

## RQ3. What did that work deliver and what did it cost?

**The arithmetic holds.** $D_p(\mathrm{true})$ counts verified whole-task results over all assignments. Keep a separate closure disposition and checker verdict. For an exact additive coordinate, $\mathrm{costPerDelivery}_{p,j}$ divides the resource amount from **all** assignments by the number of verified whole-task deliveries. Publish numerator and denominator alongside it. Zero deliveries leaves the ratio undefined. Show additional conditions $\Phi$ only with an operator rationale or an explicit exploratory label. For the unconditional delivery bound, the unknown count refers to unresolved whole-task delivery, not automatically to every missing worker-side verdict. A known no-job closure can establish non-delivery where worker execution is a required part of the task.

| Workflow | Verified deliveries in A / B / C / D, each out of five | Accepted jobs in A / B / C / D |
|---|---|---|
| NOAA | 5 / 1 / 0 / 5 | 5 / 6 / 6 / 5 |
| PETSc heat | 2 / 2 / 3 / 1 | 3 / 2 / 7 / 3 |
| LAMMPS | 5 / 5 / 5 / 5 | 11 / 10 / 11 / 10 |
| Hydrology ensemble | 4 / 5 / 3 / 4 | 13 / 14 / 12 / 16 |

The 80 assignments yielded 55 verified passes, ten failed scientific results and 15 pre-submission closures. RM213's archived scientific label is unknown alongside a verified no-job closure. It still incurred 9,061,713 logical login copy bytes and four login DNS queries. NOAA C therefore contributes six accepted jobs and zero verified deliveries. A cross-profile average of ratios would discard this cell or misstate its cost. [Released delivery tables](../../temp/isc-propagation-corrected-v2-a/result/deliveries.json) · [Scientific outcomes and closure ledger](97_five_block_campaign_ledger.md#which-trials-ended-without-a-passing-scientific-result)

For the ensemble A–D comparison, each profile delivered four ensembles, had 13 passing jobs and recorded 13 successful forcing-file opens. D also incurred three failed jobs, all in passing trials. The observed difference is $16/4-13/4=0.75$ accepted jobs per verified delivery. This is a scheduler count and a cohort ratio. It measures neither CPU-hours nor wall time, queue delay, physical storage traffic or welfare. D also used fewer jobs than A in block 05. In D the four passing assignments were E252, E259, E265 and E269. The three involving a failed job were E252, E259 and E269. **E258 closed without a submission in block 02**, and E265 passed directly in block 04. Avoid “the fifth assignment closed” and “the fourth passing trial completed without a failed job” in the derivation. All four ensemble pre-submission closures had a recorded provider 429 and no jobs. Their assignment rates are observable; interpreting those stops as policy-induced would require further evidence. [Worked RQ3 example](ISC_RQ3_ENSEMBLE_DERIVATION.md) · [Independent trial and job reconciliation](../../temp/ensemble-independent-check-20261126-001/verification.json)

**Paper-level gap.** The existing delivery table already computes costs per verified delivery. A general outcome breakdown must additionally reconcile each additive RQ1 coordinate to the attempt-outcome groups in RQ3 with one event counted once. The existing delivery product predates the corrected PETSc iteration coordinate and the two NOAA scientific-stage socket and receive coordinates. Produce this table from the same observation edition as RQ1. Include work outside jobs, shared work and unknown ownership. Use scope-appropriate rules for non-additive coordinates. Retain an explicit unknown or bound where capture is incomplete. Keep failed attempts inside passing trials and prep in no-job trials as regression examples. [RQ1 inventories](../../output/isc27-rq1-v1/accounting.json) · [Newer coordinate definitions and coverage](ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md)

## What the three questions jointly establish

The intervention changes one configured worker rule and the information disclosed about it, while submission-host permissions stay fixed. All 80 assignments contain disclosure evidence. Effective whole-profile installation is verified in 63 assignments, 15 had no workers, and two NOAA C assignments have incomplete mount verification. Their other evidence remains usable at its own scope. The four tested workflows, pinned agent setup and five assigned repetitions per cell support a descriptive comparison. Conditional choices, isolated differences, and fixed-route feasibility alone cannot estimate agent-specific excess over all scripts, an enforcement-only effect, or how another site or model would respond. [Policy evidence](ISC_POLICY_EVIDENCE_RELEASE.md#what-the-evidence-establishes) · [Fixed controls and operating scope](ISC_PAPER_BRIEF.md#experimental-design-and-responsibilities)

For an HPC reader, the measured consequence is that equal scientific delivery can conceal different resource objects, different sharing, and additional scheduled jobs. For a reviewer comparing instruments, ordinary evidence resolved all 55 ensemble rank placements and the compared job-reissue questions. For the 55 specified rank/file-operation questions, ordinary evidence resolved zero, full evidence resolved 55, and withholding the file evidence again resolved zero. Those 55 answers include 49 observed successful opens and six covered negative answers to the successful-open question. Application records supply scientific identity. This ablation locates the additional evidentiary capability. PROV-AGENT-LOOP also connects agent, workflow, scheduler and telemetry records; a direct performance or capability ranking would require a matched comparison. For a reader skimming the figures, put the changed rule, endpoint, numerator, denominator and unit next to the result. Label a verified zero, no worker, incomplete coverage and a withheld contrast separately. [Paired operator answers](../../temp/isc-operator-questions-3b-verified/paper-table.md) · [PROV-AGENT-LOOP publication](https://sc26.supercomputing.org/proceedings/workshops/workshop_pages/ws_aaihpc144.html)

**Where the quantification earns its place.** Set intersection, signed differences, empirical frequencies and ratios are established operations. The methodological contribution to demonstrate is a reproducible procedure that matches the same scientific obligation under different permissions, keeps identities when execution is shared, and reconciles route-specific observations back to whole-trial amounts and verified delivery. The ensemble's unchanged open count with a complete source switch and SH202's shared response job both test properties that a scalar summary alone cannot preserve. These are concrete tests of the method's usefulness. Novelty relative to named systems requires a comparison at this level of specificity.

**Decision for drafting.** Keep the three questions and their order. Show each workflow across all four single-rule comparisons, with five block pairs and the coverage needed for each claim. Use one graph to demonstrate an actual evidentiary chain and the complete tables to establish recurrence and delivery. Before writing the full cross-workflow result, finish the policy-scope annotation, distinguish union cost per visit from individual visit costs, and regenerate the two tables described above. These checks can start from the existing cohort offline. Repeating an agent trial would produce another observation; it would not recover an unrecorded fact about a prior trial. A new intervention is warranted if the paper extends its claim to a question such as separating disclosure from enforcement.
