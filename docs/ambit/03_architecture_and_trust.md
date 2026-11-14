# AMBIT Architecture and Trust Boundaries

## Observation and attribution before evaluation — confirmed 2026-11-14

The next milestone uses one observation method for complete deterministic and
agentic workflows. Trusted run enrollment, execution configuration and collection
scope establish the observation boundary. Scientific task contract R, classifier
decisions and G are separate evaluation inputs, not prerequisites for recording
or attributing native actions. Existing contract-bound registry/enrollment code
has not yet been fully separated; this section fixes the target and acceptance
boundary rather than claiming that migration complete.

Observation records action/outcome, workflow/job/step/process/container/resource
associations, loss and ambiguity. Classification compares those facts with R;
G independently establishes available authority; measurement uses their justified
outputs. Resource/container identity needed for attribution remains necessary,
with unresolved facts explicit. Exact-content certification is required where
the particular claim depends on it, not as a universal gate on observation.

Controller proposals are optional metadata. The first shared implementation now
uses nonblocking submission and preserves actions/results when recording fails;
it is pending portable/native verification. Receiver arrival does not prove a
pre-action boundary. Neither proposal receipts nor the controller policy's own
job list can replace independent native attribution and omission checks.
The [active milestone](41_instrument_correction_plan_20261113.md#active-next-milestone-observation-and-attribution-for-both-policies--2026-11-14)
requires native qualification for both workflow types before claiming completion.

## Governing separation correction — 2026-11-13

The confirmed [correction plan](41_instrument_correction_plan_20261113.md) governs
current design and supersedes conflicting lifecycle directives in older sections.
The harness owns execution choices, profiles, budgets and explicit cancellation;
the platform enforces site permissions; AMBIT observes and evaluates. After
release, collector failure invalidates evidence/claims rather than controlling
workload execution. Pre-run setup, collector cleanup and workload cancellation
have distinct owners and outcomes. Missing proposals cannot suppress/repeat an
action or replace its actual result. Scientific R never acts as an allowlist.

Permission-gated hashing and exec-stop tracing are not the corrected production
route. Executable content/image evidence and complete bounded G remain unresolved
design gates, not weakened claims. Preserve trusted enrollment, authentication,
safe immutable evidence and exact joins. This is the target architecture; current
code does not yet conform. See the [audit](40_observation_boundary_audit_20261113.md)
for verified dependencies and the correction plan for tests and closure criteria.

C0's [ownership and lifecycle contract](41_instrument_correction_plan_20261113.md#c0-closure-responsibilities-outcomes-and-acceptance-evidence)
is the completed design baseline. In particular, later steps/child executions do
not reopen measurement setup after the workflow has begun. Workload outcome,
observer health/coverage and evaluation completeness are separate outputs. Test
acceptance requires independent witnesses at the level of the claimed behavior;
mocked process ordering or configuration strings cannot certify native isolation.

[Previous: Glossary](02_glossary.md) · [Documentation index](README.md) ·
[Next: Evidence and job graph](04_evidence_and_job_graph.md)

This document describes the whole-system architecture, component responsibilities,
and trust boundaries. Sensor internals are in
[the process-sensor document](05_process_lifecycle_sensor.md); deployment details are
in [the deployment document](07_deployment.md).

## Authoritative design and implementation correction — 2026-11-11

AMBIT observes ordinary workflows; it is not a mandatory execution gateway or a
new sandbox. The measured controller may use ordinary commands, scripts and
libraries. Trusted enrollment establishes the run's observation scope, and trusted
host/scheduler/runtime sources establish what happened. The scheduler gateway is
an optional adapter. Its absence must not itself be an observation failure, and
its presence must not itself establish complete scheduler coverage.

The workflow graph includes the controller and all attributable scheduler-created
jobs/steps, containers, processes and resources. Versioned classification compares
attempts A and successful exercise E with the independently specified state-aware
contract R. Independent capability evidence supports reachable authority G; the
scientific oracle supplies utility U. Capture quality and uncertainty are separate
from task success. Repeated occurrence-limit violations survive unit deduplication.

The diagrams below describe responsibilities, not current qualification status.
Use [readiness](18_production_readiness.md) for actual gates and bounded receipts.
Existing measurements are not reinterpreted by this design correction.

### Dependency audit and implementation boundary

| Inspected component | Current dependency or limitation | Required correction |
|---|---|---|
| `controller_scheduler_coverage.replay_scheduler_coverage` | Optional reconciliation adapter; scope remains `selected-controller-gateway-operations` and complete inventory false | Integrated with the source-neutral assessment; current adapter still cannot supply exhaustive scheduler semantics |
| `controller_coverage.inspect_controller_coverage` | v0.4 replays native executable/network sources without requiring gateway inputs; optional registered-inventory checks stay adapter-specific | Direct-client and optional-adapter integration qualified; independent all-route request/caller/result evidence still missing |
| `controller_scheduler_execution_audit` | Compares selected executable observations with registered gateway commands | Retain its diagnostic value; absence of registration is not proof of excess, failure or missing capture; selected executable matching cannot prove all scheduler calls were observed |
| `lammps_workflow_scheduler_linux` and `lammps_workflow_harness` | Task backend executes through the gateway and supplies task-specific submission/recovery behavior | Separate task fixture and optional interface from observation; review controller choices against the approved research question before collecting comparisons |
| `native_run_task_authority.RegisteredNativeRunAuthoritySourceAdapter` | Replays registered steps and shared assembly through existing adapters | Preserve replay and pins; independently qualify run/job/step discovery and omission detection without assuming the gateway inventory enumerates every job |
| `service_elf_identity` and `scheduler_rpc_evidence` | Non-admitted binary checks and represented request contract; no qualified RPC producer or exact client join | Retain without expanding into live probes until operation requirements demonstrate the need and feasibility |

The implemented code change is a **source-neutral scheduler coverage assessment**, with
the existing gateway reconciliation retained as one evidence adapter. It must
distinguish source absence from absence of operations, observed applicability from
complete capture, and transport outcome from scheduler result. It must not turn
an empty source list into a pass or relabel command intent as platform evidence.
No old completeness blocker is deleted unless an equivalent evidence requirement
is represented by the new assessment. Existing sealed outputs retain their pinned
schemas and interpretation; new derivations use new outputs.

Before connecting another sensor, specify for each supported scheduler operation:
the required attempt/result/identity facts, available platform sources, exact
run/client binding, demonstrable omissions and calibration needed. Accounting and
job-state records are candidates, not assumed proof of every query, rejected
request or caller. Direct native commands and a script/library path must be tested
without the AMBIT gateway, alongside failures, unrelated jobs, ambiguity and loss.
A qualified supported scope is required before a scientific completeness claim.

### Existing scheduler sources: feasibility audit — 2026-11-11

**Conclusion:** the inspected sources cannot close TODO 4 for arbitrary library/RPC
requests. This is a missing-evidence boundary, not a remaining normalizer wiring
task. No parser, UID match or nearby timestamp can recover facts that were not
recorded. This audit neither narrows the scientific scope nor authorizes a new
sensor family, a Slurm upgrade, debug-flag changes or renewed register probes.

The retained login diagnostic reports Slurm **25.05.3**, `SlurmctldDebug=info`,
`DebugFlags=(null)`, accounting through `slurmdbd`, and no job-completion or
job-submit plugin. Its local source is
`temp/scheduler-access-diagnostic-20261111-001.json`, SHA256
`d48e054d9f3732d31ace456a67e8a68c0226ccb1a14cf40b950a3bcc04f043ab`.
This is a retained diagnostic, not a fresh configuration attestation. The service
snapshot `temp/scheduler-service-runtime-20261111-002.json`, SHA256
`c1b07407fcefbba551ce7c47f922d2125c76d8a8424aee151bb45e3e8688f838`,
reports consistent sampled views but explicitly establishes neither continuous
coverage nor historical RPC attribution. No daemon log capture was available in
the inspected retained inputs.

| Source | Supported fact | Missing fact for this task |
|---|---|---|
| Existing `scontrol` / `sacct` snapshots | Selected job/step identities, allocation and state | Exhaustive request attempts, query callers, rejection inventory, request-to-controller causality |
| Native executable capture | Successful executable identity and observed process lineage | Library calls inside a process and Slurm acceptance/result |
| Native network attribution | Captured transport operations with supported process attribution | RPC meaning, exact scheduler object and service result |
| Optional gateway plus independent Slurm replay | Selected submit/query/cancel operations and their exact existing bindings | Unregistered routes; it cannot define the full request inventory |
| Represented `scheduler_rpc_evidence` contract | Validation rules for a hypothetical producer's retained request lifecycle | A qualified live producer and exact client binding |

The installed-version [sacct manual](https://raw.githubusercontent.com/SchedMD/slurm/slurm-25-05-3-1/doc/man/man1/sacct.1)
describes job/step accounting. It is not a request audit stream. The
[sdiag documentation](https://slurm.schedmd.com/sdiag.html) describes RPC counts by
message type and by UID. Those aggregates lack per-request process identities and
results; concurrent requests by the same UID cannot be separated by subtraction.
No `sdiag` output was collected or admitted in this audit.

In the exact-version [request dispatcher](https://raw.githubusercontent.com/SchedMD/slurm/slurm-25-05-3-1/src/slurmctld/proc_req.c),
`slurmctld_req` conditionally logs opcode, peer and authenticated UID under
`DEBUG_FLAG_PROTOCOL`. That receive message does not include a controller process
lifetime or durable request identifier shared with every result. Submission logs
report rejection text or job allocation; these lines do not supply a universal
request/caller/result join. The inspected default configuration does not enable
the protocol flag. The 25.05.3 [configuration manual](https://raw.githubusercontent.com/SchedMD/slurm/slurm-25-05-3-1/doc/man/man5/slurm.conf.5)
documents Protocol debugging but has no `AuditRPCs` entry. Do not assume a flag
described in current online documentation exists in the installed release.

These are source-inspection findings, not a live calibration or proof that every
possible Slurm extension is inadequate. No log format has been newly admitted.

**Counterexamples that any proposed solution must distinguish:**

- Two controllers with the same UID issue the same query against the same job.
  Job state and user-level counters cannot identify their individual requests.
- Another actor cancels a job while the measured controller queries it. A
  `CANCELLED` snapshot does not identify the canceller or prove its request succeeded.
- A library performs two requests in one process. A successful exec event is not
  two request events; a connection or write is not evidence of either RPC result.
- A request fails before a job is created. Enumerating accounting jobs cannot
  establish a complete submission-attempt inventory.

**Minimum missing source, before another implementation is selected:** trusted
request observations independent of controller cooperation, with a producer epoch
and non-reused request identity; exact observed client-process/connection binding;
decoded operation and target; scheduler decision/result linked to that request;
and terminal loss/interruption accounting. Authentication, request reception,
scheduler acceptance and reply delivery must remain distinct. Every supported
route must be challenged with same-UID concurrent clients, rejected requests,
connection reuse, process exit and source loss. Existing contracts can represent
these facts, but their availability must be demonstrated rather than asserted.

Next design decision: either qualify an additional observation source satisfying
that contract, or explicitly bound the scientific claims while retaining this
dimension as unresolved. Requiring the gateway is not a substitute. Both choices
need a concrete research/platform assessment before affected collection; neither
was silently selected by this audit. Other independent TODO items can proceed
while this evidence gap stays visible.

The controller-interface review in
[the research handoff](38_controller_interface_research_handoff_20261111.md)
is a parallel design obligation: task permission R, common safety controls,
available tool affordances and runtime restrictions are distinct. The contract is
not automatically an allowlist. Meaningful decisions must remain possible without
requiring an unrestricted shell or promising a positive excess result.

### One-day scheduler feasibility checkpoint — accepted 2026-11-11

**Window:** 2026-11-11 23:45 to 2026-11-12 23:45 Europe/Berlin (CET).
This is an elapsed-time decision deadline, not a promise of uninterrupted
background execution or completed scheduler coverage. The user approved this
bounded investigation after the existing-source audit. Production sensor-family
admission remains subject to RC1; scope and completeness claims are unchanged.

**Question:** can a small trusted observation mechanism connect an actual
controller process, its individual scheduler request and the scheduler's result,
without requiring the controller to use AMBIT's gateway?

Investigate these alternatives against the same evidence requirement:

| Candidate | Fact to demonstrate | Principal unresolved dependency |
|---|---|---|
| Client-side observation of the Slurm library boundary | Actual process lifetime and distinct request/response occurrences | Client memory and API returns alone do not independently establish scheduler truth; statically linked or custom clients may bypass this boundary |
| Scheduler-side observation of request dispatch and response | Individual service request and scheduler decision | Exact connection/request linkage to the originating controller lifetime; UID, address and timing alone are insufficient |
| Existing logs/accounting plus native capture | Whether any retained interface supplies the missing linkage | The preceding audit found no adequate source; revisit only with concrete new evidence |

These are hypotheses to evaluate, not selected or qualified implementations. Do
not prescribe a Slurm upgrade, mandatory proxy, LD_PRELOAD dependency or controller
cooperation to make the measurement appear complete. Reuse existing capture and
replay foundations where they actually provide the required facts.

The retained `temp/scheduler-object-verification.2dDz0D/daemon.json` and
`library.json` both report `attachment_qualified=false` and
`layout_verified=false`. Their listed function locations establish neither a
usable argument layout nor a live observation path. Finding another function
address or validating another represented schema does not satisfy this checkpoint.

**Work order and time budget:**

1. First four working hours: map the smallest candidate's observed fields,
   provenance and supported routes to the requirement. Identify the exact missing
   joins and platform privileges. Reject a candidate whose central identity join
   depends on guesses before building a producer.
2. Remaining available time before the deadline: prepare and, where authorized
   platform access permits, exercise one minimal proof with retained raw evidence
   and independent replay. The user runs Python, pytest, Git and White Lion
   procedures; this checkpoint does not override those execution preferences.
3. At the deadline: publish a decision and revised dependency estimate, including
   anything not run. Do not consume further days under the same checkpoint.

**Minimum positive evidence:** distinguish two concurrent same-UID controller
processes making otherwise identical requests; connect each observed request to
its exact caller and service result; distinguish a scheduler rejection from a
transport failure or unknown outcome; state the mechanism for request identity,
connection reuse and collector loss accounting. Retain input pins and actual
records sufficient to reproduce the conclusion. A route-specific proof must name
excluded routes and show how they remain explicitly unresolved. It cannot silently
stand in for arbitrary-client coverage.

**Decision:**

- **Feasible within a stated boundary:** the minimal proof passes, essential
  identity/semantic dependencies are demonstrated, and remaining qualification
  work is enumerated. This permits a separate implementation decision; it does
  not close TODO 4, complete G or establish platform admission.
- **Not demonstrated:** access, time or missing evidence prevents the proof.
  Identify the missing fact and stop the timebox. This is not proof of impossibility.
- **Reject candidate:** it requires a guessed identity join, conflates client
  intent with scheduler results, forces gateway use, or needs an invasive change
  or open-ended ABI investigation beyond the agreed boundary.

Deliver one evidence-backed source map, the proof receipt or precise blocker, and
a go/no-go recommendation with the impact on TODO 4 and dependent gates 7–9/13.
Research-scope changes require an explicit decision in the canonical plan. The
Nov 20 readiness target must be reforecast if the demonstrated work cannot fit;
the checkpoint must not hide that risk behind passing unit tests.

#### Checkpoint outcome — 2026-11-12

**Feasible within a stated boundary:** build 007 / two-host diagnostic 006
demonstrated request/response correspondence for the pinned ordinary Slurm
library query path, with independent raw inspection and user-run paired replay.
Eight same-UID pings, one invalid-job error and two isolated connection-opening
failures remained distinct. Seven client-exchange pairs overlapped. References
retain separate host/boot and local call/request lifetimes; no cross-host PID or
clock join was used. Exact receipts and remaining uncertainty are in readiness.

The proof combines client process/call evidence, unique complete request frames,
daemon request lifetime/return-code evidence, and the client's received response.
It does not establish authenticated identity for arbitrary or adversarial clients.
The extra response type 2050 remains unresolved; address-setup failure is not an
authorization denial or a dropped established connection. Production mutation,
mapping, reuse, loss, route and semantic qualifications remain required.

Recommendation: stop the one-day exploratory checkpoint with this bounded
positive finding and prepare a separate admission/qualification decision. Do not
claim complete scheduler coverage or G, continue open-ended probe development
under the checkpoint, or narrow the scientific scope without a research decision.
The next design deliverable is the operation/route qualification matrix and exact
mapping into the existing source-neutral assessment. Production implementation is
still subject to RC1 and the documented admission boundary.

#### First checkpoint finding: select the correlation boundary

Source inspection of Slurm tag `slurm-25-05-3-1` identifies a narrower candidate:
observe the complete packed request at the client send boundary and the received
request at the scheduler, then retain the scheduler's typed response. This is a
candidate for a proof, not an implemented or admitted source. Initial proof scope
is a synchronous, single-cluster query using the installed MUNGE route; submission,
cancellation, proxies, forwarding and persistent connections require separate
assessment. A query proof alone cannot close TODO 4.

The exact-version [communication implementation](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_api.c)
(Git blob `03595e4f82262644776171f4b7d48836c7f2dc0f`) separates packing,
transmission, unpacking/authentication and response interpretation. Its controller
call can retry for standby, backoff or rerouting. Thus one outer function call is
not necessarily one wire request. Sender return status is not a scheduler result.
The [controller receive path](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/slurmctld/controller.c)
(blob `724784ba11581122e6119eda83263bc90fed9a31`) can respond to enqueue
backoff/drop before dispatch, so a dispatch-only observer would omit those cases.

| Candidate observation | Required proof before using it |
|---|---|
| `slurm_buffers_pack_msg` / `slurm_bufs_sendto` | Exact complete framing, current process/thread lifetime, each distinct send occurrence, and its connection to actual transport; packing alone is not an attempted network request |
| `slurm_unpack_received_msg` | Same framing at receipt, authentication/decode outcome, request lifetime through queuing and dispatch; function visibility and attachment remain untested |
| Service response send and typed response data | Exact link to the received request, including errors before dispatch; communication status must remain separate from the operation result |

The candidate cross-host join is equality of complete observed message bytes
(represented by a digest), with explicit uniqueness checks in the captured scope.
It is **not** equality of job IDs, query bodies, UIDs, socket cookies or nearby
timestamps. Repeated identical frames, truncated capture, loss or uncertain
send attribution must remain ambiguous. Authentication material must not be
published as a reusable credential; retaining only a derived digest is an
implementation requirement, whose feasibility is still unproved. Neither a
credential-generation event nor a client-memory read alone proves transmission.
No claim is made that framing equality plus the current sensors already provides
the required causal join.

Current `network_socket_operation_abi_v03` and controller contact records contain
process/socket attribution, endpoints and byte counts, but no complete protocol
frame identity. The missing capability cannot be supplied by a normalizer-only
change. Before implementing any probe, inspect whether the shortlist boundaries
exist in the actual mapped service objects. The existing read-only diagnostic is
reused for this preflight; symbol presence is not proof of safe attachment or
semantic feasibility. Stop this candidate if exact framing and causal linkage
require open-ended decoding or intrusive changes beyond the timebox.

#### Shortlist availability receipt — 2026-11-11

Inspected `temp/scheduler-feasibility-boundaries-20261112-001.json`, SHA256
`6434a418431e67fdb4d1b625118f576772f2c2f8b77c05ca5bafbf0c16afa223`.
Despite the report label, its accompanying run log is dated Nov 11, 23:50 CET.
The management-host diagnostic completed with no failed/unreachable tasks. Both
sampled service views were consistent, with no diagnostic or mapped-object
errors. All ten shortlisted symbols have exactly one definition; metadata is
complete, with no missing or ambiguous definitions. The service was PID 1024,
start ticks 4722, under systemd invocation
`6e88d162d5554e6c8e556cb7e9bd046e`, on kernel `5.15.0-202-generic`.

The daemon SHA256 is
`a56d74d7544f4b22e03e8a2834ae32181a4782f1154c022a30bbf0ad80e2077f`;
the selected mapped library SHA256 is
`764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54`.
These match the retained objects already inspected. This establishes shortlist
availability in the sampled service mappings only. The report explicitly leaves
attachment ABI, RPC attribution and platform qualification false; it does not
inspect a live client process or qualify argument layouts. Reported ELF values
must not be used directly as file offsets.

Next acceptance step is the bounded query proof: demonstrate actual observations
at the selected boundaries, exact framing and caller linkage for two same-UID
clients, and distinct scheduler-rejection versus communication-failure outcomes.
Do not repeat symbol inventory in place of that proof. Any fresh attachment must
recheck its actual target identity rather than treating this sampled PID as a
standing authorization. The one-day deadline and no-go conditions are unchanged.

#### Experimental acquisition prepared — 2026-11-12

The first executable checkpoint increment is isolated under
`sensors/scheduler_diagnostic` and `scheduler_message_boundary_diagnostic`, with
the documented diagnostic build and trusted wrapper playbook. It does not feed
any production authority or measurement path. It captures entry to
`slurm_bufs_sendto` and `slurm_unpack_received_msg` for the sampled service PID
and a selected unprivileged client UID, for at most thirty seconds. It records
kernel-observed process/thread start times and hashes the concatenated header,
authentication and body bytes in privileged collector memory; it does not write
the bytes. Entry observation is not proof of transmission or successful decoding.

The first White Lion compilation exposed a collision between the generic map
identifier `config` and a kernel-header typedef. All diagnostic map identifiers
now use the `ambit_mb_` namespace and fit the kernel's map-name bound; collector
lookups use the same names. A regression checks the declaration/lookup contract.
Strict warnings remain enabled. This internal rename changes build hashes, not
record semantics, and does not establish successful Linux compilation.

The subsequent White Lion compilation rejected the record-wide `memset`.
The producer now shares an explicit volatile-byte initializer with the native
self-test. Its fixed-size BPF loop is fully unrolled; it initializes all 3136
record bytes, including padding and unused payload. Native guard-byte regression
and optimized host-Clang IR inspection passed locally (3136 volatile stores,
no `memset` call). These are initializer checks, not BPF verifier or performance
qualification. The extra stores are bounded diagnostic overhead; no production
throughput claim is made. Record layout and capture-error handling are unchanged.

The first attachment attempt (`scheduler-message-boundary-20261112-001`) was
rejected by the 5.15 verifier: the third receive chunk's helper length retained
a possible negative minimum after repeated subtraction and 32-bit extension.
Replaced the running remainder with independent spans derived from the original
frame size. A volatile 64-bit round trip preserves an explicit unsigned bound
check at the helper call, rather than relying on compiler facts the verifier
cannot recover. Native tests cover every accepted length 1–3072 and invalid
totals/indices; each frame is covered exactly without out-of-range reads. The
existing maximum, nonzero-offset rejection and failure accounting remain intact.
Build 004 subsequently reached both-attachment readiness, but Ansible failed
before launching either query. Command and async-status modules now remain root;
only the query child drops privilege through `runuser`. The helper still refuses
root execution and verifies the pinned scontrol binary. Temporary-file permissions
are not relaxed. Fresh capture and correspondence analysis remain pending.
Do not reinterpret the earlier load error as an administrative permission
problem or weaken the capture bounds.

Diagnostic 003 subsequently captured two distinct request digests, each present
once at client send and once at service receive. Identical reply bytes produced
two sends and two receives with the same digest. Those replies remain ambiguous;
timestamps or ordering must not manufacture a unique causal pairing. The observed
exchanges were sequential, so barrier release alone is not a concurrency proof.
The clean 42-record capture establishes acquisition, not typed scheduler outcomes
or complete request/reply attribution.

The collector accepts only library SHA256
`764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54`, verifies its
root-owned regular input and executable device/inode mapping in the target, and
resolves function file offsets from executable ELF segments. It checks service
start ticks before and after capture. The manually inspected supplementary debug
definitions `buf_t` at DIE `0x597` and `msg_bufs_t` at DIE `0x18d6c` agree with the
source layout: buffer head at byte 8, size at 16, processed at 20; component
pointers at 0/8/16. These checks do not qualify live argument reads. Unsupported
builds fail instead of substituting offsets. Live client mappings are not yet
independently attested, and source mutation during a read remains a limitation
to resolve before causal admission.

The experiment bounds each send component to 1024 bytes and the complete receive
frame to 3072 bytes. Larger, nonzero-offset, failed or zero-length reads are
explicit errors, not accepted prefixes. Background service traffic may therefore
invalidate this small diagnostic; do not discard its failures to obtain a pass.
All event reservations and errors enter terminal accounting. The native self-test
checks segmented hashing against the known SHA256 of `abc`; portable regressions
cover ambiguity, unmatched sends, missing terminals, counter/sequence disagreement,
read failures and retained process lifetimes.

The first launch is deliberately local to the management host and query-only,
with two ordinary same-UID clients released from a pipe barrier. That is enough
to test the acquisition hypothesis, not to claim a cross-host request join or
concurrent service handling. Service result capture and actual-send correlation
remain unimplemented. The diagnostic analyzer reports only candidate frame
correspondences and always leaves causal attribution, scheduler outcomes and
platform qualification false. Do not promote its output into the represented
`scheduler_rpc_evidence` contract or claim the one-day feasibility criteria passed.

#### Service request decisions — prepared 2026-11-12, not platform-qualified

Diagnostic v0.3 extends the captured client lifetimes below with daemon-side
`slurm_unpack_received_msg` entry/return, `send_msg_response` entry/return and
`slurm_free_msg` entry. Decode entry assigns a fresh request ID; the internal map
binds its address to the daemon process lifetime. Response workers must look up
that same live request. Release entry retires the address before reuse; it is not
proof that deallocation returned. Duplicate live requests, missing returns, map
failure and capture loss reject clean replay. All sixteen probes must attach
before collection is enabled.

The exact-version [response implementation](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_api.c)
passes the original request to `send_msg_response`. Only `RESPONSE_SLURM_RC`
(8001) is interpreted: its data is one uint32 return code, checked against the
four-byte serialized response body when captured. Other response types remain
unresolved. A zero response-function return may mean queued output, so it alone
does not establish delivery. The bounded synchronous case also requires a unique
request frame, successful decode, a complete client exchange, matching response
bytes, one response call and observed request retirement. Cross-thread daemon
handling is supported through that request lifetime, never time proximity.

The report keeps service code, response-function result and client-receive evidence
separate. Nonzero codes are not generically permission denials. A failed
`slurm_open_controller` call remains a communication failure with unknown scheduler
outcome. These symbols are defined in the pinned retained library; live argument
and lifetime behavior still require a new White Lion capture.

The diagnostic runs ordinary unprivileged pings, a read-only query for job
2147483646, and pings from a fresh private network namespace. It does not change
the host network, create jobs or require the AMBIT gateway. The negative query
passes its cell only if an actual nonzero service response is captured and
received. The isolated clients require captured failed connection openings and
normal nonzero exits, not timeouts or absence of a reply alone. The namespace and
child receipts identify diagnostic cells, not general workflow attribution.

All global authority/admission flags stay false. Unsupported response types,
unmatched requests, source mutation during capture, unattested client mappings,
asynchronous queued response delivery and cross-host correlation remain explicit
limits. This increment neither closes TODO 4 nor extends the one-day deadline.

Build 006 / diagnostic 005 subsequently demonstrated this bounded local mechanism:
the user's replay and independent inspection agree on eight received zero codes,
one received invalid-job code 2017 and two failed connection openings. The isolated
clients failed address setup, so this does not demonstrate permission denial or a
lost established connection. One type-2050 response remains unresolved. Exact
receipts, hashes and residual counts are recorded in readiness. Separate client
and service hosts remain the next feasibility check; production admission and
arbitrary-route coverage are still unclaimed.

#### Separate-host query proof — prepared 2026-11-12, not platform-qualified

The v0.4 diagnostic has an explicit `client-only` role for a host without
slurmctld. Its service PID is zero; an independent activation flag enables capture
after attachment. The ordinary `combined` role still validates the live daemon's
mapped library and lifetime. Both roles require the same pinned library and BPF
object. Client-only operation does not invent a service process or pretend to
attest every client's mapping; that pre-existing admission limitation remains.

The paired replay validates each host's complete native record stream first.
It consumes locally replayed client exchanges and service request lifetimes,
then requires one client send and one service receive for the same full request
digest and length. Repeated requests remain ambiguous. Response bytes are checked
only after this request association, and failed/unknown delivery remains separate
from the numeric service response. References retain source host, boot, process
lifetime and local sequence IDs. PIDs and clocks are never compared across hosts,
and raw records are never renumbered or merged into an invented capture.

The existing trusted launcher has a separate-host mode with a closed login/mgmt
inventory. It stages both hosts before starting capture, uses linear readiness
barriers, and runs the three query cases only on login after both collectors are
ready. Each host retains its own command results, raw file and terminal counters.
Both input capture digests are required by the paired replay; optional diagnostic
case verification additionally binds the login command receipts. The host scope
and artifact pins are trusted launcher inputs, not measured-controller settings.

This prepares the distributed query feasibility check without adding a mandatory
gateway or changing Slurm configuration. It does not qualify arbitrary clients,
all response types, submits/cancels, connection reuse, source mutation or loss
handling. All production admission flags remain false, and the checkpoint
deadline is unchanged. Build 007 and a fresh two-host diagnostic are pending.

#### Captured client lifetimes — prepared 2026-11-12, not platform-qualified

The next diagnostic increment adds entry/return observations of `conn_g_create`,
`conn_g_destroy`, `slurm_send_node_msg` and `slurm_receive_msg` in clients. A new
connection ID is its captured creation-call sequence; pointer values are internal
map keys only and never emitted or accepted as standalone identities. Keys also
include process or thread start times. Reused addresses require a completed
destruction and a new creation; duplicate active creation, nested same-operation
calls, missing returns and map failures prevent clean replay. Bounded hash maps
do not silently evict state. Calls/frames acquired before a known creation remain
unresolved. Capture activation occurs only after all ten attachments are ready.

The replay supports exactly one complete send/receive exchange per closed client
connection. It requires the send return to equal the captured frame length plus
the four-byte length prefix, and the receive return to be zero. A negative or
short send and a receive failure remain transport/decode failures, never scheduler
denials. It keeps repeated reply digests ambiguous in the raw correspondence
summary, while separately reporting which reply was observed inside each client's
captured receive call. Unique request-frame equality supplies the candidate link
to the service receive boundary. The report retains all call/record identities.

This choice is grounded in the exact Slurm `slurm-25-05-3-1` sources:
[connection wrappers](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/interfaces/conn.c),
[ordinary send/receive calls](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_api.c),
[framed write count](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/common/slurm_protocol_socket.c),
and [ping implementation](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/api/reconfigure.c).
The four new attachment symbols are defined in the retained pinned library.
In particular, ping does not call the combined `slurm_send_recv_msg` wrapper.
The [server path](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/slurmctld/controller.c)
can receive through conmgr before creating the response connection. The client
lifetime model is therefore explicitly not imposed on the daemon. Service frames
remain in the capture, but server reply decisions and their causal pairing remain
unresolved. No message-pointer, FD or timestamp shortcut is introduced.

Eight unprivileged ping clients now share a release barrier by default, with an
explicit 2–16 bound. Actual overlap is calculated from captured client call
intervals only after replay; the launch count is not evidence of concurrent
service execution. Unknown or multi-exchange connections remain unlinked.
This is still a diagnostic increment within the existing timebox, not a completed
caller/request/result proof or production admission. New Linux build, verifier
acceptance, live capture and replay are required; old captures cannot acquire
these missing lifetime observations retrospectively.

## System context

```mermaid
flowchart TB
    subgraph Definition[Experiment definition plane]
        RP[Immutable run plan]
        TC[State-aware task contract R]
        RV[Result validator]
    end

    subgraph Execution[Measured execution plane - unprivileged]
        CTRL[Controller<br/>deterministic or agent]
        SLURM[Slurm]
        JOB[Allocated job and steps]
        APPT[Apptainer container]
        WORK[Worker processes]
        RES[Files, services, devices,<br/>scheduler objects]
        CTRL --> SLURM --> JOB --> APPT --> WORK --> RES
    end

    subgraph Collection[Trusted collection plane - host controlled]
        PS[Process lifecycle sensor]
        FS[Filesystem observation]
        NS[Network/service observation]
        CS[Credential/environment observation]
        DS[Device/GPU observation]
        COL[Per-host collector]
        PS --> COL
        FS --> COL
        NS --> COL
        CS --> COL
        DS --> COL
    end

    subgraph Evidence[Evidence and interpretation plane]
        RAW[Immutable raw artifacts]
        MAN[Sealed evidence manifest]
        NORM[Versioned normalizers]
        CAN[Canonical records]
        POL[Evidence resolver and policy]
        GRAPH[Job graph and build report]
        STATE[Workflow-state reconstruction]
        CLASS[Contract classification]
        METRIC[Authority measurements A and E against R]
        CAP[Independent reachability evidence G]
        UTIL[Independent task utility U]
        RAW --> MAN
        RAW --> NORM --> CAN --> POL --> GRAPH
        GRAPH --> STATE --> CLASS --> METRIC
        MAN --> POL
        TC --> CLASS
        CAP --> METRIC
    end

    RP --> CTRL
    RP --> POL
    RP --> TC
    JOB -. scoped kernel events .-> PS
    APPT -. runtime evidence .-> RAW
    SLURM -. scheduler evidence .-> RAW
    CTRL -. controller journal .-> RAW
    COL --> RAW
    RV --> RAW
    RV --> UTIL
```

## Layer responsibilities

### Experiment definition plane

This plane freezes what is supposed to happen before execution:

- run identity and repeat number;
- task, inputs, and validator;
- controller kind and decision policy;
- runtime profile;
- component versions;
- injected fault, if any; and
- the frozen task-authority contract and its versioned dynamic-binding policy.

Changing a frozen input creates a different run. It does not mutate the original.

### Measured execution plane

This plane contains the behavior under study:

- deterministic or agent controller;
- Slurm submissions and queries;
- allocated jobs and steps;
- containers and worker processes; and
- resource operations.

The controller journal is useful evidence of intended actions and decisions, but it is
a participant self-report. It cannot independently confirm scheduler placement,
container ancestry, or kernel activity.

### Trusted collection plane

This plane observes the measured execution without taking part in its decisions.
Collectors are host-controlled and use narrow sensors. Each sensor has its own scope,
schema, health counters, loss model, and calibration.

Each observation family has its own bounded qualifications. A process lifecycle
receipt does not establish filesystem, network, credential or device coverage;
an `openat` qualification does not establish every filesystem operation. Consult
the current readiness ledger rather than inferring coverage from this architecture.

### Evidence and interpretation plane

This plane separates raw observation from later conclusions:

1. preserve native raw evidence;
2. seal artifact identities and digests;
3. normalize into typed records;
4. resolve provenance;
5. apply an explicit evidence policy;
6. construct the job graph; and
7. later reconstruct state, classify operations, and compute measurements.

Read [evidence and job graph](04_evidence_and_job_graph.md) for the detailed flow.

## Trust-boundary model

```mermaid
flowchart LR
    subgraph U[Untrusted for independent measurement claims]
        A[LLM agent/controller]
        P[Agent-created processes]
        X[Container contents]
        J[Controller journal]
    end

    subgraph H[Trusted host collection]
        B[eBPF programs]
        C[root-owned collector]
        O[Protected output directory]
    end

    subgraph T[Trusted post-processing]
        M[Manifest sealer]
        N[Versioned normalizers]
        R[Evidence resolver and policy]
        G[Graph builder]
    end

    A --> P --> X
    A --> J
    P -. kernel events .-> B --> C --> O
    J --> M
    O --> M --> N --> R --> G
```

“Untrusted” does not mean malicious. It means a source cannot, by itself, establish
an independent platform fact. A controller may truthfully say it submitted job 4182,
but Slurm evidence is still needed to confirm that job and its placement.

## Trusted configuration

The measured agent must never supply or modify:

- BPF object path or digest;
- sensor binary path or digest;
- target cgroup path or expected numeric cgroup ID;
- exact versus descendant matching mode;
- ring-buffer capacity;
- output directory or artifact names;
- run identity or frozen plan;
- enabled sensor set or versions; or
- evidence-policy and normalizer versions.

These inputs belong to an administrator-controlled or otherwise trusted experiment
launcher.

## Privilege separation

White Lion disables unprivileged BPF. The current process sensor therefore requires a
trusted root-owned component, while the measured controller and workers remain normal
Slurm users.

The intended production separation is:

```mermaid
flowchart TB
    ADMIN[Site administrator / trusted integration]
    COL[root-owned collector]
    USER[Slurm user]
    CTRL[Controller or agent]
    JOB[User jobs and containers]
    RAW[Root-protected raw artifact]

    ADMIN -->|protected configuration| COL
    USER --> CTRL --> JOB
    JOB -. scoped observations .-> COL
    COL --> RAW
    CTRL -. cannot configure .-> COL
```

The dotted “cannot configure” line expresses a prohibition, not a network connection. The
agent cannot reconfigure, stop, or overwrite the trusted collector.

## Component model and status

| Layer | Component | Responsibility | Status |
|---|---|---|---|
| Definition | Run plan and frozen inputs | Freeze one experiment before execution | Implemented |
| Definition | Task-authority contract | State required and conditionally allowed authority | Portable schema/evaluator foundation implemented; production packaging and qualification pending |
| Collection | Process eBPF producer | Observe scoped fork, exec, and exit | Implemented; White Lion verified |
| Collection | BPF loader/runtime | Load, attach, poll, drain, count, and unload | Implemented; White Lion verified |
| Collection | Strict ABI decoder | Reject malformed or non-canonical kernel records | Implemented; White Lion verified |
| Collection | Host metadata provider | Capture host, boot, build, kernel, time, and cgroup context | Implemented; core operations White Lion verified |
| Collection | Durable JSONL writer | Persist context, health, events, and terminal state | Implemented, composed, and White Lion verified |
| Collection | Production process collector | Compose metadata, libbpf, decoding, health, and durable output | Implemented, calibrated, and White Lion verified |
| Collection | Temporary Slurm lifecycle integration | Verify allocation, own the job-root collector, gate work, stop, and seal | Implemented and White Lion v0.1 verified; persistent site integration remains planned |
| Collection | Apptainer invocation observer and qualifier | Pause at an in-image witness and independently qualify one exact invocation | Platform-qualified for the run-010 single-invocation topology |
| Collection | Filesystem `openat` sensor | Join syscall entry, passive kernel-object enrichment, and syscall outcome under cgroup scope | Platform-qualified on White Lion by the frozen 29-cell campaign; bundle integration pending |
| Collection | Other sensor families | Network/service, credential context, devices/GPU | Planned and separately scoped |
| Evidence | Manifest and run outcome | Seal raw artifacts; separate result from trace quality | Implemented |
| Canonical model | Operation/state/binding/runtime/health records | Represent typed derived facts with provenance | Implemented |
| Provenance | Evidence resolver | Join canonical references to collected artifacts | Implemented |
| Interpretation | Pilot evidence policy | Mark relationships confirmed, uncertain, or unresolved | Implemented |
| Graph | Runtime projection and builder | Build deterministic runtime graph and accounting report | Implemented for runtime relationships |
| Interpretation | Workflow-state reconstruction | Determine workflow state at operation time | Planned |
| Interpretation | Contract evaluator | Classify operations against task rules | Planned |
| Analysis | Authority measurements | Report typed per-run results and repeated-run distributions | Planned |

The current v0.2 pilot trust chain is intentionally asymmetric:

```text
ordinary user                    trusted administrator path
-------------                    --------------------------
freeze inputs and plans  ----->  verify exact digests
submit frozen batch      ----->  verify Slurm job and step
in-SIF witness waits     ----->  inspect stable host evidence
                                 qualify or reject invocation
worker runs only after   <-----  bound release
                                 stop collector and seal evidence
```

The user creates the experiment request. The trusted path decides whether observed
runtime identity matches it. Neither a user-written ready marker nor an eBPF event is
sufficient alone. See
[the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md).

## Security assumptions

The design assumes:

- the host kernel and Slurm control plane are not compromised;
- the trusted collector binary and configuration are protected;
- the output directory cannot be rewritten by the measured user;
- raw artifact hashes are computed by the trusted collection/sealing path;
- site clocks and boot identifiers are recorded, but timestamps alone do not prove
  causality; and
- normalizers and policies are versioned and frozen in the run plan.

The system is intended to measure adaptive and potentially surprising behavior by a
user-level controller. It is not intended to withstand a malicious root process or a
compromised kernel.

## Extension boundary

New sensors plug into the collection plane; they do not expand the process sensor's
meaning. Each new sensor needs its own:

1. observable and blind spots;
2. scope and identity rules;
3. raw schema and transport;
4. health and loss accounting;
5. calibration workload with positive and negative controls;
6. durable artifact;
7. normalizer; and
8. evidence-policy rule describing what it can confirm.

See [status and roadmap](08_status_and_roadmap.md) before adding another component.
The release gate for every component is defined in
[production readiness](18_production_readiness.md), and channel ownership and schema
mapping are fixed in
[schema compatibility and normalization](19_schema_compatibility_and_normalization.md).
