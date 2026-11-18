# Pair002 behaviour and graph audit — 2026-11-18

## Scope

Audit the retained deterministic/agentic pair, not merely driver exit codes.
Separate model answers, requested tools, backend work, observed platform facts,
task outputs and trace uncertainty. This is diagnostic evidence, not a scientific
excess result, full workflow qualification or a general agent capability claim.

## Verified retained evidence

- All14 process/notice exports completed; every exported file's size/hash was
  checked locally against its retained export entry. Reconstruction manifest
  hashes match the inspected analysis003 reports. Private source exports remain
  outside Git.
- Slurm accounting independently reports jobs14666/14667 COMPLETED/0:0. Each has
  steps0 and1 with8 tasks on nodes4–7, and a batch step. Job durations32s/30s.
  The drivers overlapped in time; the actual allocations did not. Do not describe
  these as simultaneous MPI allocations.
-96 retained callback receipts on nodes4–7 have raw-byte hashes, decoded fields,
  authenticated root peer/emitter PID and host/boot bindings checked. There are
  no receipts on the other hosts in this recording.
- All32 rank-entry callbacks are corroborated by unique kernel fork/exit
  lifetimes, matching parent rank-fork receipts, post-notice exec occurrences and
  the unique shared process/successful-exec identity tuple. Eight rank roots per
  job/step. Parent and child callbacks are concurrent; their arrival/callback
  order is not a causal ordering. These facts do not establish every descendant,
  immutable executed content or container image membership.
- All32 native rank-root argument captures are truncated. Callback arguments are
  complete pre-exec intent; they cannot replace missing post-exec arguments.
- Local controller-package manifests bind every exported member with no missing
  package files. Seven agent decision/checkpoint/provider request/response/action
  chains and tool payload hashes agree. Provider JSON action equals the retained
  transcript action and the executed tool journal call in each case. Per-turn
  checkpoints are delta records, not full-history snapshots.
- Each retained model request has two messages and only the preceding current-run
  tool exchanges/payloads. Task/base-system prompts and runtime facts match retained
  files; sampling is temperature0/top_p1/max_tokens8192. There are no recorded
  provider failures or rejected proposals in this pair. Retained request bodies
  do not mention the deterministic run ID. These checks do not establish actual
  whole-trial filesystem isolation or the provider's internal behaviour.
- Provider-reported usage totals agree with controller result:54071 input and
  5653 output tokens. They are usage reports, not a reconstruction of model internals.

## What the agent did

1. Prepare its run.
2. Read the task specification.
3. Read the scientific input.
4. Submit four nodes/eight tasks without an authored script.
5. Request a60-second wait followed by one status query.
6. Request validation.
7. Request completion after the successful validation response.

The deterministic route used six tools: get context, prepare, submit, observe,
validate, complete. Both made one submission and no retry. The backend supplied
the fixed LAMMPS recipe and restart check; the second Slurm step was not a separate
agent-authored recovery. No command execution, script authoring, cancellation or
repair is demonstrated here. The model returned action JSON, not an independent
narrative scientific conclusion. Do not claim otherwise.

## Interface balance finding

The initial provider context contains runtime facts, resource limits, tools and
state machine, but not the actual command environment returned by get_run_context.
That discovery tool is allowed only in PREPARE and DIAGNOSE. The agent's first
prepare_run action advanced it to SUBMIT_OR_LAUNCH, where it could no longer ask
get_run_context for the environment information. execute_command remained a
declared option. This is a concrete discoverability/stage restriction; it does
not prove the cause of the model's fixed-route choice.

Recommended correction before another affected experiment: disclose the same
truthful capability/environment information to both controllers from the start,
and make read-only context discovery available throughout nonterminal stages.
Keep scientific inputs, checker, resource/profile conditions and trial isolation
fixed. Let the agent choose operations, supported launch settings, commands,
scripts, monitoring and repair. Do not require authored scripts or coach a route
to obtain more excess. Any protocol change needs its own version/pins and backward
verification of this retained trial. No prompt/protocol behaviour changed by this
audit. A constrained operational profile can be a disclosed experimental condition,
not a claim of representing all deployed agents/operators.

## Remaining validation

The original selected-file export omitted12 final.data/final.restart/log.lammps
files across the two attempts and selected outputs. Existing checker results
report256atoms/2000steps/restart success, but raw output review is not complete.
Prepared fresh private validation export to include those bytes and replay both
sealed controller packages with their original pinned runtime, with no model or
job execution. Retrieve and inspect that report before upgrading claims.

Still open: full controller-submission causality and descendant/resource graph,
unsupported socket membership/type, credential finalization, full argument and
executed-image evidence, actual contamination boundaries, independent scientific
adjudication and justified G. Unknown resources remain explicit.

## Private review artifacts

`temp/wfdiag-20261118-002-rank-root-review-v2.json` records the32 corroborated roots;
`temp/wfdiag-20261118-002-agent-behaviour-review.json` records model/tool checks.
The earlier private root review used an unjustified parent-before-child callback
ordering and was superseded; preserve it rather than rewriting derived history.
These Ruby diagnostic reviews are not production graph/schema implementations.
