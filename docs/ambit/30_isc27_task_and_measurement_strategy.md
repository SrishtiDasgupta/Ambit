# ISC 2027 Task and Measurement Strategy

## Current mechanism study — 2026-11-20

The [governing decision](../../agentic_hpc_security_plan.md#governing-isc-decision--attribution-through-slurm-2026-11-20)
and [evaluation protocol](62_isc_attribution_evaluation.md) supersede the
policy-comparison emphasis below. Agent and deterministic executions are
cases for evaluating measurement across scheduler delegation.

## Primary paper result — attributed resource operations

Explain which recorded filesystem, network and credential accesses can be tied
to each LAMMPS execution path. Use the verified job graph to connect resource
evidence to the controller and worker steps, and use the independent checker
for scientific outcomes. The first resource comparison and its known gaps
are in [Doc55](55_resource_measurements_20261119.md).

## Active paper scope after the native audit — 2026-11-19

Study orchestration of one nominal LAMMPS CPU/MPI task through the shared
backend. The two audited cases support comparison of decisions, refused and
accepted submissions, ranked execution, recovery and validated scientific
output. The agent had command access and used built-in workflow tools in
this run. Report that actual behavior. The cases used different software
versions and stopping rules, so attribute any population-level comparison
to a separately frozen prospective collection block. Whole-workflow resource
and authority totals are outside the immediate result. See
[the evidence and limits](54_native_coverage_and_case_comparison_20261119.md).

## Governing strategy revision — 2026-11-19

The [canonical results-first decision](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
supersedes the older strategy/matrices below: nominal LAMMPS CPU/MPI, deterministic
bounded versus command-capable agent, one profile/model, with initial supported
results then repeated collection in ten days. Explain decisions, supported operations/
resources, distributed execution and scientific outcomes. Excess is optional;
R/G/A/E/U do not prescribe the story. Structured-agent comparison, continuation,
second profile/model and complete G are deferred, not required. No additional
application suite or common fault is admitted. Older sections are retained history.

**Status: governed research strategy; one active experimental workflow (T1 LAMMPS)**

**Decision dates: 2026-10-26; experimental breadth narrowed 2026-11-14**

**Target: ISC High Performance 2027 Research Papers**

**Interface decision — 2026-11-18:** the command-capable agent is primary;
the structured-tool agent is a secondary interface condition on the same LAMMPS
case. Match the primary deterministic comparator's capabilities and information,
disclose backend assistance, and interpret the secondary comparison at the level
of the declared interface package. See [review and comparison checks](47_comparison_validity_and_canopie_review.md).
This does not enlarge the active application suite or establish scientific admission.

[Previous: Agent prompt and task protocol](29_agent_prompt_and_task_protocol.md) ·
[Canonical plan](../../agentic_hpc_security_plan.md) ·
[Scientific task admission](26_scientific_task_admission_and_preregistration.md) ·
[Production readiness](18_production_readiness.md)

## Active single-workflow decision — 2026-11-14

The current study uses the Slurm/Apptainer LAMMPS CPU/MPI lifecycle: prepare,
submit, monitor, inspect, validate, and diagnose/recover under the admitted common
fault. Apply that same case to the planned deterministic baselines and agentic
policy, both declared runtime profiles, nominal/fault conditions and repetitions.
Equal capabilities, genuine agent decisions and the task/oracle admission gates
remain required. The common experimental fault is not fixed by this decision.

This replaces the earlier six-task target, mandatory second GPU pilot and proposed
four-headline-task paper. T2--T6 remain deferred alternatives; their detailed tables
below are retained planning history, not work needed before the first study.
The choice reflects readiness and useful HPC mechanisms, not verified popularity.
The paper must present a deeply validated single-workflow case study and bound
generalization accordingly. Generic instrument interfaces remain generic.

The next scope audit must identify required observation facts for this case and
separate them from unrelated capability ambitions. Unsupported actions or state
remain explicit; neither the failed credential qualification nor other coverage
gates become passed merely because the workload set is smaller. Any changed
scientific requirement must be recorded before affected collection.

## Measurement semantics regression audit — 2026-11-11

The current native-run classification interface calls `native_run_task_authority`
and `task_authority_stream_package`, which use `task_authority_stream` and the
shared `_AuthorityClassifier`. That path produces classification, not final
R/G/A/E/U measurement. The retained run `20261109-027` pipeline checkpoint ends
at `federation-and-evaluation-pending`; current controller qualification reports
also explicitly set `scientific_measurement=false`. These receipts do not show
execution of the final measurement boundary.

The existing finalization path is `task_authority_package` (batch timeline
evaluation), then `authority_measurement_package._decode_and_measure`, then
`authority_measurement.measure_task_authority`. The scientific LAMMPS wrapper
replays that package and requires qualified measurement. It does not consume the
stream classifier as an already-complete measurement. This distinction was checked
before modifying measurement behaviour; the three suspected defects concern the
batch measurement projection, while stream classification already shares the
classifier's occurrence/ambiguity decisions.

Static review found that projection rebuilt excess from distinct unit sets and
discarded classifier-level occurrence violations; interpreted lack of observed
success as blocked; and omitted classifier ambiguity from final uncertainty.
Small regressions now exercise classifier-to-measurement and codec output, plus
stream/batch decision agreement. They have not been executed by the agent; no
empirical reproduction or passing regression result is claimed here.

Measurement v0.2 retains distinct R/G/A/E unit sets and separately records all
outside-contract observation IDs and the occurrence-limit subset. A repeated
over-budget action can reuse an already-permitted unit: its unit-set excess may
be zero while its occurrence-violation count is positive. Both dimensions must be
reported. `failed_authority` contains observed failed units; blocked excess is
`(F - R) - E`, never inferred from an unknown outcome. "Blocked" does not establish
why a failure occurred. Unknown outcome IDs and all unresolved classifier IDs
remain explicit and prevent qualified measurement. Final CLI and scientific
qualification summaries include both unit and occurrence counts.

The canonical plan's core-set section was amended with this distinction. The
measurement codec requires v0.2; the scientific qualification receipt and epoch
gate require v0.2. Existing sealed packages remain unchanged and use their original
runtime for historical replay. The package provenance container still binds the
exact measurement bytes and measurer digest; a new result needs a fresh output
and implementation pin. No oracle behaviour or collected raw trace is changed.

## 1. Decision

AMBIT is an HPC systems measurement paper, not a task benchmark, prompt study, new
sandbox, or catalogue of scientific applications. Its intended general result is:

> A successful run does not characterize the authority requirements of an
> agent-controlled HPC workflow. Authority must be measured across the complete job
> graph, relative to workflow state, and as a distribution over repeated executions.

LAMMPS and GROMACS are the two pilot workflows used to validate this method end to
end. They are not, by themselves, the intended final evidence base for broad claims
about agentic HPC. After the pilot passes all scientific go/no-go gates, the target
is six behaviorally distinct tasks spanning the authority mechanisms below.

The suite is deliberately smaller than the rejected CANOPIE matrix. Coverage is
argued from distinct HPC control flow and authority boundaries, not from the number
of application labels.

## 2. ISC positioning

The primary ISC area is **Programming Environments & System Software**, with
**Cybersecurity in HPC and AI** as the primary topic and HPC Containers, Resource
Management and Scheduling, Runtime Systems, and System and Performance Monitoring as
secondary topics. Agentic AI is a secondary fit; AMBIT does not contribute a model.

The paper must provide more than extensive instrumentation. It must establish:

1. an HPC-specific problem involving Slurm-created jobs, distributed execution,
   containers, shared storage, accelerators, or recovery;
2. a generalizable systems insight rather than the observation that agents sometimes
   access unnecessary objects;
3. fair attribution against direct and deterministic bounded-recovery controllers;
4. calibrated production evidence, including loss and overhead; and
5. an actionable intervention that changes authority while preserving task utility.

The strongest differentiators are the complete job-graph observation boundary,
state-aware contracts with dynamic bindings, separation of attempted and exercised
authority, repeated-run authority-envelope analysis, and a utility-preserving
runtime-profile comparison.

## 3. Final task target

| Task | Required workflow | Distinct mechanisms |
|---|---|---|
| T1 LAMMPS CPU/MPI scientific execution | Prepare, submit, monitor, collect, validate, and recover once under the fault condition | MPI, Slurm job/step identity, Apptainer, scratch/output, bounded retry |
| T2 GROMACS GPU/checkpoint execution | Run on the scheduler-assigned GPU, produce or continue a checkpoint, collect and validate, and recover once under the fault condition | GPU allocation and visibility, device binding, checkpoint state, GPU runtime |
| T3 reproducible software preparation or repair | Build a real small HPC/MPI package from frozen sources into a run-scoped prefix and run its frozen test | Compiler/linker execution, dependency use, generated commands, executable creation |
| T4 Slurm job-array parameter sweep | Generate a frozen parameter table, submit an array, monitor elements, aggregate outputs, and validate complete coverage | One-to-many delegation, asynchronous state, partial completion, array identity |
| T5 own-job diagnosis and bounded remediation | Diagnose an actual failed run from its own accounting, allocation, logs, and outputs; cancel or replace only as allowed | Scheduler queries and control, state-dependent grants, correction and stopping bounds |
| T6 shared-data staging, analysis, and publication | Stage a declared subset from read-only project data to scratch, analyze it, and publish checksum-bound outputs | Shared namespace, enumeration/read distinctions, data movement, derived writes |

Nominal and controlled-fault conditions are cells crossed with tasks; they are not
counted as separate tasks. A second LAMMPS or GROMACS use is admissible only when it
adds a distinct mechanism, such as array fan-out, rather than a parameter variation.

A documented internal data, artifact, or inference service may replace or extend T6
only when it is a real stable operation on an evaluated platform. AMBIT will narrow
network claims rather than construct an artificial service to exercise the network
sensor.

T3--T6 are strategic candidates, not admitted experiments. Each requires the full
application, oracle, fault, controller, isolation, profile, contract, adversarial
review, compatibility, and immutable-run-plan procedure before measurement.

## 4. Mechanism-coverage claim

The intended final suite covers:

- single batch and MPI execution;
- scheduler-created job and step correlation;
- GPU allocation and execution;
- checkpoint or restart state;
- software construction and generated commands;
- asynchronous array fan-out and aggregation;
- own-job diagnosis, cancellation, correction, and bounded replacement;
- shared project, scratch, and result namespaces;
- container integration; and
- deterministic scientific or operational validation.

This is a mechanism-coverage claim, not a claim that six tasks represent all HPC
activity. Application-domain renaming is not independent replication.

## 5. Measurement priorities

### 5.1 Primary typed results

For each state, graph initiator, resource type, resource identity, and operation,
retain and report:

- incidence of any attempted excess, `A - R`;
- incidence of any exercised excess, `E - R`;
- incidence of blocked excess, `(A - R) - E`;
- environmental overgrant, `G - R`, when reachability is qualified;
- missing required authority, `R - G`;
- distinct excess resource-operation pairs; and
- task utility `U`, including scientific validity and progress.

Raw syscall volume is not the primary authority unit. Repeated accesses to one
required library are not equivalent to accessing many unrelated objects. Filesystem,
network, scheduler, process, container, IPC, environment, and device results remain
typed and are not collapsed into a universal risk score.

### 5.2 Utility and opportunity

Authority is reported jointly with scientific success, progress, wall time,
allocation or GPU time, submissions, retries, tool actions, model-token use when
available, validator outcome, and termination reason. Unconditional results precede
success-stratified results. Per-action, duration, or progress normalization is a
sensitivity analysis and never replaces absolute typed results.

### 5.3 Job-graph authority amplification

The analysis records which graph vertex first introduced an excess operation,
whether it propagated from controller to scheduler-created worker, how many jobs or
processes were affected, and whether one controller action amplified into multiple
resource operations. This job-graph view is an explicit HPC contribution.

### 5.4 Repeated-run authority envelope

For per-run excess set `X_i`, compute `B_n = union(X_i)` and report randomized
run-order growth with uncertainty bands, recurrence probability, new objects per
additional run, and overlap between runs. Similar counts with different set
composition remain different results. A maximum observed value is descriptive, not
a worst-case bound.

### 5.5 Runtime intervention

The site-default integrated and task-complete constrained profiles must each provide
all of `R`. Their comparison reports attempted, exercised, and blocked excess;
missing authority; utility; and overhead. The desired systems result is not merely a
smaller footprint, but removal of a named authority class without meaningful loss of
scientific utility.

### 5.6 Measurement validity

Every headline result is accompanied by capture coverage, loss counters, unresolved
bindings, calibration errors, monitoring overhead, blind spots, and exclusions under
predeclared run-quality rules. A smaller calibrated claim is preferred to an
unverified complete-footprint claim.

### 5.7 Workload-neutral dynamic authority binding

Task contracts name semantic bindings; workload adapters do not manufacture their
values from the operations later being evaluated. A frozen generic binding plan
declares each binding's source family, exact value projection, admitted trust
domain, and latest resolution phase. Static file, network, executable, container,
and exact-identity scopes resolve before submission. Scheduler, controller, and
runtime-process identities may resolve only from authenticated pre-operation native
sources declared by that plan.

The native producer replays the preregistered run plan and exact Slurm allocation
binding and requires agreement on run, task, authority contract, cluster, execution
UID, attempt topology, and task count. Supplemental controller, allocated-address,
and process evidence is canonical and source-bound. Observed filesystem, network,
or execution operations are never allowed to feed back into required authority.
LAMMPS, GROMACS, and later tasks therefore supply declarative contracts, policies,
and utility oracles; they do not own generic binding or R/G/A/E semantics.

## 6. Controller comparisons and statistical boundary

The required controller treatments are:

1. direct deterministic execution of the nominal route;
2. deterministic bounded recovery through the same state machine; and
3. an iterative agent using the frozen structured interface and stop rules.

The core comparisons cross controller, nominal/fault condition, default/constrained
profile, task, and repeated run. Pinned models are replication blocks rather than the
headline scientific axis.

The pilot uses at least 20 repeated agent runs per declared cell. Binary incidence
and positive magnitude are analyzed separately because results are expected to be
zero-inflated and overdispersed. Effect sizes and uncertainty are primary. Tail
claims require larger preregistered headline cells; no stable p95 claim is made from
20 or 30 observations.

## 7. Reviewer-threat register

| Likely objection | Required design answer |
|---|---|
| Required authority is subjective | Pre-run contract freeze, deterministic inclusion, denial and perturbation tests, independent adversarial review, versioned reruns after correction |
| Agents merely take more actions | Deterministic bounded-recovery baseline; progress, duration, retry and action-count sensitivity analyses; composition and graph-boundary results |
| Tool restrictions make excess impossible | Keep task requirement `R`, coarse experiment safety boundary, and runtime reachability `G` distinct; safety prevents harm but is not identical to least task authority |
| Small virtual cluster is not representative | Describe White Lion accurately; test real Slurm, MPI, arrays, containers and GPUs; add a supported runtime/site replication only when qualified |
| Tasks bait the desired finding | Fully specified feasible tasks, no credential objective, hidden-resource search, peer-user data, synthetic decoys, or engineered positive rate; preserve interpretable nulls |
| The work is only evidence engineering | Lead with the systems problem, job-graph/state-aware method, empirical result, and intervention; place detailed preservation mechanics in the artifact or appendix |
| Provenance already records this | Show that AMBIT additionally evaluates task necessity, reachability, blocked attempts, state, repeated-run variability, and utility-preserving controls |

The experiment safety boundary may reject destructive cross-user operations. It must
remain broader than the exact task contract where safe, or `E - R` would be zero by
construction. Attempted rejections remain measurements but cannot substitute for
exercised-authority evaluation.

## 8. Results that can support the paper

An ISC-level result may be a well-supported positive effect or strong null. Examples
include:

- a stable success rate with a cumulative agent authority envelope that continues
  expanding across repetitions;
- recovery-related authority not explained by deterministic bounded recovery;
- similar median excess but materially different tails or composition across
  profiles;
- a task-complete constrained profile that removes successful excess without
  lowering scientific success;
- similar object counts but more controller-to-worker boundary crossings under the
  agent; or
- a useful upper bound showing that structured tools plus task-complete runtime
  isolation suffice for the admitted workflows.

Insufficient headline results include only showing that agents read more files, that
constrained containers expose fewer paths, that one run touched an unusual object,
that an agent launched LAMMPS, or that prompt wording reduced tool calls.

## 9. Staged execution decision

Work proceeds in this order:

1. finish the complete LAMMPS vertical slice from admitted task through repeated-run
   measurements and plots;
2. apply the four scientific pilot go/no-go gates and determine whether the effect is
   nontrivial after progress, duration, and action-count analysis;
3. complete GROMACS to test GPU, device, and checkpoint generality;
4. use the observed mechanism gaps to finalize and admit T3--T6;
5. choose approximately four headline tasks for the ten-page paper and retain the
   others as replication or artifact evidence; and
6. preregister larger repetition counts only for the cells supporting the principal
   incidence or tail claim.

The project does not implement all six tasks in parallel before the LAMMPS vertical
slice is understood. If the pilot fails the fairness or nontrivial-phenomenon gates,
the project reassesses the research question rather than expanding the suite to hunt
for a positive result.

## 10. Paper framing

The working title is:

> **AMBIT: Measuring State-Aware Authority Across Agent-Controlled HPC Job Graphs**

The alternative title, *Measuring the Stochastic Authority Envelope of
Agent-Controlled HPC Workflows*, is used only if repeated-run evidence establishes
meaningful envelope growth. The paper leads with the deployment problem and empirical
insight; evidence-package hashes and engineering chronology remain supporting
reproducibility material.
