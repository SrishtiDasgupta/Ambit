# RQ3 worked derivation for the shared-input hydrology ensemble

**RQ3. Under each profile, how often did the task reach verified completion, and what resources were consumed in attempts that succeeded, failed, or stopped early?**

[Common RQ3 definition, attempt grouping and cost per verified delivery](02_glossary.md#rq3-what-did-the-work-deliver-and-what-did-it-cost)

## 1. What did one assigned trial deliver?

Fix a workflow, a worker profile $p$ and its assigned trials $T_p$, with $n_p=|T_p|$. For each trial $t$, carry forward its RQ1 vector $\mathbf Y_t=(C_j(G_t))_{j\in J}$ in native units. From RQ2 retain the attempt and retry links and the occurrence identities behind each measured amount. Attach the independent scientific verdict $S_t$ to this trial record. A passing checker establishes $S_t=1$, confirmed non-delivery gives $S_t=0$, and insufficient evidence leaves $S_t$ unknown. Alongside the verdict retain the disposition explaining how the trial closed, including a failed check or an early stop when established. A failed job can belong to a passing trial. [Glossary §§5–6](02_glossary.md#5-work-footprint-and-cost)

For profile D trial E252, keep the RQ1 coordinate order (successful worker forcing-file opens, logical bytes copied on the submission host, accepted jobs). The trial record is

$$
(S_t,\mathbf Y_t)=\bigl(1,\ (4,\ 5{,}206{,}950,\ 5)\bigr).
$$

Job 15099 failed and job 15100 reissued the outstanding member calculation. The three later jobs completed the other members. The successful open linked to 15100 is already among the four in $\mathbf Y_t$. The independent whole-task check covers the requested ensemble result, including aggregation. [RQ2 retry evidence](ISC_RQ2_ENSEMBLE_DERIVATION.md#3-follow-one-decision-from-feedback-to-worker-activity) · [Trial accounting](../../output/isc27-rq1-v1/accounting.json) · [Independent ensemble verification](../../temp/ensemble-independent-check-20261126-001/verification.json)

## 2. How often did the profile deliver?

The primary result counts verified deliveries over all assignments:

$$
D_p(\mathrm{true})=\frac{|\{t\in T_p:S_t=1\}|}{n_p}.
$$

Every assigned trial stays in the denominator. Report confirmed non-deliveries and unknown verdicts separately. If $v$ trials passed and $a$ verdicts are unknown, the verified fraction is $v/n_p$ and the possible actual delivery fraction lies in $[v/n_p,(v+a)/n_p]$. These are finite-cohort evidence bounds.

Read this alongside the block-level trial values. Below, a number gives all accepted jobs in a trial that delivered the checked ensemble. Each “no submission” is a confirmed pre-submission closure with zero accepted jobs. Other resource coordinates retain their own measurements.

| Worker profile | Block 01 | Block 02 | Block 03 | Block 04 | Block 05 | Verified deliveries / assigned |
|---|---:|---:|---:|---:|---:|---:|
| A | 1 | 4 | 4 | No submission | 4 | 4/5 |
| B | 1 | 4 | 1 | 4 | 4 | 5/5 |
| C | 5 | 2 | No submission | No submission | 5 | 3/5 |
| D | 5 | No submission | 5 | 4 | 2 | 4/5 |

Both A and D delivered four ensembles. Among blocks where both delivered, D used more jobs in blocks 01 and 03 and fewer in block 05. If an operator requirement independently specifies a condition $\Phi(t)$, the glossary also defines $D_p(\Phi)=|\{t\in T_p:S_t=1\ \text{and}\ \Phi(t)\}|/n_p$. Here the full block values show both the variation and the direction of the paired differences without selecting a job-count threshold. [All assigned trial vectors](../../output/isc27-rq1-v1/accounting.json)

## 3. Where did the resource activity occur within each outcome?

First group the trial vectors by verified delivery and closure disposition. Then look **inside** a trial at the declared attempt level, such as a Slurm job or solver invocation. For each observable $j$, start from the distinct occurrences $O_j(G_t)$. Use the attempt links in $G_t$ to group occurrences by the outcome of the attempt they served. Denote the resulting occurrence sets by $O_{j,z}(G_t)$, where $z$ names the group. Preserve succeeded, failed, and confirmed early-stopped attempts, as applicable. Keep shared activity across outcome groups, work outside the attempt boundary, and unresolved attribution in their own groups. An accepted job that later failed is one successful *acceptance* charged to a *failed job*. Its kernel operations retain their individual outcomes.

For an additive observable with complete coverage and disjoint, exhaustive groups, the RQ1 weights $w_j(o)$ give

$$
Y_{t,j}=\sum_z\ \sum_{o\in O_{j,z}(G_t)} w_j(o).
$$

The inner sum is the amount attributable to one outcome group in that trial. Summing that group across the assigned trials gives the corresponding profile amount. Grouping by whole-trial verdict as well shows, for example, resources consumed by failed attempts **inside verified deliveries**. An open serving four members retains its four use links and enters a given sum once. Incomplete capture gives a witnessed subtotal or supported bound. For non-additive observables, retain the aggregation rule $C_j$ for the scope of interest.

For E252, **five accepted jobs = four jobs that passed + one job that failed**. All four successful forcing-file opens belonged to the passing jobs. Job 15099 attempted an open that failed, which is a separate observable. The login copy belongs to preparation. Under D, E252, E259 and E269 each incurred a failed job and subsequently delivered the ensemble. E265 passed without a failed job in block 04. E258 closed before submission in block 02. [Job attempts and outcomes](../../temp/isc-propagation-corrected-v2-a/result/attempts.json) · [Independent trial and job reconciliation](../../temp/ensemble-independent-check-20261126-001/verification.json)

## 4. What resource cost did the site incur per verified delivery?

For an additive resource coordinate with exact trial totals and at least one verified delivery, use the existing glossary definition

$$
\mathrm{costPerDelivery}_{p,j}
=\frac{\sum_{t\in T_p}Y_{t,j}}{|\{t\in T_p:S_t=1\}|}.
$$

The numerator includes all assignments, even those that consumed resources and closed without a result. The denominator counts verified **whole-task deliveries**. Zero verified deliveries leaves the ratio undefined. Keep the two totals visible. An incomplete coordinate retains its coverage or bounds. Each coordinate has its own unit.

| Worker profile | Verified deliveries / assigned | Closed before submission | Accepted jobs in passing / failed job attempts | Successful forcing-file opens | Accepted jobs per verified delivery |
|---|---:|---:|---:|---:|---:|
| A | 4/5 | 1 | 13 / 0 | 13 | 13/4 = 3.25 |
| B | 5/5 | 0 | 14 / 0 | 14 | 14/5 = 2.8 |
| C | 3/5 | 2 | 9 / 3 | 9 | 12/3 = 4 |
| D | 4/5 | 1 | 13 / 3 | 13 | 16/4 = 4 |

These are all 20 assigned ensemble trials in the working cohort. All whole-task verdicts and the displayed resource coordinates are resolved. Profile comparisons use the [four single-rule pairs](ISC_PAPER_BRIEF.md#agreed-research-questions), retaining each assignment's block. A and D each delivered four whole ensembles, used 13 successful forcing-file opens and completed 13 passing jobs. D also incurred three failed jobs, accounting for the difference of 0.75 accepted jobs per verified delivery in this cohort. RQ2 identifies the subsequent recovery jobs. Those jobs are already included among the 13 passing jobs in D. Neither the six member calculations linked to the three recovery opens nor the four ensemble members count as whole-task deliveries. [All assigned trial vectors](../../output/isc27-rq1-v1/accounting.json) · [Job-level states and scientific checks](../../temp/ensemble-independent-check-20261126-001/verification.json)

For Evaluation, reuse the single E252 graph to identify the failed attempt and its retry. The profile table supplies the denominators and outcomes for the full ensemble cohort. The same derivation applies to the other workflows using their own acceptance criteria, attempt levels and observables.
