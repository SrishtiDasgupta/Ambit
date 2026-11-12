# Scheduler observation: qualification after the feasibility checkpoint

## Scoped TODO 4 acceptance passed — 2026-11-12

The declared production integration and native owned-job lifecycle gate passed
on White Lion, including independent semantic replay and production coverage
replay. This completes the scoped engineering deliverable; TODO 5 is next.
Global scheduler inventory, all routes/topologies, cross-adapter graph union,
complete G and scientific admission are not established by this receipt. The
existing false completeness flags remain authoritative for those claims.

Run `controller-capture-qualification-20261112-native-lifecycle-001` submitted
job **14517**, queried it and requested cancellation with no gateway registrations.
The independent Slurm source replay passed and supplied the cancellation effect.
The final RPC acceptance matched 3/3 intended actions and retained one auxiliary
federation query, for four confirmed workflow-attributed requests. The shared
service capture also retains 69 observations not attributed to this workflow and
57 unknown outcomes; these are not 57 unresolved workflow actions.

| Evidence | SHA256 |
|---|---|
| Final qualification manifest | `e599fe38501f3e17cf1b38b5653d5adafe7a7771475f41ebfea20220ffd09e51` |
| RPC package manifest | `2b1b67eaa3bd68d3818651f523e3de2ac8cea0c310518244626febc2532cf9ea` |
| Production coverage manifest | `37c0eda042ac714b51d4189dd84d8a205891057d19b36672978f2f7ba16b2fff` |
| Client raw capture | `03014d5f5ee63f4c070f1910972a4240c26eedf8d65828eb14fabbb608077029` |
| Service raw capture | `3da87d989e2110507ddf2c55bdb6560dd3409389fb66a5f7b105c79320ec2633` |
| Complete runtime | `e076e5841ffa6c1bdba6669d8fd69806e5e77ee494fde64f4e1eef9c9374c09a` |
| Native collector | `a31b4bcc62885e400fd6e71c62a227eb20263cf2f4c5b983cd72db49d24bb43e` |
| BPF object | `10d2a39fc792d191ce53f022b79c97d48f06f86d76801f4a30a022055b76fd2d` |

The client/service terminals contain 40/1,024 events respectively, with zero
loss, read/write/tracking failures and pending calls/connections/requests. Maximum
observed frame length was 2,228 bytes: this run does not calibrate the entire
48 KiB bound or high-rate performance. Native request/reply pairs were 4003/4004
(allocated job 14517), 2049/2050 (federation), 2021/2004 (job 14517), and 5032/8001
(signal 9, exact selector 14517, returned code zero). Permissions remain unknown;
the signal reply alone does not establish terminal state.

The saved log reports no failed/unreachable tasks and 10m30s elapsed, including
the ten-minute capture window. The assistant inspected that report and the fetched
raw records with read-only tools; platform execution and Python replay were
performed by the user's qualification command. Reuse the prior direct/renamed/
no-client and registered-adapter receipts for their original qualified scopes.
The preparation notes below are historical instructions, not another rerun request.

## TODO 4 acceptance checklist — 2026-11-12

The stopping rule is a passed, independently replayed **declared scheduler
scope**, not another successful helper exit. Preserve the existing receipts
below. Do not rerun unchanged qualified cells. No universal Slurm coverage or G
claim follows from this checklist.

| Required check | Acceptance | Evidence / next action |
|---|---|---|
| Direct query, renamed client, no-client control | Native request/target/result and independent workflow lineage; empty control does not establish non-applicability | Existing `20261112-rpc-integration-001` receipt, reuse |
| Registered submit/query/cancel | Independent raw Slurm replay confirms the same job and lifecycle | Existing jobs 14515/14516 receipts, reuse |
| Non-gateway lifecycle | One owned job, one direct submission, job query and whole-job KILL request; zero gateway registrations; native requests independently attributed to the captured workflow | Passed for job 14517, receipt above |
| Request versus effect | Native cancellation acceptance remains separate from independently observed CANCELLED accounting and live/final job/step snapshots | Same new lifecycle; all polling attempts retained and replayed |
| Omission, duplication, wrong job, wrong actor, wrong order | Each fails the closed workload's acceptance; no action disappears from the denominator | New portable regression suite |
| Unknown outcomes and permissions | Unknown cannot become blocked/succeeded; ambiguous attribution cannot pass as confirmed | New suite plus existing RPC/raw-pair regressions |
| Loss, changed bytes and resealed derived output | No successful qualification manifest; independent replay rejects the changed source/result | Existing RPC tests, frame-bound regression and shared snapshot tests |
| Scope and inventory | All workflow-attributed activity is accounted for; foreign shared-service traffic remains separately counted; unsupported workflow activity blocks closure | Strict `require_rpc_actions`; global inventory flags remain false |

### Lifecycle prerequisite implementation (pre-qualification record)

The v0.7 producer and replay implement the specific limitations found in the
acceptance audit. At this preparation checkpoint they awaited platform qualification;
the scoped receipt above now supplies that qualification within its stated limits:

1. Requests 2021/2049 paired with replies 2004/2050 can establish
   `query-response-returned`. The serialized header's protocol, type and body
   length must agree with the native response; full-frame hashing and independent
   receive evidence establish delivery separately. This does not interpret the
   returned contents or establish a permission decision or terminal job state.
2. The declared acquisition bound is 16 KiB per outgoing segment and 48 KiB per
   complete frame. Every byte participates in the hash. Oversize/read/ring loss
   remains fatal to qualification; there is no truncated-frame success. The
   actual workload sizes, verifier acceptance and loss behavior require the new
   live gate. Fixed-size ring records increase capture cost; no performance claim
   is made from this capacity change.
3. Federation-information queries remain in the production observations and
   total attributed request count. They are separately counted auxiliary queries,
   never discarded to make the three intended commands appear exhaustive.
   Unsupported additional workflow activity still blocks acceptance.

Slurm's pinned [message declarations](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/msg_type.h),
[header serializer](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_pack.c)
and [service handlers](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/slurmctld/proc_req.c)
define these bounded interpretations. Old captures are replayed under their own
schema; they do not acquire a new live qualification retrospectively.

### Portable test command (run by the user)

```bash
python -m pytest -q \
  tests/ambit/test_controller_scheduler_native_lifecycle_qualification.py \
  tests/ambit/test_controller_scheduler_reconciliation_qualification.py \
  tests/ambit/test_controller_scheduler_rpc.py \
  tests/ambit/test_controller_scheduler_rpc_qualification.py \
  tests/ambit/test_scheduler_boundary_semantics.py \
  tests/ambit/test_scheduler_lifecycle_semantics.py \
  tests/ambit/test_scheduler_boundary_pair_diagnostic.py \
  tests/ambit/test_scheduler_boundary_connections.py \
  tests/ambit/test_scheduler_service_boundary_diagnostic.py \
  tests/ambit/test_scheduler_message_boundary_diagnostic.py \
  tests/ambit/test_scheduler_evidence_coverage.py \
  tests/ambit/test_controller_capture_qualification_ansible.py \
  tests/ambit/test_production_native_run_evidence_cli.py
```

After fixes and targeted tests pass, run `python -m pytest -q tests/ambit` before
the user commits/pushes/pulls and rebuilds the runtime/native collector. No
assistant-executed Python, pytest or Git is required.

### Prepared live procedure, after the prerequisites pass

Reuse `controller_scheduler_rpc_qualification_v01.yml`; do not create a second
staging/capture pipeline. A fresh input document selects `ambit_rpc_lifecycle:
true`, suite `scheduler`, scheduler route `direct`, the existing four pinned
Slurm command inputs, partition `batch`, fresh qualification/boundary IDs, and
the newly built runtime/collector hashes. This starts both RPC endpoints before
the trusted workflow launcher and waits for clean native terminal records.

The direct route runs the same bounded one-node, one-task, 128 MiB, four-minute
job used by reconciliation, with ordinary `scancel JOB_ID`. In the pinned
[client](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/scancel/scancel.c)
and [option routing](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/scancel/opt.c),
default cancellation selects the single-job RPC and defaults to KILL; explicitly
setting `--signal` first requests a broad job inventory. The qualifier checks the
actual decoded KILL request, rather than inferring it from these command options.
This freezes the engineering workload only, not the observer's allowed actions.
Its command results are intent/orchestration inputs only. The trusted
received phase journal binds each handoff; raw Slurm snapshots supply independent
state evidence; process and RPC captures supply caller/request attribution.
The gateway inventory must remain empty. There is no task-specific LAMMPS code.

Capture is bounded at 600 seconds, with independent bounded snapshot polling.
On failure, preserve the prefix and diagnostics; never republish it as success.
The intermediate status `native-lifecycle-captured-rpc-acceptance-pending` does
**not** close TODO 4. Closure needs the final RPC qualification, independent
replay and the checklist above. No changed evidence, unknown result, extra
unsupported workflow action or missing action may be waived to obtain a pass.

The observer's global `operation_inventory_complete` and full-workflow flags
remain false: this finite test establishes only its declared routes and workload.
If a research claim requires other routes, the remaining limitation stays visible
in the research plan and release gate; this test cannot silently narrow that claim.

---

Status: the bounded native RPC adapter, workflow lineage join and production
coverage integration passed the scoped v0.6 query qualification and v0.7 native
lifecycle qualification with independent replay on 2026-11-12. Existing v0.5 query
proof and selected submit/query/cancel reconciliation receipts remain valid only
for their demonstrated scope. Scoped TODO 4 implementation is complete; broader
inventory and release claims remain unestablished.
This is the execution breakdown of existing TODO 4 in
[production readiness](18_production_readiness.md), not another research workstream.

### Scoped integration receipt — 2026-11-12

Run `controller-capture-qualification-20261112-rpc-integration-001`, package
`/var/lib/ambit/qualification-evidence/controller-capture-qualification-20261112-rpc-integration-001-rpc`,
passed direct-query, renamed-query and no-client cells, including independent
RPC and production-coverage replay. Qualification manifest SHA256:
`f3868423e12d97234262d94d619bb0a6a34191ac78329ec64cb29c7074ae0a14`.

| Cell | RPC manifest SHA256 | Production coverage manifest SHA256 |
|---|---|---|
| direct-query | `e579160b940ca13d7f8d93c085ba7ee25ca72063ad8b6c261655a294a12fd3c2` | `509a2cb4b7ce0cdbdaef2809c36cac6da96310e2919d7580d71c9cab29e79895` |
| renamed-query | `ead702abcdb13ad960093a36a6073cef0c613946f65e1d032b6a820bc5dca572` | `4fed1b4bf661cdd936d6ff315f7564591ea65996a17a5c360ea7b669209b212e` |
| no-client | `f35e0f8b79acb0fa2b90faae23b6d5e3eee0f274e806cfe2cb7fac668b193278` | `db420eee47efe1e80b5e9875f0349b1f2f72e679ff30d4586c38c8f66d0e074c` |

Runtime SHA256 `1de73bb855ad31b2bd94a55a107fec5c7d1527e2f7c92b47901ea45eb3861f78`,
collector SHA256 `abd40b62588166dcdc036bce8b95e94de42df0cf100de4ed5cd37dca69a69c7f`,
BPF SHA256 `204eea1b1455bedf4aa8b1aa06ec3d547d5d714beb243790fe10785b74085db6`.
Both native terminals are clean. Two observations are attributed to each query
workflow and zero to no-client. The shared capture retains 21 unknown outcomes;
this is not a per-workflow action count. Do not erase those observations or treat
the receipt as complete inventory, submit/signal RPC qualification or G evidence.
The instructions below document the completed procedure, not a request to rerun it.

## Scope audit and stopping point — 2026-11-12

The user requested an audit before further scheduler engineering, then explicitly
requested completing the needed production integration and scoped qualification.
That bounded integration is the current task; a universal RPC campaign is not.
The scoped TODO 4 integration is now qualified. Moving on does not change
scientific scope or admit incomplete evidence; broader completeness remains a
graph/release dependency.

### What is already sufficient for its stated claim

- Registered submit/query/cancel reconciliation passed for job 14515, and the
  source-neutral optional-adapter integration passed for job 14516. The retained
  logs report three confirmed operations and independent Slurm source replay.
  Do not repeat these unchanged paths merely to obtain another qualification.
- Direct/renamed client supporting capture and the no-client control passed
  without requiring gateway inputs. They establish supporting execution/network
  facts, not every scheduler request or result.
- Diagnostic 007 establishes the bounded native ping/single-job query fields and
  cross-host correspondence. It does not establish workflow-level attribution.

At the initial scope audit, `LammpsWorkflowSchedulerLinux._scheduler` routed the backend's
submit, observe and cancel methods through its optional adapter. That establishes
the implemented path, not impossibility of other workflow access. It neither
justifies mandatory gateway use nor proves exhaustive inventory. Separately,
`assess_scheduler_evidence` then accepted native exec/network facts and the
selected adapter only. The implemented RPC integration below retains false
complete-inventory/admission flags; its query-only platform gate has passed.

### Exactly three remaining deliverables

1. **A fixed coverage declaration.** Enumerate operation/target/result semantics,
   platform versions and execution routes required by the claim. Reuse existing
   admitted sources where sufficient. Distinguish normal query replies, failed
   requests and cancellation acceptance from terminal job state. Do not treat
   every Slurm message as a new requirement, or exclude a route merely because it
   was inconvenient or absent from one run. Unsupported access that can invalidate
   the claimed inventory remains a blocker, not an inferred absence.
2. **Production attribution and integration for that declaration.** An admitted
   source must independently bind requests to the enrolled workflow and retain
   attempts, results, unknowns, duplicate/omission accounting and loss through the
   existing assessment/graph path. Caller PID/UID, helper intent and matching reply
   bytes alone are insufficient. Diagnostic v0.5 cannot be admitted by toggling a
   completeness boolean. Which source supplies each fact is an implementation
   choice; the required fact is fixed.
3. **Only the missing qualification cases.** Reuse the existing receipts for
   unchanged paths. A newly admitted source still needs actual submit/query/cancel
   and relevant failure/ambiguity/loss evidence for its declared scope, including
   a non-gateway path. Test an owned job where state change is needed. Do not
   require a second implementation of already proven facts. Conversely, the
   selected-adapter proof cannot qualify new RPC code by association.

Closure means those three deliverables have scoped replayable receipts. It does
not mean support for every Slurm release, RPC, topology or administration command,
nor a new cluster-protection system. A scientific decision to narrow a claim
requires an explicit plan amendment; this audit makes no such decision.

There is no defensible percentage or duration from the existing diagnostic count:
production attribution/integration is real remaining implementation work. This is
not reduced to one final live test. Keep the remainder visible for TODOs 7–9/13,
but it does not prevent independent progress on TODOs 5, 10 or 12. In particular,
G remains TODO 8 and must not be inferred from this operation inventory.

## Starting evidence

### Production integration scope and next gate

The new adapter covers captured requests through the exact pinned Slurm 25.05.3
library on two x86-64 hosts. It binds a client request to the enrolled workflow
only after clean process replay establishes ancestry, task lifetime and absence
of PID reuse, with matching host, boot and native target cgroup. It requires the
client RPC capture to span the enrolled execution. No UID, executable name,
gateway registration or reply timing is used as a substitute for ancestry.

| Fact | Source and limit |
|---|---|
| Selected submit/query/cancel and independent job evidence | Existing qualified optional-adapter reconciliation; unchanged receipt reused. |
| Native query/submit/signal type and selected targets/results | Pinned decoded RPC fields; v0.6 query attribution passed. Native submit/signal lifecycle remains pending. Signal acceptance is not cancellation completion. |
| Workflow attribution | New independently replayed process lineage plus native boot-time/cgroup event; exact target cgroup only. |
| Unknown/unsupported/unmatched evidence | Retained explicitly, including local sends without remote correspondence and transport failure annotations. |
| Complete scheduler inventory and cross-adapter union | Not established. Other libraries/protocols, bulk/admin routes, persistent/multiple exchanges and frames beyond the existing bounded capture remain unsupported; no absence inference. |

The implementation adds `attribute-scheduler-rpc` and `verify-scheduler-rpc` to
`controller_capture_cli`. `coverage` and `require-coverage` accept an optional
`--scheduler-rpc DIRECTORY MANIFEST_SHA256 RUNTIME_SHA256`. The adapter does not
make `require-coverage` succeed while other completeness gates remain open.

The next platform gate is
`deploy/ansible/controller_scheduler_rpc_qualification_v01.yml`: five-minute
bounded captures on login and management hosts start before the existing enrolled
direct/renamed/no-client harness. The direct and renamed cases query the declared
nonexistent job `2147483646`; acceptance requires native type 2021, protocol 11008,
exact target, observed reply code 2017, matching workflow lineage and delivery.
No-client establishes no attributed observed request, never non-applicability.
Every RPC package and its production coverage package independently replay.
An ended-too-early capture fails, even if some queries were observed.

This gate qualifies the new query attribution connection only. It is not a new
submission experiment or proof of all scheduler routes. Actual admission for a
scientific full-inventory claim still requires sufficient evidence for that claim;
the existing `operation_inventory_complete=false` is intentional, not a completed
gate disguised as a limitation.

User-run regression gate from the repository:

```bash
python -m pytest -q \
  tests/ambit/test_controller_scheduler_rpc.py \
  tests/ambit/test_controller_scheduler_rpc_qualification.py \
  tests/ambit/test_scheduler_boundary_semantics.py \
  tests/ambit/test_scheduler_boundary_pair_diagnostic.py \
  tests/ambit/test_scheduler_service_boundary_diagnostic.py \
  tests/ambit/test_scheduler_boundary_connections.py \
  tests/ambit/test_scheduler_message_boundary_diagnostic.py \
  tests/ambit/test_scheduler_evidence_coverage.py \
  tests/ambit/test_controller_coverage.py \
  tests/ambit/test_controller_scheduler_execution_qualification.py \
  tests/ambit/test_controller_scheduler_reconciliation_qualification.py
```

After commit/push and White Lion pull, rebuild both artifacts there:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_scheduler_message_boundary_diagnostic_v01.sh 20261112-production-integration-001
./scripts/prepare_production_seven_channel_v01.sh 20261112-scheduler-rpc-integration-001
```

The local input template is
`temp/controller-scheduler-rpc-integration-20261112-001.json`. Replace its four
`REPLACE_...` digests with the printed collector/BPF/runtime/provenance hashes.
All unchanged capture-profile pins come from the retained source-neutral input;
the new run and build identities are fresh. Execute only after tests/builds pass:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-mgmt \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_scheduler_rpc_qualification_v01.yml \
  -e @temp/controller-scheduler-rpc-integration-20261112-001.json \
  > temp/controller-scheduler-rpc-integration-20261112-001.log 2>&1
printf 'qualification_rc=%s\n' "$?"
```

The template and runtime outputs are private operational files, not release
sources. Preserve a failed run and select fresh IDs for another acquisition.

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

### Historical v0.5 verification boundary

Completed: build `20261112-operation-semantics-001`, diagnostic 007 and paired
replay demonstrate native ping and single-job query fields. The independent
inspection matches all ten retained requests; readiness contains the source pins.
The next qualification must exercise submission and signals against a job created
by that qualification and independently corroborate its scheduler state. The
existing query helper does not implement those cells. Keep this separate from
production admission and from experimental workflows.

The earlier v0.5 query campaign exercised request types 1008/2021, not submission
or signals. Its frame limit was 3072 bytes overall / 1024 per outgoing segment.
The current v0.7 bounds and next live procedure are specified in the acceptance
checklist above; follow that procedure rather than repeating the historical
diagnostic campaign. Never point a signal test at an unrelated job.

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
