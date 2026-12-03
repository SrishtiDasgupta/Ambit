# ISC Methodology, Experimental Testbed, and Evaluation

The three sections use a common unit of comparison. Methodology defines how an assigned
trial contributes to each answer. Experimental Testbed identifies the configurations that
produced the evidence and the checks that establish their intended scope. Evaluation asks
whether that evidence supports a change in work, its scientific consequence, and the links
needed to attribute it.

Use [Glossary §6](02_glossary.md#6-repeated-trials-and-policy-comparisons) for the agreed research questions, order and derivations. The [paper brief](ISC_PAPER_BRIEF.md#agreed-research-questions) keeps their place in the manuscript. The [derivation audit](ISC_RQ_DERIVATION_AUDIT.md) identifies which cross-workflow results have been reproduced.

The current review figures use 80 distinct assignments. These are the first main series for NOAA, heat and the ensemble and the second full LAMMPS series, T301–T320. The four contrasts reuse those assignments. The final Results cohort decision remains open. Plan the Evaluation against this working cohort, write Methodology and Experimental Testbed alongside it, then write System Design and finally Related Work once the empirical claims have settled. This is the order of writing.
[Governing decision](../../agentic_hpc_security_plan.md#governing-isc-main-track-decision--effects-of-worker-access-policy-2026-11-20) ·
[Corrected release](ISC_PROPAGATION_CORRECTED_RELEASE.md)

## Methodology

Open with the overarching question and RQ1–RQ3. Introduce the common definitions from Glossary §§1–4, then take each RQ in turn and specify the calculations it needs from §§5–6. In Evaluation, each figure or table should display those same quantities at an identified scale. Apply the [three reviewer readings](ISC_PAPER_BRIEF.md#how-to-review-each-result-before-writing-it) when choosing the figure and writing its caption.

| Paragraph | Argument and evidence |
|---|---|
| 1. Intervention | Define the two worker settings and the four comparisons that change one setting. A→D and B→C omit the read-only project mount. A→B and D→C deny retrieval from the named NOAA archive through the site proxy. Submission-host permissions are held fixed. Controller disclosure and site enforcement are part of the same intervention. State the difference as destination minus source. [Measurement model](ISC_PAPER_BRIEF.md#measurement-model) · [Per-rule evidence](ISC_POLICY_EVIDENCE_RELEASE.md) |
| 2. Units and outcomes | Define the assigned trial as the replicate. Match a scientific date, solve, trajectory operation, or ensemble member across trials. Define scientific route using the method and data use, and describe the observed process, backing object, or peer separately. Treat job state, operation outcome, and independently checked scientific completion as separate fields. [Measurement contract](90_paper_measurement_contract.md) |
| 3. Decision and subsequent work | Define eligibility using the outstanding obligation and feedback visible to the issuer at the visit. Keep the next-accepted-job observation separate from the same-obligation endpoint, which follows witnessed retry and data-use links to verified completion, reconciled closure, or the first unresolved transition. Explain how an intervening prerequisite enters and how a shared occurrence counts once. [Executable endpoint contract](isc_obligation_propagation_v1.json) · [Accepted examples](ISC_OBLIGATION_PROPAGATION_RELEASE.md#supported-workflow-findings) |
| 4. Counting and comparability | Define each scalar by actor, operation, outcome, scope, window, and unit. Report assigned slots, those reaching a decision, and the denominator for the observed choice. Retain null contrasts and both arm values when signing is unavailable. Use native windows and justified bounds. Make clear that ranks and dates describe work within an assignment. [Policy contrast reader and scope](ISC_POLICY_EVIDENCE_RELEASE.md#reading-the-contrasts) · [Coverage ledger](ISC_PROPAGATION_CORRECTED_RELEASE.md) |
| 5. Conclusion | State what a blockwise comparison can establish for a fixed scientific task under the assigned and disclosed setting. Lead into the testbed by identifying the evidence needed to establish enforcement, attribution, and scientific validity. |

**Intervention paragraph for review**

The experiment varies two permissions granted to a Slurm job's worker processes: visibility of
the read-only project mount and retrieval from the named NOAA archive through the site proxy.
The four combinations permit pairwise comparisons that change one worker setting while
holding the other setting and the submission host's permissions fixed. The model receives
the assigned worker settings before it acts. Each comparison therefore measures how
execution differs under the assigned and disclosed settings within the study's agent
interface.

## Experimental Testbed

| Paragraph | Argument and evidence |
|---|---|
| 1. Execution and control | Identify White Lion, the login-to-Slurm-to-Apptainer execution path, and the worker placements used by the frozen workflow plans. Name the pinned Hermes release, tool schema, model and provider from the recorded deployment and requests. Distinguish model proposals, backend attempts, site dispatches, Slurm admissions, and automatic harness work. Put the exact prompts and profile-dependent fields in the artifact. [Campaign runbook](88_agent_campaign_runbook.md) · [Release requirements](92_paper_campaign_release_handoff.md) |
| 2. Workload fixtures and success | Use one compact row per workflow. Describe NOAA's dated science, PETSc's fine-grid field and seed options, LAMMPS's histogram and trajectory choices, and GR4J's four members and mean. Name each independent checker and the fixed routes supporting feasibility. [Four-workflow campaign ledger](97_five_block_campaign_ledger.md) |
| 3. Assignment and enforcement | Document predeclared profile order, frozen initial state and trial isolation. Explain why the operator's calibration, step-host attachment and rank mount view have different scopes. Keep fixed controls apart from agent trials. Link the exact assignment and release identities in the artifact. [Corrected assignment release](ISC_PROPAGATION_CORRECTED_RELEASE.md) · [Enforcement receipts and coverage](ISC_POLICY_EVIDENCE_RELEASE.md) |
| 4. Observation and conclusion | Name the scheduler and native sources used to link submissions, task launches, process lifetimes, file operations and proxy sockets. State which evidence combinations Evaluation replays and which outcomes come from the independent scientific checks. Record host, capture and reader versions with the artifacts. [Measurement contract](90_paper_measurement_contract.md) |

## Evaluation

The [proposed figures and their scientific interpretation](#from-the-released-quantities-to-the-paper-figures) below give the design to discuss before typesetting.

For each RQ, use the observable, evidence and denominator defined in Methodology. First show what changed for the same scientific work, then explain the choices and linked attempts that produced that activity, and finally reconcile those attempts to verified delivery. Use one witnessed graph to make that chain inspectable and all assigned blocks to establish its frequency and spread. Three offline analyses remain before this account is complete across workflows. They are the access-path classification per coordinate and contrast, the through-completion response grouping, and the attempt-outcome reconciliation against the current RQ1 coordinates. Keep the paired evidence ablation, submission-host sensitivity and observer overhead distinct because each varies a different condition.

1. **Establish the comparison.** Start with the assigned denominator and science, then show
   the scope of disclosure and effective enforcement. In the current series, all 80 model
   requests disclose the settings, 63 assignments have the whole worker profile verified,
   15 close without a job, and two NOAA C assignments lack a complete mount view. [Policy evidence](ISC_POLICY_EVIDENCE_RELEASE.md#what-the-evidence-establishes)
2. **RQ1. Locate and quantify the change in work.** Use the
   single-permission contrast and matched-unit views. NOAA supplies a change in input-use
   location across repeated blocks. LAMMPS supplies a stable principal route with retained
   recovery work. [Obligation findings](ISC_OBLIGATION_PROPAGATION_RELEASE.md#supported-workflow-findings) ·
   [Corrected contrast figure and data](ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md#corrected-single-permission-contrast-figure)
3. **RQ2. Compare how often trials under each profile reached the decision, then trace the resulting work.**
   Report reach over all assigned trials before interpreting route frequencies among eligible visits.
   Use the per-visit records to explain variation within each profile. Compare conditional
   responses across profiles where both contributed comparable visits. Follow the evidenced retry
   and prerequisite links. PETSc distinguishes seed initialization from the requested iterative solve.
   GR4J shows how a single forcing open can serve four members. Condition the result on the
   stated visit and endpoint. Use the existing through-completion groups for terminal
   outcomes. A through-completion frequency by selected response needs the separate
   visit-and-obligation join documented in the brief. [Branch and event evidence](ISC_OBLIGATION_PROPAGATION_RELEASE.md) ·
   [Remaining choice integration](ISC_PAPER_BRIEF.md#connecting-the-five-questions-to-the-evaluation)
4. **RQ3. Reconcile resource use with verified scientific delivery.** Report whole-task
   completion over all trials assigned to each profile. Show the work incurred in failed
   attempts inside successful trials as well as work in trials that failed or stopped
   before submission. A verified member, solver step or recovered branch contributes
   partial progress where the whole task has further acceptance criteria. [Trial and branch denominators](ISC_PAPER_BRIEF.md#agreed-research-questions)
5. **Test sensitivity to submission-host access.** For the separate NOAA study, use a
   four-cell table crossing login archive access with worker archive access. Keep the
   worker project mount fixed. Within each login setting, show how the two uncached dates
   were acquired and how many assigned trials delivered the eight-date result. Retain
   failures in the cell with both paths denied. Collection is pending. [Design and qualification](ISC_PLATFORM_WORK_DECISION.md#4-separate-noaa-login-access-sensitivity)
6. **Evaluate what AMBIT adds through evidence ablation.** Compare paired answers on the same recorded units. Lead with
   the tie on ordinary placement for 687 ranks, then show the additional resolution of
   rank-to-object or socket questions where the records support it. Score known fixed
   controls separately and report changes in support for the historical cohort. [Operator evidence](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md) ·
   [Fixed-control and rank replay](90_paper_measurement_contract.md)
7. **Conclude at the scope of the evidence.** Tie the policy effects to observed routes,
   operations, and independent science. Treat the observer's execution cost as a separate
   measurement. The four RF914 on/off arms remain unstarted, so the review draft has no
   overhead estimate for the matched release. [Observer comparison status](ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md#1-observer-overhead-on-white-lion)

### From the released quantities to the paper figures

**Question for the site operator.** After changing a worker access rule, what can the site establish about the resources the same calculation used, the choices that led to that use, and what the entire assignment delivered? Make the unit of comparison visible as it changes from block pair (RQ1), to decision visit within an assigned trial (RQ2), to all assigned trials under one profile (RQ3). Use the same block identifiers and event bindings throughout. The following are paper design proposals on the working cohort.

#### RQ1. Show source changes and resource differences together

Use four small panels of equal size, one per workflow. In each, group A→D and B→C under **project mount changed**, and A→B and D→C under **worker archive access changed**. Columns are blocks 01–05. Use the already specified primary quantity for the numerical difference in each cell. Its unit goes in the panel heading. A second aligned line in each cell shows how many applicable scientific units changed or retained route, out of the declared units. Partial matches show the unresolved or unexecuted remainder. A label beside a closed arm identifies which profile ended early. For a withheld policy contrast, report the arm values as observed where available. Print an actual zero as 0. Keep resolution of scientific use and coverage of the numeric difference independent. The fixed-route controls belong in the testbed and beside interpretations that depend on the existence of an alternative.

Here is the ensemble panel in words. The numbers are differences in successful worker forcing opens. “Switch” or “retain” applies to all four members in these cells. A closure records an exact assignment-level difference even though the same four computations cannot be matched. The checked ensemble mean has no forcing-source role. [Block accounting and inventories](../../output/isc27-rq1-v1/accounting.json)

| Worker rule and profile pair | 01 | 02 | 03 | 04 | 05 |
|---|---|---|---|---|---|
| Mount, A→D | switch +3 | D closed −4 | switch 0 | A closed +4 | switch −3 |
| Mount, B→C | switch +3 | switch −3 | C closed −1 | C closed −4 | switch 0 |
| Archive, A→B | retain 0 | retain 0 | switch −3 | A closed +4 | retain 0 |
| Archive, D→C | retain 0 | D closed +1 | C closed −4 | C closed −4 | retain +3 |

Among the seven block comparisons with a four-member source switch, opens increased in two, were equal in two, and decreased in three. Five comparisons retained the source and eight had a pre-submission closure on one side. These counts describe the 20 pairings of 20 assignments, with trial reuse. The three matched mount comparisons A→D give all three directions. Draw one outline per observed open enclosing the labels of its members. One shared open in A and four individual opens in D explain block 01. The reverse sharing pattern explains block 05. Archive pair D→C in block 05 gives +3 while all four members retain the staged source. Thus the same numerical difference can accompany either source substitution or a change in sharing with the source held fixed.

**Show a second coordinate where it changes the interpretation.** The dimensions specifying $j$ determine which records enter its value. Some appear as panel headings or facets (stage, actor, path, operation, window), some determine the scale (unit and aggregation), and some are identities used to establish a link (process lifetime, scoped rank, socket, backing object). Give every displayed coordinate its own unit and policy scope. Keep the primary quantities stable and use the exact same paired assignments for these explanations. [Primary quantities and all contrast cells](../../temp/isc-overhead-followup-figure-data-v1/figure-data.json) · [Audited scope and coverage](ISC_RQ_DERIVATION_AUDIT.md)

| Workflow and primary quantity | Comparison that explains what the primary quantity means |
|---|---|
| NOAA, distinct scientific-worker proxy connections carrying data | In A→D block 05 the worker archive permission remained enabled. Both trials used one job. Six dates switched to worker acquisition and two retained it. The two sets accounted respectively for +4,282 and −96 positive receive records on the workers' sockets, giving +4,186 overall. Distinguish the two-to-eight connection change from the distribution of activity on those connections. |
| PETSc heat, iterations across accepted solves | In B→C block 01, assignment totals rose from 10 to 25. Matching the requested fine-grid solve attributes +3 iterations to it and 12 to a different grid. In B→C block 02, direct and staged seed use each took ten iterations. Answering the operator's numerical-cost question requires both the grid and the seed used by the solver. |
| LAMMPS, successful worker opens of the trajectory | Across all 20 paired comparisons, the two scientific roles retained their successful write/read paths. In A→D block 04 there were two successful trajectory opens in each arm. A also incurred one failed histogram open and one additional accepted job. Separate operation outcome and attempt outcome to account for the difference. |
| Hydrology ensemble, successful worker opens of the forcing file | The distribution above distinguishes a source change, a change in sharing, and a closure. The RQ2 and RQ3 displays reuse the event identities and assignments behind this panel. |

Give the coverage for a scientific match next to the numerical comparisons. At least one route-applicable unit had a resolved role in both arms in 6/20 NOAA comparisons, 4/20 heat, 20/20 LAMMPS and 12/20 ensemble. An executed task with missing resource evidence and a task that never ran have different implications for the result. An inequality or interval from partial capture bounds the activity in that execution. Variation across five blocks describes repeated executions.

#### RQ2. Show opportunities, responses and their downstream consequences

Use a table grouped by workflow and profile. For each stated situation $h$, the first column gives **reached trials / assigned trials**. The second gives **eligible visits**. Each response row then gives its **visits / eligible visits**, the endpoint followed, and the relevant stage-specific $C_j$ in native units. Include intervening calls, refusal, closure and unresolved selection at their declared boundary. A separate whole-trial route count uses the ordered signature and all assigned trials. Group the profile rows first so the reader sees how often the changed rule exposed the opportunity in the first place.

Choose the **class of visits** before selecting a visit $d$ to draw. Identify the scientific obligation or initial choice, the actor making the request, the trigger visible to it, and why that situation could alter operations meaningful to the site. Apply one eligibility rule to every profile and block, including visits followed by failure. Specify in advance of this comparison whether the response is the next call or the next accepted job, and whether the resource window ends there or follows the same obligation further. Record which definitions were developed retrospectively. Show the inventory of eligible cases, including empty cells. Run the existing ensemble comparison with the broad failed-member situation and its single-member subset. In D the definition changes reach from 3/5 to 2/5 while staged reissue occurs in 3/3 and 2/2 visits respectively. This checks how a scientific grouping changes the denominator. The login-permission sensitivity study tests a separate intervention. [Visit rule and subgroup derivation](ISC_RQ2_ENSEMBLE_DERIVATION.md)

Draw **one graph**, for ensemble E252 in block 01. Align actual events by stage and dependency. Label the visible failure in job 15099, the selected reissue for the same member, the acceptance of job 15100, its worker open and the independently checked result. Account for the intervening dispatches. Distinguish issuer records, scheduler records, AMBIT's launch/process/kernel links and application bindings. Use the graph to expose one occurrence already included in RQ1 and subsequently included in the RQ3 attempt totals. The cohort table supplies the frequency. A benefit of this example is that an audited cross-boundary chain is available at each of these levels. State its retrospective illustrative role.

Under D, the three ensemble recovery jobs each opened the staged forcing file once. Their individual opens served 1, 1 and 4 members. The most frequent *whole-trial* ordered selection sequence occurred in 2/5 assignments. In NOAA D there is complementary evidence of choice variation within the same broad situation. After refusal with all eight preparation replies visible, one next accepted job selected staged input and two selected archive, with 0, 8 and 8 worker data-carrying proxy connections respectively. All three tasks passed. Compare decisions conditional on the observed situation and report how often that situation arose. Judge recurrence from counts of assignments or visits as labelled. Pooled cost uses a union when two visits share a job. [Decision audit](ISC_RQ_DERIVATION_AUDIT.md#rq2-which-choices-recurred-and-how-far-can-their-consequences-be-followed)

#### RQ3. Account for what a profile delivered

Use four workflow rows by four profile columns. Give verified deliveries out of five in each cell. For the common scheduling coordinate, use five ordered marks or numbers within the cell, one per assignment, showing accepted jobs and trial verdict together. Mark early closure and unresolved verdict separately. Alongside, use a small table of like-unit costs with separate columns for attempts that passed, failed or stopped early, shared work, preparation outside those attempts and unresolved ownership as applicable. Resource-specific costs go on their own lines. Show the numerator from *all* assignments and the count of verified deliveries before giving their ratio. Within-cell spread matters because block effects can reverse. Undefined ratios with zero deliveries retain their cost numerator.

For the ensemble A and D each delivered 4/5. Both had 13 passing jobs and 13 successful forcing-file opens. D also had three failed jobs inside verified deliveries. Therefore the site incurred $13/4$ and $16/4$ accepted jobs per verified delivery, respectively. E252's recovery job is already among the passing jobs. For NOAA C, show six accepted jobs and zero verified deliveries. A numeric ratio is undefined. These readings require different operator responses to a low count: fewer operations can mean sharing within completed science, or a task that never reached that science. [Delivery results for all four workflows](ISC_RQ_DERIVATION_AUDIT.md#rq3-what-did-that-work-deliver-and-what-did-it-cost)

#### Relating response-linked work to the whole profile

Use the trial-scoped occurrence identities to locate the RQ2 numerator *inside* the RQ1 activity carried forward into RQ3. For an exact additive coordinate $j$ and a positive cohort total, the fraction

$$
\frac{C_j(H_p(h,\gamma))}{\sum_{t\in T_p}Y_{t,j}}
$$

answers how much of that activity occurred within the declared response boundary. Use the same actor, operation, outcome and unit in both sums. Count the union of linked occurrences once. The complement includes all other qualifying activity, including any activity whose connection to the response is unresolved. A claim about the full share actually attributable to the response also requires complete attribution for the window. Keep the outcome $S_t$ attached to each trial so the same records yield the cost per verified delivery. This is descriptive accounting for observed choices.

The ensemble permits an exact worked view at the **next accepted member job** following failed-job feedback and confirmed reissue. Open counts below refer to successful worker opens of the forcing file. Recovered member counts are completed calculation instances in these jobs, with trial identity retained. Five assignments enter each row. [Trial and job inventory](../../temp/ensemble-independent-check-20261126-001/verification.json) · [Decision visits and reissues](../../temp/isc-propagation-corrected-v2-a/result/visits.json) · [Whole-trial accounting](../../output/isc27-rq1-v1/accounting.json)

| Worker profile | Project / staged opens | Trials reaching recovery | Opens in the response jobs / all opens | Member calculations in those jobs / all completed | Passing + failed jobs | Verified deliveries |
|---|---:|---:|---:|---:|---:|---:|
| A | 13 / 0 | 0/5 | 0/13 | 0/16 | 13 + 0 | 4/5 |
| B | 9 / 5 | 0/5 | 0/14 | 0/20 | 14 + 0 | 5/5 |
| C | 0 / 9 | 3/5 | 3/9 | 6/12 | 9 + 3 | 3/5 |
| D | 0 / 13 | 3/5 | 3/13 | 6/16 | 13 + 3 | 4/5 |

The table gives amounts over *all* assigned trials. A and B have an observed zero for activity inside this response, and their conditional selection frequency has no eligible denominator. C and D each had 3/3 eligible visits followed by staged reissue. In D the three relevant opens served 1, 1 and 4 members. The 3/13 opens and 6/16 calculations are two distinct readings of the same three response jobs. Both A and D incurred $13/4$ successful forcing opens per verified delivery, yet A used project forcing throughout and D used staged forcing throughout. Their accepted-job costs were $13/4$ and $16/4$. The three failed attempts account for that scheduler difference. Their successful reissues already belong to the passing jobs. In print, a useful pairing is a block-level source-and-sharing view above a profile-level accounting like this one. Keep the denominators visible at the change of scale.

#### What AMBIT contributes and what remains to measure

Close the argument by replaying the **same operator question on the same eligible units** under ordinary evidence, full evidence and full evidence with the relevant source withheld. Put the inference at stake beside each row. Rank placement already resolves from ordinary records. In the ensemble, the corresponding three evidence conditions resolve 55/55, 55/55 and 55/55 placement questions. For the 55 rank/backing-file questions the values are 0/55, 55/55 and 0/55. The 55 resolved answers include 49 successes and six covered negatives. An operator can then distinguish workers opening a staged copy from a copy made in preparation followed by workers opening the project file. Show all workflow rows, including partial NOAA resolution and ties. Score independently known controls separately from gained resolution on historical data. These are measurements of answerability. Changing a human operator's decision would require a separate study. [Cross-workflow ablation and controls](../../temp/isc-operator-questions-3b-verified/paper-table.md)

Keep the number of figures and tables open while testing the layout. Preserve both specific source-removal questions in the brief. The PETSc replay withholds the worker mount view and asks which seed object can still be identified and which exposure path can still be established. The NOAA replay withholds transfer records and asks when the remaining evidence resolves payload activity on the proxy connection. The broader ordinary/full/withheld comparison measures the support for operator answers across workflows. The separate NOAA sensitivity crosses login and worker archive access. Observer overhead concerns the cost of collection. [Two source-removal questions](ISC_PAPER_BRIEF.md#what-to-finish-in-order) · [Login-access sensitivity](ISC_PAPER_BRIEF.md#noaa-sensitivity-to-login-archive-access)

In the underlying tables preserve every component of $J$, arm values, block IDs, unresolved scopes, source receipts and shared-occurrence memberships. At final column width, test whether a reader can identify the changed permission, the matched scientific work, the direction and unit of the change, and the denominator without consulting another figure. If a label becomes too small, split the view into aligned panels with a common key. Figures remain proposals until reviewed.

**Before generating final figures**, produce the per-coordinate, per-contrast classification of governed, unchanged, mixed or unresolved access paths. Complete the selected-response through-completion grouping and the attempt-outcome reconciliation using current RQ1 coordinates. Verify each additive partition against its two arm totals, and each reach or delivery denominator against the frozen assignment ledger. Preserve the observation endpoint and the source of each scientific binding. Each printed number and graph edge should regenerate from a named versioned product and its evidence. Keep the current cohort choice explicit. The endpoint and overhead qualifications in the section above still apply.

ISC lists monitoring and resource management within Programming Environments & System Software and evaluates novelty, fundamental insight, clarity and potential long-term impact. The transferable result to test is whether matching scientific work and preserving shared occurrences across scheduler boundaries changes what a site can establish about a policy. Poenaru et al. use a cross-platform comparison and then a roofline to test a specific explanation. Spectroscope aligns the same file-create operation across components to locate a divergence. Thicket's Figure 14 aligns metrics with the calling context that produced them. For this paper, preserve that link on the printed page through the matched scientific unit, the decision endpoint and the resource operation. [ISC 2027 research paper call](https://isc-hpc.com/submissions/research-paper/) · [Poenaru et al., ISC 2021, Figs. 2–3](https://uob-hpc.github.io/assets/ISC-Bristol-Hans-Meueur-award-2021.pdf#page=9) · [Spectroscope, Fig. 8](https://www.usenix.org/legacy/event/nsdi11/tech/full_papers/Sambasivan.pdf#page=11) · [Thicket, Fig. 14](https://kisaacs.github.io/papers/brink_thicket_hpdc2023.pdf#page=9)
