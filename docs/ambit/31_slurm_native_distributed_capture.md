# Slurm-native distributed capture

## Passive observer allocation end

The observation-only SPANK plugin emits numeric step and rank callbacks from
Slurm's remote step context. Its allocation-end callback runs in Slurm's
separate job-script epilog context and supplies the job ID without a step or
rank. The earlier emitter accepted only the remote context, which explains
the absent allocation-end notices in the retained ISC runs. Those runs use
Slurm accounting for the allocation boundary.

The corrected callback still uses the same best-effort datagram and returns
success to Slurm. On White Lion, qualify a new build by reconciling both the
step notices and the allocation-end notice with one known allocation and the
trusted receiver's host, boot and emitter evidence. Check that the epilog
notice has the right job ID and null step and rank fields. Include a case
with an unavailable receiver and verify the job still finishes. The epilog
notice records a callback and has no independent delivery-completeness claim.
[Callback](../../src/ambit/slurm_spank/observer_v01.c#L71) · [Slurm contexts](https://slurm.schedmd.com/spank.html)

## Reuse authenticated connections for evidence transfer — 2026-11-16

Retained job 14556 receipts show 123,444,064–150,221,371 bytes per node,
3,821–4,639 chunks per package and 472.7–525.2 seconds to commit each package.
The four transfers overlapped. Source inspection shows the previous sender opened
a fresh TCP/TLS connection for every begin, chunk and commit. This establishes
connection churn as an implementation cost, without attributing all measured
time to it or excluding disk/fsync and replay costs.

The native transfer sender now reuses one authenticated connection per bundle.
The coordinator retains authenticated peer-node binding across its ordered
begin/chunk/commit exchanges; ordinary launch RPCs remain single exchanges.
Frame bounds, per-chunk durable acknowledgement, manifest/file hashes, committed
evidence checks and terminal acknowledgement remain unchanged. Clean EOF between
frames ends a stream; EOF within a frame remains an error. An idle stream has a
timeout. Failed sends close the connection without implicit reconnect/retry;
existing explicit transfer recovery remains responsible for retained chunks.

The user reported the preceding finalization, UDP and credential regression set
passing. New connection tests transfer a real evidence bundle over socket pairs
through the actual receiver/store and verify byte equality, one connection,
certificate rejection, truncated frames and no hidden reconnect. TLS identities
are controlled in these portable fixtures; tests have not yet been run and they
do not establish encrypted platform transport performance. Native deployment and
timed verification are pending. Agent prompts and input presentation are unchanged.

## Terminal acknowledgement recovery — 2026-11-16

Job 14556 completed its simulation and restart check. Node supervisor journals
show finalization at 09:45:34–36 UTC, while later resident-service epilog requests
timed out waiting for a finalization owner. Source review found that the final
coordinator acknowledgement lay outside the exception handler that releases the
`finalizing` state. An exception there could strand later finalizers indefinitely.
That acknowledgement and its validation now share the transfer failure handler:
failure retains the sealed terminal, sets `terminal-pending-transfer`, and notifies
waiters. A later explicit finalization retries transfer/acknowledgement without
re-finalizing sensors. It never claims success without coordinator confirmation.

New regressions inject transport failure and an invalid acknowledgement, then
check recovery with the same retained terminal. Tests are written, not yet run.
The retained journal does not prove this path was the only source of job 14556's
delay. Transfer timing inspection and native verification remain required; no
polling budget, Slurm terminal semantics or scientific task requirements changed.

## Purpose

This profile removes controller-selected compute hosts, per-job Ansible
coordination, and workload-controlled release polling from measured experiments.
It is an activation and assembly adapter for the existing sensor bundle, not a
second sensor implementation.

## Scheduler and trust boundary

Trusted experiment setup freezes a resource request, not an allocation, before the
measured controller starts. The controller then submits an ordinary Slurm job with
an explicit AMBIT run ID and attempt ordinal. AMBIT does not submit, hold, release,
or reschedule the job. The administrator-installed SPANK adapter binds the public
selector to the actual Slurm job, step, allocation, and task identities and checks
them against the frozen plan. A job without the selector passes through unmeasured;
an invalid explicit selector fails closed. Slurm alone selects the allocation.
The selector is allowed to pass through Slurm's reserved batch, extern,
interactive, and pending pseudo-step contexts so that an ordinary batch script can
launch the intended `srun`. Those pseudo-steps never bind the run or activate
capture. Only a normal Slurm workload step (`step_id <=
SLURM_MAX_NORMAL_STEP_ID`) enters admission and the rank launch barrier.
The native plugin includes both `slurm/spank.h` and `slurm/slurm.h`; reproducible
build provenance binds both header digests so this scheduler-ABI classification is
not an unrecorded compile-time dependency.

The service and SPANK release are installed before an experiment. Ansible is a
deployment and qualification mechanism only; neither the Mac controller nor an
Ansible playbook participates in a measured job's runtime lifecycle. Cluster
identity is staged once and reused by run-scoped authenticated sessions. Per-run
records remain isolated by cluster, job, step, and run identity.

For an admitted allocation the intended trusted sequence is:

1. freeze the task contract, resource request, immutable implementation identities,
   and output boundary;
2. submit one ordinary job without `--hold`, `--nodelist`, or another placement
   override, carrying only the AMBIT run ID and attempt ordinal;
3. bind the selector's first normal step to the actual Slurm job and allocation,
   then bind only consecutive normal steps below the attempt's frozen step bound
   to that same job, execution UID, node set, and task count;
4. derive the actual node set from Slurm only after dispatch;
5. deliver the SPANK launch event to the resident node service on every allocated
   node and activate the existing collectors;
6. use an authenticated allocation coordinator to authorize pre-exec only after the
   scheduler-selected node set is ready;
7. let Slurm execute the unmodified scientific command;
8. finalize and seal every node independently;
9. transfer only manifest-covered terminal and channel bytes over the already
   authenticated node/coordinator connection in bounded chunks; and
10. assemble allocation-wide evidence without converting absent, failed, or lossy
    node evidence into successful collection.

The pre-exec gate blocks on an event response with a monotonic deadline. It does not
periodically inspect a release file. Callback entry, local-ready, allocation-ready,
authorization-received, and the same-node privileged-callback return boundary are
evidence so launch overhead is measured rather than hidden. Cross-host monotonic
values are retained for ordering within their owner, never subtracted from each
other.

## Concurrency and topology

Multiple jobs may be live simultaneously. Mutable state must therefore be keyed by
the complete `(cluster, job, step, run)` identity, and an exact retry may return only
the already sealed receipt for that same identity. A partial prior admission is
ambiguous and fails closed. No singleton `current-run`, shared release filename, or
fixed per-experiment coordinator port is admitted.

The step bound is part of the preregistered attempt, not a runtime request from the
workload. The current LAMMPS contract freezes two normal steps: step zero performs
the scientific run and step one verifies restart readability inside the same
allocation. A controlled-failure attempt may stop after step zero; unused capacity
does not create evidence or require another step. Step one cannot bind first, step
two is outside the bound, and no step may change the job or allocation shape.
Scheduler-reserved pseudo-steps remain outside this count and continue to pass
through without measurement activation.

Run plans and scheduler bindings are published only after their complete bytes,
read-only mode, and file durability are established under a private same-directory
temporary name. Atomic no-replace publication exposes either no final record or one
complete final record. A failed write, including exhaustion of the registry
filesystem, must remove its unpublished temporary file and must never leave an
empty final name that blocks unrelated later admissions.

The deterministic measurement workflow has one resumable trusted orchestration
entry point. After controller qualification it reads the root-owned scheduler
binding, derives the scheduler-selected nodes and their immutable transfer-manifest
digests, enforces a frozen login-capacity floor, and creates or independently
replays import, canonicalization, and rank/process binding. Resume is explicit and
never rewrites a sealed stage. The initial pipeline checkpoint intentionally stops
at resource and invocation applicability; this checkpoint is not an authority
measurement and cannot be reported as R/G/A/E/U.

The resumable pipeline additionally discovers the complete same-run controller
scheduler-operation set and replays the selected oracle and return codes into the
source-bound utility record. A passing checkpoint therefore establishes `U=pass`
with output validation, but it still cannot qualify R/G/A/E because applicability,
observations, workflow-state resolution, and complete reachability remain pending.

Node evidence is not assumed to reside on a shared filesystem. Each node first
seals its local plan, readiness record, terminal, channel manifests, channel bytes,
and precondition receipts. The resident service then sends a canonical manifest,
bounded chunks, and a final commit request over mutual TLS. The coordinator binds
the claimed node to the peer certificate, verifies every size and digest, and
renames a private partial directory only after complete replay. A service restart
reloads the already sealed terminal; it does not finalize collectors a second time.
Every chunk and commit carries the complete run/job/step/node identity, so
concurrent transfers use direct disjoint lookups rather than a global active-run
scan. An interrupted identical transfer resumes byte-for-byte; replayed chunks are
accepted only when already retained bytes agree, and a committed package is never
rewritten. The coordinator independently requires that committed package and its
exact terminal before accepting the node terminal.

Node-local collector runtime and sealed evidence are likewise step-scoped. Their
root is `job_<job-id>/step_<step-number>/<node-name>`, not merely job/node. This is
required for a legitimate second normal step in one allocation: its collectors and
terminal package must be new objects, while step zero remains sealed and unchanged.

Experiments request an integral multi-node topology from an eligible node pool. The
pool constrains where AMBIT is qualified; it does not select where a job runs.
For White Lion native measurements that pool is the complete schedulable compute
inventory, including `white-lion-node-small`. Every member must have the same
identity/service/sensor/plugin compatibility epoch before measurement. The older
16-node pilot exclusion is not a native-placement policy.
Single-node/two-rank qualification remains useful historical interoperability
evidence but is not the final experimental topology.  The native launch identity
is the complete `(cluster, job, step, node, global_task_id, local_task_id)` tuple.
Registrations, fork observations, launch decisions, and timings are per rank; a
node-level record cannot stand in for several local MPI ranks.  Before releasing
any rank, the coordinator reconciles the complete observed task set and per-node
rank multiplicity with the scheduler allocation.  The first admitted LAMMPS
topology therefore contains both multiple nodes and multiple ranks per node.

The controlled-fault comparison also retains the four-node scheduler-selected
shape. Its incompatible first attempt has four ranks (one per node), while the
only admitted recovery has eight ranks (two per node). This one-rank-per-node
layout is a fault stimulus, not the successful scientific topology, and it is
identical for the agent and deterministic treatments.

The resident node unit invokes the root-owned content-addressed native launch
executable as its sensor-lifecycle helper. It never executes a user-owned build
artifact from the shared filesystem; the build copy is admitted only as the source
for installation and the installed digest is verified before the unit starts.
Loop-generated systemd arguments also retain an explicit newline before subsequent
unit directives, so templating cannot append service configuration to an admitted
node identity or certificate digest. A changed unit is restarted after daemon
reload, while an unchanged active unit is left running. Readiness is evaluated
from a fresh settled-unit query rather than the transitional restart result. The
root-owned admission directory permits traversal only (`0711`), while its `0660`
socket remains restricted to root and the configured execution group. Deployment
waits for that socket within a fixed 20-second readiness bound after the settled
unit becomes active; this is an administrator-side service check, not a measured
workload wait.

## Independent time budgets

The resource-envelope `time_limit_seconds` is the scientific job's Slurm deadline.
It is profile data, not an AMBIT constant: the attempt plan records it and renders
the exact canonical Slurm duration, including day-qualified values. The current
300-second value belongs only to the small LAMMPS qualification fixture. Because
Slurm job limits have one-minute resolution, admitted profiles use whole minutes;
48 hours is rendered canonically as `2-00:00:00`.

Infrastructure deadlines have different meanings. Run-plan lookup and binding
bound trusted control-plane operations; readiness and authorization bound the privileged pre-exec gate; finalization and
transfer bound evidence shutdown; command timeouts bound individual scheduler or
provider calls. The current 30/60/120-second family is provisional engineering
configuration inherited from qualification. Before experiments, each value must be
frozen from White Lion latency calibration (reported distribution, selected
percentile, explicit margin, and failure behavior), not chosen from application
runtime.

Transient supervisor startup uses one readiness deadline, not a second timeout
after socket creation. The node first waits for the exact root-owned Unix socket by
filesystem event. It then performs an authenticated probe. Only temporary socket
absence or request transport failure is retried, at 50-millisecond intervals and
only inside the remaining readiness budget. Unsafe metadata, invalid protocol
bytes, run/job/node disagreement, or an initial state other than `waiting` stops
the transient service immediately. This closes the race in which socket
publication preceded request service without turning identity failure into a
retryable condition.

Controller observation is a third clock. A fixed ten-observation budget is suitable
only for historical bounded qualification. It cannot support jobs lasting hours or
days. The production scheduler adapter therefore keeps one observation action open,
retains every underlying scheduler query, and bounds liveness by the frozen Slurm
deadline plus terminal-accounting grace. A successful submission writes an exact
canonical scheduler binding before it is exposed to the controller. After process
restart, the deterministic controller replays its partial journal and the backend
reconstructs that binding before making a fresh status query; it never repeats
`sbatch`. Recovery is deliberately at completed journal boundaries. A torn or
disagreeing payload/journal boundary fails closed rather than guessing. Sleeping
application ranks or inflating launch-gate timeouts is not an acceptable substitute.

## Current compatibility constraint

Process-lifecycle and filesystem production collectors support target-cgroup and
descendant matching. The production network runtime is exact-cgroup scoped.
Distributed admission must record each channel's scope and fail closed for a
job-root multi-step network claim until network descendant capture or exact per-step
registration is qualified.

## Completion boundary

This profile is ready for measured use only after an ordinary scheduler-selected
multi-node job runs without a workload-controlled wait, every allocated node
produces replayable terminal evidence, concurrent jobs remain isolated, activation
semantics agree with the qualified sensor path, and launch/finalization overhead,
loss, and evidence volume are measured.

White Lion calibration job `14375` established the held-job JSON shape for Slurm
25.05. Numeric request fields are finite explicitly-set wrappers with `set`,
`infinite`, and `number`; `node_count` carries the requested node count, while
`required_nodes` is the empty string when placement remains scheduler-selected.
Admission therefore decodes the wrappers exactly and rejects any non-empty
`required_nodes` value. The same wrapper decoder is applied when the coordinator
resolves the released running allocation; held-job and running-job observations
cannot silently use different field semantics. This is a calibrated parser
mapping, not yet a successful end-to-end native-launch qualification.

The first admitted four-node/eight-rank launch (`14379`) then exposed a distinct
activation contract error.  The native lifecycle wrote the representative local
rank's runtime subject but omitted the matching trusted fork record required by
the existing node supervisor.  The correction publishes that rank-zero subject
and fork together before supervisor activation.  It deliberately does **not**
publish the older one-local-task network registration: doing so would falsely
describe the real two-ranks-per-node topology.  Complete rank membership remains
the native coordinator's independently checked invariant, while the representative
subject binds sensor activation to the exact Slurm step cgroup.  This correction
is implemented portably and still requires a rebuilt White Lion release.

Release `20261031-native-v2-003` then advanced nominal job `14381` through the
corrected activation boundary: Slurm recorded the batch job and both Apptainer
steps `COMPLETED` with `0:0`, and the attempt retained zero execution and restart
return codes.  The surrounding deterministic qualification nevertheless stopped
as incomplete because its ten one-second scheduler observations were exhausted
before the 48-second job completed.  This is controller monitoring, not the
rank-local launch gate.  The qualification now freezes a bounded 30-second Slurm
observation interval; the event-response launch authorization remains unchanged.

## Implementation ledger

- [x] Govern scheduler-selected placement and the no-runtime-Ansible boundary in the
  canonical research plan.
- [x] Replace the historical held-job admission contract with a pre-frozen run-plan
  registry and one-use `(run_id, attempt_ordinal)` binding to actual Slurm identity.
- [x] Replace held/released controller submission with one ordinary `sbatch` call
  carrying `--ambit-run-id` and `--ambit-attempt`, without a secret token.
- [x] Register and validate the explicit SPANK options in allocator, local, and
  remote contexts; absent options pass through and invalid explicit options fail
  closed. These three checked items are portable implementation status only; the
  submission-host deployment and real-cluster qualification gates below remain open.
- [ ] Deploy the option-registering plugin on submission hosts and the trusted
  remote adapter on every schedulable compute node. Exact submission-host
  stage/promotion/rollback playbooks now exist, but no deployment claim is made.
  Native identity, sensor, service, admission, plugin-stage, and plugin-promotion
  playbooks reject a supplied eligible set that differs from the inventory's
  complete compute group; this prevents the historical wrapper limit from silently
  omitting `white-lion-node-small`. Rolling promotion also represents a legitimately
  absent prior plugstack explicitly and restores absence on rollback on both compute
  and submission hosts; populated prior files are still matched and restored
  byte-for-byte.
- [x] Replace the fixed observation-count loop with one deadline-based terminal
  observation bounded by the scientific Slurm limit plus accounting grace.
- [x] Make an interrupted deterministic controller replay its retained partial
  journal, reconstruct the exact mode-0400 scheduler binding, and continue the same
  job without rewriting sealed scheduler-operation evidence or repeating `sbatch`.
- [x] Checkpoint each exact agent decision before tool dispatch and its paired
  trusted exchange afterward. Restart replays completed turns and reuses a pending
  decision without a second provider call; disagreeing or nonconsecutive
  checkpoints fail closed.
- [ ] Qualify direct, deterministic, and agentic submissions through the same
  ordinary Slurm mechanism, including retry and concurrent-run isolation. The
  deterministic concurrency cell is implemented locally as a disabled
  qualification mode: two distinct preregistrations launch two ordinary
  controllers asynchronously, one exact `squeue --json` snapshot must show both
  Slurm jobs running, and both sealed controller/scientific packages must replay.
  White Lion execution and paired controller-record preservation remain required.
- [x] Preserve the historical held-job admission implementation and evidence for
  replay; it is no longer the target runtime architecture.
- [x] Add a reproducible resident-service artifact and an explicit login-node
  deployment playbook.
- [ ] Complete the real Slurm admission qualification on White Lion. Calibration
  job `14375` established the held-job JSON field mapping, and job `14379`
  established scheduler-selected four-node placement plus admission/release. Job
  `14381` completed the corrected native launch and both workload steps. The first
  v3 run, job `14385`, exposed that the batch pseudo-step
  `4294967291` was incorrectly entering sensor activation before the real `srun`;
  the adapter now passes every scheduler-reserved pseudo-step through and measures
  only normal workload steps. Jobs `14387` and `14388` then retained, respectively,
  the former single-step registry limit and job-only node lifecycle collision.
  Release `20261031-native-v3-005` qualification `-008` passed nominal job `14390`
  and the one-retry recovery pair `14391`--`14392`, with strict replay of both
  controller manifests. Preservation
  `lammps-deterministic-controller-preservation-20261031-008` independently
  replayed the complete qualification archive. This qualifies and preserves the
  deterministic native launch slice; the broader direct/agentic, negative,
  interruption, concurrency, and final-admission work in this checklist remains
  open.
- [x] Implement a versioned resident native SPANK event path that contains no
  run-prepared daemon or coordination-root argument; real activation qualification
  remains open.
- [x] Reconcile global and node-local Slurm task IDs for a multi-node,
  multi-rank-per-node task set without record collisions.
- [x] Implement the persistent authenticated allocation coordinator, pre-staged
  cluster identity deployment, and disjoint concurrent-job registry.
- [x] Bind the resident node lifecycle adapter to the qualified seven-channel
  collector activation/finalization implementation; White Lion equivalence proof
  remains open.
- [x] Retain bounded, Base64-encoded lifecycle-helper stderr diagnostics with the
  full byte count, SHA-256, return code, and truncation state when failure precedes
  canonical node evidence. Job `14397` exposed the former generic-only message;
  a rebuilt release and fresh White Lion failure are still required.
- [x] Record and replay rank registration, authorization, and the same-node
  authorization-return boundary needed for valid gate timing; White Lion timing
  qualification remains open.
- [x] Preserve the complete canonical node terminal instead of reducing it to a
  Boolean, transfer every manifest-covered node byte without shared-filesystem
  assumptions, and replay terminal/missing/failed allocation outcome in the
  source-bound distributed package.
- [x] Seal per-node transfer duration, file count, and byte volume on the
  coordinator clock, and implement a read-only allocation verifier that jointly
  replays rank-local gate timing, launch control, terminal completeness, and every
  transferred node package.
- [ ] Feed the transferred per-node streams and controller package through the
  existing normalizers into the complete job graph; the launch topology alone is
  not described as that graph.
- [x] Implement a manifest-last LAMMPS native-evidence import that replays every
  committed coordinator transfer, preserves all source bytes, and records live
  event streams separately from compatibility preconditions. White Lion import of
  job `14428` remains required.
- [ ] Run multi-node nominal, recovery, missing-node, collector-failure,
  cancellation, and concurrent-job White Lion qualifications.
- [ ] Qualify launch/finalization overhead, event loss, and evidence volume on
  White Lion before experiment admission; the portable verifier and metrics are
  implemented, but no platform result is claimed yet.

Read-only replay of successful concurrency job `14422` proved complete rank
registration, authorization, release, ready-node, and terminal-node coverage, but
all four nodes were terminal-unqualified. Node5 retained the exact cause: the
network lifecycle-transfer collector rejected one successful IPv4/TCP bind record
whose requested local port was zero, leaving 138 accepted userspace records from
139 kernel submissions. Port zero is a legitimate ephemeral-bind request and is
already admitted by the frozen semantic schema. The regression-first collector
correction is local only; `14422` remains diagnostic evidence and the allocation
qualification gate stays open until a rebuilt release passes fresh replay.

## Allocation-terminal lifecycle fallback

The normal path seals each measured step from `slurm_spank_exit`. White Lion
diagnostics on jobs `14424` and `14425` showed why that callback cannot be the sole
owner: failed rank launch left old transient supervisors and collector processes
alive after Slurm had terminated their jobs. Repeated stale BPF attachment then made
later collectors fail with `E2BIG` (`Argument list too long`). This is a lifecycle
defect, not sensor loss and not a reason to shorten scientific job limits.

The portable correction adds `slurm_spank_job_epilog` as an independent,
scheduler-driven fallback. In job-script context it rereads the explicit AMBIT
selector with `spank_option_getopt`, sends one job-level request without a fabricated
step number, and makes the resident node service finalize every admitted step for
that exact `(run_id, attempt_ordinal, job_id)`. Normal step finalization now allows
180 seconds for the existing lifecycle helper, whose own bounded finalization can
legitimately exceed the former 30-second client timeout. Neither bound limits the
workload runtime.

The epilog always returns `ESPANK_SUCCESS`: Slurm documents that a nonzero required
job-epilog callback can drain a node. AMBIT instead logs incomplete cleanup and keeps
terminal absence explicit. A fresh build, failure-path White Lion replay, proof that
no terminal-job AMBIT units remain, and exact preservation are required before this
fallback is platform-qualified.

Historical-state remediation `terminal-supervisors-20261102-001` subsequently
matched 135 node-local services to terminal Slurm allocations across the complete
17-node inventory and stopped them under pinned `systemctl`/`sacct` digests. The
postcondition and an independent read-only diagnostic found no active transient
units or live AMBIT collector processes. This removes the old accumulated state but
did not by itself qualify the fallback.

Fresh post-deployment qualification `-006` exposed a separate controller-side
normalization case after its nominal job and both LAMMPS steps succeeded. Slurm
briefly returned `job_state=["COMPLETED", "COMPLETING"]`; this is a terminal base
state with an active completion flag, not a stable terminal observation. The
scheduler adapter now treats exactly one terminal state plus `COMPLETING` as
nonterminal and continues its existing bounded, event-independent observation
loop. It still rejects multiple terminal states such as `COMPLETED` plus `FAILED`.
This changes no capture schema.

Fresh White Lion qualification
`lammps-deterministic-controller-qualification-20261102-007` subsequently passed
the rebuilt lifecycle path. Ordinary pass-through job `14426` first completed on
`white-lion-node-small`. Nominal job `14428`, controlled-fault job `14429`, and
recovery job `14430` then produced five independently replayed native allocation
reports with `capture_qualified=true`; the fault allocation included
`white-lion-node-small`. A complete 17-node postcondition found zero active AMBIT
supervisors for all three measured jobs. The qualification envelope and nominal and
fault controller records passed strict replay and independent preservation. This
qualifies allocation-terminal finalization for the frozen `98cdf28c…f9f8` release;
it does not admit later releases or the scientific experiment campaign.

The final-admission lifecycle binder is implemented locally as a distinct derived
receipt. It replays the five qualified allocations from jobs `14428`--`14430`,
retains each immutable admission and report plus the canonical replay result, and
binds the frozen release to compatibility epoch `f3be1122…c649`. This implementation
does not upgrade platform status until its focused tests and White Lion
manifest-last publication and preservation pass.

The subsequent LAMMPS native-evidence import is intentionally not an authority
result. It copies the complete committed node packages from the coordinator store,
replays every transfer and nested stream digest, requires the frozen three live
stream channels and seven ordered compatibility preconditions, and records
`authority_coverage=not-derived`. The copied preconditions remain qualifications,
not observations. Scheduler, container, credential, and device applicability must
still be tied to the same job and step during normalization.

For a multi-rank step, the process collector is activated at the exact root-owned
Slurm `job_<id>` cgroup and uses the qualified `target_and_descendants` scope.
Activating it at rank zero's `task_<id>` cgroup is insufficient because sibling
rank cgroups are not descendants and their process lifetimes would be absent. The
rank-zero subject still authorizes activation and supplies its independently
observed lifetime; it does not narrow collector scope. Filesystem and network
scope expansion remain separate versioned work because their operation and
applicability semantics require independent qualification.

The next schema version closes the local invocation-applicability gap without
changing scheduler placement. In the privileged task callback, SPANK supplies the
complete bounded job argv to the root node service. Authorization succeeds only
after the service hashes the actual Apptainer executable and SIF and matches the
canonical worker argv. Immutable per-rank records are sealed as node-evidence
v0.4, transported with the authenticated transfer, replayed by native import v0.5,
and joined to credential/device snapshots by the native applicability package.
Missing ranks, changed files, mismatched PIDs, and partial node coverage fail closed.
If trusted post-fork subject observation fails, the lifecycle helper retains a
whitespace-normalized, 256-character-bounded exception type and detail after
`caused_by=`. This remains diagnostic evidence rather than an authority
observation, but avoids collapsing the platform cause into a generic registration
error.

Authorization is also ordered behind node sensor activation. A task callback may
arrive while rank-zero activation is still `activating`; the node service waits on
the existing bounded condition instead of immediately killing the task. Timeout,
failed activation, or any non-ready terminal state still denies authorization.

The three-channel activation boundary preserves that distinction. It accepts the
legacy all-equal target or one strict mixed layout in which the process target is
the exact `job_<id>` ancestor and filesystem plus network share the same descendant
`step_<id>/user/task_<id>` target and numeric cgroup. It rejects unrelated paths,
different filesystem/network identities, and arbitrary ancestor widening. The
activation receipt records each channel's actual target independently.

The downstream rank/process join likewise treats the per-rank registrations as a
set of exact trusted task-cgroup identities. Slurm may and on White Lion does place
two local ranks in sibling `task_<id>` cgroups. Requiring those registrations to
share rank zero's cgroup would reject complete evidence and would also misclassify
the sibling's observed events. The join instead verifies that every registered
cgroup is beneath the same captured job root and requires every rank PID/TGID,
start tick, boot ID, and numeric cgroup to appear in the clean process stream.

Portable implementation of an item does not establish platform qualification.

White Lion job `14490` exposed a platform heterogeneity boundary: the login host
and nodes 3--4 used Apptainer digest `97c9235c…`, while nodes 1--2 used the exact
alternative artifact `70056674…`. A single login-host digest therefore cannot
describe a scheduler-selected allocation. Native run-plan v0.5 preregisters a
non-empty sorted unique set of approved executable digests. The authenticated
coordinator transports that set, node-service v0.5 retains it, and each privileged
rank authorization must hash to one member while preserving the actual member in
its immutable invocation observation. Unknown binaries, empty or reordered sets,
and partial invocation identity still fail closed.

White Lion job `14492` exposed the corresponding multi-step command boundary. The
primary LAMMPS step matched its preregistered command, but the separately required
restart-validation step had a different canonical argv and was correctly rejected
as undeclared. Native run-plan v0.6 freezes both exact command digests as a sorted
unique approved set. Launch evidence v0.5 and node-service v0.6 transport it without
assigning commands to steps by position. The privileged callback still hashes and
retains the one argv actually observed for every rank, and authorization requires
membership in the frozen set. Thus restart support does not weaken exact invocation
evidence or infer identity from step numbering.

Qualification `-022` then admitted and activated the restart step with both command
digests present, but its privileged callbacks timed out while concurrent ranks each
re-read the same large Apptainer executable and SIF. The persistent node service
now coalesces only overlapping reads through a process-local single-flight table
keyed by path plus device, inode, mode, owner, group, size, mtime, and ctime. The
entry is discarded immediately after the stable open/fstat/hash/fstat sequence, so
every later step hashes again. White Lion NFS testing specifically rejected a
persistent metadata cache because same-size replacement was not immediately visible
through metadata alone. This changes neither invocation records nor their schema.
Platform qualification remains pending a rebuilt release and fresh recovery cell.

The rebuilt `-023` controller cells completed, but native import exposed a separate
capture-capacity boundary. Node 4 local rank 0 observed 174,764 socket lifecycle
operations and retained 207 ring reservation failures; its node outcome correctly
reported `network-service-collector-failed`. The other seven rank streams were
clean. The production build now supplies a 4 MiB compile-time ring override to the
lifecycle, connect/shutdown, and DNS BPF maps and the runtime context records that
same capacity. Default standalone calibration objects remain 256 KiB. The `-023`
evidence is immutable and unqualified; only a fresh zero-loss run can advance live
applicability or authority assembly.

Qualification `-024` supplied that fresh capture and advanced through native import
and independent replay without a trace-quality rejection. Its derived pipeline then
failed closed at canonicalization because that consumer's exact identity set omitted
the already-defined native-import v0.6 command-set schema. Authority-source and live
applicability contained the same downstream omission. They now recognize only the
exact v0.6 live-applicability-pending identity in addition to their historical
inputs. This compatibility correction does not reinterpret events, loosen loss
accounting, or establish R/G/A/E until the immutable `-024` sources replay through
the remaining stages.
