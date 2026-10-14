# AMBIT Architecture and Trust Boundaries

[Previous: Glossary](02_glossary.md) · [Documentation index](README.md) ·
[Next: Evidence and job graph](04_evidence_and_job_graph.md)

This document describes the whole-system architecture, component responsibilities,
and trust boundaries. Sensor internals are in
[the process-sensor document](05_process_lifecycle_sensor.md); deployment details are
in [the deployment document](07_deployment.md).

## System context

```mermaid
flowchart TB
    subgraph Definition[Experiment definition plane]
        RP[Immutable run plan]
        TC[Task-authority contract<br/>planned]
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
        FS[Filesystem open sensor<br/>platform-qualified]
        NS[Network/service sensor<br/>planned]
        CS[Credential/environment sensor<br/>planned]
        DS[Device/GPU sensor<br/>planned]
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
        STATE[Workflow-state reconstruction<br/>planned]
        CLASS[Contract classification<br/>planned]
        METRIC[Authority measurements<br/>planned]
        RAW --> MAN
        RAW --> NORM --> CAN --> POL --> GRAPH
        GRAPH --> STATE --> CLASS --> METRIC
        MAN --> POL
        TC --> CLASS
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

    classDef planned stroke-dasharray: 5 5;
    class TC,NS,CS,DS,STATE,CLASS,METRIC planned;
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

The current White Lion-qualified process sensor observes only process fork, exec,
and exit. The separate filesystem `openat` producer/collector is platform-qualified
on White Lion after capability probing, exact-event calibration, and the complete
29-cell production campaign. It is not yet bundle-integrated and is not evidence for
filesystem operations other than `openat`. Neither component may be described as
network, credential, or device coverage.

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
