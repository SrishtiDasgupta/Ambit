# AMBIT Evidence Model and Job Graph

[Previous: Architecture and trust](03_architecture_and_trust.md) ·
[Documentation index](README.md) ·
[Next: Process-lifecycle sensor](05_process_lifecycle_sensor.md)

This document explains how AMBIT moves from a frozen run definition to immutable raw
evidence, provenance-carrying canonical records, and an evidence-supported job graph.
For terminology, see the [glossary](02_glossary.md).

## Evidence lifecycle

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
containers, and processes. They are inputs to future workflow-state reconstruction;
they do not themselves declare one globally reconstructed state.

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

Identity evidence has three explicit strengths:

- `verified-start`: independently verified PID and process-start time;
- `fork-birth`: observed fork sequence followed by sufficient task/group evidence;
- `observed-span`: PID/TGID seen during an event span without a reuse-safe birth.

The first two are confirmed within the trace. An observed span is provisional. The
report accounts for every task, process, membership, task fork, derived process
spawn, and exec observation. A fork creates a task relationship first; a separate
process-spawn relationship is derived only after the child is observed as a process
leader. Exec remains an observation of the calling task and does not create a new
process. An executable pathname remains bytes plus an optional canonical absolute
path; without file identity or content evidence, it does not create an executable
vertex.

Applied to run `008`, projection v0.1 reports:

- 64 task vertices: 56 confirmed and eight provisional;
- 17 process vertices: 15 confirmed and two provisional;
- 64 memberships: 49 confirmed and 15 provisional;
- 55 task-fork relationships: 47 confirmed and eight provisional;
- 14 process-spawn relationships: 13 confirmed and one provisional; and
- nine retained exec observations, with zero executable vertices inferred from path.

These counts are different views of the same evidence and must never be added into a
single scalar. Later authority aggregation will retain task attribution and compute
process/job resource authority by set union, preventing shared resources from being
counted once per thread.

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

## Planned contract-analysis path

```mermaid
flowchart LR
    O[Observed operation]
    G[Bind initiator/resource<br/>into job graph]
    S[Workflow state<br/>planned]
    C[Matching contract rule<br/>planned]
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

    classDef planned stroke-dasharray: 5 5;
    class S,C,X,R,A,E,U planned;
```

The contract, reconstructed state, and classifications are deliberately downstream of
raw evidence and graph identity. They must not be embedded into a sensor.

See [status and roadmap](08_status_and_roadmap.md) for the implementation sequence.
