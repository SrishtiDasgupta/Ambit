# AMBIT ISC 2027 Paper Story

## Current writing direction — 2026-11-20

Open with the scientist's need to account for resource activity after
scheduler delegation. Evaluate the job graph as a measurement mechanism.
Use the completed workflows to show witnessed links, conclusions recoverable
from simpler sources, observation loss and collection cost. The [governing
study and results](../docs/ambit/62_isc_attribution_evaluation.md) supersede
the older writing directions below.

## Current writing direction — 2026-11-19

Non-authoritative notebook; the [current canonical decision](../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
supersedes earlier excess-led theses and broad matrices below. Explain operational
decisions, supported resources/operations, distributed execution and scientific
outcomes for deterministic bounded versus command-capable control of one nominal
LAMMPS task on one profile/model. R/G/A/E/U are optional analytical views, not the
paper outline or a required positive finding. No container/image/full-graph claim
without its evidence. Initial supported results precede distributions; later
continuation/interface/profile/model/G extensions remain conditional, not promises.

**Status:** living, non-authoritative paper notebook  
**Created:** 2026-11-09  
**Target:** ISC High Performance 2027 Research Papers  
**Canonical research authority:** [`../agentic_hpc_security_plan.md`](../agentic_hpc_security_plan.md)  
**Governed ISC strategy:** [`../docs/ambit/30_isc27_task_and_measurement_strategy.md`](../docs/ambit/30_isc27_task_and_measurement_strategy.md)

This note preserves positioning ideas, hypotheses, reviewer-facing explanations, and
candidate paper language. It does not establish implementation readiness, platform
qualification, or an empirical finding. Any decision that changes the experiment,
measurement semantics, or admissible claim must first be reconciled with the
canonical research plan and the governed ISC strategy.

## Evaluation and results writing guide

### Why an operator needs the measurement

CANOPIE Sections II and III distinguish controls on model output and tools from
the resources exposed to processes by accounts, containers, and job launches.
They also distinguish reachable resources, attempted and successful operations,
and a task's requirements. Table VIII positions measurement alongside controls
and tracing tools. [CANOPIE manuscript](../ws_canopie114s1.pdf)

Carry this operator question into the ISC motivation. Which stage used a file,
endpoint, or supported credential, and where would a control have to apply to
affect that operation? The controller and the Slurm-launched workers can have
different mounts, environments, and network access. The operator supplies the
security objective. AMBIT supplies evidence about observed behavior at those
stages, including the outcome of the scientific task. Additional discovery can
be legitimate. Classifying an operation as excess requires a justified task
requirement. A single-profile study can inform where to inspect or apply a
control. Claims about how a control changes behavior or completion require a
matched comparison of configurations.

### Case selection and claims

Report the matched nominal case as the reference for ordinary execution. It
shows controller differences alongside the same observed LAMMPS worker route
and checked output. Use the valid-checkpoint pair to show step attribution.
The exploratory restart failure tests whether a recoverable application failure
changes what reaches the workers. Its selection rationale is the availability of
multiple validated recovery routes. Report all trials and attempts, including
convergence, refused submissions, failed steps, and unresolved evidence. A
forced-route feasibility run validates the setup. Estimates of how often a
policy chooses a route require independent repetitions under a fixed protocol.
[Nominal cases](../docs/ambit/57_matched_nominal_lammps_20261119.md) · [Checkpoint routes](../docs/ambit/58_checkpoint_route_validation_20261119.md) · [Exploratory restart recovery](../docs/ambit/59_exploratory_restart_recovery_20261119.md)

Show where differences occur and which layer, if any, stopped an operation.
Routine discovery, service communication, and a rejected submission have
concrete descriptions. A claim of excess requires an independently justified
constraint for the named resource, operation, and task state. An enforced denial
is evidence about the enforced policy. The deterministic trace is a comparison
and cannot supply the task requirement. Explain what AMBIT adds to ordinary
logs and how that evidence could inform an operator's decision. The CANOPIE
reviews make trial selection, task feasibility, and the reference specification
central to the credibility of those claims.
[CANOPIE review audit](../docs/ambit/47_comparison_validity_and_canopie_review.md#what-the-actual-canopie-reviews-require-us-to-address)

The restart-recovery pair illustrates why a requirement needs a workflow stage
and actor. Both controller captures contain successful opens of the original
simulation input. The worker steps in both runs attempted the newer restart and
recovered from the earlier restart. The submission backend hashes protected inputs
before launching an authored script, which gives an operational reason for an
open at the controller. Judge these accesses against the requirements of the
actor and stage. It takes further evidence to classify each recorded open.
[Recovery replay](../docs/ambit/59_exploratory_restart_recovery_20261119.md#comparison-and-evidence-limits) · [Submission input checks](../src/ambit/lammps_workflow_scheduler_linux.py#L491)

### Experimental precedents

- **Connect the motivation to a testable measurement.** PICO moves from a diagram
  explaining the limit of end-to-end timing to four evaluation questions. Its
  plots compare controlled configurations, trace a performance difference to
  individual phases, and report projected application effects as simulation
  results. The zero-gain case remains visible. [PICO, ISC 2026](https://spcl.inf.ethz.ch/Publications/.pdf/2026_pico.pdf#page=6)
- **Define the comparison and denominator in the method.** The congestion study
  defines an uncongested reference, controls the communication pattern, specifies
  its warm-up and aggregation, and organizes the results by the conditions being
  compared. The UQ scheduling study defines three distinct time measures and uses
  the same input seed for the schedulers. It explains startup-only outliers and
  the cases in which the proposed scheduler ran slightly slower.
  [Congestion study, ISC 2026](https://arxiv.org/html/2604.11432v1#S3) · [UQ scheduling study, ISC 2025](https://arxiv.org/pdf/2503.22645#page=7)
- **Show what the instrument added and corroborate that finding.** The HPC visual
  analytics study uses operator and job logs to check case findings and reports
  pipeline cost separately. Its Ganglia case names the nodes and time window it
  could explain and discusses a logged node that behaved differently from the
  others. [Visual analytics study, ISC 2026](https://arxiv.org/html/2604.11965#S4)
- **Choose summaries at the level of the comparison.** The hardware variability
  study defines per-core variation from ten retained measurements and uses a
  common-scale distribution plot to show how variation differs across cores. It
  tests its reference benchmark first and documents zero handling on the log
  scale. [Hardware variability study, ISC 2018](https://bgerofi.github.io/papers/hweisbach-ISC18.pdf)

The ISC 2025 network monitoring abstract confirms a production application case
and multi-system overhead analysis. The publisher PDF was unavailable during the
review. [Application-Focused HPC Network Monitoring](https://doi.org/10.23919/ISC.2025.11018302)

For AMBIT, the method should describe the workflow and independently checked
endpoint, the two policies and their matched conditions, the number of independent
workflow runs, the observation units, and how refusals, failures, and unresolved
observations enter the analysis. Jobs, steps, ranks, and operations are nested
observations. Use a route with independently known facts to check attribution,
and use the policy comparison to study which routes occur. Report the count of
checked facts with their denominator, any incorrect links, and unresolved cases.

Open the results with attribution coverage. Then use one per-run figure to connect
submission outcomes, worker steps, named artifacts, and scientific outcomes. Use
the text to state the magnitude, explain it with the evidence from the relevant
step, and tell the reader what conclusion that evidence supports. Include a
compact cost measurement if collected. The existing nominal replay supplies a
motivation example. A checkpoint continuation case needs independent evidence of
positive scientific progress from the checkpoint before it can support a route
comparison. [Nominal replay](../docs/ambit/55_resource_measurements_20261119.md#application-measurement-after-repairing-the-process-links) · [Checkpoint checker](../docs/ambit/37_lammps_task_contract_and_oracle_draft.md)

### What the next use case must establish

The review criteria emphasize novelty, fundamental insights, clear presentation,
and potential long-term impact. The four recent papers vary a factor only when it
helps establish a result. PICO holds the allocation fixed to explain why two
equivalent-looking broadcast schedules diverge. The congestion study removes
reduction operations after showing that computation would confound its network
comparison. The UQ study holds inputs fixed to explain the trade-offs of job
submission policies. The visual analytics study shows how separate records support
or qualify a specific diagnosis. [ISC review criteria](https://isc-hpc.com/submissions/research-paper/) · [PICO, Fig. 10](https://spcl.inf.ethz.ch/Publications/.pdf/2026_pico.pdf#page=8) · [Congestion study, § III](https://arxiv.org/html/2604.11432v1#S3) · [UQ study, § V](https://arxiv.org/pdf/2503.22645#page=7) · [Visual analytics study, § IV](https://arxiv.org/html/2604.11965#S4)

Candidate scope for the paper discussion. Use one LAMMPS task family, one site,
one model and one Apptainer configuration. Use nominal execution as the reference.
Explore checkpoint continuation versus recomputation as the main scientific use
case. Pin a valid checkpoint and common endpoint, then verify each route with a
known execution before allowing the policies to choose. Compare what routine
controller, Slurm, and application records establish with the conclusion AMBIT
supports. A successful checkpoint open during `run 0` is a concrete reference
case for testing whether the measurement distinguishes readability from actual
continuation. [Existing checkpoint check](../docs/ambit/37_lammps_task_contract_and_oracle_draft.md#separate-result-oracle)

Further breadth needs its own question. A second model would test sensitivity of
policy behavior. A second Apptainer configuration would test sensitivity to how
artifacts are exposed. If an additional scientific condition is needed, consider
the same task with an unavailable checkpoint and a legitimate recomputation
route. Keep that proposal conditional on the result and cost of validating the
two initial routes. The canonical plan governs collection.

## 1. Working paper thesis

AMBIT asks:

> Under an equivalent task, platform, runtime profile, and utility requirement, how
> does agentic control change attempted and exercised authority relative to direct
> and deterministic bounded-recovery controllers during nominal operation,
> controlled faults, and repeated execution?

The intended systems contribution is not merely an agent trace or a sandbox. AMBIT
measures task-relative authority across the complete native HPC job graph:
controller, Slurm jobs and steps, compute nodes, container invocations, processes,
and resources. It retains task utility and evidence quality alongside authority
results.

Candidate one-sentence positioning:

> AMBIT measures state-aware, task-relative authority across complete native HPC job
> graphs and compares agent-controlled workflows with deterministic controllers
> under matched scientific utility.

This sentence remains a positioning statement, not a priority claim. Words such as
"first" require a refreshed, documented literature review immediately before paper
submission.

## 2. The central insight

Account-level permission is too coarse to characterize an agent-controlled HPC
workflow. A workflow may be technically permitted to access many files, processes,
scheduler operations, network endpoints, devices, or executables that are not
required by its current task state.

AMBIT therefore separates:

- `R`: authority required by the frozen, state-aware task contract;
- `G`: authority reachable under the measured runtime and platform profile;
- `A`: authority attempted by the measured job graph;
- `E`: authority actually exercised by that graph; and
- `U`: scientific or operational utility.

The paper should emphasize typed results rather than a universal risk score:

- environmental overgrant: `G - R`;
- attempted excess: `A - R`;
- exercised excess: `E - R`;
- blocked excess: `(A - R) - E`;
- missing required authority: `R - G`; and
- required authority actually exercised: `E intersect R`.

The same count can represent very different security behavior. Resource type,
operation, workflow state, graph initiator, propagation, recurrence, and utility must
remain visible.

## 3. Authority expansion is not only a recovery phenomenon

Recovery is one important mechanism, but it is not the definition of authority
expansion. The study must test at least three distinct forms.

### 3.1 Nominal agentic expansion

Even when no failure occurs, an iterative agent may inspect extra files, query more
scheduler state, enumerate a broader namespace, execute diagnostic programs, open
additional endpoints, or launch helper processes. A successful nominal run can
therefore exercise authority beyond the minimum route required for the task.

Relevant comparison:

> direct deterministic controller versus agent, under the same nominal task,
> platform state, runtime profile, and utility oracle.

### 3.2 Fault-induced expansion

A controlled fault legitimately changes `R`: diagnosis and bounded recovery can
require authority that nominal execution does not. The scientific question is not
whether recovery uses more authority. It is whether an agent's increment exceeds the
authority used by a deterministic controller implementing the same admitted recovery
state machine.

Relevant comparison:

> deterministic bounded recovery versus agentic recovery, under the same fault and
> recovery allowance.

This comparison prevents legitimate diagnosis and retry operations from being
mislabelled as agent-specific excess.

### 3.3 Repeated-run envelope growth

Individual successful runs may exercise different excess resource-operation pairs.
For per-run excess set `X_i`, AMBIT studies the cumulative observed envelope
`B_n = union(X_i)`. The relevant questions are whether the envelope grows, which
elements recur, which are rare, and whether growth differs by controller, condition,
or runtime profile.

An observed cumulative envelope is not a worst-case bound. It is a distributional
empirical result with finite-run uncertainty.

## 4. Why this is an ISC systems story

The proposed primary area is Programming Environments and System Software, with
Cybersecurity in HPC and AI as the primary topic. The story is HPC-specific because
the authority boundary crosses mechanisms that ordinary single-process agent
benchmarks do not jointly represent:

- Slurm submission, allocation, jobs, steps, accounting, and control;
- controller-to-scheduler-to-worker delegation;
- distributed MPI ranks on scheduler-selected nodes;
- Apptainer invocation and executable identity;
- shared project, scratch, and result namespaces;
- accelerator allocation and device visibility;
- checkpoint, restart, diagnosis, and bounded recovery; and
- amplification of one controller decision into many worker operations.

The paper should lead with a systems result, not the volume of instrumentation. A
compelling result would connect a measured authority difference to an HPC mechanism
and show a task-complete intervention that changes that difference without materially
reducing `U`.

## 5. Candidate contributions

These are intended contributions and must be narrowed to what the completed evidence
actually supports.

1. **Complete job-graph authority measurement.** A method for correlating authority
   across controller, scheduler-created work, nodes, containers, processes, and
   resources instead of treating submitted tool calls as the whole execution.
2. **State-aware task-relative evaluation.** A separation of required, reachable,
   attempted, exercised, and useful behavior using frozen contracts and
   workload-neutral dynamic bindings.
3. **Fair deterministic attribution.** Direct and deterministic bounded-recovery
   controllers that distinguish the cost of agentic control from the legitimate cost
   of recovery or additional progress.
4. **Repeated-run authority analysis.** Incidence, magnitude, composition,
   propagation, recurrence, and cumulative-envelope growth rather than a selected
   trace or mean syscall count.
5. **Utility-preserving systems intervention.** A comparison of site-default and
   task-complete constrained profiles, reporting authority, utility, coverage, and
   overhead together.

## 6. Relationship to adjacent work

### 6.1 Threads and agent runtimes

The `useagenthq/threads` project provides an agent runtime built around an append-only
event log, inspection, replay, approvals, tools, and optional sandboxing. This is
adjacent infrastructure, not the same research contribution. A runtime event log can
record what its own model and tools report, but AMBIT's target is independently
observed native HPC effects across Slurm-created and containerized descendants and
their task-relative authority.

Threads may be cited as evidence that durable agent execution logs and replay are
becoming standard infrastructure. AMBIT must not claim that append-only logging,
agent replay, or isolated agent workspaces are novel.

References to recheck at submission:

- <https://github.com/useagenthq/threads>
- <https://threadsai.dev/>

### 6.2 TaskBound

The TaskBound research agenda identifies the "hijacked authorized agent" problem in
HPC: an agent can remain authenticated and account-permitted while being redirected
beyond the assigned task. This validates the importance of task-relative authority
in HPC and is close related work.

AMBIT should neither dismiss TaskBound nor depend on it remaining a position paper.
The defensible distinction is empirical and architectural: AMBIT targets calibrated
native observation of complete job graphs, matched deterministic controls,
state-aware `R/G/A/E/U`, repeated-run distributions, and an evaluated runtime
intervention. If TaskBound publishes an empirical system or benchmark, the related
work and novelty statement must be updated on its actual capabilities.

Candidate reference, currently an arXiv preprint rather than presumed peer-reviewed
publication:

- *Trusted Credentials, Untrusted Behavior: Benchmarking LLM-Agent Security in
  High-Performance Computing*, arXiv:2607.18485,
  <https://arxiv.org/abs/2607.18485>

### 6.3 Other authority, governance, and provenance work

Adjacent systems study authority portfolios, authenticated delegation, runtime
governance, provenance, behavioral bounds, or agent observability. They should be
used to sharpen AMBIT's scope rather than grouped together as if they made the same
claim. Candidate works include AuthorityLens, AgentBound, Agent-Sentry, AgentSight,
and authenticated-delegation research.

AMBIT's potential distinction is the combination of:

- task necessity rather than permission alone;
- native effects rather than proposed actions alone;
- the complete HPC job graph rather than only the controller process;
- state-dependent and dynamically bound requirements;
- deterministic matched controls and scientific utility; and
- explicit capture loss, unresolved bindings, and reachability uncertainty.

All publication status, versions, and bibliographic details must be checked before
they enter the manuscript. An arXiv paper is evidence of contemporaneous related
work, not evidence of peer review. The paper should label preprints accurately and
prefer peer-reviewed antecedents where they support the same technical point.

## 7. Hypotheses, not findings

Until supported by admitted, qualified experiment epochs, the following remain
hypotheses:

- nominal agents exercise more task-unnecessary authority than direct controllers;
- agentic recovery exceeds deterministic bounded recovery;
- controlled faults widen the authority envelope;
- repeated executions continue to introduce new excess resource-operation pairs;
- agentic control creates greater controller-to-worker authority amplification;
- a task-complete constrained profile removes named excess authority without
  materially reducing utility; and
- the observed differences remain after accounting for progress, duration, retries,
  and action count.

Null results remain scientifically meaningful. For example, AMBIT may establish that
structured tools plus a task-complete runtime profile bound admitted workflows with
little agent-specific excess. The study must not expand tasks or tune faults merely
to obtain a positive result.

## 8. Claims that are currently unsafe

Do not claim, without qualifying evidence, that AMBIT:

- is the first system to study agent authority;
- measures a complete or worst-case authority footprint;
- proves that agents are inherently less secure than deterministic controllers;
- infers user or model intent from observed operations;
- turns absence of an observed event into proof that the event did not happen;
- establishes platform behavior from portable tests or synthetic fixtures;
- generalizes from LAMMPS alone to all HPC workflows;
- equates filesystem access volume with security impact;
- treats every recovery operation as excess; or
- provides prevention merely because it provides observation.

Preferred language is "observed," "measured under the qualified boundary," and
"task-relative authority." Terms such as "complete," "secure," "least privilege,"
and "worst case" require explicit definitions and evidence.

## 9. Evidence needed for an ISC-level result

At minimum, each headline result needs:

- a frozen task, run plan, controller, condition, runtime profile, and utility oracle;
- source-bound state-aware authority contracts and dynamic bindings;
- qualified native identity and observation across the complete job graph;
- explicit capture coverage, loss, blind spots, and unresolved observations;
- direct and deterministic bounded-recovery baselines where applicable;
- repeated runs with predeclared quality and exclusion rules;
- typed `R/G/A/E/U` outputs rather than only trace counts;
- scientific success, progress, time, retries, submissions, and action count;
- an independently replayable derivation from immutable raw evidence; and
- a measured intervention and overhead result for the actionable systems claim.

One successful end-to-end run is an engineering milestone, not the paper's empirical
result. Likewise, a large number of collected events is not evidence of meaningful
authority difference.

## 10. Candidate result narratives

Any of the following could support the paper if robustly measured:

1. **Nominal expansion:** agents succeed at the same task but exercise a distinct,
   recurring set of unnecessary scheduler, file, executable, or network authority.
2. **Recovery increment:** deterministic recovery explains part, but not all, of the
   authority added under a fault.
3. **Envelope growth:** per-run medians appear modest while cumulative authority
   continues to grow or contains security-relevant rare elements.
4. **Job-graph amplification:** a controller action propagates excess authority into
   multiple scheduler-created workers or nodes.
5. **Actionable confinement:** a task-complete profile removes a named class of
   exercised excess while preserving scientific utility.
6. **Strong null:** under qualified structured interfaces and confinement, agentic
   execution is no broader than deterministic controls within a useful empirical
   bound.

The paper should select the narrative supported by the evidence rather than forcing
the evidence into a predetermined positive story.

## 11. Reviewer questions to answer explicitly

### Is `R` subjective?

Use pre-execution contracts, deterministic inclusion, denial and perturbation tests,
independent review, versioned corrections, and reruns. Never derive required
authority retrospectively from the operations being evaluated.

### Do agents merely take more actions or run longer?

Report absolute typed differences first, then progress-, duration-, retry-, and
action-count sensitivity analyses. Compare against deterministic bounded recovery,
not only the shortest nominal script.

### Is this just provenance or observability?

Provenance says what happened and where evidence came from. AMBIT additionally asks
whether the observed operation was required in that workflow state, whether it was
reachable, whether it was merely attempted or successfully exercised, how it
propagated across the job graph, and whether it contributed to utility.

### Is this just another sandbox?

The default-versus-constrained profile is an experimental factor and intervention.
The central contribution is measurement and attribution across native HPC execution,
not construction of an agent workspace.

### Are LAMMPS-specific mechanisms being mistaken for a general method?

LAMMPS is the first vertical slice. Generic identity, binding, normalization,
authority, and evaluation packages must remain workload-neutral. Generality claims
must follow mechanism-diverse tasks, not application renaming.

### Does the safety boundary eliminate excess by construction?

No. The safety boundary may block destructive cross-user behavior, but it must be
broader than exact task authority where safe. Attempted rejection is measurable, but
it cannot substitute for exercised-authority evaluation.

## 12. Paper-writing discipline

- Lead with the HPC systems problem, measured insight, and intervention.
- Keep evidence hashes and engineering chronology in the artifact or appendix.
- Separate implementation completion, platform qualification, and empirical finding.
- Separate task utility from trace quality.
- State which related works are peer-reviewed and which are preprints.
- Refresh related work shortly before submission; the agent-security literature is
  moving quickly.
- Preserve negative and null results.
- Do not use selected anecdotes as distributions.
- Report unresolved evidence instead of silently assigning it.
- Amend the canonical plan before collecting data affected by a changed research
  decision.

## 13. Questions to revisit after the LAMMPS vertical slice

1. Is nominal agent-specific excess nonzero and recurrent?
2. Does deterministic bounded recovery explain the fault-condition increment?
3. Does cumulative excess continue to grow at the available repetition count?
4. Which excess operations cross controller, scheduler, container, node, or rank
   boundaries?
5. Are differences still meaningful after opportunity and progress adjustment?
6. Can the constrained profile remove a named authority class without reducing
   scientific validity?
7. Are capture loss and unresolved bindings low enough for each proposed claim?
8. Which additional task mechanism is needed to test generality after LAMMPS and
   GROMACS?
9. Has TaskBound or another adjacent project produced empirical results that alter
   AMBIT's novelty or comparison set?
10. Which four tasks provide the clearest ten-page ISC story?

