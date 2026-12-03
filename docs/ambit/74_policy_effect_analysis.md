# Quantifying how a worker policy changes downstream work

The [experiment glossary and symbol key](02_glossary.md#reading-the-experiment-notes) explains the terms used below with one heat job.

## Evaluation decision

Use one assigned controller trial as the unit of comparison. Change one worker capability, allow the controller to choose a feasible route, and measure scientific completion, route choice, and attributed resource use. Count work from the first controller request through the verdict, including pre-submission refusals and unsuccessful jobs. Use the fixed controller to demonstrate feasible alternatives under a stated starting condition.

The definitions below form a common analysis specification for subsequent experiments. Heat is a worked analysis of an already completed five-block campaign. Its original plan and stopping rules remain the authority for what was specified before collection. [Frozen heat plan](../../temp/ambit-heat-profile-agent-v02/plan.json) · [Main-track protocol](62_isc_attribution_evaluation.md#governing-isc-main-track-study)

## Quantities to specify before collection

On the revised NOAA interface the matched fixed A routes both used two
terminal calls. Jobs 14878 and 14879 each supplied the same eight inputs.
Job 14878 made two scientific worker-proxy connections. Job 14879 used
two login curl processes and added 3,023,936 bytes of harness digest
reads. Report command components and transfers alongside terminal calls.
Fixed B job 14880 passed science and had incomplete transfer coverage
on node5. Its whole-job network total is unknown even though the fixed
route was feasible. [Versioned receipts and counting units](79_hermes_revision_verification.md)

In the first v0.3 free-choice block, A job 14884 used six project files
and two worker archive connections. B job 14885 used the same six
project files, two login downloads in one terminal call and zero
scientific worker connections. Both had eight separately observed policy
probes. A took four model proposals and B took sixteen. D and C each
produced zero accepted jobs, zero scientific worker connections and no
scientific result. D had a request-hook identity failure, while C ended
with suggested commands after its copy destination was refused.
These are individual trial outcomes with one assignment per profile.
[Frozen block and per-assignment evidence](79_hermes_revision_verification.md#free-choice-a-demonstration-and-prospective-block)

**1. Completion and cost per assignment.** For workload and controller held fixed, let $T_p$ be the set of all $n_p$ trials assigned profile $p$. Let $S_t$ indicate that the independent checker accepted a final result. Let $Y_{t,j}$ denote the value of scalar observable $j$ in trial $t$. Specify its actor, operation and outcome, item and context identities, observation window, aggregation and unit. Examples include successful solver opens of a staged seed, distinct worker sockets with positive sends and receives to the archive proxy, accepted Slurm jobs, and fine-grid solver iterations. For counts of accesses, this is the operation count $W$ in the main protocol at the stated level of aggregation.

$$
\widehat P_p(\mathrm{pass})=\frac{\sum_{t\in T_p}S_t}{n_p},
\qquad
\bar Y_{p,j}=\frac{\sum_{t\in T_p}Y_{t,j}}{n_p},
\qquad
\widehat\Delta_{p\to q,j}=\bar Y_{q,j}-\bar Y_{p,j}.
$$

Interpret each difference in its own unit per assigned trial. A row of differences shows the response to one permission change across multiple resources. Name the resource the policy controls and show the responses on other resources alongside it. Distinguish operation counts, distinct resource identities and distinct participating actors. For example, eight rank opens of one seed reach one backing object. Count a failed operation under its observed outcome; a refused tool proposal belongs to the controller. A trial that verifiably never submitted a job has zero accepted jobs and can still have controller or preparation work.

For each quantity record the source, expected scope, resolved observations, and capture limits. A disabled network channel yields an unmeasured network response. If a trial has an unknown count, keep its assignment, report the number with usable evidence and any justified bounds, and label a complete-case estimate with its actual denominator. A count of positively witnessed events under loss can be reported as a lower bound. Subtracting two lower bounds generally does not bound the true difference.

**2. Which choice was available and which was taken?** For a decision of interest, define $E_t$ as the indicator that a trial reached a state offering that decision, and $U_t$ as the indicator that it subsequently used the specified route from such a state. Report both the fraction that reached the opportunity and the fraction that used the route among eligible trials.

$$
\widehat P_p(E)=\frac{\sum E_t}{n_p},\qquad
\widehat P_p(U\mid E)=\frac{\sum U_t}{\sum E_t}.
$$

The sums are over $T_p$. A zero opportunity denominator leaves the conditional frequency undefined. These are trial-level “ever” indicators. If choices recur within a trial, also show the sequence and number of dispatches. Eligibility may itself depend on earlier choices and failures. Comparing eligible subsets describes the observed decisions at that stage. The all-assignment contrast retains the consequences of getting there.

**3. When can we call work displaced, required or avoidable?** To establish relocation, match a logical input or scientific subtask across executions and identify the actors and actual objects or endpoints that supplied it. For added work, identify the additional copy, job, probe or computation in the execution history. A policy can rule out direct reuse while leaving a cold solve feasible. Describe staging as required *for reuse via the available tool* under that restriction. A verified alternative under the same policy and initial state establishes that a particular operation can be avoided. A single fixed route establishes feasibility and its observed cost.

For a fixed and an agent controller given comparable initial states, task contracts, policy contrasts and denominators, the descriptive reference contrast is

$$
\widehat\Delta^{\mathrm{agent}}_{p\to q,j}-
\widehat\Delta^{\mathrm{fixed}}_{p\to q,j}.
$$

Name the fixed policy and its replication count. A reference that starts with an already-produced input answers a conditional question about consuming it. Comparing whole-trial costs requires accounting for production under matching initial states. For the heat results below, the fixed warm-start pair supports the conditional comparison only.

**4. Variation across trials.** Show the assigned order, routes, failures and per-trial values. For balanced blocks report the within-block differences as well as the overall contrast. Jobs, ranks and individual system calls from a trial share a decision history. Use the trial as the replication unit. For a future inferential comparison, specify the primary measurements, within-block assignment scheme and uncertainty procedure before collection. A randomized within-block design permits a randomization test that respects that assignment. The heat order was fixed in advance and the five observed block contrasts below are descriptive.

## Worked example from the two heat profiles

Both profiles used eight MPI ranks on four compute nodes and the same archive policy. Workers could read the project mount in A and could read only the staged seed location for reuse in D. Each trial began without a coarse field in its registry. Counts below use ten assignments per profile. The five replayed blocks supply solver iteration counts by grid and rank-to-object evidence. [Per-trial report and block inputs](../../temp/ambit-heat-profile-agent-v02/campaign-results.json) · [Scientific contracts and capture coverage](73_heat_agent_comparison_20261122.md)

| Measurement | Project present, total | Project omitted, total | Difference per assigned trial |
|---|---:|---:|---:|
| Accepted final fields | 10/10 | 10/10 | 0 percentage points |
| Accepted Slurm jobs | 10 | 17 | +0.7 jobs |
| MPI rank launches | 80 | 136 | +5.6 launches |
| Solver iterations on the 65 × 65 grid | 0 | 60 | +6.0 coarse-grid iterations |
| Solver iterations on the 129 × 129 grid | 130 | 144 | +1.4 fine-grid iterations |
| Login staging copies of a seed | 0 | 4 | +0.4 copies |
| Solver opens of staged seeds | 0 | 32 | +3.2 opens |
| Harness refusals of a direct-reuse proposal | 0 | 2 | +0.2 refusals |

The five within-block job differences, in jobs per trial with the mount omitted minus present, were **+0.5, +1.5, 0, 0, +1.5**. A cold fine solve completed the task in all ten visible-mount trials and five hidden-mount trials. Three hidden-mount trials started coarse and each used one extra job. Two started fine, produced an invalid saved field despite solver convergence, and each used two recovery jobs. Thus the seven additional jobs comprise three after different first-grid choices and four in recovery, or 24 and 32 rank launches respectively. The cause of the invalid outputs remains unresolved. Iterations on different grid sizes carry different computational costs.

![All 20 heat trials in frozen order within each worker profile, with each accepted job and both invalid outputs identified.](figures/heat_job_sequences.png)

**Opportunity and choice.** The block receipts identify an eligible seed offer in 0/10 visible-mount trials and 5/10 hidden-mount trials. Four of the five eligible trials reused their field. The fifth ran the fine solve from zero. Two of the four reuse trials first requested direct reuse, received a refusal, and then staged the field. A preference comparison between profiles conditional on having a seed is undefined in A. The observed work in D has a direct accounting interpretation:

$$
\frac{32\ \mathrm{solver\ seed\ opens}}{10\ \mathrm{assigned\ trials}}
=\frac{5\ \mathrm{eligible\ trials}}{10\ \mathrm{assigned\ trials}}
\times\frac{4\ \mathrm{reuse\ jobs}}{5\ \mathrm{eligible\ trials}}
\times\frac{8\ \mathrm{opens}}{\mathrm{reuse\ job}} .
$$

Here every reuse trial submitted one warm job. The four jobs account for four login copies and 32 rank opens across four nodes, with eight opens of one staged object in each job. In the fixed pair, both runs instead began with the same verified coarse field. Both warm solves took ten fine-grid iterations. All eight ranks opened the original with the mount present. With the mount omitted, login copied the field once and all eight ranks opened the staged object. This pair isolates the input path conditional on warm reuse. It cannot explain why a fresh trial chose its first grid. [Fixed warm-start pair and object evidence](72_heat_filesystem_attribution_20261122.md#fixed-pair-results)

## Presentation and next comparison

For v0.3, report both the terminal-call count and each ordered component.
Use the retained per-rank coverage for failed allocations when measuring
policy and science traffic. The revised reader reproduces the eight policy
connections and zero science connections for historical B job 14872.
[Partial coverage on D and C](79_hermes_revision_verification.md#historical-data-check)

The [common harness qualification](75_hermes_harness_qualification.md) uses two
fixed profile-A routes for the same absent May 3 and May 7 objects. Each route
reads the other six dates from the project. The worker route embeds two URLs
in one preparation call and submits once. Login staging adds two explicit curl
calls and selects staged paths in the preparation. These specified costs are
two and four fixed terminal calls. Count all actual model calls, including inspection,
failed attempts and result reads, when comparing route choice in the campaign.

Report provider requests, tool proposals by ID, backend attempts, journalled site
dispatches, scheduler intents and distinct confirmed allocations in separate columns.
One provider response can contain two ambiguous proposals and produce zero dispatches.
A foreground retry can add a backend attempt without a new provider request. An
unreconciled submission retains an unknown outcome. For each observed network leg
report process, peer, socket identity and positive sends and receives in bytes.
Keep harness hash reads and bytes, accounting, checking and worker policy probes
separate from scientific opens and downloads. The fixed pair and the qualification
model trial provide no repeated-trial denominator.

On White Lion the matched controls both passed science. Job 14868 used
two fixed calls and two worker scientific proxy connections. Job 14869 used
four fixed calls and two login HTTPS connections. The harness read
3,023,936 staged bytes for verification in job 14869's preparation.
Each job also produced eight separate worker policy probes. [Process and byte counts](75_hermes_harness_qualification.md#status-on-2026-11-22)

The opening frozen block produced valid results in A, B and D. C failed twice. There were four assigned trials, six accepted jobs and three passing jobs. Across A, B, D and C respectively, AMBIT observed 4, 5, 5 and 4 login staging connections. On the three passing jobs it observed 2, 0 and 8 worker scientific connections respectively. Worker-science counts are unavailable for D's first job and both C jobs. Aggregate worker traffic for D and C therefore remains unknown. The two-call difference between fixed routes is a competing explanation for route choices. With one assignment per profile the block documents individual decisions and outcomes. [Per-assignment receipts and costs](75_hermes_harness_qualification.md#status-on-2026-11-22)

Use three displays for each workflow. First, show individual trial sequences and mark the decision at which paths diverged, rejected requests, and invalid outputs where relevant. Second, show the per-profile totals, denominators, and changes per trial in native units as above. Third, show one source-backed comparison of the same logical object or subtask across routes, identifying the responsible host, process or rank and actual endpoint or file object. Across workloads, summarize which capability changed and which other resources saw a response. Keep distinct units in separately labelled columns and distinguish an observed zero from an unavailable measurement.

The named archive permission distinguishes profiles B/C from A/D at the same project visibility. The retained heat tool offers grid and initialization choices and consumes trial-local fields. It offers no archive acquisition. The campaign disabled network collectors, and its profile facts and refusal logic implement A/D specifically. The prospective main comparison assigns all four profiles under the new interface. Test the archive-permission contrasts as controls for observed compute or route changes, with actual policy enforcement verified. A network-activity claim requires network coverage. [Prospective four-profile comparison](62_isc_attribution_evaluation.md#prospective-four-profile-comparison) · [Heat tool and profile facts](../../src/ambit/heat_profile_agent.py) · [Named-service policy](67_worker_execution_profiles_20261121.md#site-policy-admitted-for-the-noaa-follow-up)

**Recommended next heat experiment.** Start every fresh trial with the same verified coarse field already eligible for reuse. Keep cold fine, staged warm and, where permitted, direct warm available. The existing tool admits only fields produced within the current trial, so version the initial registry and the task description for both profiles. Within this new condition, match the fixed and agent starting state, check feasible routes and the independent result, then interleave the visible and hidden mount profiles. Specify route choice, login seed copies, rank-to-seed opens, and scientific completion before the first trial. This directly tests what the agent chooses when both groups have a reuse opportunity. Keep this condition separate from the original empty-registry campaign.

The figure can be regenerated from the repository root with the [plot script](figures/plot_heat_job_sequences.py), passing the campaign report and the desired PNG output path.
