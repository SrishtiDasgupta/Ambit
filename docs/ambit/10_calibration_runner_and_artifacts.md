# AMBIT Calibration Runner and Artifacts

[Previous: Sensor calibration methodology](09_sensor_calibration_methodology.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

## Purpose and boundary

This document defines how one process-sensor calibration cell becomes an immutable,
auditable AMBIT run. The runner exists to prevent ad hoc shell commands, mutable
files, and unstated execution context from becoming the experimental method.

The implemented portable layer does not start eBPF, create cgroups, set affinity, or
run a workload. It accepts an injected executor behind a narrow boundary. D062c3 will
provide the privileged Linux executor only after that behavior is separately frozen
in tests.

The runner validates AMBIT's measuring instrument. It does not classify authority or
run an agent experiment.

## Component view

```mermaid
flowchart LR
    C[Calibration cell<br/>sensor + workload settings]
    P[Generic AMBIT RunPlan]
    A[Portable run assembler]
    X[Injected executor boundary]
    R[Raw process and workload evidence]
    V[Pure semantic validator]
    VR[Calibration validation result]
    M[EvidenceManifest]
    O[RunOutcome]

    C --> A
    P --> A
    A -->|frozen context and exact paths| X
    X --> R
    R --> V
    X -->|trusted execution failures| V
    V --> VR
    R --> A
    VR --> A
    A --> M --> O

    classDef planned stroke-dasharray: 5 5;
    class X planned;
```

The portable assembler owns ordering, paths, digest calculation, evidence roles,
cross-record validation, and final publication. The executor owns platform actions
and reports typed provenance plus system-level failures. The pure validator owns
semantic interpretation of immutable process/workload evidence. The current executor
return boundary carries the completed validation record; the future Linux executor
will call the validator before returning it.

## Frozen calibration cell

One `ProcessSensorCalibrationCell` records:

- correctness, screening, boundary, or confirmation stage;
- sequential, burst, or exec-heavy workload parameters;
- exact or target-and-descendants cgroup matching;
- ring-buffer capacity and drain interval;
- distinct requested workload and collector CPUs;
- execution timeout; and
- independently derived fork, exec, and exit expectations.

The cell deliberately excludes run identity, cluster identity, binary digests, raw
paths, CPU time, memory use, agent settings, and authority classification. The generic
run plan owns the run identity and repetition. Runtime provenance owns what actually
executed.

## Run-directory state machine

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> PreparedPartial: create run-id.partial exclusively
    PreparedPartial --> Executing: cell and RunPlan durable
    Executing --> EvidenceReady: executor returns
    EvidenceReady --> SealedPartial: validate, hash, write manifest and outcome
    SealedPartial --> Published: rename to run-id

    PreparedPartial --> RetainedPartial: preparation failure
    Executing --> RetainedPartial: executor failure or interruption
    EvidenceReady --> RetainedPartial: validation or sealing failure
    SealedPartial --> RetainedPartial: publication failure

    Published --> [*]
    RetainedPartial --> [*]
```

A partial directory is never silently deleted or reused. A final directory is never
overwritten. A failed run therefore remains inspectable without being mistaken for a
sealed run. Retrying requires a new run identity or an explicitly linked replacement
run under the generic run-artifact rules.

## Ordering contract

```mermaid
sequenceDiagram
    participant Campaign as Campaign planner
    participant Assembler as Portable assembler
    participant Executor as Injected executor
    participant Store as Run directory

    Campaign->>Assembler: RunPlan + calibration cell
    Assembler->>Assembler: verify frozen cell digest
    Assembler->>Store: create run-id.partial
    Assembler->>Store: write cell and RunPlan
    Assembler->>Executor: exact paths + frozen records
    Executor->>Store: process.jsonl + workload.json + diagnostic stderr
    Executor-->>Assembler: provenance + validation result
    Assembler->>Assembler: validate identities, counts, modes
    Assembler->>Store: provenance + validation result
    Assembler->>Store: EvidenceManifest
    Assembler->>Store: RunOutcome
    Assembler->>Store: rename partial directory to final run-id
```

The executor must be able to read the stored cell and run plan before measured work
begins. This makes “configuration recorded after seeing the result” structurally
impossible in the normal path.

## Published directory

```text
<run-id>/
├── run-plan.json
├── input/
│   └── calibration-cell.json
├── raw/
│   ├── process.jsonl
│   ├── workload.json
│   ├── collector.stderr
│   ├── workload.stderr
│   └── provenance.json
├── derived/
│   └── calibration-validation.json
├── evidence-manifest.json
└── run-outcome.json
```

The current portable assembler supports exactly the calibration-cell frozen input.
It rejects additional inputs because it cannot yet materialize them. This prevents a
run plan from naming an input that does not exist in the published directory.

## Evidence roles

| Artifact | Evidence role | Meaning |
|---|---|---|
| `raw/process.jsonl` | `active-sensor` | Process-lifecycle records and terminal sensor health |
| `raw/collector.stderr` | `active-sensor` | Collector diagnostics retained exactly as emitted; it may be empty |
| `raw/workload.json` | `controller-journal` | Deterministic generator request, completion, and expected formula |
| `raw/workload.stderr` | `controller-journal` | Workload diagnostics retained exactly as emitted; it may be empty |
| `raw/provenance.json` | `experiment-harness` | Actual host, kernel, component hashes, cgroup identity, and verified CPU affinity |
| `derived/calibration-validation.json` | `validator` | Derived completeness disposition and calibration checks |

`experiment-harness` is distinct from `active-sensor`: the harness reports how the
experiment was instantiated, while the sensor reports kernel events. Provenance has
no CPU-time or memory-usage fields. The two stderr files are diagnostic evidence, not
machine-readable truth and not substitutes for the process stream or workload record.
They are nevertheless sealed because startup or runtime warnings are important when
auditing a failed or apparently clean calibration.

## Exact and descendant cgroup placement

```mermaid
flowchart TB
    subgraph Exact mode
        ET[collector target A]
        EW[workload placed in A]
        ET --- EW
    end

    subgraph Descendant mode
        DT[collector target A]
        DW[workload placed in A/worker]
        DT --> DW
    end
```

The workload generator does not create this hierarchy. The Linux executor will create
it and pass the selected workload cgroup path to the unchanged generator. Provenance
therefore records both target and workload paths and numeric cgroup identities. The
assembler requires equality in exact mode. In descendant mode it requires a strict
child path and a different numeric identity. This prevents a descendant-labelled run
from exercising only the target cgroup and producing a misleading success.

## Sealing invariants

The assembler publishes a final directory only when all of these hold:

1. the run ID is safe as one directory name;
2. the plan uses a deterministic controller and freezes the exact canonical cell
   digest at `input/calibration-cell.json`;
3. plan, provenance, validation result, and manifest share one run ID;
4. the validation result names the same cell digest;
5. requested and verified workload/collector CPU placement agree with the cell;
6. process and workload machine-readable artifacts are nonempty regular files, both
   diagnostic files exist as regular files, and all four have no group or other
   permission bits;
7. a result labelled `clean` has observed counts equal to the frozen workload
   formula;
8. every manifest size and SHA-256 digest is computed from stored bytes;
9. collector and validator producer versions are present; and
10. the generic run-plan/manifest/outcome temporal and identity invariants pass.

The generic outcome maps a clean calibration to task `pass` and trace-quality `pass`.
Detected-incomplete and unqualified calibrations map to task `fail` and trace-quality
`fail`; the detailed reason remains in the calibration validation record.

## Semantic validation

The validator performs no privileged or mutable action. It reads the process stream,
workload record, frozen cell, execution provenance, and explicit executor failures to
derive one result.

```mermaid
flowchart LR
    C[Frozen cell]
    P[Execution provenance]
    W[workload.json]
    S[process.jsonl]
    F[Trusted executor failures]
    D[Strict decode and cross-check]
    M[Counts, span, sliding peaks]
    O[clean / detected-incomplete / unqualified]

    C --> D
    P --> D
    W --> D
    S --> D
    F --> D
    D --> M --> O
```

The 1 ms, 10 ms, and 100 ms peaks use sliding half-open windows `[t, t + width)`.
Malformed machine evidence produces `unqualified` with
`evidence-decode-failed`; `decoder-rejection` remains reserved for an ABI record
rejected by the collector. Valid evidence with a detected semantic or transport
failure retains its metrics and becomes `detected-incomplete`. A valid empty stream
therefore reports zero counts, span, and peaks rather than being confused with an
undecodable stream.

Facts outside the stream—cgroup cleanup, timeout, collector start/stop, artifact
publication, and before/after BPF inventory—remain explicit trusted executor results.

## What is implemented

Implemented and locally tested:

- immutable calibration cell, provenance, and validation-result models;
- strict canonical JSON round trips with unknown-field rejection;
- no-overwrite JSON publication and canonical cell hashing;
- the `experiment-harness` evidence role;
- injected-executor assembly with pre-execution plan persistence;
- private raw-artifact checks, cross-record checks, manifests, outcomes, and partial
  preservation;
- separate target/workload cgroup provenance, with exact-mode equality and
  descendant-mode strict-child checks;
- mandatory sealed collector/workload diagnostic streams, including valid empty
  streams;
- strict semantic validation of workload and process evidence, including sliding
  density measurements and explicit decode/configuration failures;
- a fake-backend-tested Linux lifecycle coordinator that creates exact or descendant
  cgroup layouts, enforces readiness-before-workload ordering, stops the collector,
  cleans child before parent, compares BPF inventory, builds provenance, and invokes
  semantic validation;
- narrow C helper sources for verified singleton CPU affinity before `exec` and for
  reading the kernel cgroup-v2 identity;
- a concrete no-shell Linux backend with strict command/output parsing, inherited
  control descriptors, private diagnostic files, bounded waits, graceful/forced stop,
  host identity, cgroup operations, and filtered BPF inventory;
- final directory publication only after validation and sealing; and
- a dedicated versioned readiness descriptor signalled only after BPF startup and
  durable context/started records, without using standard output as a control channel.

Not yet implemented:

- real-platform detection of trace loss under an intentionally inadequate collector
  setting;
- crash-durability testing of the directory rename itself.

Checkpoint D062c3 is complete. The real backend passed both a portable subprocess
integration using harmless fake executables and the opt-in White Lion test. That test
freezes two real sealed runs—exact and descendant—through the production collector,
helpers, semantic validator, assembler, cleanup, and BPF-inventory audit. The next
checkpoint is D062d loss detection; screening must not begin before it passes.

The two helper contracts compiled with warnings-as-errors and passed unchanged on
`white-lion-node3`: the launcher verified singleton affinity before executing
`/bin/true`, and the cgroup probe returned a positive kernel identity for the cgroup-v2
filesystem.

The first full-executor attempt stopped before creating measured work because the
strict bpftool parser assumed every platform BPF object had a name. White Lion's
normal systemd cgroup programs have valid IDs and types but may omit `name`. The
parser now ignores such unnamed background objects while continuing to require valid
IDs and strict structure and to inventory every named AMBIT object. This was a
platform-compatibility correction, not a relaxation of AMBIT leak detection.

The following rerun reached final artifact validation but was rejected because the
test's synthetic sealing clock had been initialized just before the run plan used the
real clock. It therefore supplied a sealing timestamp earlier than plan creation. The
harness now uses the same strictly increasing clock for plan creation, manifest
sealing, and outcome creation. The generic temporal invariant was preserved; no
production validator rule was weakened.

### White Lion end-to-end result

After the timestamp correction, the unchanged privileged test passed on
`white-lion-node3` on 2026-10-03. It published two immutable, root-owned, mode-0600
runs below `/var/tmp/ambit-linux-executor-mz4lwua9`:

| Scope | Cgroup relation | Fork / exec / exit | Total | Span | Peaks at 1 / 10 / 100 ms | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| exact | target ID = workload ID = 17786 | 3 / 3 / 4 | 10 | 4,274,738 ns | 3 / 10 / 10 | clean |
| target and descendants | workload ID 17884 is the `worker` child of target ID 17835 | 3 / 3 / 4 | 10 | 4,185,470 ns | 3 / 10 / 10 | clean |

Both outcomes report controller completion, task result `pass`, trace quality `pass`,
no semantic failures, and workload completion. The collector and workload were
pinned to distinct verified CPUs 1 and 0. Both runs used the same measured collector,
BPF object, workload, kernel release, kernel BTF digest, and boot identity. The
post-run checks also established that the temporary target cgroups were removed and
that the named AMBIT BPF inventory returned to its starting state.

The collector diagnostic contains libbpf's
`bpf_create_map_xattr(...): ... Retrying without BTF` message in both runs. The
fallback succeeded and neither trace reported loss or validation failure. It is
therefore retained as a platform diagnostic, not silently discarded and not treated
as evidence loss. The next agreed checkpoint is D062d: demonstrate real-platform
loss detection using an intentionally inadequate collector setting before beginning
the screening matrix or Slurm integration.

## D062d deliberate-loss contract

D062d is a detection check, not a search for the loss boundary. Its privileged test
freezes one descendant-scope boundary cell before execution:

- burst profile with 256 operations released as one 256-process burst;
- independently expected counts of 256 fork, 256 exec, and 257 exit events;
- the smallest valid 4 KiB ring buffer;
- the slowest supported 1,000,000 microsecond drain interval;
- workload and collector pinned separately to CPUs 0 and 1; and
- a 30-second workload timeout.

The workload must complete even though the deliberately inadequate collector loses
records. The validator must report `detected-incomplete`, include both
`ring-reservation-loss` and `event-count-mismatch`, and must not reproduce the
expected event counts. The generic outcome must preserve controller completion while
reporting task failure and trace-quality failure. The incomplete raw stream,
workload record, diagnostics, provenance, validation, manifest, and outcome must all
be sealed and retained. The target cgroup must still be removed and the Linux
executor's existing BPF-inventory audit must still pass.

The test was written before real-platform execution. It adds no production behavior:
if the existing collector and validator satisfy it unchanged, D062d needs no
manufactured implementation change. Local portable regression reports 755 passes and
18 expected platform/privilege skips. The single privileged test must now run on
White Lion without changing its parameters in response to the result.

### First D062d White Lion result and lifecycle correction

The unchanged test passed on `white-lion-node3`. The workload completed all 256
operations and the kernel observed all 769 formula events. Only 30 records entered
the ring and reached userspace; 739 reservations failed. The accounting closes
exactly: `30 submitted + 739 reservation failures = 769 observed`. Decoder rejection
and userspace write loss were both zero. AMBIT sealed the evidence as
`detected-incomplete`, with task and trace-quality failure while retaining controller
completion.

The result also exposed one lifecycle-label defect. The collector's exit code 4 means
that it finalized an incomplete trace, but the Linux backend treated every nonzero
exit as failure to stop. This added the false `collector-stop-failed` label even
though the final health record and evidence file were sealed. Tests now distinguish:

- exit 0: finalized clean trace;
- exit 4: finalized incomplete trace;
- timeout, aborted finalization, unexpected exit, or standard-output contamination:
  collector stop failure.

The C diagnostic likewise distinguishes `trace finalized incomplete` from a genuine
`shutdown failed` path. The specific trace checks—ring loss, count mismatch, missing
coordinator exit, and failed terminal health—remain separate categorical findings;
they must not be summed as independent lost-event amounts. Focused tests report 34
passes and the complete local suite reports 764 passes with 18 expected skips. The
collector must be rebuilt and D062d rerun unchanged on White Lion to confirm that the
false lifecycle label disappears while the exact loss accounting remains.

The rebuilt collector passed that unchanged rerun. The kernel again observed 769
events, with 30 submitted and written plus 739 ring reservation failures. The
validation result contains `ring-reservation-loss`, `event-count-mismatch`,
`coordinator-exit-missing`, and `terminal-health-failed`, but no
`collector-stop-failed`. Its diagnostic now reports `trace finalized incomplete
status=13`. D062d is therefore complete: AMBIT detects, accounts for, seals, and
rejects a known-incomplete real-platform trace without mislabeling orderly collector
finalization as a lifecycle failure.
