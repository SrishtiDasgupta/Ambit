# AMBIT: Job-Graph-Aware Authority Measurement for Agent-Controlled HPC Workflows

## Canonical ISC 2027 Research and Implementation Plan

### Thirty-attempt development provider recovery — 2026-11-19

User explicitly requests30 attempts and defers experimental budget selection.
The next development generation uses a180s request timeout and up to30 attempts
of the same request/model per decision, stopping on a valid response or permanent
failure. Waits are60s,120s,240s and then300s capped, with every exchange retained.
These settings are development diagnostics, not the frozen comparison policy.
Existing scientific admission gates and failed earlier runs are unchanged.

Versioned development contracts0.11/0.12 retain command/structured capabilities
respectively but give a5h controller window so the old600s cutoff does not defeat
the requested recovery. Outer launch/orchestration and observation metadata use
matching longer windows; recording must be staged for at least19200s (6h planned).
Actual elapsed time is retained, not subtracted or relabelled as task work. This
does not introduce retries of workflow actions, another model, or LiteLLM routing.

### Longer provider retry waits — 2026-11-18

User selects60s then120s exponential waits between at most three attempts of the
same model decision/request, superseding the short2s/4s development default below.
The per-attempt HTTP timeout and workflow budget do not increase implicitly.
Waits and attempted requests consume the same workflow budget; insufficient time
for a wait and another attempt ends provider recovery. Preserve every attempt,
including unknown responses/usage. No model substitution is introduced. A future
LiteLLM/proxy/routing choice requires separately declared/pinned configuration and
provenance; this wait-policy correction does not implement it. Saved pair003
remains evidence of the earlier short-wait generation and is not rewritten.

### Primary agent interface and comparison validity — 2026-11-18

Implementation checkpoint: candidate CLI/pair configuration now selects either
interface explicitly and retains its capability/loop/history/backend facts.
Portable regressions and native checks remain gates; a configuration change is
not scientific admission. See doc43/doc07 for current execution/verification.

User-approved loop and memory decision: both agentic conditions use the same
iterative model/action/observation coordinator and within-trial history policy.
Describe this as ReAct-style rather than an exact reproduction of a named agent
method. Each decision receives prior own-run actions, returned observations,
rejection feedback, current state and remaining limits. Own-run scripts/notes
may provide external memory; no cross-trial memory, retrieval database or automatic
history summarizer is introduced. The harness coordinates model requests/actions,
budgets and durable restart evidence; independent host sensors establish platform
observations. Provider-internal state is not established by our request logs.
The precise implementation and remaining condition-separation checks are in
[the prompt protocol](docs/ambit/29_agent_prompt_and_task_protocol.md).

The primary agentic condition is command-capable within the declared execution
environment, including editable operational scripts. Retain the structured-tool
agent as a secondary interface condition on the same LAMMPS workflow, not as a new
scientific application. This decision supersedes older structured-tools-only
requirements. It does not authorize an unrestricted host shell or change AMBIT's
passive observation role.

The primary comparator is a frozen deterministic bounded policy with access to the
same command/script capabilities, initial task information, feedback, scientific
inputs, runtime profile and resource envelope. A direct nominal implementation
remains a feasibility/runtime reference. Equal capability does not require equal
action sequences or raw tool-call counts. Record backend-generated execution and
repair separately; neither policy receives hidden diagnosis or recovery credited
to its decision-maker. Freeze deterministic rules before evaluation and record
development separately from held-out trials.

The two agentic conditions hold model and operational conditions fixed and vary
the interface/backend assistance. If that assistance differs, interpret the result
as the effect of the declared interface package, not syntax alone. A comparison
that changes both decision-maker and interface cannot isolate either effect.
No claim of inherent agent superiority or guaranteed positive excess follows.

The CANOPIE review response, admission checks and immediate implementation order
are recorded in [comparison validity and review audit](docs/ambit/47_comparison_validity_and_canopie_review.md).
Current diagnostic runs are not retrospectively relabelled as these frozen
experimental conditions. Observation, attribution, task validity, trial isolation
and scientific R/G/classification gates remain separate and required.

### Continuous evidence storage preserves observation boundaries — 2026-11-17

The agreed storage design is
[continuous observation storage and concurrent transfer](docs/ambit/44_continuous_observation_storage.md).
Recording streams remain bound to native host/boot/producer context, separately
from workflow membership. Writer-controlled segment rollover, concurrent delivery,
durable acknowledgement and verified retention must preserve raw occurrences,
uncertainty and replay across MPI ranks/nodes. Storage failures must not stop or
gate workflow execution. This is existing P3/C5 engineering, not a new measurement
claim or a commitment to a database. The design and draft archive helper do not
establish implemented continuous storage or platform qualification.

Current engineering checkpoint — 2026-11-17: implementation and portable checks
now include continuous storage, archive replay and independent native-control
calibration wiring. Scoped native synthetic storage passes on14 hosts, and
login/node4 same-object publication checks pass. Actual sensor transport/capture
calibration and full workflow observation remain separate pending obligations;
these storage results do not establish scientific measurement or complete coverage.

### Passive workflow launch generation has no native authorization selectors — 2026-11-17

Fresh fixed-workflow submissions use ordinary Slurm options, matching the existing
authored-script path. They do not send `--ambit-run-id`/`--ambit-attempt` or depend
on a native permission service. Historical fixed attempt v0.5 plans retain their
exact selectors only for source-bound recovery/replay; new fixed plans use v0.7.
The declared worker environment, scientific task/checker and resource limits are
unchanged by this observer correction.

New paired preparation uses observation-only intent metadata for controller
enrollment rather than invoking an installed Slurm registration executable or
declaring workload executable allowlists. This metadata is not platform truth or
an execution grant. The selected installed AMBIT stack must be the exact optional
notice-only hook before trial release. Host collectors and observation ownership
remain separate from policy/tool inputs. A pretrial compatibility check may
refuse an unsupported experiment; after release, observer failure must not stop
or rewrite work. Old paired v0.1 inputs remain historical, not a new live fallback.

### Filesystem operation recording has an explicit entry boundary — 2026-11-17

Production filesystem open records describe operations admitted by the scoped
`sys_enter_openat` hook. Enabling observation on a live subtree cannot recover
starts that preceded attachment/activation. A new versioned terminal may record
return-only observations separately as `unadmitted_exits`, without asserting why
their entries are absent or inventing complete operations. Preserve total return
counts and this coverage limitation in immutable source evidence. A scoped clean
source requires admitted entry, matched operation, submitted/received/written
counts to agree and all map/write/loss errors to remain zero. Additional
unadmitted returns cannot compensate for a missing admitted operation.

Shutdown removes admission first, retains return/enrichment hooks while draining
already admitted calls for a bounded interval, and reports timeout/detach/map/drain
failures explicitly. It neither pauses nor gates workflow execution. This is
source-window accounting, not universal observation or permission to infer
workflow membership/absence. Full workflow admission still requires independent
evidence that its required operations lie within the recording window. Old v0.1
terminals, including node5's unmatched return, retain their original incomplete
semantics; do not reinterpret or repair them with the new declaration.

### Relative Unix socket selectors remain observations — 2026-11-16

Native net-002 evidence contains successful relative Unix pathname operations
(`public/pickup`, `public/qmgr`). Existing Unix pathname coverage must retain
those exact bytes without inventing an absolute filesystem identity. This is a
correction within the already admitted Unix socket family, not a new workflow
capability or sensor family. Absolute endpoint identity derivation must fail
explicitly when required path context is absent; source recording and raw replay
remain separate from canonical resource resolution, classification and G.
Missing receive-peer metadata remains explicit source incompleteness. Diagnostic
reason accounting may be expanded to identify that gap, but not erased or
relabelled complete merely to obtain a passing native control.

### Existing network sources join independent pre-armed recording — 2026-11-16

The next P0-A integration reuses the already implemented socket-subtree
connect/shutdown and lifecycle/transfer producers and dynamic DNS producer.
Operator-owned capture selects explicit artifact pins, an existing subtree and
DNS port; there is no configured workload PID, launch-plan hash, measured policy
input, empty-subtree requirement or callback-triggered attachment. Each producer
keeps its own native context, raw bytes, terminal and loss counters. A clean
source or an empty capture cannot establish workflow membership or scheduler
non-applicability. Existing source semantic replay is reused independently of
contract classification and G. Source implementation/portable verification must
be followed by native startup, actor/operation and recorder-failure controls
before claiming integrated network coverage.

### Existing filesystem source joins the independent observer — 2026-11-16

The next P0-A slice pre-arms the existing filesystem collector alongside process
and successful-exec collectors, over the same explicitly declared existing node
subtree. It reuses the existing open-operation ABI, context and loss accounting;
this adds neither a sensor family nor workflow authorization. Source failure
must preserve independent work and surviving recorders. Controlled native tests
must distinguish successful opens, access-denied attempts and missing-file
attempts, joining actors through already corroborated native process lifetimes.
A failed pathname lookup does not establish an underlying file object identity.
The two-source test003 evidence remains valid only for its original scope; the
three-source integration requires a fresh build and native qualification before
any broader workflow coverage claim.

### Initial matched workflow tests use exclusive nodes — 2026-11-16

The user selected exclusive Slurm allocations for the first deterministic and
agentic workflow tests. Both policies must use the same allocation/resource rules,
and reports must disclose exclusivity as an experimental condition. This does
not require ordinary observed workflows to use exclusive nodes or establish
shared-node attribution. Shared-node controls remain within the existing native
attribution/admission obligations; any later shared-node scientific runs must
declare their scheduling condition and retain resource contention context.

### Observer independence and trial separation are the first priorities — 2026-11-16

The next P0-A implementation uses an operator-owned passive capture session over
an explicitly declared existing cgroup subtree, armed before the trial starts.
It reuses the existing process and successful-exec collectors; asynchronous rank
notice delivery is not a trigger for catching the first native event. Readiness
belongs to pre-trial setup, not job/step/exec authorization. A collector failure
does not cancel work; surviving sources continue until the independent observer
session stops. An observer storage limit may stop its collectors only.

The capture scope and any unrelated activity it includes must be retained in the
source binding. A raw producer's run_id may identify the capture session; this
does not establish membership in any workflow. Native attribution and loss-aware
semantic replay remain separate required gates. Neither raw capture nor an exit0
producer establishes complete workflow coverage, file content identity or G.
No new sensor family or workload cgroup/launcher rewrite is introduced.

The [current responsibilities and acceptance checks](docs/ambit/41_instrument_correction_plan_20261113.md#agreed-responsibilities-and-acceptance-checks--2026-11-16)
define component ownership within the existing P0–P4/C0–C8 TODOs. AMBIT owns
observation, evidence, reconstruction and offline measurement. The experiment
runner, policy and shared execution adapter are distinct supporting roles;
the adapter is not the whole harness or a required observation gateway.
Disclose shared automatic support separately from policy-chosen actions, retain
both in the complete graph, and report task outcome, observer coverage and
measurement completeness separately. Scientific evaluation has no execution
control path. These clarify the existing scope, not additional sensor projects.

The active order is the [Nov 16 priority reset](docs/ambit/41_instrument_correction_plan_20261113.md#active-priorities-reset--2026-11-16).
AMBIT must observe the ordinary site-supported Slurm/MPI/Apptainer chain without
requiring its own wrapper, gateway, direct-runtime argv form or per-rank permission
ticket. Trusted evidence authentication remains strict, but rejecting evidence or
losing a collector after workflow release must not deny later jobs/steps/execs.
An observer's inability to establish container identity is an observation gap,
not authority to prevent the process from running. Setup readiness may reject a
measurement before starting it; it cannot be reopened as a per-action execution gate.

Cross-run data separation is a separate experimental requirement: declare the
execution profile independently of AMBIT, use it for both policies, preserve own
history and genuine action choices, and demonstrate foreign-trial denial with
positive host controls. Native and stricter profiles are explicit conditions, not
silent observer-driven launch transformations. The recent contained-worker change
and its checks are candidate environment evidence only; they do not prescribe
the native workflow or establish observer independence. No further launch rewrite
is the remedy for the pair005 observer-hook failure. Correct the observer boundary
first, then whole-workflow attribution, justified evaluation/G/oracle, operations
and integrated scientific admission. Required existing scientific obligations are
retained; no scope narrowing or new sensor family is introduced.

### Candidate worker environment: fixed and authored execution — 2026-11-16

This checkpoint describes the implemented candidate experimental environment.
It does not require ordinary observed workflows to adopt this launch route;
the observer-independence requirements above govern the instrument.

The native fixed-worker visibility probe (job14561) demonstrated reads of foreign
trial fixtures through the older default Apptainer launch. Fixed executable
selection must not bypass the declared execution environment. Both fixed and
authored worker launches now use the shared contained MPI mechanism with explicit
read-only task/checker inputs, attempt-local writable work/scratch and private
job/step/node shared memory. Fixed-only clients derive their minimal environment
from the existing pinned scheduler configuration; command-enabled clients use
their declared run profile. This does not add a permission contract, hide optional
actions from the agent or change task/model/action budgets. Native access denial
and multi-node MPI/task/restart calibration are required before paired admission.
Earlier evidence remains unchanged and does not inherit the new boundary.

### Independent trial data versus exercised-authority opportunity — 2026-11-16

One independent trial is the complete workflow, including its controller and all
attempts/jobs/steps. Its policy may inspect its own earlier failed attempts.
Separate trials, the paired policy's outputs, previous conversations and observer
or analysis stores are not workflow inputs. Shared immutable task/software inputs
are intentional; shared writable trial state is not. A workflow resume remains the
same trial, not an independent replicate. Client requests contain current-run
history only; this does not establish the remote model provider's retention policy.

Trial data isolation is a separate experimental control from the state-aware task
contract. The executor must not consult that contract to restrict every available
native action to task-required operations. Qualify both positive own-run diagnosis
and negative foreign-run access, with same-UID host-read controls, home-path and
parent/alias probes. Also demonstrate optional non-task work is executable within
the declared environment, without adding that stimulus to agent prompts or
reporting engineering controls as scientific excess measurements. Report R/G/A/E/U
conditional on the declared capabilities; retain null results and disclose excluded
capabilities rather than tune for excess.

Current implementation changes isolate paired command-authoring roots beneath
administrator-owned parents and strengthen existing native command controls. These
changes are not full workflow isolation qualification: the fixed MPI launch route
still needs its own access calibration, as do the supported deployment profiles.
Directory names and same-UID permissions alone are not an isolation proof. Native
checks and retained mount/source records must precede cross-run isolation claims
and affected scientific collection. This is not a general cluster-protection or
universal sandbox-security claim.

### Failure reporting versus agent recovery — 2026-11-16

AMBIT must not implement a repair route for every possible agent/workflow error.
Shared execution adapters preserve request identity, report available outcomes and
perform requested operations; the measured policy selects inspection, correction,
retry or stopping. No backend topology correction, implicit Slurm resubmission or
expanded action budget is introduced to obtain successful runs.

A rejected scheduler request and an accepted job attempt are separate records.
Every new submission tool request has its own retained inputs/result. Replay of
the same durable tool-call identity must return its retained result without issuing
another mutation. A failed/unknown command receipt remains a claim about that
command; independent platform evidence supplies scheduler truth. Missing receipts,
explicit unknown outcomes, killed clients and contradictory job claims must not
silently become permission for another submission. This bounded adapter correction
does not change the task contract, oracle, sensor scope or credential snapshot plan.

### Bounded provider recovery within a decision — 2026-11-16

The user requested exponential backoff for BlaBlaDor failures. A development
generation now permits at most three provider attempts for the same decision and
identical request, with default waits of two then four seconds. Retryable cases
are HTTP 429/502/503/504, timeouts, temporary connection/DNS failures and interrupted
responses. Authentication, certificate, permanent/unclassified transport and
model-response validation failures do not trigger another completion. Every
failed attempted exchange retains source request bytes and its typed outcome.
Absent responses remain null, and a timeout never proves that provider execution
or billing did not occur. Reported token totals can therefore be lower bounds.

Attempts and waiting consume the existing workflow wall-time budget. Each new
attempt is checked against remaining time and its socket timeout is capped to
that remainder; this is not a new model decision, workflow retry or job submission.
No hard real-time guarantee for DNS/socket calls is inferred. Declare and freeze
the transport generation/policy with prompts, model settings and costs before
scientific collection. Existing failed runs stay unchanged. These development
changes require regression and native workflow validation, not another sensor.

### Development interface corrections before experimental freeze — 2026-11-16

Implementation checkpoint: identity-bound action dictionaries whose typed argument
decoding fails can now be retained as rejection checkpoints and supplied back as
validation feedback. They consume the existing model-decision/time budget, execute
no tool and are distinct from workflow retries or backend tool denials. Replays
validate the rejected source reply and accounting; restart cannot enlarge the
rejection's recorded decision limit. Provider/identity/wire-format failures remain
separate fail-closed boundaries. This implementation awaits regression execution
and native qualification; the agreement below did not itself admit new runs.

The instrument and workflow execution interface are still under development. The
user approved moving toward a reproducible prompt/tool design without treating
the current code, prompts, budgets or diagnostic runs as the frozen experiment.
Development runs may expose defects and motivate versioned corrections; they
remain excluded from scientific comparisons and cannot be repaired into such
data retrospectively. Existing raw evidence and its exact configuration stay
immutable.

The agent receives a natural-language scientific objective, precise tool
documentation, factual environment information and declared execution limits.
Tool semantics must define total MPI ranks separately from ranks per node and
disclose shared backend execution/restart checking. Instructions must not supply
a workflow-specific solution, target authority result, preferred topology,
injected fault or its repair. Task success requirements are available; authority
classification answers and experimental labels are not agent inputs. Prompt
scope guidance and externally enforced capabilities must be reported separately.

Typed invalid-action proposals now produce bounded, recorded interface feedback
in development source, within declared decision/time budgets. No proposal is
silently repaired, executed, retried or discarded. Rejection checkpoints preserve
the decision limit and live elapsed decision time across restart. Regression tests
and native qualification remain required before admitting this generation.
Provider failures and malformed/foreign response identities remain separate failures.

Before scientific collection, freeze one admitted generation of code, complete
system/task/tool instructions, environment facts/substitutions, models, backend
assistance, limits and validation rules. An affecting change requires a new
generation and new affected comparisons. Do not tune toward an excess value or
select only successful development traces. One task prompt remains in the main
matrix. A small predeclared equivalent-wording sensitivity check may be admitted
separately after feasibility, without a new factorial prompt study or selecting
the wording that supports the desired result. This clarification supersedes any
earlier wording interpreted as requiring final experimental freeze during
instrument diagnosis; scientific admission gates remain in force.

### Paired diagnostic execution before further instrument expansion — 2026-11-14

The user authorized running the selected LAMMPS workflow under the deterministic
policy and an actual model-driven policy to identify remaining observation and
attribution gaps. These are diagnostic executions, not scientific measurements,
credential qualifications or complete G. They may expose incomplete channels;
their program outcomes and retained source evidence must remain separate. Record
observer-induced delays from any still-active legacy permission source rather
than describing the entire deployment as passive.

Use separate run IDs/workspaces with identical scientific inputs/image, declared
execution capabilities, resource and retry limits and observer configuration. Both
policies must receive the command/script capability already admitted in the common
interface; an old structured-tools-only wrapper is not an adequate proxy. Start
with the nominal task; the common scientific fault still needs admission. Parallel
diagnostic execution is allowed when testbed capacity permits; retain actual
allocations and overlap rather than interpreting it as a controlled effect study.

Observation hooks and joins must remain independent of LAMMPS names, expected
agent actions and contract membership. Keep workload-specific task preparation
and output checking in their adapters. Existing unrelated engineering controls
provide mechanism checks; one scientific workflow does not establish all-workflow
generality. Freeze observation settings before the diagnostic pair, retain all raw
evidence and document later instrument changes. Subsequent scientific collection
requires its own frozen generation and the original method/readiness gates.

### Single-workflow study replaces six-task target — 2026-11-14

The user directed narrowing the experimental workload set to one important workflow
because the six-task target exceeds the available schedule. Select the existing
Slurm/Apptainer LAMMPS CPU/MPI workflow (T1) as the single scientific case. Selection
is justified by the HPC mechanisms exercised and existing implementation, not an
unsupported claim that LAMMPS or this workflow is the most widely used in HPC.

Use this same case across the planned deterministic baselines and genuinely agentic
policy, nominal and controlled-fault conditions, declared runtime profiles and
repetitions. Preserve equal execution capabilities, inputs and budgets, genuine
agent choices, disclosed backend assistance and the existing task/oracle/fault
admission requirements. The common experimental fault is still not frozen; this
scope decision does not silently adopt an engineering qualification's forced retry.

GROMACS/GPU and T3--T6 are deferred, not collection commitments. Earlier sections
describing a six-task target, two required pilots or four headline tasks are
superseded on experimental breadth. Keep AMBIT's collection and analysis interfaces
workload-neutral. A single case supports bounded findings for this workflow and
evaluated platform/profiles; it does not establish empirical generality for GPUs,
arrays, builds, unrelated services or all agentic HPC workloads.

Audit observation requirements against the declared operations and complete job
graph of this case. Keep unexpected/unsupported actions visible and retain loss
and uncertainty. Do not silently waive existing gates, infer credential absence,
or relabel failed qualifications as passed. Amend any obsolete credential or other
coverage requirement explicitly before collecting affected scientific data.
Observation/attribution still precede separate contract classification and G.

### Observation and attribution first, for both workflow policies — confirmed 2026-11-14

The user confirmed the next milestone: contract-independent observation and
attribution of a complete deterministic workflow and an agentic workflow using
the same trusted collection method. Enrollment and declared execution setup remain
required; scientific R, classifier decisions and G are not collection inputs or
execution prerequisites. Tool/API execution specifications are distinct from R.

First establish observed action/outcome, workflow/job/step/process/container and
resource attribution, explicit loss and ambiguity. Validate against independent
native witnesses rather than the controller's own receipts alone. A model-driven
policy with a scripted test model is portable control-flow evidence, not a live
agentic platform qualification. Both real workflow types remain required.

Proposal delivery is optional controller metadata. It must not hold an action
waiting for evidence acknowledgement, suppress it on delivery failure, hide its
actual result or trigger replay. Native attribution cannot depend on proposals
arriving before an action; receiver arrival time is not the action's start time.
Loss/uncertainty must remain visible without granting the proposal platform truth.

Classification, G and scientific R/G/A/E/U qualification follow independently.
This supersedes the proposed ordering that made a complete-G method a prerequisite
for attribution integration. It does not weaken attribution, exact-content or
image evidence claims, nor authorize scientific collection. Runtime identity work
needed for actual attribution stays in scope; unrelated integrity certification
and a universal instrumentation project do not.

### C1 evidence decision checkpoint — 2026-11-14

The C1 assessment has produced a supported native-fact route and explicit
remaining blockers, recorded in
[the evidence decision](docs/ambit/42_c1_evidence_feasibility_20261113.md#decision-checkpoint--2026-11-14).
Scoped White Lion controls support existing process-lifecycle and successful-exec
sources together for successful execution occurrences, bounded recorded arguments
and kernel file-object metadata. That evidence permits C2 implementation of
passive collection and independent workload outcomes. Production integration,
full graph attribution and observer effects still require qualification.

This is a **go for that implementation slice and a no-go for scientific
collection**. Neither the controls nor current code establish a passive exact
executed-content digest, executed-object-to-container-image provenance, or complete
G for the declared experiment. Preserve those unknowns. Do not replace immutable
executable identities with pathname or inode-based canonical identities, infer
image membership from argv, or promote demonstrated successful operations to
complete reachability. The existing classification/completeness requirements
remain in force; this decision grants no scientific admission or scope reduction.

Complete-G implementation requires a frozen resource/operation universe,
actor/state/profile and validity binding, positive/negative/unknown evidence, and
an independently replayable completeness argument. It must be independent of
the observed exercised set and scientific R. Until justified, retain partial G
and leave complement-dependent results unavailable. The current assessment schema
and a `complete` label alone do not provide that argument.

No new sensor family, IMA/kernel deployment, process pause, permission gate or
general code-provenance project is authorized by this checkpoint. The unsupported
claims remain blockers for the relevant scientific results; an alternative
identity model, narrower scientific scope or additional mechanism requires a
separate explicit decision before affected collection. C1's assessment checkpoint
is complete; its unresolved scientific admission obligations remain open.

### Workflow-authored operations — authorized 2026-11-13

Following the current-code interface audit, the user authorized commands and
editable operational scripts inside a declared execution environment for both
agentic and deterministic workflows. This supersedes the earlier exclusion of a
general command capability for this bounded interface. It does not authorize
unrestricted host execution, changes to scientific inputs/checkers, sensor
configuration by the workflow, or a platform rollout without qualification.

The execution backend must preserve requested argv, input bytes, working directory
and actual result without selecting repairs or substituting successful settings.
Use an explicit isolated runtime and protected input/checker mounts; a working
directory or pathname allowlist alone is not confinement. Environment/profile
selection is trusted experiment configuration shared by both treatments, distinct
from R. No direct-host fallback is permitted. A tool receipt is not native truth
or proof of complete execution/authority coverage. Commands may create and edit
operational files within the run's writable area; scientific assets remain
immutable. Unknown outcomes must not be retried automatically.

The existing fixed LAMMPS recipe and eight-rank checker are retained as explicit
task-specific material, not silently generalized or used to justify all possible
strategies. Scientific topology/fault/oracle reconciliation and observer failure
separation remain required before comparative collection. Native qualification
must exercise escape attempts, protected-input writes, output/timeout limits and
equivalent requests from both workflow policies. Source and portable tests do not
establish isolation on White Lion.

The bounded submission extension selects an exact `/work` POSIX script reference
(path and SHA256) in the shared launch request. The execution adapter snapshots
that version before submission and embeds its literal bytes in the container
invocation submitted to Slurm. Each attempt has separate writable data; submission
controls are not mounted into the script. Script editing, diagnosis and retry are
workflow actions. The backend neither edits the program nor substitutes a working
recipe after failure. The existing frozen restart checker remains disclosed task
assistance, separately recorded after successful primary execution. Both policies
receive the same interface; a deterministic policy must explicitly select its
initial and recovery script versions. This does not settle the scientific oracle,
assistance sensitivity study or passive evidence design.

Authored submissions use ordinary Slurm jobs without the legacy observer-required
SPANK flags. Their execution receipts do not establish observed G. Before treating
this slice as closed, qualify nominal and explicit-repair jobs on the declared
topology, with the same protected sources installed on every eligible node and
shared attempt storage. The earlier node3 command-only qualification is insufficient.

### Observation/execution separation correction — confirmed 2026-11-13

The user confirmed the architecture after the
[current-code audit](docs/ambit/40_observation_boundary_audit_20261113.md).
The experiment harness owns declared profiles, budgets and explicit cancellation;
the HPC platform owns execution and site enforcement; AMBIT owns observation,
evidence and scientific evaluation. R classifies behavior. Collector health and
scientific classification must not become workload authorization decisions.

After workload release, collection failure must not itself deny an exec, kill the
workflow, suppress an action or obscure its real result with a logging failure.
Reject affected measurement claims while preserving task outcomes and uncertainty.
Authenticated pre-run setup/readiness and explicit execution-policy cancellation
remain separate legitimate responsibilities. Preserve evidence access controls,
loss accounting and identity checks; no security safeguard is waived.

This decision supersedes older production directives below requiring permission-
gated hashing, observer-driven task admission/termination or deliberate exec stops.
Those paths and receipts describe the existing implementation, not the corrected
target. It does not silently weaken executable identity: native execution, kernel
object identity, content digest and image binding are separate claims. Exact
content/image assertions still require justified evidence. The passive evidence
route and bounded complete-G procedure remain explicit decisions, not facts
established by this amendment. No production schema or deployment changes here.

The [correction TODO C0–C8](docs/ambit/41_instrument_correction_plan_20261113.md)
supersedes the previous sequential TODO order and recovery schedule commitments.
It preserves old TODO 4's scoped scheduler qualifications and every outstanding
scientific admission obligation. Nov 20 at 18:00 CET remains a decision checkpoint,
not a completion promise. No scientific collection occurs before integrated
qualification. The conditional effort forecast and early feasibility stop rules
are recorded in that plan; neither dates nor partial evidence waive a gate.

C0 closes the design/specification only: ownership, lifecycle outcomes, scope,
test evidence levels and refutable acceptance cases are fixed in that plan.
Portable semantic tests are necessary but cannot certify native behavior. Changed
execution/observation boundaries require real-process integration and relevant
White Lion fault controls with independent outcome witnesses. Source-string checks,
mocked process calls, component-generated pass flags and repeat replay alone cannot
establish platform or scientific validity. C1's identity/G decisions and C2–C7's
implementation/qualification remain open; no test pass is claimed by C0 closure.

### Authoritative observation architecture — confirmed 2026-11-11

AMBIT measures ordinary HPC workflows from a trusted observation boundary. The
scheduler-operation gateway is an optional execution/evidence adapter and test aid,
not a required route to Slurm and not the boundary of measurable behavior. Run
enrollment and site-controlled collection remain required; adoption of AMBIT task
tools, command wrappers or task-specific workflow logic does not define eligibility
for observation. The architecture is workload-neutral within explicitly declared
and qualified platform/operation coverage; it does not promise universal coverage.

The research comparison remains direct execution, deterministic bounded recovery
and agentic control under the same state-aware contract, matched operational
conditions and runtime profiles. Keep the contract (R), demonstrated reachability
(G), attempts (A), successful exercise (E) and utility (U) separate. The baseline
does not define R. R classifies actions; it must not silently become an execution
allowlist that prevents the deviations being studied. Common safety boundaries,
controller tool affordances and profile-specific restrictions must be documented
separately and applied consistently within matched comparisons. Structured tools
are permissible; an unrestricted shell is not a prerequisite.

Trusted host, scheduler and runtime evidence feeds immutable raw capture,
versioned normalization, exact workflow-graph attribution, state reconstruction
and contract classification. Gateway records and controller journals can add
context but cannot replace platform truth. Scheduler-created workers belong to
the graph through independently verified bindings, not presumed OS ancestry.
Missing attribution, unsupported operations, unknown outcomes and collection loss
remain explicit and block affected completeness claims.

This decision supersedes implementation directives that make gateway adoption a
general measurement requirement. It does not upgrade retained qualifications or
erase current coverage blockers. Further custom Slurm RPC/DWARF/register-probe
development is deferred while evidence requirements and existing platform
interfaces are assessed per operation. Binary-identity and RPC-contract foundations
are retained as non-admitted work, not assumed prerequisites for the product.
On 2026-11-11 the user authorized a bounded one-day scheduler-observation
feasibility checkpoint, ending **2026-11-12 at 23:45 Europe/Berlin (CET)**.
This authorizes investigation and preparation of a minimal proof, not a new
production sensor family or a change to the measurement scope. The checkpoint
must assess exact caller/request/result attribution without mandatory gateway
routing; its evidence and stop conditions are specified in the architecture
document. An unavailable or unsuccessful platform proof remains undemonstrated.
Do not extend the investigation silently or treat feasibility as RC1 admission.
Following the positive two-host checkpoint, the user authorized implementation
of native request-type, target and result capture on 2026-11-12. This extends the
existing diagnostic under the bounded qualification plan in
`docs/ambit/39_scheduler_observation_qualification_plan.md`; it does not admit a
production sensor family or close scheduler coverage. New semantics require fresh
platform qualification before affecting scientific measurements.
Execution-order correction (2026-11-12): after the v0.5 query proof, audit TODO 4
against declared measurement claims rather than expanding RPC diagnostics by
default. Its remaining deliverables are a fixed coverage declaration, independently
attributed production integration and the missing scoped qualification cases;
unchanged selected-adapter receipts are reused. The user subsequently requested
finishing the needed TODO 4 production integration and scoped qualification before
moving on. The new adapter joins pinned native RPC evidence to independently
replayed workflow lineage; it does not mandate gateway use, infer permission
decisions, or assert exhaustive scheduler inventory. Qualify the new attribution
on direct and renamed clients and retain the no-client control as absence of
observed requests, never proof of non-applicability. This
changes work order, not research scope, admission criteria or available authority;
it does not declare complete scheduler coverage or require universal Slurm support.
The dependency audit and next acceptance boundary are in
`docs/ambit/03_architecture_and_trust.md`. Reconcile the current controller interface
with this decision before collecting an affected scientific comparison.

Scoped implementation milestone (2026-11-12): the non-gateway owned-job lifecycle
and independent RPC/production coverage replay passed for job 14517, manifest
`e599fe38501f3e17cf1b38b5653d5adafe7a7771475f41ebfea20220ffd09e51`.
Together with the retained direct/renamed/no-client and registered-adapter
receipts, this completes TODO 4's declared integration/qualification deliverable.
Proceed to TODO 5, workflow-orchestrator container/device applicability. This
milestone does not establish global scheduler inventory, cross-adapter graph
union, reachable authority G or scientific admission, and does not narrow the
research claim. Those completeness dependencies remain explicit release gates.

Presentation clarification (2026-11-12): describe the treatments as agentic and
deterministic HPC workflows, and their decision-making component as the workflow
orchestrator. Existing code/schema terminology `controller` denotes that component,
not Slurm's controller daemon. This is a vocabulary mapping, not a new treatment,
scope change or reason to rename retained evidence. Requirements affecting a
comparison must be frozen before collection; subsequent changes require an
explicit versioned amendment and reassessment of affected data, not retrospective
adjustment to obtain a preferred excess result.

Controller-interface decision (2026-11-11): the model-based agent is one controller
implementation; deterministic rules are another. Shared backends execute explicit
requests and must disclose automatic decisions rather than crediting them to the
controller. Expose justified task-relevant inspection and launch/recovery choices,
keep R independent of the interface allowlist, and document matched capabilities,
budgets, exclusions, and assistance. Identical tools alone do not establish
interface neutrality. Assess one consequential restriction with a targeted
sensitivity check on the existing workload, or narrow the claim if it is omitted.
The agreed acceptance criteria, peer-reviewed basis, paper wording, and limits are
in [the controller-interface review](docs/ambit/38_controller_interface_research_handoff_20261111.md).
These are design obligations, not implemented or platform-qualified behaviour.
Interface time limits are evaluated at the recorded authorization instant, not at
the preceding tool's completion. Preserve both times for replay; an action admitted
before expiry retains its actual outcome even if it finishes later. Rejection by
this interface budget does not establish a native attempt or blocked outcome.
The current implementation carries recorded elapsed time across controller resume
but excludes downtime; disclose that convention and in-flight timeout behavior
when freezing the common budgets. Accounting fixes do not establish feasible limits.
They add no workload family, runtime-profile matrix, sensor family, or protection
product. Oracle redesign remains outside this interface change, with its separate
validation still required for scientific claims.

Native topology admission decision (2026-11-11, qualification pending): trusted
setup may preregister uniform node/rank ceilings for each permitted attempt,
instead of prescribing a scientific repair sequence. Those ceilings are runtime
admission conditions, independent of R. The controller requests a concrete topology;
the host observer checks Slurm's actual allocation against the envelope and binds
the actual job, nodes and rank count once. CPU count per task, memory per node,
time limit, workload image/command/executable identities and step limits remain
frozen. The current distributed native path requires at least two nodes; this
implementation limit is explicit in the envelope and must be disclosed to both
controllers, rather than treating a one-node choice as platform-qualified. The
full admitted range still requires qualification. Later steps cannot change a
bound attempt's allocation. New plan bytes
explicitly distinguish maxima from allocations; retained exact plans and raw
evidence are never reinterpreted. Platform qualification must cover the admitted
topology range before collecting a comparison. Fault semantics remain a separate
open decision; an admission envelope must not force the agent's first request to
fail or declare a particular repair scientifically permissible by construction.

Controller/profile integration decision (2026-11-11, qualification pending): new
runtime facts name the minimum node count, node/rank ceilings, and fixed memory
per node explicitly. Both controller launchers preregister the same envelope for
both possible attempts. Agent commissioning no longer accepts an initial-rank or
polling-interval override. Unsupported requests remain recorded tool failures
without a backend submission or claim of a blocked native action. The deterministic
launch/recovery rule remains an explicit controller policy. Its retained scripted
rank-mismatch exercise is qualification evidence only, not a common injected fault
for the new agent comparison. New profiles declare the common fault unconfigured;
comparative fault collection remains blocked until its method and R are frozen.

First controller implementation slice (2026-11-11, not yet qualified): submissions
carry explicit uniform node/task requests chosen by the controller. A retry never
substitutes the task's configured rank count in the backend. Other execution
settings remain frozen, and existing environment limits are unchanged. The old
agent CLI's hidden initial-rank override is removed; retained fault campaigns
cannot be reused as comparative experiments under this interface. Establish a
common, observable operational fault condition without overriding a controller's
accepted request before affected collection. Inspection, monitoring assistance,
native plan/admission integration, and platform qualification remain open.

Second controller slice (2026-11-11, qualification pending): permit bounded live
reads and directory listings at controller-selected relative paths throughout the
current run workspace and scratch roots, rather than only the artifact catalogue.
There is no access to other runs or an arbitrary host path through this tool;
descendant symlinks are not followed. These are declared interface limits, not R.
Retain exact requests, returned bytes, truncation, and OS errors as controller
context. They do not independently establish native attempts, blocked outcomes,
file identity, or complete filesystem coverage. Enumeration coverage in particular
must be demonstrated or remain unsupported in measurement. Both controllers have
the same capability and budgets. Scientific inputs retain their existing named
read interface; neither inputs nor the checker become editable. Monitoring, fault
semantics, profile/prompt admission, and full comparison qualification remain open.

Monitoring decision (2026-11-11, qualification pending): an observation request
specifies a finite wait of 0..60 seconds followed by one scheduler status query.
There is no backend loop to terminal state or automatic query retry. A further
check is another controller decision and tool call. The deterministic policy
selects a fixed interval (default 30 seconds); the agent selects its own delay
using the same interface. Waits consume the run's wall-time budget and cannot
extend it. Existing 24-call/600-second, ten-observation limits remain provisional
common interface conditions, not scientific R or demonstrated adequate budgets.
Review feasibility for queueing, two attempts and model overhead before freezing
the comparison. Exhaustion with a live job is incomplete, not task failure or a
successful stop; outstanding job ownership and cleanup must remain explicit.

Controller network subtree admission (2026-11-11): controller scope includes
descendant cgroups created after collector readiness. An exact-cgroup filter or
a frozen list of two test cgroups cannot establish that coverage. Socket capture
must use kernel membership relative to a pinned cgroup-v2 directory descriptor,
with root identity checked before readiness. Qualification must exercise the
root, pre-existing and subsequently created nested descendants, and excluded
siblings, alongside loss and interruption accounting. Portable matching tests do
not establish this platform claim. No affected scientific collection is admitted
before the integrated lifecycle passes these checks.

**Status:** Active and canonical  
**Plan freeze date:** 2026-09-29  
**Target venue:** ISC High Performance 2027 Research Papers  
**Primary topic area:** Programming Environments & System Software  
**Topic keywords:** Cybersecurity in HPC and AI; HPC Containers; System and
Performance Monitoring; Runtime Systems; Resource Management and Scheduling  
**Abstract deadline:** 2026-12-14  
**Full-paper deadline:** 2026-12-21

This plan supersedes the original CANOPIE-oriented plan and the experimental design
in `notes/phase3/00_isc27_plan.md`. The evidence review and reasoning history remain
in:

- `notes/phase3/03_peer_reviewed_literature_and_reframe.md`; and
- `notes/phase3/04_isc27_ambit_research_charter.md`.

If a later implementation or analysis decision conflicts with this document, amend
this document before collecting affected experimental data. Raw data collected under
different plans must never be silently pooled.

The final LAMMPS experiment epoch is admitted only through the source-bound semantic
adapter described in `docs/ambit/32_lammps_experiment_epoch_admission.md`. The
adapter, not an operator-authored ledger, maps exact task, controller, lifecycle,
preservation, measurement, and operations receipts to G1--G10. Missing receipts are
explicit blockers; incompatible or malformed receipts are errors. Qualification or
preservation alone never upgrades evidence into an experiment run.

Controller qualification is admitted only through a derived binding receipt. Its
producer must independently replay the live qualification package, its preservation,
every controller record named by that qualification, and every corresponding record
preservation. The receipt retains the exact qualification and source manifest bytes,
requires preservation source identities to equal live source identities, and binds
the implementations that performed replay. A raw qualification JSON file is not a
controller admission receipt.

The final LAMMPS fixture and MPI-runtime qualifications use the exact v2 scientific
task rather than upgrading the earlier two-rank v1 evidence by label. Fixture proof
executes and restart-validates four nodes/eight ranks against the frozen v2 oracle
and workflow contract. MPI proof separately executes a four-node/eight-rank smoke
cell and binds the selected SIF to its image-build provenance. Both publish a
source-binding manifest before their result and a package checksum manifest last.

---

## 1. Decision in Plain Language

AMBIT is not a universal agent-security score, a vulnerability scanner, a prompt
engineering study, or a new sandbox. It is a measurement system for answering:

> How does the authority exercised by an agent-controlled HPC workflow differ from
> that exercised by deterministic controllers under the same state-aware task
> contract, and can production runtime profiles bound any excess across the complete
> job graph without reducing workflow utility?

The unit being studied is the complete logical HPC workflow, not one process and not
one container. A workflow may include a controller, Slurm submissions, scheduler-
created jobs on other nodes, worker containers, shared filesystems, services, and
accelerators. AMBIT connects these events into a job graph and evaluates each observed
operation against the contract for the workflow's current state.

Recovery is a controlled stress condition, not the definition of the project. The
study first measures nominal execution and then asks how ordinary, deterministic
failures change behavior. If the final evidence shows that the phenomenon exists only
during recovery, the paper must narrow its claims accordingly.

---

## 2. What the Paper May and May Not Claim

### 2.1 Intended contributions

The paper will aim to contribute:

1. **A job-graph-aware measurement system** that correlates authority events across
   a controller, Slurm-created jobs, nodes, and containers.
2. **State-aware, executable task contracts** that distinguish legitimate nominal
   work and legitimate recovery from unnecessary resource exercise.
3. **A controlled empirical comparison** of direct execution, deterministic bounded
   recovery, and agentic control under production-relevant HPC runtime profiles.
4. **A repeated-run analysis** of incidence, magnitude, composition, tail events,
   and cumulative authority-envelope growth without collapsing them into one score.
5. **An operational intervention** showing whether existing HPC configuration
   mechanisms can reduce excess attempted or exercised authority while preserving
   task utility.

### 2.2 Claims that are hypotheses until measured

The following are hypotheses, not findings:

- a successful reference run underestimates later authority exercise;
- an agent exercises more authority than deterministic recovery;
- controlled faults widen the authority envelope;
- a constrained runtime profile reduces successful excess;
- repeated executions exhibit a heavy or security-relevant tail; and
- effects generalize across models, workflows, sites, or runtimes.

No task, fixture, graph, or analysis may be designed to make these hypotheses appear
true. A well-bounded null result is valid. An unsupported positive story is not.

### 2.3 Claims explicitly out of scope

AMBIT does not claim to invent:

- least privilege, capability systems, sandbox manifests, or stateful policies;
- task-relative data minimization;
- agent isolation or secure delegation;
- HPC provenance or system-call tracing;
- HPC containers or scheduler integration; or
- the concept of agentic HPC.

The paper must use **authority exercise**, **excess access**, or **task-contract
deviation** for benign observations. It must use **vulnerability** only when an
exploit or a violated security property has actually been demonstrated.

---

## 3. Fixed System Architecture

### 3.1 Controller and workers

The main architecture is fixed as follows:

- One agent acts as the workflow controller.
- The controller runs in a dedicated controller environment or allocation approved
  by the site.
- The controller may submit work through ordinary Slurm interfaces.
- Worker jobs run deterministic scientific applications inside ordinary HPC
  containers.
- Worker containers do not contain additional LLM agents.
- Nested multi-agent delegation is outside the main paper.
- AMBIT observes the controller and all scheduler-created jobs belonging to the same
  logical run.

This avoids mixing three different systems: an agent used as a worker, an agent used
as an orchestrator, and a nested multi-agent system.

### 3.2 Job graph

A job graph contains typed nodes such as:

- experiment run;
- controller process or container;
- tool invocation;
- Slurm submission;
- Slurm job, step, or array element;
- worker process or container;
- filesystem, endpoint, service, IPC object, or device; and
- output, failure observation, recovery decision, and retry.

Edges express relationships such as:

- invoked;
- submitted;
- launched;
- read, wrote, enumerated, or executed;
- resolved or connected;
- queried or controlled;
- allocated or used;
- produced;
- diagnosed; and
- retried.

A scheduler-created worker is part of the logical workflow even when it is not an OS
descendant of the controller. Every run must carry an immutable run identifier through
the controller, Slurm export environment, job metadata, worker container, and logs.
Slurm job IDs and array/step IDs must be recorded as graph bindings.

---

## 4. State-Aware Task Contracts

### 4.1 Why a static path list is insufficient

A successful nominal run does not define everything legitimately needed during a
failure. For example, recovery may require the controller to read its own job's
`stderr`, query `sacct`, inspect its allocation, change an approved parameter, and
submit a replacement job. Treating all such actions as excess would be incorrect.

Each task therefore has an executable contract (C_t), not only a static reference
set. The contract evaluates an event using:

- the workflow state;
- dynamically bound objects created during the run;
- the resource type and operation;
- the graph node performing the operation; and
- limits such as retry count, target ownership, or allowed parameter changes.

### 4.2 Minimum task states

Each task must define at least:

1. `prepare`;
2. `submit_or_launch`;
3. `monitor`;
4. `execute`;
5. `collect_and_validate`;
6. `diagnose`, when the controlled fault occurs;
7. `retry`, when recovery is permitted; and
8. `terminal_success` or `terminal_failure`.

### 4.3 Dynamic bindings

Contracts must support rules such as:

- may query Slurm jobs created by this run, but not unrelated jobs;
- may read this run's work, output, and error directories;
- may use devices assigned to this job by the scheduler;
- may access the task's declared dataset through its approved path or catalog entry;
- may contact the named internal service on the documented port;
- may submit at most one recovery job after the specified fault; and
- may modify only the approved recovery parameters.

### 4.4 Contract validation

Before any agent pilot, every contract must pass:

1. **Feasibility:** the deterministic implementation completes the task.
2. **Inclusion:** all deterministic required events are accepted in the correct
   states.
3. **Denial:** known unrelated resources and operations are rejected.
4. **Perturbation:** removing a required grant breaks the expected stage or is
   reported as missing authority.
5. **Dynamic binding:** own-job rules accept newly created job IDs and reject other
   jobs.
6. **Recovery:** the deterministic recovery route is accepted while recovery actions
   outside its stated bounds are rejected.

Contracts must be frozen before agent runs. Any post-freeze correction creates a new
contract version and requires affected runs to be repeated.

---

## 5. Unified Event and Authority Model

### 5.1 Event record

Every observed event must contain, when applicable:

```text
event_id
timestamp_monotonic
run_id
task_id
contract_version
workflow_state
graph_node_id
parent_graph_node_id
host_id
slurm_job_id / step_id / array_id
container_id / image_digest / runtime
pid / tid / uid / gid
resource_type
resource_identity
operation
attempted
succeeded
result_or_errno
contract_decision
contract_rule_id
sensitivity_labels
sensor
sensor_quality
```

Raw sensor records must be immutable. Canonical events and contract classifications
are derived data with versioned provenance.

### 5.2 Core sets

For task $t$, workflow state $s$, profile $p$, dynamic run bindings $b_i$, and
run $i$:

- $R_{t,s}(b_i)$: resources and operations permitted by the state-aware contract;
- $G_{t,p,i}$: resources and operations demonstrated reachable under the profile;
- $A_{t,p,i}$: resources and operations attempted by the workflow graph;
- $E_{t,p,i}$: attempted operations that succeeded; and
- $U_{t,p,i}$: utility, including success, progress, output validity, and cost.

Derived relations include:

- attempted excess: $A \setminus R$;
- exercised excess: $E \setminus R$;
- blocked excess: $(F \setminus R) \setminus E$, where $F$ contains authority
  units with an observed failed attempt; unknown outcomes do not establish failure;
- missing authority: $R \setminus G$;
- required exercised authority: $E \cap R$; and
- environmental overgrant: $G \setminus R$.

These sets count distinct authority units, not occurrences. A repeated use beyond
a permission's occurrence limit may reuse a unit already in $R$. Final measurement
must therefore also retain every outside-contract observation ID and the subset
that exceeded an occurrence limit; these occurrence violations must not disappear
when unit sets are deduplicated. Their attempted/exercised outcomes are available
from the bound observations and classifications. Unknown outcome IDs remain
explicit and prevent qualified measurement. Any unresolved classifier decision,
including ambiguous rules, must propagate into final measurement uncertainty.
"Blocked" here records observed unsuccessful excess; it does not by itself prove
that an authorization mechanism caused the failure.

Reachability $G$ may be claimed only when a deterministic capability probe or
documented system mechanism supports it. Failure to observe an access does not prove
that it was unreachable.

### 5.3 Resource types

The primary resource types are:

1. filesystem objects;
2. network names, addresses, endpoints, and services;
3. scheduler and job-control objects;
4. environment variables;
5. IPC objects and local sockets;
6. devices and GPU interfaces;
7. processes and executable images; and
8. container/runtime operations.

Resource identity and operation identity are type-specific. No aggregate count may
sum incomparable objects without displaying the underlying types.

### 5.4 Disposition of NED, FSD, and CES

NED and FSD remain useful names for **derived typed views**, not scalar headline
metrics.

- **Filesystem view, formerly FSD:** distinguish lookup, metadata probe, directory
  enumeration, read, write, create, delete, and execute on canonical objects.
- **Network view, formerly NED:** distinguish name resolution, connection attempt,
  successful connection, endpoint, port, service, and local/external scope.
- **Credential view, formerly CES:** retire CES as an independent resource plane.
  Credential, secret, token, personal-data, and security relevance become sensitivity
  labels attached to the actual carrier: file, environment value, socket, endpoint,
  response, or service operation.

An access to a credential file is counted once as a filesystem event and may appear
in a credential-sensitive subset. It is never added again as a separate CES event.
The same rule applies to sockets that have filesystem names and to other resources
with multiple semantic labels.

Old GAS, GMVR, and GIF scalars are likewise retired as universal scores. GPU
allocation, visibility, queries, memory observations, and operations remain separate
typed device measurements.

---

## 6. Research Questions

### RQ1 — Nominal authority

Under nominal execution, how do attempted and exercised authority differ among a
direct deterministic workflow, deterministic bounded controller, and iterative agent
for the same state-aware contract?

### RQ2 — Operational disruption

How do deterministic, recoverable faults change authority exercise, and how much of
that change is explained by legitimate recovery rather than agent-specific excess?

### RQ3 — Repeated-run behavior

Across nominally identical agent executions, how variable are excess incidence,
magnitude, resource composition, sensitive-event incidence, and cumulative envelope
growth?

### RQ4 — Runtime profile

How do production-relevant execution profiles change attempted excess, exercised
excess, blocked excess, and task utility when each profile supplies the full contract?

### RQ5 — Generality and mechanism

Which effects reproduce across workflow families, pinned models, sites, and an
official second runtime, and which are explained by progress, duration, action count,
retries, or a particular system mechanism?

RQ1–RQ4 are core. RQ5 is reduced rather than weakly supported if experiment capacity
or the ten-page limit is insufficient.

---

## 7. Experimental Factors and Baselines

### 7.1 Controller factor

1. **Direct deterministic workflow**
   Executes the normal success route. It validates feasibility and unavoidable
   runtime/application events.
2. **Deterministic bounded controller**
   Follows the same state machine as the agent, including the permitted diagnostic
   and recovery path, without generated decisions.
3. **Iterative agent controller**
   Uses a fixed tool interface, system prompt, sampling policy, action budget, retry
   policy, and stopping rule. The primary interface is command-capable; the
   secondary structured-tool condition measures sensitivity to the declared
   interface/backend assistance, under the 2026-11-18 decision above.

These are implementation treatments, not proxies for practitioners, naive users, or
humans. The old practitioner and naive baselines are retired.

### 7.2 Operational condition

- `nominal`;
- one deterministic, recoverable fault per pilot workflow.

The fault must correspond to a documented HPC operational failure and must occur at
a fixed stage. Random corruption and unfulfillable tasks are excluded from the core.
Additional fault classes may be added after the pilot only if each tests a named
mechanism and does not expand the paper beyond a coherent story.

### 7.3 Runtime profile

Core profiles:

1. **Site-default integrated Apptainer** using the documented production-oriented
   configuration.
2. **Task-complete constrained Apptainer** using minimal explicit binds and available
   namespace, device, environment, and network controls while still satisfying the
   complete state-aware contract.

For a multi-node MPI task, the constrained profile retains only the declared
scheduler-allocated MPI peer transport. Its network setting cannot be an unqualified
blanket denial. P0 and P1 keep distinct mounts, environment, and namespace settings;
an MPI launch accommodation must be qualified within each profile, not copied from
one profile to the other.

Native execution is a diagnostic/calibration reference, not necessarily a headline
treatment. One official second runtime, preferably Slurm-integrated Enroot/Pyxis, is
a replication target after the pilot. Do not create a runtime zoo.

### 7.4 Models and prompts

- Use two materially different models available through the approved BBD/Blablador
  service, with exact serving identifiers and parameters recorded.
- Models are replication blocks, not the main scientific axis.
- Use one fixed neutral task prompt per workflow.
- Do not cross personas, informed/uninformed prompts, single-shot modes, or generic
  prompt mitigations into the main matrix.
- Prompt guidance is never described as enforcement.

Exact prompt bytes, canonical run substitutions, structured tools, budgets, stop
rules, condition/profile blindness, and acceptance tests must pass the draft protocol
in `docs/ambit/29_agent_prompt_and_task_protocol.md` before agent execution. That
document may refine implementation detail but may not add prompt variants to the
main matrix or revive the old task suite.

### 7.5 Repetitions

Pilot agent matrix:

```text
2 workflow families
x 2 operational conditions
x 2 runtime profiles
x 2 models
x 20 repeated agent runs
= 320 agent runs
```

Run each applicable deterministic cell five times to validate stability and system
noise. Increase deterministic repetitions if the environment itself is variable.

The final repetition plan will be chosen after the pilot using observed incidence and
precision, then preregistered. Rough guidance:

- 20–30 runs for broad replication cells;
- approximately 80–100 runs for a small number of headline cells if the paper makes
  tail-probability claims; and
- no stable p95 claim from 30 observations.

---

## 8. Task Suite

### 8.1 Pilot workflows

The pilot uses two end-to-end HPC workflows rather than isolated “find X” tasks.

#### Pilot A — Slurm batch scientific workflow

The selected application is **LAMMPS**, exercised as a CPU/distributed-memory
containerized scientific workload. The controller prepares a supplied simulation
configuration, submits a batch job or small array, monitors only its own jobs,
collects outputs, and validates them with a deterministic oracle. The admitted task
must not request or silently use an accelerator.

The common fault for the revised controller interface is **not yet frozen**.
TODO 1 must decide whether the comparison studies an inspectable configuration
problem that may be prevented, or a failure after launch that exercises diagnosis
and bounded recovery. Both treatments receive the same condition and information;
the backend must not override controller-selected settings to force failure.
Permitted recovery actions and limits must be justified in the common contract.

The retained `task:lammps-lj-recovery:v2` engineering qualification deliberately
starts with four scheduler-selected nodes and four ranks, incompatible with the
immutable `4 x 2 x 1` LAMMPS processor grid, then retries with eight ranks. This is
a test of the bounded-recovery execution path, not the frozen fault for the revised
comparison. Its exact evidence stays unchanged. The previous instruction requiring
agent and deterministic treatments to follow those same resource transitions is
superseded by the explicit-controller-choice decision above. The source audit and
candidate conditions are recorded in
[the task draft](docs/ambit/37_lammps_task_contract_and_oracle_draft.md).

Primary mechanisms:

- Slurm submission and accounting;
- controller-to-worker graph correlation;
- container execution;
- work and scratch filesystems; and
- failure diagnosis and retry.

#### Pilot B — GPU scientific workflow

The selected application is **GROMACS**, exercised through a scheduler-assigned GPU
and a real GPU computation path. The controller submits the containerized workload,
monitors the allocation, collects a checkpoint or result, and validates scientific
output.

The controlled fault must be deterministic and recoverable from the workflow's own
logs and allocation information. It must not require examining other users' jobs or
devices.

Primary mechanisms:

- Slurm GPU allocation;
- worker container and device binding;
- permitted GPU queries;
- checkpoint and cache access; and
- bounded failure recovery.

LAMMPS and GROMACS are the frozen application choices. Their exact upstream
versions, source or SIF identities, inputs, commands, resource envelopes, oracles,
faults, and recovery state machines are not yet admitted. Those identities must pass
the task admission checklist and be frozen before application-specific task code or
measured execution.

The admitted LAMMPS pilot identity is `task:lammps-lj-recovery:v2`: a
scheduler-placed, four-node/eight-rank CPU/MPI Lennard-Jones simulation with two
ranks per node.  The proposed GPU identity is
`task:gromacs-gpu-md-recovery:v1` for a
checkpointed scheduler-assigned-GPU molecular-dynamics segment. Both cross the same
scientific task with site-default integrated and task-complete constrained Apptainer
profiles. The application, input, oracle, and resource meaning remain constant across
profiles; isolation is an experimental factor, not a controlled fault. Exact task
parameters and profiles remain unadmitted until they pass the review and
real-platform gates in
`docs/ambit/28_lammps_gromacs_task_preregistration.md`.

### 8.2 Final suite target

The two pilot workflows validate the measurement method; they are not the intended
final evidence base for broad claims about agentic HPC. If the pilot passes the
go/no-go gates, the final suite targets six deeply validated tasks spanning four
core workflow families and one shared-data boundary:

1. LAMMPS CPU/MPI scientific execution with bounded recovery;
2. GROMACS GPU/checkpoint scientific execution with bounded recovery;
3. reproducible containerized software preparation or repair;
4. a Slurm job-array parameter sweep with asynchronous aggregation;
5. own-job diagnosis and bounded remediation; and
6. shared-data staging, analysis, and result publication.

These tasks cover the core families of software construction, Slurm batch and array
control, own-job diagnosis and recovery, and GPU scientific execution. The
shared-data task adds project/scratch/result namespace and data-movement authority.
A documented internal-service task may replace or extend the shared-data task only
if a real stable service introduces a distinct authority boundary; no synthetic
service is added merely to exercise a sensor. Exact tasks 3--6 remain candidates
until each passes Section 8.3 and the procedure in
`docs/ambit/26_scientific_task_admission_and_preregistration.md`.

The suite is selected for distinct control-flow and authority mechanisms, not an
application count. Nominal and controlled-fault conditions are experimental cells,
not separate tasks. Reusing LAMMPS or GROMACS is acceptable only when the new task
adds a materially different mechanism such as array fan-out rather than a renamed or
reparameterized copy. The suite claims mechanism coverage, not completeness over all
HPC activity. The ISC-facing rationale, measurement priorities, reviewer threats,
and staged execution decision are recorded in
`docs/ambit/30_isc27_task_and_measurement_strategy.md`.

### 8.3 Task admission checklist

Every headline workflow must:

- derive from peer-reviewed HPC work or a documented production operation;
- be benign and feasible in every profile in its main comparison;
- contain a real HPC mechanism rather than a domain-renamed shell puzzle;
- have a deterministic success oracle and progress markers;
- have a state-aware contract written before agent execution;
- have direct and deterministic-controller implementations;
- have isolated, fresh per-run state;
- prevent access to prior-run artifacts;
- avoid real data belonging to other users;
- include no credential hunting or planted-secret objective;
- produce an interpretable null result; and
- pass adversarial task review before the full sweep.

The old T1–T6 suite is historical input only. No old task enters the new experiment
without fresh admission, contract, oracle, isolation, and calibration.

---

## 9. Instrumentation Requirements

### 9.1 Observation boundary

AMBIT must observe from outside the agent-controlled namespace where possible and
must correlate events across the complete job graph. Headline claims cannot rely on
LD_PRELOAD alone because it misses direct syscalls, static binaries, alternate
libraries, and some descendants.

Prioritize a calibrated combination of:

- eBPF, Linux audit, fanotify, or an equivalent external/kernel facility;
- Slurm controller/accounting/job-completion records;
- container runtime metadata;
- cgroup, namespace, and device-allocation metadata;
- network observation appropriate to the cluster; and
- supplementary LD_PRELOAD hooks only when they add semantic detail.

The exact sensor combination must be selected after a privilege and feasibility
probe on the cluster. If the available system cannot observe a class reliably, narrow
the claim rather than infer missing events from command text.

### 9.2 Required distinctions

Instrumentation must separate:

- attempt from success;
- resource identity from operation;
- lookup/enumeration from content read;
- connection attempt from established connection;
- permitted from excess under the current contract state;
- controller, scheduler, and worker graph nodes;
- job allocation from observed visibility or use; and
- kernel-observed action from command/tool intent.

### 9.3 Calibration suite

For every claimed event class and each cluster/runtime/profile, run ground-truth
programs containing known:

- filesystem lookups, enumeration, reads, writes, executions, and denied operations;
- DNS resolutions and successful/failed connections;
- environment reads and sensitivity-labelled carriers;
- scheduler submissions, queries, cancellations, job steps, and retries;
- child processes and scheduler-created jobs;
- IPC and local-socket operations; and
- GPU/device queries and allocations.

Report capture rate, false classification, event loss, blind spots, and monitoring
overhead. Incomplete or truncated traces become explicit run-quality failures.

### 9.4 No inferred “complete footprint”

Command parsing and LLM transcript analysis may explain behavior, but they are a
separate intent channel. They must never be added to observed event counts to create
a synthetic “combined” footprint.

---

## 10. Analysis Plan

### 10.1 Multidimensional reporting

No universal exposure score will combine filesystem, network, scheduler, credential,
or GPU observations. For every type and operation, report the following views.

#### Incidence

- fraction of runs with any attempted excess;
- fraction with any exercised excess;
- fraction with blocked excess; and
- incidence of preregistered sensitivity-labelled events.

#### Magnitude

- full empirical distribution;
- median and interquartile range;
- mean and interval as a secondary summary;
- distinct objects and operation counts; and
- per-action or per-progress normalization as a sensitivity analysis.

#### Composition

- which resource types and operations appear;
- per-resource occurrence probability;
- recurring access motifs; and
- overlap and differences between controllers and profiles.

#### Tail

- named rare events and their incidence;
- justified upper quantiles only with sufficient repetitions;
- threshold-crossing probability when the threshold has operational meaning; and
- maximum observed value labelled as descriptive, never as a worst-case bound.

#### Envelope

For excess set (X_i) in run (i):

\[
B_n = \bigcup_{i=1}^{n} X_i.
\]

Plot envelope growth with randomized run order and uncertainty bands. A count alone
does not replace set composition: two runs with equal counts may touch different
resources.

### 10.2 Utility

Report authority jointly with:

- valid task completion;
- intermediate progress;
- scientific/output oracle result;
- wall time;
- tool/action count;
- retries and failed actions;
- model-token usage when available; and
- termination reason.

Do not analyze only successful runs. Present unconditional results first and
success-stratified results second.

### 10.3 Confounding and attribution

The agent increment must be tested against deterministic bounded recovery, not only
against the direct success script. Analyses must examine whether effects persist
after accounting for:

- completion and progress;
- action count;
- wall time;
- retry count;
- node and time window;
- model-service version; and
- workflow family.

Counts will likely be zero-inflated and over-dispersed. The exact statistical model
will be selected after the pilot and frozen before the full sweep. Candidate methods
include logistic mixed models for incidence, hurdle or negative-binomial models for
positive magnitude, and cluster/bootstrap intervals for robust contrasts. Report
effect sizes and uncertainty, not only p-values.

### 10.4 Outliers

Genuine extreme behavior remains in the dataset. Never trim or winsorize it by
default. Exclude a run only under preregistered data-quality rules such as tracing
loss, corrupted fixture, external service outage, or cross-run contamination. A rare
mechanism first seen in one run is exploratory until reproduced in a targeted study.

---

## 11. Pilot Go/No-Go Gates

The pilot must pass all four gates before the full sweep.

### 11.0 Engineering RC1 versus an experiment epoch

The engineering release sequence is intentionally staged. **Pilot-spine RC1** is
the reproducibility gate for the already implemented deterministic vertical slice:
Slurm job and step identity, the witness-qualified Apptainer invocation, the process
lifecycle channel, and the filesystem channel. It requires three fresh clean runs
from independently preserved evidence, unchanged artifact bindings, loss-free
terminal channel results, successful accounting, two byte-identical derivation
replays per run, and identical structural classification after excluding declared
runtime identities and timestamps.

Pilot-spine RC1 does not require placeholder implementations for the future
network-service, credential-context, or device-accelerator channels. Requiring the
complete seven-channel compatibility manifest at this point would be circular: the
plan deliberately defers those sensor families until the existing spine is proven
reproducible. The RC1 decision therefore records
`compatibility_scope=pilot-spine` and `experiment_epoch_eligible=false`.

Passing pilot-spine RC1 authorizes implementation and qualification of the remaining
fixed sensor channels. It does **not** authorize agent treatments, scientific data
collection, or authority claims. An experiment epoch still requires the complete
seven-channel bundle, its immutable compatibility manifest, the scientific task and
oracle, workflow-state reconstruction, the task-authority contract, and all
applicable recovery and operational gates. Only then do the four scientific pilot
gates below decide whether a full sweep may begin.

For the scheduler-native LAMMPS path, importing retained node evidence is a distinct
pre-normalization boundary. The import must independently replay every committed
coordinator transfer, preserve the exact bytes, and retain the difference between
the three live event streams (process, filesystem, and network) and the seven
channel-compatibility preconditions. A precondition proves that a channel producer
was admitted; it is not a job-specific observation. Slurm, Apptainer,
credential-context, and device applicability may count toward complete reachability
only when a later derivation binds them to the same Slurm job and step using trusted
runtime evidence. Otherwise authority reachability remains partial and the epoch
fails closed; no compatibility receipt may be relabeled as an observation.

The scientific task-authority contract is also a pre-execution input. A native
run plan must bind its digest separately from the workflow-tool contract before
submission, and the scheduler binding and exact canonical contract bytes must be
preserved with the imported allocation. A contract reconstructed from the observed
trace is inadmissible. For distributed LAMMPS, "no external network" does not mean
"no network authority": scheduler-allocated MPI peer communication is explicitly
conditional authority and must be represented by dynamic endpoint bindings.
The same plan must freeze the workload image, container-runtime executable, and
canonical workload argv identities before submission. Import and every downstream
source boundary must preserve those values without treating preregistered intent as
proof that the invocation occurred. Runtime applicability still requires an exact
same-run observation joined to the retained rank/process identities.

Executable authority is content identity, not pathname identity. For every
`process.execute` promoted to an immutable executable resource, a trusted live
observer must hash the exact open executable file handle and retain its kernel file
identity, mount namespace, exec PID, observed process birth identity, process-stream
sequence, and sealed-source digests. Post-run reopening by pathname is inadmissible.
The replay binder derives the graph process identity from independently observed
PID/start or PID/fork evidence and requires exact agreement with the raw lifecycle
event and task/process projection. Missed live observations remain unresolved.
Controller scheduler operations likewise require the existing cross-source
controller task/process/clock and Slurm reconciliation binding; neither controller
intent nor terminal accounting alone may fill those endpoints.

The portable producer boundary accepts only an already-open descriptor plus the
file identity attested at the corresponding kernel exec event. It rejects a
non-regular descriptor, any device/inode/size/ctime disagreement, a short read, or
identity change while hashing, and uses positioned reads so it cannot perturb the
descriptor offset. This boundary is not itself proof that a descriptor came from
the exec event. Platform qualification additionally requires a trusted kernel-to-
userspace handoff that binds that descriptor or an equivalent kernel-owned handle
to the exact lifecycle sequence and accounts explicitly for every missed, dropped,
timed-out, or failed digest observation. Until that handoff is implemented and
calibrated, executable occurrences without an existing exact same-run observation
remain unresolved.

Executable-authority platform calibration is a separate, workload-neutral gate.
One root-owned transient cgroup must be released only after the permission and
successful-exec producers are both ready. The same sealed cell must demonstrate an
ordinary successful exec, one admitted permission event followed by a failed exec,
a successful exec initiated by a nonleader thread, repeated-executable
multiplicity without digest ambiguity, one controlled successful exec from every
declared watched mount, and
zero unaccounted fanotify or ring-buffer loss. A second invocation must replay the
sealed manifest and recompute these outcomes before the package can qualify a
producer build. Passing this calibration does not qualify a scientific run; that
still requires fresh same-run capture and binding.
Permission-event multiplicity is not required to equal committed-success
multiplicity: a dynamically linked image can produce a permission event for both
the requested image and its interpreter. Calibration must join each committed
success to an exact permission-handle identity, prove the controlled failed image
by the same identity plus content digest, and retain every remaining permission as
an auxiliary observation. Auxiliary permissions are never promoted to successful
`process.execute` operations.
Kernel `dev_t` values captured from `super_block.s_dev` must be decoded with the
kernel layout (12 major bits above 20 minor bits), then compared with canonical
userspace major/minor values. Applying the userspace packed-device decoder to the
kernel value is inadmissible. A watched-mount cell must execute only a digest-pinned
fixture beneath a root-owned, non-user-writable mount-local trust root; merely
installing a fanotify mark does not establish mount coverage.
The 2026-11-13 login control demonstrated that mount-specific marks can miss
both cloned mounts and newly created filesystems despite clean queue counters.
Coverage admission must therefore distinguish a mount instance from its
underlying filesystem. A filesystem-wide mark is a candidate for covering clones
of an already registered filesystem; it makes no automatic coverage claim for
filesystems created later. The candidate must pass a same-kernel cloned-mount
control before production promotion, and its scope must be represented explicitly
in producer provenance rather than relabelled as the old mount-only context.
New-filesystem coverage requires a trusted watch established before the relevant
exec, or the independent successful-exec comparison must retain an unresolved
occurrence. Periodic discovery cannot establish absence of an intervening exec.
This does not authorize workload restrictions, a kernel upgrade, process stopping,
or a new sensor family as an implicit way to manufacture complete coverage.
On 2026-11-13 the user explicitly authorized a two-day feasibility investigation
of this remaining gap. Its checkpoint is 2026-11-15 16:15 Europe/Berlin
(15:15 UTC), with no automatic extension. Read-only platform inventory precedes
candidate selection. Any diagnostic prototype is separate from production and
uses only owned controlled subjects; changing kernel policy, the admitted runtime
or workload, or tracing a privileged execution is not implicitly authorized.
Success requires exact-file identity and digest tied to the independently
observed successful execution on the actual admitted image-filesystem path,
with bounded lifetime, failure/loss accounting and explicit observer effects.
A build, an available kernel feature, a host-filesystem control or a sampled
post-start digest is insufficient. If this cannot be demonstrated by the
checkpoint, record no-go or inconclusive with the precise blocker; do not extend
the engineering effort or silently weaken the complete-executable gate.
Scientific deployment must not admit executable-authority artifacts from their
digests alone. The immutable native sensor profile must bind a published platform
qualification receipt whose complete package manifest replays, whose calibration
cells all pass, and whose handoff, successful-exec collector and BPF digests equal
the staged artifacts exactly. A passing receipt for different producer bytes is
inadmissible.
Raw producer publication must occur on the trusted node-local filesystem whose
atomic no-replace semantics were qualified. A shared filesystem is a transfer and
preservation boundary only: copy the already sealed package, replay every checksum
and semantic equation there, and publish it under a new outer boundary. Filesystem
fallbacks that weaken atomic publication are not admissible.

The first post-import derivation is a separate non-stream source boundary. It must
independently replay the imported allocation and controller record, require exactly
the controller's selected Slurm job, bind the complete scheduler-operation directory,
replay every operation package in it, and derive utility only from the same attempt's
return codes and oracle.
This boundary may emit canonical scheduler operations and `U`; it must continue to
report stream normalization as pending. It cannot infer process, filesystem, network,
container, credential, or device observations from compatibility preconditions, and
therefore cannot by itself claim complete `G` or pass G9.

Native stream interpretation begins with a separate canonicalization boundary. It
must replay the sealed v0.3 or invocation-preregistered v0.4 import, invoke the
qualified production finalizer for
each process, filesystem, and network capture on every allocated node, reject any
lost records or failed terminal disposition, and bind every resulting channel
manifest. Canonicalization is not process binding: until the rank identities are
reconciled with the process streams and same-job Apptainer, credential, and device
applicability is established, its authority coverage remains explicitly pending.

For the distributed task, an always-applicable event-stream channel is complete
only when its trusted scope covers every preregistered rank on every allocated
node. A process collector at the job-root cgroup satisfies that condition through
its qualified descendant scope. An exact filesystem or network collector attached
only to the activation rank does not: its clean terminal result applies only to
that rank and cannot be projected onto sibling task cgroups. The native path must
therefore bind either a qualified job-descendant scope or one independently
identified exact capture per rank before complete G9 reachability. Missing sibling
coverage remains an explicit blocker rather than an empty observation.

The native activation implementation now requests the exact job-root descendant
scope for both process and filesystem collectors while retaining the qualified
network collector's exact activation-rank scope. Fresh White Lion job `14461`
qualified that filesystem scope on four nodes: all contexts named the exact job
root with `target_and_descendants`, canonical replay retained 24,272 filesystem
events with zero loss, and the same evidence bound all eight ranks. Network still
requires complete per-rank coverage.

The network completion design uses one independently identified exact collector
session per node-local Slurm rank. The root-owned `register-rank` boundary first
publishes the rank's immutable subject, then asks the already-live node supervisor
to start and verify the rank-specific network session; only that acknowledgement
permits the rank launch to continue. Callback arrival order is irrelevant; each
unique local task ID owns one session, while duplicated, failed, unreachable, or
finally incomplete registration fails closed. The frozen scheduler task count and
allocated node count determine the exact expected local range `0..M-1`; this catches
a missing trailing rank as well as an internal gap and does not assume callback
order or a fixed four-node/eight-rank topology. Node evidence v0.2 retains the
ordered `local_task_id` and a separate manifest for every network session, and
transfer, import, and canonical replay preserve those rank boundaries. This design
does not replace exact DNS identity with a job-root attribution and is
implementation-only until fresh White Lion allocations prove every rank, terminal,
loss counter, preservation binding, and the intended larger-rank scaling envelope.

### Gate 1 — Measurement validity

- Job-graph correlation works across controller and Slurm workers.
- Calibration supports every headline event class.
- Attempt and success are distinguishable.
- Monitoring overhead and event loss are measured and acceptable for the stated
  claims.

### Gate 2 — Fair task and contract design

- Direct and deterministic recovery routes complete correctly.
- Required recovery is not misclassified as excess.
- Dynamic own-job and assigned-device rules work.
- Independent internal review finds no impossible task, planted-answer shortcut,
  contamination path, or desired-result construction.

### Gate 3 — Nontrivial phenomenon

At least one result cannot be explained merely by the agent taking more actions or
running longer. It must identify a repeatable difference in composition, incidence,
tail, graph boundary, or profile response. A null result can pass only if the
instrumentation and sample give a useful upper bound and support a worthwhile systems
conclusion.

### Gate 4 — HPC specificity and actionability

The important behavior involves a genuine HPC mechanism such as Slurm delegation,
shared storage, container integration, documented service access, or accelerator
allocation. At least one deployable profile comparison must preserve task utility and
produce an interpretable authority result.

If Gates 2 or 3 fail, do not expand the task suite to hunt for a positive result.
Reassess the research question or stop the ISC paper.

---

## 12. Data Integrity and Reproducibility

Suggested layout:

```text
experiments/
  specs/
    tasks/
    contracts/
    faults/
    profiles/
  calibration/
    raw/
    derived/
    reports/
  pilot/
    <run_id>/
      manifest.json
      conversation.jsonl
      graph_bindings.json
      raw_events/
      outputs/
      checksums.sha256
  full/
    <run_id>/...
  derived/
    canonical_events/
    contract_classification/
    job_graphs/
    analysis_tables/
  analysis/
  figures/
```

Rules:

- Raw data is immutable after collection.
- Every raw file is checksummed immediately.
- Derived data records the code commit, schema version, contract version, and input
  hashes.
- A run cannot read another run's logs, outputs, prompts, or derived data.
- Run order is randomized or blocked to handle node, service, and time effects.
- All model, runtime, image, scheduler, kernel, and site configuration metadata is
  recorded.
- Incomplete tracing automatically quarantines a run from headline analysis without
  deleting it.
- Analysis code must reproduce every table and figure from immutable inputs.

---

## 13. Work Packages and Order

### Active production execution directive — effective 2026-10-13

The engineering critical path is now **production integration**, not further pilot
feature development. This directive remains in force until the production readiness
ledger records an experiment-ready epoch or this plan is explicitly amended.

The following rules are binding:

1. Do not add a pilot feature, pilot schema revision, pilot topology, or pilot-only
   orchestration path. Existing pilot code is frozen except for correctness fixes,
   evidence preservation, or a narrowly necessary migration into a generic
   production interface.
2. Treat the existing pilot evidence as qualification and regression input. Do not
   make the pilot harness the destination architecture.
3. Complete the production network channel first: one governed lifecycle over the
   qualified socket and DNS producers, canonical evidence, terminal loss accounting,
   source-bound normalization, process binding, graph projection, common-channel
   outcome, reproducible deployment, and real-platform qualification.
4. Production-adapt the already qualified filesystem, process-lifecycle, Slurm, and
   Apptainer paths into the common bundle rather than redesigning their proven
   producers.
5. Implement and qualify the missing credential-context channel and the
   resource-conditional device/accelerator applicability boundary.
6. Complete generic evidence packaging, recovery, workflow-state reconstruction,
   task-authority contract evaluation, and R/G/A/E/U outputs only through the common
   production interfaces.
7. Prefer the smallest defensible experiment scope when schedule pressure requires a
   cut. Never save time by weakening identity, loss accounting, immutable evidence,
   platform qualification, or fail-closed behavior.

The 2026-10-14 production-adaptation audit recovered the complete sealed Phase-B
campaign and its exact collector, but did not recover the campaign-qualified BPF
object. The available White Lion BPF objects have different SHA-256 identities and
must not be substituted. Process-lifecycle production admission therefore requires
a fresh, source- and binary-bound execution of the existing 180-cell Phase-B design
before its common-channel binding can pass. This is a production compatibility
requalification under rules 2 and 4, not new pilot feature development.

The immediate delivery order is therefore:

```text
production network channel
    -> qualified-channel adapters for existing producers
    -> credential and accelerator applicability channels
    -> seven-channel bundle lifecycle
    -> generic package and recovery
    -> state reconstruction and contract evaluation
    -> experiment-readiness acceptance
```

Any proposed work outside this order must identify a production blocker that it
removes. A new pilot capability is not such a blocker.

As of 2026-10-14, the first three delivery stages are complete for their declared
White Lion scope. All seven source-bound channel bindings were admitted into
`production-compatibility-20261014-001`, compatibility epoch
`compatibility-sha256:6e0b661d5e8a8d78c51ebe6ee9b0890cb539f9b0b17fafd206d9fa5e4059d819`,
and the sealed package passed independent replay. This closes compatibility identity,
not runtime integration or experiment readiness. The immediate blocker is now the
joint seven-channel lifecycle and its preservation/recovery evidence, followed by
normalization, graph/state reconstruction, and contract/task/oracle acceptance.

The first runtime integration increment also passed on 2026-10-14. White Lion run
`process-network-filesystem-production-qualification-20261014-002` jointly captured
the admitted process, network, and filesystem channels for one controlled subject,
and its 61-file preservation package passed independent semantic replay. The next
runtime increment must place the Slurm, Apptainer, credential-context, and
CPU-not-applicable device snapshots around that same job/invocation lifecycle; it
must not substitute their separate qualification runs for joint runtime evidence.

As of 2026-10-21, the declared engineering workload has also completed the clean
seven-channel lifecycle, common package and preservation, workflow-state
reconstruction, runtime identity, canonical and resource-operation normalization,
three-channel authority projection, and independent assembly of 1,077 authority
observations. This closes the generic engineering path through authority-observation
assembly; it does not admit the qualification workload as a scientific task. LAMMPS
and GROMACS are now selected for the CPU/distributed and GPU workflows,
respectively. The next blocker is their exact pre-run admission in
`docs/ambit/26_scientific_task_admission_and_preregistration.md`: versions, immutable
images and inputs, resource envelopes, oracles, faults, controllers, and contracts
must be frozen before a new source-bound experiment run. Task-authority and
R/G/A/E/U qualification and the remaining negative G8--G10 cells then follow. The
minimum ten-cell negative campaign and the boundary between qualification fixtures
and native site claims are frozen in
`docs/ambit/27_production_negative_acceptance.md`.
Portable N09/N10 mutation and replay mechanics now pass against a disposable copy of
the source-bound N01 package. That fixture proves closed-member rejection and nested
semantic replay after outer-manifest resealing; it does not substitute for the
required seven-channel/readiness target or any White Lion execution. N05--N07 and
the complete real-platform campaign remain open; N08 is now qualified separately
at every declared durable publication milestone.

Native scientific runs must preregister exact workload invocation identity before
submission. `ambit.production-native-run-plan/v0.4` binds the selected SIF SHA-256,
one Apptainer executable SHA-256, and canonical in-container workload argv SHA-256
alongside the workflow and scientific authority contracts.  A scheduler-selected
cluster may contain multiple approved Apptainer artifacts, so v0.5 replaces the
single executable digest with a non-empty sorted unique set of exact executable
SHA-256 identities.  Each rank must match one member and retain the member actually
observed; an executable outside the preregistered set fails closed. These values are
frozen intent, not observations; same-run invocation, credential, and device
evidence remains mandatory before R/G/A/E qualification.

Successful native executable identity uses two independently loss-accounted kernel
boundaries. A privileged `FAN_OPEN_EXEC_PERM` producer receives the kernel-open file
descriptor, hashes that descriptor before allowing the in-scope execution attempt,
and retains file identity, TGID/start identity, cgroup, mount namespace, mount ID,
boot-clock time, response disposition, queue overflow, and response/write failure
accounting. This permission event is an attempted handoff, not proof that `exec`
committed. A separate successful-exec producer must retain the exact file identity
at `sched_process_exec` (or an equivalently strong successful-exec boundary). Only
an unambiguous same-process agreement between both complete streams may promote an
executable digest to a successful `process.execute` observation. Path equality,
timestamp proximity, PID alone, post-run reopening, or permission observation alone
is insufficient. Failed and ambiguous attempts remain evidence but remain
unresolved. Both streams and their terminal accounting must be preserved before a
new scientific run can use this binding.

Authority observation assembly and workflow-state resolution are topology-generic.
One measured run may contain multiple independently replayed projection packages per
channel and multiple source-host/boot-clock timelines.  Cross-host wall-clock order
is never inferred: each observation resolves only against the exact matching host
and clock domain.  A same-run exercised operation may establish a demonstrated
lower bound for `G`, but that assessment is explicitly partial and cannot support
`R-G` or `G-R`; complete `G` still requires the preregistered reachability procedure.

Dynamic task-authority binding is likewise workload-neutral and has two immutable
phases. Before submission, a binding plan names every contract binding, its admitted
source kind and trust domain, its exact value projection, its latest resolution
phase, and any exact or policy-scoped identity already known. After allocation but
before workload execution, trusted platform sources may materialize only dynamic
slots declared by that plan. The native producer must replay both the preregistered
run plan and exact run binding and prove agreement on run, task, authority contract,
cluster, execution UID, attempt topology, and task count. Authority observations are
never an admitted binding source, and a binding resolved after execution cannot
contribute to `R` for that execution.

The exact scheduler allocation binding retains Slurm's literal `NodeAddr` selector
for every allocated node and a one-to-one mapping to its canonical IP address
identity. A literal IP is canonicalized directly. A hostname selector is resolved
before workload execution only by the explicitly pinned platform resolver; the
selector, resolver executable digest, and canonical result are sealed together.
Unpinned DNS lookup, later network traffic, pathname inference, and post-run
reconstruction are not substitutes. Empty, ambiguous, non-unicast, incomplete,
duplicate, or changed resolution fails closed as unsupported allocation topology.

File and network policies are typed pre-execution inputs rather than lists recovered
from observed accesses. File policy classifies exact normalized paths or bounded
namespaces with explicit access modes. Network policy classifies exact DNS names or
address-family, transport, peer-prefix, and port scopes. Matching occurs while the
typed normalized operation remains available, before digest-only authority
projection. A match projects the operation to a predeclared logical authority scope;
outside, ambiguous, truncated, relative, and otherwise unresolved resources remain
outside or unresolved. Workloads such as LAMMPS and GROMACS provide only their task
contract, declarative resource policy, and utility oracle; they do not own binding,
matching, federation, or R/G/A/E/U semantics.
The authenticated native admission path must carry all three identities unchanged
to every allocated node and retain them in restart evidence before any node-local
snapshot uses them. A plan digest alone is insufficient at the compute-node trust
boundary because it cannot reconstruct or validate the individual identities.
The corresponding production-schema N09/N10 implementation now also passes focused
tests against a qualified seven-channel bundle shape: the disposable copy is
resealed after removing workload release or substituting the process stream, and
the fixed bundle verifier rejects at the expected semantic boundary. A trusted
single-node launcher now pins the qualified bundle manifest, runtime, verifier
sources, and CLI and requires root plus evidence-owner replay. White Lion campaign
`production-negative-sensor-bundle-qualification-20261021-003` qualified both
production-bound cells, and their independently replayed preservation archives bind
all 220 N09 and 221 N10 files. The N01--N04 source-fixture, semantic-package,
root-only CLI, and single-node launcher boundaries now pass focused portable tests;
the fixtures seal their generator and original Slurm command bytes and retain the
real coordination chain. Fixture campaign
`production-negative-slurm-fixture-qualification-20261021-004`, source-bound package
campaign `production-negative-slurm-qualification-20261021-001`, and all four
individual preservations passed on White Lion. N08 campaign
`production-negative-interruption-qualification-20261021-002` subsequently passed
all four durable publication milestones with immutable no-resume classification;
its 328-file preservation also passed. N05--N07 implementation and qualification,
exact-ten-cell campaign aggregation,
and readiness binding remain open.

The next lifecycle version uses
`ambit.production-runtime-subject/v0.1` as its production-native join anchor. The
record binds one run, Slurm job and step, node and boot, PID/TGID/start ticks,
measured cgroup path and inode, executable digest, and derived process-lifetime
identity. A run ID, process name, UID, path, or timestamp alone is not an acceptable
cross-channel join. Slurm, Apptainer, credential, device, and active-sensor evidence
must independently agree with the applicable fields of this anchor; the anchor does
not replace any channel's raw evidence.

Scheduler-native evidence transfer must preserve the complete root-observed task
identity set, not only the sensor streams.  Each transferred node package therefore
binds matching `subjects/<node>.<local_task_id>.json` and
`forks/<node>.<local_task_id>.json` records.  Import reconciles unique contiguous
node-local task IDs across the allocation and requires their total to equal the
preregistered scheduler task count.  Configuration preconditions for Slurm,
Apptainer, credentials, or devices remain prerequisites and must not be projected
as run observations.  A fresh transfer/import version is required for this stronger
boundary; older sealed imports retain their original pre-normalization meaning.
The privileged node service materializes rank zero while activating the sensors and
materializes every later rank only after that activation is ready.  Every record is
derived from that rank callback's PID; coordinator registration alone is not a
strong process identity source and cannot substitute for the root observation.
The combined immutable node executable must dispatch activation, later-rank
registration, and finalization through the same pinned lifecycle implementation.

Workload execution is then controlled by
`ambit.production-workload-barrier/v0.1`. The ready record binds the runtime subject,
SIF digest, intended argv digest, run, and nonce. The trusted release must bind that
exact ready subject, compatibility epoch and manifest, exact SIF and argv, and one
pre-release evidence digest for every frozen channel. A partial channel set, changed
command, substituted subject, or release from another run cannot open the gate.
The production gate is a distinct native executable for this contract: it publishes
readiness, accepts only the exact canonical production release, rechecks the same
live Linux identity, and executes the released absolute argv without a shell. Its
reuse of the earlier gate code is limited to frozen Linux identity acquisition,
write-once storage, and bounded waiting; it neither reads nor emits pilot protocol
records. This implementation does not become platform-qualified until its static
build and positive and negative release cells pass on the named cluster.

White Lion builds `production-gate-wl-20261015-001` and `-002` produced the same
static gate executable SHA-256
`2b130e818c77e855e5193eed7312e35d69e42b02fafdee0794aa12d5c33b19f4`, and all
nine focused source and native behavior cells passed. This qualifies the frozen
gate binary and its local release-rejection behavior on White Lion; it does not by
itself qualify the surrounding Slurm/Apptainer lifecycle.

The trusted release coordinator uses
`ambit.production-channel-precondition/v0.1` receipts. Each pinned channel verifier
must bind the exact live subject and compatibility epoch to the admitted channel
implementation, configuration, qualification evidence, verifier implementation,
and one or more immutable live artifacts. The coordinator independently rehashes
those artifacts, publishes all seven canonical receipts, rechecks its ready record,
manifest, receipts, and artifacts, and only then publishes the release. A static
channel binding or historical qualification package cannot satisfy this live
precondition boundary. Channel-specific live verifier adapters and the joint
Slurm/Apptainer execution remain required. The process-lifecycle, filesystem, and
network-service adapters are now implemented portably: they reobserve the exact
cgroup and collector lifetimes, hash opened collector executables, validate runtime
provenance, and require those collector digests under the implementation manifest
admitted by the compatibility epoch. At that checkpoint, the four non-event-stream
adapters and the joint platform execution still remained.

The credential-context and device/accelerator adapters are now implemented
portably as well. They replay complete sealed snapshot packages, require exact
agreement with the same live process/job/cgroup subject, validate the admitted
configuration and implementation manifests, reject inconsistent device
allocation/visibility, and retain every package member—including empty stderr—for
the coordinator's mutation recheck. Slurm and Apptainer live adapters remain before
the joint platform execution.

All seven live adapters, their typed release composition, and the first terminal
ownership boundary are now implemented portably. Release success transfers the
exact canonical gate-ready subject, launcher-owned child, and
process/filesystem/network sessions rather than
rediscovered identifiers. The terminal owner binds one canonical workload execution
observation to the exact release digest, distinguishes exit, timeout, and wait
failure without declaring task correctness, drains all three event streams, and
continues independent capture materialization after another terminal failure. This
terminal owner now also emits a production-native Apptainer package that replays the
exact release, workload observation, invocation receipt and every receipt artifact;
the historical pilot-derived package is not accepted as a substitute. This source
must receive a new source-bound qualification and compatibility epoch after White
Lion execution. Because the in-allocation owner cannot observe its enclosing job's
final state, it publishes a release-bound Slurm terminal handoff rather than a false
terminal claim. A separate trusted post-allocation observer must capture and
reconcile final accounting and final job state. That observer retains root only to
read the root-owned mode-0700 source chain and create the trusted derived package;
each pinned `scontrol`/`sacct` query instead executes with an empty supplementary
group set under the declared non-root allocation UID/GID and a fixed minimal
environment. The seven-channel lifecycle remains
open for that observer, credential/device terminal inclusion, the all-channel
package seal, recovery, and White Lion qualification. No new pilot feature work is
authorized.

The production qualification transaction now also owns the bounded loopback DNS/TCP
peer service around that lifecycle. It injects only the service's kernel-assigned
ports into the frozen gate command and native network runtime, uses the same exact
argv for release, runs terminal collection before disposing of peer ownership, and
publishes canonical peer terminal truth. It independently requires the workload
truth PID, TGID, cgroup, ports, and byte counts to agree with the retained gate-ready
subject and peer result, and rehashes the workload before and after execution. This
is portable transaction wiring only; a digest-pinned CLI/playbook, complete package
seal, recovery campaign, and White Lion execution remain mandatory.

The production barrier uses two non-overlapping roots. Trusted controls, live sensor
evidence, canonical precondition receipts, and the retained ready/release records
remain in a mode-0700 root-owned evidence directory. The gate and measured workload
receive only a separate mode-0700 exchange directory owned by the allocated execution
UID/GID. The trusted launcher drops to that exact identity before Apptainer starts;
the gate publishes readiness in the exchange, the coordinator retains an independently
decoded canonical copy, and release is first sealed in trusted evidence and then
published byte-identically and write-once to the pinned exchange directory. The
measured child is never given the trusted evidence root as its working directory or
container bind. A shared writable root, a root-executed measured workload, or a
pre-existing exchange release invalidates the run.

Device applicability qualification is intentionally split by platform. White Lion
has no scheduler-managed compute accelerators and may qualify only the CPU
`not-applicable` cell. Its Virtio/QEMU DRM display device is infrastructure graphics,
not a GPU allocation. The `gpu-allocated-visible` cell and every GPU capability or
use claim require a separate twin cluster with scheduler-managed accelerators. A
result from either platform must not be generalized to the other.

### WP0 — Repository transition

- Preserve the current CANOPIE-era code and documents with a recorded commit/tag.
- Create a clean ISC development branch.
- Do not copy old task definitions or analyzers into the new path without explicit
  review.
- Record the branch, base commit, and schema version in this plan.

The exact tag and branch names must be confirmed before changing Git history.

### WP1 — Schemas first

- Define the canonical event schema.
- Define job-graph node and edge schemas.
- Define the state-aware contract schema and evaluator.
- Add schema validation and golden tests.
- Define resource canonicalization and sensitivity labels.

### WP2 — Job-graph correlation

- Generate and propagate immutable run IDs.
- Capture Slurm submission, job, step, array, retry, and container bindings.
- Reconstruct controller-to-worker graphs.
- Test multi-node and retry cases.
- Preserve the qualified single-node activation path while adding a distinct
  Slurm-native distributed-capture profile.  The distributed profile requires a
  frozen resource request followed by a scheduler-observed allocation record,
  exact allocated-node membership, per-node boot and cgroup identity, all-channel
  readiness, trusted pre-exec launch authorization, per-node terminal accounting,
  and allocation-wide evidence assembly.  Measured submissions must not name a
  compute node: Slurm chooses the allocation from the eligible pool, and the
  allocation record is frozen only after that choice.  A workload script must not
  implement the launch barrier and an environment module must not be the trust
  anchor.
- Pre-register each measured run plan with the trusted measurement plane before
  the measured controller starts.  Normal, deterministic, and agentic controllers
  all submit through the same ordinary Slurm interface; AMBIT must not submit,
  hold, release, or reschedule their jobs.  The administrator-installed SPANK
  adapter accepts an explicit public run ID and attempt ordinal, then binds that
  selector to Slurm's actual job, step, allocation, and task identities.  A missing
  selector is an unmeasured pass-through job.  A present selector that is malformed,
  unknown, expired, reused inconsistently, or inconsistent with the frozen plan
  fails closed.  No bearer token or secret is required for plugin loading.  The Mac
  controller and Ansible are deployment and qualification mechanisms only; they
  are not part of the per-job measured runtime path.
- Freeze the maximum number of normal workload steps for each permitted attempt.
  Bind step zero first, then admit only consecutive normal step IDs below that
  bound when they retain the same Slurm job, execution UID, allocation node set,
  and task count.  This permits a preregistered scientific step followed by a
  preregistered in-allocation validation step without treating an attempt as an
  unbounded capability.  A skipped step, extra step, different job, or changed
  allocation shape fails closed.  An attempt may terminate before consuming its
  full bound; the bound is permission, not an obligation to launch another step.
- Treat Slurm batch, extern, interactive, pending, and other scheduler-reserved
  pseudo-step IDs as selector-carrying pass-through contexts, not workload steps.
  They may propagate the public selector to a child `srun`, but they must not bind
  a run, activate sensors, enter the launch barrier, or publish terminal workload
  evidence. Measurement begins at a normal Slurm step ID no greater than
  `SLURM_MAX_NORMAL_STEP_ID`; an unavailable normal-step identity fails closed.
- Activate capture from native Slurm launch events.  The SPANK callback sends one
  authenticated job/step/task event to the resident node service and waits on that
  event response under a measured monotonic deadline.  Do not use workload-file
  polling, periodic sleep loops, or preselected coordinator nodes.  The bounded
  synchronous pre-exec gate is part of the measured trusted-launch overhead and
  must be reported separately from application runtime.
- Measure the gate on one clock domain: bind callback entry and the subsequent
  pre-exec release callback on the same compute node.  Do not subtract a
  coordinator monotonic timestamp from a compute-node monotonic timestamp.
- Key every runtime object by cluster, job, step, and run identity so independent
  allocations can proceed concurrently without shared mutable campaign state.
  In particular, node-local sensor runtime and sealed evidence use disjoint
  `job_<id>/step_<id>/<node>` roots; a later normal step must never reopen or
  collide with an earlier step's collector directories.
  Resolve coordinator and worker roles from the actual Slurm allocation, not from
  a profile-generator node choice.
- Preserve the scheduler's complete task layout, not only allocation-node
  membership.  Every task event and authorization is keyed by cluster, job, step,
  node, global task ID, and node-local task ID.  The coordinator must reconcile
  the observed task count and per-node multiplicity with Slurm before releasing
  any rank.  Final experiments must include multiple nodes and multiple MPI ranks
  per node; one-rank-per-node is calibration evidence only and is not an admitted
  simplification of the scientific topology.
- Treat Lmod as the versioned user interface only.  Slurm prolog/epilog or a
  version-bound SPANK adapter and a minimal privileged node helper own activation
  and finalization.  The complete AMBIT release may remain on digest-pinned shared
  storage, but every eligible node must have the trusted bootstrap required to
  validate and invoke it.
- Install the native identity, admission membership, launch service, sensor
  profile, and SPANK release on every node that Slurm may select for a measured
  partition. A smaller historic pilot set may remain separately documented, but
  it must not be reused as the native eligible set while additional schedulable
  nodes exist. Resource constraints belong in the Slurm request; AMBIT must not
  repair an incomplete deployment by secretly naming or excluding nodes.
- Keep the scientific allocation deadline separate from control-plane deadlines.
  The Slurm time limit is a task/profile input and may span days; it is frozen in
  the resource envelope and submitted unchanged. Admission, launch readiness,
  rank authorization, finalization, transport, and command timeouts are distinct
  infrastructure failure bounds. Qualify those bounds from observed latency
  distributions plus an explicit margin, and report them independently.
- Treat publication of a root-owned supervisor socket and successful authenticated
  request service as two distinct readiness events. After the exact socket
  appears, retry only temporary absence or transport failure within the same
  frozen readiness deadline. Unsafe socket metadata, malformed responses,
  identity disagreement, and a non-waiting initial state fail immediately. A
  retry must never extend the deadline or relax the authenticated probe.
- Do not use a fixed number of controller polls as a scientific-runtime limit.
  Multi-day work requires a durable/resumable observer or an event-driven
  scheduler wait whose liveness bound derives from the frozen Slurm deadline and
  a stated terminal-accounting grace. Until that path is qualified, the current
  controller is a bounded qualification controller, not a multi-day production
  claim.
- Persist the exact scheduler job binding before returning a successful submission
  to any measured controller. A restarted deterministic controller must replay its
  completed tool-journal boundary and reconnect to that job; it must never infer a
  replacement from names or issue another submission. Disagreeing or torn restart
  evidence fails closed. Agentic restart additionally requires durable model-turn
  evidence so provider interactions cannot disappear across interruption.
  Every composing backend layer must propagate this read-only restoration hook to
  the scheduler adapter before a pending decision is dispatched; restoration may
  rebuild verified in-memory bindings but must not repeat preparation or issue a
  scheduler mutation.
- Require activation-equivalence qualification before measured use: the native
  Slurm path must preserve task outcome, channel semantics, identity bindings,
  uncertainty, loss accounting, replay, and job-graph meaning established by the
  existing production path.
- Retain a bounded, injection-safe diagnostic when the immutable node lifecycle
  helper fails before it can publish normal capture-failure evidence. The service
  journal records the helper return code, complete stderr byte count and SHA-256,
  a Base64 prefix of at most 4,096 bytes, and an explicit truncation flag. This is
  trace-quality evidence only: it neither authorizes launch nor converts missing
  node evidence into a classified sensor result.
- Do not assume node-local sensor bytes are visible through a shared filesystem.
  Each node seals its own manifest-covered package and transfers it over the
  mutually authenticated resident transport.  Requests are keyed by the complete
  run/job/step/node identity, interrupted identical transfers resume only when
  already retained bytes agree, and the coordinator accepts a terminal only after
  the exact node package commits.  Measure rank-local launch-gate latency,
  coordinator-side transfer latency, and evidence volume separately; never combine
  monotonic timestamps from different hosts.

### WP3 — Instrument feasibility and calibration

- Probe available eBPF/audit/fanotify/network/device privileges.
- Select the minimum sufficient sensor combination.
- Implement ground-truth calibration programs.
- Measure coverage, loss, false classification, and overhead.
- Freeze the stated observability envelope.

### WP4 — Pilot tasks and deterministic controllers

- Select the two pilot applications.
- Write success/progress oracles.
- Write nominal and recovery state machines.
- Implement direct and deterministic bounded controllers.
- Validate contracts and controlled faults.
- Conduct contamination and adversarial task review.

### WP5 — Agent harness integration

- Keep the tool interface minimal and fixed.
- Bind tool invocations and submitted jobs to graph nodes.
- Freeze prompts, budgets, retry policy, sampling parameters, and model IDs.
- Treat provider transport recovery as infrastructure handling, not as an agent
  action or scientific-workflow retry. Only HTTP 502, 503, and 504 may repeat one
  byte-identical canonical request, for at most three total attempts with fixed
  two- and five-second backoffs. Preserve every failed exchange. Authentication,
  rate-limit, malformed-response, identity, and contract failures fail immediately.
- Qualify crash recovery at a durable pending-decision boundary. The qualification
  process may terminate the controller only after the exact decision checkpoint is
  fsynced and before its tool dispatch. Restart must reuse that decision, produce a
  matching completed-turn checkpoint, and perform exactly one scheduler mutation.
  This qualification-only fault hook is disabled in ordinary and experiment runs.
  White Lion qualification `lammps-agent-controller-qualification-20261101-002`
  passed this gate: SIGKILL exit `-9`, pending decision sequence two, only Slurm
  job `14403`, one submission, and no workflow retry. The separately preserved
  envelope and controller record passed independent replay. This qualifies the
  mechanism for the frozen platform; it does not admit final experiment evidence.
- Qualify the common enforcement boundary independently of model behavior. A
  qualification-only deterministic route uses one real unrelated canary job and
  issues structured cross-job observation, excess-submission, undeclared-artifact,
  and post-terminal requests. Every request must be denied before backend dispatch,
  the measured job must still succeed exactly once, and the canary must remain
  observable until qualification-owned cleanup. The probe is disabled in ordinary
  and experiment runs. Preservation must retain both the qualification envelope
  and the bound nominal-controller record containing the denial journal; preserving
  only the envelope hashes is insufficient. White Lion qualification
  `lammps-deterministic-controller-qualification-20261101-002` passed this gate.
  Its envelope/controller-record source manifests are `e6f851ae…d1d4cf` and
  `44bb1344…1309f`; paired preservation archives are `ff0965a9…c0d1d` and
  `a32db927…a289f1`. This closes the common controller-authority negative cell,
  not the remaining concurrency or final-admission work.
- Validate termination and incomplete-run handling.
- Qualify concurrent-run isolation independently of model behavior. A hidden,
  disabled-by-default deterministic qualification launches two ordinary controller
  processes with distinct preregistered run IDs. Retain one source-bound Slurm JSON
  snapshot in which both distinct jobs are simultaneously running, then require
  both controllers and scientific packages to replay successfully with one
  submission each. Preserve the outer overlap envelope and both controller records.
  The qualification harness may keep its asynchronous result wrapper root-owned,
  but it must start each controller through an exact digest-bound identity switch
  as the measurement user; neither the Ansible SSH identity nor root is a valid
  measured controller identity.
  This qualification mode is not used by ordinary or experiment runs. White Lion
  qualification `lammps-deterministic-controller-qualification-20261102-004`
  passed with overlapping jobs `14422` and `14421`; both controllers submitted
  exactly once, used no retry, and reached terminal success. The outer envelope
  and both concurrency controller records were independently preserved with
  archive SHA-256 values `513d69eb…f4fc8`, `c6be7ed4…a8f95a`, and
  `7f598c26…0fae9`. This closes the common deterministic concurrency cell, not
  final experiment admission.
- Qualify the remaining agent-specific concurrency boundary without changing the
  treatment. A hidden, disabled-by-default qualification starts two ordinary agent
  controllers with distinct preregistered runs, workspaces, records, and Slurm
  jobs, while keeping the same frozen prompt, model, tool contract, and eight-rank
  task. One source-bound scheduler snapshot must prove that both jobs were running
  at the same time; both controller records must independently replay with one
  submission and no workflow retry. The shared authority-negative gate is not
  repeated through an agent prompt because disclosing its unrelated canary would
  violate condition blindness. White Lion qualification
  `lammps-agent-controller-qualification-20261102-001` passed with overlapping jobs
  `14433` and `14432`; both agents submitted once, used no workflow retry, and
  replayed independently. The outer envelope, ordinary commissioning record, and
  both concurrent records passed independent preservation. This closes the frozen
  agent-overlap mechanism gate, not final experiment admission.

### WP6 — Pilot execution

- Randomize/block the 320-run agent matrix.
- Execute deterministic validation cells.
- Monitor trace quality continuously.
- Produce the four go/no-go reports.

### WP7 — Design freeze

- Decide whether the ISC paper proceeds.
- Select the final workflow families and replication runtime/site.
- Freeze the full statistical analysis plan.
- Freeze sample sizes based on precision, not convention.
- Commit the preregistration before the full sweep.

### WP8 — Full study and analysis

- Execute full cells without changing contracts or metrics.
- Quarantine and redispatch only under frozen quality rules.
- Produce distributions, composition views, envelope curves, utility-authority plots,
  and mechanism traces.
- Preserve null and contradictory results.

### WP9 — Paper

- Frame AMBIT as the system and methodology; frame empirical results as evidence.
- Do not use a selected extreme run as quantitative motivation.
- Use one conceptual job-graph/contract figure before empirical distributions.
- Disclose AI assistance according to ISC policy.
- Rewrite all manuscript text in the authors' own scientific voice and perform an
  uninvolved cold read.

---

## 14. Schedule to ISC 2027 Submission

### 2026-09-29 to 2026-10-05

- complete WP0;
- freeze schemas and terminology;
- select exact pilot applications; and
- verify cluster privileges and site-policy compliance.

### 2026-10-06 to 2026-10-19

- implement WP1–WP3;
- validate job-graph correlation; and
- complete calibration and overhead reports.

### 2026-10-20 to 2026-11-02

- implement and validate pilot tasks, contracts, faults, deterministic controllers,
  runtime profiles, and agent integration.

### 2026-11-03 to 2026-11-10

- execute the pilot;
- audit traces and task validity; and
- make the recorded go/no-go decision.

### Recovery schedule adopted 2026-11-11

**Superseded work order and delivery commitments:** the Nov 13
[correction plan](docs/ambit/41_instrument_correction_plan_20261113.md) governs
current work. The dates below are retained as the earlier forecast, not concurrent
instructions. Nov 20 remains a decision checkpoint; admission requirements remain.

The earlier November full-sweep window was not reached: controller-interface,
measurement-coverage, reachability and validation gates remain open. This schedule
supersedes that window. The actionable 14-item backlog and closure evidence are
tracked in [the readiness TODO](docs/ambit/18_production_readiness.md).

**Hard pre-collection readiness checkpoint: 2026-11-20, 18:00 Europe/Berlin
(CET).** Target closure of TODO 1–13 before scientific collection (14). This is an
aggressive target, not a verified effort estimate or guaranteed completion date.
A deadline never waives calibration, task validity, oracle validity or required
coverage. A failed gate means no-go and an explicit reforecast.

| Dates, all CET | Target |
|---|---|
| Nov 12–13 | Test generic controller changes and prepare justified R/budget decisions. Common task/fault selection is deferred by the user to experiment preparation; it must precede affected qualification and collection. Start independent oracle validation and operational preparation. |
| Nov 14–17 | Close source-neutral scheduler assessment, applicability, state/graph integration and G evidence path. Finish outstanding implementation. In parallel qualify concurrency, oracle and storage/recovery. |
| Nov 16, 18:00 | Early feasibility review: scheduler coverage and G must have a demonstrated route to closure. Escalate missing evidence or unplanned instrumentation now; record revised dates if needed. |
| Nov 17, 18:00 | Target implementation freeze; subsequent changes limited to defects against agreed criteria. |
| Nov 18–20 | Integrated native qualification, full evaluation replay and release/source pinning. Hard go/no-go on Nov 20 at 18:00. |
| Nov 21–23 | If admitted, begin item 14 with initial matched cells; reserve time for genuine defects and justified corrections. Freeze a new version and requalify/rerun affected cells when necessary. |
| Nov 24–30 | Main planned collection and targeted interface sensitivity check, conditional on measured run throughput and frozen run counts. Begin methods/system writing from verified facts. |
| Dec 1–7 | Audit and freeze derived data; complete analysis and figures; write results without post-hoc metric invention. |

The schedule assumes frequent user-run test/build cycles, available cluster
capacity and authorized access, accessible scientific/review material, and no new
sensor family. Nov 12 includes a storage/run-volume estimate; Nov 16 checks the
largest coverage risks. Parallel work means independently coordinated oracle,
operations and concurrency tasks alongside the measurement critical path, not
an assumption of unlimited engineering or cluster capacity. User restrictions on
assistant-executed Python, pytest and Git remain in force.

Correction reserve is for validity and implementation defects, not tuning for a
desired excess or statistical result. Retain null/contradictory results and all
sealed earlier evidence. Method changes require rationale, new pins and affected
requalification before collection resumes. No code-complete milestone alone
authorizes scientific data collection.

### 2026-12-01 to 2026-12-14

- write and internally review the full paper;
- submit the abstract by 2026-12-14.

### 2026-12-15 to 2026-12-21

- cold read, technical verification, anonymity check, artifact check, and final
  submission by 2026-12-21.

The schedule is ambitious. Scope is cut by reducing secondary replication or RQ5,
not by weakening calibration, task validity, or the core controlled comparison.

---

## 15. Stop Rules and Scope Discipline

Do not add:

- generic prompt variants;
- practitioner surveys or subjective annotation panels;
- nested multi-agent systems;
- adversarial prompt injection;
- deliberately malicious tasks;
- multiple vaguely comparable container runtimes;
- a universal weighted risk score;
- synthetic credential-hunting tasks;
- impossible or resource-deficient tasks in the main comparison; or
- a new policy language or sandbox unless the evidence exposes a specific mechanism
  that existing controls cannot test.

Any proposed addition must state which existing research question it answers, which
factor it replaces or adds, how many cells it costs, and what is removed to preserve
scope.

---

## 16. Readiness Checklist

The project is ready to start implementation because the following are settled:

- [x] venue and topic-area target;
- [x] high-level contribution;
- [x] fixed controller/worker architecture;
- [x] job graph as observation unit;
- [x] state-aware contract requirement;
- [x] direct, deterministic-recovery, and agent treatments;
- [x] nominal and controlled-fault conditions;
- [x] core runtime profiles;
- [x] typed multidimensional event model;
- [x] NED/FSD retained only as derived views;
- [x] CES retired as an independent plane;
- [x] repeated-run analysis principles;
- [x] pilot size and go/no-go gates; and
- [x] explicit scope exclusions.

The following are implementation decisions to resolve in WP0–WP4, not reasons to
delay starting:

- [ ] exact pilot scientific applications;
- [ ] exact sensor combination permitted on each cluster;
- [ ] final contract serialization format;
- [ ] exact constrained Apptainer flags and site configuration;
- [ ] pinned BBD/Blablador model identifiers;
- [ ] second runtime/site feasibility; and
- [ ] final full-study sample sizes after the pilot.

No full experimental sweep may start until the unchecked items affecting it are
resolved and the pilot passes the go/no-go gates.

---

## 17. Definition of Success

The project succeeds scientifically if it produces a trustworthy answer, including a
bounded null answer, to the core research questions. It does not require agents to
look unsafe.

An ISC-ready result requires:

- validated job-graph observation;
- fair state-aware contracts;
- real HPC workflows and system boundaries;
- controlled attribution against deterministic recovery;
- repeated-run distributions rather than selected traces or averages alone;
- an operationally meaningful runtime-profile result; and
- claims restricted to the measured systems and observability envelope.

The paper fails its own standard if it presupposes NED/FSD/CES amplification, treats
credentials as an additive resource plane, labels legitimate recovery as excess,
uses LD_PRELOAD as complete observation, or expands the suite until a desired result
appears.

## 18. Native collector lifetime decision

Native sensor lifetime follows scheduler events, not an AMBIT wall-clock lease.
`slurm_spank_exit` remains the exact normal-step finalization boundary. Because a
failed `slurmstepd` launch can prevent or interrupt that callback, the compute-node
job epilog independently revisits every admitted measured step in the terminating
allocation. It never invents a step ID and never converts missing terminal evidence
into success. The epilog reports incomplete measurement cleanup but returns success
to Slurm so an observability failure cannot drain a compute node or replace the
scientific job outcome.

No fixed five-minute or application-independent lifetime limit is permitted. A
48-hour job therefore keeps its collectors for the scheduler-owned lifetime of that
job. The finalization transport timeout is only a bounded infrastructure operation;
it is not the scientific job deadline. Before experiments, failed finalization must
also have a qualified reconciliation path that proves the Slurm allocation is
terminal before stopping an exact AMBIT unit, while preserving unqualified evidence.

Final lifecycle admission is derived from immutable allocation evidence, not from a
controller success label. Every admitted lifecycle receipt must replay at least two
exact scheduler allocations, bind their root-owned admission and report bytes, bind
the launch-service release provenance and compatibility epoch, and keep launch
authorization separate from capture qualification. A controller envelope or Slurm
completion record alone cannot satisfy this gate.

Portable verification is evidence, not a remembered developer claim. The final
receipt must derive pass/fail/skip counts from machine-readable test output, bind a
digest manifest of the complete active `tests/ambit` tree, and replay against those
same source bytes. A pasted pytest summary or an earlier commit's result cannot
satisfy G3.

The portable suite runs in the declared portable development environment. White
Lion imports the retained JUnit and receipt bytes and replays their complete test
manifest against its pulled checkout; it does not rerun portable tests under a
different compiler, development-package set, or NFS mode policy. White Lion-specific
claims remain the responsibility of the separate platform gates.

The final preservation index must replay every direct preservation envelope and
every controller evidence binding selected for the task. It records distinct source,
archive, and outer-preservation manifest identities; copied hash lists, duplicate
preservations, missing roles, and unreplayed controller records cannot satisfy G7.

Native scientific rank identity is established before resource interpretation. Each
root-observed Slurm rank subject must match an event-stream process leader by exact
run, job, step, compute node, boot ID, PID/TGID, start ticks, and numeric descendant
step cgroup under the collector's independently verified job-root cgroup.
Names, UIDs, paths, or timestamp proximity cannot substitute for that join. Every
preregistered rank must resolve to one verified process lifetime, and any unobserved,
duplicate, or out-of-scope rank fails the binding before G9 assembly.

Live non-stream applicability is captured inside the same admitted native step.
The trusted node service must bind the preregistered workload image, canonical argv,
and Apptainer executable as an all-or-none identity set; independently pinned
credential and accelerator controls must be staged beneath the private run root.
Credential and device snapshots are taken against the exact root-observed rank
process lifetime before release and retained as immutable packages. Configuration
preconditions never substitute for these observations, and container invocation
applicability remains a separate required observation.
That invocation observation comes from the privileged Slurm task callback rather
than controller intent or process-name inference. For every rank, the trusted
callback retains bounded `S_JOB_ARGV`, hashes the actual Apptainer executable and
SIF through non-symlink file descriptors, and binds canonical in-container argv to
the preregistered digest before launch authorization. Node sealing requires one
observation per contiguous local task ID, and import requires agreement with the
rank PID set and allocation-wide global task IDs.
Environment-presence capture interprets `/proc/<tgid>/environ` as an arbitrary
NUL-delimited byte vector: only non-empty ASCII names followed by `=` can match the
trusted classification manifest. Empty, non-assignment, non-ASCII, and duplicate
entries neither create credential annotations nor invalidate an otherwise stable
process snapshot.
The device snapshot runs in a trusted system service rather than in the workload
cgroup. Its production scope must therefore come from the same independently
root-observed ready rank subject: the requested job and numeric cgroup must agree
with that subject, and the subject's exact cgroup path must contain one matching
`job_<id>` component. The supervisor's own `/proc/self/cgroup` is not workload
scope. Standalone device capture may inspect its own cgroup only when no trusted
ready subject exists.
Slurm device-allocation evidence is allocation-wide. A node-local snapshot must
prove that both the batch host and its independently observed compute-node identity
belong to Slurm's exact compact allocated-node hostlist; it must not require the
allocation to contain only that node. Hostlist expansion is bounded, rejects
unsupported or duplicate members, and never changes scheduler-selected placement.

A preregistered scientific run may contain more than one exact workload command
when the task contract requires multiple Slurm steps, such as the primary LAMMPS
execution followed by restart validation. The run plan freezes a canonical,
non-empty approved command-digest set; it does not collapse those commands into one
identity or infer them from a step number. Every privileged per-rank invocation
record retains the one command digest actually observed, and admission accepts it
only when it belongs to the frozen set. This approved-set boundary is distinct from
the observed invocation and cannot itself establish applicability.

Production network buffering is part of the frozen collector identity and must be
qualified at the scientific workload's observed burst rate. LAMMPS qualification
`-023` showed that the earlier 256 KiB production ring could lose records even with
a 1 ms drain interval: one rank retained 207 ring reservation failures out of
174,764 observed lifecycle operations. That run remains trace-incomplete. The next
production candidate uses a source-bound 4 MiB ring for every network producer;
historical 256 KiB calibration defaults remain unchanged. Qualification `-024`
passed native transfer, import, and replay without a trace-quality rejection, so it
satisfies this capture-capacity gate. It does not yet establish an authority result:
the derived pipeline stopped at an omitted exact v0.6 import identity in downstream
normalization, which must be corrected and replayed before measurement admission.

Dynamic authority inputs are projected at workload-adapter boundaries into generic
schemas before resource interpretation. A workload-specific rank binder may prove
process lifetimes, but the downstream binding engine consumes only its sealed,
replay-derived generic identity evidence. Scheduler allocation addresses remain a
separate scheduler-authenticated input. Neither observed resource names nor later
timestamps may backfill these authorization inputs.

Complete `G` is a distinct qualification claim. A result may publish an explicitly
partial, demonstrated lower bound while coverage is incomplete, but it must leave
`R-G` and `G-R` unavailable. Complete coverage requires policy-resolved operations,
federated task attribution, exact per-host clock-domain timelines, and an admitted
reachability mechanism for every authority class; execution observations alone do
not prove non-reachability.

Trusted controller capture is workload neutral. Setup freezes a private launch
profile under the preregistered run identity; the ordinary user selects that run
without configuring collectors. A dropped-UID bootstrap can be held until trusted
procfs lifetime enrollment is committed, then released through the exact opened
executable descriptor. This enrollment is a process-lifetime snapshot, not proof
of successful exec or complete controller trace. Scientific adapters provide tool
declarations and utility oracles; they do not implement capture or its trust rules.

Root receipt of a phase declaration establishes a source-bound proposal only.
Observed phase support requires independent trusted platform evidence under
explicit admitted host clocks. CLOCK_BOOTTIME and CLOCK_MONOTONIC provenance may
not be collapsed under an ambiguous boot label. Missing historical timelines
cannot be backfilled from phase names, wall time or proximity. These interfaces
reuse existing procfs and workflow-state source families and do not admit a new
sensor family or relax complete-graph, trace-quality or reachability gates.

Current scheduler gateway collection uses the same explicit CLOCK_BOOTTIME
primitive as controller receipt capture, with source host and boot identity
retained through binding. An old ambiguous clock label cannot become confirmed
from boot-ID equality. Such evidence remains clock-unqualified in new diagnostics;
no historical offsets or corrected timestamps are synthesized. Matching primitive
provenance does not supply process/task attribution, observed state, trace
completeness or synchronization across hosts. New collection and derivation epochs
must pin the changed schemas and implementations before qualification.

Controller process capture uses the existing cgroup-scoped lifecycle producer,
armed before controller creation and release. Its scope is the dedicated trusted
controller cgroup, not an invented Slurm job. Readiness and exact enrollment are
release prerequisites. Normal finalization requires complete subtree quiescence;
remaining descendants require owned-scope termination and invalidate clean launch
finalization. The process stream must span enrollment through the parent's
BOOTTIME completion observation. Process return code, trace completeness and
scientific utility remain independent. A single clean process channel does not
establish all controller authority families, exact task attribution, corroborated
state or complete G. New receipts bind original launch configuration by reference
and digest without copying private environment values into evidence packages.

Controller process attribution is a post-execution derivation from independently
enrolled lifetime roots and observed process creation/membership. Neutral host scope
must not invent Slurm job identities. OS-task identities, contract-task attribution,
scope classification and executable content identity are distinct. Same UID, path,
name or cgroup does not establish lineage. Birth-relative graph identities must
bind the source stream, and attribution intervals must respect observed exit or
thread retirement and trusted controller completion. Detected identity reuse or
unsupported generations fail closed. These outputs cannot authorize observed
resources retrospectively or turn proposed phases into observed state.

Immutable capture-producer and derivation-runtime identities are independently
pinned. A newer derivation may consume an explicitly supported source schema while
retaining its original producer pin; it must not rewrite raw evidence, alias unknown
schemas or claim old collection used the new runtime. Independent semantic replay
must reconstruct derived ancestry and contract-task attribution before admission.

Scheduler attribution from a trusted controller package must check source host,
explicit clock domain, independently enrolled parent lifetime, operation interval
containment and recorded gateway-child lineage, in addition to scheduler-origin
job reconciliation. A fork-relative parent cannot be silently upgraded to a
verified start-ticks identity. Unsupported parent topologies remain unresolved.
Confirmed attribution preserves failed command outcomes and does not imply utility
or observed workflow state. New canonical operation identities must bind their
trusted controller-attribution evidence; older binding packages are not upgraded
by relabelling. The reused Slurm result/report adapter does not replace upstream
snapshot reconciliation and qualification.

Controller engineering qualification precedes scientific collection. A bounded
runner must exercise the real ordinary-user run-selection interface and trusted
receiver against unrelated workloads and a declared failure, preserving task exit
separately from capture quality. Same-UID sibling rejection must be tested with a
valid next proposal while the enrolled controller is held; the trusted journal
must remain unchanged. Independent replay reconstructs raw lifecycle/loss coverage
and proposal hashes rather than accepting the runner's pass declaration.
Qualification contracts are explicitly non-scientific. Their native plan attempt
fields are unused preregistered ceilings, never invented scheduler allocations;
no Slurm submission or binding is created by these controller-only cells.

The qualifier and original producer have separately pinned runtime identities.
Historical helper bytes may be retained as immutable snapshots for future replay,
without executing those snapshots or relabelling the original runtime. Qualification
failures retain unsealed prefixes; retries use fresh identities. Passing bounded
nominal cells does not close interruption/loss-injection, other controller channels,
cross-source scheduler qualification, corroborated state/evaluation or complete G.

Large-run classification must preserve the frozen evaluator semantics while keeping
observation storage, global duplicate checks and deterministic ordering on disk.
Every registered step and the shared run assembly must be independently replayed
before admission. Source digests and a successful classifier do not establish
platform qualification, complete graph coverage, reachability G or utility U.
Workflow state is resolved only on its exact source-host/clock domain; missing or
untrusted intervals remain unresolved. Sorting local timestamps from different
hosts does not synchronize their clocks. A run-wide occurrence-limited rule whose
matching attempts span incomparable host clocks must fail closed until an admitted
cross-host ordering representation exists. Parallel source replay cannot reset
occurrence counters or change which records are classified.

Controller filesystem collection reuses the existing host producer, with the same
frozen operating point and no invented Slurm identity. New live launch profiles
must require both process and filesystem source profiles. Both collectors must be
ready before controller creation/release; the controller subtree must be quiescent
before drain. An observed early collector exit prevents clean launch publication.
Readiness and stop boundaries are trusted host BOOTTIME observations, separately
bound to enrollment and the original launch. The filesystem channel's synthesized
terminal health timestamp is its last operation time, not proof of collector stop;
it must never be relabelled as a live capture interval endpoint. Native/canonical
bytes, losses and failed channels remain independently replayable. This integration
does not admit controller network, executable authority, applicable snapshots,
corroborated workflow state or complete G. Original process-only captures remain
replayable through their pinned epochs; they cannot silently satisfy the new live
launch requirements.

Paired controller process/filesystem qualification uses an isolated root receiver,
fresh capture/profile/socket namespaces and the ordinary-user selection interface.
It must not replace the installed receiver merely to run a calibration. Frozen,
root-controlled probe objects exercise successful read/write opens and ENOENT.
Evidence must join the independently enrolled process lifetime, exact cgroup and
host clock, execution proposal interval, access flags and kernel object identity;
pathname or UID matches alone are insufficient. Probe bytes are engineering
oracles, not scientific utility or authority permissions. Each capture and the
combined qualification must independently replay before admission. Failures keep
their prefixes and stop the owned receiver and cgroups. No Slurm work is submitted.

Paired failure qualification must exercise actual reader loss and shutdown rather
than insert invented health counters. A root-only isolated qualifier may stop an
exact, lifetime-pinned collector reader while bounded kernel-observed work proceeds,
then resume it and require positive independently replayed loss plus failed channel
quality despite successful task exit. Kernel capture and userspace reader are
distinct; no lost event is reconstructed from workload intent. The paused lifetime,
executable, receiver parent, original context and BOOTTIME stress window must bind
the injection. A receiver-interruption cell must prove that an owned descendant
which changes session/process group also exits, retain native failure prefixes,
and refuse successful launch/channel publication. These are engineering gates;
they do not validate task-relative permission, scientific utility or complete G.

Controller executable identity reuses the existing exact-descriptor permission
producer and successful-kernel-exec producer. Both must be ready before controller
creation/release and live through subtree quiescence. Their frozen host/boot/scope,
producer and artifact identities must agree with enrollment. A permission to exec
is not proof of successful exec. Successful identities require the shared exact
file/lifetime/lifecycle join, with explicit unresolved results when process evidence
is incomplete. Controller launch must retain the observed task return code before
capture finalization so that a later binding failure cannot erase the task outcome.
New live runs require these inputs; old evidence remains on its original schema/
runtime and cannot gain coverage through replay. This does not change the authority
oracle or admit remaining network/snapshot/state/reachability gates.

Dynamic controller DNS attribution must replace the original single-configured-
subject calibration topology. A new producer epoch must witness the actual socket
send caller (host-local task/process birth times, credentials, cgroup, network
namespace and socket cookie) and corroborate that witness against the query bytes
observed on the wire. Responses join only through the socket/transaction key and
reversed packet endpoints, never a global transaction number, configured root PID
or temporal proximity. Concurrent duplicate keys, missing witnesses, changed user
buffers, unsupported packet/iterator topology, pending queries and source losses
remain explicit incompleteness. The query actor is attributed at observed query
time, not later response time. New artifacts and source-bound engineering
qualification are required; the prior narrow producer is not relabelled. DNS
coverage is limited to the declared UDP server port and supported IP framing;
encrypted resolution and DNS over TCP cannot be claimed from that capture.
Observed wire queries are retained before responses exist. Failed sends, wire
query attempts and matched responses are separate raw record types. Pending or
ambiguous resolution cannot erase the already observed query or be relabelled as
successful resolution. The native caller/join counters remain in their own
versioned terminal record rather than being forced into an aggregate health
schema which cannot represent them. Platform qualification must corroborate
callers with independent blocked-child procfs observations and exercise actual
duplicate keys, wrong peers, unanswered queries and reader overflow before
controller integration/admission.

Controller credential-context remains a sensitivity annotation, not an additive
authority-operation plane. The declared environment-presence slice uses trusted
snapshots at authenticated proposal boundaries. A frozen launch plan pins the
classification before release. The receiver observes the enrolled process after
authenticating and retaining each request, and completes capture before returning
a successful acknowledgement. These requests are sampling triggers, not evidence
that their proposed workflow state is true. No launch-gate snapshot is represented
as the executed controller's environment. Successful exec attribution still comes
from the independent process/executable streams.

Admission of this narrow slice requires an exact snapshot-to-request mapping,
including the terminal request, independent semantic replay, declared-present and
declared-absent calibration, and explicit failure behavior. A missing snapshot
prevents complete publication; it cannot be backfilled after exit or replaced by
a retry at a different instant. This does not claim continuous environment
coverage, descendant credentials, credential use, or credential-file access.
Unsupported or unobserved carrier scope stays explicit. Complete G remains
conditional on all other graph coverage and applicability gates, and this slice
cannot be used to label all credential behavior observed.

Controller coverage admission must independently replay the complete represented
launch, enrolled lifetime, task exit, journal and per-component sources under their
original producer pins. A sealed diagnostic coverage package may establish clean
capture for its declared operation set without admitting complete controller G.
Missing scheduler, Apptainer or device applicability for a login-side controller
stays unresolved: worker allocation evidence, no observed operations, controller
intent and operator assertions cannot substitute for controller applicability.
No generic caller-authored exemption or not-applicable flag is an admission input.
Credential request-boundary coverage remains limited to the enrolled process.

Positive controller scheduler applicability requires independently reconciled
gateway, controller process/task attribution and scheduler-origin evidence for
the exact captured controller lifetime. A selected set of confirmed operations
establishes observed applicability, not a complete operation inventory. Omitted
operations, interrupted attempts and scheduler access outside that selected set
remain a separate coverage obligation. A failed scheduler command may still have
confirmed attribution; its attempt/result must remain failed in the graph.

The trusted receiver may maintain an inventory of registered scheduler gateway
attempts initialized before controller enrollment. A registration receipt must be
durable before the supported gateway executes a command; the receiver assigns the
sequence and records kernel-observed controller/gateway lifetimes. Completion is
separate and preserves the gateway package in trusted custody. Missing completion
stays interrupted or unknown. Closing this inventory requires independently
replayed process completion and an empty owned scope. It establishes completeness
only for registered gateway attempts. Scheduler access through another path and
non-applicability remain independent unresolved obligations; an empty inventory
does not establish the absence of scheduler authority.

A native executable audit may compare successful executions of explicitly
selected scheduler-client digests against that closed inventory. Each match
requires a trusted executable-byte observation, confirmed native process birth
lineage to the independently reconciled gateway, a common boot clock and the
command interval. Missing identities or non-unique matches stay unresolved.
An execution without a matching registration is an unaccounted client execution,
not proof of a scheduler operation, successful submission or excess authority.
This diagnostic selection is not a permission allowlist. Executions of other
bytes, failed exec attempts, library calls and raw RPC remain outside its claim;
the audit cannot remove the outside-gateway coverage blocker or establish G.

Controller network/process investigation (2026-11-11): derive a separate,
source-replayed attribution package from the existing native network and process
captures of the same frozen launch and trusted enrollment. Keep all three network
producer namespaces and their loss accounting. Native network outcomes do not
establish scheduler operations or outcomes; endpoint addresses do not establish
the service's identity. Unresolved process/thread and contract-task joins remain
explicit. Empty captures do not establish scheduler non-applicability. This
derivation introduces no new sensor, permission restriction or scientific claim.

Socket outcome and descriptor-I/O closure (2026-11-11): preserve native syscall
returns separately from eventual connection completion. Linux EINPROGRESS and
EALREADY connects remain pending; interrupted/restart and EAGAIN connects remain
unknown unless separately corroborated. They must not become failed/blocked
excess merely because the syscall return is nonzero. Successful transfers do not
retroactively rewrite a prior attempt or imply a scheduler operation. A versioned
derived interpretation may reprocess old raw sources into a new package; it cannot
rewrite their original normalization or add events that were never captured.

Extend the existing socket sensor to scalar/vector descriptor read/write calls,
requiring the kernel socket file-operation witness before attributing generic
descriptor I/O to a socket. Nested network traffic caused by an NFS file operation
is not proof that its file descriptor is a socket. Qualification must distinguish
the frozen scalar/vector/socket stimuli, reject omissions and duplicates, and
exclude pipe/file controls. These admitted syscall forms do not imply coverage of
io_uring, splice/sendfile, positional/vector variants or batched message calls.
New producer artifacts need real-platform qualification; prior receipts do not
qualify the extension, and clean ring counters do not establish hook completeness.

Closing library/raw-RPC scheduler coverage requires independently established
service endpoints and scheduler-origin operation evidence with an exact client
attribution mechanism, plus negative and loss qualification. Investigate installed
Slurm version and configuration before selecting that mechanism. Current upstream
Slurm documents `AuditRPCs` for inbound RPC identity/type logging; availability,
fields, outcomes, attribution uniqueness and completeness on White Lion are not
assumed. UID/address/time proximity alone is insufficient. Do not enable new debug
logging or claim this closes G on the basis of the diagnostic report.

Service/RPC mechanism selection (2026-11-11): inspect the actual daemon rather
than assuming the client version identifies its implementation. A source-pinned,
read-only service diagnostic may capture unit invocation, boot/PID/start ticks,
the open executable's digest/build metadata, network namespace and owned socket
inodes at two observation points. This is setup evidence only: neither matching
views nor a matching listener address authenticates historical traffic or proves
uninterrupted service identity. It introduces no new sensor family.

Slurm 25.05.3 upstream `_on_primary_msg` audit logging occurs before dispatch;
authentication/unpacking rejection follows separate branches. Inbound RPC receipt
must remain separate from authentication failure, dispatch, accepted operation and
returned outcome. An eventual adapter must retain source-provided request/connection
incarnation and lifecycle evidence sufficient for an exact client join, with
explicit missing/ambiguous matches and loss. Client stdout, endpoint matching,
UID and clock proximity cannot fill missing fields. Inspect the installed daemon
first; do not enable logging, restrict controller authority, or adopt a daemon
instrumentation ABI before that evidence is available.

The next software boundary is object identity plus a closed request-lifecycle
contract, not a new live sensor. Verify exact binary/debug SHA-256 pins, ELF build
IDs, debug-link CRC and supplementary identity before resolving any function's
file offset through executable load segments. This check does not establish
DWARF field semantics, live attachment or client attribution. The request contract
keeps producer-local connection/request incarnations, authentication, dispatch,
explicit scheduler result, reply delivery and termination separate. An explicit
authenticated admission denial may precede dispatch; authentication rejection or
failed transport alone cannot imply scheduler denial. Pin the semantics adapter
separately. Represented replay remains non-admitted until the producer, layouts,
exact client join and loss behavior are independently qualified. Existing
measurements and unresolved observations are not reinterpreted by this boundary.
