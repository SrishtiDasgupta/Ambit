# AMBIT Evidence Model and Job Graph

[Previous: Architecture and trust](03_architecture_and_trust.md) ·
[Documentation index](README.md) ·
[Next: Process-lifecycle sensor](05_process_lifecycle_sensor.md)

This document explains how AMBIT moves from a frozen run definition to immutable raw
evidence, provenance-carrying canonical records, and an evidence-supported job graph.
For terminology, see the [glossary](02_glossary.md).

## Evidence lifecycle

The trusted controller/scheduler bridge now consumes the replayed controller
attribution package, complete gateway evidence and the pinned Slurm reconciliation
pair. Exact enrolled lifetime, host/clock, operation windows and gateway-child
lineage are additional prerequisites to promotion. It publishes canonical
authority-operation bindings/support and a separate frozen-contract-task link;
unknowns retain their original operation bytes. This is a local integration with
an explicit direct-controller parent topology, not complete G or observed state.
See [scheduler reconciliation](33_controller_capture.md).

The neutral controller process projection replays a clean trusted capture and
derives OS-task/process vertices and temporally bounded contract-task attribution.
Only enrolled lifetime anchors and recorded causal ancestry establish membership;
UID, name, path and cgroup coincidence do not. Unknowns remain explicit. Relative
identities are source-qualified, and source producer and derivation runtime pins
remain distinct. This is attribution evidence, not retrospective authorization,
phase corroboration or complete G. See [the focused boundary](33_controller_capture.md).

Current controller launch now arms the existing process-lifecycle collector before
controller creation/release. A separate manifest-bound process capture links the
native stream to the exact trusted enrollment, frozen task/launch/profile, host,
boot, cgroup and completion interval. Independent replay preserves detected loss
and rejects source substitution. Controller subtree quiescence precedes normal
drain; surviving descendants prevent clean publication. This adds one real source
integration without inventing a controller Slurm job. It is still a local candidate
for platform qualification and is not full controller-family coverage or state
corroboration. See [controller capture](33_controller_capture.md).

The [generic controller capture boundary](33_controller_capture.md) supplies
trusted process-lifetime enrollment and root-received proposed stages through a
controller-neutral API. Users select a frozen run; trusted setup owns its launch
profile and receiver. Regressions exercise two unrelated workflows. LAMMPS is one
adapter, not a capture-core dependency. Procfs snapshots do not prove successful
exec; declarations remain proposed until corroborated. Explicit CLOCK_BOOTTIME
provenance cannot silently alias older scheduler clocks. Controller kernel traces
and state/scheduler integration remain open.

New scheduler evidence and capture receipts now use the same explicit BOOTTIME
reader. Scheduler binding v0.2 preserves that host/primitive/domain through the
authority interface. Old ambiguous clock labels remain unqualified and cannot
establish a confirmed binding. Matching clocks are a prerequisite for joining
sources, not proof of controller identity or an observed workflow phase.

The next processing boundary is now represented by `native_step_derivation` and
`production_native_run_derivation_cli`. Every registered imported step is replayed
into exact node/rank canonical channels, rank/process projections, paired executable
observations, filesystem/network observations, and a normalized resource-operation
set. Channel replay compares its retained native-capture manifest with the exact
imported source manifest. Rank projections are reconstructed, not accepted from
their checksum alone. Generic task identity comes from the frozen imported plan;
the shared normalization algorithms receive an explicit replay context rather than
their named qualification's task constant. Generic outputs have distinct schemas.

All-step run packages now use v0.2 and distinguish source custody from
`all-registered-step-derived` coverage. Complete child-tree fingerprints include
the child's own checksum manifest. During creation, independent child replay is
reused only inside the same transaction while those exact bytes, controls, loaded
implementations and registry inventory remain unchanged. This avoids a redundant
full normalization immediately before publication. A separate verify invocation
reconstructs every child again; no cross-run or path/mtime-based cache exists.

`native_run_observation_federation` replays the complete derived run once with
bounded workers and one separate shared observation assembly once. It then merges
both worker streams from each step and the shared source with global record and
source-operation duplicate rejection. Stream digests come from the pinned upstream
manifests, rather than being freshly trusted after replay. Scheduler records cannot
be supplied to the per-step worker derivation. The shared assembly still needs its
own controller attribution and source coverage; its role label proves neither.

These packages do not manufacture workflow-state evidence, resolve resource policy
without its binding inputs, or establish reachability. Their reports keep
`full_workflow_qualified=false`. Controller enrollment/reconciliation, per-host
state capture, the final stream-to-evaluation integration and G9/G10 admission are
still required before matched scientific measurements. Existing selected-step
artifacts remain qualification evidence with their original pinned runtimes.

The generic `production_native_run_evidence` package now materializes every actual
registered step through a trusted source adapter. It snapshots the frozen plan and
binding inventory, checks them against the trusted registry before and after
independent replay, and rejects a resealed package that omits a registered step.
Two spawned workers are the default; `max_workers=1` selects serial replay. Each
step retains a separate binding, source package, digest and replay report. No
successful subset is published when another step fails. Publication reserves a
fresh destination and links its checksum manifest last; an interrupted boundary
without that manifest is inadmissible. Failed private staging is preserved.

The native-transfer adapter uses `production_native_step_import`, a shared codec
extracted from the named qualification importer. Its new generic schema requires
the plan/contract task identities to agree and live invocation evidence for every
rank. It does not inspect workload names or derive commands from step numbers.
The existing named LAMMPS entry point is a thin adapter retaining its explicit
qualification contract and serialized schemas. The current transfer adapter admits
distributed allocations with at least two nodes and uniform ranks per node; the
run-level engine accepts other declared topologies through separate trusted
adapters. This is an implemented source-custody boundary, not platform admission.

The CLI requires the exact runtime archive and its expected SHA-256, checks that
loaded AMBIT dependencies originate in that archive, and retains its digest with
the core and adapter source bytes. The core API assumes its trusted caller has
performed the equivalent runtime admission. Both create and replay require the
trusted registry; a self-consistent output manifest is not its own authority.
Controller/scheduler evidence is explicitly a separate source to avoid duplicating
it per step. This increment does not normalize/federate all steps, bind the
controller, reconstruct missing host-clock state, or establish complete G.

Qualification 027 exposed two missing derivation boundaries. The native registry
contains steps 0 and 1 for job 14512, and both steps have retained node packages,
but the existing pipeline imports only step 0. The inventory establishes presence,
not successful semantic replay of step 1. A same-run registry inventory and explicit
step selection report must precede derivation. The generic
`assess_production_native_step_selection` checks plan identity, attempt/job uniqueness,
allocation shape, contiguous registered step numbers, and exact selected bindings.
It reports unselected registered steps. `max_workload_steps` is a ceiling; it must
never be expanded into invented executed steps. Even selecting every registered
step does not prove complete scheduler coverage, state evidence, or reachability.
The read-only coverage CLI and pipeline checkpoint now expose that limited scope.
The CLI returns exit code 65 and a stderr diagnostic for registry validation
failures, including unknown step selectors and unsafe or absent registry
directories. It emits no success JSON on rejection and creates no registry data.

The second omission was unused paired executable evidence. The generic
`derive_trusted_executable_bindings` now joins permission handles, successful execs,
lifecycle records, and exact process projections before supplying digests to the
normalizer. Execution-authority v0.3 consumes those retained captures rather than
resolving only the eight independently observed Apptainer invocations. Every such
invocation must agree with the paired digest for its exact exec sequence. Missing
captures, changed identities, loss, or multiplicity disagreement fail closed.
Fresh derived destinations and a rebuilt runtime are required; v0.2 outputs retain
their original semantics and must be replayed with their pinned runtime.

No host-local workflow timelines were found in the inspected 027 boundaries. The
controller journal records stage order and elapsed call duration, not the local
monotonic stage boundaries required for attribution on each host. A complete
evaluation still requires independently supported host/clock state reconstruction,
trusted controller binding, full-step source replay, and admitted reachability.
The existing merge must not fill those gaps by assigning an entire run to EXECUTE,
equating identities from paths/PIDs alone, or interpreting null identities as denial.

The large-stream federation primitive is
`src/ambit/authority_observation_stream_federation.py`. It merges canonical
observation streams after the caller replays their upstream packages and pins the
exact stream digests. A private disk-backed uniqueness index rejects duplicate
observation IDs and source-operation IDs, including collisions across sources.
Each stream must be in canonical record-ID order and belong to the declared run.
Stable no-follow reads verify its digest and file identity; lines above 1 MiB fail
closed. Memory use is bounded by one observation and SQLite's configured cache.
Scratch follows the host temporary-directory policy; capacity must be checked by
the trusted launcher before a scientific-scale merge.

The output preserves original canonical lines, including null task/resource
identities and exact host/clock pairs. It is published without replacement only
after every input passes validation. Independent replay reconstructs the merge
from pinned sources and rejects even a substituted output with a newly computed
digest. The report explicitly says `coverage=stream-integrity-only`.

The source bridge `authority_observation_stream_source_replay.py` now accepts
adapters registered by trusted code. Every adapter must replay its complete upstream
package and return the run and observation count. The bridge validates the pinned
manifest before and after replay, obtains the stream digest from its exact manifest
entry, and checks the replayed count while streaming. Both creation and independent
verification repeat this procedure. Unknown adapters, mixed runs, changed manifests,
stream substitutions, and count disagreements fail closed before publication.

Independent upstream replays can use a bounded spawned-process pool via
`max_workers`. The generic API defaults to one worker for arbitrary trusted
callbacks; the native CLI and launcher select two and expose `--replay-workers`
and `ambit_federation_replay_workers`. Spawned processes avoid the Python GIL for
CPU-heavy decoding and isolate SQLite connections and module globals. Parallel
adapters must be importable top-level callables or picklable callable objects.
The parent validates every source selector before dispatch, retains results in
canonical source-label order, and merges only after all sources pass. Any worker
failure prevents publication; already-running read-only workers are joined during
cleanup. Worker count must fit admitted RAM, scratch, and I/O capacity. The merge
and independent final replay remain separate dependency stages. No verification
cache is shared between them. Repeated ancestor replay inside upstream verifiers
remains a separate optimization; this pool does not remove it or promise linear
speedup when one source dominates.

`lammps_native_observation_federation_cli.py` is a thin adapter selecting the existing
native execution and generic resource-policy package verifiers. Workload knowledge
remains outside the merger. The dedicated
`deploy/ansible/lammps_native_observation_federation_v01.yml` pins Python, runtime,
normalizer, and upstream manifests; performs creation and independent replay with
bounded async polling; retains source bindings; and publishes its manifest last.
The sealed `runtime-binding.json` retains the pinned Python, runtime and normalizer
paths and digests alongside those upstream bindings.
Use the canonical Mac wrapper with `AMBIT_ANSIBLE_LIMIT=white-lion-login`.
The launcher uses `/var/tmp` for disposable disk scratch, checks capacity before
replay, and preserves a failed `.partial` boundary. Source packages remain retained
dependencies and are replayed again by the verifier; the outer checksum manifest
alone cannot replace that semantic verification.

This primitive and bridge do not supply controller attribution, workflow-state
reconstruction, or reachability evidence. Their output is not yet admitted by the
task-authority package or automatically executed by the existing native pipeline.
Platform qualification remains pending user-run tests and White Lion replay. Combining
streams cannot resolve the 65 process and 16 scheduler observations in qualification
027 merely by placing them in one file.

```mermaid
flowchart LR
    P[1. Freeze run plan]
    E[2. Execute workflow]
    C[3. Collect native evidence]
    S[4. Seal raw artifacts]
    M[5. Create evidence manifest]
    N[6. Normalize]
    R[7. Resolve provenance]
    G[8. Build graph]
    W[9. Reconstruct state<br/>planned]
    K[10. Classify against contract<br/>planned]
    A[11. Compute measurements<br/>planned]
    O[12. Aggregate repeated runs<br/>planned]

    P --> E --> C --> S --> M --> N --> R --> G --> W --> K --> A --> O
```

Each transition creates a new artifact. Later stages never rewrite earlier evidence.

## Fixed collection is separate from interpretation

Every comparable experimental run must first satisfy the
[common sensor-bundle contract](16_common_sensor_bundle.md). The fixed bundle says
which observation channels ran, with which producer, configuration, scope, expected
artifacts, terminal disposition, and loss count. It does not say what an operation
means.

```text
fixed observation contract
        |
        v
raw evidence from seven channels
        |
        v
source-specific normalization and identity resolution
        |
        v
job graph and reconstructed state
        |
        v
task-authority classification and measurements
```

This ordering prevents two errors. First, a zero-event channel is not confused with
a collector that never ran. Second, evidence from overlapping channels is not added
as though each source represented an independent operation. For example, a
credential-file read remains one filesystem operation plus credential-exposure
context, not two operations.

## Run artifacts

### Run plan

The run plan freezes:

- run ID, label, and repeat number;
- task and result-validator versions;
- contract version;
- deterministic or agent controller kind;
- decision-policy version;
- runtime-profile version;
- exact input paths and SHA-256 digests;
- component versions;
- injected fault, if any; and
- replacement-run relationship, if any.

The current model is implemented in
[`run_artifacts.py`](../../src/ambit/schemas/run_artifacts.py).

### Evidence manifest

The manifest is an immutable index created when collection is sealed. Each expected
artifact contains:

- artifact ID;
- source role;
- run-relative path;
- collection status: collected, partial, missing, or error;
- size and SHA-256 for collected evidence; and
- an error code for collection errors.

Source roles currently include scheduler, container runtime, active sensor,
controller journal, and validator. A source role describes origin, not authority.

### Run outcome

The run outcome deliberately separates:

- how the controller terminated;
- whether the task result passed validation; and
- whether trace quality passed, was qualified, failed, or was not assessed.

A successful task can have an unusable trace. A failed task can still provide a valid
measurement of a failure or recovery path.

## Raw evidence and sealing

Raw evidence records what a native source actually reported. Examples include:

- process-sensor JSONL;
- Slurm records;
- Apptainer or runtime records;
- controller journal entries; and
- validator output.

Raw artifacts are immutable after sealing. Their exact bytes and digests enter the
manifest. Normalization or analysis creates new files rather than editing them.

## Canonical records

Canonical records use one shared provenance envelope and five payload types:

```mermaid
classDiagram
    class CanonicalRecordEnvelope {
        schema_version
        record_type
        record_id
        run_id
        producer_identity
        raw_evidence_references
        observation_context
        cause_record_ids
    }
    class OperationRecord
    class StateChangeRecord
    class BindingRecord
    class RuntimeRelationshipRecord
    class SensorHealthRecord

    OperationRecord *-- CanonicalRecordEnvelope : envelope
    StateChangeRecord *-- CanonicalRecordEnvelope : envelope
    BindingRecord *-- CanonicalRecordEnvelope : envelope
    RuntimeRelationshipRecord *-- CanonicalRecordEnvelope : envelope
    SensorHealthRecord *-- CanonicalRecordEnvelope : envelope
```

### Operation records

Operation records represent observed attempts such as:

- scheduler submit or query;
- container launch;
- process execution; and
- filesystem read, create, or write.

They retain initiator, resource, outcome, decision source, and correlation status.
The current vocabulary is deliberately small and will expand only when concrete pilot
evidence requires it.

### State-change records

State-change records describe observed or proposed changes for runs, Slurm jobs,
containers, processes, and validated task results. They do not themselves declare one
globally reconstructed state. Schema v0.2 adds the complete workflow vocabulary
`prepare`, `submit-or-launch`, `monitor`, `execute`, `collect-and-validate`,
`diagnose`, `retry`, `terminal-success`, and `terminal-failure` without changing the
meaning of sealed v0.1 records.

The portable workflow-state reconstructor consumes those canonical records and emits
an evidence-accounted timeline. A controller transition remains `proposed-only`
unless its cause references resolve to independently observed records of the required
family. Invalid transition continuity is `conflicting`; evidence of the wrong kind is
`insufficient`; unused observations remain explicitly listed. In particular, a Slurm
`COMPLETED` state can support collection, but it cannot establish task success.
`terminal-success` requires a separately validated task-result record.

Monotonic timestamps are joined only within an exact source-host and clock-domain
identity. Resolution across another boot or host returns an explicit clock-domain
mismatch. The production seven-channel coordinator now writes an append-only
`workflow-state-journal.jsonl` while it advances, derives the canonically ordered
`state-records.jsonl`, and seals both with source metadata and `SHA256SUMS` only
after a zero-exit qualification workload and independent task validation. Controller
proposals reference their exact journal lines; Slurm, process, and task-result
observations reference separate lifecycle evidence. Interrupted or rejected runs
retain only the non-reusable `.partial` source and cannot produce a terminal-success
package. This integration is implemented locally; a fresh White Lion run must still
emit and replay it before a platform-qualified timeline is claimed.

The source-bound package is manifest-last and write-once. It preserves the exact
canonical state stream as `state-records.jsonl`, derives
`workflow-state-timeline.json`, and binds the source digest, clock domain, record
count, reconstruction version, and exact reconstructor implementation digest in
`workflow-state-provenance.json`. Independent verification checks the closed file
set and checksum manifest, rejects symlink or noncanonical sources, replays every
transition, and compares the derived timeline and provenance byte for byte. A
manifest-consistent replacement of a derived result therefore does not verify.

### Binding records

Bindings separate a controller or normalizer's claim from later confirmation,
rejection, or unresolved status. This prevents a logical role such as `worker_job`
from becoming a confirmed Slurm job merely because a controller said so.

### Runtime-relationship records

Runtime relationships currently cover:

- a Slurm job scheduled on a compute node; and
- supported launch relationships among jobs, containers, and processes.

Process-sensor normalization first attributes every event to an independently
verified cgroup boundary. Cgroups are identity evidence, not automatically graph
vertices or exercised authority. The first roles are verified job root, verified
batch scope, verified workload step, and unresolved job descendant. A name, UID, or
executable path cannot by itself relabel an unresolved descendant as platform work.

### Sensor-health records

Canonical sensor-health records carry sensor instance identity and loss-reporting
state. They describe evidence quality, not resource operations.

## Evidence resolution

Before interpretation, the resolver checks that:

1. record, run plan, and manifest share one run ID;
2. the record's normalizer name and version were frozen in the run plan;
3. every raw reference points to an artifact in the manifest;
4. every referenced artifact has status `collected`; and
5. every referenced artifact has a digest.

Resolution proves provenance consistency. It does not make the source authoritative.
The implementation is in
[`evidence_resolution.py`](../../src/ambit/evidence_resolution.py).

## Evidence policy

After resolution, a versioned policy decides whether the evidence is sufficient for
a graph relationship.

The first pilot policy:

- confirms `scheduled-on` only when the accepted Slurm normalizer cites scheduler
  evidence;
- confirms supported `launched` relationships only when the accepted runtime
  normalizer cites container-runtime evidence;
- marks other usable, resolved pairs uncertain; and
- marks relationships with missing canonical endpoint identity unresolved.

The current policy is intentionally narrow. It is implemented in
[`graph_evidence_policy.py`](../../src/ambit/graph_evidence_policy.py).

The process-scope normalizer is implemented in
[`pilot_process_scope_normalizer.py`](../../src/ambit/pilot_process_scope_normalizer.py).
Its output is identity attribution, not task-authority classification.

Process ancestry is reconstructed through Linux task and thread-group identity before
graph projection. Tracepoint `fork` and `exit` records include threads, so a fork is
not automatically a new process and an exit is not automatically process termination.
Only `PID == TGID` observations establish process leaders. Non-leaders remain threads;
children without a later TGID observation remain unresolved. Exec normalization keeps
both `old_pid` and the resulting PID because a non-leader may exec and assume the
thread-group leader PID. Only independently anchored or fork-born process identities
are candidates for graph projection.

The production derivation boundary verifies the sealed pilot evidence once and then
feeds the same in-memory stream to scope and ancestry normalization. It derives the
two verified process anchors from the sealed batch-process and workload-step records;
callers cannot supply PIDs, cgroup IDs, start times, or digests. It publishes
`process-scope-normalization.json`, `task-ancestry.json`, and the initial
`task-process-projection.json` together with a final digest-binding
`identity-derivation-manifest.json` in one fresh directory. This composition is
still identity reconstruction and inspection. It does not yet change the general
job graph or create container or authority claims.

New verification evidence also captures one immediate parent of each successfully
verified batch and step gate. This is a bounded identity observation, not a general
host-process crawl. The harness requires the parent to remain stable across two
`/proc/<pid>/stat` reads and to remain inside the exact verified
`job_<job-id>` cgroup root. It preserves the parent's four UID values, unified cgroup
path and inode identity, and raw `/proc/<pid>/exe` link target. The executable target
is evidence, not an actor label: a path ending in `slurmstepd` does not by itself
prove scheduler ownership.

The v0.2 job and step verification manifests bind five new raw files:
`parent-status.txt`, `parent-stat-before.txt`, `parent-cgroup.txt`,
`parent-executable-target.bin`, and `parent-stat-after.txt`. The corresponding typed
parent record is rebuilt from those files when verification evidence is reloaded.
No second parent hop is taken, so the evidence boundary cannot drift into host-wide
`slurmd`, systemd, or unrelated ancestry.

### Task/process projection report

The first projection stage is deliberately separate from the final job graph. It
retains both Linux execution units:

```mermaid
flowchart LR
    F[Observed fork]
    T[Linux task vertex<br/>PID or TID]
    P[Process vertex<br/>thread group / TGID]
    X[Exec observation]
    E[Executable vertex deferred]

    F -->|task-fork evidence| T
    T -->|member-of-process| P
    T -->|calling task| X
    X -. path is not content identity .-> E
```

A process leader therefore has both a task vertex and a process vertex. This is not
double counting: the task is one kernel execution context, while the process vertex
is the thread group. Non-leader threads remain task vertices and are never promoted
to processes, actors, agents, or independent authority principals.

Entity identity has three explicit statuses:

- `verified-start`: independently verified PID and process-start time;
- `observed-birth`: observed fork sequence followed by sufficient task/group evidence;
- `birth-not-observed`: PID/TGID seen during an event span, but its birth was not
  observed.

Relationship evidence is deliberately separate. `observation_status` says whether a
relationship was directly observed, derived, or not observed.
`endpoint_binding_status` says whether the identities at its ends are confirmed,
provisional, or unresolved. Consequently, a fork can be directly observed even when
its already-running parent lacks a birth anchor. Scope classification is separate
again: an entity seen only in verified batch or workload cgroups is `verified`, an
entity seen only in another job descendant remains `unclassified`, and an entity
observed in both is `mixed`. Names, UIDs, and command paths do not upgrade that
classification.

The report accounts for every task, process, membership, task fork, derived process
spawn, verified pre-trace parent link, and exec observation. A fork creates a task relationship first; a separate
process-spawn relationship is derived only after the child is observed as a process
leader. Exec remains an observation of the calling task and does not create a new
process. An executable pathname remains bytes plus an optional canonical absolute
path; without file identity or content evidence, it does not create an executable
vertex.

Projection v0.3 adds `verified_parent_links` without changing the meaning of
`process_spawns`. A verified parent link comes from stable, hash-bound `/proc`
evidence around one gate. A process spawn still comes only from an eBPF fork plus a
later process-leader observation. If both sources describe the same endpoints, both
records are retained as corroborating evidence; they do not create a second process
vertex and must later collapse to one logical graph relationship. If their parent
PIDs disagree, derivation fails closed.

Applied to run `008`, projection v0.2 reports:

- 64 task vertices: 56 with verified or observed births and eight whose births were
  not observed;
- 17 process vertices: 15 with verified or observed births and two whose births were
  not observed;
- scope classification independent of identity: 48 verified, 15 unclassified, and
  one mixed task vertex; 14 verified, two unclassified, and one mixed process vertex;
- 64 directly observed memberships: 49 with confirmed endpoint bindings and 15 with
  provisional endpoint bindings;
- 55 directly observed task forks: 47 with confirmed endpoint bindings and eight
  with provisional endpoint bindings;
- 14 derived process-spawn relationships: 13 with confirmed endpoint bindings and
  one with a provisional endpoint binding; and
- nine directly observed execs, with zero executable vertices inferred from path.

These counts are different views of the same evidence and must never be added into a
single scalar. Later authority aggregation will retain task attribution and compute
process/job resource authority by set union, preventing shared resources from being
counted once per thread.

Run `008` predates parent capture, so its two birth-not-observed process roots remain
correctly unresolved. Run `009`, job `14136`, supplies v0.2 verification evidence
for the immediate parents of both gates. Parent-aware projection v0.3 retains 17
process vertices, upgrades the two previously unbound root identities so that all
17 processes are graph candidates, and records two confirmed verified-parent links:
`70485 -> 70494` for the batch gate and `70505 -> 70519` for the workload-step gate.
Both parent executables were captured as `/usr/sbin/slurmstepd`, but that path and
their root UIDs are preserved observations, not the basis of identity matching or
actor classification.

### Process-parent reconciliation

The projection deliberately retains source-specific relationships. A subsequent
reconciliation stage groups them by the stable parent and child process vertex IDs,
never by PID alone. Each logical relationship records one of three support states:

- `ebpf-only`: a process spawn derived from an observed task fork and leader;
- `snapshot-only`: a stable immediate-parent relationship captured outside eBPF; or
- `corroborated`: both sources independently name the same strong endpoints.

Unresolved process-spawn sources remain explicitly accounted for and cannot become
logical edges. Duplicate records from one source fail closed. A mismatch in endpoint
identity, TGID, or binding status also fails closed. Reconciliation changes neither
entity identity nor actor classification.

For run `009`, the 14 eBPF process spawns and two verified parent links reconcile to
15 unique logical relationships: 13 eBPF-only, one snapshot-only batch-gate parent,
and one corroborated workload-step parent. Thus all 16 source records are retained
without producing 16 graph edges.

### Filesystem initiator binding

Canonical filesystem operations and the task/process projection are joined in a
separate, immutable artifact before graph construction. This keeps the evidence
strength visible and prevents a TGID match from being presented as proof of an exact
thread.

```text
filesystem-operations.jsonl                 task-process-projection.json
            |                                            |
            |                               clean process.jsonl
            |                                            |
            +-------------------+------------------------+
                                v
                   filesystem/process binder
                                |
               +----------------+----------------+
               |                                 |
               v                                 v
      confirmed task + process          confirmed process only
      boot + TGID + TID + time          boot + TGID + time
      + membership agree                exact thread not proven
               |                                 |
               +----------------+----------------+
                                v
              filesystem-process-bindings.json
```

The binder first requires a clean, stopped, lossless process stream. It then joins
each operation by boot identity, TGID, strong process projection, and temporal birth
evidence. An exact task endpoint additionally requires matching TID, confirmed
task-to-process membership, and a task lifetime containing the operation. Multiple
or absent process candidates remain explicit `ambiguous-process` or
`unresolved-process` records; operations are never discarded.

A thread exit is not treated as the death of its thread group. This matters when a
nonleader thread calls `exec`: Linux can retire the old leader task while the process
continues under the same TGID. Treating that task exit as process termination would
silently undercount later operations.

Replay of White Lion run `014` accounted for all 1,313 canonical open operations:
1,292 are `confirmed-task-and-process`, and 21 are deliberately
`confirmed-process-only`. Twenty of the weaker joins follow a multithreaded-exec
leader replacement; one belongs to a thread not independently observed by the
process sensor. There are zero unresolved or ambiguous process joins. This artifact
is the initiator input to graph v0.2; it is not itself the final graph.

The next pure projection preserves that accounting while materializing resource
vertices and operation assertions. Object-backed observations deduplicate by their
boot- and mount-namespace-scoped kernel identity. Path-only observations deduplicate
only by their trace-scoped path observation identity and remain explicitly weaker.
Every assertion keeps the original operation record ID, time, outcome, errno, access
modes, initiator binding status, selected endpoints, resource endpoint, and process
sequence support.

On run `014`, the projection contains 1,313 assertions and 647 resource vertices:
441 `kernel-object` vertices and 206 `path-observation` vertices. The canonical
projection SHA-256 is
`557b3d0608c1bf5bf4717f3cbe1bd949ba548e9ec4c2dc9cf0ba951045a343be`.
The source-bound run adapter verifies the operation and binding manifests, their
common run/outcome identity, every bound input file, the exact operation-stream
digest named by the binding set, and all canonical decoders before publication. It
writes the projection and report first and the binding manifest last. Two independent
run-014 packages were byte-identical:

- projection SHA-256:
  `557b3d0608c1bf5bf4717f3cbe1bd949ba548e9ec4c2dc9cf0ba951045a343be`;
- report SHA-256:
  `10f13b0ea7b2c5f1c466383428e59e500a76506954c846ae2b969a7d6df0da32`;
- manifest SHA-256:
  `bd593a333d0b6318b388618160a6ac8fe57e3506d845edfe6f0ce17a6c827b65`.

This is a graph-v0.2 input package, not yet the composed job graph. Composition with
the existing structural job graph is implemented by the v0.2 composer. It embeds the
unchanged structural v0.1 graph and unchanged filesystem projection, then adds an
explicit one-to-one map from every filesystem process endpoint to the corresponding
structural process vertex. Exact task evidence remains on the operation assertion;
it is not promoted into a structural task vertex that the v0.1 graph never claimed.

```text
structural graph v0.1                 filesystem graph-input package
20 vertices / 34 relationships       647 resources / 1,313 assertions
             |                                      |
             +------------------+-------------------+
                                v
                    process identity agreement
                    12 used process endpoints
                                |
                                v
                    pilot job graph v0.2
```

The run-014 composed graph SHA-256 is
`48eb75b40378592b5364f66f14defcff8b17ff3cb335652164b170d3e2819e19`.
Its source-bound run adapter is now implemented. It independently verifies the
structural graph manifest, graph, and build report; the filesystem projection
manifest, projection, and report; all file sizes and SHA-256 bindings; all common run
identities; and every cross-layer source digest and count. It then writes the composed
graph and complete accounting report before publishing the read-only manifest.

```text
verified structural package        verified filesystem package
 graph + report + manifest          projection + report + manifest
             |                                  |
             +--------- cross-check ------------+
                            |
                            v
                  compose unchanged inputs
                            |
                            v
          graph v0.2 + 2,026-entry build report
                            |
                            v
                 final read-only manifest
```

For run `014`, two independent packages were byte-identical. Their digests are:

- composed graph:
  `48eb75b40378592b5364f66f14defcff8b17ff3cb335652164b170d3e2819e19`;
- complete build report:
  `1693ca2db2e10feee2299618b6c3d8fa9e1ae952e7bf6adffcbd3cc84aacc62f`;
- final build manifest:
  `fa110a0e5d9f1e9a752a45719d98ef2f0ccf130283ce5d278ea452273d3fd291`.

The 2,026 accounting entries comprise 20 structural vertices, 34 structural
relationships, 647 filesystem resources, 1,313 filesystem operation assertions,
and 12 process-endpoint bindings. This seals the narrow run-014 graph derivation; it
does not complete recovery acceptance, repeat qualification, the remaining sensor
families, workflow-state reconstruction, or authority classification.

```mermaid
flowchart TB
    REC[Canonical runtime relationship]
    RES{Provenance resolves?}
    IDS{Both endpoint identities exist?}
    RULE{Accepted source-role and<br/>normalizer rule met?}
    C[Confirmed]
    U[Uncertain]
    X[Unresolved or rejected input]

    REC --> RES
    RES -->|no| X
    RES -->|yes| IDS
    IDS -->|no| X
    IDS -->|yes| RULE
    RULE -->|yes| C
    RULE -->|no| U
```

## Job graph

### Example graph

```mermaid
flowchart LR
    R[Run R1]
    C[Controller C1]
    S[Scheduler: Slurm]
    J[Slurm job J1]
    N[Compute node CN3]
    K[Container K1]
    P0[Launcher process P0]
    P1[Worker process P1]
    I[Container image I1]
    X[Executable X1]
    F1[Input file F1]
    F2[Result file F2]

    R -->|contains| C
    C -->|submitted-to| S
    C -->|submitted| J
    J -->|scheduled-on| N
    J -->|launched| P0
    J -->|launched| K
    K -->|used-image| I
    K -->|launched| P1
    P1 -->|executed| X
    P1 -->|read-content| F1
    P1 -->|created / wrote-content| F2
    J -->|produced| F2
```

Not every illustrated relationship is produced by the current runtime-only builder.
Operation-derived file and executable edges remain planned.

### Graph properties

Every vertex and edge contains:

- deterministic identity;
- typed entity or relationship;
- confirmed or uncertain certainty;
- an uncertainty reason when uncertain;
- a versioned derivation rule; and
- exact run-plan or canonical-record support references.

The graph does not infer causality from file order or close timestamps.

### Supported vertex vocabulary

The schema can represent:

- run;
- controller;
- Slurm job;
- compute node;
- container;
- process;
- scheduler;
- container image;
- executable; and
- file.

Use *vertex* for graph entities and *compute node* for HPC hosts.

## Complete graph-build accounting

Every runtime-relationship record submitted to the builder receives one disposition:

- included-confirmed;
- included-uncertain; or
- unresolved.

The graph-build report links each input record to its disposition and, when included,
its graph edge. It also binds the canonical-record stream digest to the output graph
digest. This prevents inconvenient evidence from silently disappearing.

The coordinator is implemented in
[`runtime_graph_build.py`](../../src/ambit/runtime_graph_build.py); projection logic is
in [`runtime_relationship_projection.py`](../../src/ambit/runtime_relationship_projection.py).

## Multi-node evidence

One multi-node run may contain multiple compute-node vertices and per-host process
subgraphs. Each host has its own sensor instance, boot ID, and boot clock.

```mermaid
flowchart TB
    J[Slurm job J1]
    N1[Compute node CN3]
    N2[Compute node CN4]
    S1[Sensor instance S1]
    S2[Sensor instance S2]
    P1[Processes on CN3]
    P2[Processes on CN4]
    M[Sealed evidence manifest]
    G[One job graph]

    J -->|scheduled-on| N1
    J -->|scheduled-on| N2
    N1 --> S1 --> P1
    N2 --> S2 --> P2
    S1 --> M
    S2 --> M
    M --> G
```

Cross-host times provide context but do not establish a total causal order. Explicit
relationships, cause references, process ancestry, and platform evidence must support
causal claims.

## Contract-analysis path

```mermaid
flowchart LR
    O[Observed operation]
    G[Bind initiator/resource<br/>into job graph]
    S[Evidence-bound workflow state<br/>portable foundation]
    C[Matching frozen contract rule]
    X{Classification}
    R[Required]
    A[Conditionally allowed]
    E[Outside contract]
    U[Unresolved]

    O --> G --> S --> C --> X
    X --> R
    X --> A
    X --> E
    X --> U

```

The contract, reconstructed state, and classifications are deliberately downstream of
raw evidence and graph identity. They must not be embedded into a sensor. The state
timeline, exact-time resolver, frozen contract matcher, and their atomic source-bound
replay packages are implemented as a portable foundation. Production
channel-to-observation projection is source-bound for filesystem and network;
scheduler, container, and process adapters plus qualification against a real
production transition stream remain required.

The authority-evaluation package must preserve the frozen contract, dynamic bindings,
workflow timeline, authority-observation stream, derived report, and provenance as a
closed write-once set. Provenance binds the exact evaluator implementation. Replay
must resolve every observation against the packaged host/clock timeline and recompute
the report; a caller-supplied state assignment or checksum-consistent report rewrite
is never accepted. `task_authority_package.py` implements that boundary by nesting
both the complete independently replayable workflow-state package and the complete
authority-observation assembly beside the canonical contract, run bindings,
byte-identical assembled observations, derived report, and evaluator provenance.
Its outer checksum manifest covers every nested source file and nested manifest.
Replay reruns all three observation projections and assembly before classification;
the root observation stream is only a checked duplicate of that derived assembly.

The first production operation adapters are implemented for normalized filesystem
and network records. They require exact one-to-one process-binding accounting and
recheck record ID, sequence, boot time, observed task identity, boot ID, TGID, and
TID before projection. A confirmed process without an independently confirmed task
remains an observation with unresolved task identity; it is not dropped or assigned
to the requested contract. Each authority observation carries its exact source
operation record ID, and duplicate source-operation projection is rejected.
`authority_observation_projection_package.py` publishes those projections only as
an atomic closed package containing the exact canonical operation stream, exact
operation-binding set, derived observation stream, projector identity, and canonical
provenance. Its verifier replays the complete one-to-one projection and rejects
changed implementations, source-digest disagreement, extra files, and
manifest-consistent observation substitution. The production launcher independently
pins the operation and binding digests, and the materializer rechecks those declared
digests against the bytes obtained by its stable reads before projection.
Projection packages define their in-memory observation tuple in the same
`record_id` order used by the canonical JSONL codec. Create-time and independent
replay both round-trip projected values through that codec before equality checks;
source-operation order therefore cannot cause a valid package to disagree with its
canonical serialization, while byte or semantic substitutions still fail closed.
For network socket operations, the resource is the observed remote endpoint when
available, otherwise the observed local endpoint. A valid receive with neither
endpoint observed is retained against its derived `linux-socket-sha256` identity as
resource type `network-socket`; the projection does not invent a peer endpoint or
discard the operation.

`authority_observation_assembly_package.py` closes the production boundary between
the three independently replayable projection packages and task-authority
evaluation. It snapshots canonical, filesystem, and network packages byte-for-byte,
replays all three from the pinned runtime, requires one run, contract-task, and
task-vertex identity, and rejects duplicate observation or source-operation
identities across channels. The merged canonical observation stream is derived,
not accepted from a caller. The package nests every source byte and manifest and
binds the projector and assembler implementations actually loaded by Python.
The downstream task-authority package snapshots that entire assembly, independently
replays it with the pinned projector and assembler, requires its nested manifest and
merged-stream SHA-256 values to equal the launcher declarations, and records the
digest of the actually packaged assembly manifest in evaluation provenance.
Consequently, neither a merged stream nor a provenance-only manifest claim can be
substituted between launcher inspection and evaluator replay.

For engineering run `production-seven-channel-qualification-20261020-011`, the
projection identity is frozen before authority-observation materialization as:

- contract-task identity `task:production-seven-channel-qualification:v1`, taken
  from the coordinator's pre-execution canonical task subject; and
- runtime task vertex
  `linux-task:292742ba-1227-4ef5-972e-12856c2032cd:443628:start:165086191`, taken
  from the independently replayed v0.2 runtime-identity projection.

This pairing is limited to qualification of the projection and assembly mechanics.
It does not manufacture a scientific task-authority contract after observing the
run, and it cannot support experiment authority claims. Operations whose confirmed
task vertex differs from the frozen workload vertex, or whose task identity remains
unresolved, retain a null contract-task attribution.

That engineering boundary is qualified on White Lion under one implementation
epoch: runtime `4176537f…`, projector `3fad5869…`, and assembler `67a85cc6…`.
Canonical, filesystem, and network projections independently replayed 11, 935, and
131 observations with manifests `485880fc…`, `3d2861f8…`, and `e9c0c576…`.
Assembly `production-authority-observation-assembly-20261020-011-001` replayed the
complete 1,077-observation union with manifest `30b70ea1…`, merged-stream digest
`884c75f9…`, and provenance digest `e0fae042…`. This establishes the mechanics and
source accounting described above; it does not convert the qualification workload
into a preregistered scientific authority contract.

The first production measurement layer now represents the research sets directly as
`ambit.task-authority-measurement/v0.1`. A concrete authority unit is one workflow
stage, operation, resource type, initiator identity, and resource identity. `R` is
expanded from the frozen contract and exact dynamic bindings; a missing binding
retains the affected rule ID and makes the measurement unqualified. `A` and `E` are
derived from the replayed observation stream and workflow timeline, with unresolved
task, state, initiator, or resource identities retained by record ID rather than
dropped. `G` is accepted only through `ambit.authority-reachability/v0.1` records
that name a deterministic mechanism and supporting record IDs. Partial reachability
is a demonstrated lower bound: it deliberately leaves `R-G` and `G-R` unset rather
than treating absence of a probe observation as non-reachability. `U` is a separate
`ambit.task-utility-measurement/v0.1` record with task result, progress, output
validation, integer costs, and evidence references; it is never inferred from trace
quality.

The atomic `authority-measurement-package` embeds the complete replayable v0.3
task-authority package, preserves the exact reachability and utility documents,
records the loaded measurement implementation identity, and independently
recomputes the canonical measurement before write-once publication. Its outer
checksum manifest covers every nested byte. Re-sealing a substituted measurement
or nested authority report therefore cannot convert an unsupported claim into a
qualified result. White Lion qualification of this package remains open.

The original canonical operation vocabulary for scheduler submit/query, container
launch, and process execution now enters the same boundary through
`ambit.authority-operation-binding-set/v0.1`. Every binding repeats the operation
record ID, source sequence, host monotonic time, source host, and explicit clock
domain, and either names a task vertex with independent supporting record IDs or
states that task attribution is unresolved. The projector does not derive task or
clock identity from a controller assertion, PID, filename, or wall-clock proximity.
The first production source normalizer now produces `process.execute` from every
clean process-stream exec with complete task/process-projection accounting, and
produces `container.launch` only when the qualified Apptainer observation agrees
exactly with that exec, its strong worker process, task, node, run, and executable
path. Executable path bytes remain observed identity rather than content identity;
the normalizer does not promote a path to a canonical executable resource. Its
atomic replay package preserves the process stream, task/process projection, and
qualified invocation observation, binds the exact normalizer implementation, and
rejects manifest-consistent derived-output substitution. Its trusted launcher runs
from the immutable production zipapp rather than the repository tree. The
materializer compares the declared process, projection, and optional Apptainer
digests with the bytes from the same stable reads used for normalization and rejects
a declared normalizer that differs from the implementation Python loaded.

`authority_operation_binding.py` now derives the process/container binding set from
that exact normalized stream and the strong task/process projection. A confirmed
binding requires the operation's projection reference, source sequence, process
initiator, confirmed multi-source correlation, and confirmed projection endpoint to
agree; otherwise the operation is retained as `unresolved-task`. Every confirmed
binding names a separately materialized content-addressed support record rather than
using the operation as support for itself. The atomic binding package preserves the
two source byte streams, binding set, complete support set, binder provenance, and
checksum manifest. Its trusted launcher first independently replays the complete
upstream normalization package from the pinned production runtime, then checks the
operation and projection digests again during binding materialization and performs a
second binding replay before ownership transfer. This is a production-derived
implementation boundary, not a White Lion qualification claim.

No `scheduler.submit` or `scheduler.query` operation is produced from Slurm
reconciliation state. Job existence, placement, and terminal accounting do not
identify the submitting/querying actor or the operation's host-monotonic clock.
Those operation kinds remain gated on a production controller-side observation and
an independent task/clock binding; synthesizing them from scheduler state would
misattribute trusted collection as measured-workflow authority.

`controller_scheduler_operation_linux.py` implements that controller observation
boundary without treating it as scheduler truth. Before invoking a digest-pinned
`sbatch`, `scontrol`, `sacct`, or `squeue` executable without a shell, it writes an
immutable request containing the run/operation sequence, controller PID and start
ticks, gateway PID and start ticks, boot clock domain, source host, decision source,
exact argument vector, and command digest. Recording both identities distinguishes
the measured controller from the executable boundary that actually invokes Slurm
and gives later process evidence an exact gateway lifetime to corroborate. A
completed package separately retains raw stdout and stderr, their
digests, the exit status, monotonic finish, and—only for a successful parsable
submission—the controller-observed job-ID claim. The verifier reconstructs the
request/completion relationship and canonical operation and rejects even a
manifest-consistent operation substitution. If execution or identity stabilization
fails, the `.partial` request remains visible and cannot be mistaken for a sealed
operation. Canonical controller and scheduler/job identities remain null until
independent process and Slurm evidence confirms them.

`controller_scheduler_operation_binding.py` performs that confirmation and also
derives the standard `ambit.authority-operation-binding-set/v0.1` plus its separate
support set. A confirmed scheduler operation names the exact controller task and
process from the strong projection; an unresolved controller/scheduler binding
remains `unresolved-task` with no support identity. The source-bound package seals
these adapter outputs beside the derived scheduler operation, so the existing
canonical authority projector consumes `scheduler.submit` and `scheduler.query`
without a special or weaker projection path.

## Deterministic-pilot graph input

The first real pilot does not force its evidence into the older generic graph v0.1
schema. That schema has no Slurm-step vertex, no process-parent relationship, and no
support reference for a derived artifact. Instead,
[`pilot_job_graph_input.py`](../../src/ambit/pilot_job_graph_input.py) defines a
narrow evidence-to-graph contract.

```mermaid
flowchart LR
    M[Identity derivation manifest]
    P[Task/process projection]
    R[Process-parent reconciliation]
    I[Pilot graph input]

    M -->|job, step, node| I
    P -->|processes and scope| I
    R -->|logical parents| I
```

It currently permits only four vertex types:

- Slurm job;
- Slurm step;
- compute node; and
- process.

It permits only `scheduled-on`, `part-of`, `observed-within`, and `parent-of`
relationships. Every vertex and relationship cites the exact supporting artifact
digest and JSON pointer. The builder fails closed if a projected process is not a
strong candidate, a parent source remains unresolved, an endpoint is missing, or an
artifact digest disagrees with the derivation manifest.

Preserved run `009` yields 20 vertices and 34 relationships: one job, one step, one
compute node, 17 processes, one placement relationship, one step-to-job relationship,
17 process-scope relationships, and 15 logical parent relationships. Thirteen
processes are observed in the verified workload step. Four are supported only at the
wider job scope.

The contract explicitly defers three tempting but unsupported identities:

- a runtime container instance;
- immutable executable identities; and
- an agent or workflow controller.

The exact SIF and command are verified elsewhere, but that does not establish a
unique runtime container instance or prove that every observed process belongs to
such an instance. Likewise, a pathname is not an immutable executable identity. The
deterministic pilot contains no agent. These omissions prevent a visually convenient
graph from becoming a stronger claim than the evidence supports.

## First structural graph and build report

[`pilot_job_graph_build.py`](../../src/ambit/pilot_job_graph_build.py) turns the
verified graph input into a structural graph without adding, merging, or upgrading
any assertion. This deliberately conservative operation has its own versioned
builder identity.

The build report gives every input item exactly one disposition:

- every supported vertex assertion is `included` with the same vertex identity;
- every supported relationship assertion is `included` with the same relationship
  identity; and
- every unsupported identity declaration is `deferred` with no graph identity.

Validation compares the complete expected and observed accounting sets. Missing,
duplicate, substituted, or falsely included entries fail closed. It also verifies
the source graph-input digest, builder identity, graph digest, complete vertex set,
and complete relationship set.

Publication creates a private directory containing:

- `pilot-job-graph.json`;
- `pilot-job-graph-build-report.json`; and
- `pilot-job-graph-build-manifest.json`.

The graph and report are written first. The manifest is written last and binds both
files by exact size and SHA-256 digest. The completed directory is then atomically
renamed into place.

For run `009`, the report accounts for 57 inputs: 20 vertices and 34 relationships
are included, while three unsupported identity classes remain deferred. The graph
still contains no container, executable, agent, controller, or authority claim.

## Qualifying one Apptainer invocation

The next evidence increment addresses only the deferred runtime-container identity.
The intended vertex is an **Apptainer invocation**: one trace-local execution of an
exact SIF and exact worker argument vector inside an independently observed isolation
boundary. It is not assumed to be a persistent Docker-style container.

```mermaid
sequenceDiagram
    participant G as Verified step gate
    participant A as Apptainer
    participant W as Static witness in SIF
    participant H as Root harness
    participant K as eBPF process sensor
    participant T as Deterministic worker

    G->>A: exec exact SIF and witness command
    A->>W: enter isolation boundary
    W->>H: publish invocation-ready rendezvous
    Note over H: Ready record is timing only, not identity proof
    H->>H: scan exact step cgroup twice
    H->>H: capture stable /proc, namespace, mount, cgroup, executable evidence
    H->>W: publish qualified invocation release
    W->>T: exec exact worker argv with same PID
    K-->>H: observe witness-to-worker exec
```

The current local implementation freezes these rules:

- the step-gate and witness are captured using PID plus process start time;
- the witness must remain inside the exact verified Slurm-step cgroup;
- its executable bytes must match the expected witness SHA-256;
- exactly one matching witness may exist in a stable full cgroup-membership scan;
- the witness mount namespace must differ from the pre-Apptainer step gate;
- the SIF digest and a canonical argument-vector digest are part of invocation
  identity; and
- the witness becomes the worker with `exec`, allowing later eBPF evidence to bind
  the worker without inventing a new process relationship.

The root observer preserves raw stat-before, status, cgroup, executable target,
seven namespace links, mountinfo, and stat-after bytes. PID reuse, membership change,
missing witness, duplicate witness, wrong executable, step escape, or an unchanged
mount namespace fails closed. The v0.2 SIF and static witness have completed their
contained White Lion handshake. The preparation command, lifecycle coordinator,
outcome binding, and version-aware Ansible checks are implemented and locally tested.
White Lion run `010`, job `14139`, completed the full v0.2 lifecycle with a qualified
invocation, clean terminal trace, and matching invocation-evidence digests in the
manifest, journal, and outcome.

The source-bound normalizer is implemented in
[`pilot_apptainer_invocation_projection.py`](../../src/ambit/pilot_apptainer_invocation_projection.py).
It performs a strict join rather than recognizing a container from a name or path:

```text
sealed invocation evidence
  + exact predeclared worker argv
  + strong witness process (verified start or observed birth)
  + one confirmed, untruncated eBPF worker exec
  ------------------------------------------------
  = one trace-local Apptainer invocation projection
```

The witness replaces itself with the worker using `exec`, so the normalizer must bind
both observations to one process without hiding source differences. An exact
start-time identity is `confirmed`. If the root snapshot identifies the witness by
PID plus start time while eBPF identifies it by the same boot/PID plus an observed
fork sequence, both identities remain visible and the join is `corroborated`. The
projection records the invocation identity, snapshot identity, process vertex,
calling task vertex, exec sequence, SIF digest, command-vector digest, binding status,
and both source-artifact digests. It deliberately does not create an executable
identity: the eBPF filename is supporting execution evidence, not a cryptographic
executable identity.

The published run `009` graph predates this evidence and therefore still correctly
defers container identity. It must not be retroactively upgraded. The source-bound
normalizer has since been replayed on preserved run `010` evidence and produced a
byte-identical invocation projection under committed code. Graph-input v0.2 must now
account for that projection and every included and deferred claim. The term
`container` remains intentionally avoided because the evidence proves one
invocation, not a general persistent-container identity.

Graph v0.1 remains immutable. The complete common bundle requires a versioned v0.2
resource/operation graph so rich filesystem, network, IPC, credential-context, and
device facts are not forced into the pilot's limited edge vocabulary. The ownership
and mapping decision is normative in
[schema compatibility and normalization](19_schema_compatibility_and_normalization.md).

See [the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md)
for the normative protocol and
[production readiness](18_production_readiness.md) for the implementation gates.
