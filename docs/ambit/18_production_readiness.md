# AMBIT Production Readiness and Release Gates

[Previous: Filesystem sensor semantics](17_filesystem_sensor_semantics.md) ·
[Documentation index](README.md) ·
[Next: Schema compatibility and normalization](19_schema_compatibility_and_normalization.md)

This document is the single readiness authority for the active AMBIT implementation.
It distinguishes code existence, platform qualification, integration, and experimental
readiness. Detailed historical evidence remains in the sensor and pilot documents;
this page records the current conclusion.

## 1. Meaning of production-ready

In this project, *production-ready* means ready to collect defensible research data
within an explicitly frozen platform and topology. It does not mean a general-purpose
site service or support for every Linux, Slurm, or container configuration.

A component is production-ready for a declared scope only after all ten gates pass:

| Gate | Required evidence |
|---|---|
| G1 Semantics | Versioned observable, non-observables, identity rules, and failure meanings |
| G2 Implementation | Complete producer/adapter, strict decoder, storage, and terminal result |
| G3 Portable verification | Unit, adversarial, canonicalization, and malformed-input tests |
| G4 Linux build | Reproducible strict compilation on the target Linux toolchain |
| G5 Platform qualification | Positive, negative, scope, concurrency, and loss cells on the real platform |
| G6 Lifecycle | Readiness, bounded stop, drain, cancellation, timeout, crash, and partial-evidence handling |
| G7 Evidence | Private immutable artifacts, hashes, manifests, provenance, and explicit zero/failure outcomes |
| G8 Bundle integration | Frozen channel plan, terminal channel outcome, and bundle qualification |
| G9 Interpretation | Versioned normalization into canonical operations and supported graph assertions |
| G10 Operations | Reproducible runbook, compatibility manifest, cleanup, and recovery procedure |

Passing G1–G3 means **implemented**, not production-ready. Passing G1–G7 means
**platform-qualified**. A component becomes **experiment-ready** only after G8–G10.

```mermaid
stateDiagram-v2
    [*] --> Represented
    Represented --> Implemented: G1-G3 pass
    Implemented --> PlatformQualified: G4-G7 pass
    PlatformQualified --> Integrated: G8-G9 pass
    Integrated --> ExperimentReady: G10 passes
    Represented --> Rejected: semantics conflict
    Implemented --> Rejected: build or calibration failure
    PlatformQualified --> Quarantined: loss or lifecycle failure
    Integrated --> Quarantined: incompatible epoch
    Quarantined --> Implemented: corrected version, new evidence
    ExperimentReady --> Superseded: new schema or platform epoch
```

Failures never move old evidence forward. A correction creates new code, a new build,
and new qualification evidence while the failed evidence remains immutable.

## 2. Readiness labels

These exact labels are used throughout current documentation:

- **Historical:** preserved pre-AMBIT material; not accepted by current experiments.
- **Represented:** a schema or design can express the concept.
- **Implemented:** code and portable tests exist.
- **Production candidate:** intended runtime code exists but real qualification is incomplete.
- **Platform-qualified:** verified on a named platform for a frozen scope.
- **Integrated:** participates in the common bundle and derived graph.
- **Experiment-ready:** all ten gates pass for a named experiment epoch.
- **Planned:** required by the current design but implementation has not started.

These labels are monotonic only within one version and platform epoch. A kernel,
Slurm, runtime, schema, scope, or configuration change may require requalification.

## 3. Current component ledger

Status as of 2026-10-12, after the first dual-sensor recovery-cell attempt:

| Component | Current label | Passed gates | Qualified scope | Blocking work |
|---|---|---|---|---|
| Run artifacts and canonical storage | Implemented | G1–G3, most of G7 | Platform-independent schemas and private write-once files; completed pilot source can be preserved in a separate generic package | Compose the remaining production paths and qualify assembly on White Lion |
| Compatibility manifest | Implemented | G1–G3 | Exact seven-channel, platform, normalizer, graph, and optional contract identity; stable measurement epoch | Materialize from frozen pilot plan and verify on White Lion |
| Pilot-to-generic package adapter | Implemented | G1–G3, partial G7 | Strict pilot process chain, v0.2 invocation manifest, complete byte-preserving source copy, generic controls, atomic publication, and pre-publication self-check | Add portable journal/workload semantic checks, real compatibility materialization, and White Lion acceptance |
| Independent evidence verifier | Implemented | G1–G3 | Re-hashes generic run controls, frozen inputs, collected evidence, and validation report; rejects symlinks; adapter self-check uses it before publication | Integrate durable report after production harvest; White Lion clean/tamper/interruption acceptance |
| Recovery classifier and portable CI | Implemented foundation; pilot negative-cell verifier corrected from real evidence | G1–G3 | Read-only durable-milestone inspection; Python 3.10–3.12 and package-boundary workflow; exact dual-sensor witness-rejection checks | Rebuild the harness with locator/authority separation, execute and harvest a fresh White Lion negative cell, then wire generic classification after package assembly |
| Process-lifecycle sensor | Platform-qualified | G1–G7 | White Lion, Linux 5.15.0-194, cgroup v2, fork/exec/exit, exact or descendants, 256 KiB/100 ms pilot setting | Bundle adapter, final graph adapter, cancellation/timeout/multi-step acceptance cells |
| Slurm capture and reconciliation | Platform-qualified | G1–G7 | Slurm 25.05.3; one ordinary batch job, one allocated host, one explicit step, final accounting | Freeze rejection of arrays/requeue/heterogeneous jobs; bundle and graph integration |
| Apptainer invocation qualification | Clean path platform-qualified; recovery correction implemented locally | G1–G7 for the clean path; portable regression for candidate-location versus digest authority | Apptainer 1.5.1; one frozen SIF, one witness-qualified invocation, one worker command | Rebuild and qualify the corrected wrong-digest rejection path on White Lion; graph-input v0.2 integration and failed-launch cells |
| Pilot harness v0.2 | Platform-qualified pilot spine; production dual-sensor wiring implemented | G1–G7 plus portable source-bound filesystem planning, CLI admission, Ansible staging/reverification, mandatory dual activation, cleanup, runtime liveness propagation, release validation, canonical filesystem finalization, and a terminal-set digest binding both channels | `coordinate-job-v02` requires the source-bound filesystem plan; both collectors must start and remain alive before release; checkpoints examine both; every terminal path attempts both stops; a completed run binds both terminal manifests | Run White Lion clean/failure/recovery dual-channel acceptance, harvest it, and compose the generic bundle |
| Process/task ancestry projection | Implemented and evidence-replayed | G1–G3, G9 for its narrow source set | Run 009/010 sealed process evidence | Compose with qualified invocation and resource operations in one graph version |
| Common sensor bundle v0.1 | Implemented contract | G1–G3 | Seven fixed channels and terminal outcome semantics | Concrete channel adapters and end-to-end lifecycle |
| Filesystem raw schema and storage | Implemented | G1–G3 | Fourteen representable operation kinds | Do not confuse representability with observed coverage |
| Filesystem `openat` collector and graph chain | Platform-qualified collector; integrated lifecycle; canonical normalizer, conservative process join, source-bound resource/assertion projection, and sealed structural composition implemented | G1–G8 and narrow G9 normalization/join/projection/composition | White Lion frozen build and 29-cell matrix; run 014 retained 1,313 operations, 647 resources, both initiator strengths, 12/12 used process endpoints resolved, and all 2,026 composed elements accounted | Recovery acceptance, overhead characterization where claimed, and RC1 repeats |
| Network/service sensor | Planned | None | None | Semantics, capability probe, implementation, calibration |
| Credential-context channel | Represented | G1 at bundle level | Context and exposure labels only; never a duplicate operation source | Privacy model, snapshot producer, calibration, carrier join |
| Device/accelerator sensor | Planned | None | None | White Lion 2/GPU capability probe and implementation |
| Workflow-state reconstruction | Planned | Golden concepts only | None | Versioned state machine and evidence joins |
| Task-authority contract/evaluator | Planned | Golden concepts only | None | Contract serialization, validator, and classification |
| R/G/A/E/U measurements | Planned | Research definition only | None | Qualified bundle, graph, state, and contract inputs |
| Scientific CPU/GPU tasks | Planned | None | Current CSV task is an instrumentation pilot only | Application selection, task oracle, fault and contract |
| Current agent treatment | Historical implementation only | None in AMBIT | None | Rebuild after deterministic experiment path is reproducible |

No complete AMBIT experiment epoch is currently experiment-ready. The strongest
existing unit is the process/Slurm/Apptainer pilot spine, which is platform-qualified
for its narrow topology but not yet a complete sensor bundle.

## 4. Frozen RC1 scope

The first release candidate is deliberately narrow:

```text
one immutable run plan
    |
    +-- one Slurm cluster: white-lion
    +-- one ordinary batch job
    +-- one allocated compute host
    +-- one explicit srun step
    +-- one witness-qualified Apptainer invocation
    +-- one deterministic worker command
    +-- process + Slurm + Apptainer + filesystem channels
    +-- explicit outcomes for the other declared bundle channels
```

RC1 rejects rather than guesses about:

- job arrays, heterogeneous jobs, federation, requeue, and elastic resize;
- more than one allocated host;
- more than one qualified container invocation;
- nested or unplanned steps;
- unsupported runtime or schema versions; and
- any sensor epoch without matching qualification evidence.

These are scope limits, not permanent architectural limits. A later version can add
them with new schemas and platform evidence.

## 5. RC1 component and evidence flow

```mermaid
flowchart TB
    Plan[Immutable run plan]
    Admin[External Ansible launcher<br/>trusted administrator]
    Coord[Per-node root coordinator]
    Proc[Process collector]
    Fs[Filesystem collector]
    Slurm[Slurm adapter]
    App[Apptainer qualifier]
    Bundle[Common bundle sealer]
    Norm[Versioned normalizers]
    Graph[Job graph v0.2]
    Verify[Evidence verifier]

    Plan --> Admin --> Coord
    Coord --> Proc --> Bundle
    Coord --> Fs --> Bundle
    Coord --> Slurm --> Bundle
    Coord --> App --> Bundle
    Bundle --> Norm --> Graph
    Bundle --> Verify
    Graph --> Verify
```

The controller and workload never configure these trusted components. They may cause
observable activity, but configuration, scope, versions, and evidence locations come
only from the frozen plan and trusted launcher.

## 6. Phase 0 through RC1 gates

```mermaid
flowchart LR
    P0[Phase 0\ncoherent specifications] --> P1[Foundation\nCI, compatibility, recovery]
    P1 --> P2[Existing spine\nprocess + Slurm + Apptainer]
    P2 --> P3[Filesystem\nqualification + integration]
    P3 --> RC[RC1\nthree clean deterministic repeats]
    RC --> NEW[New sensor work]

    P0 -. blocks .-> P1
    P1 -. blocks .-> P2
    P2 -. blocks .-> P3
    P3 -. blocks .-> RC
    RC -. blocks .-> NEW
```

RC1 acceptance requires three fresh deterministic runs from clean state with:

1. byte-valid manifests and compatibility manifests;
2. one qualified outcome for every declared channel;
3. no unexplained loss, missing terminal state, or partial directory;
4. identical structural classification, allowing only declared runtime identities
   and timestamps to differ;
5. reproducible derived graph output from immutable inputs; and
6. successful independent archive verification.

## 7. Explicitly deferred production work

The following do not block RC1 or the core paper:

- a permanent per-node daemon;
- a Slurm SPANK/job-container plugin;
- a general multi-site installer;
- support for arbitrary Slurm topologies;
- a universal container-runtime normalizer;
- Enroot as a full second-runtime treatment; and
- a public stable Python API for every calibration helper.

Deferral prevents site engineering from displacing measurement validity. The run-
scoped administrator harness remains acceptable only while its limitations are stated
and its complete lifecycle is independently verified.

## 8. Change-control rule

Any change to a producer, schema, target kernel, Slurm version, Apptainer version,
scope rule, buffer size, drain interval, hook set, normalizer, or graph policy creates
a new compatibility epoch. Existing raw evidence remains valid for its recorded
epoch but is not silently pooled with the new one.

The implemented Phase 1 compatibility, resumable verification, recovery, and CI boundary is
specified in [production foundation and recovery](21_production_foundation_and_recovery.md).
The implemented Phase 2 source-preserving assembly boundary is specified in
[pilot-to-generic package adapter](22_pilot_generic_package_adapter.md).
Portable implementation does not satisfy G10 until the production lifecycle uses
that boundary and its clean, rejected, and interrupted paths pass on White Lion.

## 9. Filesystem qualification gate passed on White Lion

The filesystem production candidate could move from G3 to G7 only through the frozen
29-cell campaign defined in
[filesystem sensor semantics](17_filesystem_sensor_semantics.md#16-frozen-production-qualification-campaign).
The campaign is deliberately one-node and sequential so that qualification tests
the sensor rather than campaign concurrency. Each cell proves cleanup before it can
be published; the aggregate outcome binds all 29 canonical result digests.

```text
local portable suite PASS
          |
          v
White Lion strict Linux build
          |
          v
29 real privileged cells on one compute node
          |
          +-- any cell fails --> retained .partial, component stays candidate
          |
          v
aggregate PASS + verified campaign checksums
          |
          v
G4-G7 platform qualification for the recorded compatibility epoch
```

Passing this gate does not yet make the channel experiment-ready. Pilot lifecycle
integration, common-bundle qualification, normalization, graph projection, and the
three clean RC1 repeats remain G8–G10 work.

Run `filesystem-sensor-qualification-20261009-004` passed this gate on
`white-lion-node3`. It sealed 29/29 passing cells, 29 result bindings, zero failures,
zero partial directories, and 263 verified campaign files. Its matrix digest is
`eab2e7c3d6c4ef72f5333b535e043855c1c17b2b51cc835a204cf246b52b9da0`; its outcome
digest is `3c0cf6faa4850b8b06659569166677581d80f4b19bdcebd817e9b9bb0863cbf3`.
The independent preservation package is readable and sealed by `SHA256SUMS` digest
`6df5d3f916a48020417d9ccb87a7d0f37814dffbc272f0dadb546d9128cd5f1d`.

## 10. Filesystem lifecycle integration checkpoint

The first clean dual-sensor lifecycle checkpoint is complete. Run
`ambit-identity-pilot-20261009-014`, job `14143`, started the qualified filesystem
and process collectors before releasing the batch gate, kept both alive through the
witness-qualified Apptainer invocation, stopped and evaluated both, and sealed their
manifest digests into one terminal-set record. The filesystem channel recorded 1,313
loss-free `openat` events; the process channel recorded 133 loss-free lifecycle
events. The deterministic task, invocation qualification, final Slurm accounting,
all 16 node archives, and the separately transferred shared-run archive passed.

This advances the filesystem channel through the first successful G8 lifecycle
composition for its recorded White Lion epoch. The subsequent source-bound replay
implements the narrow G9 `filesystem.open` normalization step and reproduces 1,313
records byte-identically. The following conservative join binds every operation to a
unique process, with exact task identity for 1,292 and explicit process-only identity
for 21. The pure graph-input stage then emits 1,313 assertions over 647 resources.
The source-bound manifest-last graph-input package also reproduces byte-identically.
Pure G9 composition with the structural graph is implemented and replayed. Sealed
composition/build accounting is also complete: two independent manifest-last
packages were byte-identical and account for all 2,026 included elements. The graph,
report, and manifest SHA-256 values are `48eb75b4…`, `1693ca2d…`, and `fa110a0e…`.
G10 remains open: recovery-path acceptance and three fresh structurally equivalent
RC1 repetitions are still required.

