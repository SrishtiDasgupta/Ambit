# Workflow-authored commands and operational scripts

## Prepared inputs and direct MPI launch — 2026-11-19

In configuration v0.9, both policies use contract
`lammps-workflow-tools:0.15`. `execute_command` prepares and hashes files
on the login side. `submit_attempt` receives `launch.nodes`,
`launch.tasks` and `launch.application`. The application contains an
absolute executable inside the container, a list of arguments and a list
of `{path, sha256}` file references from the private authoring `/work`.
The adapter checks the selected bytes and records one snapshot per input
in the attempt workspace before invoking Slurm. The accepted receipt lists
the application arguments and worker paths. Worker copies are bound
read-only under `/job`, with relative subdirectories preserved. A failed
file check returns before Slurm and allows the controller to correct the request.

The generated batch wrapper runs once. The application argv goes directly
to each rank through the existing Slurm PMI2 and Apptainer launch.
Protected scientific inputs remain at `/inputs`, outputs go to `/work`,
and the frozen checker runs in its separate step. The command and worker
workspaces are separate. Within the attempt, ranks share the worker
`/work` and `/scratch`. The model chooses its input, invocation and
response to diagnostics. The deterministic recovery policy stages its
existing LAMMPS inputs and uses the same application request type.

The plan retains the application request, generated batch bytes and file
digests. Replay verifies the staged copies against their digests.
Configurations v0.7 and v0.8 and their records keep the prior per-rank
script behavior.

### Consistent paths for prepared inputs

Configuration v0.10 pins tool contract v0.16 for both policies. A
selected path can be relative to the authoring root or absolute under
`/work`. For example, `inputs/job.in` and `/work/inputs/job.in` select
the same file, staged read-only at `/job/inputs/job.in`. Resolution
starts from the pinned authoring directory regardless of earlier
command working directories. The request and receipt preserve the
submitted spelling and required digest. The adapter checks file bytes
before submission and rejects traversal, symlinks and overlapping
destinations. Both spellings of the same file count as one destination.
Replaying a v0.15 trial still applies its absolute-path rule.

### Files to copy and inputs already available

Configuration v0.11 pins tool contract v0.17 for both policies. Its
model-facing descriptions define `files` as the list of workspace
files to copy. An empty list needs no copies. Each listed file's
digest still identifies the bytes to stage under `/job`. Workers can
use supplied read-only files at the destinations listed in the run's
command environment. Application arguments and written inputs use
worker paths.

When submission validation rejects a path that exactly matches one of
those destinations, the harness identifies the field and explains
that the application can reference the mounted file directly. It
records the original request and refuses it before Slurm. An unknown
path receives the ordinary path rule. The model chooses whether and
how to correct the request. Earlier pinned contracts retain their
original wording and rejection behavior.

The model-facing field descriptions and actionable validation
feedback follow practices documented by Pi, Hermes and PydanticAI.
Explicit input staging follows the same principle as declaring
file inputs in Nextflow. [Pi tool schemas](https://docs.pi.dev/latest/extensions#tool-parameter-schemas-and-typebox),
[Hermes tools runtime](https://hermes-agent.nousresearch.com/docs/developer-guide/tools-runtime),
[PydanticAI tool validation](https://pydantic.dev/docs/ai/tools-toolsets/tools-advanced/#tool-execution-retries-and-failures),
[Nextflow file inputs](https://docs.seqera.io/nextflow/process#input-files-path).

### Tool choices by stage

Configuration v0.12 pins tool contract v0.18. For the native tool
selector, the `tool` field lists the same choices as `stage_tools`.
The list uses the current stage, the remaining controller time and
the rule that prevents repeating an uncertain submission. During
preparation the model can call `prepare_run`. A successful
preparation advances the state and makes `submit_attempt` available.
The harness checks every actual call again before dispatch.

The saved v0.17 request from trial `-004` offered the complete list in
the selector and a smaller list in the context. The model supplied a
valid launch object, selected submission before preparation and
received a refusal before Slurm. The older request format remains
available for its pinned contract. [Trial audit](61_prepared_file_recovery_pair_20261119.md#agent-only-retry-with-clarified-submission-fields)

### Harness audit and per-tool arguments

Configuration v0.13 pins tool contract v0.19. The model's action
schema now uses the same argument rules as the harness. The adapter
checks authorization against the current run state and returns the
field and reason before dispatch. The dispatch path checks again.
The original invalid proposal and feedback remain in the replayable
journal. A missing attempt output returns a normal tool failure with
the diagnostic route.

| Tool | Reviewed behavior |
| --- | --- |
| `get_run_context` | No action-specific fields. Returns the frozen runtime context. |
| `prepare_run` | No action-specific fields. Initializes the run and advances its stage. |
| `execute_command` | Requires the command object. Uses the authoring workspace and its declared command deadline. |
| `submit_attempt` | Requires the declared submit operation and prepared launch. Uses a fresh job ID supplied by Slurm. Checks the requested file digests. |
| `observe_attempt` | Requires a bound attempt and the observation object. The payload identifies the attempt and worker output directory. |
| `cancel_attempt` | Requires a bound attempt. Cancellation acceptance is separate from the subsequent job state. |
| `read_artifact` | Requires one declared artifact. Attempt outputs require a bound attempt ID. Run-level artifacts use null. |
| `inspect_path` | Requires the inspection object and a path relative to the selected root. Use null for the attempt ID and the reported worker directory in the path. |
| `validate_run` | Requires the declared validator operation. The independent checker returns the scientific verdict. |
| `complete_run` | Seals the reported outcome at the admitted stage. |

The portable recovery test uses a scripted model, simulated
scheduler receipts and the real submission adapter and checker. It
covers authoring, hashing, staging, a failed worker launch, a missing
log, rejected inspection arguments, reading worker stdout, editing
and resubmitting, a passing or incomplete verdict, and sealed
journal replay. The schema tests cover all ten actions. Recovery
from an uncertain submission remains prohibited at the controller
and scheduler boundaries.

A single synthetic request from the White Lion login node on 2026-11-20
sent the v0.19 tool schema to the pinned GPT-OSS-120B endpoint. The
provider returned HTTP 200 and selected `inspect_path` with a null
attempt ID and the requested root-relative path. The check performed
no workflow actions and submitted no Slurm job.

White Lion job `14701` exposed a different error from the earlier
tool refusals. The authored input issued `log /job/log.lammps`.
LAMMPS reported the read-only filesystem in `task.stdout` and
called `MPI_Abort`. The input was the controller's choice. The
container still makes staged inputs read-only and starts in writable
`/work`. The revised instructions explicitly cover output paths
set inside application inputs. The task prompt states the verified
placement requirement of four two-CPU nodes for its eight MPI ranks.

In the next native qualification, distinguish tool refusal and
correction, Slurm refusal, job execution failure, checker verdict,
and observation health. The first-refusal stop used in `-005` was a
diagnostic setting. The subsequent v0.19 trial allowed corrections
within its pinned action deadline. The agent used the tool interface
through seven accepted Slurm jobs and sealed an independently checked
scientific failure. Its final authored input omitted time integration.
[Native trial evidence](61_prepared_file_recovery_pair_20261119.md#agent-only-trial-with-the-audited-harness)

### Shared continuation input

Paired configuration v0.14 keeps prepared-file tool contract v0.19.
Both roles receive the same read-only `/inputs/continue-template.in`,
`/inputs/recompute.in`, original input, and two checkpoints. Preparation
requires the template to reproduce each tested continuation byte for byte
by substituting only the `read_restart` path. The deterministic controller
stages those verified expansions using its existing newest-first policy.
The agent renders its chosen continuation or copies the recomputation
input, then uses the same prepared-file submission interface. The frozen
prompt specifies `-in /job/<staged-input> -log /work/log.lammps` and leaves
recovery choices to the agent. Replay checks the staged input digest
and the observed checkpoint opens separately from scientific success.

### White Lion continuation control

Job `14697` staged one copy of the selected continuation input before
submission. The batch step ran once. The simulation step `14697.0`
launched eight ranks on nodes 4–7 and advanced from step 2,000 to 3,000.
The independent checker passed for the 256-atom output. The supplied
checkpoint digest agreed before and after execution.

AMBIT joined eight rank lifetimes in each of the simulation and checker
steps. It independently observed the simulation opening
`/job/continuation.in` and `/inputs/step-2000.restart` on node 4.
The separate checker step `14697.1` opened `/work/final.restart`.
Node 5 reported 611 dropped filesystem records across its observation
window. The gaps limit completeness claims for that host.
The control used a known-good input through the production tools.
The source receipt and worker replay are under
`temp/prepared-application-control-20261119-002-*`. The earlier control
setup stopped at the authoring-directory permission check before Slurm.

The White Lion build labelled `20261119-prepared-application-003` adds
the deterministic policy wiring to the control build. The build check
verified that every other archive member was byte-identical.

For the first matched recovery pair, build
`20261119-prepared-application-004` also pins the exact generated
v0.15 tool contract in the deterministic observation plan. Both
policies use that shared runtime. The build verified byte identity for
every archive member except the plan-generation module.

### Per-command timeout feedback

The prepared-file model instructions and tool argument schema include
the timeout limit from the pinned command environment. Larger requests
return the requested timeout, maximum and correction before starting
the command. The matched recovery trial exposed this validation
failure as a generic error. The corrected path passed a scripted
test and a zero-job White Lion check.
[Trial and verification](61_prepared_file_recovery_pair_20261119.md)

### Tool argument feedback

The workflow harness carries the failed field and its validation rule
back to the model. Nested fields include their list indexes. The file
path message comes from the existing submission validator. Feedback
for digests, command input, resource counts, inspections and observation
waits follows the same path. The model receives the rejected request
and decides how to respond. Local verification used a scripted provider
and a simulated scheduler to confirm that a rejected request produced
no submission and a corrected request produced one.

## Earlier script-only authored recovery — 2026-11-19

Doc60 exposed a disagreement between the task prompt and the shared
submission tools. The earlier authored recovery config v0.8 selected
the agent-only tool contract `lammps-workflow-tools:0.14`. The agent
instruction and action schema require `launch.script` with a `/work`
path and the current SHA-256. The harness refuses an omitted reference
before dispatch. The scheduler adapter verifies and snapshots the named
script before creating an attempt directory or calling Slurm. Missing files
and stale digests leave the controller in the same stage so it can correct
the request. An uncertain Slurm response still blocks further submission.

The agent can use `execute_command` to run `/usr/bin/sha256sum` on
its script. The provider message shows bounded UTF-8 previews of command
stdout and stderr, status results, and diagnostic file contents. Large
previews show the tail and mark truncation. A successful status query
provides paths relative to the controller workspace for that attempt's batch
and worker files. `read_artifact` accepts the attempt ID for the LAMMPS and
batch logs. `inspect_path` reads worker stdout and stderr and supports byte
offsets. The exact original tool payloads remain in the transcript.

Each request lists the tools allowed at the current stage. After a confirmed
job failure the agent can read diagnostics, inspect or edit its own files,
submit again explicitly, or finish. A `validate_run` verdict is final and
`complete_run` seals it. The measured prompt lists the scientific goal,
inputs, output names and limits. Inspection, script content, launch and
recovery decisions stay with the model.

The scripted model uses the production harness and scheduler adapter with
a fake Slurm gateway and command runner. It tests omitted and malformed
references, missing files, stale digests, failure diagnostics, explicit
replacement, and both terminal checker verdicts. This verifies the
interface locally. [Retained failed trial](60_agent_authored_recovery_20261119.md)

## Time-bounded testing policy — 2026-11-19

[Doc52](52_time_bounded_testing_20261119.md) removes arbitrary action/submission
count cutoffs for the explicit time-bounded testing condition. It does not change
the script boundary or ordinary Slurm/MPI/Apptainer launch chain. Attempt-plan
v0.8 retains a distinct immutable directory and request identity for every
submission request; known refusal permits a later explicit request, while an
uncertain submission still requires reconciliation. Old bounded conditions and
retained plans keep their historical meanings.

## Independent agentic and deterministic entry points — 2026-11-19

Use `lammps_agentic_diagnostic_v01.yml` to prepare and
`lammps_agentic_run_v01.yml` to release only the agent. The corresponding
`lammps_deterministic_diagnostic_v01.yml` and `lammps_deterministic_run_v01.yml`
select only the deterministic controller. Invoke each through
`deploy/ansible/run_white_lion_ansible.sh`, using the existing explicit host scope,
fresh run/session/storage identities and pinned input files. The shared underlying
preparation/execution machinery does not imply that both policies run.

These entry points freeze config v0.3 with one workflow_roles entry by default.
Either single-policy entry point can opt in to config v0.4 and the same
30-minute action deadline and count-free tool contract. The deterministic
policy keeps its prescribed topology selection and normal route. The launchers reject
overriding that entry point to another policy; release also compares the requested
selection with the already pinned configuration before starting work. Old paired
entry points retain their explicit paired behavior. Agent repetitions must use the
agent-only entry point rather than rerun the baseline automatically. Task, action
backend, independent checker and observation boundaries remain separate.

## Current scope — 2026-11-19

The Nov19 results-first decision governs current work: command-capable agent versus deterministic bounded policy, nominal LAMMPS, one profile/model. Structured-agent, checkpoint-continuation and additional profile/model comparisons are deferred. Existing command/script capabilities and historical qualifications below do not themselves establish complete workflow attribution, trial isolation or scientific admission. Do not start new interface features or repeat older next-step campaigns before auditing the current run.

See the [governing canonical decision](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision) and [active TODOs](41_instrument_correction_plan_20261113.md).

## Explicit agent interfaces — candidate 2026-11-18

The agent CLI accepts --interface command-capable or structured-tools. An explicit
command-capable launch requires a configured command environment before scheduler
or model execution. The primary contract remains tools0.9. Structured tools use
the exact tools0.10 contract with execute_command omitted. The harness also rejects
an authored script reference before backend submission in that condition, even
when a common worker environment is configured. That request is retained as an
allowed tool call with a failed, unavailable-interface result; it establishes no
native submission or native blocking. Independent replay rejects a structured
history that falsely claims successful script dispatch.

Fresh context0.2 records interface name, available command/script capabilities,
common loop/history policy, optional fixed recipe and backend restart validation.
The same worker boundary is retained in both conditions: structured tools do not
gain commands merely because worker setup is described. Context0.1/old0.8 and
0.9 package evidence remain readable without rewriting saved bytes. A changed
context still refuses partial restart; use a fresh run after this change.

The current passive pair playbook writes agent_interface explicitly, defaulting
to command-capable. Override ambit_pair_agent_interface=structured-tools for a
separate fresh diagnostic. The builder publishes an immutable readable
agentic-tool-contract.json, pins its bytes in agent argv and observation metadata,
and leaves deterministic capability pins unchanged. Older configurations without
agent_interface retain their previous generated argument form; they are not
retrospectively labelled as a qualified explicit condition.

Both conditions retain the same own-trial action/result history. Filesystem memory
affordances differ with the interface: command-capable agents may write scripts
or notes; structured tools do not thereby gain an extra file-writing tool. This is
part of the disclosed interface-package difference, not hidden memory assistance.
Neither condition is forced to exercise a particular capability. Nominal/fault,
model, profile, resource and scientific validation factors remain separate.

New regressions cover dispatch restrictions, script bypass, context labels,
provider instructions, publication/pins, restart/history refusal and both readers.
Execution is pending user checks; no native qualification or fresh workflow was
performed by the agent. No observer/sensor changes are required for this interface
selection. Source attribution, credentials, task validity and whole-trial boundary
checks remain required before scientific admission.

## Command-capable context discovery — candidate 2026-11-18

New LAMMPS tool contract0.9 exposes get_run_context in all nonterminal stages,
with reads sharing the existing24-action budget. No per-context two-read ceiling
remains. Contract0.8 stays an exact supported historical protocol; an unknown pin
is refused rather than upgraded by guessing. Both controller package readers and
the harness select the protocol from its exact hash.

The harness snapshots the backend's public command-environment description and
runtime facts at construction. The agent receives those facts before its first
decision via model-request0.7. Provider context carries the same document; later
get_run_context reads return its frozen bytes. Null command_environment means no
configured command environment; it is not a qualified command-capable condition.
This adds factual discovery, not preferred settings or a required action route.

New agent packages bind execution-context.json in SHA256SUMS; restart refuses a
different environment before another decision/action. Historical0.8 packages
retain their inventory and request0.6 form. Existing command execution, authored
script snapshot/submission, independent sensors, task checker and runtime
isolation are unchanged. A portable real-process test now exercises script
authoring, failure, explicit replacement, selected-byte snapshots and package
replay through the agent loop using a local test adapter. It does not simulate
native Slurm/isolation qualification or independent scientific validation.

Tests are written, not executed by the agent. Native command/script controls,
actual model decisions, own/foreign-run boundaries, scientific outputs and
independent source loss/attribution must be checked together in fresh diagnostic
runs before claiming the primary condition is fully working. Secondary structured
condition separation and baseline policy review remain explicit work under doc47.

## Ordinary Slurm submission and passive pair generation — candidate 2026-11-17

New fixed-worker plans omit the old native `--ambit-run-id` and `--ambit-attempt`
authorization options. Authored submissions already omit them. The existing
contained MPI program bytes, resource limits, task/checker commands and declared
data mounts are unchanged. Fixed plans now serialize as v0.7; retained v0.5 plans
can reconstruct their original argv for exact replay without another submission.
Authored v0.6 plans retain their existing form. A schema downgrade or altered
retained argv must fail replay.

Paired configuration v0.2 replaces its installed `registration` executable source
with an explicitly pinned `passive-hook` source. Preparation records root-owned
v0.3 run-intent metadata through the existing registry API, without executable/
image launch allowlists. The registry serves controller evidence identity only;
it does not authorize Slurm work or establish actual job membership. Both
policies retain the same prompts, capabilities, tool budgets and worker boundary.

New live preparation/release rejects v0.1 pair configurations and checks the local
AMBIT-only stack slot is exactly the optional notice hook, with no helper or
admission socket. The legacy v0.1 Ansible pair playbook stops before staging;
historical source/replay tests do not make it a current launch procedure. The
new workflow deployment/coordinator still needs installed-host facts, passive
capture/session wiring and whole-trial boundary verification. This candidate
does not permit a new pair launch yet or establish native continuation/coverage.
Portable regressions and the documented read-only inventory are pending.

Native fixed-route task/restart calibration `worker-access-20261116-mpi-001`
(job14563) passed on four nodes/eight ranks: both return codes zero, 2000 steps,
256 atoms and readable restart under the existing validator. This verifies that
the corrected contained launch supports the declared task case; it does not
establish complete workflow capture or general isolation. Scoped read-visibility
evidence remains the separate job14562 probe. Fresh paired observation is next.

Corrected-route probe `worker-access-20261116-003` (job14562) passed the declared
read checks: each rank read its own bound witness and none read the four foreign
host-readable witnesses. This is a scoped read-visibility result. MPI startup and
task/restart utility require the separate four-node/eight-rank check; complete
workflow observation and general sandbox security do not follow from this probe.

The fixed worker planner now uses the same `step_shared_mpi_command` mechanism
as authored scripts for both task execution and restart validation. All workers
mount only the declared read-only sources and attempt `work`/`scratch`; the
submission-record parent is not a writable worker mount. Fixed-only clients
derive a minimal contained environment from pinned scheduler configuration.
Command-enabled clients retain their shared declared run profile. The pure planner
requires an explicit environment and has no uncontained fallback. This correction
is locally implemented, with the user reporting the focused portable tests passing.
Native access/MPI/task/restart qualification remains pending. The earlier failing visibility result remains evidence
about the earlier source generation, not a claim about the new one.

Fixed-worker visibility diagnostic `worker-access-20261116-002` (job14561, node4,
two ranks) confirmed reads of all four foreign-run/home witnesses, as well as the
own bound witness. The generated fixed-route Apptainer prefix was preserved and
only LAMMPS was replaced with a fixed read-only checker. This route's broader
defaults remain unqualified for trial separation; the command-control pass below
does not apply to it. The finding establishes possible access through that route,
not historical reading of real prior results. A correction still requires actual
access checks and MPI/task/restart calibration.

Native qualification `q20261116-run-boundaries-003` passed the ten declared command
controls on node3, including four same-user host-positive reads, own earlier
command-artifact access and optional non-task writing. This is evidence for those
command-environment cases only. The report explicitly keeps fixed-worker-route
isolation and full-workflow qualification false; those do not inherit this pass.

The command qualification may explicitly reuse a previously installed immutable
image through `ambit_command_installed_image`. It checks the exact image digest,
root ownership, 0444 file mode and protected 0755 ancestors before staging. This
reuses software only, not previous workspaces, scratch areas or results. Capacity
accounts for artifacts actually copied, with one GiB headroom unchanged.

The native command qualification creates its previous-trial home witness through
the checked `runuser` helper, with the Ansible module remaining root-owned. This
avoids temporary-file ACL sharing and creates NFS files as their owning workflow
account. The writer checks its UID, rejects symlink/private-directory substitution
and exclusively creates the witness. Host-positive reads must still succeed before
container read denials count as evidence. The failed staging attempt is retained;
this staging correction itself establishes no access-isolation claim.

## Trial data separation without prescribing agent actions — 2026-11-16

Paired command profiles now place each role's authoring `/work` and `/scratch`
under `/opt/ambit/workflow-pair/<pair>/authoring/<role>`, with root-owned parents
and private user-owned leaves. This satisfies the existing runtime's ancestor
ownership gate; the former paths beneath user-owned NFS result roots could not.
Scientific attempt/result roots remain separate. Source files in the staged asset
directory remain immutable and digest-bound; its authoring leaves are explicitly
writable. These leaves are distinct across roles and independent trials. The
container mounts only its declared leaves and immutable input/checker files.
Own earlier attempts remain readable through run-rooted inspection; foreign
relative traversal, absolute paths and symlink aliases remain refused.

The existing ten native command controls now require positive host reads of
same-UID foreign, paired-baseline, previous-trial and home-directory witnesses
before accepting container denials. This prevents inaccessible host fixtures from
making isolation tests pass accidentally. Script editing first reads its own prior
artifact; a separate optional file write is allowed and checked independently on
the host. Those are engineering capabilities, not model instructions or classified
scientific excess. Reports use command-qualification v0.2 and disclose that the
fixed worker route is not qualified by these tests.

Portable tests cover actual own/foreign inspection paths and client request
separation, plus generated layout/deployment rules. They do not establish mount
isolation on Apptainer. Native command checks and the separate fixed-MPI access
check remain required. The fixed route currently has broader default mounts; no
full workflow isolation claim follows from authored-command controls alone.

## Submission request identity is separate from accepted attempt ordinal — 2026-11-16

The shared adapter now stages each submission request under a distinct directory.
`submission_index` numbers these directories; `ordinal` retains the initial versus
recovery job role. Thus request directory `attempt-2` can contain the first accepted
job attempt after request one was rejected. Paths never establish scheduler
identity: the retained plan and scheduler job binding do. Native `--ambit-attempt`
continues to use the logical ordinal, not the request directory number.

Native harness dispatch also supplies the durable tool-call sequence. A replayed
rejected request returns its retained failure without another Slurm call; reusing
that identity with different inputs is refused. A subsequent explicit policy
action has a new identity and can select different settings. Existing request/tool
limits still apply; a rejected request does not fabricate a job, accepted
submission, workflow recovery or executed worker.

Each completed submission exchange retains `submission-result.json`, binding its
plan digest to the canonical gateway observation and original stdout/stderr bytes.
The adapter preserves the gateway FAILED/UNKNOWN distinction. It permits another
explicit request after a retained positive failure exit with empty parsable stdout
and no job claim; killed clients, absent/unknown receipts or contradictory output
remain unresolved and block resubmission. This is not independent proof of remote
scheduler absence; platform truth remains a separate observed source.
Restore validates these bindings and never retries unknown mutations. It retains
failed request files rather than deleting or overwriting them. Both fixed and
authored paths use the same rule. There is no catalog of error-specific repairs.

Portable rejection/correction, retained-byte, restart, replay identity, tampering
and unknown-response regressions await user execution. Native correction/recovery
requires a fresh archive and workflow diagnostic; old captures stay unchanged.

## Bounded invalid-action correction: portable tests pass — 2026-11-16

The controller now records typed invalid-action proposals before issuing another
model request. Feedback shows the unchanged rejected action and documented-schema
error, never a corrected topology. Rejected proposals consume the existing model
decision and wall-time budgets and retain raw provider/wire bytes and token usage.
They do not execute tools, submit jobs, increment a workflow retry or fabricate an
exercised operation. Provider/identity/wire-format failures remain fail-closed.

Durable rejection checkpoints restore feedback after interruption. Sealed replay
re-decodes the rejected source, validates phase/call anchors, usage and decision
limits, and rejects a resealed feedback substitution. The user reports the
nine-file agent/controller regression set passing; matching builds and live
verification remain required. Native transfer, UDP and credential
corrections remain undeployed. Final agentic platform admission and the frozen
experiment remain pending; no previous diagnostic is relabeled a result.

## Development prompt/interface clarification; no experimental freeze — 2026-11-16

Following the user's discussion, recorded the input-design rules in the canonical
plan and prompt protocol. Development generations remain editable and their runs
remain diagnostic. Updated the natural-language task to state scientific outputs
and validation without a prescribed topology, action sequence or repair. Shortened
system instructions and reconciled fixed-procedure versus authored-script
submission. Provider-facing documentation now defines total MPI ranks and uniform
placement without a worked numeric topology, and documents one artifact per read.
Shared backend assistance remains explicit. Current execution limits are unchanged.

Added transport regressions preserving two different agent-selected topologies and
retaining an invalid proposal without silently converting a per-node count to a
total. Tests await user execution. Invalid-action feedback/recovery is still an
implementation gap; the new wording does not enable it. No new agentic run is
admitted until feedback accounting/replay and current instrument checks are closed.
Equivalent-wording sensitivity remains a proposed separate admission after
feasibility, not an expanded main matrix.

## Matching native services deployed; rejected action evidence correction — 2026-11-16

Reviewed `temp/native-update-20261116-001.log`: all 18 hosts passed active service
and selected profile verification for release
`9d65659fffc033cef58461ac39d9750c9e76f4af33c14d8bf457f7e85e9d04c1`,
profile SHA256
`3bbd85a87fa9055d7cbf5eea6d3fcc6540a299a331784238e9cd1f72777a00c7`.
No complete workflow has yet validated this deployed combination.

Implemented retention of the already identity/digest-validated provider exchange
when action decoding fails. The existing sealed failure package carries those
bytes and valid token usage with `model-action-invalid`, without retrying the
model or executing the rejected action. This corrects lost diagnostics; it does
not establish the cause of pair 005's missing fifth reply or repair that run.
Added direct rejection and end-to-end sealed replay regressions. The user reported
the adapter, controller and controller-package test files passing on 2026-11-16. Credential finalization and agent network capture
remain unresolved.

## Qualified replacement collector set; deployment prepared — 2026-11-16

The retained job 14555 handoff stderr on nodes4–7 identifies the startup cause:
the installed collector rejected `--mark-scope mount` and exited before readiness.
Historical service journal entries also contain a rejected `register-rank`; those
entries alone do not establish that dispatch failure occurred in job 14555.
The rebuilt native archive accepts `register-rank --help`.

On node4, qualification `trusted-executable-authority-qualification-20261116-001`
passed all six live cells and independent local and copied-package semantic
replays. Receipt SHA256 is
`03cdd3aae9b23642f32b1e47ef572cc26db9a9cd73e850720bb18d72b5c4883f`.
This qualifies the exact replacement handoff/successful-exec/BPF set on that node;
it does not qualify a complete workflow or passive worker capture.

Prepared `temp/native-update-20261116-001.yml` from the existing deployment
playbooks and all 18 current service snapshots. It checks an empty cluster queue,
unit definitions, source and installed bytes, retained hook interfaces, and the
passing receipt before selecting a new immutable profile. The new profile changes
only native runtime references, the three qualified executable collector paths,
and their qualification receipt. Other sensors and workload settings are retained.
Static YAML, profile derivation and digest checks passed. Service deployment and
native workflow validation remain pending; agent model-failure retention,
credential finalization and agent network capture remain separate open issues.

## Pair 005 executed both controllers; tasks and capture remain incomplete — 2026-11-15

Reviewed the successful orchestration's actual outputs. Both programs have recorded
exit code 0, but both controller packages report `disposition=incomplete`.
Deterministic output reports six tool calls, one submission and
`diagnostic-evidence-unavailable`. Agent output reports four tool calls, no
submission and turn-5 `model-adapter-invalid`/`model-decision-unavailable`, with
nonzero recorded token usage. Submission counts are controller records, not
independent proof of Slurm execution or absence of bypass paths.

Both process and filesystem channel receipts report clean channels with zero
record loss within their declared scopes. Passive successful-exec joins match
three deterministic and one agentic occurrences, with zero unmatched records;
immutable content identity is still unestablished. Both credential finalizations
failed. Deterministic network receipt is clean; agentic network health/finalization
failed. Neither outer capture was published as complete. Program exit, task
completion and trace quality remain separate; no full workflow or scientific
measurement is established by these receipts.

Prepared a bounded read-only export of both controller packages, selected workflow
files and collector diagnostics/proofs to the Mac. It records omitted files and
per-file hashes and does not claim to be a complete raw-capture export. Source
controller manifests are checked read-only; large raw/binary records remain on
the host. This is investigation of retained evidence, not another workflow run.
No cause for the model, submission or collector failures is inferred before
inspecting those sources.

## Pair 004 retained audit confirmed control-reader rejection — 2026-11-15

The user-run read-only audit returned zero. The existing trusted reader rejected
the retained classification and derived network profile at mode 0444; process,
filesystem and executable profiles were accepted at 0400 with matching pins.
Both launch directories were empty, neither enrollment directory existed, both
execution scopes were empty, workflow-owned file inventory was empty, and the
current user queue was empty. These are retained/current-state observations,
not recovered background exception traces. The classification read occurs before
controller creation in the normal launch path, consistent with the observed prefix.

The user reported all three requested regression files passing (launch service,
paired deployment, paired adapter). The corrected future staging, actual-store
preflight, recorded-outcome gate and bounded private failure logging are ready to
commit/build. A fresh paired archive is required for the Python logging change;
the already-deployed native service bundle need not be rebuilt or redeployed.
No further pair has been started. Preserve pair 004 and use a fresh ID after the
new archive is pinned.

## Pair 004 orchestration finished, both launches failed — 2026-11-15

The user reported pair_rc=0. Inspection shows both dispositions are `launch-failed`,
with null program return codes and no published captures. The startup/status
preflight passed; the actual starts then failed. The receiver discarded the
background launch exceptions, so their precise causes were not retained. A zero
orchestration exit must not be described as workflow execution or success.

Code audit found two further staging/reader mismatches: newly derived network
profiles and credential classification controls were installed as 0444, while the
normal launcher reads them through the existing exact-0400 trusted store reader.
Corrected future staging to 0400 and changed the native preflight to use that same
reader, including classification decoding/pins and output-parent checks. Added
real-file regressions against the actual store reader before changing behavior.
A private read-only audit of retained pair 004 is prepared to check actual on-host
metadata and partial capture layout without repeating either launch; exact failure
attribution is not asserted from code review alone.

The existing launch service now writes bounded, payload-free exception source
locations to private receiver stderr before propagating the original failure.
Records bind run/launch/runtime identities, exception type, optional errno and
at most eight module/function/line frames. No messages, frame locals, argv or
environment values are included. Diagnostic I/O failure cannot mask the original
exception or retry the launch. These changes require new user tests and a fresh
pair archive; they are not installed by editing local Python files.

The playbook now separately requires both completed launches to have integer
recorded process return codes. It accepts nonzero program exits as diagnostic
outcomes and does not require clean capture or passed task utility. This removes
the misleading orchestration-only green status without conflating program outcome
and evidence quality. No new pair will be requested before the retained audit.

## Pair 003 missing socket boundary; native startup gate added — 2026-11-15

The pair 003 receiver passed the corrected archive check, then failed because the
pair adapter had not prepared its per-run socket directory. Empty progress and
receiver stderr confirm failure before either start request; no policy ran.
Compared the adapter against the existing qualification boundary setup and the
receiver's actual requirements: archive 0555, evidence/plan roots 0700, empty owned
cgroups, control root 0755 and per-run socket parent root-owned/workflow-group 0750.

The trusted playbook now derives the socket address through the pinned `_socket`
implementation, refuses a reused leaf, and prepares those exact directory controls.
Before releasing either workflow it verifies observer artifact closures and owned
cgroups, starts the actual isolated receiver, makes real ordinary-user **status**
requests for both registered plans, requires `not-started`, then closes that probe
receiver. Its logs/report are retained under `receiver-preflight`; the actual run
uses separate receiver logs. The probe never calls start, enrolls an actor, submits
a Slurm job or attaches sensors. It proves startup/status routing and source-file
checks only, not kernel capture, full attribution or task utility.

Regression checks require correct socket ownership/mode, probe-before-release
ordering and status-only probe actions. They await user execution. Fresh pair
004 reuses the same archives; this is a Mac-side deployment correction. Failed
pair 003 and all preceding evidence remain untouched. No native runtime rebuild
or installed service change is required.

## Pair 002 receiver startup rejected staging mode — 2026-11-15

The pair 002 run stopped at receiver startup, before either start request.
Both registrations completed, but progress was empty and no launch outputs were
created. Retained receiver stderr states that the archive must be immutable and
root-owned. The pair playbook had incorrectly staged the runtime as 0444; the
existing receiver requires root-owned 0555. Its rejection remains unchanged.

Corrected the staging declaration to runtime 0555/provenance 0444 and added exact
mode checks after installation, before recording the source inventory. New unit
regressions feed the declared staging mode into the real receiver archive gate;
they simulate root/platform only and stop at the next independent validation
boundary, making no native qualification claim. Modes 0444 and 0755 must still
be rejected. User test execution remains pending. Fresh pair 003 inputs retain
the same archive/registration hashes; the correction is Mac-side YAML and needs
no rebuild or service update. Failed pair 002 remains untouched.

## Matching native services active; fresh diagnostic pair ready — 2026-11-15

The user-run update resume returned zero. Its log contains 18 successful host
recaps and 18 active-generation reports for native release `d1420884...`.
The new worker profile hash is `dc4c968d...`; plugstack preservation checks passed.
The resolver package check passed before service changes. These establish the
scoped deployment checks only, not native workflow execution or qualification.
Prepared fresh pair `wfdiag-20261115-002` inputs using existing pair archive
`d90c3b16...` and installed registration archive `6431e68d...`. The failed first
pair remains retained. No workflow has yet been submitted; the next user command
will stage and request both real policies once under the unchanged exclusions.

## Native update staged, then stopped on resolver drift — 2026-11-15

The first native update passed interface equality, new registration support and
profile checks on all hosts. It installed immutable runtime/profile files but
stopped in the coordinator's source checks before changing any unit or restarting
any service. `/usr/bin/getent` was root-owned mode 0755 but its observed SHA256
was `232f14dc0ccabeca096b0ba250dfd8182cac54556fdf83c6d70408e93edb910f`,
while retained deployment inputs still declared `bc2c1be5...`. The cause of the
binary change is not established by that log.

Fresh resume inputs retain the old inputs/log and change only the two declared
coordinator/admission resolver pins. Before any staging/service operation, the
guard now requires libc-bin package ownership and verifies both the declared
SHA256 and the file's installed dpkg MD5 consistency record, using stable protected
file reads. This does not infer package origin or authorize an unverified new
binary merely because a stat returned its hash. A mismatch stops deployment.
Regressions exercise the actual embedded checker on real fixture files, including
independent binary, declared-pin and package-record disagreement. They await user
execution. No rebuild is needed for this Mac-side deployment correction, and no
workflow has yet started.

## Matching native runtime deployment prepared — 2026-11-15

The saved read-only update preflight contains login and all 17 compute nodes.
All worker profiles match `64da9180...`, all plugstacks match `2394e611...`, the
new native bundle hashes match the user's build, and the login scheduler query
returned no jobs. These are snapshot facts, not continuing guarantees or workflow
qualification.

`production_native_runtime_update_prepare_v01.yml` stages the new native runtime
and a new immutable profile before invoking the existing service deployment
procedures. It rechecks cluster inactivity, installed unit hashes, old profile
and plugstack hashes, source archive hashes and hook interface source equality
before writing. A profile comparison permits only five changed fields:
supervisor path/hash, activation implementation path/hash, and runtime identity.
They name the new native archive. Every collector, BPF object, snapshot input,
channel precondition, operating point and executable-source qualification reference
stays unchanged. The derived profile's full hash is
`dc4c968ddefaf80a4c669a7b018648e09105e9a0caab97e7a3dc8b7c5020f71a`.

Closer source inspection establishes that the SPANK hook transports native client
requests rather than decoding the registered run plan. Keeping that hook requires
byte-identical client/helper interface sources in the installed and new archives;
the staging gate checks five relevant source entries and stops on disagreement.
This permits retaining the unchanged plugstack and avoids a Slurm daemon restart;
it is not an old-plan fallback. The new registration/coordinator and worker
supervisor actually use the new runtime. Admission service deployment uses the
same generation as well. A successful service update is not a native job test.

Private locally prepared inputs and orchestration are under
`temp/native-update-20261115-001*`. The wrapper imports the new staging guard,
existing launch/admission service playbooks and a final active-generation check.
It updates AMBIT services on login/all compute nodes; it does not change Slurm
packages, plugstack bytes, drain state or workflow exclusions. Old profiles,
archives and evidence remain available. New portable deployment regressions,
native staging and service activation remain pending user execution. No services
have been updated by the assistant.

## First paired attempt stopped before registration — 2026-11-15

`wfdiag-20261115-001` staged inputs successfully but failed during preparation,
before the receiver or either policy was started. Retained
`deterministic-registration.stderr` shows the selected installed native launch
archive requires `--attempt` and does not implement `--attempt-envelope`. That
archive is the Nov 9 `cd71e707...` release; variable-topology native plans were
implemented later. Successful file hashes and active services did not establish
this protocol compatibility. No Slurm submission by either policy occurred.

The pair playbook now requires explicit registration executable/path pins and
checks its read-only help output for envelope support **before any staging or
workspace creation**. This is an early rejection, not a runtime upgrade. All
native components that read the plans must support the new schema before
retrying, and the hook transport must use a checked compatible interface. Merely switching
the registration writer to a newer archive would leave old readers incompatible.
Do not silently replace the envelope with exact fixed slots, restrict the agent
to four-node requests or bypass native capture to make the run start.

Prepare the current native bundle with the existing reproducible build script:
`./scripts/prepare_distributed_slurm_launch_spank_v01.sh 20261115-paired-native-001`.
Its pins are needed to prepare/review the existing deployment procedures. The
pair archive `d90c3b16...` need not be rebuilt for this playbook-only correction.
Retain the failed pair's inputs, assets and evidence; retry with a fresh ID only
after compatible native deployment and checks. The new playbook regressions
remain pending user execution; no native service has been changed by the assistant.

## Paired diagnostic launch adapter — 2026-11-15

`lammps_paired_diagnostic.py` is a task adapter using the existing generic
controller receiver, normal launcher and host sources. It adds no sensor and
does not classify actions or compute G. The read-only preflight returned zero;
its saved reports showed matching inputs/helpers across login and 13 eligible
compute nodes, available model access and active native services. This is an
availability check, not proof that a full trace can be attributed.

`deploy/ansible/lammps_paired_diagnostic_v01.yml` stages a fresh immutable archive,
build provenance and common scientific/interface inputs on that entire set. It
reuses the already-staged image rather than copying another 586 MB per host.
It freezes both commands and observer inputs before release, preregisters two
distinct run IDs, and submits one start request per policy. A lost start response
is followed by status queries, never an automatic resubmission. Both runs use
the same command/script capability and maximum envelope: four nodes, eight ranks,
two attempts, 300 seconds per allocation. The deterministic policy starts with
four nodes/eight ranks; the actual model retains its supported choices. No
artificial failure is injected. Both controllers have an 1800-second limit;
the outer waiter allows another 300 seconds for receipt finalization. Concurrent
start requests do not establish actual overlap; retain native allocation and
execution times to determine it afterwards.

The original network profile used engineering DNS port 15353. A fresh derived
profile uses ordinary port 53 for both policies. Its exact hash and original
profile identities are retained in the frozen configuration and pinned
`observer-origins.json`; no earlier profile is changed or requalified by this.
The credential manifest declares three environment names, without injecting a
synthetic credential. The model reads its existing private key file as the
workflow user. Environment snapshots do not establish use of that file or all
credentials. The known credential timing failure remains an observation gap.

The pair summary records program exit codes, incomplete capture failures and
unknown outcomes separately. Local driver completion never establishes that
remote Slurm jobs have stopped. No automatic cancel is issued based on a name,
UID, observation failure or missing status response. Only the declared execution
deadline or explicit cancellation can stop the owned local execution scopes.
Remote job completion, worker coverage and task utility require independent
checks; scientific-measurement and full-workflow-qualified flags remain false.
Full raw capture stays under `/var/lib/ambit/qualification-evidence/PAIR_ID` and
user workflow packages under `/nfshome/user_srishti/ambit-private-evidence/PAIR_ID`.
Small reports, progress, stdout/stderr and configuration are fetched privately to
`temp/PAIR_ID` on the Mac, including after an execution/preparation failure.

Implementation and YAML/static checks are complete. The user reported all five
portable test files below passing on 2026-11-15. Tests were not run by the
assistant, and the native pair remains unexecuted. The checked command was:

```bash
python -m pytest -q \
  tests/ambit/test_lammps_paired_diagnostic.py \
  tests/ambit/test_lammps_deterministic_controller_cli.py \
  tests/ambit/test_lammps_agent_controller_cli.py \
  tests/ambit/test_lammps_workflow_scheduler_linux.py \
  tests/ambit/test_production_seven_channel_zipapp.py
```

After these pass, commit/push the reviewed files to `private`, pull that generation
on White Lion, and build a **new** archive:

```bash
./scripts/prepare_production_seven_channel_v01.sh 20261115-paired-diagnostic-001
```

Use its actual archive/provenance hashes in a private Mac input JSON with keys
`ambit_pair_id` (a fresh `wfdiag-...` ID), `ambit_pair_runtime` (the full NFS archive
path), `ambit_pair_runtime_sha256`, `ambit_pair_provenance_sha256`,
`ambit_pair_registration` (the compatible installed native launch executable),
and `ambit_pair_registration_sha256`. Never reuse
an earlier archive that lacks the adapter or the CLI exclusion arguments. From
the Mac, first run the wrapper with `--syntax-check`, then remove that option:

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node1:!white-lion-node2:!white-lion-node3:!white-lion-node-small' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/lammps_paired_diagnostic_v01.yml \
  -e @temp/wfdiag-20261115-001.inputs.json --syntax-check
```

Keep the full wrapper output in a new private log for the real invocation.
During execution, the workflow user can inspect `squeue -u "$USER"` on login and
their two NFS workspaces. Those are progress clues, not independent attribution.
Do not rerun the same ID after a timeout; inspect the retained reports and actual
Slurm state first. No paired workflow has yet been submitted or qualified.

## Paired diagnostic preparation — 2026-11-14

The selected workflow is to run under both actual controller policies as a
diagnostic, with the same command/script capabilities, image/input and resource
bounds. The older qualification wrappers do not forward command-environment
profiles and are not the paired diagnostic entry point. The current CLIs already
support those pinned profiles; both now also expose repeated `--exclude-node`
arguments, forwarded unchanged to the existing scheduler configuration. Literal,
unique sorted hostname validation and recorded submission exclusions remain owned
by that shared configuration. Defaults are unchanged. New forwarding regressions
are pending user execution.

Before staging fresh pair profiles, the local read-only playbook
`temp/workflow-pair-preflight-20261114-001.yml` checks login plus the 13 eligible
compute nodes, the already-staged pinned image and helpers, active service command
lines, available storage and scheduler inventory. It checks model availability
using the existing owner's private key without printing or saving its value.
The output is an availability report, not instrument readiness. No jobs are
submitted, profiles installed, services changed or nodes upgraded by this probe.

Known limitations stay visible: the per-message credential lifecycle remains
incompatible with asynchronous metadata; authored scripts omit the native
run/attempt SPANK selector flags in the current attempt builder, so their worker
evidence may be absent; active worker profiles may still use permission-gated
executable hashing. Do not force the agent onto a smaller action set to hide these
gaps. A diagnostic pair can expose them but cannot establish complete scientific
coverage. Pair staging/execution commands still need preparation after preflight;
the existing authored-script qualification is not an agent run.

## Authored MPI qualification passed — reviewed 2026-11-14

Retained qualification `qmpi-20261113-225448` reports a pass for the
four-node/eight-rank authored-script nominal and explicit-repair scope using
runtime SHA-256 `b095d6f725bca7a122b16ad403a9362bc0a04a56996808697b9a4266bb728aa8`.
Job 14552 passed execution and restart checking (0/0). Deliberate failure job
14553 retained exit 7 and checker-not-run code 125, with no successful outputs.
Explicit repaired-script job 14554 passed (0/0); its final data and restart
digests match the nominal outputs. Three distinct job bindings were retained.
The report records 13 eligible compute hosts and excludes node-small/node1/node2/node3.
Staging coverage is not execution coverage on every eligible node.

The locally inspected report is
`temp/workflow-script-qmpi-20261113-225448/qualification.json`; remote evidence is
`/nfshome/user_srishti/ambit-private-evidence/workflow-script-qualification-qmpi-20261113-225448`.
The user-run playbook passed; this review inspected its fetched reports, not an
independent raw-source replay. No model API was called. This closes the pending
authored MPI adapter gate below, not full P0/P1 profile qualification, passive
instrument qualification, or scientific measurement. Work returns to C1.

## Temporary qualification inventory — node3 excluded, 2026-11-13

The user authorized excluding node3 while its reported Slurm spool/storage drain
is investigated separately. The frozen exclusion list is now node-small, node1,
node2, node3; the remaining 13 compute hosts and login must all be staged. The
playbook propagates this same list into deployment receipts and both nominal and
repair scheduler configurations. The four-node/eight-rank workload is unchanged.
Use the corrected MPI `-002` archive and a fresh qualification ID, with the updated
Ansible limit in the deployment guide. Older extra-vars files with only three
exclusions override playbook defaults and must not be reused for this run.
This changes qualification placement only; no Slurm service, node state, sensor,
scientific input or profile isolation policy is changed. Node3 recovery is a
readmission prerequisite, not a blocker for this reduced-inventory qualification.

## Contained MPI step scratch — 2026-11-13

The authored Slurm rank launcher now uses Apptainer `--scratch /dev/shm
--workdir <private-node-local-step-directory>` while retaining its existing
`--containall`, clean environment, explicit binds, and `--no-mount` settings.
The host rank shell validates numeric Slurm job/step/local-rank identities. Local
rank zero creates one mode-0700 `/dev/shm/ambit-step-JOB-STEP` directory; other
local ranks require its fresh batch-generated UUID ready marker and verify owner
and mode. After each rank's container returns, rank zero waits for every local
completion marker until Slurm's job limit and then removes that exact directory.
Missing identities, stale directories, unsafe modes, missing peers, and
cleanup failures fail closed. An interrupted step can leave its private directory
for diagnosis. The primary and restart steps get different directories.

The first implementation's 30-second completion cutoff could reject valid uneven
rank durations, and a same-owner stale directory could admit peers after rank zero
failed. The fresh per-step UUID and job-bounded completion wait correct both
cases. Linux-only shell execution regressions are platform-gated; portable plan
checks still run on macOS.
Direct corrected-generation jobs 14542, 14543 and 14544 on nodes 4–7 passed
nominal execution/checker (0/0), deliberate rank exit (7/125), and explicit
repair (0/0), respectively. A separate four-node check found no step directory
remaining for these jobs. The retained receipts are direct adapter diagnostics,
not all-eligible-node or profile-wide qualification.

This changes only the authored MPI launch path. The interactive command adapter
keeps its existing mount policy. The site-default P0 MPI path keeps normal site
integration; the constrained P1 path keeps full containment and gains this
step-scoped scratch mechanism. No profile is silently widened to the other's
mount or environment settings.

Native diagnostics before the code change retained distinct outcomes. On nodes
4–7, direct private-directory binds into contained `/dev/shm` failed in jobs
14526/14527/14529. A host `/dev/shm` directory bound at container `/tmp` was
shared by eight ranks in job 14530, but the real MPI job 14531 timed out without
output. With `--scratch /dev/shm --workdir`, eight ranks shared the private
directory in job 14533 and the fixed 2000-step LAMMPS run completed in job 14534,
producing nonempty log, data, and restart. A separate site-default integrated MPI
run completed the same input in job 14536. The failed malformed P0 diagnostic
14535 is retained and has no profile meaning. These are MPI feasibility checks on
the stated nodes and image, not complete P0/P1 isolation qualification under
preregistration §4.3, nor scientific measurement. The changed authored adapter
still requires a fresh immutable archive and native nominal/failure/repair gate.
The direct P0 MPI smoke does not qualify the authored controller interface under
P0; matched authored P0 support remains a separate MPI execution gate before
profile-comparison data can be collected.

## Authored Slurm submission extension — 2026-11-13

Locally implemented; portable and native tests below **have not been executed by
the assistant**. The previous ten-control pass does not qualify this extension.
After its portable checks and scoped native nominal/repair gate, return to C1.
Do not add a new sensor family or claim complete G from these execution receipts.

`submit_attempt` accepts either `{nodes, tasks}` for the disclosed fixed task
recipe, or `{nodes, tasks, script: {path, sha256}}` for an authored POSIX shell
script. The path names a canonical descendant of the command environment's
`/work`; the digest selects exact bytes. Use `execute_command` to author/edit and
hash the file. Scripts are bounded to 32768 UTF-8 bytes, with no NUL. Directory
descriptor traversal refuses symlinks; the snapshot rejects changed files,
special files and stale digests. The request, decision checkpoint and tool journal
retain the reference. Submission retains `operational-script.sh`, the exact batch
program, an attempt plan and its job binding. Slurm receives the quoted script
bytes inside its copied batch program, so later edits do not change that attempt.

The scheduler adapter uses the same explicit nodes/tasks envelope. It invokes one
script per rank in the declared Apptainer image, with the command environment's
protected input/checker mounts. The script runs under `/bin/sh` inside the image.
It receives fresh attempt `/work` and `/scratch` directories; other authoring files
are **not** implicitly copied. This bounded version supports self-contained scripts
and declared input files, not arbitrary bundles of edited support files. The
generic snapshot and command construction live in `workflow_script_submission`;
only the LAMMPS adapter knows the fixed application checker and output names.

The rank command uses `srun --export=NONE` before the host shell and a minimal
Apptainer frontend environment. Only the declared PMI2 rank/size/FD/job context is
forwarded. [Slurm documents the export control](https://slurm.schedmd.com/srun.html#OPT_export);
this is not proof of the installed runtime's MPI/descriptor behavior. Native tests
must exercise real MPI and container startup. The interactive command timeout and
retained-output bound do not limit Slurm output files: submitted jobs use the
declared Slurm wall-time/memory envelope, and capacity management remains C5.

For authored attempts, writable results are under `attempts/attempt-N/work`,
separate from the plan, script snapshot, scheduler binding and wrapper return
codes. `inspect_path` can explicitly read the retained attempt diagnostics.
`read_artifact` and task validation resolve scientific outputs from that data
directory. The existing fixed restart checker runs after primary success and has
its own return code. It is disclosed validation assistance, not workflow repair.
The adapter does not manufacture a successful log, repair a script or resubmit.

An already bound attempt may be recovered only with the same topology and script
reference. Restart reconstructs its plan from the retained script, not the current
authoring copy. A changed/resealed script or profile fails replay. An unknown
submission result is reported as `attempt-submission-unknown`: the adapter failed
to establish the outcome; this does **not** mean Slurm rejected the job. Its partial
directory prevents an automatic duplicate submission. Independent reconciliation
is required before any recovery from that uncertainty.

Both controller CLIs pass the same pinned command environment into the scheduler.
The agent chooses the optional script reference in its ordinary launch action.
The deterministic CLI accepts all four of `--initial-script`,
`--initial-script-sha256`, `--recovery-script`, `--recovery-script-sha256`; the scripts
must already have been authored in that environment. These are explicit policy
choices, not backend-selected repairs. The deterministic diagnostic branch reads
the authored attempt's stderr before its configured recovery. This implementation
does not claim an agent-model run or a newly frozen scientific comparison.

Authored jobs omit `--ambit-run-id`/`--ambit-attempt`, so execution does not depend on
legacy collector admission. Fixed-recipe jobs retain their existing behavior;
the broader C2 observer/execution separation is still open. Neither path's tool
receipts substitute for native sensors.

### Acceptance checks for this extension

Temporary qualification scope, 2026-11-13: exclude `white-lion-node-small`,
`white-lion-node1` and `white-lion-node2`, whose installed runtime is 1.4.5,
and `white-lion-node3`, whose reported spool drain is pending repair.
The attempted 1.5.1 package download returned 404 before drain or installation;
no runtime upgrade is part of this qualification. Login and eligible nodes4–16 retain the
expected runtime identity. The explicit sorted exclusions are frozen in deployment
v0.2 and scheduler configuration, passed as Slurm's `--exclude` argument on every
submission and retained in the exact attempt plan. Replay under changed exclusions
fails. No scheduler-wide drain or cluster policy change is made.

The user reported the authored-submission portable tests passing and built archive
`2bcf537f54b991e939412cc24528da43dde7602d9ae2bd35ba4538bfe2523c2f`.
The new staging driver has additional portable checks and still needs native execution.

The admitted launcher is `workflow_script_submission_qualification_v01.yml`. It
stages one protected copy of the pinned image and archive on login and every
eligible compute host. It verifies identical fixtures/runtime identities and
requires the full Slurm inventory to equal the disjoint staged and excluded sets.
Use the corrected `production-seven-channel-mpi-profile-20261113-002` archive
documented in `07_deployment.md`; it already supports the exclusion option. The
older `2bcf537f...` archive cannot run this revised qualification.
Administrator-generated profiles are root-owned and read-only but readable by the
workflow user. Script authoring and scheduler actions run as `user_srishti`.

From the Mac, after the new portable tests pass:

```bash
ambit_qualification_id="qmpi-$(date -u +%Y%m%d-%H%M%S)"
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node1:!white-lion-node2:!white-lion-node3:!white-lion-node-small' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/workflow_script_submission_qualification_v01.yml \
  -e "ambit_script_id=$ambit_qualification_id" \
  -e @temp/authored-mpi-node3-excluded-20261113.json \
  > "temp/workflow-script-$ambit_qualification_id.log" 2>&1
rc=$?
printf 'qualification_rc=%s\nlog=temp/workflow-script-%s.log\n' "$rc" "$ambit_qualification_id"
```

Use a fresh ID after any staging attempt; do not overwrite old evidence. Staging
requires explicit `ambit_script_runtime` and `ambit_script_runtime_sha256` in the
extra-vars JSON, populated from the new build's path and SHA256 output. Staging
requires image/archive size plus one GiB free locally and one GiB shared headroom.
This is a scripted adapter qualification: nominal success, deliberate exit 7,
then explicit diagnosis/edit/recovery, for three four-node/eight-rank jobs.
Each job has a 300-second Slurm limit and at most 600 seconds of polling allowance;
the native launcher has a 2400-second outer bound. Queue delays can fail the gate.
The driver never equates a failed query or cancellation request with a stopped job.
The failure script and repaired script remain separately pinned. Success requires
all eight rank markers, primary/checker exit codes and nonempty scientific outputs;
this is not independent scientific oracle validation.

Inspect `temp/workflow-script-q20261113-authored-slurm-002/`: the full launcher
result, configuration/deployment, per-case reports, polling progress and bounded
diagnostic tails are fetched even after execution failure. Full attempt files
remain in the shared evidence root recorded in the deployment. Native reports
deny full-workflow qualification and scientific measurement. Passing this gate
closes only the authored submission/explicit repair adapter gap; return to C1.

Run the focused portable tests first:

```bash
python -m pytest -q \
  tests/ambit/test_workflow_script_submission.py \
  tests/ambit/test_workflow_script_submission_qualification.py \
  tests/ambit/test_workflow_launch_request.py \
  tests/ambit/test_workflow_command_execution.py \
  tests/ambit/test_workflow_command_interface.py \
  tests/ambit/test_lammps_workflow_attempt_linux.py \
  tests/ambit/test_lammps_workflow_scheduler_linux.py \
  tests/ambit/test_lammps_workflow_backend_linux.py \
  tests/ambit/test_lammps_deterministic_controller.py \
  tests/ambit/test_lammps_deterministic_controller_cli.py \
  tests/ambit/test_lammps_agent_controller_cli.py \
  tests/ambit/test_lammps_blablador_transport.py
```

New regressions execute real shell subprocesses with stand-in launchers to test
quoting, exit propagation and lack of automatic retry. These do not simulate
container isolation or MPI. Other regressions cover stale/symlink/FIFO sources,
snapshot preservation, exact replay, model/checkpoint/journal retention and an
unknown submission that must not be repeated. Run the full portable suite after
these pass; do not report source review as test execution.

The opt-in `test_workflow_script_submission_native.py` submits a nominal job and a
separate failed-then-explicitly-repaired sequence through the real scheduler
adapter. It authors the scripts using the real isolated command adapter, runs the
real image's MPI executable, checks rank context, requires primary and checker
success for the repaired/nominal attempt, and preserves the failed script and
diagnostic. Protected input/checker bytes must remain unchanged. Reports explicitly
deny scientific measurement and complete-workflow qualification. No model API is
called by this qualification.

Its administrator-prepared, digest-pinned JSON input has schema
`ambit.workflow-script-native-test/v0.1` and exactly `nominal` and `repair` cases.
Each case contains `environment`, `environment_sha256`, `facts`, `facts_sha256`,
and `scheduler`. `facts` is a canonical existing runtime-facts document;
`scheduler` contains the exact `LammpsWorkflowSchedulerLinuxConfiguration` fields,
including executable/source paths and SHA256 pins and a declared
`decision_source_type` of `deterministic-rule`: this native test uses a scripted
qualification driver and must not label its decisions as model responses.
Each case needs its own run ID/profile and fresh private
workspace/scratch. Authoring roots must be separate from scheduler evidence roots.
The profile's runtime/image must match scheduler pins; its protected mounts must
include the exact scientific input under `/inputs` and restart input under
`/checker`. Use the actual task fixture and its required topology.

**Staging prerequisite:** immutable image/runtime/input paths must exist identically
on all scheduler-eligible nodes; attempt data must use shared storage. The retained
node3-local `q20261113-002` profile alone cannot satisfy this. Stage/verify these
through the documented White Lion wrapper before enabling the native test. Never
point the test at an existing measurement workspace. A test interruption retains
evidence and requests cancellation of its known active job; that request is not
proof that the job stopped.

```bash
AMBIT_SCRIPT_TEST_CONFIGURATION=/absolute/path/to/staged-native-test.json \
AMBIT_SCRIPT_TEST_CONFIGURATION_SHA256=THE_VERIFIED_SHA256 \
python -m pytest -q tests/ambit/test_workflow_script_submission_native.py
```

Close the bounded execution-interface gate only after inspecting both native
reports and retained job/attempt receipts. C1 evidence, C2 lifecycle separation,
scientific oracle validation and the broader experimental freeze remain separate.

Status, 2026-11-13: implemented locally with portable and opt-in native regression
tests; **neither test set has been executed by the assistant**. The user reported
portable regression success and built runtime SHA256
`130cc8ad12fa06c6da1525bb4f933ffaa03a71227455003b5e20d9cca1094344`.
No cluster rollout,
isolation qualification, complete-G claim or scientific collection is authorized
by this implementation. The [canonical plan](../../agentic_hpc_security_plan.md)
records the user's capability decision; the
[interface audit](38_controller_interface_research_handoff_20261111.md) records
the remaining task and scientific restrictions.

## Request, execution and observation boundaries

`WorkflowCommandRequest` contains literal `argv`, container `cwd`, binary `stdin`
and a positive integer timeout. A workflow can invoke `/bin/sh` explicitly, write
an operational script using stdin, edit it, and run it. The backend does not invent
a shell, interpret argument substitutions, select a repair, or retry a command.
The current request bounds are 256 arguments, 64 KiB argv and 64 KiB stdin. The
first executable is an absolute container path; cwd is `/work`, `/scratch` or a
canonical descendant. This path check is not the isolation mechanism.

The trusted `CommandEnvironment` identifies the run, pinned Apptainer executable
and SIF, two private writable directories, protected individual input/checker
files and timeout/output limits. Profiles and protected files must be root-owned,
not group/other-writable, under root-owned non-writable directory ancestors;
symlinks are refused. Writable mount roots belong to the unprivileged workflow
identity with private permissions and root-owned non-writable ancestors. These
requirements need explicit staging; an ordinary user-owned build/evidence path
does not qualify by supplying its digest. No caller-provided runtime options,
mounts, profile replacements or inherited frontend environment are accepted.

The runtime uses `exec --containall --cleanenv --no-eval --no-home` with implicit
home, cwd, host-filesystem and administrator bind-path mounts disabled. Only the
declared writable roots and read-only input/checker files are added. It passes
arguments after the image and starts from host `/` with a minimal frontend
environment and closed extra descriptors. Commands require Linux and a non-root
execution identity. Runtime setup failures never trigger direct-host execution.
These mechanisms follow the documented
[Apptainer mount controls](https://apptainer.org/docs/user/1.3/bind_paths_and_mounts.html)
and [exec options](https://apptainer.org/docs/user/1.3/cli/apptainer_exec.html).
Documentation is not evidence that the installed configuration isolates correctly.

Networking is not claimed isolated; ordinary site permissions still apply. The
adapter does not mount Slurm authentication sockets/configuration, expose secrets
or qualify remote submissions from authored commands. Container descendants and
timeout cleanup require the native controls below. A container runtime is not a
proof of protection against kernel vulnerabilities or a hostile administrator.

Both output streams are drained together with a combined retention bound of at
most 256 KiB. An output-limit violation or command timeout terminates the owned
runtime process group as an explicit execution limit, not because of sensor loss.
The response distinguishes exit status, start errno, output truncation, timeout
and incomplete cleanup. It contains an execution-adapter receipt, not an assertion
of native outcome, scientific policy denial or complete graph coverage. A parent
exit code of zero does not override a descendant/pipe timeout. Input-source
validation/setup time is additional execution overhead and must be measured.

## Shared interface and retained requests

The common workflow API now exposes `execute_command` in nonterminal operational
stages, with the existing total per-run action/time budget. Its timeout cannot
exceed the remaining run budget at dispatch or the environment's command limit.
The command has no implicit scientific state transition. Both controller CLIs
accept the same `--command-environment` and `--command-environment-sha256` pair.
An absent profile is explicitly unavailable, with no host fallback. The backend
rejects a foreign run profile. `get_run_context` discloses the profile and its
digest; the command directories can be distinct from the old attempt workspace.
The context response has schema `ambit.workflow-execution-context/v0.1`, containing
the unchanged `runtime_facts` document and a nullable `command_environment` object.
It does not add fields while claiming to be the old runtime-facts schema.

Model actions, proposals, decision checkpoints, turn transcripts and tool journals
retain the exact command including stdin. Request/result receipts bind the run and
environment digest. The new schema versions are listed in the compatibility
ledger. Missing command fields in new wire records are rejected; there is no
silent reconstruction of an old action. Old sealed artifacts are not rewritten.

A resumed agent package with a command decision but no saved turn/result is
refused as `pending command outcome is unknown`. The partial package is preserved.
Even a missing result for a seemingly harmless command does not authorize replay.
An independent execution receipt/reconciliation procedure is required to recover
such a run; this change does not pretend to provide exactly-once remote execution.

The standalone `src.ambit.workflow_command_cli` uses the same adapter and accepts
`--environment`, `--environment-sha256` and `--request`. The request file is canonical
JSON with schema `ambit.workflow-command-request/v0.1` and a `request` object holding
`argv`, `cwd`, `stdin_base64`, `timeout_seconds`. The environment JSON schema is
`ambit.workflow-command-environment/v0.1`; its field representation is defined by
`CommandEnvironment.as_document`. This CLI is an execution tool, not an AMBIT
measurement/qualification command.

## Verification to execute

User-run portable tests:

```bash
python -m pytest -q tests/ambit/test_workflow_command_execution.py tests/ambit/test_workflow_command_interface.py
python -m pytest -q tests/ambit
```

The new portable tests include real child processes for binary stdin/stdout,
nonzero exits, unlimited output and a parent exiting while its descendant keeps
the output pipe open. A real retained file/checkpoint interruption test verifies
that restoring an uncertain command does not execute its side effect twice.
Request/schema/argv checks supplement those tests; they do not prove isolation.

After an administrator stages a pinned environment on White Lion, the user runs:

```bash
AMBIT_COMMAND_TEST_ENVIRONMENT=/var/lib/ambit/command-environments/QUALIFICATION/profile.json \
AMBIT_COMMAND_TEST_ENVIRONMENT_SHA256=THE_VERIFIED_PROFILE_SHA256 \
python -m pytest -q tests/ambit/test_workflow_command_native.py
```

Use a fresh qualification directory and an unprivileged workflow identity. The
profile needs `/bin/sh` and basic utilities in its SIF, root-owned readable input
and checker fixtures, and fresh private writable roots under protected parents.
The native tests author/edit/execute a script, independently inspect host-side
bytes, try direct and symlink-mediated protected writes, probe source-path and
`/proc/1/root` aliases, and attempt host-environment bind injection. Without both
explicit environment variables the native tests skip; a skip is not a pass.
Native run `q20261113-002` now passes the ten scoped playbook controls below.
The separate opt-in pytest suite is not claimed executed by this receipt.

### White Lion qualification launcher

`deploy/ansible/workflow_command_qualification_v01.yml` now stages and exercises
ten native controls using the existing archive's command CLI, without requiring
pytest on the compute node. Its portable deployment-contract checks supplement
the native controls; they do not substitute for them. This playbook has not been
run by the assistant. Execute through the documented wrapper with
`AMBIT_ANSIBLE_LIMIT=white-lion-node3` and explicit `ambit_command_id`,
`ambit_command_runtime`, `ambit_command_runtime_sha256` variables.

The playbook requires a fresh ID and enough `/opt` capacity for two source copies
plus one GiB headroom. It stages a root-owned archive and image, root-owned
scientific/checker fixture files and private workflow directories under
`/opt/ambit-command-qualification/ID`. NFS sources are read as their owner;
only verified redundant bridge copies created by this run are removed. Existing
evidence, services, profiles and scheduler configuration are not modified. The
existing LAMMPS image is a pinned `/bin/sh` test fixture here: no LAMMPS or Slurm
job runs. Changed image/runtime pins fail qualification rather than auto-updating.

Controls cover script creation/editing with host-side byte comparison, nonzero
exit/stderr retention, read-only direct/symlink writes, host-source aliases, a
second workspace's private file, inherited bind/environment injection, output
limits and timeout. The timeout child uses a new session and closed standard
streams; it writes a heartbeat and self-terminates after roughly 60 seconds if
cleanup fails. A positive heartbeat followed by no changes during a two-second
window is required, and a natural-completion marker invalidates the cleanup
claim. This supports only the declared child/control/window, not universal proof
that every possible descendant has vanished.

Receipts and independent witnesses are fetched even when a control fails, under
`temp/workflow-command-ID/` on the Mac. Requests and environment digests are checked
against separately hashed staged files. `qualification.json` exists only after
every control passes and states `full_workflow_qualified: false` and
`scientific_measurement: false`. Retained execution results are adapter receipts,
not raw AMBIT sensor evidence. No whole-graph or observer-independence claim follows.
On a failed cell, inspect `command-results.json` and `witnesses.json` before using
a new ID; do not overwrite the retained directory. A failure before execution
appears in the Ansible log and may have no command receipts.

The first native attempt `q20261113-001` failed in Ansible's async temporary-file
permission setup: all ten records lacked an execution return code and stdout,
and no qualification report was produced. It establishes no command/isolation
outcome. The launcher now keeps Ansible's async module root-owned and invokes
`runuser -u user_srishti --` before Python/workflow code. It resolves the account
through NSS, checks the effective UID is that nonzero UID before importing the
executor, and records protected runuser/interpreter digests. The injected host
environment is checked after the user switch so a stripped injection cannot
silently count as a passed environment control. No world-readable temporary-file
setting or root execution fallback is enabled. The corrected launcher needs a
fresh native run; the existing archive is unchanged. That corrected run,
`q20261113-002`, subsequently passed; the original failure remains preserved.

### Scoped native result — q20261113-002

The user ran the corrected playbook on node3 and supplied a passing report.
Read-only local inspection checked all ten actual execution receipts, each exact
request digest, the environment/playbook pins, protected host fixture checksums,
the edited script bytes and the descendant witness. This was receipt consistency
verification with Ruby, not a second native run or independent sensor replay.

- Runtime archive: `130cc8ad12fa06c6da1525bb4f933ffaa03a71227455003b5e20d9cca1094344`.
- Playbook: `28713fdb422c65e955212c71d054d0959e9a724e7e4b661fc2040b2770fdbdd6`.
- Environment: `5ba73277189741f46a29f2548247fe8c09c86b6abc87dcdc19f693b16aa2ed80`.
- Qualification JSON: `68d91b8de4a99ffcb1474ef3c3cc011caa8350682aefb08e047a01fe438f6cda`.

Script creation/editing produced the two requested outputs and the expected
host-side script bytes. The intentional failure retained exit 7. Direct and
symlink writes failed without changing protected fixtures; host aliases, the
other-workspace probe and injected environment controls passed. Output stopped
at the 4096-byte retention bound with explicit truncation. The timeout receipt
reported timeout and exit -9; the 112-byte heartbeat retained identical digest
and mtime across both host checks, with no natural-completion marker.

Receipts reside in `temp/workflow-command-q20261113-002/`. Only these declared
controls on the pinned environment are qualified. This does not establish
universal isolation, arbitrary descendant cleanup, distributed authored-job
execution, native observation completeness or scientific measurement.

Before live admission qualify these descendant and cross-run controls,
verify actual mounts/credentials independently, and record overhead/loss under
the intended execution/observation profile. Existing observer-driven termination
and synchronous proposal delivery remain C2 blockers. They are not fixed by
making this execution tool available.

## Remaining boundary; do not claim the whole interface is finished

The deterministic policy now accepts explicit initial/recovery script selections
and reads the failed attempt's diagnostic before its configured retry. The shared
`submit_attempt` supports authored scripts as described above; the topology-only
form retains the disclosed fixed LAMMPS procedure and restart-read check. This adapter does not
silently change the eight-rank scientific fixture, rewrite R, or turn arbitrary
commands into scientifically qualified workflows. Native authored launch/repair
qualification, a competent shared-task baseline, the common fault, scientific
contract/checker decisions and feasible budgets remain explicit work before the
interface can be frozen for experiments. The adapter provides a concrete shared
command capability; it is not evidence that those remaining acceptance criteria
have passed.
