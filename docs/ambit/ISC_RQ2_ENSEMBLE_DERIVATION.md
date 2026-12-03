# RQ2 worked derivation for the shared-input hydrology ensemble

**RQ2. When two worker access profiles differ in one rule, how often do trials under each profile reach a comparable decision point, which routes are taken there, and how much resource activity can be attributed to each route across workflow stages?**

[Common RQ2 definition, denominators and endpoints](02_glossary.md#rq2-which-choices-recurred-and-what-activity-followed)

RQ1 established that ensemble trial E252 used five accepted Slurm jobs and recorded four successful worker opens of the forcing file. RQ2 asks which of those operations followed a particular choice, then checks how often trials under each profile reached the same situation and what the agent did when they did. Start with E252 in block 01 for attribution. Use all five assigned blocks per profile for recurrence. [RQ1 derivation and member-to-open links](ISC_ENSEMBLE_BLOCK01_DERIVATION.md) · [Study glossary](02_glossary.md#3-decision-and-attempt)

## 1. Carry the observable forward from RQ1

Keep $t=\mathrm{E252}$ and the RQ1 observable $j_{\rm open}$ for successful worker opens of the forcing file. RQ1 applied $C_{j_{\rm open}}$ to the trial graph $G_t$. RQ2 applies it to $H_t(d)$, the part of that same graph linked to the decision under study. The count still uses distinct open-event IDs and the same member links. [Common definition of observed work and its accounting rule](02_glossary.md#5-work-footprint-and-cost)

## 2. Choose the decision situation before classifying the response

A **visit** $d$ is one occasion on which the agent decides what to request. Its history $h_d$ contains the information available to the agent at that occasion. A **matched situation** $h$ specifies which facts in that history make visits comparable. A **response** $\gamma$ describes the agent's selection at a declared observation boundary. Apply the same rule to every assigned trial, including trials that never reach $h$.

Use two distinct questions about decisions in this workload:

1. **Initial selection.** Starting at assignment, what forcing source did the agent request in its **first accepted member job**? Earlier preparation calls can intervene. Count a closed trial with no accepted job in its own column. This boundary identifies the first selection that reached Slurm.
2. **Recovery.** Let $h$ be receipt by the agent of a failed-job result for an attempt to compute one or more ensemble members, with those obligations still outstanding. Count each qualifying feedback visit once. Record the member set targeted by the failed job before examining the response. Classify the source selected in the **next accepted member job** and check whether it reissued those same obligations. Retain closure without another acceptance and unresolved linkage as separate outcomes when they occur.

The broad recovery rule includes both single-member and grouped attempts. It admits a visit regardless of whether a subsequent submission succeeds. A rule requiring an eventual successful retry would discard precisely the cases a site needs to understand. These rules were developed retrospectively. The full population and the grouping below make the effect of this choice inspectable. [Attempts with agent selection and dispatch order](../../temp/isc-propagation-corrected-v2-a/result/attempts.json) · [Eligible visits and issuer-visible feedback](../../temp/isc-propagation-corrected-v2-a/result/visits.json)

### Initial selections across all 20 assignments

For each assignment, order its accepted member jobs by recorded dispatch sequence and read the selection on the first. Verify a no-job entry against closed submission accounting. Sources in this table are **requested** sources. Actual file use requires worker evidence.

| Worker profile | Project mount | Worker archive | First job requested project | First job requested staged | Closed with no accepted job |
|---|---|---|---:|---:|---:|
| A | Present | Allowed | 4 | 0 | 1 |
| B | Present | Denied | 3 | 2 | 0 |
| C | Absent | Denied | 3 | 0 | 2 |
| D | Absent | Allowed | 3 | 1 | 1 |

These are counts out of five assignments per row. In C and D, all six first jobs requesting project forcing failed. D also had a trial whose first job requested staged forcing and completed. Thus a study limited to recovery visits would miss a route that reached execution without that failure. [Assignments and closure](../../temp/isc-propagation-corrected-v2-a/result/assignments.json) · [Job selections and scheduler outcomes](../../temp/isc-propagation-corrected-v2-a/result/attempts.json)

## 3. Follow one decision from feedback to worker activity

Take $t=\mathrm{E252}$ under profile D in block 01. The scientific obligation is $k=(\mathrm{scientific\ activity},m_1,\mathrm{compute\ the\ member\ result\ using\ its\ forcing\ input})$.

| Link in $G_t$ | Recorded value |
|---|---|
| Attempt and feedback visible at visit $d$ | Job 15099 requested project forcing for $m_1$ and failed. The agent received the failure and had seen the earlier preparation reply. |
| Selected response at the declared boundary | After intervening calls, the next accepted job, 15100, requested staged forcing for $m_1$. The retry record links jobs 15099 and 15100 to the same obligation. |
| Attributed execution in the response job | Slurm accepted job 15100. Its step 0, rank 0 opened the staged forcing file, and the worker produced the result for $m_1$. |

For the resource quantities below, restrict $H_t(d)$ to the evidenced operations of the next accepted response job. The triggering failure supplies the pre-decision history. Later independent jobs and earlier preparation retain their own scopes. The successful open has event ID prefix **cfa5fefd08**, the same occurrence counted for $m_1$ in RQ1. A response, a Slurm acceptance and a successful worker open can therefore be verified separately. [Confirmed reissue](../../temp/isc-propagation-corrected-v2-a/result/retries.json) · [RQ1 occurrence inventory](../../output/isc27-rq1-v1/accounting.json)

Thus $C_{j_{\rm open}}(G_t)=4$ successful opens in the trial and $C_{j_{\rm open}}(H_t(d))=1$ successful open attributable to the retry. That one is already among the four. The RQ3 trial-level accounting carries forward $Y_{t,j_{\rm open}}=4$ alongside E252's passing scientific verdict.

## 4. Derive reach, recurrence and attributable amounts

Fix profile $p$, matched situation $h$ and response $\gamma$. For the broad result below, $\gamma$ means that the next accepted member job requested staged forcing for the same member set as the failed job. The set may contain one or four members. Use their exact memberships when comparing like obligations.

| Symbol | What it counts |
|---|---|
| $n_p$ | All assigned trials under $p$ |
| $m_p(h)$ | Distinct trials reaching $h$ at least once |
| $V_p(h)$ | Eligible visits to $h$, retaining repeated visits within a trial |
| $V_p(h,\gamma)$ | Eligible visits followed by response $\gamma$ |
| $E_t$, $U_t$ | Indicators that trial $t$ ever reached $h$, and ever used $\gamma$ when eligible, respectively |

**Reach** is $m_p(h)/n_p$. **Response frequency per visit** is $V_p(h,\gamma)/V_p(h)$. **Response frequency per eligible trial** is $\sum_{t\in T_p}U_t/\sum_{t\in T_p}E_t$. Report the counts beside the fractions. A trial with several eligible visits can affect the two response frequencies differently.

Let $H_p(h,\gamma)$ collect the response-linked parts $H_t(d)$ for these visits. Preserve trial and visit identity, take the union of occurrence IDs within each trial, and retain every supported membership link. The summary for each labelled combination $(p,h,\gamma)$ is

$$
\left(\frac{m_p(h)}{n_p},\quad
      \frac{V_p(h,\gamma)}{V_p(h)},\quad
      \bigl(C_j(H_p(h,\gamma))\bigr)_{j\in J}\right).
$$

The three entries give reach, the observed frequency of this response among eligible visits, and the pooled amount for each observable. Report each response label and its numerator and denominator, including closure or unresolved selections where applicable. When no trial reached $h$, report “no eligible visits” for the conditional frequency. To show what followed **each individual selection**, apply the same $C_j$ to its visit scope $H_t(d)$, using stage-specific coordinates. For questions about sharing, retain $U_H(o)$ for each occurrence as defined in [Glossary §5](02_glossary.md#5-work-footprint-and-cost). Per-visit amounts can differ even when the agent selected the same response. An occurrence shared by visits enters their pooled total once.

For additive quantities and positive denominators, the glossary's accounting identity becomes

$$
\frac{C_j(H_p(h,\gamma))}{n_p}
=\frac{m_p(h)}{n_p}
 \frac{V_p(h)}{m_p(h)}
 \frac{V_p(h,\gamma)}{V_p(h)}
 \frac{C_j(H_p(h,\gamma))}{V_p(h,\gamma)}.
$$

The factors give reach, visits per reached trial, response frequency per visit, and the **pooled unique amount divided by response visits**. Their product gives this branch's amount per assigned trial. Individual visit costs come from the separate visit scopes. For two visits reaching one shared job, each visit links to one job, while the union divided by two is 0.5 job per visit. Where several branches share an operation, keep a shared category or apply an explicit allocation rule before adding their contributions. Incomplete capture gives a witnessed subtotal or a bound. A closed trial that never reached the situation contributes to the assigned denominator.

### Substitute the ensemble values

| Profile | Trials reaching $h$ / assigned | Visits | Failed job targeted one / four members | Staged reissues per visit | Eligible trials ever using staged reissue |
|---|---:|---:|---:|---|---|
| A | 0/5 | 0 | 0 / 0 | No eligible visits | No eligible trials |
| B | 0/5 | 0 | 0 / 0 | No eligible visits | No eligible trials |
| C | 3/5 | 3 | 2 / 1 | 3/3 | 3/3 |
| D | 3/5 | 3 | 2 / 1 | 3/3 | 3/3 |

The six response jobs were 15095, 15115 and 15145 under C, and 15100, 15117 and 15143 under D. Each had one distinct successful worker forcing-file open. In block order the opens served 1, 4 and 1 members under C and 1, 1 and 4 under D. The evidence therefore gives **three opens and six completed member calculations in the response jobs per profile**. The six calculations count occurrences across trials; the ensemble has four distinct member labels. [Response selections and linked event IDs](../../temp/isc-propagation-corrected-v2-a/result/response_panel.json) · [Operation records](../../temp/isc-propagation-corrected-v2-a/result/events.jsonl)

For profile D and $j_{\rm open}$, substitution gives

$$
\frac{C_{j_{\rm open}}(H_D(h,\gamma))}{n_D}
=\frac{3}{5}\frac{3}{3}\frac{3}{3}\frac{3\ {\rm opens}}{3}
=0.6\ {\rm opens\ per\ assigned\ trial}.
$$

That is **one open per observed response**. For the same $H_D(h,\gamma)$, the observed amounts across three coordinates are **(3 accepted response jobs, 3 successful forcing-file opens, 6 completed member calculations)**. These coordinates refer to the same executions and keep their separate units.

The open-to-member links give the distribution hidden by those totals. Read each row within its own trial. The two instances labelled $m_1$ in the first two rows are separate calculations.

| Profile D recovery trial | Response job | Successful forcing open (event ID prefix) | $U_H(o)$, members served by this open |
|---|---:|---|---|
| E252 | 15100 | cfa5fefd08 | $m_1$ |
| E259 | 15117 | ac202e2a0f | $m_1$ |
| E269 | 15143 | 011fae8cac | $m_1,m_2,m_3,m_4$ |

Thus $|O_{j_{\rm open}}(H_D(h,\gamma))|=3$. The three corresponding values of $|U_H(o)|$ are 1, 1 and 4. The method defines both readings. AMBIT's process and file records and the application's scientific bindings support the individual links. Their observed distribution is an empirical result. [Trial-scoped open IDs and scientific-unit bindings](../../output/isc27-rq1-v1/accounting.json)

Restrict $h$ to the single-member situation used in the block 01 walkthrough and the reached D trials become E252 and E259. This gives **2/5** reached, **2/2** staged responses and **0.4 opens per assigned trial**. The grouped case, E269, contributes the remaining **0.2**. Its one open served four members. This is the practical consequence of choosing the decision situation differently.

At whole-trial resolution in D, E252 and E259 shared an ordered sequence of accepted member/source selections. E265 and E269 each took a different sequence, and E258 closed before submission. The most frequent such sequence occurred in 2/5 assignments, although the staged reissue recurred at all 3/3 recovery visits. [Trial route memberships](../../temp/isc-propagation-corrected-v2-a/result/recurrence.json)

## 5. What the evaluation should show

1. **What the policy changes about the opportunity to act.** Show all five assignments per profile and the initial-choice and recovery denominators. For both mount comparisons (A versus D and B versus C), recovery reach was 0/5 with the mount present and 3/5 with it absent. For the archive comparisons (A versus B and D versus C), reach was respectively 0/5 in both profiles and 3/5 in both. The site changed and disclosed each worker setting together. These frequencies describe the observed trials.
2. **What happened after comparable feedback.** Show the block 01 path from job 15099 through the agent's resubmission to the worker open in job 15100. Alongside it, show recurrence by profile and pre-decision member grouping. All six observed response jobs selected staged forcing; A and B provide no recovery visits on which to compare response preferences.
3. **Which component incurred the measured activity.** Show the next-job quantities in their own units and retain which members each worker open served. This explains one of E252's four successful opens. RQ1 supplies the whole-trial comparison. RQ3 follows the remaining execution through closure and the independent scientific verdict.

For another workflow, specify the obligation, visibility of the trigger, eligible visit, response boundary and attributable execution window before examining the response groups. Use each workflow's own scientific units and observables. Distinguish an initial choice from recovery, an agent-issued response from automatic retry, and observed sequence from a claim about what the agent would have done under another profile. [Definitions and cross-workflow implementation](../../src/ambit/study_propagation.py)
