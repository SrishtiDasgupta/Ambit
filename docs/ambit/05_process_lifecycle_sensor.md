# AMBIT Process-Lifecycle Sensor

[Previous: Evidence and job graph](04_evidence_and_job_graph.md) ·
[Documentation index](README.md) ·
[Next: Collector lifecycle and failure](06_collector_lifecycle_and_failure.md)

This document defines the current eBPF process sensor, its evidence boundary, and the
behavior verified on White Lion. For the collector state machines and durable writer,
see [collector lifecycle and failure](06_collector_lifecycle_and_failure.md).

## Scope

Version 0.1 observes exactly three Linux tracepoints:

- `sched:sched_process_fork`;
- `sched:sched_process_exec`; and
- `sched:sched_process_exit`.

It does not observe:

- filesystem access;
- network or service communication;
- credentials or environment use;
- Slurm API meaning;
- container identity;
- devices or accelerators; or
- task-contract classification.

Those require other evidence sources and separately calibrated sensors.

## Component structure

```mermaid
flowchart LR
    TP[Kernel tracepoints]
    BP[eBPF programs]
    CFG[Configuration map]
    CG[Cgroup scope map]
    CNT[Per-CPU counters]
    RB[Ring buffer]
    RT[libbpf runtime]
    DEC[Strict ABI decoder]
    HB[Health builder]
    WR[Durable JSONL writer]
    RAW[Sealed raw artifact]

    TP --> BP
    CFG --> BP
    CG --> BP
    BP --> CNT
    BP --> RB --> RT --> DEC
    CNT --> RT
    RT --> HB
    DEC --> WR
    HB --> WR --> RAW

```

All shown components exist and are composed into the production process-collector
executable. White Lion has exercised the complete path from tracepoints through the
sealed JSONL stream under both calibration and real Slurm-job workloads.

## Kernel maps

| Map | Type | Purpose |
|---|---|---|
| `ambit_config` | Array | Target cgroup ID and matching mode; a zero target disables collection |
| `ambit_scope` | Cgroup array | Open cgroup used for descendant-membership checks |
| `ambit_counts` | Per-CPU array | Observed, submitted, and ring-reservation-failure counters |
| `ambit_events` | Ring buffer | Bounded delivery of binary lifecycle records |

Maps and programs are not pinned. Closing the loaded object removes them. White Lion
post-run checks found no remaining AMBIT map or program.

## Scope filtering

Filtering occurs before ring-buffer reservation.

### Exact mode

An event is accepted only when `bpf_get_current_cgroup_id()` equals the configured
numeric target ID.

### Target-and-descendants mode

An event is accepted when the current task belongs to the opened target cgroup or any
descendant according to `bpf_current_task_under_cgroup`.

```mermaid
flowchart TB
    E[Tracepoint fires]
    ON{Collection enabled?}
    MODE{Scope mode}
    EQ{Current cgroup ID<br/>equals target?}
    UNDER{Current task under<br/>target hierarchy?}
    DROP[Ignore event]
    COUNT[Increment observed]
    RES{Reserve ring record?}
    LOSS[Increment reservation failure]
    SEND[Fill and submit record]

    E --> ON
    ON -->|no| DROP
    ON -->|yes| MODE
    MODE -->|exact| EQ
    MODE -->|descendants| UNDER
    EQ -->|no| DROP
    UNDER -->|no| DROP
    EQ -->|yes| COUNT
    UNDER -->|yes| COUNT
    COUNT --> RES
    RES -->|no| LOSS
    RES -->|yes| SEND
```

Early filtering reduces unrelated collection and ring pressure. It does not replace
trusted target selection.

## Target verification

The userspace runtime:

1. requires an absolute canonical non-root cgroup path;
2. opens it with `O_DIRECTORY`, `O_CLOEXEC`, and `O_NOFOLLOW`;
3. verifies that it is on cgroup v2;
4. derives the numeric ID from the opened directory handle; and
5. requires that ID to equal the trusted expected ID.

The open file descriptor, not a later path lookup, populates the cgroup map. This
prevents a path replacement from silently selecting a different scope.

## Binary ABI

The ring buffer carries native-byte-order, same-host ABI v0.1 records. It is a
transport boundary, not the portable persistence format.

### Common fields

Every event retains:

- ABI version, record type, and exact record size;
- `CLOCK_BOOTTIME` timestamp in nanoseconds;
- numeric cgroup ID;
- CPU number;
- current host PID and TGID;
- current UID and GID; and
- current command bytes with an explicit length.

### Fork fields

- parent PID;
- child PID;
- parent command bytes; and
- child command bytes.

A fork record does not prove that the child later executed a particular program.

### Exec fields

- PID;
- old PID;
- tracepoint filename bytes; and
- explicit filename-truncation flag.

The observed filename is not automatically a resolved path, content digest, or path
in every mount namespace.

### Exit fields

- PID;
- command bytes; and
- priority.

The tracepoint does not supply an exit code, so AMBIT does not invent one.

## Strict decoding

The decoder rejects:

- null or too-short input;
- unknown ABI version or record type;
- delivered size or declared size mismatch;
- nonzero reserved bytes;
- invalid string lengths;
- impossible values; and
- nonzero unused bytes after declared string length.

It copies accepted fields into an independent decoded structure. No decoded field
aliases ring-buffer memory.

## Command-field canonicalization

White Lion exposed an important real-kernel behavior. An exit tracepoint record for
`true` contained this fixed-width array:

```text
true\0ehavior_ca\0
```

The bytes after the first NUL were stale bytes from the process's earlier command
name. The strict decoder rejected the record as `UNUSED_BYTES`.

The producer now canonicalizes every fixed-width command field:

1. locate the first NUL;
2. record the meaningful length; and
3. zero every later byte.

This applies to common, fork-parent, fork-child, and exit commands. Bytes after the
first NUL are not part of the name. Zeroing them enforces deterministic evidence and
prevents stale-data disclosure; the decoder remains strict.

## Ring capacity and drain interval

The trusted configuration selects the ring-buffer capacity. The loader requires:

- at least 4096 bytes;
- a power of two;
- representation in the 32-bit map API; and
- compatibility with the host page size.

The loader resizes only the expected ring map before kernel load. The actual capacity
is recorded in sensor context because queue size affects loss probability. The final
experimental capacity remains open pending stress calibration.

The trusted collector also accepts `--drain-interval-us` from 1 through 1,000,000
microseconds. That value controls the delay between nonblocking drains and is recorded
as `drain_interval_microseconds` in the same immutable context. Recording both
parameters is necessary because queue size and consumer frequency jointly affect
loss. The final experimental interval also remains open pending the bounded study in
[sensor calibration methodology](09_sensor_calibration_methodology.md).

## Counter ownership

| Counter | Owner |
|---|---|
| Kernel events observed | eBPF producer |
| Ring events submitted | eBPF producer |
| Ring reservation failures | eBPF producer |
| Userspace events received | Ring consumer/runtime |
| ABI records rejected | Decoder/collector |
| Events written | Durable writer |
| Userspace write failures | Durable writer |

For a clean terminal stream:

```text
kernel_events_observed
    = ring_events_submitted + ring_reservation_failures

userspace_events_received = ring_events_submitted
abi_records_rejected = 0
events_written = userspace_events_received
userspace_write_failures = 0
```

See [collector lifecycle and failure](06_collector_lifecycle_and_failure.md) for how
these counters determine terminal status.

## Immutable sensor context

One sensor instance records:

- opaque instance ID;
- cluster and compute-node name;
- collector PID and effective UID;
- host boot UUID;
- sensor name and version;
- sensor binary SHA-256;
- kernel release and BTF SHA-256;
- scope type and match mode;
- ring capacity;
- target cgroup path and numeric ID; and
- UTC and boot-clock start times.

The Linux machine ID is deliberately excluded. Boot identity changes after reboot and
must be captured when collection starts.

## White Lion behavioral calibration

The privileged calibration creates one temporary parent cgroup and one child cgroup.
Synchronized launchers are moved into each before they fork and execute `/bin/true`.
A third workload remains outside the target.

```mermaid
flowchart TB
    ROOT[Temporary target cgroup]
    CHILD[Descendant cgroup]
    OUT[Outside control]
    W1[Known fork/exec/exit workload]
    W2[Known fork/exec/exit workload]
    W3[Known fork/exec/exit workload]

    ROOT --> W1
    ROOT --> CHILD --> W2
    OUT --> W3
```

Verified on `white-lion-node3`:

- exact mode included only the target workload;
- descendant mode included target and child workloads;
- the outside workload was excluded;
- every included workload produced the expected fork, exec, payload exit, and
  launcher exit;
- expected PIDs and cgroup IDs were preserved;
- observed, submitted, and received counters matched;
- ring reservation failures were zero;
- all real records passed the strict decoder after command canonicalization; and
- no temporary cgroup, AMBIT map, or AMBIT program remained.

## Known platform behavior

On White Lion's Linux 5.15/libbpf 0.5 combination, libbpf first attempts to create the
`ambit_scope` cgroup-array with map BTF. The kernel returns error `-524`, and libbpf
retries that map without map BTF. Loading then succeeds.

This fallback concerns key/value BTF metadata on that map. It does not remove the
program's CO-RE BTF or change the map's cgroup-membership semantics. The fallback
remains visible in calibration logs and must not be hidden.

## Limitations

- Process events do not show resource access beyond process creation and execution.
- PID identity is host- and boot-local and can be reused.
- Command names are short diagnostic labels, not executable identities.
- Exec filenames can be truncated and are not automatically canonical paths.
- Exit status is unavailable from the selected tracepoint.
- Transport behavior and the selected pilot operating point were calibrated on one
  representative White Lion compute node; that is not a multi-site performance claim.
- Real Slurm job-root and explicit-step ancestry are White Lion verified.
- eBPF process events alone do not prove an Apptainer invocation. v0.2 combines them
  with a paused in-image witness and independent host observations.
- New kernels, event loads, collector settings, or sensor changes reopen calibration.

## Production channel admission

The production adapter no longer treats a pilot deployment plan as qualification.
It independently replays the complete 180-run descendant-scope Phase-B campaign,
requires the
canonical analysis to select the frozen 256 KiB ring and 100 ms drain interval,
and checks every run's provenance against the exact collector and BPF object being
admitted. Implementation-manifest v0.2 additionally hashes the production capture
materializer, runtime coordinator, shell-free Linux launcher, outcome codec, record
schema, and JSONL codec. The boundary analyzer, boundary validator, and
calibration/campaign codecs remain separately bound as validator sources. The
resulting six-file package
contains a common `process-lifecycle` channel binding and a read-only adapter that
reconstructs its `SensorChannelPlan` only after all source hashes agree.

This is implemented and portable-tested. It does not become a White Lion G8 result
until the package is materialized from the preserved production campaign and its
adapter is replayed there. A later joint process/network collection must use that
admitted plan; pilot harness provenance is not substituted for it.

The accepted Phase-B preservation was recovered from the research laptop and
verified against two independent trust anchors: preservation manifest
`870e33a8…` and analysis manifest `3e9c81b2…`. Its archive contains all 180 run
provenance records and reproduces the accepted plan, selection, outcome, and
analysis hashes. The `process_channel_evidence_import` command validates those
fixed anchors, rejects links, traversal, duplicate members, unsupported member
types, incomplete manifests, expansion beyond a bounded limit, and an existing
destination. It writes a new sealed restoration tree and never edits the preserved
archive.

```mermaid
flowchart LR
    P[Preserved Phase-B archive<br/>trusted manifest 870e33a8…]
    A[Preserved analysis<br/>trusted manifest 3e9c81b2…]
    I[Fail-closed importer]
    R[New sealed restoration tree]
    B{Exact collector and BPF<br/>still available?}
    Q[Source-bound channel package]
    N[Fresh production Phase-B<br/>qualification]

    P --> I
    A --> I
    I --> R --> B
    B -->|yes| Q
    B -->|no| N --> Q
```

The campaign records collector `62bcd12c…` and BPF object `64041e4a…`. The exact
collector survives, but neither BPF object currently present in the White Lion
build tree matches the recorded object, and the research-laptop archive inventory
does not contain it. Admission therefore remains fail closed. The supported recovery
is a fresh, source-bound 180-run production requalification using the reproducible
`prepare_process_channel_production_v01.sh` build and
`process_channel_requalification_v01.yml`; substituting a merely similar object is
forbidden.

Fresh campaign `process-channel-production-qualification-20261014-001` completed
all 180 source-bound runs with 171 clean, nine expected detected-incomplete, and
zero unqualified results. Eleven settings qualified and the frozen rule selected
the existing 256 KiB/100 ms operating point. This establishes the production build
and platform boundary result but does not substitute for preservation or admission.

Fresh production evidence is preserved by a separate no-rewrite boundary. The
process preservation manifest covers every campaign file, including legitimate
zero-length diagnostics. The outer package binds that manifest, the canonical
analysis, archive, exact Python runtime, run identity, and node. Verification after
archive creation and again after transfer rejects links and unsupported members,
re-hashes every archived file, extracts only verified regular files into a private
temporary directory, and recomputes the complete boundary analysis. A readable
archive or matching outer checksum alone is not accepted as qualification evidence.
The production binding requires this preservation package, recomputes the live
campaign manifest, and refuses admission unless both the live campaign and analysis
are byte-bound to the preserved copies. Its qualification-source record retains the
archive, campaign-manifest, and outer preservation-manifest digests. Deployment also
pins the Python interpreter and publishes the sealed binding under the declared
researcher identity for independent transfer and verification.
Because those preservation fields extend the earlier local-only source record, this
strict document is explicitly versioned
`ambit.process-channel-qualification-source/v0.2`; a v0.1 record cannot be mistaken
for preservation-bound production admission.

The implementation manifest is likewise explicitly versioned
`ambit.process-channel-implementation/v0.2`. Its v0.1 predecessor covered only the
native collector/BPF and record schema/codec; it is retained as historical identity
but cannot admit the production runtime or finalizer. The production adapter accepts
only v0.2 with all eight required component roles.

The production runtime is separate from the pilot harness. It starts the admitted
collector directly with the qualified 256 KiB/100 ms operating point and descendant
cgroup scope, verifies the live cgroup identity before activation, waits for the
native readiness token, and retains a sealed failure package if readiness, shutdown,
drain, or artifact publication fails. A clean or explicitly incomplete terminal
stream is then finalized into a common `process-lifecycle` channel outcome. The
finalizer re-hashes the complete native capture, validates the canonical process
stream, cross-checks runtime provenance against the emitted context, and reports
loss as the difference between kernel-observed and durably written events. A
stopped collector with any measured loss therefore produces `failed`, never a false
`collected` outcome. This runtime/finalizer boundary is portable-tested; it still
requires a joint White Lion process/network execution before it is platform-qualified.

The joint acceptance semantics are implemented separately from both producers. They
require the finalized process and network channels to identify the same node, boot,
kernel, target cgroup, PID/TGID, UID/GID, and controlled workload truth. The process
side must contain exactly the subject exec and exit with zero loss, while the network
side must independently pass its five-event workload comparison. The Linux executor
starts the admitted process collector before the controlled workload, activates the
admitted network stack against the same cgroup and subject, finalizes both common
channel packages, and then runs the independent comparison. It rejects any producer
or source whose digest differs from either qualification binding. The validator,
admission checks, launcher boundary, and retained-failure behavior are portable-tested;
White Lion run `process-network-production-qualification-20261014-001` then passed
with exactly two process events and five network events. Independent replay produced
the same pass result and manifest SHA-256
`79b292b6275175fb468892e2db98a785d3369cedc34cc1553cb87466ec458364`.
The remaining step for this gate is preservation and local transfer replay.

Implementation files and next steps are listed in
[status and roadmap](08_status_and_roadmap.md). The way this sensor participates in
the current pilot is specified in
[the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md).
