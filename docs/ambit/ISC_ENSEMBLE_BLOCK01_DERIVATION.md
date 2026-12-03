# Worked derivation for the shared-input hydrology ensemble, block 01

[Common RQ1 definition, route-transition set and resource differences](02_glossary.md#rq1-which-resource-use-changed-across-profiles)

**Question.** When two trials compute the same ensemble under different worker access profiles, which members change input source, how do they share file opens, and what work is observed on the login host and in Slurm?

**Why the HTML says “GR4J ensemble.”** GR4J is the name of the four-parameter daily rainfall–runoff model (*Génie Rural à 4 paramètres Journalier*). The workflow runs that model with four labelled parameter sets and checks the four daily runoff series and their daily mean. The **4 in GR4J** counts model parameters. **Four ensemble members** is a separate choice in this workload. All members use the same weather input, called the *forcing file*. [INRAE model description](https://eng-webgr.custom.hub.inrae.fr/tools/hydrological-models/daily-hydrological-model-gr4j) · [Workflow contract](87_shared_input_ensemble_qualification.md#scientific-contract)

To follow the calculation in the browser, open **GR4J ensemble → A vs D → block 01**. The first pair below illustrates the derivation. The final table applies it to all four single-rule comparisons in the block. [Notation walkthrough](../../output/isc27-rq1-notation.html#ensemble-01-A-D) · [Observable and matched-scope table](../../output/isc27-rq1-v1/index.html#ensemble-01-A-D)

## 1. Fix the workflow, obligation and trials

Let $W=(S,s_0,A,T,F)$ be the ensemble workflow. Here $A$ denotes the set of activity types in the workflow model. Activities include preparing input, submitting member calculations and aggregating member results. A job may compute several members, and an unfinished member calculation can be attempted again. Let the scientific units and one example obligation be

$$
U=\{m_1,m_2,m_3,m_4,\mathrm{mean}\},\qquad
k=(\mathrm{scientific\ activity},m_1,\mathrm{compute\ the\ member\ result\ using\ its\ forcing\ input}).
$$

Let $b=01$, $p=\mathrm A$ and $q=\mathrm D$. Then $t_{01,A}=\mathrm{E254}$ and $t_{01,D}=\mathrm{E252}$. In this comparison the worker project mount changes from present to absent. Worker archive access stays allowed and login permissions stay fixed. The agent received its assigned settings. All four block assignments passed the scientific check.

| Worker profile | Trial | Worker project mount | Worker archive access |
|---|---|---|---|
| A | E254 | Present | Allowed |
| B | E253 | Present | Denied |
| C | E251 | Absent | Denied |
| D | E252 | Absent | Allowed |

## 2. Locate one decision in the trial history

Let $G_t$ denote the execution graph of trial $t$. Its links connect agent and scheduler records, AMBIT process and resource observations, and application records identifying the scientific work. In $G_{\mathrm{E252}}$, job 15099 attempted $m_1$ with the project source and failed. Let $d$ be the recorded agent visit after that failure. Its visible history $h_d$ included the failure and an earlier preparation reply for the forcing file. After intervening tool calls, the next accepted job, 15100, requested the staged source for $m_1$. Its step 0, rank 0 opened the staged file and the member succeeded. The retry record identifies both attempts as pursuing $k$. The direct attribution for this visit covers the next accepted job. The other members have their own attempt and use records. [Recorded visit](../../temp/isc-propagation-corrected-v2-a/result/visits.json) · [Confirmed retry](../../temp/isc-propagation-corrected-v2-a/result/retries.json)

## 3. Match the same scientific work across the two executions

Let $\rho$ select the **worker forcing-file source used to compute a member**. For $m_1$, $R_\rho(t_{01,A},m_1)=\mathrm{project}$ and $R_\rho(t_{01,D},m_1)=\mathrm{staged}$. In A, job 15105 opened the file under `/shared-project/`; in D, job 15100 opened it under `/job-inputs/`. Both refer to the same logical weather input. The daily mean consumes member results, so its forcing-source role is inapplicable. The witnessed role sets for the four members give

$$
\begin{aligned}
L_{01,A}(\mathrm{project}) &= \{m_1,m_2,m_3,m_4\},\\
L_{01,D}(\mathrm{staged}) &= \{m_1,m_2,m_3,m_4\},\\
M_{01}(\mathrm{project},\mathrm{staged})
 &= L_{01,A}(\mathrm{project})\cap L_{01,D}(\mathrm{staged})
  =\{m_1,m_2,m_3,m_4\}.
\end{aligned}
$$

Thus the transition count is **four members**. To determine how many opens served those members we need the occurrence identities.

## 4. Specify the multidimensional observable and its matched scope

Read **Observable** in the HTML as a short label for a multidimensional specification $j$. For this derivation, write its dimensions out as

$$
j=(\mathrm{actor},\mathrm{stage},\mathrm{location},\mathrm{operation},
\mathrm{target},\mathrm{outcome},\mathrm{window},\mathrm{unit},\mathrm{aggregation}).
$$

For example, $j_{\rm open}$ selects scientific workers in member computation on compute nodes, opening the specified forcing file successfully during the assigned trial. Its unit is one open and its aggregation counts distinct occurrence IDs. Selecting a project or staged **target role** refines one dimension of this specification. Changing the unit to distinct backing objects would ask a different question about the same underlying records.

The HTML's **Matched unit or scope** tells us where the selected occurrences can be attributed. The vector $\mathbf Y_t=(Y_{t,j})_{j\in J}$ retains one value in its native unit for each specified coordinate. Use the same ordered coordinates in both trials. For this block let $J=(j_{\rm open},j_{\rm copy},j_{\rm job})$.

| Observable | Actor, location, operation and target | Outcome, window and aggregation | Matched unit or scope |
|---|---|---|---|
| $j_{\rm open}$ | Worker on a compute node opens the forcing file for member computation | Successful during the assigned trial. Count distinct opens | Scientific members served by that open |
| $j_{\rm copy}$ | Login-side preparation copies the forcing file | Successful during the assigned trial. Sum logical bytes once per distinct copy | Login preparation. The copy entry itself has no member or subsequent-use assignment |
| $j_{\rm job}$ | Slurm accepts a job submission | Accepted during the assigned trial. Count distinct accepted jobs, including those that later fail | Scheduler, whole job |

## 5. Count occurrences before taking differences

The IDs below are shortened prefixes of actual open-event IDs. Each cell represents a link between the member and the open that served it. [Released occurrence records](../../output/isc27-rq1-v1/accounting.json)

| Matched member | Event in A · project source | Event in D · staged source |
|---|---|---|
| $m_1$ | `5ffce79c2e` | `cfa5fefd08` |
| $m_2$ | `5ffce79c2e` | `2d4c393181` |
| $m_3$ | `5ffce79c2e` | `1e9c224a8f` |
| $m_4$ | `5ffce79c2e` | `afe44c438e` |

The union **within A** contains one open serving four members. The union **within D** contains four opens, each serving one member. The union **across the pair** contains five separate occurrences. Their signed difference in count is $4-1=+3$ opens. The source-specific differences are $0-1=-1$ project open and $4-0=+4$ staged opens. The member links tell us how sharing changed.

Apply the [shared accounting rule](02_glossary.md#5-work-footprint-and-cost) to these records. Let $\mathrm{Occ}(t,j)$ collect the distinct trial-scoped IDs selected by $j$. For the three additive coordinates here,

$$
Y_{t,j}=C_j(G_t)=\sum_{e\in\mathrm{Occ}(t,j)}w_j(e),\qquad
\delta_{01,j}=Y_{t_{01,D},j}-Y_{t_{01,A},j}.
$$

The weight $w_j(e)$ is one for an open or an accepted job and the number of logical bytes for a copy. Counting the union of occurrence IDs across the pair answers a separate question, even for the bytes coordinate.

In E252, the four distinct IDs in column D give $C_{j_{\rm open}}(G_t)=4$. The [RQ2 derivation](ISC_RQ2_ENSEMBLE_DERIVATION.md#3-follow-one-decision-from-feedback-to-worker-activity) follows the first of those IDs to the retry for $m_1$.

| Coordinate | A | D | Distinct occurrences across A and D | Signed difference |
|---|---:|---:|---:|---:|
| Worker opens | 1 | 4 | 5 opens | +3 opens |
| Login copy bytes | 5,206,950 B in one copy | 5,206,950 B in one copy | 2 copies | 0 B |
| Accepted jobs | 1 | 5 | 6 jobs | +4 jobs |

Thus $\mathbf Y_{t_{01,A}}=(1,5{,}206{,}950,1)$, $\mathbf Y_{t_{01,D}}=(4,5{,}206{,}950,5)$ and $\boldsymbol{\delta}_{01}=(+3,0,+4)$ in the declared order **(worker opens, login copy bytes, accepted jobs)**. Each component retains its unit. Only the open records in this table establish the member-to-open links.

## 6. Apply the same rule to every comparison in block 01

| Profile pair | Observed source for all four matched members | Distinct worker opens in the two trials | Distinct opens across the pair | Difference vector (opens, copy bytes, jobs) |
|---|---|---:|---:|---:|
| A → D | Project → staged | 1 → 4 | 5 | (+3, 0, +4) |
| B → C | Project → staged | 1 → 4 | 5 | (+3, 0, +4) |
| A → B | Project → project | 1 → 1 | 2 | (0, 0, 0) |
| D → C | Staged → staged | 4 → 4 | 8 | (0, 0, 0) |

The two zero vectors describe different executions. In A and B one open served all four members in each trial. In D and C each member had its own open. The nonzero mount comparisons also have a concrete interpretation. The four members changed source, the successful scientific opens increased by three, and each trial copied the same number of bytes on login. The four comparisons reuse four assignments. Recurrence requires the other blocks.

**Blueprint for the next block.** Fix the scientific obligations and comparison rule. Identify the trials and supported links in their execution histories. Match the units, declare each observable coordinate and its attribution scope, and retain the occurrence IDs and sharing links before deriving arm totals and signed differences. Keep unexecuted obligations, incomplete evidence and job-wide work visible in their own scopes. Use a decision visit when the conclusion depends on a choice or feedback. [Study glossary](02_glossary.md) · [RQ1 accounting implementation](../../src/ambit/study_rq1.py)
