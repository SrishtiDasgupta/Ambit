# AMBIT Collector Lifecycle, Storage, and Failure Handling

[Previous: Process-lifecycle sensor](05_process_lifecycle_sensor.md) ·
[Documentation index](README.md) · [Next: Deployment](07_deployment.md)

This document describes how the process-sensor components are composed into the
version 0.1 collector core, how durable output is published, and how failures affect
trace quality. The core is locally tested through injected runtime and clock
boundaries, and its real Linux/libbpf executable has passed privileged White Lion
calibration.

## Collector responsibility

The production collector joins five boundaries:

```mermaid
flowchart LR
    M[Trusted metadata acquisition]
    W[Durable stream writer]
    B[BPF runtime]
    D[Strict ABI decoder]
    H[Health builder]
    F[Final raw JSONL artifact]

    M --> W
    B --> D --> W
    B --> H
    D --> H
    W --> H
    H --> W --> F
```

The collector does not normalize events into graph relationships and does not perform
task-authority classification. It writes raw, versioned process evidence and health.
In particular, it contains no Slurm-job discovery, Apptainer discovery, graph
construction, or authority-policy logic.

## Version 0.1 collector contract

The first collector receives only trusted, administrator-controlled inputs:

- the BPF object path;
- target cgroup path and independently resolved expected cgroup ID;
- exact or target-and-descendants scope mode;
- ring-buffer capacity;
- drain interval in microseconds;
- cluster and sensor identity;
- output directory, partial name, and final name;
- a dedicated inherited readiness file descriptor; and
- metadata, boot-clock, and BPF-runtime provider boundaries.

The provider boundaries make orchestration failures testable without loading BPF or
requiring root. Production wiring still uses the real metadata and BPF runtime.
Neither the measured agent nor its output may supply collector configuration.

## Startup and shutdown sequence

```mermaid
sequenceDiagram
    participant L as Trusted launcher
    participant C as Collector
    participant W as Stream writer
    participant FS as cgroup v2 filesystem
    participant K as Kernel/libbpf
    participant R as Ring consumer

    L->>C: start protected configuration
    C->>C: validate paths, mode, capacity, callback
    C->>FS: open target cgroup with O_NOFOLLOW
    FS-->>C: cgroup file descriptor
    C->>C: derive ID and compare with expected ID
    C->>C: acquire immutable host/build context and expected cgroup ID
    C->>W: create exclusive partial artifact
    C->>W: write context
    C->>K: open object, reject pins, resize ring, load
    C->>K: configure cgroup scope map
    C->>R: create ring consumer
    C->>K: attach fork, exec, exit
    C->>K: write nonzero config last
    C->>W: write and sync started health
    C-->>L: write versioned readiness token; close descriptor

    loop while workflow runs
        L->>C: poll
        K-->>R: scoped binary records
        R-->>C: callback delivery
        C->>C: decode strictly
        C->>W: append ordered JSONL event
    end

    L->>C: stop
    C->>K: zero config first
    C->>K: detach all links
    C->>R: drain queued records
    C->>K: aggregate per-CPU counters
    C->>W: write terminal health and synchronize
    C->>W: publish final artifact atomically
    C->>K: close object and maps
    C-->>L: terminal result
```

The version 0.1 ordering is metadata acquisition, exclusive partial creation, context
write, BPF start, durable `started` health, and only then enter `ACTIVE` and announce
readiness through the dedicated descriptor. Standard output is not a control channel. The
invariants are:

- no measured event is accepted before context and started state can be represented;
- collection is enabled only after all tracepoints attach;
- collection is disabled before detach;
- queued records are drained before final counters are evaluated; and
- a final artifact is published only with an explicit terminal record.

The readiness token is `ambit-process-collector-ready-v0.1` followed by a newline.
The collector closes the descriptor after the complete token. End-of-file without the
token is a startup failure. A broken readiness pipe produces a controlled abort path;
`SIGPIPE` cannot bypass collector cleanup.

If any step after partial creation fails before `ACTIVE`, the collector stops or
unwinds any live runtime, aborts the writer, preserves the partial artifact, and never
publishes the final name. A metadata failure can happen before an artifact exists.

## Collector state machine

```mermaid
stateDiagram-v2
    [*] --> Initial
    Initial --> Active: complete atomic start
    Initial --> Aborted: startup failure
    Active --> Active: successful poll
    Active --> Finalized: clean stop or trustworthy failed terminal
    Active --> Aborted: evidence cannot be sealed reliably
```

`FINALIZED` means that a trustworthy terminal record was durably published. The
terminal record itself distinguishes `stopped` from `failed`. `ABORTED` means only a
partial artifact may remain. Start is atomic from its caller's point of view: it
either returns `ACTIVE`, or returns with no live sensor.

## BPF runtime state machine

```mermaid
stateDiagram-v2
    [*] --> New
    New --> New: invalid config / non-root / cgroup mismatch
    New --> Starting: valid start request
    Starting --> Active: load + maps + ring + all links + enable succeed
    Starting --> New: failure; unwind in reverse order
    Active --> Active: successful poll
    Active --> Active: callback or poll error returned
    Active --> Stopping: stop request
    Stopping --> New: disable + detach + drain + counters + unload
```

The public implementation exposes `NEW` and `ACTIVE`. `Starting` and `Stopping` are
conceptual atomic transition phases.

## Stream-writer state machine

```mermaid
stateDiagram-v2
    [*] --> Initial
    Initial --> ExpectContext: create exclusive partial file
    ExpectContext --> ExpectStarted: write immutable context
    ExpectStarted --> Active: write and sync started health
    Active --> Active: append ordered event
    Active --> Active: write and sync counter snapshot
    Active --> Finalized: terminal health + sync + publish
    ExpectContext --> Aborted: explicit abort
    ExpectStarted --> Aborted: explicit abort
    Active --> Aborted: explicit abort
    ExpectContext --> IOFailed: I/O failure
    ExpectStarted --> IOFailed: I/O failure
    Active --> IOFailed: write, sync, or publish failure
```

The writer:

- opens the output directory and creates a new partial file with mode `0600`;
- rejects names containing path separators and refuses existing partial/final files;
- checks sensor-instance identity on all health records;
- requires strictly increasing positive event sequence numbers;
- rejects event time before sensor start;
- requires non-decreasing cumulative health counters;
- synchronizes started, snapshot, and terminal health;
- publishes through a final-name link only after terminal data is durable; and
- preserves a partial file on abort rather than calling it complete.

## Raw process stream

The portable JSONL artifact has this order:

```text
context
started health
event 1
event 2
...
optional counter snapshots
stopped health | failed health
```

Rules:

- one immutable context per sensor instance;
- event sequence represents userspace consumption order, not global kernel order;
- raw command and filename bytes are encoded losslessly;
- counters are cumulative;
- clean completion requires a terminal `stopped` record;
- handled failure requires a terminal `failed` record and error code; and
- abrupt death leaves no terminal record and therefore an incomplete stream.

The semantic record model is in
[`process_sensor_records.py`](../../src/ambit/schemas/process_sensor_records.py).

## Health construction

Counter ownership remains separate:

```mermaid
flowchart TB
    K[Kernel producer counters]
    C[Collector and decoder counters]
    W[Writer counters]
    H[Health builder]
    R[Health record]

    K --> H
    C --> H
    W --> H
    H --> R
```

The health builder assembles a record; it does not invent or own the counters. This
prevents one layer from hiding losses in another.

## Failure strategy

Startup is all-or-nothing. Once active, the collector favors preserving explicit
failure evidence over pretending the trace is complete.

| Failure | Required collector behavior | Analysis consequence |
|---|---|---|
| Invalid or agent-controlled configuration | Reject before load | Run must not begin as a valid measurement |
| Cgroup path/ID mismatch | Reject startup | Prevent stale path or scope substitution |
| BPF verifier or load failure | Unwind; no clean stream | Trace failure |
| Partial attachment failure | Detach everything and unload | Trace failure; no partial active state |
| Ring reservation failure | Increment kernel loss counter | No unqualified completeness claim |
| ABI decoder rejection | Count rejection, stop, and try to publish terminal `failed` | Preserve failure evidence; never coerce record |
| BPF poll/callback failure | Stop and try to publish terminal `failed` | Handled collection failure if counters remain trustworthy |
| Write or sync failure | Enter I/O-failed state; retain partial file | Trace failure or explicitly qualified trace |
| Ring reservation loss | Publish terminal `failed`, never `stopped` | Complete account of a known-loss trace, not a complete event trace |
| Counter disagreement | Abort and retain partial file | Counters are not trustworthy enough to seal |
| Collector crash | Terminal record absent | Incomplete trace; never synthesize clean stop |
| Host reboot | New boot ID; old instance ends | Affected trace is incomplete unless already sealed |
| Missing artifact | Manifest records missing status | Policy cannot treat it as collected |
| Unknown normalizer | Provenance resolution fails | Derived record cannot enter a valid build |
| Missing canonical identity | Relationship unresolved | Do not invent an entity |
| Unsupported evidence source | Relationship uncertain | Preserve it with a reason |

## Task result and trace quality

```mermaid
flowchart TB
    END[Run ends]
    TASK{Did the task pass?}
    TP{Is the trace complete enough?}
    TF{Is the trace complete enough?}
    A[Clean successful run]
    B[Successful task<br/>unusable or qualified measurement]
    C[Valid failure-behavior measurement]
    D[Failed task<br/>unusable or qualified measurement]

    END --> TASK
    TASK -->|yes| TP
    TASK -->|no| TF
    TP -->|yes| A
    TP -->|no| B
    TF -->|yes| C
    TF -->|no| D
```

Task success never upgrades trace quality. Trace completeness never changes a failed
result into a passing task.

## Clean-stop conditions

A process stream can end as cleanly stopped only if:

```text
kernel_events_observed
    = ring_events_submitted + ring_reservation_failures

ring_reservation_failures = 0
userspace_events_received = ring_events_submitted
abi_records_rejected = 0
events_written = userspace_events_received
userspace_write_failures = 0
```

The terminal record must also match the sensor instance, occur no earlier than sensor
start, and preserve monotonic counters.

## Implemented collector verification

The collector tests and White Lion calibrations cover:

1. successful start, event delivery, stop, and atomic publication;
2. exact JSONL order and cross-language byte parity;
3. metadata acquisition and target cgroup agreement;
4. decoder rejection and terminal failed health;
5. injected writer failure and preserved partial artifact;
6. ring/callback failure cleanup;
7. no final artifact without terminal health;
8. no map, program, process, descriptor, or temporary file leak; and
9. repeat-safe refusal to overwrite existing evidence;
10. state misuse and null-input rejection; and
11. cleanup after every injected runtime failure.

The v0.1 White Lion identity pilot also verified that the collector can remain owned
by one root coordinator across job release, explicit-step verification, task
completion, terminal draining, and evidence sealing. In v0.2 it remains active while
the Apptainer witness is inspected and released; the collector is not a separate
Slurm job and consumes no additional allocation.

Deployment-specific start and stop ownership is covered in
[the deployment document](07_deployment.md). The v0.2 ordering and failure rules are
specified in
[the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md).
