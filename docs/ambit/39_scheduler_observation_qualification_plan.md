# Scheduler observation: qualification after the feasibility checkpoint

Status: bounded request/response semantics implemented; Linux build and the v0.5
query-field check demonstrated on White Lion with independent replay. Submission,
signal and broader production qualification remain pending. Remaining criteria are
planned, not implemented or platform-qualified coverage.
This is the execution breakdown of existing TODO 4 in
[production readiness](18_production_readiness.md), not another research workstream.

## Starting evidence

Build 007 / diagnostic 006 demonstrated nine two-host query request/response links
for pinned Slurm objects: eight zero codes and one code 2017. A type-2050 response
remains unsupported. Two isolated clients failed connection opening. Those failures
do not demonstrate permission denial or a dropped established connection. The
one-day exploratory checkpoint is complete; its proof is not production admission.

## Implementation and acceptance order

| Block | Required implementation and evidence | Closure condition |
|---|---|---|
| 1. Operation semantics | Capture native request type, protocol version and operation-specific target/result fields for the admitted query, submit and cancel routes. Bind each interpretation to the exact implementation and raw request lifecycle. | Positive and negative platform cases independently corroborate the typed operation and result. Unsupported types remain unknown. Command names and helper intent cannot supply missing semantics. |
| 2. Identity and failure qualification | Validate process/object lifetimes, connection/request reuse, concurrent identical requests, interruption, mutation and collector loss for the declared routes. Include ordinary commands and direct library clients without mandatory gateway routing. | Each supported join has native identity evidence; ambiguous joins and lost records prevent affected completeness claims. Qualification states which routes and versions were exercised and what remains unsupported. |
| 3. Integration | Normalize admitted observations into the existing operation/graph model and source-neutral scheduler coverage assessment. Bind the workflow actor independently; retain raw references, attempt/result/delivery distinctions and uncertainty. | Integrated replay challenges omission, duplication, foreign-run substitution and changed inputs. Coverage follows evidence and declared scope, never a caller-supplied completeness flag. |

Block 1 now has a bounded v0.5 producer/replay implementation and regression tests.
Native builds and live qualification remain user-executed, with fresh evidence
destinations and exact pins. This does not complete block 1's route matrix or
blocks 2–3. No production graph or contract mapping is admitted by this change.

## Implemented v0.5 boundary — 2026-11-12

The existing decode-return probe reads the native message type and protocol
version after successful unpacking. It reads selected target fields only for
protocol `11008` (25.05) in the exact pinned library. Other request types/versions
remain represented and unresolved. No new probe or production sensor family is
introduced. Decoded metadata is a service-side observation; it does not establish
authentication, dispatch, immutable process memory or complete route coverage.

| Native request | Captured meaning and limits |
|---|---|
| 1008, ping | Query of the observed scheduler service. |
| 2021, single-job query | Numeric job selector; this alone is not a globally bound job identity. |
| 4003, batch submission | Submission to the scheduler service. Scripts, environment and resource options are not decoded here; the request-frame digest remains the source reference. |
| 5032 / 5005, job / step signal | Preserve selector bytes, sibling selector, numeric job/step/heterogeneous component, SLUID, signal and flags. These requests are reported as `scheduler.signal`, not automatically as cancellation or completed termination. |

Selector capture is bounded to 63 retained bytes per string, encoded as hex.
A full buffer is conservatively marked possibly truncated, including the exact
boundary case. Truncation prevents a resolved operation outcome. This avoids
silently treating a prefix as the requested target. Bulk requests (5040), other
queries, heterogeneous submissions and other protocols remain unsupported.

Response 8001 retains its numeric result without equating nonzero with permission
denial. Response 4004 retains job ID, step ID and error code and checks these
against the serialized body where available. A returned job ID can accompany a
scheduling warning; a generic zero code without a job ID cannot establish accepted
submission. Client receipt, service result and eventual job state remain separate.
Other response types remain unknown rather than disappearing from the report.

Replay emits `operation_observations` for every tracked request, including failed
decodes, missing/non-unique responses and unsupported semantics. The paired replay
adds host/boot/process identities only for unique validated request-frame joins.
Unjoined service observations remain present. Workflow attribution and all global
production-admission flags remain unresolved/false. The earlier `service_responses`
list remains the narrow return-code diagnostic, not a universal operation inventory.

### Source and layout basis

Library SHA256: `764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54`.
The retained supplementary DWARF and Slurm tag `slurm-25-05-3-1` agree on message
data/type/protocol offsets `0xc0/0xe0/0xe2`; the signal request embeds its step
structure at offset 24. That structure starts with an eight-byte SLUID, followed
by job ID, heterogeneous component and step ID at offsets 8/12/16. Native static
assertions cover these layouts; no kernel CO-RE claim applies to userspace fields.

Primary source references: [message numbers](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/msg_type.h),
[message layout](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_defs.h),
[step and submission structures](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/slurm/slurm.h),
[unpack/response lifecycle](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_api.c),
[response serialization](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_pack.c),
and [service submission handling](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/slurmctld/proc_req.c).

### Next verification

Completed: build `20261112-operation-semantics-001`, diagnostic 007 and paired
replay demonstrate native ping and single-job query fields. The independent
inspection matches all ten retained requests; readiness contains the source pins.
The next qualification must exercise submission and signals against a job created
by that qualification and independently corroborate its scheduler state. The
existing query helper does not implement those cells. Keep this separate from
production admission and from experimental workflows.

For subsequent code changes, run the five scheduler-boundary test modules, then build the native collector on
White Lion with a fresh build label. The build self-test exercises decoded metadata
and serialized submission fields. Re-run the existing bounded query qualification
with new pins and a fresh run ID first. It checks request types 1008/2021 and the
single-job selector against retained evidence; it does not exercise submission or
signals. Those require separate owned-job positive/negative qualification before
the operation/route matrix can close. Never point a signal test at an unrelated job.

The existing diagnostic frame limit (3072 bytes overall; 1024 per outgoing segment)
is unchanged. Larger batch descriptions or query replies can fail capture; this
increment does not establish general message-size coverage. That limitation and
the pinned userspace layouts must be addressed explicitly in route qualification.

## Outcome rules

- A failed connection does not establish a service refusal or authorization denial.
- A service decision and its delivery to the client are separate observations.
- Accepted submission requires an evidenced job identity before graph binding.
- Accepted cancellation does not prove that the job has stopped; terminal state
  needs independent scheduler evidence.
- Unknown response types, missing targets and ambiguous attribution remain explicit.
- Executed operations do not establish reachable authority G. TODO 8 still needs
  independent evidence, including actions the workflow did not exercise.

## Scope and stop conditions

Use the existing admitted platform and task-relevant scheduler operations. No new
workload, mandatory gateway, cluster-protection product or universal Slurm claim is
introduced. The represented RPC schema is not a live producer: authentication,
dispatch and other fields must not be synthesized where capture provides no proof.

If a required operation or route cannot be justified, record the specific blocker
and its dependency on TODOs 7–9/13. Reforecast the readiness target rather than
extending an exploratory checkpoint or weakening acceptance criteria silently.
The existing Nov 20 target remains a planning target, not a duration guarantee.
Independent work on concurrent replay and operational readiness remains tracked
under TODOs 10 and 12; this plan does not authorize the deferred oracle redesign.
