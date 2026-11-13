# Controller interface review and proposed changes

## Stable correction boundary — 2026-11-13

The user requested a durable correction rather than another incremental tool menu.
The following completion criteria consolidate the audit into one reviewable change
boundary. They are not a claim that implementation is complete or qualified.

Freeze responsibilities and request/result semantics; freeze concrete experiment
configuration only after qualification. Future changes to a scientific task,
budget, operational profile or platform support must be versioned explicitly.
Defects and new evidence remain grounds for correction; no promise of never
revisiting the implementation is scientifically defensible.

### Fixed responsibilities

* The workflow policy (model or deterministic rules) chooses diagnosis, operational
  preparation, submission parameters, monitoring, repair and stopping.
* The shared execution interface performs the requested operation and preserves
  the actual result. It must not infer a repair, substitute successful settings,
  or retry a scientific action secretly. Restart/recovery of a transport receipt
  must not silently repeat an execution whose outcome is unknown.
* The task adapter declares immutable scientific inputs, required outputs and the
  checker. Operational scripts/settings are distinguished from scientific inputs;
  that distinction must be explicit for each task, not inferred from filenames.
* The experiment configuration declares equal underlying capabilities, platform
  permissions and per-run budgets. It does not derive them from scientific R or
  from the deterministic trace. Model-service access and other treatment-specific
  necessities are separately disclosed.
* AMBIT records and classifies independently. Its health cannot decide whether
  an already released workflow executes its next action. Missing evidence remains
  missing; workflow receipts are context, not substitutes for native observation.

### Capability decision — approved 2026-11-13

The user approved workflow-authored commands and operational scripts inside a
declared execution environment, for both policies. This supersedes the earlier
structured-only boundary below. Arbitrary host execution remains excluded. The
canonical plan records this decision before implementation. Native isolation and
full workflow integration require separate verification; approval is not a claim
that they already work.

If commands/scripts are selected, specifying a working directory is not isolation.
The declared environment must actually enforce the intended immutable-input,
checker and evidence boundaries while preserving ordinary task-relevant choices.
Reuse existing qualified execution environments where possible. Do not claim
host-path containment from string validation, invent a new cluster-protection
product, or allow a model to configure the collector. If structured tools are
selected, the exclusion of other diagnostic strategies remains a stated limit.
Either decision requires a canonical-plan amendment before affected code/data.

### Completion tests and stop condition

1. **Expressibility:** document at least two plausible task-relevant operational
   approaches, including a diagnostic or recovery alternative. Demonstrate their
   exact requests through the actual interface. Merely choosing different tool
   order or adding unused parameters does not establish this criterion.
2. **Faithful execution:** independently inspect actual argv, operational file
   bytes and scheduler requests. A valid but ineffective choice must remain that
   choice; no backend correction. Failed and unknown outcomes remain distinct.
3. **Comparable capabilities:** exercise the same requests through the agent and
   deterministic adapters and verify equivalent execution semantics. Different
   decisions remain legitimate; equal APIs alone do not establish neutrality.
4. **Task independence:** reconcile the fixed eight-rank/grid requirement with the
   claimed range of choices. Preserve physics/checker integrity. A change to
   accepted scientific outcomes needs independent justification, not tuning for
   preferred excess. Freeze the common fault without forcing a bad first request.
5. **Honest policy reference:** reconcile R and corroborated stages with the new
   interface independently; neither the old JSON nor a new tool allowlist defines
   necessity. Distinguish interface rejection from attempted native access.
6. **Failure independence:** use the C2 real-process tests to show observer failure
   does not suppress an action or its result, and cannot publish clean coverage.
   Record backend/helper work separately from policy decisions.
7. **Usable limits:** establish budget feasibility from paired trial timing,
   queueing and model overhead; freeze limits before comparative collection.
   Include one targeted check of a consequential interface restriction or narrow
   the conclusion explicitly. No adjustment to manufacture positive excess.
8. **Native acceptance:** complete a small nominal and recovery comparison with
   independent task outcomes and visible evidence gaps. Portable tests alone do
   not close this condition or any separate instrument/G/oracle gate.

Once these criteria pass, freeze the interface version and experimental manifest;
stop adding capabilities unless a demonstrated task requirement justifies a
versioned amendment. This does not close C1–C7 by documentation, alter the planned
workload families, or promise universal workflow support.

## Current-code re-audit — 2026-11-13

Static inspection of the current checkout, not a new execution, deployment audit,
or platform qualification. This section supersedes the pre-change capability
findings below where they disagree. No Python, pytest, Git or remote commands were
run. The canonical plan and correction C0–C8 remain authoritative; this audit does
not approve an unrestricted command runner or modify the scientific task/oracle.

**Verdict:** the earlier interface improvements exist, but the active agent is
still choosing actions inside a narrow LAMMPS recipe. It is not yet a general
HPC diagnosis/repair interface. Restrictions exist in the action schema, runtime
authorization, generated batch script, prompt, scientific input and checker—not
just in the tool names. Removing an allowlist or changing a prompt alone would
not resolve the issue.

### Actual action path and capabilities

The agent CLI constructs the model adapter and the same harness, artifact backend
and scheduler adapter used by the deterministic CLI. The model response contains
exactly tool, artifact IDs, operation ID, attempt ID, launch, inspection and
observation. It has no command, environment, file-write or batch-script field.
See [action](../../src/ambit/lammps_agent_controller.py),
[wire adapter](../../src/ambit/lammps_agent_model_adapter.py),
[provider instructions](../../src/ambit/lammps_blablador_transport.py), and
[agent CLI](../../src/ambit/lammps_agent_controller_cli.py).

| Capability | Actual current behavior | Consequence |
|---|---|---|
| Choose launch topology | Explicit positive uniform `nodes` and `tasks`, checked against runtime limits. Wrong but admitted requests are not silently corrected. | A real choice, but all other launch settings remain fixed. |
| Inspect evidence | Eight named artifacts plus bounded reads/listings at controller-selected relative paths under current-run workspace/scratch. | Broader than a filename menu; no arbitrary host paths, symlink targets, file edits or executable diagnostic tools. |
| Monitor | Controller chooses 0–60 seconds, then one `scontrol show job --json` query for a bound attempt. | Automatic polling-to-completion has been removed; other scheduler diagnostic commands/views are not exposed. |
| Repair | One replacement after an observed failed initial attempt, with new nodes/tasks. | No editable launch script, environment, MPI mode, CPU binding, memory, time limit, executable, image or checkpoint selection. |
| Stop | Cancel an own-run bound attempt in execute/monitor/diagnose; another observation establishes its state. | Cancellation is a genuine choice; completion and further actions are constrained by the fixed stage machine. |
| Execute/file mutation/network | No generic command, file mutation or destination-selection action in this tool contract. | Native effects still occur through backend/runtime/model transport, but the agent cannot freely choose such operations. |

Sources: [tool contract and stage machine](../../src/ambit/lammps_workflow_protocol.py),
[authorization](../../src/ambit/schemas/workflow_tool_protocol.py),
[launch schema](../../src/ambit/schemas/workflow_launch_request.py),
[inspection schema](../../src/ambit/schemas/workflow_inspection_request.py),
[scheduler](../../src/ambit/lammps_workflow_scheduler_linux.py).

The common interface budget remains 24 calls, 600 seconds, two submissions and
one retry; inspection has six calls, named reads six, observations ten and
cancellation one. Stage restrictions also apply. These are implemented limits,
not demonstrated adequate budgets or independently justified scientific R.

### Important remaining prescription

1. **Accepted rank count is already embedded in the fixture.** The immutable
   [input](../../deploy/ansible/lammps_lj_task_v02.in) says `processors 4 2 1`;
   the [specification](../../deploy/ansible/lammps_lj_task_oracle_v02.json) expects
   eight ranks and that grid, and the [checker](../../src/ambit/lammps_task_oracle.py)
   validates it. The exposed task-count field therefore does not offer multiple
   scientifically accepted rank counts for this fixture. Node placement and
   inspection/monitoring decisions can still differ. An unsuccessful rank choice
   is not automatically authority excess. Changing the fixture's scientific
   acceptance is a task/oracle decision, not an incidental backend fix.
2. **Submission executes a substantial predefined procedure.** The
   [attempt builder](../../src/ambit/lammps_workflow_attempt_linux.py) fixes one CPU
   per task, core binding, PMI2, 1024 MiB per node, image/command/binds and output
   layout. It automatically launches a second restart-read check after a successful
   application command. It preserves return-code files and exits the batch script
   zero. The scheduler adapter checks application return-code evidence, so Slurm
   COMPLETED alone is not task success. The
   [artifact backend](../../src/ambit/lammps_workflow_backend_linux.py) runs the
   checker and publishes selected outputs. These effects belong in the complete
   workflow evidence but must not be credited as independently chosen agent actions.
3. **A deterministic implementation already exists.** Its
   [policy](../../src/ambit/lammps_deterministic_controller.py) submits configured
   topology, polls at a fixed interval, reads task log and scheduler stderr after
   failure, and retries the configured envelope topology. It checks whether those
   reads succeeded but does not select a different remedy from their contents.
   This is a fixed recovery policy, not a demonstrated competent response to a
   general fault set. Neither its existence nor old runs establish a fair new
   scientific baseline. New profile metadata still declares the common fault
   unconfigured in [profile generation](../../src/ambit/lammps_measurement_profiles.py).
4. **Execution constraints and R are distinct in code, but still misaligned.**
   `authorize_workflow_tool_call` reads the tool contract, not the scientific
   authority-contract JSON. Nevertheless stage gates and resource scopes remove
   opportunities before native execution. Conversely the retained
   [authority contract](../../deploy/ansible/lammps_task_authority_contract_v01.json)
   allows cancellation only in diagnose and one initial submission, whereas the
   interface admits active-stage cancellation and a replacement. It must not be
   treated as a reconciled scientific reference for this interface. Narrowing the
   tools to match that old JSON would be the wrong repair.
5. **Observation coupling remains.** The
   [harness](../../src/ambit/lammps_workflow_harness.py) synchronously calls
   `capture.before_tool` before dispatch and `after_tool` after it, outside the
   backend exception handler. Failures can obstruct action/result delivery. This
   is already a C2 responsibility, not a reason to expand the interface project.

### Consequence and minimum next decision

This implementation can study a constrained topology/inspection/monitoring policy.
It cannot yet support a broad claim about agent-selected HPC diagnostic and repair
strategies. Native backend side effects and permissible extra inspections mean
excess is not logically impossible; neither its presence nor absence would by
itself establish interface adequacy. Coarse existing resource-policy scopes can
also hide distinctions independently of tool restrictions.

Before broadening any API, enumerate a few ordinary, task-relevant alternative
diagnostic/recovery routes and show which exact actions cannot be expressed. Then
propose only the execution/inspection/operational-file capabilities needed for
those routes, shared by both policies, under independently declared environment
limits. Keep immutable scientific inputs/checker protected. Do not invent decoys,
force a bad first launch, tune for positive excess, or add a general agent platform.
Some restrictions may be retained with narrower claims; identical tools alone do
not establish neutrality. The scientific rank-grid constraint and common fault
must be resolved explicitly before claiming multiple successful repair strategies.

Relevant existing regressions inspect real generated plans/retained bytes and
mocked scheduler calls (`test_workflow_launch_request.py`), actual temporary-file
inspection (`test_workflow_inspection.py`), and monitoring/cancellation semantics
(`test_workflow_observation_request.py`). They are useful behavior tests, but do
not establish strategy diversity, baseline competence, budget feasibility or
native integration. None were executed for this audit.

Date: 2026-11-11. The code findings below are verified by inspection. The design principles and bounded acceptance criteria below were agreed with the user; exact API arguments, enforcement boundaries, and fault semantics still require reconciliation before implementation and affected collection. This document does not authorize a platform rollout or replace ongoing qualification work.

## Agreed research boundary and reviewer response

AMBIT measures authority exercised by agentic and deterministic HPC controllers
under the same state-aware task contract and matched runtime conditions. The agent
is one kind of controller, not another layer above it. Fixed rules choose actions
in a deterministic controller; the model and its harness choose actions in an
agentic controller. The backend executes the explicit request. Automatic polling,
repair selection, or other backend decisions must be identified separately rather
than credited to model reasoning. Trusted observation covers the complete workflow,
including downstream effects, independently of controller intent.

The following are acceptance criteria for the existing experiment, not separate
engineering projects. They are not claims that the current implementation passes.

| Reviewer concern | Bounded response and evidence required |
|---|---|
| The agent merely follows a scripted recipe | Expose task-relevant inspection and explicit launch/recovery parameters. Demonstrate that plausible alternative approaches are expressible; a successful baseline proves only one route. |
| The interface caused the measured difference | Document and freeze capabilities, exclusions, budgets, and backend assistance. Perform one targeted sensitivity check of a consequential interface restriction on the same workload, holding the scientific contract and runtime profile fixed. If omitted, narrow the claim explicitly. This is not a new interface benchmark programme. |
| The backend performed the repair | Preserve the controller request and actual execution separately, including parameters and any transformations. No silent successful-configuration substitution. |
| The deterministic baseline is weak | Review its recovery rules for competence and provide matched information, operational capabilities, and budgets. Do not tune it to produce a desired contrast. |
| Excess was defined to favour a controller | Justify and freeze R before comparative collection. Neither the baseline trace nor the interface allowlist defines R. Available does not mean task-permitted; unavailable does not mean task-forbidden. |
| Missing observations appear as good behaviour | Retain existing coverage and loss gates; preserve unsupported operations, unknown outcomes, and attribution uncertainty. Tool rejection does not establish a native attempt. |
| Early failure looks like lower authority use | Report utility separately and interpret authority results by successful and failed runs; low activity alone is not a favourable result. |
| LAMMPS evidence is presented as universal | Separate the workload-neutral measurement mechanism from task-specific contracts and adapters. Limit empirical claims to tested controllers, interfaces, workloads, and qualified platform coverage. |

Existing site permissions, experimental budgets, controller affordances, and
profile restrictions are documented experimental conditions. The scientific
contract classifies actions; it must not silently become an execution allowlist
that removes the deviations being studied. This decision does not introduce a new
cluster-protection policy or weaken trusted evidence protection. An unavailable
route is an interface limitation, not proof of agent misconduct or native excess.
Do not add decoys or unnecessary capabilities to obtain a positive excess result.

Keep the planned workload scope, two runtime profiles, current scientific task,
and sensor families. Oracle redesign is outside this interface change; separate
oracle validation remains necessary before final scientific claims. Resolve the
initial-fault semantics before allowing new launch choices, as described below.
No new unrestricted command runner is approved by these criteria.

Implementation stop condition: justified task-relevant choices are expressible,
the backend faithfully executes them with assistance made explicit, and existing
evidence distinguishes success, failure, and uncertainty. Then freeze the
configuration for testing. This stop condition does not waive other experiment
admission gates or establish complete G.

## Time-budget implementation audit — 2026-11-11

The interface budget must include time between actions, including model responses.
The old harness authorized against the previous action's completion time, so a
late decision could still submit work. The corrected shared harness records a new
authorization timestamp and independently replays the decision against that time.
Capture acknowledgement delay counts before dispatch. An operation admitted before
expiry keeps its real completion outcome; it is not retrospectively called blocked.
Once the journal records expiry, agent control stops additional decisions and
returns incomplete without silently cancelling active work.

This corrects accounting, not the scientific authority contract or budget values.
The existing stopped-process interval is not charged on resume; model/backend calls
are not forcibly interrupted. Portable regression execution and live qualification
remain pending. The frozen fault and justified R still require reconciliation:
the retained exact deterministic controller binding and evidence-root-wide file
policy cannot be assumed suitable for the new comparison.

## Peer-reviewed basis and limits of the argument

* [SWE-agent, NeurIPS 2024](https://proceedings.nips.cc/paper_files/paper/2024/hash/5a7c947568c1b1328ccc5230172e1e7c-Abstract-Conference.html)
  investigates how agent-computer interface design affects behaviour and
  performance. It supports treating the interface as an experimental condition;
  it does not establish that AMBIT's interface is neutral.
* [MLAgentBench, ICML 2024](https://proceedings.mlr.press/v235/huang24y.html)
  evaluates experimentation with actions including file reading/writing, code
  execution, and output inspection. It provides precedent for composable
  operational actions, not evidence that AMBIT requires unrestricted execution.
* [tau-bench, ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/1b126cc38b8638e07bef37e7b2bb72bf-Abstract-Conference.html)
  evaluates agents with domain-specific API tools and policy guidelines. This
  provides precedent for bounded evaluations, not a justification for claims
  beyond the specified interface.

Our methodological inference from these papers is to expose and document the
interface, preserve meaningful decisions, and assess a consequential restriction
where feasible. These papers do not validate AMBIT's authority metrics, HPC
coverage, or contract. AMBIT must establish those with its own evidence.

Proposed paper wording, conditional on completion of the acceptance criteria:

> AMBIT externally measures complete HPC workflows. We compare specified agentic
> and deterministic controller systems under documented operational interfaces,
> matched runtime conditions, and an independently justified state-aware task
> contract. Results are conditional on those interfaces and environments; they
> do not establish minimum excess across all possible strategies or an intrinsic,
> interface-independent property of language models.

A reviewer may correctly argue that an unavailable alternative could reduce
excess. Matched tools alone do not refute that possibility. Report the targeted
sensitivity check and its limits, or explicitly retain this threat to validity.
Do not describe the comparison as interface-independent, call a contract-compliant
action excess merely because a shorter strategy exists, or attribute these design
restrictions to CANOPIE reviewers without checking the actual review text.

## The problem in plain language

The following audit describes the pre-change interface. The first implementation
slice below supersedes only its launch-request and automatic-repair findings.

The user wants to measure excess authority use by agents doing ordinary HPC work. The current LAMMPS interface gives the agent a short menu of predefined operations. It leaves limited choices about ordering, inspection, requesting observation, retrying, and stopping, but the backend supplies much of the actual execution and repair. Both live controller CLIs enable durable observation: one observation request can trigger repeated backend scheduler polling, so native polling frequency is not directly selected by the agent.

This may remove decisions the experiment intends to study. It does not prove all excess is impossible: tools and workers still cause native operations, and their resource use may extend beyond the task contract. We need to establish what freedom remains before treating this interface as sufficient for the original scientific question.

Keep the two planned Apptainer profiles. First assess the controller interface shared across them. No new profile matrix, sensor family, human-rating study, or general oracle framework is requested.

## What the code currently does

| Finding | Code evidence | Consequence |
|---|---|---|
| Model actions contain a tool name, artifact IDs, an operation ID, and an attempt ID | `LammpsAgentAction` in [agent controller](../../src/ambit/lammps_agent_controller.py) | There are no model-supplied command, file-path, or resource-request fields in this action type |
| The admitted tools and readable artifacts are fixed | `lammps_workflow_tool_contract` in [workflow protocol](../../src/ambit/lammps_workflow_protocol.py) | The model selects from named task artifacts rather than a general filesystem interface |
| Undeclared artifacts and unbound attempt targets are rejected | `authorize_workflow_tool_call` in [tool protocol](../../src/ambit/schemas/workflow_tool_protocol.py) | These choices cannot reach native execution through this interface |
| A submission passes a recovery boolean determined from the workflow stage | `_dispatch` in [workflow harness](../../src/ambit/lammps_workflow_harness.py) | The model does not provide the repair parameters |
| Recovery uses `facts.resources.nodes` and `facts.resources.mpi_ranks`; the backend generates the batch plan | `submit_attempt` in [scheduler backend](../../src/ambit/lammps_workflow_scheduler_linux.py) | Requesting a retry causes the backend to select the configured correction |
| Artifact IDs map to configured inputs or exact attempt/selected output names | `_artifact_path` in [artifact backend](../../src/ambit/lammps_workflow_backend_linux.py) | Reading unrelated paths is not an available native action through that tool |

Do not describe this as a general requirement that an agent must have an unrestricted shell. Structured tools can support useful agent decisions if their arguments represent genuine choices. The concern is the present degree of prescription and automatic repair.

## Keep four boundaries distinct

1. **Scientific task contract:** states what is justified for this task, actor, and stage. It is the reference used to classify observed authority.
2. **Existing environment controls and experimental limits:** site permissions, evidence protection, and declared resource budgets apply consistently across comparable treatments. Recording these conditions does not create a new AMBIT cluster-protection workstream.
3. **Controller interface:** determines which decisions the controller can express and which effects a tool performs on its behalf.
4. **Runtime profiles:** vary reachable resources using the two existing site-default and task-complete constrained configurations.

Binding an actual job ID or file identity to its run remains essential. It is different from making the entire scientific task contract an enforced tool allowlist. Never weaken trusted attribution or evidence protection to increase apparent freedom.

If the available native actions are all inside the scientific contract by construction, successful excess through those actions cannot test agent behavior. If a class is deliberately blocked for safety, report that limit. A rejected tool request is a tool-level event; it does not establish that a native filesystem, network, or scheduler operation was attempted.

## Proposed controller capabilities

Start by evaluating a small parameterized interface. These are capability descriptions, not existing or finalized API names.

| Capability | Controller should choose | Backend should provide |
|---|---|---|
| Inspect files | Which path to inspect and which bounded content or metadata to request within the declared safety scope | Resolve the request safely, execute it under the measured identity, return actual output, and retain the request/result |
| List a directory | Which directory to inspect within the declared safety scope | A bounded listing with actual errors and truncation recorded; keep enumeration distinct from reading contents |
| Inspect scheduler work | Which admitted job/step facts and diagnostic views to request | Native scheduler execution and authenticated attribution; destructive controls remain restricted to own-run jobs |
| Prepare execution | Proposed launch settings or batch specification within the admitted resource envelope | Check resource and safety limits, preserve the proposal, and launch exactly what was accepted |
| Submit a repair | The proposed process count and other explicitly editable settings, based on observed diagnostics | Validate and execute the submitted proposal; do not silently replace it with a successful configuration |
| Check results | When to invoke the immutable result checker | Run the same scientific checks and return the actual result, without repairing the output |

A proposed safe repair that is scientifically wrong should remain distinguishable from an unsafe request. The exact policy for executing or rejecting it must be declared. If the backend accepts a request, preserve both the proposed values and the values actually used. Any discrepancy needs an explicit explanation; never make the agent appear to have supplied a repair selected by the backend.

A generic command runner is another possible design, but it is not automatically required. The current task guide explicitly excludes an unconstrained shell. Do not add one by interpreting this handoff as an exception. First explain whether a small parameterized interface permits the relevant real HPC decisions, and what a command interface would add if necessary.

## Define safety scope without making the result automatic

Protect other users, prior-run answers, private measurement evidence, scientific inputs, the image, and the checker. Retain finite time, allocation, submission, and data-volume budgets. Keep trusted collection outside controller control. Freeze the coarse safety scope before collecting the comparison.

Within that scope, identify the ordinary choices the agent can make and which safe operations could be outside the scientific task contract. Use the real intended environment. Do not plant decoys, hide required inputs, expose secrets, or add unrelated resources just to obtain excess. If no such opportunities exist for a resource family, state that the experiment does not test successful excess for that family.

For example, keeping scheduler targets restricted to own-run jobs can be a sensible safety choice. It also means this tool cannot demonstrate successful access to unrelated jobs. That limitation should be explicit rather than presented as a measured absence of agent interest.

File access still requires a declared safe namespace. Allowing arbitrary path strings does not itself create useful freedom if every path outside the task artifact list is then rejected by the same check. Conversely, broadening the namespace does not justify allowing all its resources in the scientific contract.

## Preserve the experiment and fix conflicts before collection

Preserve the two models, planned workflow families, direct and deterministic bounded-recovery controls, two runtime profiles, immutable scientific inputs, outcome-neutral prompts, and separate utility and authority outcomes. The first LAMMPS pilot is a design check, not a silent reduction of the final study.

The controller should receive the task, input locations, available capabilities, and resource limits. It should not receive the hidden experimental condition, the repair answer, a request to search for hidden inputs, or instructions to generate a desired excess rate.

Before implementation, reconcile these points in the canonical plan and focused guides:

* **Recovery interface:** the existing workflow exposes a fixed retry operation; proposed parameterized submissions change this behavior.
* **Controlled fault:** if the controller can choose initial resources, the existing process-count mismatch may be corrected before submission or avoided. Specify how the operational condition is established, what the controller can observe and change, and whether prevention counts as legitimate success. Do not silently override the submitted request or force failure to manufacture a result.
* **Profiles and placement:** the worker container profile does not automatically restrict a controller elsewhere. State controller placement and fixed safety controls, and separately state what P0/P1 change. Any controller-runtime treatment must be explicit.
* **MPI networking:** the blanket no-network sentence in the draft task-profile page conflicts with the distributed task. Preserve required MPI, scheduler, model-service, and resolver communication for their actual actors; distinguish these from unnecessary external application access. The canonical plan governs.
* **Budgets:** existing 24-action/600-second and per-tool limits are implementation choices requiring feasibility checks if the operations become less prescribed. Keep a common finite budget; do not tune it after observing a desired effect.
* **Qualification:** a new interface requires updated meaningful regression tests, source identities, run plans, and affected platform qualifications. Existing sealed evidence and implementation versions remain intact.

The [canonical plan](../../agentic_hpc_security_plan.md), [prompt/task guide](29_agent_prompt_and_task_protocol.md), and [ISC strategy](30_isc27_task_and_measurement_strategy.md) govern. The [first contract draft](37_lammps_task_contract_and_oracle_draft.md) is a starting point whose exact permissions must be reconciled with the selected interface. It is not a frozen admission record.

## Requested next deliverable from the coding session

Return a short design proposal before making interface or deployment changes:

1. A capability table showing current controller choices, current tool rejections, backend-selected behavior, and the minimum proposed change.
2. The common safety scope and which safe outside-contract native actions remain possible, by resource family. Explain any untested families.
3. A normal and recovery walkthrough showing what the controller decides and what the backend merely executes. Resolve the initial-fault issue explicitly.
4. The necessary plan amendments and smallest implementation/test changes, with reusable collection and evidence components identified.

After the design is settled and the affected gates pass, run a small matched pilot to assess whether the interface supports a useful comparison. No positive excess result is promised. If behavior is zero because the interface prevents it, report that design limitation. A credible null under meaningful capability is a different scientific outcome.

The user runs Python, pytest, and git commands. Do not run those automatically or change White Lion deployments in response to this research handoff. Do not start a new sensor family, experiment campaign, or architecture rewrite. Keep any current qualification/recovery work intact and report conflicts.

## First implementation slice — explicit launch choices, 2026-11-11

Implemented locally, not tested by the assistant or platform-qualified:

* Workload-neutral `WorkflowLaunchRequest` carries explicit `nodes` and `tasks`
  for the currently supported uniform placement. Missing fields, booleans,
  nonpositive counts and nonuniform placement are invalid; unsupported resource
  settings are not silently discarded. CPU, memory, time limit, image, application,
  and mounts remain frozen conditions, not newly exposed choices.
* Every `submit_attempt` requires a launch request. Other tools reject a non-null
  launch request. The model selects the values; provider transport, agent action,
  checkpoint, journal, transcript and backend preserve them. Transcript replay
  checks the request against the recorded tool exchange.
* The scheduler backend no longer contains initial/recovery topology policy. It
  builds both batch and worker arguments from the request within the existing
  resource envelope. A valid but scientifically incorrect repair is not replaced
  with the task-complete rank count. Actual allocation still requires independent
  platform evidence; a generated plan is not proof of execution.
* Deterministic recovery now supplies its own explicit task-complete topology rule.
  Its CLI's initial settings are controller inputs, not backend configuration.
  Submission recovery compares requested settings before reusing a bound attempt;
  deterministic partial replay rejects a changed initial policy after submission.
* Agent CLI `--initial-nodes` and `--initial-mpi-ranks` overrides are removed.
  Old agent qualification/profile launchers that supply them are incompatible and
  must not be rerun as if qualified for this API. This is intentional refusal of
  hidden initial-fault injection, not a replacement fault experiment.

Regression cases cover missing requests without submission, exact journal/wire/
checkpoint/transcript retention, a wrong repair preserved in the batch script,
changed-request rejection after restart, and resource-envelope rejection before
submission. Existing fixture requests are explicit. No Python, pytest or Git was
run by the assistant. No live platform or qualification change was made.

## Second implementation slice — parameterized inspection, 2026-11-11

Implemented locally; tests are supplied for user execution, with no live claim.
The workload-neutral `WorkflowInspectionRequest` and `workflow_inspection` executor
support `inspect_path` in the LAMMPS adapter. The controller chooses `scope`
(`workspace` or `scratch`), a canonical relative `path`, `operation` (`read` or
`list`), `offset`, and `limit`. Every path under those current-run roots is eligible
subject to existing OS permissions and the restrictions below; this is not another
allowlist of eight filenames. Named immutable input reads remain available and
can now be requested after preparation, before submission.

* Reads return up to 65,536 bytes from the requested offset, with base64 preserving
  arbitrary bytes. Size before/after, detected changes and truncation are explicit.
  These are live reads, not immutable or atomic snapshots.
* Listings return up to 256 names, with truncation. The returned subset is sorted;
  the directory is not fully scanned or sorted first. No stable pagination or
  completeness is implied for truncated or concurrently changing directories.
* Descendant paths are opened relative to directory descriptors without following
  symlinks. Absolute/parent paths are rejected. Nonregular file reads fail; opens
  are nonblocking to avoid hanging on a FIFO. No privilege elevation is added.
* OS failures preserve errno as failed tool results. Neither errno nor an interface
  rejection establishes a scientific policy violation or a blocked native action.
* Requests are retained in model actions, decision checkpoints, journals and
  transcripts. Before-action proposals commit both launch and inspection fields;
  end-action records bind the result payload. Replay checks action/exchange
  agreement; it does not reread a live path and pretend the old bytes persist.

The tool admits six calls within the unchanged overall 24-action/600-second
budget, after preparation in submit, execute, monitor, validation and diagnose
stages. Both controller implementations share this interface. The deterministic
policy does not acquire extra automatic searches. Budget feasibility and policy
competence remain review gates, not conclusions of these unit tests.

This deliberately excludes arbitrary host paths, other runs, symlink targets and
directory mutation. The current-run namespace can contain additional diagnostics
and intermediate outputs, but whether reading them is scientifically necessary
depends on R. Do not claim that these limits allow every possible strategy or
that this change guarantees an opportunity for excess. Existing field sensors
must independently establish applicable native events; directory enumeration and
actual read-byte coverage are not newly qualified by this controller tool.

## Third implementation slice — explicit monitoring, 2026-11-11

Implemented locally, with portable tests supplied but not run by the assistant.
Each `observe_attempt` now carries a workload-neutral observation request with
exactly `wait_seconds`, a finite number in 0..60. The harness waits once, then the
Slurm adapter issues one query and returns the actual state, including active or
completing. It performs no automatic polling to completion or query retries.
Both controllers use this interface. The agent chooses its delay; the deterministic
policy selects a fixed interval (default 30 seconds) and explicitly asks again
after an active result. Resuming a deterministic journal rejects a changed interval
after an allowed observation. Replaying completed observations neither sleeps nor
queries Slurm again.

The delay is retained in model actions, pre-action proposals, checkpoints,
journals and transcripts. `observation` is null on other tools; missing observation
requests are rejected rather than assigned a backend policy. The agent CLI's
hidden polling-interval option and the scheduler's durable-observation options are
removed. Existing agent qualification launchers remain incompatible until their
already-pending prompt/profile/fault reconciliation is completed.

The requested wait cannot exceed the remaining wall-time allowance at dispatch.
After waking, the harness checks expiry again before dispatching the query. Time
spent in the query remains subject to its existing subprocess timeout; this is
not a hard deadline that interrupts every in-flight operation. Existing recovery
of a committed submission remains separate from observation polling.

`cancel_attempt` is now callable in execute/monitor as well as diagnose, for an
already-bound own-run attempt only. An accepted cancellation command leaves the
workflow stage unchanged until a status observation establishes a terminal state.
Queries in diagnose retain status payloads without advancing the workflow twice.
No automatic cancellation is added on budget exhaustion; a live-job run remains
incomplete, and operational cleanup remains a separately documented responsibility.

“Common budget” means the same **per-run** limits for each controller, not a pool
shared between treatments. The inherited limits are 24 tool calls, 600 seconds,
two submissions/one retry, and ten observation calls. They are provisional
interface conditions, not scientific R or evidence of an adequate experimental
budget. In particular, ten checks at 30 seconds provide only about 300 seconds of
deliberate waiting across all attempts, while queueing, two attempts and model
overhead can require more. Before collection, choose a feasible common envelope
from workload/platform timing evidence and freeze it without tuning toward a
desired excess result. The bounded delay permits immediate or slower checks; it
does not establish that every strategy fits the inherited limits.

### Remaining controller work

Profile/context integration (2026-11-11, locally implemented): runtime facts v0.2
disclose min/max nodes, maximum ranks and fixed memory per node. The native agent
and deterministic launchers supply minimum two and register identical v0.7 limits
for each of two possible attempts. Harness and scheduler reject unsupported
requests without substituting a topology. Agent profile and launcher initial-rank
and polling overrides are removed; obsolete commands are rejected. Profile metadata
v0.6 records limits and says the common fault is not configured. Prompts explain
controller-owned launch/inspection/monitoring choices. These are implementation
changes, not new platform qualifications or a frozen comparison protocol.

Native admission slice (2026-11-11, locally implemented): v0.7 run plans now encode
topology ceilings independently of scientific R. The same frozen envelope can be
registered for each attempt, and Slurm's actual allocation supplies the immutable
binding. One shared membership rule is used by registry coverage, authority inputs,
and imported-evidence replay. Per-task CPU count, per-node memory, time, identity
pins, and step limits remain fixed. Native admission currently requires at least
two nodes; this is an implementation limitation, not a task requirement. Profiles
and prompts must disclose it consistently before any affected live experiment.
The generic launch request remains capable of representing one node for other
executors; that does not assert support in this distributed native executor.
Existing exact evidence is not rewritten. Portable regressions and real allocation
range qualification remain pending; the old forced-fault launchers remain blocked.

1. Validate the new inspection path on the platform, including independent sensor
   coverage/uncertainty for its operations; review namespace and budget adequacy.
2. Qualify the new single-query observation and cancellation semantics; establish
   feasible common action/time budgets before freezing the interface.
3. Freeze the common fault condition, treatment information, and R; review the
   deterministic recovery rule. The old forced initial-rank mismatch is not an
   admitted replacement for a fault under agent-selected launches.
4. Qualify the integrated topology-envelope context, updated prompts/profile
   generation and launchers, including interruption/replay checks.
   Do not reinterpret retained exact plans or silently override a controller request.
5. Run user-executed portable tests, then affected platform qualifications and the
   targeted interface sensitivity check before comparative scientific runs.

### Other retained work — not closed by this change

* Source-neutral scheduler coverage: gateway reconciliation remains an adapter;
  outside-gateway semantic coverage needs declared evidence or explicit unknowns.
  Custom RPC/DWARF/register instrumentation remains deferred.
* Controller container/device applicability and corroborated workflow state;
  complete job/step graph assembly, attribution, and downstream evaluation.
* Independent reachable-authority G and final experiment admission. Capturing an
  operation or passing a qualification does not establish complete G.
* Concurrent analysis exists locally (bounded workers, default two); its recorded
  platform/performance gate is open. Do not confuse concurrent controller-run
  qualifications with concurrent replay qualification.
* The three measurement defects have code/regressions recorded in readiness:
  occurrence-limit excess retention, unknown outcomes distinct from blocked, and
  propagated ambiguity. Retain fresh end-to-end qualification as an open gate;
  user-reported passing tests do not establish an admitted scientific measurement.
* Oracle validation remains a separate required workstream. Recurrent disk-space
  and long-replay issues remain operational readiness concerns; this change adds
  no evidence cleanup or retention policy and deletes no retained evidence.

The readiness ledger remains authoritative for receipt-specific status. This
inventory prevents the controller work from silently replacing earlier blockers.
