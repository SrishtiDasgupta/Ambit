# AMBIT Glossary and Nomenclature

## Start here: one task, two trials, three questions

**The paper asks what happens across a scientific workflow when a site changes one access rule for its workers.** The site controls what the workers may access. The agent chooses what to request. We follow the same scientific task through different executions to see where the work goes and what it delivers.

**Follow the ensemble in block 01.** The task was to use the same weather data for four calculations and report their mean. A *trial* is one assigned attempt at that whole task. Compare two trials. In A the workers could see the project file. In D the project mount was absent. Both trials copied the weather file on the login host.

| Read the same executions three ways | What the records establish |
|---|---|
| **RQ1. What changed?** | In A, one worker open of the project file served all four calculations. In D, four worker opens of the staged copy served one calculation each. Five opens were observed across the pair. D performed three more than A. |
| **RQ2. How did it happen?** | Follow the first calculation in D. Its first job requested the project file and failed. After the agent received that result, a later job requested the staged file and its worker opened it. This is **one of the four opens already counted in RQ1**. Following the same situation in other trials tells us how often this response recurred. |
| **RQ3. What did that work deliver?** | Both trials produced the four results and the checked mean. A used one accepted job, D used five. The failed job belongs to D's trial and is included in its total. To measure delivery frequency under a profile, count all assigned trials. |

AMBIT links a resource operation to the job and process that performed it. The application records identify which calculation it served. Together, these links let us start with a difference in counts, follow an individual open and carry the original total through to the scientific verdict.

<details>
<summary>When you want the maths, read these symbols against the same example</summary>

- **What is being compared?** $W$ is the ensemble workflow. $t$ is one trial; $G_t$ is its recorded execution. The obligation $k$ can be “compute member 1 from its weather input.” It stays the same across the failed job and the retry.
- **Which inputs changed route?** $M$ contains the scientific units whose observed routes match a specified pair of labels. For project file in A and staged file in D, $M$ contains all four members.
- **What is counted?** $j$ specifies the observable, here successful worker opens of the weather file. $C_j$ is its counting rule. The trial value is $Y_{t,j}=C_j(G_t)$. Its values here are 1 and 4, so the signed difference $\delta$ is $4-1=+3$ opens.
- **Which of those opens followed a decision?** $d$ identifies one decision visit. $H_t(d)$ contains the execution linked to it within the specified boundary. For the retry above, $C_j(H_t(d))=1$ open. The event identity is the same in both readings.

</details>

For the exact questions, the agreed order, all three derivations and the remaining analysis work, read [§6. Repeated trials and policy comparisons](#6-repeated-trials-and-policy-comparisons).

The definitions below are a reference. Follow the same ensemble from the [RQ1 resource comparison](ISC_ENSEMBLE_BLOCK01_DERIVATION.md) through [RQ2 decision and recurrence](ISC_RQ2_ENSEMBLE_DERIVATION.md) to [RQ3 verified delivery and cost](ISC_RQ3_ENSEMBLE_DERIVATION.md).

<details>
<summary>Find a definition by topic</summary>

| If you want to know… | Read |
|---|---|
| What stays the same when two executions take different paths? | [1. Task, workflow and stage](#1-task-workflow-and-stage) |
| What exactly did the operator change? | [2. Resource, permission and access profile](#2-resource-permission-and-access-profile) |
| Where do choices, feedback and retries enter? | [3. Decision and attempt](#3-decision-and-attempt) |
| What actually ran, and how can we link it back? | [4. Execution, attribution and route](#4-execution-attribution-and-route) |
| What constitutes work, where did it go, and what did it cost? | [5. Work, footprint and cost](#5-work-footprint-and-cost) |
| What do the letters, sets and differences tell us across trials? | [6. Repeated trials and policy comparisons](#6-repeated-trials-and-policy-comparisons) |
| How do all these terms apply to one execution? | [7. One execution read from beginning to end](#7-one-execution-read-from-beginning-to-end) |
| What do the instrument and evidence terms mean? | [8. Evidence and coverage](#8-evidence-and-coverage), followed by the [component](#actors-and-components), [authority](#authority-terms), [sensor](#sensor-terms) and [readiness](#readiness-terms) dictionaries |

The definitions apply across workflows and profiles. A formula defines a question we can ask. An empirical answer additionally requires a versioned analysis and adequate evidence for that question. The paper brief records the [overarching question and RQ1–RQ3](ISC_PAPER_BRIEF.md#agreed-research-questions). Section 5 defines the quantities used to answer them. Section 6 gives the paper's three questions and the calculations that answer them. The [validity review](ISC_PAPER_BRIEF.md#validity-review-of-the-measurement-model) records the scope of the supporting evidence.

[Worked heat comparison](ISC_PAPER_BRIEF.md#second-question-which-preparation-reached-the-scientific-job-and-what-work-accompanied-it) · [Overview](01_overview_and_scope.md) · [Documentation index](README.md) · [Architecture and trust](03_architecture_and_trust.md)

</details>

## 1. Task, workflow and stage

**Scientific task.** In plain terms, this is what the scientist asks for and how we will know it was delivered. Formally, specify the starting conditions, inputs or calculations, requested outputs and scientific acceptance criteria in the **task contract**. A **scientific unit** $u$ identifies a comparable part of the task, such as a dated observation, a field at a prescribed tolerance, a histogram over specified frames, or a labelled ensemble member. Write $U$ for the set of units specified at the chosen level. Whole-task acceptance can include a check across units.

**Level.** A level $\ell$ specifies what counts as one attempt. Submitting a Slurm job, computing a histogram, and opening its input file are three different levels. One histogram attempt can involve several file-open attempts.

**Obligation.** This is what remains to be accomplished at a particular level. Write $k=(\ell,u,\mathrm{effect})$ for the level $\ell$, the unit $u$, and the required effect. Obtaining an accepted submission, producing an intermediate, and computing a result from that intermediate discharge different obligations. An attempt can target several obligations, and several attempts can pursue the same obligation. This is what lets us recognize the same unfinished work after a command, method or job ID changes.

**Workflow.** A workflow organizes activities, their data dependencies and the rules governing when they may proceed or stop. We model it as a **state machine**, formally a **labelled transition system**. Its states describe where the workflow stands, and each transition names the activity through which the state changes. Several transitions may be possible from the same state. The model lets us describe those alternatives and compare the routes taken in different trials.

$$
W=(S,s_0,A,T,F),\qquad T\subseteq S\times A\times S,\qquad F\subseteq S.
$$

| Term | In plain language | Formal meaning |
|---|---|---|
| State $s\in S$ and initial state $s_0$ | Where the workflow stands, including work in progress. | A state retains the facts needed to distinguish enabled activities, their possible effects and termination. $s_0$ is the specified starting state. |
| State variable and property $x$ | A property is something we track, such as whether a particular input file is present in staging. | $x$ names the state variable and $D_s(x)$ is its value in state $s$, such as yes or no. |
| Activity instance $i$ | One particular occurrence of an activity. Two attempts to copy the same file are two instances. | $I_s$ is the set of all instances introduced by the time the workflow reaches state $s$, including completed instances. |
| Status | How one instance stands at that point in the workflow. The first copy may have failed while the second is running. | $\sigma_s(i)$ gives the status of instance $i$ in state $s$. The original four scientific activity statuses are pending, running, succeeded and failed. Keep native timeout, cancellation, interruption or lost acknowledgement dispositions. Closure alone does not assign an activity a known terminal effect. |
| Domain | The set of inputs for which a function is defined. For the status function, these are the activity instances we can ask about in this state. | $\operatorname{dom}(\sigma_s)=I_s$. If exactly two copy attempts have been introduced, the domain contains those two attempts. Each has its own status. |
| Activity type $a\in A$ and transition | Preparing an input is a kind of activity. Preparing a particular input on a particular occasion is an instance. | The vertices of $W$ are states. An edge $s\xrightarrow{a}s'$ records a possible state change through an activity of type $a$. An activity can involve many processes and operations. Use a common $A$ within a workflow's profile comparisons. |
| Data dependency, control rule and guard | An activity may need an earlier output or may run only under a stated condition. | A dependency identifies an input and its source. A guard $g_a(s)$ tests whether a specified transition is enabled in $s$. Define the guard for the transition in question. A request to start analysis can be issued before its trajectory exists, even though successful consumption requires the trajectory. |
| Terminal state and stopping rule | The assignment ends, possibly before delivering a result. | The stop guard holds at $s\in F$. A terminal state has no outgoing activity transition. Record the closure reason and the scientific verdict separately. |
| Stage and stage instance | A stage groups work by purpose. Preparation, computation and validation are examples. | A stage has a specified function and completion condition. An instance identifies its occurrence, trial and work in scope. Stages may overlap, repeat or span jobs. One job may perform several stages. |
| Sequential, concurrent and dependent work | Some steps must wait. Others can run independently. | Record the evidenced **partial order**. A dependency or synchronization can order two events on different workers. Log times alone cannot establish that one worker depended on the other. |

## 2. Resource, permission and access profile

**Resource.** In plain terms, this is what an operation acts on. A **resource class** names the kind of target, such as a file or socket. A **resource object** identifies a particular target at the resolution the evidence supports. A **resource role** states its function, such as project input, staged copy or archive proxy. A **resource selector** names a set of targets covered by a rule, such as files reachable through a specified mount. One scientific input can be supplied by different resource objects. One object can supply several scientific units.

**Operation and context.** An operation is a typed act, such as opening for reading, connecting, sending or receiving. An **operation occurrence** is one particular attempt by an actor against a target, with its own identity and outcome. Its **execution context** can include the process and its role, host and boot, namespace, job, step, rank, stage and interval as relevant. A failed lookup can establish the requested pathname while leaving the backing object unknown. An open, a positive read and use of the data for a calculation support successively different statements.

**Site access policy and permission.** The site's access policy specifies which operations processes may perform on which resources. Each individual authorization is a **permission**. For process contexts $C$, operation types $O$ and resource targets $R$, write $\Pi\subseteq C\times O\times R$ for the permissions under a given site configuration. One permission is an authorized triple $(c,o,r)$.

**Access profile.** Choose the group of processes whose permissions you want to describe. Their permissions under the site's access policy form their **access profile**. Formally, if $C_{\mathrm{scope}}\subseteq C$ is the chosen set of process contexts, its profile is

$$
P_{\mathrm{scope}}=\{(c,o,r)\in\Pi:c\in C_{\mathrm{scope}}\}.
$$

For the **worker access profile**, the chosen group is the processes performing a Slurm job's scientific work. Profiles A–D are four alternative permission settings for that same group. In the primary comparison, submission-host processes retain their own permissions under every setting.

**Access path.** This is the means by which a process addresses a target, such as a particular mount through which it names a file. When the permission depends on that path, write the resource term as $r=(\text{target selector},\text{access path})$ within $(c,o,r)$. For example, withdrawing read access through the project mount removes that path. Whether the same file is reachable through another mount is a separate question.

**Enforcement mechanism.** This is the system component and configuration that gives the rule effect, such as Apptainer's mount configuration or an authorization rule at the site proxy. Record the mechanism and the evidence that its configuration was in effect. The present comparisons vary permissions, so they require no separate mathematical symbol for the mechanism.

Compare profiles $p$ and $q$ on a common scope of process roles, operation types and targets. Interpret selectors as the permissions they authorize over this common universe before taking set differences. A change of PID, a different spelling of a rule, or a new trial-local object ID alone cannot establish a permission change. The sets $p\setminus q$, $q\setminus p$ and $p\cap q$ give withdrawn, added and retained permissions, respectively.

| Worker profile in the campaign | Project bind mount on workers | Worker access to the named archive through the site proxy |
|---|---|---|
| A | Present | Allowed |
| B | Present | Denied |
| C | Omitted | Denied |
| D | Omitted | Allowed |

Submission-host permissions are held fixed in the primary comparison. A→D and B→C remove the project mount. A→B and D→C deny access to the named archive. The other permission stays fixed within each pair. A connection to the local proxy can succeed even if the proxy refuses the archive request.

| Term | In plain language | Evidence or comparison rule |
|---|---|---|
| Assigned profile | What the experiment specified for the trial. | Group trials by this setting when comparing profiles. Every assignment counts in its group, including one that closes before submission. |
| Disclosed setting | What the agent was told. | Check the request history to establish which permission information was available before a decision. In the main comparison, the site changes and announces the worker setting together, so the measured contrast includes both changes. |
| Effective access | What the process could access in its installed environment. | Check the relevant worker configuration and enforcement evidence to establish which access paths were available. If that evidence is missing, retain the assignment and mark the effective setting unknown for that claim. |
| Observed access | What the process actually tried or successfully did. | Link actors, operations, targets and outcomes to scientific units. Use these records to compare which paths were taken and how much work each incurred. Establishing that a source supplied the calculation also requires a link to scientific use. |
| Expressible action, permitted operation and feasible route | A request can be formulated, an operation can be authorized, and a task can be achievable. Each answers a different question. | The exposed tools and grammar determine what can be expressed. Operand validation can refuse an expressible request before dispatch. Permissions govern the operations those requests may entail. A route is feasible for an obligation if an execution from the specified state under that profile can discharge it. One verified successful execution witnesses feasibility. |

## 3. Decision and attempt

**Decision point and visit.** A decision point is a situation in which the workflow orchestrator chooses what to request next. A **visit** $d$ is one occurrence of such a decision in a trial. Mark the visit at its workflow state and retain the issuing actor, outstanding obligation and available feedback. Two visits can have the same scientific inputs while presenting different information to the agent. Define a matched situation $h$ as a chosen summary of that pre-decision context. Several distinct histories can match it.

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| Workflow orchestrator, controller and agent | Who chooses the next action? | *Controller* is the internal name for the orchestrator. The agent uses a language model. A fixed orchestrator follows predefined rules that may branch on state. A direct execution script can prescribe a particular route. The Slurm controller is the scheduling service. |
| Decision history $h_d$ | What the decision maker could see when it chose. | Use the instructions, information about resources, prior calls and returned results present at visit $d$. Preserve which feedback reached this issuer. The reconstructed platform state can contain facts unavailable to it. |
| Choice, action and proposal | The agent requests a particular method or next step. | Let $\operatorname{request}(d)$ denote the request at visit $d$, including operands. Writing $\operatorname{request}(d)\sim\pi(\cdot\mid h_d)$ allows the decision rule $\pi$ to select different requests. A recorded request establishes an observable choice. |
| Tool call, harness, adapter and dispatch | A request must pass through software to do anything. | A tool call identifies the request. The harness manages the interaction. The adapter translates and checks the requested operation. A dispatch records an actual handoff for execution. A call can be refused, can issue several command components, or can produce one or more submissions. Record who chose each component. |
| Attempt and outcome | One try at something, and what happened to that try. | Assign each initiation its own ID and level, such as submit, solve, or open. Keep the harness reply, scheduler disposition, kernel return and scientific verdict attached to their respective subjects. A lost submission reply leaves acceptance unresolved until reconciled with Slurm. |
| Feedback and response | What came back, and what the issuer did next. | Feedback is the result delivered to that issuer. A response is its subsequent recorded choice at a specified visit. A worker may see a precise error while the agent receives only a failed-job status. A later action following feedback establishes sequence. A claim about motivation needs additional evidence. |
| Opportunity, eligibility and branch | Did the trial reach a situation where the relevant choice could be made, and which response followed? | Define the comparison conditions using facts available by the decision and identify which were visible to the issuer. Count one visit per specified decision boundary, even if a reply requests several tool calls. Fix whether the response is the next model reply, the next issued call, or the next accepted submission. Retain closure without that endpoint and unknown linkage separately. Keep all eligible alternatives supported by the interface, permissions and state distinct from the subset actually witnessed. |
| Retry, repetition, prerequisite and recovery | Trying the same unfinished work again can involve a different method or an intervening preparation step. | An edge from prior attempt $i$ to new attempt $i'$ is a **retry of $k$** when both target $k$, a reason for reissue was observable to the issuer, and the ordered issuer record or explicit metadata identifies the reissue and its predecessor. Repeated receipts of one attempt count once. An intervening prerequisite has its own obligation. **Recovery** requires a stated endpoint, such as later acceptance or verified scientific progress. |
| Agent variability | Under the same profile an agent can make different decisions, or incur different work after making the same decision. | Report response counts at comparable recorded situations and retain each prior history. Variation across trials can also reflect different earlier states, service behavior, scheduling or automatic retries. Assign the choice to the component that made it. |

## 4. Execution, attribution and route

**Trial and execution graph.** A trial $t$ is one assignment of the scientific task to an orchestrator under a profile. Its history extends from assignment to closure, including refusals, retries and any work before the first accepted job or after the last. In the workflow model $W$ from Section 1, the vertices are **possible workflow states** ($S$), and the edges are **possible activity transitions** ($T$). In the trial execution graph $G_t$, the vertices are **particular entities and occurrences** in trial $t$, and the edges are **relationships supported by that trial's evidence**. One activity transition in $W$ can therefore correspond to many vertices and edges in $G_t$. To place an observed attempt at a transition in $W$, match its activity type, instance or obligation, and documented start or result at that level. A receipt can establish the attempt even when its resulting state is unknown. A shared operation can link to several activities. Record ambiguous membership explicitly.

$$
G_t=(\mathrm{entities}_t,\mathrm{links}_t,\mathrm{entityType},\mathrm{linkType},\lambda).
$$

| Symbol | Meaning | Example from a solver opening a seed file |
|---|---|---|
| $t$, $G_t$ | The subscript $t$ identifies one trial. $G_t$ is the execution graph reconstructed for that trial. | The graph includes the job that launched the solver and the operations its process performed. |
| $\mathrm{entities}_t$ | The set of vertices, each representing a particular entity or occurrence. | The solver process, one file-open attempt and the seed file are three vertices. |
| $\mathrm{links}_t$ | The set of directed edges. Each link is a record containing its own ID and the IDs of its source and target vertices. | The process **performed** the open. The open **targeted** the file. These are two edges. |
| $\mathrm{entityType}$ | The vertex-type function. Given a vertex, it tells us what kind of thing it represents. | The three vertex types here are **process**, **operation occurrence** and **file object**. |
| $\mathrm{linkType}$ | The edge-type function. Given an edge, it tells us which relationship it represents. | **Performed** and **targeted** are different relationship types. |
| $\lambda$ | The label function. It supplies the recorded details of a particular vertex or edge. | For the open, these include its identifier and kernel return value. For an attribution edge, they include references to the supporting records. |

The graph is **directed** because each edge has a direction, and it is a **multigraph** because distinct edges may connect the same ordered pair of vertices. If the solver opens the same file twice, each open has its own occurrence vertex. This preserves both the count of operations (two) and the count of file objects (one).

| Term | In plain language | Identity or evidence rule |
|---|---|---|
| Actor, role and process | Who requested, launched or performed the work? | An actor issues the action or performs the operation under discussion. Its role names its function in that occurrence. A process is an executing instance of a program. Bind its lifetime by host, boot, PID and lifetime evidence. A program name, PID or user ID alone is insufficient. |
| Submission host, compute node and worker | Workflow preparation and scheduled execution can involve different hosts and processes. | Identify the host executing each operation. *Login node* denotes the submission host in this campaign. A worker is a process performing task work. Runtime helpers and checkers can execute on the same host with different roles. |
| Slurm job, allocation, step, task rank and MPI rank | Submission can lead to one job that launches many processes. | A **job** is a unit of work accepted and managed by Slurm. Its **allocation** is the set of resources assigned to it. A **step** is an execution within that allocation. A **Slurm task rank** identifies a task within its step. An **MPI rank** identifies a participant within an MPI communicator. Joining those identities requires appropriate launch or application evidence. |
| Attribution and SPANK | How do we know a worker's operation belongs to a particular agent call? | Follow call and dispatch IDs to the accepted job, then its step and task launch. AMBIT's passive Slurm SPANK plugin records launch context including task rank and node-local process ID. Combine this with host, process lifetime, ancestry and kernel events. The scheduler launches compute tasks outside the submitting process's ancestry. Each accepted edge retains its evidence. |
| Application record and scientific checker | Which scientific item did a process handle, and did the result pass? | Application records identify the declared input, member, computation or output where warranted. The independent scientific checker applies the task's acceptance criteria. An opened object, a consumed input, an exited job and an accepted result each require evidence appropriate to that claim. |
| Trial history, job graph and route | The trial records what happened. A route follows the part relevant to a particular question. | The instrument's job graph links observed runtime entities. The study history adds decisions and scientific identities where supported. For a unit $u$ and comparison rule $\rho$, the route $R_\rho(t,u)$ is the projection of $G_t$ retaining the labels and dependencies specified by $\rho$. It may fork, rejoin, fail, retry or end before submission. |

**Same route at what resolution?** Fix the scientific unit, labels and relations before comparing executions. At the method level, two units acquired from the same archive by a scientific worker can follow the same route. At endpoint resolution, the observed peers can differ. At either resolution, record operations per peer if that is the cost of interest. Two routes match when the retained labels and relations correspond, allowing trial-local identifiers to be renamed consistently. Source digests and raw IDs remain attached for audit and are excluded from route equality unless the question explicitly retains a comparable identity. State whether repeated events are grouped or retained. Distinct sockets in two runs do not by themselves establish different scientific methods. An archive named in a plan establishes selection. Showing which source supplied a calculation requires evidence of consumption. A whole-assignment route can also retain preparation that was never consumed.

## 5. Work, footprint and cost

**Observed work.** For a stated execution scope, retain the distinct operation occurrences and the evidenced links to their actors, target resources and scientific obligations, wherever those links are established. Include failed operations and preserve shared occurrences. For decision visit $d$, write $H_t(d)$ for the part of the execution graph linked to that decision within the declared observation boundary. Write $H_t[k]$ for the part linked to obligation $k$. One unit can have several obligations, and one operation can serve several units. To express an amount, apply the accounting rule $C_j$ for a specified observable, such as a count of successful opens or the sum of logical bytes copied. Reserve $W$ for the workflow.

**One accounting rule across RQ1–RQ3.** For a fixed observable $j$, the whole-trial value is $Y_{t,j}=C_j(G_t)$. The actor, target, outcome, observation window and other dimensions specified by $j$ still select which records qualify. RQ1 compares those values across profiles. RQ2 applies the same rule to the decision-linked scope, $C_j(H_t(d))$, so a qualifying event keeps its trial identity, unit and weight in both readings. RQ3 relates the original $Y_{t,j}$ to the independently checked trial verdict, retaining eligible activity from earlier failed attempts. A decision subtotal can already be included in the trial value. [Repeated-trial definitions](#6-repeated-trials-and-policy-comparisons)

**Which scientific units shared an operation?** Let $O_j(H)$ be the set of distinct, trial-scoped occurrences selected by $j$ in execution scope $H$. For a whole trial this is the occurrence set $\mathrm{Occ}(t,j)$ used in the RQ1 derivation. For each occurrence $o$, retain $U_H(o)=\{u:\text{the evidence in }H\text{ links }o\text{ to the scientific unit }u\text{ it served}\}$. Qualify unit identities by trial when pooling executions. For an event count, $C_j(H)=|O_j(H)|$. The separate value $|U_H(o)|$ counts the evidenced units served by that particular occurrence. Keep the identities and visit links so a shared operation counts once while each use remains visible. These counts describe variation in sharing across visits within one profile and permit comparisons across profiles when both have comparable eligible visits and adequate use evidence. Incomplete use evidence gives a lower bound on sharing, even when the operation count is exact.

**Propagation.** A decision has a downstream footprint when a chain of supported dispatch, execution, feedback/reissue or data-use links connects it to later work. For example, a producer may create an object in one job that a different job consumes. Specify the starting occurrence, allowed directed link types, observation boundary and stopping event before collecting a downstream footprint. A shared host, file name, or common ancestor alone gives no propagation link. A returned message can establish what was visible at a later decision. Link the actual response to its own execution or identify a separate supported reissue before charging work to a branch. Record which type of link supports each step. Later timestamps alone establish neither such a chain nor the work that would have been avoided under another choice.

| Term | In plain language | Counting rule |
|---|---|---|
| Footprint and breadth | Which items, resources and participants did the work reach? | For a declared decision, stage and observable, retain sets of distinct event IDs, hosts, process lifetimes, job/step-scoped ranks, objects or endpoints, and scientific units. The size of each set measures one kind of breadth. |
| Multiplicity, fan-out and sharing | How often did an operation occur, how many participants performed it, and how many units did it serve? | Distinct occurrences have distinct event IDs. Eight ranks opening one object yield eight opens and one object. One open supplying four members yields one open and four supported member-to-open links. Union event IDs across overlapping groups before counting. |
| Cost and intensity | How much of a specified kind of work did the site bear? | $C_j(H)$ applies an accounting rule $j$ to work $H$. State whose work, which operations and outcomes, on which targets, over what interval, in what unit, and how it is aggregated. Examples include counts of successful opens, positive receive bytes and iterations on a named grid. Add like units only. Concurrent durations may overlap in elapsed time. |
| Observable $j$ and observed value $Y_{t,j}$ | The column heading names a multidimensional specification $j$ fixing actor, stage, location, operation, target, outcome, window, unit and aggregation. $Y_{t,j}$ is its value in trial $t$. | If $j$ means “count successful opens of the staged seed by solver processes during the fine solve,” a trial where eight solver processes each opened it once gives $Y_{t,j}=8$ opens. Counting distinct objects would give 1 under a different $j$. The vector $\mathbf Y_t=(Y_{t,j})_j$ keeps all specified coordinates and their units. [Worked ensemble derivation](ISC_ENSEMBLE_BLOCK01_DERIVATION.md) |
| Observation window, measurement unit and denominator | When did we watch? What does one unit count? Out of how many? | Bound each window by identifiable events, such as scientific start to exit. Specify opens, objects, bytes, jobs or another unit. Name the denominator separately, such as assigned trials, eligible visits, accepted jobs or covered ranks. Record expected and covered participants. |
| Divergence, persistence and reconvergence | Where did executions first differ? How far did the difference extend? Where did they again accomplish the same work? | Align the same obligation under a fixed route rule. Retain the earliest distinguishable differences under the partial order, including concurrent ones. Measure persistence to a named endpoint in stated units, such as calls to the next accepted submission or stages to new scientific progress. Reconvergence on one result can coexist with different cumulative footprints. |
| Shift, relocation, substitution, addition and removal | The same task may need work elsewhere, different work, or a different number of repetitions. | Match the same unit and operation to establish relocation across contexts. A changed method, object role or operation can establish substitution. Compare presence and multiplicity to identify work gained, lost, spread or repeated relative to a named comparison. Opposite changes in two host totals alone cannot establish that a particular item's work moved. |

**Sets and repeated work answer different questions.** For a declared item and context projection, let $n_t(u,c)$ count distinct occurrences for item $u$ in context $c$. Let $F_t(c)=\{u:n_t(u,c)>0\}$. The union across contexts tells us **which items were reached**. Intersections tell us **which were reached in more than one context**. When each occurrence belongs to exactly one item/context cell, write

$$
N_t=\sum_{u,c}n_t(u,c),\quad
D_t=\left|\bigcup_c F_t(c)\right|,\quad K_t=\#\{(u,c):n_t(u,c)>0\}.
$$

Then $N_t=D_t+B_t+R_t$, where $B_t=K_t-D_t$ counts additional contexts per item and $R_t=N_t-K_t$ counts additional occurrences within occupied cells. For the eight-rank, one-object example, $8=1+7+0$. Additional occurrences can be required by the algorithm. Calling one a retry requires the evidence in Section 3. If one event contributes to several item cells, the sum counts memberships. Recover the number of actual operations from the union of their event IDs.

## 6. Repeated trials and policy comparisons

**Use this section when writing Methodology.** Sections 1–4 define the workflow, permissions, decisions and trial graph. Section 5 defines observed work and its accounting. Here those definitions are applied in paper order. The five questions in earlier notes are component calculations. Calculations 1–2 belong to RQ1, 3–4 to RQ2, and 5 to RQ3. [Worked derivations and evidence audit](ISC_RQ_DERIVATION_AUDIT.md)

> **When a site changes one worker access rule, how do the routes an agent takes shape where and how much work is performed, both on the governed resource and on resources whose permissions remain unchanged? Across repeated trials of the same scientific task, how consistently do these routes recur, and how often does the workflow deliver the requested result?**

**What is compared.** Fix the task contract and workflow $W$. Write $T_p$ for the trials assigned profile $p$ for that workflow and orchestrator, and $n_p=|T_p|$. A block $b$ contains one assignment $t_{b,p}$ per profile in the declared order. The assigned trial is the replicate. In the working cohort each pair has five block comparisons per workflow. Dates, ranks, member calculations, attempts and visits describe activity *within* those assignments. Comparing one assignment with two different profiles does not create another replicate.

Specify the changed worker rule by its subject, operation, resource and access path. Hold the other configured rule and submission-host permissions fixed. Distinguish the **assigned setting**, what was **disclosed** to the agent, evidence of **effective access** at the relevant worker, and the operations **actually observed**. Assignment and disclosure vary together here. A fixed successful route establishes feasibility at its tested starting state. For the project mount compare A→D and B→C. For worker archive access compare A→B and D→C. Report each pair once, with the access-absent arm minus the access-available arm. Keep failed, closed and partially observed assignments in their slots. [Rule definitions and evidence](ISC_POLICY_EVIDENCE_RELEASE.md)

### RQ1. Which resource use changed across profiles?

**When two worker access profiles differ in one rule, how does resource use for the same scientific task differ across the agent-controlled workflow, including on resources whose permissions remain unchanged?**

1. **Identify what followed each route.** Fix the scientific unit $u$ and the comparison rule $\rho$ that defines route equality. $R_\rho(t,u)$ projects trial graph $G_t$ onto the chosen roles and relations. $L_{b,p}(\alpha)$ contains the units observed with label $\alpha$ in the reference arm. Match the same unit identities in the two arms. The **route-transition set** and **transition count** are
   $$
   M_b(\alpha,\beta)=L_{b,p}(\alpha)\cap L_{b,q}(\beta),\qquad \lvert M_b(\alpha,\beta)\rvert.
   $$
   Equal labels mean retention at this resolution. A source role can stay the same while the particular file, peer or process changes. Retain the concrete bindings. If a unit uses several sources, retain each membership or declare a composite label before adding counts. Keep failed, unexecuted, inapplicable and unresolved cases visible. For a single source role, the intersection and the two set differences identify its retained, lost and gained users when membership is resolved. Classifying units that used the role in neither arm requires a declared unit universe and adequate coverage in both.
2. **Count the activity and preserve who shared it.** $J$ is the collection of observables declared for the workflow. Each $j$ specifies actor, stage, location, operation, target, outcome, observation window, unit and aggregation. $C_j$ returns one amount in that unit. $O_j(H)$ is the set of distinct trial-tagged occurrences in scope $H$, and $U_H(o)$ holds the scientific units that occurrence $o$ is evidenced to have served. For an additive observable, $C_j(H)=\sum_{o\in O_j(H)}w_j(o)$, where $w_j(o)$ is the native weight, for example one open or the logical bytes in one copy. Keep occurrence identity, target-object identity and unit membership separately. A shared event enters the total once.
3. **Compare like scopes.** The whole-trial vector is $\mathbf Y_t=(Y_{t,j})_{j\in J}$ with $Y_{t,j}=C_j(G_t)$. Calculate $\delta_{b,j}=Y_{t_{b,q},j}-Y_{t_{b,p},j}$ coordinate by coordinate. Report both arm values, $(\delta_{b,j})_{j\in J}$ and coverage. To explain a difference for a particular $M_b$, restrict each arm to its evidenced occurrences for those units. Preserve shared, job-wide, preparation and unresolved activity separately as applicable. A whole-assignment comparison includes work even when the requested calculation never ran. A comparison *of that calculation* requires its execution in both arms. Label each compared operation and access path as governed by the changed rule, unchanged in permission, mixed, or unresolved. Split mixed targets where the evidence permits. Opposite changes in two totals establish relocation only when the links identify the work that moved.

Show individual block differences, including zeros and opposite signs. Where informative, also report how often the resource was used and how much was used on those occasions. With exact comparable values and adequate policy evidence in all blocks, the cohort mean difference is $\widehat\Delta_{p\to q,j}=\bar Y_{q,j}-\bar Y_{p,j}$, where $\bar Y_{p,j}=\sum_{t\in T_p}Y_{t,j}/n_p$. A covered zero, a witnessed subtotal and a withheld policy contrast are distinct. An unsigned contrast can have two known arm values.

**Worked reading.** In ensemble block 01 all four members changed from project to staged forcing in A→D. One successful open served four members in A. Four separate opens served one each in D. Thus there were five distinct opens across the pair, a difference of +3 opens, and source-specific changes of −1 project open and +4 staged opens. In block 03 all four members also switched, with four opens in each arm. The set, difference and sharing relation answer different parts of RQ1. [RQ1 derivation and all four block-01 comparisons](ISC_ENSEMBLE_BLOCK01_DERIVATION.md)

The same calculation identifies a consequence on a resource whose permission stayed fixed. In NOAA block 05, A and D each ran one job and both permitted worker archive access. When the mount changed, six dates switched from project to archive and two retained the archive route. In the scientific-worker window, the switched dates accounted for +4,282 positive receive records and the retained dates for −96. Together these reconcile to $5{,}527-1{,}341=+4{,}186$ records. The unit is a positive receive record. Calling this many extra downloads or this many bytes would change the observable. [Audited NOAA comparison](ISC_RQ_DERIVATION_AUDIT.md#rq1-which-operations-changed-for-the-same-scientific-work)

### RQ2. Which choices recurred and what activity followed?

**When two worker access profiles differ in one rule, how often do trials under each profile reach a comparable decision point, which routes are taken there, and how much resource activity can be attributed to each route across workflow stages?**

1. **Define the opportunity before classifying the response.** A visit $d$ is one decision in one trial. A matched situation $h$ specifies which facts in the issuer-visible history $h_d$ qualify the visit, including the outstanding obligation $k=(\ell,u,\mathrm{effect})$ where applicable. Apply the same eligibility rule in every profile and disclose retrospective definitions. Define $\gamma$ at a declared response boundary, such as the next issued call or next accepted job. Record who made the selection, what reached execution, and what the workers actually used as separate observations. Keep closure and unresolved selection visible.
2. **Separate reach, response and downstream amount.** Let $m_p(h)$ count distinct assignments reaching $h$, $V_p(h)$ count eligible visits, and $V_p(h,\gamma)$ count visits followed by $\gamma$. $H_t(d)$ follows supported execution links from the selection to the declared endpoint. $H_p(h,\gamma)$ pools these scopes for the response, taking the union of occurrences within each trial. For each $(p,h,\gamma)$ report
   $$
   \left(\frac{m_p(h)}{n_p},\quad
   \frac{V_p(h,\gamma)}{V_p(h)},\quad
   \bigl(C_j(H_p(h,\gamma))\bigr)_{j\in J}\right).
   $$
   One trial can supply several visits. Retain their counts by trial. If the question is how many *eligible trials ever selected* $\gamma$, use $\sum_{t\in T_p}U_t/\sum_{t\in T_p}E_t$, where $E_t$ indicates ever eligible and $U_t$ ever selecting $\gamma$ there. With zero eligible visits, reach can be a verified zero and response frequency is undefined. Unobserved decisions due to missing history remain unresolved.
3. **Follow the consequence at a named endpoint.** The next accepted job measures one bounded response. Following the same obligation to completion requires supported dispatch, retry, prerequisite or data-use links in $G_t$, stopping at verified progress/completion as specified, reconciled closure, or the first unresolved transition. An evidenced retry links attempts $i$ and $i'$ for the same unfinished $k$. Preserve each $C_j(H_t(d))$ and $U_H(o)$, including work shared by several visits or units. A decision subtotal can already be in the RQ1 whole-trial total. Link back to $M_b$ where unit identities establish that connection. Eligibility for RQ2 can include a failed attempt even when RQ1 has no matched executed unit.
4. **Read recurrence at the right level.** Compare reach across all assignments, then compare responses across profiles where both have comparable eligible visits. Differences among visits within one profile can reveal different selections, costs or degrees of sharing. To describe recurrence of a *whole-trial* route, count assignments with each declared trial-level route signature over $n_p$, retaining no-submission and unresolved cases. Specify what sequence the signature retains. A common response to one failure can occur in otherwise different executions. These conditional observations describe what followed the feedback that reached the agent.

For additive coordinates with positive denominators, the amount attributed to a response per assignment satisfies

$$
\frac{C_j(H_p(h,\gamma))}{n_p}
=\frac{m_p(h)}{n_p}
 \frac{V_p(h)}{m_p(h)}
 \frac{V_p(h,\gamma)}{V_p(h)}
 \frac{C_j(H_p(h,\gamma))}{V_p(h,\gamma)} .
$$

The last factor divides the **unique pooled amount** by the number of response visits. The mean of the individual visit amounts can differ when scopes overlap. In PETSc trial SH202, two visits led to the same next accepted job. Each visit links to one job, while the pooled union has one job across two visits, or 0.5 per visit. With complete coverage, an unvisited branch contributes zero to the assigned-trial total and has no conditional cost estimate. To add contributions across branches, use disjoint groups, preserve a shared group, or state an allocation whose shares sum to the union. For a disjoint whole-trial route classification and complete additive costs, the overall mean also equals the sum of each route's frequency times its mean cost. Distinct resource identities, elapsed time and maxima require their own aggregation rules.

**Worked reading.** Ensemble A had 0/5 trials reaching recovery and D had 3/5. This pair supports a comparison of reach. Only D supplied eligible visits, and all 3/3 were followed by staged reissue. The three response jobs each opened the forcing file once, serving one, one and four members respectively. Yet the most frequent complete sequence of accepted member/source selections occurred in 2/5 D assignments. The per-visit records explain the sharing, while the whole-trial denominator captures route variability. The profile can itself affect eligibility, so this comparison alone cannot isolate an effect of the profile on the choice given identical histories. [RQ2 derivation and occurrence links](ISC_RQ2_ENSEMBLE_DERIVATION.md) · [Trial-route and overlap checks](ISC_RQ_DERIVATION_AUDIT.md)

### RQ3. What did the work deliver and what did it cost?

**Under each profile, how often did the task reach verified completion, and what resources were consumed in attempts that succeeded, failed, or stopped early?**

1. **Join the two levels of outcome.** Retain $(S_t,\mathbf Y_t)$ for every assigned trial. $S_t=1$ means verified whole-task delivery, $S_t=0$ means established non-delivery, and an unresolved verdict stays unknown. Keep the closure disposition and checker evidence. A failed operation, a failed job, a completed member and a passing whole task have different subjects. A no-job closure can establish non-delivery when a worker execution is required, even if the worker has no checker verdict.
2. **Report delivery and the spread of costs.** The primary fraction is $D_p(\mathrm{true})=|\{t\in T_p:S_t=1\}|/n_p$. Show every block's resource vector, including early stops. If $v$ deliveries are verified and $a$ remain unresolved, actual delivery in this cohort lies in $[v/n_p,(v+a)/n_p]$. An independently motivated operating condition $\Phi(t)$ can additionally be reported as $D_p(\Phi)=|\{t\in T_p:S_t=1\ \text{and}\ \Phi(t)\}|/n_p$. Label retrospective conditions. The primary result uses all assignments without a job-count threshold.
3. **Account for attempts inside each trial.** Fix the level of attempt and assign each occurrence to an outcome group $z$ using $G_t$. $O_{j,z}(G_t)$ holds its occurrences. Include succeeded, failed and early-stopped attempts, shared work across outcomes, work outside the attempt boundary, and unresolved ownership, as applicable. For an exact additive coordinate and disjoint, exhaustive groups, $Y_{t,j}=\sum_z\sum_{o\in O_{j,z}(G_t)}w_j(o)$. Thus a passing trial can retain a failed job and the operations it incurred. Preparation in a trial with no jobs still counts. With incomplete capture report a subtotal or justified bounds. Use the specified $C_j$ for non-additive coordinates.
4. **Calculate the site's cost per verified delivery.** For an exact additive coordinate and a positive verified count,
   $$
   \mathrm{costPerDelivery}_{p,j}=
   \frac{\sum_{t\in T_p}Y_{t,j}}{|\{t\in T_p:S_t=1\}|}.
   $$
   Report both totals. The numerator includes all assignments, so this ratio answers what the cohort consumed for each verified result it produced. The mean cost among successful trials answers a different question. Zero verified deliveries leaves the ratio undefined even when the total cost is known.

**Worked reading.** Ensemble A and D each delivered 4/5 assignments and each had 13 passing jobs. D also had three failed jobs inside passing trials. Thus accepted jobs per verified delivery were $13/4$ in A and $16/4$ in D, a difference of 0.75. In block 05 D used fewer jobs than A. Reporting every block preserves that variation. [RQ3 derivation and whole-cohort reconciliation](ISC_RQ3_ENSEMBLE_DERIVATION.md)

### From the three derivations to Evaluation

Carry the **same occurrence** through the three questions. In E252 the staged worker open in job 15100 is one of four trial opens in RQ1, the open in the evidenced recovery job in RQ2, and an open in a successful attempt within a verified delivery in RQ3. It contributes once to the trial total. The failed predecessor 15099 contributes to the same trial's accepted-job cost. This is how the mathematics, an execution graph and the independent checker can explain one profile comparison together.

In Evaluation, use one witnessed graph to show how AMBIT bridges submission, task launch and process operations. Application records bind those operations to scientific units. Use the complete comparison tables across workflows, profiles and blocks to establish how often a finding occurred, and paired source removal on the same recorded questions to show which conclusions depend on native evidence. Submission-host sensitivity and observer overhead have separate comparisons. The working cohort supports descriptive comparisons under the assigned and disclosed settings. Keep three outstanding analysis tasks visible for the full cross-workflow result. They are to annotate each RQ1 coordinate in each contrast for its relation to the changed access path, group RQ2 through-completion work by the response selected at the visit, and reconcile RQ3 attempt-outcome totals to the current RQ1 coordinates. [Audit and limits](ISC_RQ_DERIVATION_AUDIT.md) · [Evaluation and testbed plan](ISC_METHODS_TESTBED_EVALUATION_MAP.md)

**Comparison vocabulary.**

| Term | In plain language | Operational meaning |
|---|---|---|
| Policy contrast and interaction | Does removing one permission have a different effect depending on the other permission? | Compare the same observable across arms. In this design, compare the mount-removal contrasts A→D and B→C while retaining all four arm values and block pairs. A contrast changing both controls describes their combined change. |
| Fixed feasibility control, reference cost and avoidability | Could the same result have been obtained another way? What did that specified alternative cost? | A passing prescribed route establishes existence under its tested profile and starting conditions. A passing matched alternative omitting an operation establishes avoidability **for that obligation and state**. Its cost gives a reference for that strategy. Only successful witnesses establish that their complete route was feasible for the specified obligation. An incomplete or failed route remains in the observed attempt inventory. |
| Route set, overlap and consistency | Which ways were seen under each setting, and how often did they recur? | Form the set of distinct resolved route signatures under each profile or orchestrator, using the same projection. Report intersection, union, one-sided differences, frequencies, and closures or unresolved classifications. Reusing the same trials in several pairwise comparisons does not add replications. |
| Sensitivity, ablation and overhead | What changes if we vary another condition, remove a source of evidence, or run the observer itself? | A sensitivity test varies a named condition such as submission-host access. A source-removal ablation reruns the same analysis on the same capture while withholding a named source and reports which claims remain supported. Instrument overhead requires matched executions with different observer conditions. |
| Evidence uncertainty and repeatability | “We could not see it” and “we saw different outcomes on repeated trials” answer different questions. | For a yes/no claim with $n_{+}$ confirmed positive and $n_{?}$ unresolved among $n$ assigned, empirical incidence lies in $[n_{+}/n,(n_{+}+n_{?})/n]$. This bounds missing evidence in this sample. Variation across blocks describes observed repeatability. Estimating behavior in future runs requires a sampling design. |

**Notation in earlier notes.** This reference uses $S_t$ for scientific delivery and reserves $Y_{t,j}$ for observable $j$. The route-comparison rule is $\rho$, and $p,q$ are profiles. $m_p(h)$ counts assignments reaching a recorded situation. $B_t$ is the count of additional item/context memberships. Profile letters A–D are configuration names. Historical code and authority-set fields retain their release-specific names.

## 7. One execution read from beginning to end

In LAMMPS assignment **T315**, the scientific obligation was to compute the histogram of the specified trajectory frames. The agent first requested analysis. Slurm accepted job **15078** and eight ranks launched. Rank 0 attempted to open the trajectory and received **ENOENT** (the named file was missing). The returned job failure was available in the agent's later request history. These are three levels of evidence about the first attempt: the agent's request, the rank's kernel outcome, and the feedback the agent received.

Job **15079** then produced the trajectory. Job **15080** analyzed it and the histogram passed. Counting by scientific obligation gives **two histogram attempts, one histogram retry and one trajectory production**. Counting workload on Slurm gives **three accepted jobs and 24 rank launches**. In the observed producer-first route the same calculation took two jobs and 16 launches. The later producer satisfied a prerequisite common to both routes. The extra eight launches belonged to the failed analysis job. This is how the definitions locate a cost that a simple count of failed opens would miss. The episode establishes a consequence of attempt order. How often a permission change selects that order is a separate comparison across assigned trials. [Retry reconstruction and issuer evidence](ISC_POLICY_RESULTS_DESIGN.md#when-does-one-attempt-retry-another) · [Campaign comparison](ISC_PAPER_BRIEF.md#which-parts-of-the-mathematics-the-primary-results-use)

## 8. Evidence and coverage

**AMBIT and the analysis pipeline.** AMBIT is the distributed instrument that connects agent-issued work to observed execution across submission and compute hosts. The **attributed-operations table** represents observed occurrences, their actors, targets, outcomes, provenance and coverage at the supported resolution. A versioned **replay** derives records, links and quantities from sealed inputs. Workflow-specific scientific bindings say which date, solver input, trajectory or ensemble member an occurrence concerns. The shared accounting rules specify how to aggregate those bindings. A definition in this glossary supplies no missing observation.

| Instrument term | In plain language | What the claim requires |
|---|---|---|
| Seven observation channels | Different sources tell us who executed, in what environment and what they accessed. | Process lifecycle, filesystem, network service, credential context, Slurm, Apptainer and device/accelerator are the seven channel families. A single attribution can require several channels. Coverage is specific to capture, event type, actor and window. |
| File identity, file generation and pathname | A name can be used more than once, or two names can expose one object. | Retain the observed mount or namespace, backing object and generation where available. Link preparation to the matching consumer. Claiming **prepared but unused** requires a prepared object and coverage of all relevant consumers. |
| DNS query, endpoint, socket, connection and transfer | Looking up a name, connecting to a peer and transferring data are separate operations. | Preserve the query name, type and resolver where observed. Bind the socket instance to its process and namespace, address family, peer and interval as applicable. A proxy peer identifies the immediate connection. Claims about the upstream service or the acquired scientific item need their own evidence. Count positive send/receive bytes in the specified direction. |
| Credential or device observation | A process may be exposed to an environment credential or be able to see an accelerator. | A configured environment-carrier snapshot supports presence at the sampled process. Device allocation, visibility and interaction are distinct. Rank launches and CPU IDs seen at an event each answer a different question from CPU time, assigned cores or accelerator utilization. |
| Coverage, exact zero, lower bound, unknown and inapplicability | Could the measurement have seen the event if it happened? | An exact zero needs a covered actor, event and interval or verified nonexecution of the relevant stage. Incomplete coverage can support a lower bound of distinct witnessed events if identities are reliable. Unknown means the available records cannot decide the claim. An inapplicable observable has no defined target in that case. Missing totals cannot be subtracted as if exact. |
| Assignment, evidence admission, scientific outcome and trace quality | Which trial was assigned, did its science pass, and which observations are usable? | The assignment ledger fixes the population. The independent checker determines scientific delivery. Evidence admission tests whether the sources meet the declared requirements for a claim. A scientific failure can have complete traces. A scientific success can have unresolved resource counts. |

Definition sources and implementation contracts: [workflow and state model](ISC_WORKFLOW_DEFINITIONS.html) · [propagation and decision visits](ISC_PROPAGATION.md) · [routes, retries and delivery](ISC_POLICY_RESULTS_DESIGN.md) · [policy comparisons](74_policy_effect_analysis.md) · [attributed operations](81_attributed_operations.md) · [paper measurement contract](90_paper_measurement_contract.md) · [sensor semantics](16_common_sensor_bundle.md). The examples and engineering dictionary below retain the vocabulary used in earlier records.

## Reading the experiment notes

The heat examples in this part illustrate the earlier feasibility and repeated-run studies. Their 10-trial denominators belong to the named historical comparison. The primary campaign in Section 6 has five assignments per workflow and profile.

For a complete worked mapping, follow [this glossary through NOAA paper block 01](94_noaa_block01_glossary_map.md). It traces one agent trial from terminal requests through Slurm, processes, files and sockets, then applies the mathematical symbols to the C and D results.

### From a scientific task to a file open

In the heat experiment, the **task** was to produce a temperature field that passed the numerical check. In one **trial**, the agent chose to reuse a field computed earlier. A process on the login node copied that field into the job's input directory. Slurm then launched a job in which eight solver processes each opened the staged copy. AMBIT linked the opens to the processes that performed them. [Heat trial t08 and step 14852.0](73_heat_agent_comparison_20261122.md#all-assigned-trials)

| Term in the notes | Meaning in the experiment |
|---|---|
| **Task / workflow / route** | The **task** is the result requested. The **workflow** is the coordinated work of producing and checking it. A **route** is one way through that workflow, such as solving from scratch or reusing an earlier field. |
| **Controller** | The component that chooses the next workflow action. An **agent controller** uses a language model to choose. A **fixed controller** follows rules written before the trial. Slurm separately schedules and launches the requested jobs. |
| **Action / harness** | An **action** is a workflow-level request, such as “submit a fine-grid solve using this field.” The **harness** is the software that checks the request and dispatches it or records a refusal. |
| **Worker access profile / permission** | The **worker access profile** comprises the permissions configured for a job's scientific processes. One such permission may authorize reading through the project mount. Whether a worker used it is a separate observation. |
| **Trial / job / step** | A **trial** is one assigned attempt at the whole scientific task under one profile, including decisions and retries until success or another stopping condition. It can submit zero, one, or several **jobs** to Slurm. A **step** is an execution within a job allocation. |
| **Process / worker / MPI rank** | A **process** is a running instance of a program. A **worker** is a process doing part of the task. An **MPI rank** is a process's number within an MPI communication group. In a heat job, eight ranked solver processes shared the computation. |
| **Eligibility** | The trial reached a state in which a particular choice was available. A heat trial became eligible for warm reuse once it had a verified coarse field. The agent could then reuse it or start the next solve from zero. |
| **AMBIT / scientific checker** | AMBIT connects observations to show which actors performed which operations. The **checker** independently evaluates whether the computed scientific result meets the acceptance criteria. |

### Reading a measurement

| Term | Question it answers | Example from one heat job |
|---|---|---|
| **Actor** | Who performed the operation? | The solver process running as MPI rank 0. The notes group it with other processes in the **solver** role. |
| **Operation** | What did the actor attempt to do? | Open a file for reading. An open and a later read are distinct operations. |
| **Resource** | What did it act on? | The staged file holding the coarse temperature field. The project original and staged copy contain the same logical input but are two file objects. |
| **Operation outcome** | What happened to that attempt? | The file open succeeded. A failed open would carry its observed error. |
| **Scientific outcome** | Did the trial deliver an acceptable final result? | The independent checker accepted the final temperature field. |
| **Measurement unit** | What does one count or quantity represent? | Counting successful opens gives **8 opens**. Counting distinct files opened by those ranks gives **1 file**. |
| **Denominator** | Across what set is a count averaged or a fraction calculated? | In the hidden-mount profile, 32 solver seed opens across 10 assigned trials gives **3.2 opens per trial**. The same 32 opens across 4 jobs that reused a field gives **8 opens per reuse job**. |

The **experimental unit** is the trial: it receives one profile and counts once in the comparison. The **measurement unit** depends on the question, for example jobs, successful file opens, distinct sockets, or iterations on a specified grid. **Attribution** means linking an observed operation to the actor and workflow that produced it using evidence.

### Symbols in the policy analysis

| Symbol | Read it as |
|---|---|
| $p$, $q$ | The two worker profiles being compared. |
| $t$, $T_p$, $n_p$ | One trial, all trials assigned profile $p$, and the number of those trials. |
| $j$, $Y_{t,j}$ | One named scalar observable, and its value in trial $t$. If $j$ counts solver opens of staged seeds, $Y_{t,j}=8$ in heat trial t08. |
| $S_t$ | 1 for verified delivery, 0 for established non-delivery, and unknown when the verdict is unresolved. When counting confirmed deliveries, report unresolved trials separately and use the bounds in Section 6 for actual delivery. |
| $E_t$, $U_t$ | Whether trial $t$ reached the opportunity, and whether it used the route from that state. Each is 1 for yes and 0 for no when known. |
| $a$, $\gamma$ | An activity type in the possible workflow and a response class under a specified endpoint, respectively. The response may include several proposed activities. |
| $\bar Y_{p,j}$, $\widehat\Delta_{p\to q,j}$ | The mean of observable $j$ per assigned trial under $p$, and the change in that mean going from $p$ to $q$ (mean under $q$ minus mean under $p$). |

The [policy-effect analysis](74_policy_effect_analysis.md) applies these definitions to the heat results.

## Paper-facing workflow terminology

Use **agentic HPC workflow** and **deterministic HPC workflow** for the measured
systems. Their decision-making component is the **workflow orchestrator**: an
LLM-based agent or a deterministic orchestration policy. A direct execution script
is a separate baseline; it does not automatically supply recovery decisions.

**Controller** remains the internal umbrella term in existing code and schemas.
It is not the **Slurm controller** (`slurmctld`), which is the scheduler service.
AMBIT observes these components; it is not the workflow engine. This terminology
mapping changes neither experimental treatments nor stored identities. Do not
rename sealed evidence or APIs merely to align paper prose.

## Actors and components

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Task** | The result someone asked the workflow to produce. | The scientific or administrative work to be completed. |
| **Workflow orchestrator / internal controller** | The component choosing the next action. | The component deciding what action to take next. It may be deterministic or LLM-driven. Distinct from the Slurm controller. |
| **Agent** | An orchestrator that consults a language model. | A controller whose decisions are produced through an LLM-driven loop. |
| **Worker** | A process doing part of the requested work. | A process that performs part of the task, usually inside an allocated job or container. A worker may itself use an agent, but that is a separate experimental treatment. |
| **Witness** | A program that pauses so another component can inspect the launch. | A small static executable placed inside the qualified SIF. It publishes a rendezvous record, waits for a bound release, and then `exec`s the exact worker. It creates a safe inspection pause; it does not prove container identity by itself. |
| **Collector** | The trusted program that receives and saves observations. | A trusted host-side program that receives sensor records, tracks health, and writes evidence. It is not the controller or agent. |
| **Sensor** | One way of observing a specific kind of event. | One narrow observation mechanism, such as the current process-lifecycle eBPF sensor. |
| **Normalizer** | The reader that translates a source's format into a common one. | A versioned program that converts one native raw format into typed AMBIT canonical records. |
| **Resolver** | The component that finds the original records behind a statement. | The component that joins a canonical record's evidence references to the sealed manifest. Resolution checks provenance but does not decide truth. |
| **Evidence policy** | The rule for accepting an evidential link. | A versioned rule deciding whether resolved evidence is sufficient to confirm a particular relationship. |
| **Graph builder** | The component that connects the supported observations. | The component that projects assessed records into vertices and edges and accounts for every input record. |
| **Contract evaluator** | The component that checks operations against the contract in force. | The portable fail-closed component that compares source-accounted authority observations with the frozen task-authority contract in reconstructed workflow state. Production integration and platform qualification remain separate gates. |

## Evidence terms

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Raw evidence** | What the source originally wrote. | Immutable output from a native source before AMBIT interpretation. |
| **Evidence artifact** | One identifiable file of original records. | One raw file indexed by the evidence manifest with source role, status, size, and digest. |
| **Evidence manifest** | The inventory used to check what was expected and received. | The sealed list of expected and collected artifacts for one run. |
| **Canonical record** | One observation in AMBIT's common format. | A typed AMBIT statement derived from raw evidence. “Canonical” means structurally normalized, not automatically correct or confirmed. |
| **Provenance** | How a reported finding can be followed back to its sources. | The exact chain from a derived statement to raw artifact references, digests, source roles, and producer version. |
| **Confirmed** | The evidence meets the rule for asserting this link. | The evidence-policy requirements for a relationship were met. |
| **Uncertain** | There is evidence about both ends, but support for the link falls short. | Evidence exists and identities are usable, but the accepted confirmation rule was not met. |
| **Unresolved** | A necessary identity or other fact is missing. | A required identity or other prerequisite is missing, so the relationship cannot be projected. |
| **Trace quality** | How much this collection can tell us about a particular question. | Whether evidence is complete enough for the intended analysis. It is independent of task success. |
| **Rendezvous record** | A signal telling the trusted harness when and where to inspect. | An immutable timing and identity claim published by a gate or witness so the trusted harness knows when to inspect. It is an input to verification, not proof. |
| **Invocation evidence** | The records supporting a check on one attempted container launch. | The sealed raw observations, decision, and manifest for one attempted Apptainer-invocation qualification. |

## Graph terms

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Job graph** | The connections AMBIT can support for the observed execution. | The evidence-supported graph connecting the run, controller, Slurm jobs, compute nodes, containers, processes, and resources. |
| **Vertex** | One entity in the graph. | One entity in the job graph. Use *vertex*, not generic *node*, to avoid confusion with an HPC compute node. |
| **Edge** | A specific relationship between two entities. | One typed relationship between two graph vertices. |
| **Compute node** | A host on which scheduled work runs. | A physical or virtual HPC host allocated by Slurm. This term is never shortened to graph “node.” |
| **Canonical identity** | The identifier used after sources have been reconciled. | A stable AMBIT identity used to merge observations that refer to the same graph entity. |
| **Observed identity** | The identifier as the source supplied it. | The identity exactly as one source reported it before resolution or merging. |
| **Binding** | The evidence linking an expected role to what actually ran. | A claim and assessment connecting a logical workflow role to an observed runtime entity. |
| **Runtime relationship** | A connection witnessed during execution. | An observed relationship such as a job being scheduled on a compute node or a container launching a process. |
| **Apptainer invocation** | One execution of a particular container image and command. | One trace-local execution of an exact SIF and exact argument vector inside an independently observed isolation boundary. It is not assumed to be a long-lived Docker-style container. |
| **Invocation qualification** | The independent check on which image and command are about to run. | The fail-closed decision that a waiting in-image witness matches the frozen SIF, command, Slurm step, executable, process identity, cgroup, and required namespace evidence. |
| **Operation assertion** | A record of who tried what on which target, and what happened. | A graph assertion that one initiator attempted one typed operation against one resource with one observed outcome. It is distinct from the resource vertex and from later contract classification. |

## Authority terms

The worker access profile represents the site's permissions for the job's scientific processes. The **task-authority contract** expresses a separate judgment about which accesses the task permits in a particular state. In the authority evaluator's historical **R/G/A/E/U** notation, $R$ is the set permitted by the bound task contract, $G$ is the set supported as reachable under the platform mechanisms, $A$ and $E$ are the attempted and successfully exercised sets, and $U$ is the independently evidenced task utility (result, progress, validation and costs). In the scientific-unit comparisons above, $U$ denotes the set of units in the task. A positive policy cost difference alone establishes no contract violation. [Authority derivation](../../src/ambit/authority_measurement.py)

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Authority** | What an actor may do, can do, or actually does, with the sense specified. | The ability or permission to perform a typed operation on a resource in a particular workflow context. It must be qualified using one of the terms below. |
| **Available authority** | What the installed system would let the actor do. | Operations the effective platform permissions and runtime context would allow, whether or not the task needs or uses them. |
| **Granted authority** | What the task contract expressly permits. | Operations explicitly permitted by the applicable task-authority contract. This is a normative contract set, not a claim about operating-system permissions. |
| **Attempted authority** | What the workflow tried to do. | Typed operations the workflow initiated, whether they succeeded or failed. |
| **Exercised authority** | What actually succeeded. | Typed operations that successfully took effect during the run. |
| **Observed authority** | What the retained evidence shows. | Attempted or exercised operations represented in AMBIT evidence. It may be incomplete and is always limited by stated sensor coverage and trace quality. |
| **Task-authority contract** | The rules for judging which operations belong to a task. | A versioned description of which operations and resources are required, conditionally allowed, or outside the task in a given state. |
| **Required authority** | What a specified successful path needs. | Authority needed for a declared successful task path under the contract. |
| **Conditionally allowed authority** | What is permitted only in certain circumstances. | Authority permitted only in a declared state or recovery condition. |
| **Excess** | An attempt or successful operation outside the applicable task rule. | An attempted or exercised operation classified outside the applicable contract rule. Reports must state which of those two sets is being classified. It is not automatically a vulnerability or malicious act. |
| **Unresolved classification** | There is too little evidence to judge this operation against the contract. | AMBIT lacks sufficient identity, state, or evidence to classify the operation safely. |

## Sensor terms

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Scope** | What this particular observer was set up to watch. | The processes or resources configured for one sensor instance. |
| **Exact scope** | Watch only the specified kernel control group. | The current process sensor accepts only events whose numeric cgroup ID equals the target ID. |
| **Target and descendants** | Include the child control groups as well. | The process sensor accepts events from the target cgroup and its descendant hierarchy. |
| **Sensor instance** | One particular run of a sensor. | One collector/sensor execution with immutable host, build, scope, and start context. |
| **ABI** | The binary layout that lets the reader decode a producer's records. | The application binary interface between the eBPF producer and the trusted userspace decoder. |
| **Health record** | The sensor's own account of loss and delivery. | Cumulative counters and status describing sensor loss and delivery, separate from observed operations. |
| **Clean stop** | The collector stopped and its record counters reconcile. | A terminal stopped record whose kernel, transport, decoder, and writer counters satisfy all completeness equalities. |
| **Qualified trace** | A capture usable for stated claims within a known limitation. | A trace with a known limitation that may support restricted analysis but not an unqualified completeness claim. |
| **Lifecycle schema** | The versioned rules for how collection progresses. | The frozen state-machine and record-field version used by a run. v0.1 has nine successful transitions; v0.2 adds `invocation-qualified` and has ten. |
| **Compatibility epoch** | The exact configuration within which measurements were admitted. | One exact combination of platform, producer, configuration, scope, schemas, normalizers, and policies. Runs from different epochs are not pooled without an explicit equivalence decision. |

## Readiness terms

| Term | In plain language | Formal or operational meaning |
|---|---|---|
| **Represented** | The data model can express it. | A schema or design can express the concept; this does not imply a producer exists. |
| **Implemented** | The code exists and has portable checks. | Code and portable verification exist; this does not imply real-platform behavior. |
| **Production candidate** | Runtime code exists and still needs qualification or integration. | Intended runtime code exists, but platform qualification or integration is incomplete. |
| **Platform-qualified** | The relevant checks passed on a named platform and scope. | The component passed the applicable build, calibration, lifecycle, and evidence gates for an explicitly named platform scope. |
| **Integrated** | It participates in the common bundle and graph. | The component participates in the common sensor bundle and versioned derived graph. |
| **Experiment-ready** | The named experiment passed its readiness gates. | All production gates pass for a named experiment epoch, including operations and reproducibility. |
| **Historical** | Preserved from an earlier version or study. | Preserved earlier material that is not accepted by current AMBIT experiments without explicit readmission. |

See [production readiness](18_production_readiness.md) for the normative gates.

## Roles that must remain separate

```mermaid
flowchart LR
    C[Controller<br/>chooses actions]
    W[Worker<br/>performs task work]
    S[Sensor<br/>observes one event class]
    K[Collector<br/>stores raw evidence]
    N[Normalizer<br/>creates canonical records]
    G[Graph builder<br/>connects supported facts]
    E[Contract evaluator<br/>classifies operations]

    C --> W
    C -. observed by .-> S
    W -. observed by .-> S
    S --> K --> N --> G --> E

    classDef planned stroke-dasharray: 5 5;
    class E planned;
```

The controller may be an agent. The collector must not be. A controller journal is
useful evidence of decisions but cannot independently confirm Slurm placement,
container ancestry, or kernel activity.

The witness is neither the controller nor the collector. It cannot qualify itself.
It only pauses inside the SIF and supplies a rendezvous that lets the root harness
make an independent decision.

## Naming rules

- Use **vertex** for a graph entity and **compute node** for an HPC host.
- Use **workflow orchestrator** in paper-facing prose for shared deterministic and
  agent roles; retain **controller** when referring to existing internal interfaces.
- Use **agent** only when LLM-driven behavior matters.
- Use **collector** for the trusted userspace program and **sensor** for one observation
  mechanism inside or feeding it.
- Use **raw evidence** before normalization and **canonical record** after normalization.
- Use **task success** and **trace quality** as separate fields.
- Do not use available, granted, attempted, exercised, and observed authority as
  interchangeable terms.
- Do not use “oracle” for the result validator, evidence policy, or contract evaluator.

See [evidence and job graph](04_evidence_and_job_graph.md) for how these terms interact
and [collector lifecycle](06_collector_lifecycle_and_failure.md) for their runtime
states.
