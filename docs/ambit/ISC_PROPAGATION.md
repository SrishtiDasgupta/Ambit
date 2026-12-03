# How a worker permission change travels through a workflow

The [ISC glossary](02_glossary.md) is the single reference for the terms and symbols used here, from workflow states through decision visits to costs and profile comparisons.

## What question are we asking?

**An access profile changes which choices can succeed. An attempted choice produces feedback, and what the agent does next can create work several stages away, on an entirely different resource.** We want to establish when this happens, which work moves, disappears, repeats or spreads, and whether the same scientific result is delivered.

## From a permission to work elsewhere in the workflow

**1. The workflow gives us the common task and its stages.** Start with the same scientific obligation under both profiles, for example “produce a field that meets this tolerance.” Use the existing workflow graph $W=(S,s_0,A,T,F)$. Its vertices are states, including which inputs exist, which activities are in progress and which results are still outstanding. A labelled edge $s\xrightarrow{a}s'$ means that activity $a$ takes a step from one state to another. A *stage* groups activity instances by their function in the task. A stage may span jobs and hosts; several stages may overlap. This lets us follow the same calculation when its method or location changes. [Workflow and stage definitions](ISC_WORKFLOW_DEFINITIONS.html#workflow-heading)

**2. The profile constrains operations at the point where they execute.** Over a stated scope, write $P_{\mathrm{scope}}\subseteq\Pi\subseteq C\times O\times R$. Each grant names a process context $c$, an operation $o$ and a resource or resource selector $r$, including the access path when that matters. Reading a project file on a worker, writing it there, and reading it on login are three different grants. A rule can cover many files or processes. Compare the grants withdrawn and added, and record the grants left in place. An action can require several operations under different grants. It can be expressible through the agent's tools and still fail partway. Feasibility also depends on workflow state, such as whether the file exists. [Access profiles](ISC_WORKFLOW_DEFINITIONS.html#profile-heading)

**3. A decision point is an occasion when the agent chooses what to request.** Mark that visit to a workflow state with $d$. Let $h_d$ be the information actually available to the agent at that visit: instructions, disclosed permissions, and relevant calls and replies in its request history. Let $\operatorname{request}(d)$ be the request it issued, including its operands. Write $\operatorname{request}(d)\sim\pi(\cdot\mid h_d)$ to allow different choices on repeated runs. This notation expresses variability; a handful of trials supplies observed response counts, not the agent's complete decision probabilities. Label workflow steps with who initiated them. A model-issued change of source, a scheduler launch and a library's automatic retry are distinguishable even if they all follow the same tool call.

At a decision vertex, outgoing request alternatives can be drawn as branches. The interface determines what can be requested. For an outstanding obligation, a feasible branch from the actual state has at least one continuation that can deliver it under the profile. A successful fixed run witnesses such a continuation. A list of observed agent requests generally covers only part of the choice space. After a refusal, the inputs and outstanding calculation may be identical while the history available at the next decision has changed.

The platform processes $\operatorname{request}(d)$ in the actual state under the applicable profile $P_{\mathrm{scope}}$. Its effects can include a refusal before submission, partial progress, several concurrent activities or successful completion. Whatever feedback is delivered enters the history available at a later decision. A failed worker open might reach the agent only as “job failed.” Record the kernel outcome and the delivered message separately. In this study disclosure can change preparation before any attempt, and enforcement can change an attempted operation and the feedback that follows. The different choices we observe under one profile may also depend on differences in prior history or runtime conditions.

~~~text
workflow state + history visible at a decision
    ├─ request one method ──────┐
    └─ request another method ──┴─ whichever request was issued
                                      │
                       execution under the applicable permissions
                          ├─ operations, possibly concurrent, linked to the request
                          └─ reply available to a later decision, if delivered
~~~

**4. A route is the part of the realised execution that pursues the obligation.** One request can generate many workflow steps. AMBIT and the application records link the actual call, accepted job, step, rank, process, operation, resource and scientific result wherever there is evidence. These form a trial execution graph $G_t$. A route through it can fork, rejoin, or retry an earlier obligation. Specify the detail used to compare routes. Two trials can share the *scientific method* while using different backing objects, network peers or numbers of operations. Distinct workers operating concurrently remain unordered unless a dependency or synchronization establishes order. A later event belongs to an earlier decision only when a dispatch, execution or data-use link supports that association. [Execution graph and route semantics](ISC_POLICY_RESULTS_DESIGN.md#what-constitutes-a-route)

**5. Work is the activity performed in pursuing the obligation. Cost is how we measure a specified part of it.** For a decision instance $d$, write $H_t(d)$ for the part of $G_t$ attributable to that decision. Keep its operations, their outcomes, their executing contexts and the links between them. This preserves unused preparation, failed attempts and shared work. For instance, one request can start several processes that access different resources on different nodes. One operation may also serve several scientific units. When aggregating work, take the union of witnessed operation IDs, so a shared operation contributes once to its operation count. Keep uncertain links visible.

Write $C_j(H_t(d))$ for the cost of that work under one named accounting rule $j$. The rule specifies whose burden is being measured, which operation or resource, the window, unit and aggregation. For filesystem demand, count distinct open operations. For socket traffic, sum observed bytes in a specified direction on the sockets in scope. For elapsed time, use the stated start and end boundaries. Concurrent tasks can add to total CPU time while overlapping in elapsed time. Report the set of distinct nodes separately when asking how widely the work spread. Operation counts quantify demand in calls. Claims about storage traffic, contention or money need measurements in the corresponding units. A whole-trial coordinate $Y_{t,j}$ applies the rule to the whole trial's observed work.

**6. A shift is a comparison for the same obligation.** Align the obligation across trials and track its route, component work, location and outcome. An activity appearing on one route can be additional relative to the other; an omitted activity can disappear. The same operation can relocate across hosts, stages or directories. A different operation or method can substitute for it. Both routes can perform an operation, yet one repeats it, divides it among ranks, or shares one instance among several consumers. These descriptions can coexist. For example, reusing a saved field can add a preparation step while avoiding computation later. Equal final results or equal total opens can coexist with different routes and costs. Establishing *which* work moved requires matching the input or calculation and its operations. Across repeated trials, compare how often each route occurs and how its costs vary even when the route label stays the same.

For an obligation $k$ common to a pair of trials, let $H_t[k]$ contain its evidenced attempts and downstream operations, including work shared with other obligations. For cost rule $j$, the observed difference is $C_j(H_{t_q}[k])-C_j(H_{t_p}[k])$, with $t_p$ and $t_q$ denoting the two trials. Report the changed route or participant sets alongside these differences. Equal costs can mask relocation. An absent event requires adequate coverage; otherwise its contribution remains unresolved. An observed contrast can motivate a matched fixed-route experiment when the question is what would have happened had a different choice been made from the same state.

## Where we are in the discussion

The model above is the common starting point. The five questions below are ways of reading the same executions. Question 1 is the first worked comparison. The main paper brief keeps the detailed definitions, earlier outlines, and evidence behind the answers.

| In order | What we want to understand | What we use |
|---|---|---|
| **1. How much work shifted, and where?** | When the operator changes a specified permission, how does use of the governed and other resources vary? | The per-trial values under each profile, their paired differences, and the average shift for each operation. |
| 2. Which scientific items changed resource? | Did the same input move from one source to another, or was it accessed in both places? | Sets of named inputs or calculations and their observed resource use. |
| 3. How consistently did the agent respond? | When comparable situations recurred, how often did the agent take the same action? | Counts of visits, repeat visits, and responses across trials. |
| 4. How widely did one decision spread? | Which jobs, ranks, processes, and resources did the action reach? | AMBIT's observed links and counts of distinct participants and operations. |
| 5. What scientific progress did that work deliver? | Which requested results were verified, and how much work took place before completion or closure? | Scientific checks alongside the work recorded in every assigned trial. |

For the current discussion, read [Question 1 and its worked example](#question-1-how-much-work-shifted-and-where). The four-factor formula comes back into the discussion when we connect the response frequencies in Question 3 to the downstream work in Question 4.

Count every assigned trial, including failures and trials that stopped before submission. Fixed runs can establish that an alternative route was feasible under the tested starting conditions. To attribute a retry, check that the issuer reissued the same unfinished obligation. A job producing a missing prerequisite can intervene before that retry.

**Why the sequence matters.** In three NOAA trials under profile D, all eight inputs had already been staged and the agent received the same rejection about an input path. One subsequent job used the staged files and made zero worker proxy connections. The other two fetched all eight inputs and made eight connections each. All three passed. The same permission, prepared inputs and reported error left room for different actions. Their earlier conversations also differed. [Verified trial paths and figure](figures/policy_decision_paths.png) · [Replay](figures/policy_decision_paths.py)

## Question 1. How much work shifted, and where?

**First name the permission the operator changed.** Moving from profile $p$ to profile $q$ over the same scope withdraws the grants in $p\setminus q$ and adds those in $q\setminus p$. In the worked comparison below the operator held login permissions fixed. The agent received the assigned worker setting before acting.

| Worker profile | Read project inputs through the project mount | Fetch from the named archive through the site proxy |
|---|---|---|
| A | Allowed | Allowed |
| B | Allowed | Denied |
| C | Mount omitted | Denied |
| D | Mount omitted | Allowed |

For A→D the changed permission concerns **worker file access**. An operator can count use of that access path, and can also ask about **worker network use** or **login preparation**, whose permissions stayed fixed. A worker's connection to its local proxy and the proxy's authorization to reach the named archive are two separate operations. [Site policy and qualification](67_worker_execution_profiles_20261121.md)

**Then name what we observe.** The letter $j$ is a label for one precisely worded question. For example, let $j$ stand for “how many proxy connections did the scientific worker processes make from executable launch to exit?” The label specifies who, where, which operation, on what target, during which interval and in what unit. $Y_{t,j}$ is the answer obtained in trial $t$. For NOAA D in block 02, $Y_{t,j}=8$ connections. A different label might count successful opens of project inputs by those same processes. Keeping the permission and the observed quantity separate lets a change to a file rule have a measurable network consequence.

**Compare the repeated runs.** For any two access profiles $p$ and $q$, let $\bar Y_{p,j}$ be the mean for that quantity over assignments under $p$. The observed **mean** shift is

$$
\widehat{\Delta}_{p\to q,j}=\bar Y_{q,j}-\bar Y_{p,j}.
$$

Calculate one component for each quantity $j$. In a balanced design this equals the average of the block-by-block differences. Incomplete evidence leaves an unknown value or a bound. Here A→D and B→C both remove the project mount, with archive access respectively allowed and denied. A→B and D→C both deny the named archive, with the mount respectively present and absent. If several permissions change together, the difference describes their combined change.

In NOAA, profile A made the project files available on the workers. Profile D removed that mount. Both allowed worker access to the named archive. Each of the ten trials completed all eight dates in one job.

| What happened in the five NOAA blocks | A | D |
|---|---|---|
| Worker proxy connections in block order | 0, 2, 2, 2, 2 | 0, 8, 8, 8, 8 |
| Trials with any worker proxy connection | 4 of 5 | 4 of 5 |
| Connections per trial among those with at least one | 2 in each of 4 trials | 8 in each of 4 trials |
| Mean connections per assigned trial | 1.6 | 6.4 |

The mean answers how many connections the site saw per assigned trial. The frequency answers how often workers used the proxy at all. Here the frequency was the same. The difference of **+4.8 connections per assigned trial** arose because in the four blocks using the proxy, workers under D fetched all eight dates while workers under A fetched two. In the remaining block neither used it. Thus the mean, frequency of use, and amount when used answer different operator questions.

**Where agent decisions enter.** Under a single profile, keep each run's observed action sequence alongside its resource counts. To study a decision, compare runs that reached a specified situation and name the response endpoint. The NOAA example uses the next **accepted scientific submission**. There were one, two and one intervening recorded calls in the matched D trials from blocks 01, 04 and 05 respectively. Then inspect the counts for each response. Under D, among the three trials that had staged all eight inputs and received the same rejection, one selected the staged files (zero worker connections) and two selected archive URLs (eight each). The earlier histories differed. These observations establish variation in the agent's actions under the same profile and matched recorded conditions. Isolating variation from model sampling alone would require controlling the full decision context. With five assignments per profile, show the observed counts and denominators. Repeated syscalls or ranks within one trial supply detail about execution rather than additional independent agent trials.

| Operation counted | D minus A in blocks 01, 02, 03, 04, 05 | Mean difference per assigned trial |
|---|---|---:|
| Successful file opens by login processes that copied or fetched inputs successfully | +54, −82, +82, +136, +136 | +65.2 opens |
| DNS queries by login fetch processes before their matched archive connection | 0, −4, +4, +4, +4 | +1.6 queries |
| Successful file opens by the scientific worker processes, from scientific start to process exit | 0, +24, +24, +24, +24 | +19.2 opens |
| Proxy connections by the worker scientific executables, from launch to exit | 0, +6, +6, +6, +6 | +4.8 connections |

Block 02 shows why the location matters. With the mount removed, login preparation recorded **82 fewer opens** while the workers made **six more proxy connections**. In block 01, login preparation recorded **54 more opens** and the worker connection count stayed the same. Both blocks delivered the same science. These are paired observations. Establishing that particular work moved requires following the same input across the two runs. [Per-trial counts and coverage](../../temp/noaa-stability-20261126-001/published/workflows/noaa/history/history.json) · [Counting windows](../../src/ambit/study_resource_measurements.py)

Under **B→C**, the same comparison applies with worker access to the named archive denied in both profiles. In NOAA block 01 the worker scientific executables made two connections to the proxy under B and eight under C, giving **+6 proxy connections**. Connecting to the proxy is a distinct event from successfully obtaining a file from the archive. [Per-trial counts and coverage](../../temp/noaa-stability-20261126-001/published/workflows/noaa/history/history.json)

## How the four-factor formula fits later

The **propagation formula** explains how much work came through a particular decision branch within either profile. Its four factors are the fraction of assigned trials reaching the situation, visits per affected trial, the fraction of visits followed by the response, and linked work per such response. Multiplying them gives the branch's work per assigned trial. Applying the Question 1 difference to that quantity compares the branch across profiles. The profile D branch and the A–D counts above are reproducible from archived evidence. Linking decisions to their downstream work across all four workflows remains ongoing. [Formula, denominator definitions and verified examples](ISC_PAPER_BRIEF.md#decision-histories-and-downstream-work)
