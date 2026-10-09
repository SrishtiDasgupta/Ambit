# Pilot-to-Generic Evidence Package Adapter

[Previous: Production foundation and recovery](21_production_foundation_and_recovery.md) ·
[Documentation index](README.md) ·
[Readiness authority](18_production_readiness.md)

This document owns the Phase 2 adapter that preserves a completed pilot run inside
the generic AMBIT evidence-package contract. The adapter is implemented and covered
by portable tests. It is not yet White Lion verified and it does not manufacture the
seven-channel compatibility evidence that a complete experiment requires.

## 1. Why a separate package is required

The pilot lifecycle and generic lifecycle both use `run-outcome.json`, but the two
files have different schemas and meanings:

```text
pilot evidence root                         generic package root
-------------------                         --------------------
run-outcome.json                            run-outcome.json
ambit.pilot-harness-outcome/v0.1|v0.2       ambit.run-outcome/v0.1
       |                                           |
       | exact bytes copied, never renamed         | describes adapter result
       +-------------------------------> source/pilot/run-outcome.json
```

Overwriting or relabelling the pilot outcome would destroy its original meaning.
The adapter therefore publishes a new directory and retains every pilot source file
under `source/pilot/` with the same relative path and SHA-256 digest.

## 2. Trust boundary and data flow

The compatibility manifest is an input, not something inferred from incomplete
pilot evidence. In particular, the adapter refuses a manifest for another run and
does not invent identities for unimplemented sensor channels.

```text
  completed pilot tree       supplied compatibility manifest
           |                              |
           v                              v
  +------------------+          +-------------------+
  | strict pilot     |          | canonical decoder |
  | chain validation |          | + run-ID check    |
  +--------+---------+          +---------+---------+
           |                              |
           +---------------+--------------+
                           v
                 +--------------------+
                 | source-tree audit  |
                 | regular files only |
                 | no symlinks        |
                 | no *.partial       |
                 +---------+----------+
                           |
                           v
               hidden same-filesystem partial
                           |
        +------------------+-------------------+
        | copy exact source bytes              |
        | write generic plan                   |
        | write source-validation report       |
        | index every copied source file       |
        | write generic outcome                |
        +------------------+-------------------+
                           |
                           v
                 independent package verifier
                           |
                  VERIFIED | REJECTED
                           |
                           v
                 atomic final publication
```

The package is never published if source validation, copying, generic construction,
or the independent self-check fails. Source artifacts are hashed and copied in fixed
1 MiB chunks, so memory use does not grow with evidence-file size.

## 3. Source validation performed

Before copying, the adapter uses the strict pilot process-evidence loader to verify:

- canonical pilot outcome and source-directory run identity;
- bound job- and step-verification manifests;
- every member size and digest in those manifests;
- consistent Slurm job, node, step, cluster, and process identities;
- bound collector-terminal manifest and members;
- clean collector terminal disposition and exact process-stream digest;
- valid process context, lifecycle records, health records, and event count; and
- v0.2 parent evidence when the job/step verification schemas declare it.

For a pilot v0.2 outcome, the adapter additionally requires exactly one
`apptainer-invocation-*` directory. It verifies the canonical invocation manifest,
its outcome-bound digest, qualified disposition, run identity, every indexed file,
and the absence of unindexed regular files. A v0.1 pilot is retained with the
explicit status `not-applicable-legacy-outcome`; it is not silently promoted to
v0.2.

The adapter then audits the complete source tree. Symlinks, non-regular entries,
retained partial files, path escapes, and files that change during assembly are
fatal. The audit covers files that the process-specific loader does not interpret;
those bytes are preserved and indexed, but their domain semantics are not claimed to
have been independently re-evaluated by this adapter version.

The portable journal verifier is now implemented as a separate trust-boundary
component. It deliberately does not require the root ownership and modes enforced by
the live journal store, because those properties do not survive an ordinary archive
transfer. It instead requires the properties that must survive transport:

```text
harvested journal directory
          |
          +-- exact NNNNNN-phase.json topology
          +-- regular, non-symlink records
          +-- canonical transition bytes
          +-- contiguous sequence and legal state machine
          +-- complete previous-record SHA-256 chain
          +-- terminal collector-sealed -> completed pair
          `-- exact identity/evidence binding to pilot outcome
```

The adapter calls this verifier before it reads the supplied compatibility manifest
or creates an assembly partial. A missing, incomplete, changed, noncanonical, or
outcome-inconsistent journal is therefore a package-acceptance failure, not merely a
diagnostic finding.

Portable workload-completion verification is also implemented as a separate
component. It decodes the canonical deployment plan retained by preflight evidence,
checks its digest/run/nonce binding to the pilot outcome, and copies the exact
completion topology into a new private temporary directory. It then uses the same
semantic verifier as the live store:

```text
harvested workload-completion/ + preflight/deployment-plan.json
                              |
                    exact topology + stable copy
                              |
                              v
                    private 0700/0400 snapshot
                              |
          +-------------------+--------------------+
          | verify manifest and every member       |
          | reproduce normalized Slurm accounting  |
          | rerun deterministic task validation    |
          | reevaluate workload completion          |
          +-------------------+--------------------+
                              |
                              v
                compare manifest digest to outcome
```

The source topology and every source digest are checked again after copying, so a
mutable transport tree cannot silently change while the private snapshot is made.
The adapter invokes this verifier unconditionally after journal validation and before
reading the supplied compatibility manifest. Missing plan/completion evidence,
nonreproducible accounting or task results, and outcome-binding failures therefore
prevent package construction.

## 4. Published layout

```text
GENERIC_RUN_ROOT/
|-- run-plan.json
|-- compatibility-manifest.json
|-- evidence-manifest.json
|-- run-outcome.json
|-- derived/
|   `-- pilot-source-validation.json
`-- source/
    `-- pilot/
        |-- run-outcome.json              original pilot outcome
        |-- job-verification/...
        |-- step-verification/...
        |-- collector-terminal/...
        |-- apptainer-invocation-*/...    required and verified for v0.2
        `-- every other original source file
```

The generic run plan describes the deterministic post-harvest adaptation operation.
Its frozen input is the copied pilot outcome. The evidence manifest indexes every
copied source file. The v0.2 validation report records the source outcome
schema/digest, source file count, process event count, verified anchors and parent
links, invocation-validation status, complete outcome-bound journal validation, and
reproduced outcome-bound workload-completion validation.

The generic outcome has `task_result=pass` because the **adapter validation task**
completed, not because AMBIT has reclassified the scientific workload. Its
`trace_quality=qualified` means the narrow pilot chain accepted by this adapter was
qualified. Scientific task correctness remains owned by the original pilot task
evidence and later experiment-level interpretation.

## 5. Evidence role mapping

The generic manifest retains coarse source ownership without changing bytes:

| Pilot path | Generic source role |
|---|---|
| `collector-active/`, `collector-terminal/` | `active-sensor` |
| `apptainer-invocation-*` | `container-runtime` |
| `journal/` | `controller-journal` |
| `preflight/`, job/step verification, Slurm accounting | `scheduler` |
| all other pilot files | `experiment-harness` |

These roles describe provenance. They do not imply that the adapter semantically
normalizes every copied artifact.

## 6. Publication state machine

```text
 START
   |
   v
VALIDATE SOURCE ---- failure ----> no final package
   |
   v
ACQUIRE EXCLUSIVE LOCK -- busy --> reject
   |
   v
BUILD HIDDEN .partial ---- error -> remove partial, no final package
   |
   v
RE-AUDIT SOURCE -------- changed -> reject
   |
   v
INDEPENDENT SELF-CHECK - reject --> no final package
   |
   v
ATOMIC RENAME
   |
   v
PUBLISHED (write once)
```

An existing final destination is always rejected. The source tree is read-only. The
operator can run the generic recovery inspector on a published package and the
independent verifier can later publish `evidence-verification.json` with the chosen
verification identity.

## 7. Operator command

Install the package or invoke the module entry point, then supply three absolute
paths. The destination parent must already exist and the final destination must not.

```bash
ambit-assemble-pilot-package-v01 \
  /absolute/path/to/pilot-run \
  /absolute/path/to/compatibility-manifest.json \
  /absolute/path/to/generic-parent/run-id
```

The command prints only the package path, run ID, source-file count, invocation
validation status, and evidence-manifest digest. Exit status is `0` on publication,
`2` for a rejected source or existing destination, and `64` for unsafe relative-path
invocation.

After assembly:

```bash
ambit-inspect-run-v01 /absolute/path/to/generic-parent/run-id

ambit-verify-evidence-v01 \
  /absolute/path/to/generic-parent/run-id \
  /absolute/path/to/generic-parent/run-id/evidence-verification.json \
  --verification-id verification-001
```

## 8. Current status and next acceptance boundary

Implemented now:

- explicit pilot/generic outcome separation;
- strict pilot process-chain and v0.2 invocation verification;
- complete safe source-tree enumeration;
- byte-identical private copies and source-role indexing;
- canonical generic plan, validation report, manifest, and outcome;
- independent pre-publication package verification;
- exclusive, write-once, atomic final publication; and
- adversarial portable tests for tampering, symlinks, retained partials, mismatched
  compatibility identity, duplicate publication, and invocation inconsistency.

The adapter has 15 focused passing tests. The portable journal verifier adds seven
focused tests covering valid transport, gaps, unknown files, symlinks, changed
records, and outcome-digest substitution. The portable workload-completion verifier
adds six cases covering complete semantic reproduction, transported modes, changed
members, symlinks, unindexed files, and plan/outcome substitution. Full-suite counts
are recorded by CI and must not be inferred from these focused runs.

Still required before this closes the production integration gate:

1. complete and retain real qualification evidence for all fixed channels, then run
   the implemented fail-closed compatibility materializer against the frozen plan;
2. run clean, tampered, interrupted, and repeated adapter cases on White Lion;
3. invoke the durable independent verifier after harvest; and
4. connect recovery inspection to the operator wrapper before mutation.

The implementation is in `src/ambit/pilot_generic_package.py`, the command is in
`src/ambit/pilot_generic_package_cli.py`, and focused tests are in
`tests/ambit/test_pilot_generic_package.py` and
`tests/ambit/test_pilot_generic_package_cli.py`. Portable journal verification is in
`src/ambit/pilot_portable_journal.py`, with focused tests in
`tests/ambit/test_pilot_portable_journal.py`. Portable workload-completion
verification is in `src/ambit/pilot_portable_workload_completion.py`, with focused
tests in `tests/ambit/test_pilot_portable_workload_completion.py`.
Compatibility materialization is in
`src/ambit/compatibility_manifest_materializer.py`; its tests prove that missing,
changed, unqualified, plan-mismatched, and symlinked channel inputs cannot publish a
manifest.
