# AMBIT novelty and moat audit for ISC 2027

**Audit date:** 2026-11-13  
**Status:** corrected claim-level audit; no scientific result is yet admitted  
**Purpose:** identify what prior work already owns, what nearby work lacks, what
AMBIT uniquely offers, and what evidence is required before making that claim

## 1. Correction to the first audit

The first audit was broad but not sufficiently discriminating. It treated relevance
as though it implied direct competition. In particular, it:

- gave recent preprints too much weight relative to archival research;
- called TaskBound a direct HPC threat although it is a position paper without a
  completed system or evaluation;
- called AgentSpy the main measurement competitor without limiting that statement
  to the native-observation part of AMBIT;
- omitted stronger accepted precedents, especially AgentDAM, AgentBound, AgentSpec,
  and the ISC 2026 paper *Toward Agentic HPC*;
- omitted Avatar, which already compares rule-based and LLM-backed control in
  scientific workflows;
- described GrantBox without saying that it is an FSE Ideas, Visions and
  Reflections paper rather than a full research-track paper;
- used a feature matrix that made unlike contributions look equivalent;
- relied too heavily on a “combination of features” novelty argument; and
- did not test AMBIT's own semantics and experimental claim as aggressively as it
  tested the literature gap.

These are substantive defects. This report replaces the earlier audit.

## 2. Executive judgment

AMBIT has a defensible research opening, but it does not yet have a demonstrated
novel contribution.

“Agentic versus deterministic” is **not the moat**. Avatar and many future systems
can make that comparison. Nor are eBPF, fanotify, provenance, task policies,
repeated runs, Slurm integration, or the letters `R/G/A/E/U` the moat. Prior work
owns each of those ideas or substantial parts of them.

AMBIT's strongest potential moat is this:

> **AMBIT performs task-justified accounting after control crosses the scheduler
> boundary. It follows a controller's delegated action into the Slurm-created job
> graph, judges which native operations were justified in the current workflow
> state, separates attempts from successful operations and missing evidence, and
> compares that result with fair deterministic recovery under the same utility
> requirement.**

In shorter language:

> **Existing systems can describe the task, the workflow, or the cluster execution.
> AMBIT asks a different question over the whole delegated execution: was each
> observed operation justified for this task state, and was any difference specific
> to the agent rather than normal execution or bounded recovery?**

No archival paper in the audited set performs that full measurement. This is a
literature gap, not yet a contribution. It becomes a contribution only if AMBIT
produces a trustworthy and non-obvious result from it.

| Dimension | Current judgment | Reason |
|---|---|---|
| Problem importance | Strong | Agents now operate schedulers and scientific workflows using broad user authority |
| Broad problem novelty | Low to moderate | Task-relative privilege and agentic-HPC risk are already recognized |
| Measurement moat | Moderate candidate | Workflow-to-infrastructure joins exist; state-aware normative classification plus matched recovery was not found |
| Instrument novelty | Low as a headline | Sensors, provenance graphs, accounting, and policy evaluation have prior art |
| Experimental-design novelty | Moderate candidate | Matched direct, bounded-recovery, and agentic controllers over native Slurm effects appears distinctive |
| Empirical novelty | Unknown | No admitted comparative result exists |
| ISC fit | Strong but conditional | The result must reveal an HPC mechanism, not merely generic agent exploration |

The project is not in a “nothing is left” state. It is in a more demanding state:
the paper must be an empirical HPC systems paper, not an instrument inventory and
not a claim to have invented task-relative security.

## 3. The moat, precisely

### 3.1 The missing connection

An agentic HPC workflow has three different layers of truth:

```text
assigned task and current workflow state
                 |
                 | what is justified now?
                 v
controller decision and scheduler request
                 |
                 | what work was delegated?
                 v
Slurm job -> step -> node -> container -> process -> native resource operation
                 |
                 | what was attempted, what succeeded, and what is unknown?
                 v
scientific result and operational utility
```

Existing work already covers several of these connections:

- task-policy and agent-security work connects **task need to data use or proposed
  tool calls**;
- agent observability connects **a local agent/process tree to native effects**;
- workflow and provenance systems connect **workflow specifications to lineage and
  infrastructure execution**;
- agentic-HPC systems connect **controller decisions to performance or scientific
  utility**; and
- schedulers and monitoring systems expose **cluster state and resource use**.

HyProv, for example, joins logical workflow tasks with distributed infrastructure
provenance. ProvScope maps native execution provenance to a program specification to
localize differences between scientific workflow runs. Therefore, joining a
specification to runtime evidence is not itself new.

AMBIT's intended contribution is the **normative classification** over the joined
execution: whether an operation by a particular delegated actor was justified in the
current task state, whether it was attempted or successful, and whether the observed
difference remains after fair deterministic recovery and utility controls.

### 3.2 Why the scheduler boundary matters

This is not merely “AgentSpy, but on Slurm.” A local agent can start children that
remain inside one process tree or microVM. An HPC controller submits work to a
scheduler. Slurm then creates jobs, steps, ranks, and processes on other nodes,
possibly inside containers. Those descendants may not preserve ordinary parentage
to the controller. One controller request can expand into many native operations
across hosts and ranks.

That creates two questions that a controller trace cannot answer by itself:

1. Which effects belong to this delegated workflow rather than unrelated activity?
2. Which of those effects were justified for the task's current state, and which
   were merely possible or actually exercised under the user's wider authority?

AMBIT's identity binding, scheduler evidence, host sensors, state reconstruction,
and loss accounting exist to answer those questions. The individual mechanisms are
not novel; the qualified relation they establish is the candidate contribution.

### 3.3 Why the deterministic bounded-recovery controller matters

A direct script is an unfair baseline for an agent diagnosing a failed HPC job. The
agent will naturally inspect more logs, query more scheduler state, or retry work.

The bounded deterministic controller performs the approved diagnosis and recovery
path without generated decisions. It lets the experiment ask whether extra
authority use comes from **legitimate recovery** or from the evaluated agentic
controller. This is a more defensible contrast than “agent versus script.”

Avatar already shows that rule-based and LLM-backed workflow control can be compared
on a common core. AMBIT's distinction is the measured outcome and baseline design:
task-relative native authority across scheduler delegation, with a deterministic
controller that receives the same bounded recovery opportunity.

### 3.4 Why attempt, success, uncertainty, and utility must remain separate

A tool request is not a native attempt. A native attempt is not a successful effect.
A missing record is not a failed action. A blocked action does not prove that a
security mechanism blocked it. A task that finishes is not evidence that every
operation was justified.

AMBIT's separation is valuable because collapsing these states can reverse the
conclusion. This is methodological discipline, not notation novelty. The paper
should explain the separations in plain language before introducing symbols.

### 3.5 What makes this a moat rather than a feature list

The moat is defensible only if nearby systems would have to change their research
object, not merely add one field:

- AgentSpy would need distributed scheduler identities, state-aware scientific
  contracts, matched deterministic recovery, and cluster utility.
- Ajar would need to move from hypothetical defense decisions to live native
  execution and delegated effects.
- Avatar would need a normative authority model, trusted native collection across
  its executor-created work, and attempt/result/uncertainty classification.
- descriptive provenance systems would need an independently validated normative
  task contract, operation-level attempt/result semantics, and a controlled
  agent-versus-deterministic authority experiment.
- OpenTelemetry or LangSmith would need more than new spans; they would need the
  contract, identity, calibration, and experimental method.

None of these extensions is impossible. Academic novelty is not permanent
exclusivity. The point is that the missing relation is a different scientific
measurement, not a cosmetic feature.

### 3.6 The results must exercise the measurement method

The strongest paper will show that the delegated job graph changes or materially
strengthens the analysis. Agreement with an agent log or `sacct` does not make AMBIT
valueless: a calibrated result can establish when those simpler views are adequate
and when they are not. The paper must quantify that relationship rather than assume
that more detailed observation is automatically necessary.

Strong uses of the moat include:

- showing how one controller decision expands into required and excess operations
  across jobs, steps, nodes, or ranks;
- identifying excess that appears only below the tool or controller boundary;
- separating controller-originated exploration from unavoidable runtime behavior;
- showing that recovery state changes what is justified;
- demonstrating that a task-complete profile prevents successful excess while
  retaining utility; or
- establishing a calibrated null across the entire qualified graph.

If the paper only says that agents ran more commands or touched more files, the
method has not yet produced an ISC-level systems insight.

## 4. How overlap is judged

Two papers are not direct competitors merely because both say “agent,” “authority,”
“provenance,” or “HPC.” This audit separates six dimensions.

1. **Research outcome:** task-relative authority use, policy enforcement,
   provenance, utility, reliability, or performance.
2. **Unit of analysis:** proposed tool call, agent process tree, workflow trace,
   scheduler-created job graph, data item, or security policy.
3. **Evidence boundary:** self-reported span, gateway decision, kernel event,
   scheduler evidence, provider-side effect, or generated test.
4. **Experimental contrast:** models, attacks, policies, runtime profiles,
   deterministic controllers, or no treatment.
5. **Execution setting:** web, software engineering, generic Linux, scientific
   workflow, or actual Slurm/HPC execution.
6. **Maturity:** archival research paper, workshop, vision/position paper, preprint,
   standard, product, or documentation.

A direct competitor must overlap in the scientific outcome and most of the other
dimensions. A work that owns one mechanism matters, but it does not automatically
answer AMBIT's question.

### 4.1 Evidence tiers

- **Tier A — archival peer-reviewed research:** strongest evidence that a problem,
  method, or result is established.
- **Tier B — peer-reviewed workshop, short vision, or emerging-results work:** valid
  prior art, but generally narrower or less fully evaluated.
- **Tier C — preprint or position paper:** important for priority and fast-moving
  context, but not equivalent to an accepted empirical systems result.
- **Tier D — standard, production tool, or product:** strong evidence that a
  capability exists in practice; not automatically a scientific answer.

Publication tier does not decide conceptual relevance. It prevents a new preprint
with similar vocabulary from being treated as though it had already completed and
validated AMBIT's experiment.

### 4.2 Search boundary

This audit examined the canonical AMBIT plan, current readiness and measurement
documents, the original CANOPIE reviews, official venue records, proceedings pages,
author papers, and full methods/limitations for the closest works where available.
It is a focused critical review, not a formal systematic review. “No work was found”
means no work in this audited set, not a universal proof of absence.

The audit must be refreshed before submission because several closest works are
2026 preprints and may acquire accepted versions or expanded artifacts.

## 5. AMBIT's fixed research object

The governing objective remains the one in `AGENTS.md` and the canonical plan:

> AMBIT measures how authority exercised by an agent-controlled HPC workflow differs
> from deterministic controllers under the same state-aware task contract. The unit
> of measurement is the complete job graph: controller, Slurm jobs and steps,
> compute nodes, container invocations, processes, and resources.

The plan separately studies nominal operation, controlled recoverable faults,
repetitions, and runtime profiles. It requires direct deterministic, deterministic
bounded-recovery, and iterative-agent controllers.

AMBIT is not primarily asking:

- whether agents can complete scientific tasks;
- whether one LLM is safer than another;
- whether eBPF is better than OpenTelemetry;
- whether all HPC accounts should use least privilege;
- whether a new sandbox can block attacks; or
- whether provenance can be collected from a cluster.

Those are context or mechanisms, not the governing experiment.

## 6. Where the strongest neighboring work stops

| Work or class | What it establishes | Where it stops relative to AMBIT | Status |
|---|---|---|---|
| AgentDAM | Task-relative necessity of sensitive data in live web-agent tasks | No native HPC graph or deterministic-controller comparison | NeurIPS 2025, Tier A |
| Ajar | Open privilege left by tool-boundary defenses | Generated defense decisions, not live native delegated execution | 2026 preprint, Tier C |
| AgentSpy | External native observation of agent descendants and repeated behavior | One isolated process tree; no Slurm graph, state-aware scientific contract, or matched recovery controller | 2026 preprint, Tier C |
| AgentBound | Declarative capabilities and enforcement for MCP servers | Server-level capabilities, not per-task native HPC authority measurement | FSE 2026 Research, Tier A |
| AgentSpec | Custom runtime constraints for LLM agents | General enforcement, not AMBIT's measurement experiment | ICSE 2026 Research, Tier A |
| Avatar | Rule-based versus LLM-backed scientific workflow control on a common core | Measures workflow efficiency, not task-relative native authority | 2026 preprint, Tier C |
| Toward Agentic HPC | Real agentic scientific workflows and scheduler integration at leadership scale | Performance/productivity result, not authority/security comparison | ISC 2026 Research, Tier A |
| LPM/CamFlow | Trustworthy whole-system provenance and native causal graphs | No state-aware task-necessity comparison | USENIX Security 2015 / SoCC 2017, Tier A |
| PROV-IO++ | Cross-platform HPC I/O provenance, including containers | Data lineage, not task-relative authority or controller contrast | TPDS 2024, Tier A |
| HyProv | Workflow-aware join between logical tasks and distributed infrastructure provenance | Descriptive queries; no task-justification judgment or agent/deterministic authority comparison | IEEE BigData 2025, Tier A |
| ProvScope | Maps system-call provenance to program specification and compares scientific workflow runs | Diagnoses control-flow divergence; ignores syscall arguments/resource identities and does not measure task authority | HiPC 2022, Tier A |
| PROV-AGENT | Agent/workflow provenance across edge, cloud, and HPC | Provenance queries, not normative native authority accounting | eScience workshop 2025, Tier B |
| TaskBound | Clear framing of account authority versus delegated HPC task | Position and research agenda; no implemented empirical result | 2026 position preprint, Tier C |
| OpenTelemetry/LangSmith | Rich telemetry transport, traces, dashboards, and evaluation support | No independently validated task contract or AMBIT experiment by default | Standard/product, Tier D |

The table identifies a gap in relationships, not a claim that AMBIT invented every
column in its own row.

## 7. Critical reading of the closest work

### 7.1 AgentDAM: direct conceptual precedent

AgentDAM asks whether a web agent uses sensitive information only when necessary for
the task. It evaluates end-to-end web scenarios, multiple agents, task utility, and
a defense. AMBIT cannot claim that it first asks whether an agent used something the
task did not need.

Its unit is sensitive data use in web navigation, not native operations over a
scheduler-created scientific workflow. It does not compare deterministic and
agentic controllers or reconstruct Slurm descendants.

The important lesson is methodological: necessity labels need validation. AgentDAM
reports human checking for a selected configuration. AMBIT needs an equally candid
account of which contract judgments were independently reviewed and which remain
debatable.

### 7.2 Ajar: closest open-privilege formulation

Ajar shows why attack success and benign utility do not characterize every call a
defense would permit. This strongly supports AMBIT's motivation for keeping task
need, reachability, behavior, and utility separate.

It does not run a live agent when computing leakage. It generates candidate calls
and presents them to defenses at possible action points. Of its reported 10,471
tests, 2,822 are predicate-validated and the rest rely on asserted labels. It does
not observe native Slurm effects or scheduler delegation.

Verdict: serious conceptual comparison and oracle warning; not a completed version
of AMBIT.

### 7.3 AgentSpy: closest live-observation method

AgentSpy runs an agent in a microVM and records system calls and network traffic for
the agent and its descendants. It summarizes commands, files, and hosts; checks
obligations and prohibitions; and runs 77 tasks three times. AMBIT cannot claim
novelty for observing beyond the agent trace, following descendants, relating
resources to obligations, or comparing repeated native behavior.

The difference is not that AgentSpy lacks detail. Its unit is one isolated agent and
its process tree. It deliberately collapses processes into a star graph of stable
resource names for cross-run comparison. It does not reconstruct controller,
scheduler, job, step, node, container, and resource identities across distributed
execution. It also lacks AMBIT's state-aware scientific recovery contract and
matched deterministic controllers.

AgentSpy's task-unrelated assessment was manually conducted by two authors with the
metrics visible. That is useful evidence, not an independent blinded oracle. AMBIT
must validate its own contract rather than assuming that more schema detail makes it
more correct.

Verdict: a serious method comparator, but not the same scientific experiment.

### 7.4 AgentBound and AgentSpec: accepted enforcement precedents

AgentBound provides declarative capability manifests and enforcement for MCP
servers. AgentSpec provides triggers, predicates, and enforcement actions for
runtime agent constraints. Both are accepted research papers.

They preclude broad claims that task/capability policies or agent runtime
enforcement are new. AMBIT should not present its contract as a new universal policy
language. Its candidate contribution is using a reviewed contract as the normative
reference for a specific native HPC comparison.

### 7.5 Avatar: why controller comparison is not the moat

Avatar places rule-based and LLM-backed decision policies behind the same workflow
interfaces. It evaluates resilience, scaling, and scientific steering and reports
when LLM reasoning helps or hurts resource efficiency. Its rule mode reproduces
native workflow decisions; its LLM mode can reduce wasted compute in some regimes
and underperform fast rule loops in another.

This is precisely why AMBIT cannot claim novelty for “compare agentic and
deterministic control on HPC.” Avatar already performs a meaningful version of that
experiment.

Avatar does not ask whether the native operations caused by those policies were
justified for the current task state. Its provenance supports workflow decisions;
it is not a trusted, task-relative authority accounting system. That is the gap
AMBIT must occupy.

### 7.6 Toward Agentic HPC: the ISC baseline has moved

The ISC 2026 paper presents persistent model serving, scalable agent orchestration,
and scheduler/application interfaces, evaluated on materials and weather workloads
at leadership facilities. Thus, “agents can drive real HPC applications” is already
an accepted ISC result.

AMBIT must meet the resulting venue expectation: real scientific work, systems
mechanism, credible evaluation, and an implication for HPC design or operation.
Merely sending an agent through Slurm will look behind the venue's baseline.

### 7.7 TaskBound: framing prior art, not a system competitor

TaskBound clearly states the gap between account-level HPC authority and the
narrower delegated task. It identifies Slurm, shared filesystems, tool/module/MCP,
and multi-agent attack surfaces and proposes future benchmark work.

AMBIT must not claim to be first to notice the problem. TaskBound does not “own
HPC.” The audited version is explicitly a position/vision paper, has no completed
system or empirical benchmark, and presents no result against which AMBIT must beat
a number.

Its correct role is motivation/framing prior art and a time-sensitive pointer to
future competing work.

### 7.8 HyProv and ProvScope: specification-to-runtime mapping already exists

HyProv is particularly important because it links logical workflow tasks with
distributed execution infrastructure and federates data from workflow engines,
resource managers, monitoring systems, and other components. Its evaluated system
uses Airflow and Kubernetes, while its architecture discusses resource managers
such as Slurm. It shows that workflow-aware cross-layer provenance is established
research, not an AMBIT invention.

ProvScope, published at HiPC 2022, maps system-call execution provenance to an LLVM
program specification and compares workflow runs to localize where their control
flows diverge. It shows that specification-guided analysis of native traces and
cross-run workflow differencing are also established.

Neither system asks AMBIT's normative question. HyProv supports descriptive
workflow-aware queries rather than deciding whether native operations were
task-justified. ProvScope diagnoses differences between deterministic executions;
it deliberately compares syscall types while ignoring syscall arguments, so it does
not classify which concrete resource-operation pair was permitted for a workflow
state. Neither provides matched agentic and bounded-recovery controllers.

Verdict: AMBIT cannot claim novelty for joining workflow abstractions to
infrastructure evidence or mapping native traces to a specification. Its candidate
moat begins where those descriptive mappings stop: state-aware task justification,
attempt/result semantics, and the controlled authority comparison.

### 7.9 Other provenance and observability systems

LPM, CamFlow, PROV-IO++, PROV-AGENT, Slurm accounting, Darshan, LDMS, XALT,
OpenTelemetry, and LangSmith collectively invalidate claims that AMBIT invented
trusted event collection, causal graphs, HPC provenance, job accounting, I/O
measurement, agent traces, or flexible telemetry.

They may be capable of carrying much of AMBIT's data. AMBIT is justified only if
independent collection, exact scheduler attribution, and task-relative
classification change the scientific conclusion. A data-format distinction is not
enough.

## 8. What prior work owns and what remains open

| Claim | Judgment | Consequence |
|---|---|---|
| Observe an agent outside its own logs | Owned | Cite AgentSight/AgentSpy; do not claim |
| Follow local descendants and native resources | Owned | Cite AgentSpy and provenance systems |
| Trustworthy whole-system provenance | Owned | Cite LPM/CamFlow |
| HPC workflow/data provenance | Owned | Cite PROV-IO/PROV-IO++ |
| Link workflow specification to distributed infrastructure provenance | Owned | Cite HyProv |
| Map native workflow traces to a program specification and compare runs | Owned | Cite ProvScope |
| Task-relative need for agents | Owned conceptually | Cite AgentDAM/Ajar; validate AMBIT's oracle |
| Task/capability-scoped agent policies | Owned | Cite AgentBound, AgentSpec, and classical access control |
| Agentic control of real HPC workflows | Owned | Cite ISC 2026 and other agentic-HPC systems |
| Rule-based versus LLM-backed workflow control | Existing | Cite Avatar; AMBIT compares a different outcome |
| Repeated native agent traces | Owned | Cite AgentSpy; envelope analysis is secondary |
| State-aware task-justification over native Slurm delegation with matched recovery controls | No direct archival match found | Candidate moat |
| A non-obvious HPC authority result and mechanism | Open | Must become the primary paper contribution |

## 9. The most serious risks are internal, not competitive

The literature does not currently kill the project. The following validity risks
can.

### 9.1 `R` can become an authored answer

The contract is not ground truth merely because it is frozen. If it includes only
the deterministic route, legitimate alternative agent routes become excess by
construction. If it includes everything observed in development, excess disappears
by construction.

AMBIT needs independent semantic review, feasible alternative routes, controlled
inclusion/denial cases, recovery-state cases, and sensitivity to debatable rules.
The claim should be “compliance with a reviewed task contract,” not “the universally
minimal set needed by every correct solution.”

### 9.2 `A` and `E` are observed behavior, not all possessed authority

Attempts and successful operations show use of authority. They do not enumerate
every action the account or environment could allow. The paper must not call `A` or
`E` the complete permission set.

Use plain language first: operations the workflow attempted and operations that
succeeded. Introduce “authority units” only after defining the term.

### 9.3 `G` is not complete and should not become the moat

The implementation correctly treats demonstrated reachability as partial unless a
qualified probe or mechanism establishes more. Current readiness leaves full `G`
open. Broad environmental-overgrant claims are therefore unsafe.

This does not prevent the paper. `R/A/E/U` can carry the main result, with `G`
limited to explicitly qualified families. Universal `G` could consume the schedule
without strengthening the core story.

### 9.4 “Agentic control” is a composite treatment

The experiment compares the frozen controllers that were actually implemented. It
cannot estimate a universal causal effect of “being agentic.” The agent profile also
changes reasoning, sequence, duration, and possibly action opportunity.

The bounded-recovery controller, common contract, common environment, and
opportunity sensitivity reduce this problem but do not erase it. Claims must be
bounded to the evaluated profiles. Duration, progress, action count, retry count,
and termination remain alternative explanations.

### 9.5 Repeated-run envelope growth can be tautological

Concrete authority units contain fresh PIDs, job IDs, and per-run workspace objects.
A union across runs grows even for identical deterministic behavior if identities
are compared literally.

Before envelope analysis, register a cross-run projection such as own-input role,
own-output role, own-job role, executable identity, and endpoint/service role, while
preserving foreign objects distinctly. Report concrete-object growth and semantic
role growth separately. Use repeated deterministic execution as a negative control.

This is not yet explicit enough in the paper strategy and must be fixed before that
analysis is run.

### 9.6 Measurement qualification remains incomplete

The readiness ledger still records open filesystem/mount coverage, container
qualification, scientific finalization, and complete reachability gates. A clean
exit or zero ring-buffer loss does not prove that every relevant object was
observable. A null result is especially vulnerable to missing coverage.

The paper must state an exact qualified boundary. “Complete job graph” is safe only
relative to that boundary and its loss/unknown accounting.

### 9.7 Corrected measurement semantics still need integrated proof

The November 11 review found that occurrence-limit violations, unknown outcomes,
and ambiguous classifications could be lost or misrepresented in final measurement.
The canonical plan and measurement v0.2 now preserve violation IDs, failed units,
unknown outcomes, and unresolved classifications. Current code includes targeted
regressions.

These are no longer accurately described as unaddressed design defects. Fresh
end-to-end scientific qualification must still show that the corrected semantics
survive the actual pipeline.

### 9.8 HPC relevance can collapse into generic shell exploration

If the result is only that the agent read more files, ran more commands, or took
longer, an ISC reviewer can call it generic agent behavior placed on a cluster.

The result needs a scheduler, distributed-execution, container, shared-storage,
device, or recovery mechanism. The job graph matters only if it explains or changes
the finding.

### 9.9 Intervention can make the answer tautological

A constrained profile can obtain zero successful excess by breaking the task or by
making its enforcement boundary identical to the contract. Report attempts,
successes, missing requirements, utility, and overhead together.

### 9.10 Generality remains bounded

One cluster, application, model, or runtime can establish a deep case but not
universal agent behavior. A second workload should test a genuinely different HPC
mechanism, not merely add an application name. Breadth should follow one valid
vertical slice.

## 10. Current status relevant to the moat

| Element | Current status | Consequence |
|---|---|---|
| Trusted multi-source evidence | Substantial implementation and component calibration | Necessary foundation, not a headline result |
| Controller/Slurm/job graph | Substantial pieces; full claimed boundary not yet qualified | Central enabler remains conditional |
| State-aware contract | Designed; final independent scientific validation not admitted | Central validity risk |
| Final measurement semantics | v0.2 corrections implemented with regressions; integrated scientific qualification open | Do not use stale defect description; still require end-to-end proof |
| Full `G` | Open | Keep secondary and family-bounded |
| Matched scientific runs | Not admitted | No comparative claim yet |
| Cross-run projection | Not sufficiently registered | Do not report naive envelope growth |
| Intervention | Planned | No effectiveness claim yet |
| Scientific result | None admitted | Empirical novelty unknown |

## 11. What result would actually prove the moat

`R/G/A/E/U` is the measurement coordinate system, not the paper result. The general
ideas of required permission, reachable permission, attempted action, successful
action, and utility have antecedents. AMBIT may still contribute their precise
operationalization over a state-aware HPC job graph. The paper's impact, however,
must come from concrete findings built from those dimensions.

The headline analyses should be:

1. **Recovery-adjusted controller difference:** after matching task state and
   utility, which attempted or successful outside-contract operations remain under
   the agent but not deterministic bounded recovery?
2. **Delegation location and expansion:** which controller decision produced those
   operations, and how did it expand across jobs, steps, nodes, ranks, containers,
   and processes?
3. **State and mechanism:** did the difference arise during planning, monitoring,
   fault diagnosis, retry, collection, or another named HPC mechanism?
4. **Repeated-run behavior:** which semantic resource-operation roles recur and
   which appear only in some runs, without counting fresh PIDs or job IDs as new
   behavior by definition?
5. **Profile and utility trade-off:** does a constrained, task-complete profile
   change attempted or successful excess while preserving scientific utility and
   acceptable overhead?

`G` should support only the reachability families that are actually qualified. It
does not need to be the headline. Likewise, aggregate set sizes must not hide the
resource type, operation, graph location, workflow state, or outcome that gives the
finding its systems meaning.

The paper should compare at least two observation views over the same runs:

1. what is visible at the controller/tool boundary; and
2. what AMBIT attributes across the scheduler-created job graph.

This is not a new research question. It is a validity demonstration that the larger
measurement boundary is necessary.

The result should then answer:

- How much required and excess activity occurs below the controller boundary?
- Which Slurm job, step, node, container, or process introduced it?
- Was it attempted only, successful, failed, or unresolved?
- Was it legitimate for the current workflow state?
- Could bounded deterministic recovery explain it?
- Did scientific utility remain comparable?

Possible strong findings include:

- a small controller-level difference is amplified into a large distributed native
  difference;
- most apparent agent excess disappears after legitimate recovery is modeled, but a
  specific scheduler or filesystem mechanism remains;
- controller-level traces miss the majority of successful excess;
- structured tools plus a constrained profile eliminate the remaining mechanism
  without reducing utility; or
- a strong null shows that, within a qualified boundary, agentic control does not
  expand task-relative native behavior beyond bounded deterministic recovery.

The strong null is publishable only if coverage and statistical power make absence
meaningful.

## 12. Contribution ladder

### Primary contribution — after results

A quantitative finding about how the evaluated agentic controller changes
task-relative attempted or successful operations relative to fair deterministic
controllers, including the responsible HPC mechanism and utility outcome.

### Method contribution — conditional on qualification

A method for accounting for task-relative native operations across
controller-to-Slurm delegation using a reviewed state-aware contract, trusted
evidence, attempt/result separation, and explicit uncertainty.

### System/artifact contribution — supporting

The AMBIT implementation, schemas, calibration suites, immutable evidence, and
replayable analysis. Valuable, but not the paper's principal novelty unless the
story is deliberately changed into an instrument paper.

### Unsafe claims

- first agent observability system;
- first eBPF monitor for agents;
- first task-scoped agent security model;
- first agent provenance system;
- first agentic HPC framework;
- first rule-versus-agent HPC comparison;
- universally complete job graph;
- universally minimal task authority;
- complete reachable authority; or
- broad agent safety from one cluster study.

## 13. Reviewer tests

### “AgentDAM or Ajar already measures task necessity.”

Concede the task-relative principle. AMBIT measures live native operations across
scheduler-created scientific work and compares controller types. Demonstrate why
that changes the result.

### “This is AgentSpy on Slurm.”

Concede external native-observation overlap. Show that scheduler delegation,
state-aware recovery, deterministic controls, and scientific utility change the
question or conclusion. If the result is only a larger resource set, this criticism
wins.

### “Avatar already compares rules and LLM control.”

Concede the controller comparison. Avatar measures workflow efficiency; AMBIT
measures task-relative native authority use with bounded deterministic recovery.
The measured outcome must yield a distinct insight.

### “TaskBound already states the HPC problem.”

Yes. It states the problem but does not complete AMBIT's measurement or experiment.
Do not claim priority for noticing the problem.

### “CamFlow, PROV-IO++, or OpenTelemetry can collect this.”

Much of the evidence could be collected or transported by existing systems. AMBIT's
claim is the qualified task-to-delegated-effect relation, matched experiment, and
finding. Explain custom mechanisms only where they establish necessary attribution
or semantics.

### “HyProv and ProvScope already connect specifications to runtime provenance.”

Concede this completely. AMBIT does not claim the descriptive join. Its additional
question is normative and comparative: whether concrete delegated operations were
justified in the current task state, whether they succeeded, and whether agentic
control differs from bounded deterministic recovery under equivalent utility.

### “Your contract defines the answer.”

Provide independent review, alternatives, recovery cases, mutations/perturbations,
disagreement records, and sensitivity variants. Schema detail is not an answer.

### “The agent simply ran longer and did more.”

Report unconditional outcomes and sensitivity to progress, duration, actions,
retries, and termination; compare bounded recovery; analyze composition and graph
amplification rather than counts alone.

### “You observed behavior, not authority.”

Distinguish task permission, demonstrated reachability, attempted operations,
successful operations, and utility. Do not claim that observed operations enumerate
all possessed authority.

### “The instrument is impressive, but the conclusion is obvious.”

Answer with a non-obvious quantitative effect, state dependence, delegation
mechanism, effective profile, or strong calibrated null. More sensor detail cannot
answer this criticism.

## 14. Paper presentation

### 14.1 One-sentence position

> Existing agent-security tools judge actions at the agent or tool boundary, while
> workflow-provenance systems describe distributed execution; AMBIT measures whether
> native operations produced after scheduler delegation were justified for the
> task's current state, and compares that use with deterministic recovery.

### 14.2 Introduction narrative

1. Agents now make real decisions over HPC schedulers and scientific workflows.
2. A valid account authorizes more than a particular delegated task requires.
3. In HPC, one controller decision becomes distributed scheduler-created work, so
   the agent trace or tool decision is not the whole execution.
4. Existing task-policy systems judge proposed actions, while provenance systems
   descriptively connect workflow specifications to runtime execution; neither
   supplies the full state-aware authority comparison.
5. The missing evidence is task-relative accounting of native delegated effects
   under matched agentic and deterministic recovery.
6. AMBIT supplies that measurement.
7. The eventual result paragraph states the effect, mechanism, utility, and response.

Until results exist, point 7 must remain a placeholder. Do not write as though
agents necessarily expand authority; that is the question.

### 14.3 Figure that would make the moat visible

The motivation figure should show two horizontal views over one workflow:

```text
ordinary view: task -> agent/tool call -> “job submitted” -> final utility

AMBIT view:    task/state contract
                    |
              controller request
                    |
              Slurm job/step
                    |
           nodes/containers/processes
                    |
              native operations
         [attempted | succeeded | failed | unknown]
                    |
                  utility
```

The visual point is not that AMBIT collects more data. It is that the ordinary view
cannot decide whether delegated native effects were task-justified.

## 15. Go/no-go rules

### Full ISC story remains viable if

- one real scientific vertical slice passes the exact claimed boundary;
- the task contract survives independent challenge and legitimate alternatives;
- direct, bounded-recovery, and agentic runs support a fair comparison;
- the effect or null survives opportunity and trace-quality checks;
- the job graph reveals a specifically HPC mechanism or materially changes the
  conclusion; and
- the result implies a concrete design or operational response.

### Narrow but viable if

- `G` remains incomplete but qualified `R/A/E/U` produce a strong result;
- only one workload is ready but gives a deep mechanism study; or
- the intervention is incomplete but the comparison and mechanism are unusually
  strong.

### Current story should not be submitted if

- the result is only event volume, command count, file count, or elapsed time;
- the same conclusion follows from controller logs alone;
- envelope growth disappears after semantic cross-run projection;
- excess depends mainly on disputed contract choices;
- bounded recovery, progress, or action opportunity explains the effect;
- a null rests on incomplete observation;
- no HPC-specific mechanism appears; or
- the profile removes excess only by breaking the task.

## 16. Immediate research sequence

1. Finish and qualify one LAMMPS vertical slice before adding scope.
2. Complete independent review of the task contract and record ambiguous rules.
3. Register the cross-run semantic projection before envelope analysis.
4. Run direct, bounded-recovery, and agentic pilot cells under the same frozen task,
   state rules, utility oracle, and environment.
5. Compare the controller/tool-only view with the full job-graph view to establish
   whether the moat is necessary.
6. Test incidence, typed composition, workflow state, graph origin/amplification,
   and opportunity explanations.
7. Decide the paper claim from the result rather than forcing the result into the
   hoped-for headline.
8. Re-run the literature audit before submission, especially for AgentSpy, Ajar,
   TaskBound, Avatar, and new agentic-HPC work.

## 17. Final verdict

The corrected audit does not conclude that AgentSpy, Ajar, or TaskBound has already
performed AMBIT's research.

- AgentSpy is a serious preprint comparator for native observation and repeated
  local behavior.
- Ajar is a serious preprint comparator for open privilege and an oracle warning.
- TaskBound is an important HPC framing citation, not a completed system competitor.
- AgentDAM, AgentBound, AgentSpec, LPM/CamFlow, PROV-IO++, and *Toward Agentic HPC*
  are stronger peer-reviewed anchors for the areas they actually cover.
- Avatar shows why agent-versus-rule comparison is not the moat.

AMBIT's credible opening is:

> **a validated method and empirical result for state-aware task justification over
> native operations after scheduler delegation, compared across agentic and
> deterministic HPC controllers with recovery, utility, and uncertainty preserved.**

That is enough for a strong systems paper if the job graph materially changes the
scientific answer. It is not enough merely because the instrument is large.

## 18. Primary sources and publication status

### Venue and agentic HPC

- [ISC 2027 Research Paper call](https://isc-hpc.com/submissions/research-paper/) —
  official topics, format, and review criteria.
- [Toward Agentic HPC: Serving and Evaluating LLM-Powered Agents for Scientific
  Applications on Leadership-Class Platforms](https://ieeexplore.ieee.org/abstract/document/11520499)
  — ISC 2026 Research Paper, DOI 10.23919/ISC.2026.11520499.
- [Avatar: Toward Autonomous End-to-End Orchestration of Scientific Workflows using
  LLMs](https://arxiv.org/abs/2609.10509) — 2026 preprint.
- [LARA: Validation-Driven Agentic Supercomputer Workflows for Atomistic
  Modeling](https://arxiv.org/abs/2604.22571) — 2026 preprint.
- [Trusted Credentials, Untrusted Behavior: Benchmarking LLM-Agent Security in
  High-Performance Computing](https://arxiv.org/abs/2607.18485) — TaskBound
  position/vision preprint.

### Task-relative agent need and policy

- [AgentDAM: Privacy Leakage Evaluation for Autonomous Web
  Agents](https://papers.nips.cc/paper_files/paper/2025/hash/c9826b9ea5e1b49b256329934a578d83-Abstract-Datasets_and_Benchmarks_Track.html)
  — NeurIPS 2025 Datasets and Benchmarks, DOI 10.52202/085713-4609.
- [Ajar: Measuring Open Privilege in Agent Defenses](https://arxiv.org/abs/2609.26900)
  — 2026 preprint.
- [AgentBound: Securing Execution Boundaries of AI
  Agents](https://conf.researchr.org/details/fse-2026/fse-2026-research-papers/14/AgentBound-Securing-Execution-Boundaries-of-AI-Agents)
  — FSE 2026 Research Paper, DOI 10.1145/3808103.
- [AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM
  Agents](https://conf.researchr.org/details/icse-2026/icse-2026-research-track/29/AgentSpec-Customizable-Runtime-Enforcement-for-Safe-and-Reliable-LLM-Agents)
  — ICSE 2026 Research Track, DOI 10.1145/3744916.3764546.
- [Evaluating Privilege Usage of Agents on Real-World
  Tools](https://conf.researchr.org/details/fse-2026/fse-2026-ideas-visions-and-reflections/3/Evaluating-Privilege-Usage-of-Agents-on-Real-World-Tools)
  — GrantBox, FSE 2026 Ideas, Visions and Reflections.

### Native agent observation

- [AgentSpy: Making AI Agent Behavior Observable](https://arxiv.org/abs/2610.06001)
  — October 2026 preprint.
- [AgentSight: System-Level Observability for AI Agents Using
  eBPF](https://arxiv.org/abs/2508.02736) — PACMI 2025 workshop paper, DOI
  10.1145/3766882.3767169.
- [AgentLoupe: Kernel-Resident Semantic Causal Labels for AI Agent
  Observability](https://arxiv.org/abs/2610.23233) — PACMI 2026 workshop paper,
  DOI 10.1145/3843967.3844687.

### Provenance and HPC evidence

- [Trustworthy Whole-System Provenance for the Linux
  Kernel](https://www.usenix.org/conference/usenixsecurity15/technical-sessions/presentation/bates)
  — USENIX Security 2015.
- [Practical Whole-System Provenance
  Capture](https://camflow.org/publications/socc-2017.pdf) — ACM SoCC 2017, DOI
  10.1145/3127479.3129249.
- [PROV-IO++: A Cross-Platform Provenance Framework for Scientific Data on HPC
  Systems](https://ieeexplore.ieee.org/document/10472875/) — IEEE TPDS 2024, DOI
  10.1109/TPDS.2024.3374555.
- [HyProv: Hybrid Provenance Management for Scientific
  Workflows](https://eprints.gla.ac.uk/371804/) — IEEE BigData 2025 regular paper,
  DOI 10.1109/BigData66926.2025.11401458.
- [Provenance-based Workflow Diagnostics Using Program
  Specification](https://www.csl.sri.com/users/gehani/papers/HiPC-2022.ProvScope.pdf)
  — IEEE HiPC 2022, DOI 10.1109/HiPC56025.2022.00046.
- [PROV-AGENT: Unified Provenance for Tracking AI Agent Interactions in Agentic
  Workflows](https://ieeexplore.ieee.org/abstract/document/11181558) — IEEE
  eScience/ReWorDS 2025 workshop paper, DOI 10.1109/eScience65000.2025.00093.

### Internal governing evidence

- `agentic_hpc_security_plan.md` — canonical research plan.
- `docs/ambit/18_production_readiness.md` — current qualification gates.
- `docs/ambit/30_isc27_task_and_measurement_strategy.md` — governed experiment
  strategy.
- `docs/ambit/36_oracle_methodology_literature_review_20261111.md` — oracle
  methodology, literature evidence, and November 11 semantic review.
- `reviews.txt` — original CANOPIE reviews.
