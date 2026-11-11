# AMBIT Repository and Release Boundaries

[Previous: Schema compatibility and normalization](19_schema_compatibility_and_normalization.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document defines which repository material belongs to the current AMBIT system.
It preserves prior research without allowing historical code, tasks, or results to
silently enter the redesigned experiment.

## 1. Repository zones

### Complete archive import checks — 2026-11-11

The complete Python archive builder checks explicit static internal module imports
against the exact source bytes collected for the archive before publishing an
executable. A missing internal module or invalid source fails the build and names
the importing file. Merely matching the archive inventory to an incomplete checkout
is insufficient. This check does not resolve dynamic imports or imported symbols;
the qualification entry points also have isolated archive regressions using
`-I -S`, an unrelated working directory and the deployed runpy bootstrap.

Publish newly added source files as well as their importers before rebuilding on
White Lion. Retain failed builds/qualification evidence and use a fresh build label.
These packaging checks do not establish native platform qualification.

```mermaid
flowchart LR
    subgraph Active[Active AMBIT product]
      SA[src/ambit]
      TA[tests/ambit]
      DA[docs/ambit]
      AA[deploy/ansible]
      PA[current prepare scripts]
    end
    subgraph Historical[Historical implementation]
      OLD[src/agent, tools, tasks,<br/>runner, baselines, instrumentation]
      SW[tasks and sweeps]
    end
    subgraph Papers[Historical results and paper material]
      RES[analysis and result directories]
      NOTES[older docs and notes]
    end
    subgraph Private[Private external evidence]
      WL[White Lion immutable archives]
      DER[local derived artifacts]
    end

    Historical -. no implicit dependency .-> Active
    Papers -. context only .-> Active
    Private -. digest-bound inputs only .-> Active
```

### Active product

The active implementation consists of:

- `src/ambit/**`;
- `tests/ambit/**`;
- `docs/ambit/**`;
- `deploy/ansible/**` playbooks explicitly referenced by current AMBIT documentation;
- current `scripts/prepare_*` build scripts referenced by those documents; and
- `agentic_hpc_security_plan.md` as the governing research plan.

### Historical implementation

The old agent, tools, tasks, runners, baselines, LD_PRELOAD instrumentation, task YAML,
and sweep definitions remain useful research history. They are not current AMBIT
production code and are not shipped in the AMBIT distribution.

Historical code may be migrated only through this admission process:

1. identify the current AMBIT requirement it satisfies;
2. write or amend the owning design document;
3. remove assumptions from the earlier experiment;
4. add current schemas, immutable evidence, and strict tests;
5. place the admitted implementation under `src/ambit`; and
6. pass the normal readiness gates.

Copying or importing historical code without this review is forbidden.

### Historical data and papers

Earlier results, figures, notes, and task designs are preserved. They cannot be pooled
with new AMBIT data. They may motivate hypotheses or explain the repository history,
but they do not qualify a new sensor or support a new architecture claim.

### Private evidence

Large cluster evidence remains outside Git. Git stores schemas, validators, derivation
code, and documentation. A cited private evidence package must have:

- immutable source artifacts;
- a checksum manifest;
- platform and code provenance;
- an evidence identifier used in documentation; and
- independently reproducible derived outputs where the claim depends on derivation.

## 2. Authority hierarchy

When documents conflict, use this order:

```text
1. agentic_hpc_security_plan.md         governing research decisions
2. docs/ambit/18_production_readiness   current readiness and release gates
3. docs/ambit/19_schema_compatibility   current mapping and ownership decisions
4. focused docs/ambit design page       component semantics
5. docs/ambit/08_status_and_roadmap     chronological checkpoint summary
6. root README                           concise entry point
7. historical documents and notes       context only
```

If an implementation decision conflicts with the governing plan, amend the plan
before collecting affected experimental data. Status prose never overrides a frozen
schema or already sealed evidence.

## 3. Release contents

The Python distribution includes only `src.ambit` packages. The project repository
may retain historical packages, but installation of AMBIT must not make those modules
part of its supported API.

The supported interfaces are versioned artifacts and commands, not every internal
Python class. A release contains:

- schema and storage modules required to read its evidence;
- normalizers and graph builders required for its declared pipeline;
- portable command-line entry points;
- C/eBPF source and reproducible build scripts for qualified sensors;
- deployment/runbook material for its frozen platform scope;
- compatibility and readiness documentation; and
- the tests used to verify those claims.

Calibration campaign internals may remain internal APIs. Their preserved outputs and
validators remain supported for the evidence epochs that cite them.

## 4. Release state machine

```mermaid
stateDiagram-v2
    [*] --> Development
    Development --> Candidate: portable suite passes
    Candidate --> PlatformQualified: target build and calibration pass
    PlatformQualified --> RC1: pilot spine passes 3 verified repeats
    RC1 --> ExperimentEpoch: all 7 channels, manifest, task, state, and contract qualify
    ExperimentEpoch --> Frozen: data collection begins
    Frozen --> Superseded: planned new epoch
    Candidate --> Rejected: validation failure
    PlatformQualified --> Rejected: integration or lifecycle failure
    RC1 --> Rejected: reproducibility failure
    Rejected --> Development: corrected version
```

Once an experiment epoch is frozen, code or configuration changes create a new epoch.
They never mutate the definition of runs already collected.

Here `RC1` means the narrow `pilot-spine` compatibility scope. It proves the existing
process/filesystem/Slurm/Apptainer vertical slice is reproducible and therefore
unlocks the remaining sensor work. It is not an abbreviation for the full
seven-channel compatibility manifest and does not authorize experimental data
collection. The exact gate is recorded in
[pilot RC1 repeat acceptance](23_pilot_rc1_repeat_acceptance.md).

## 5. Release naming and compatibility

Until a public release exists, use explicit candidate identities such as:

```text
AMBIT RC1
code commit: <full Git commit>
bundle: ambit-common-hpc-sensor-bundle/0.1
compatibility epoch: white-lion-cpu-<date>-<digest-prefix>
```

Do not use one project version to imply compatibility across different kernels,
sensor configurations, or runtime profiles. The compatibility manifest carries that
information.

## 6. Documentation topology

```mermaid
flowchart TB
    PLAN[Canonical research plan]
    READY[18 Readiness authority]
    COMPAT[19 Compatibility and normalization]
    REPO[20 Repository and release boundary]
    ARCH[03 Architecture and trust]
    EVID[04 Evidence and graph]
    SENSOR[05-17 Focused sensor and pilot docs]
    STATUS[08 Chronological status]
    ROOT[Root README]

    PLAN --> READY
    PLAN --> COMPAT
    READY --> REPO
    COMPAT --> ARCH
    COMPAT --> EVID
    ARCH --> SENSOR
    EVID --> SENSOR
    SENSOR --> STATUS
    READY --> STATUS
    READY --> ROOT
```

Focused documents own semantics. The readiness ledger owns current labels. The
roadmap owns history. The root README is an entry point and must not become a second
status authority.

## 7. Documentation maintenance rule

A change that affects observable behavior must update, in the same commit:

1. the focused component document;
2. the readiness ledger;
3. the compatibility matrix when a schema or mapping changes;
4. status history when a platform checkpoint is reached; and
5. the root README only when public scope or operation changes.

Exact transient test counts belong in validation records or release notes. Active
design pages should say which suites pass without embedding counts that become stale
after every new test.

