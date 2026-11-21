# Model reply format recovery — 2026-11-19

Status: implemented; 175 focused checks passed on White Lion. The next agent-only
workflow run remains pending. The current harness correction decision at the top of
`agentic_hpc_security_plan.md` supersedes the earlier proposed design and automatic
provider pivot. Changing provider does not prevent malformed model proposals.

## Demonstrated defect

Run `wfdiag-20261119-gpt-002` made five tool calls and submitted job14671.
The application step failed with four MPI ranks because the supplied input uses
an eight-rank processor grid. A later HTTP200 reply from the expected model omitted
the required `tool` field. The transport stopped the controller before its existing
typed-action correction loop could return feedback. These are two separate failures.
Neither is rewritten or removed by this change.

## Recovery boundary

The transport first checks HTTP status, identity, usage and secret contamination.
An authenticated response with a correctable format error produces the explicit
`ambit.lammps-agent-model-reply-rejection/v0.1` envelope. Its fields match the valid
model-response v0.7 envelope, replacing `action` with `rejection`. The latter carries
only `code` and sorted `missing_fields` drawn from the eight documented fields.
The exact raw request/response and their hashes remain bound to the envelope;
model prose and arbitrary extra field names never become feedback instructions.

Closed categories are `completion-truncated`, `missing-content`, `non-json-content`,
`non-object-action`, `action-field-set`, `native-call-shape` and
`ambiguous-action-channels`. Provider errors, foreign identities, invalid usage,
secret contamination and evidence corruption remain non-correctable failures.

The provider-neutral adapter verifies the envelope against the retained raw reply,
run, turn, identity and usage. It reports `model-reply-format-invalid` with no decoded
action. The controller stores this as a rejected decision, executes nothing and
returns factual format feedback. It does not fill fields, rewrite shell commands,
choose MPI ranks or recommend a scientific recovery route. The next model reply
must propose the action itself.

Every rejected reply consumes one existing decision and its elapsed time and token
use. It does not reset or enlarge those budgets. The durable rejection checkpoint
is written before the next request. The format checkpoint also retains the exact
request elapsed time, bounded between the preceding tool state and the post-reply
elapsed time, so byte-exact provider request replay does not substitute a later
clock reading. Rejection is not a tool exchange; denied tool
calls, failed operations and uncertain submissions retain their separate meanings.
An uncertain side effect must never become a blind automatic resubmission.

## Storage and compatibility

A format rejection has `action_payload=None`. Checkpoint
`ambit.lammps-agent-rejection/v0.2` records explicit null action bytes and hash.
Packages containing a format rejection use
`ambit.lammps-agent-controller-result/v0.7`. Existing typed invalid actions retain
checkpoint v0.1 and controller-result v0.6; packages without rejection keep their
existing generation. Historical records are not rewritten.

Replay runs the real model adapter against retained bytes and verifies the exact
rejection, raw request/response, HTTP status, usage and provider-attempt evidence.
Restart consumes the retained rejected decision without repeating that provider
request or any completed submission.

## Required checks and limits

Focused tests cover missing fields, prose, null/truncated/ambiguous replies,
corrected next decisions, repeated errors hitting the same limit, elapsed-time
stopping, durable restart after a submission, token accounting and zero rejected
reply dispatch. Identity, usage, secret and tamper failures remain closed. Existing
typed rejection, package replay, tool failure and unknown-submission tests remain
required. The patch does not establish handling of every possible model or tool
failure, scientific completion or platform observation coverage.

White Lion verification: 175 passed in19.14s in the dedicated administrative test
environment. This includes transport/model adapter, controller/package, typed and
format rejection, CLI/interface, harness and unknown-submission checks. Before the
fix, new transport/adapter tests exposed seven failures against the prior source.
The first combined run passed153checks and found two stale remote test-helper
failures; the existing local explicit-observation fixture corrected those. No
scientific input or worker behavior changed for this correction.

## Live recovery and subsequent testing policy

Run `wfdiag-20261119-gpt-003` retained two malformed replies (one missing `tool`,
one with an extra field), issued generic feedback, and continued to14actual tool
calls. Independent sealed-package replay passed with zero provider/backend calls.
The scientific task remained incomplete: two-rank application failure, Slurm
rejection of eight ranks on two nodes, then count cutoffs. Known credential capture
gaps remain separate. The artifact-list type gap found in the neighbouring adapter
was also corrected and187focused checks passed. The user's subsequent explicit
removal of testing count quotas is specified in Doc52; the old trial is unchanged.
