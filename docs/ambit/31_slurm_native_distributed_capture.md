# Slurm-native distributed capture

## Purpose

This profile removes controller-selected compute hosts, per-job Ansible
coordination, and workload-controlled release polling from measured experiments.
It is an activation and assembly adapter for the existing sensor bundle, not a
second sensor implementation.

## Scheduler and trust boundary

The measured controller freezes a resource request, not an allocation. It submits
the job with Slurm's user hold and sends the exact job ID, attempt-plan digest, and
resource envelope to a resident root-owned admission service. The service verifies
the held job through pinned `scontrol`, seals a write-once admission record, stamps a
digest-bound Slurm administrator marker, and releases the job. It never supplies a
node list. Slurm alone selects the allocation.

The service and SPANK release are installed before an experiment. Ansible is a
deployment and qualification mechanism only; neither the Mac controller nor an
Ansible playbook participates in a measured job's runtime lifecycle. Cluster
identity is staged once and reused by run-scoped authenticated sessions. Per-run
records remain isolated by cluster, job, step, and run identity.

For an admitted allocation the intended trusted sequence is:

1. freeze the task contract, resource request, immutable implementation identities,
   and output boundary;
2. submit one held job without `--nodelist` or another placement override;
3. have the resident admission service verify, mark, seal, and release that job;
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

Experiments request an integral multi-node topology from an eligible node pool. The
pool constrains where AMBIT is qualified; it does not select where a job runs.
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
- [x] Define canonical held-job admission request, durable receipt, and trusted
  admission record contracts.
- [x] Implement a peer-authenticated Unix admission client/service core with exact
  retry semantics and disjoint concurrent-job state.
- [x] Implement held resource-request submission without named nodes or workload
  polling in the LAMMPS controller adapters.
- [x] Add a reproducible resident-service artifact and an explicit login-node
  deployment playbook.
- [ ] Complete the real Slurm admission qualification on White Lion. Calibration
  job `14375` established the held-job JSON field mapping, and job `14379`
  established scheduler-selected four-node placement plus admission/release. Job
  `14381` completed the corrected native launch and both workload steps; fresh
  complete controller replay remains open after correcting its observation interval.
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
- [ ] Run multi-node nominal, recovery, missing-node, collector-failure,
  cancellation, and concurrent-job White Lion qualifications.
- [ ] Qualify launch/finalization overhead, event loss, and evidence volume on
  White Lion before experiment admission; the portable verifier and metrics are
  implemented, but no platform result is claimed yet.

Portable implementation of an item does not establish platform qualification.
