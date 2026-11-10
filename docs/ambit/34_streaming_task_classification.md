# Streaming task-authority classification

[Documentation index](README.md) · [Readiness](18_production_readiness.md) ·
[Controller capture](33_controller_capture.md)

## Purpose and admission boundary

`task_authority_stream` classifies large canonical authority streams without
materializing the observations or resulting classifications as Python tuples.
`task_authority_stream_package` connects that engine to upstream semantic replay,
frozen task-authority contracts, exact dynamic bindings and replayed per-host state
packages. Neither component imports an application, selects a controller kind or
assigns permissions from a workload name.

Dynamic bindings are taken from a pinned package and independently replayed with
the existing generic binding verifier. Its frozen contract, run/task, completeness
and exact materialized values must agree. A bare operator-authored bindings file
or a resealed value substitution cannot enter this package interface.

Classification is separate from scientific admission. The result retains
`full_workflow_qualified=false`, `reachability_coverage=not-assessed` and
`platform_admission=separate-required`. It does not derive G, utility U, or a whole
R/G/A/E/U measurement. Counts of outside-contract observations are not counts of
distinct excess-authority units. Missing controller channels, uncertain identities,
untrusted workflow phases and incomplete graph coverage remain separate gates.
This implementation does not backfill the historical LAMMPS run's missing states.

## One classification algorithm

The tuple evaluator and stream evaluator share `_AuthorityClassifier`, including
selector matching, rule ambiguity, required/conditional grants, attempt versus
success, occurrence counters and unsatisfied-required-rule accounting. The original
batch contract/report schemas and evaluator version are unchanged. The stream
format is a separate representation with the same classification object per line.
Regression comparisons cover reordered inputs, failed and unknown outcomes,
missing identities, unrelated resources, two task identities and occurrence limits
spanning input files. Existing fixed-expectation batch tests remain in place.

Each source must have one canonical observation per line in strict record-ID
order and the declared SHA-256 and optional count. Global observation and source
operation IDs must be unique across sources. SQLite enforces both uniqueness
constraints and indexes deterministic `(timestamp, record_id)` ordering. Decimal
text plus its length retains the batch evaluator's nonnegative Python integer
ordering without narrowing time to SQLite's signed 64-bit integer range.

Sorting local timestamps does not synchronize hosts. State resolution uses only
the exact `(source_host, clock_domain_id)` timeline. Missing/mismatched clocks and
uncorroborated intervals produce unresolved classifications. For a unique matching
rule with an occurrence limit, matching attempts must belong to one host clock.
The stream path refuses an incomparable-clock budget before publishing output;
it cannot decide which host's attempt exceeded the budget from local timestamps.
Unlimited rules and limited rules whose actual matches remain on one host clock
can be evaluated in a multi-host timeline set.

## Memory, disk and failure behavior

The in-memory state grows with contracts and host timelines, not event count.
SQLite has an 8 MiB page cache; observation payloads, uniqueness indexes and ordering
live in disposable disk scratch. `--scratch-root` places the database on a selected
existing filesystem; SQLite temporary sort files follow its platform policy.
Classification writes one JSONL row at a time. Source ingestion and all digest,
count, ordering, duplicate, identity and clock-budget checks precede output opening.
Source bytes and implementation identities are checked again before package sealing.
Scratch is disposable; failed evidence prefixes remain available for diagnosis.

The package publishes a fresh `<destination>.partial` and refuses existing final
or partial boundaries. It retains the frozen contract/bindings, source-binding
document, replayed timeline set, classification stream and summary. A checksum
manifest is written last, then the private prefix is renamed to its final name.
The manifest binds file contents, not disposable database layout. Stable output
does not depend on SQLite page layout or replay worker scheduling.

Independent verification requires the external manifest pin, the original upstream
packages, trusted source adapter, reconstructor and runtime epoch. It repeats
upstream replay and rebuilds every derived payload in scratch, comparing the whole
manifest. Resealing a changed summary, classification or timeline is insufficient.
An upstream failure cannot be replaced by a claimed stream digest or saved pass.

## Native-run bridge and operator interface

`RegisteredNativeRunAuthoritySourceAdapter` checks the registry's frozen task and
contract SHA-256 before derivation. It reuses the existing all-registered-step
verifier and shared-run assembly verifier. Each registered step contributes its
execution and resource streams; the shared assembly is replayed once per run.
The default two workers apply to independent step replay. Classification has one
shared rule counter across the complete ordered input; it is not split into
independently counted chunks. The shared assembly's existing verifier still
materializes that smaller assembly; it must not be used as a bulk worker-stream
container to bypass the streaming boundary.

The ordinary postprocessing CLI is `src.ambit.native_run_task_authority_cli` with
`create` and `verify`. Ansible is not a submission or evaluation requirement.
Both actions take the existing native-run source/custody/derivation/shared-assembly
paths and manifest pins, the exact projector/assembler/reconstructor sources,
runtime archive and its SHA-256, optional `--workers`, and optional `--scratch-root`.
Creation additionally requires:

| Argument | Purpose |
| --- | --- |
| `--run-id` | Exact registered run |
| `--contract`, `--contract-sha256` | Frozen canonical task-authority contract |
| `--bindings-package`, `--bindings-manifest-sha256` | Independently replayable complete dynamic-binding package |
| `--workflow-state DIRECTORY MANIFEST_SHA256` | One replayable state package per host clock; repeat as needed |
| positional destination | Fresh private output boundary |

Verification uses the published directory and `--manifest-sha256`; its retained
source binding selects the original state packages. The observation adapter is
fixed by trusted CLI code. Input JSON cannot import or select arbitrary Python.
All loaded AMBIT dependencies must come from the pinned runtime archive. API users
can supply another trusted workload-neutral source adapter, which must replay its
original evidence and return exact streams/provenance; input documents are not
adapter code.

Use a new archive and supported derived-input epoch after changing implementation.
Do not substitute a new hash into an old producer receipt. The original receiver
and its successful nominal qualification remain pinned to their original archives.
Real-platform evaluator qualification, corroborated state production, other
controller authority channels and complete reachability remain required before
scientific comparative claims. The supplied portable tests have not been run by
the agent.

The first user-reported focused run had 49 passes and two test-harness failures.
The local test-only correction restores sealed modes after modifying a disposable
binding fixture and requires the semantic replay error. Archive help checks now
exercise top-level, create and verify separately. Runtime permissions and semantic
rejection checks were not relaxed. Retesting is pending.
