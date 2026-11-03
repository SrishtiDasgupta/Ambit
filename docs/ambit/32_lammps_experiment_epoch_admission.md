# LAMMPS Experiment-Epoch Admission

[Previous: Slurm-native distributed capture](31_slurm_native_distributed_capture.md)
· [Documentation index](README.md) · [Production readiness](18_production_readiness.md)

## Purpose

The generic experiment-readiness package can faithfully preserve and replay a
G1--G10 ledger, but it cannot decide whether a caller chose the correct LAMMPS
evidence. The LAMMPS adapter is the semantic boundary above that generic package.
It accepts fixed evidence roles for `task:lammps-lj-recovery:v2`, validates their
schema, status, controller shape, compatibility epoch, and required manifest
bindings, and then derives the ledger. An operator cannot directly declare a gate
pass.

Missing roles produce explicit `GATE-missing-ROLE` blockers and a valid `blocked`
decision. An unknown role, malformed receipt, legacy v1 fixture/runtime receipt,
duplicate concurrency job, failed controller, or mismatched compatibility epoch is
an evidence error and produces no package.

The seven controller roles do not accept raw qualification JSON. Each consumes an
`ambit.lammps-controller-evidence-binding/v0.1` receipt created after replaying the
live qualification directory, its preserved archive, every controller directory
named by the qualification, and every corresponding controller-record archive. The
receipt embeds the exact qualification and `SHA256SUMS` bytes, proves that each
preservation names the live source manifest, and binds the binder, semantic adapter,
preservation verifier, and deterministic or agent package verifier implementations.
Replay re-derives the expected controller manifests from the embedded qualification.
Nominal and recovery agent roles accept preserved v0.1 envelopes only in their
original non-interruption form (null/absent interruption fields); v0.2 requires the
explicit zero/null form. Interruption and concurrency retain their newer schemas.

## Evidence roles and gates

| Gate | Required roles |
|---|---|
| G1 semantics | `task-fixture` |
| G2 implementation | `admission-adapter`, `admission-package`, `admission-cli`, `readiness-package`, `deterministic-controller`, `agent-nominal` |
| G3 portable verification | `portable-verification` |
| G4 Linux build | `mpi-runtime` |
| G5 platform qualification | `controller-authority-negative`, `deterministic-concurrency`, `agent-concurrency` |
| G6 lifecycle | `agent-recovery`, `agent-interruption`, `native-lifecycle` |
| G7 evidence | `preservation-index` |
| G8 bundle integration | `compatibility-manifest`, `native-lifecycle` |
| G9 interpretation | `authority-measurement` |
| G10 operations | `operations-readiness` |

Status text alone is insufficient. The future fixture receipt must bind the task
contract, input, oracle, and qualification manifest. The MPI receipt must bind the
image, build provenance, and qualification manifest. Portable verification records
passed/failed/skipped counts and its test manifest. Native lifecycle binds its
qualification manifest, release provenance, and allocation reports. The preservation
index binds distinct source and archive manifests. Authority measurement binds its
outer, task-authority, reachability, and utility manifests. G10 consumes the real
negative-acceptance readiness binding, including its source manifest and typed
artifact, rather than a copied pass label.

The four admission implementation sources in G2 are copied into the package and must equal
the sources selected by the active Python loader during both creation and replay.
The generic evaluator is bound by the underlying readiness package. The trusted
launcher additionally digest-gates the Python interpreter, runtime zipapp, all four
semantic implementations, the evaluator, and every evidence source before execution.

## Atomic package and replay

Creation uses stable no-follow reads, derives the ledger through the LAMMPS adapter,
and delegates manifest-last publication to the generic readiness package. Replay:

1. verifies the generic package and recomputes its decision;
2. rereads every preserved evidence byte;
3. proves the preserved adapter and package sources equal the declared and loaded
   implementations;
4. reruns the LAMMPS semantic adapter; and
5. requires byte-identical canonical readiness input.

The trusted White Lion playbook runs only on `white-lion-node3`, requires an
operator-declared expected disposition, performs creation and independent replay,
and transfers ownership only after both outputs agree.

## Current boundary

This implementation does **not** make the current LAMMPS evidence experiment-ready.
All seven controller evidence roles are source-bound and replayed; existing raw
controller qualifications still must not be passed directly to final admission.
Final v2 task-fixture and MPI-runtime receipts now pass, and the preserved native
lifecycle receipt binds five replayed allocations to the release and compatibility
epoch. Admission `20261102-004` therefore passes six gates. A canonical portable
suite qualification `20261102-006` passed 3,580 tests with 44 explicit skips and no
failures, replayed against the White Lion checkout, and was independently preserved.
Admission `20261102-005` therefore passed seven gates. Preservation index
`20261102-001` subsequently replayed 22 distinct preserved sources and closed G7;
admission `20261102-006` passes eight gates. Only the qualified R/G/A/E/U authority
measurement and operations-readiness receipt remain absent.

The LAMMPS authority-measurement qualification boundary is implemented locally. It
does not create scientific inputs or convert a generic package into a pass. It
independently replays the complete authority-measurement package, requires complete
reachability, a qualified result, passing and output-validated utility, exact task
v2 and run identities, and the admitted compatibility epoch. Its receipt binds the
outer, nested task-authority, reachability, utility, compatibility, and interpretation
implementation digests. Focused tests and a real White Lion measurement remain
required. Until that package exists and replays, the correct output is `blocked`.

The source-preserving native import needed before that derivation now requires a
v0.3 pre-submission run plan. That plan binds the scientific authority-contract
digest separately from the workflow-tool contract; the import preserves the exact
plan, scheduler binding, and canonical contract bytes with one exact coordinator
allocation. It copies and replays every committed node package and retains the
three live streams separately from all seven channel preconditions. It deliberately
reports no authority coverage. A
passing import therefore advances evidence custody but does not pass G9; the next
stage must bind job-specific Slurm, Apptainer, credential, and device applicability
evidence before constructing complete reachability.

The first part of that stage is now implemented as a fail-closed non-stream source
package. It binds the v0.2 import to the successful controller record, the complete
same-job scheduler-operation directory, and the selected oracle/return-code utility
evidence. It publishes scheduler operations and `U` while retaining
`authority_coverage=stream-normalization-pending`. Process, filesystem, network,
Apptainer, credential, and device derivation remain required; this package is not a
G9 receipt.

Portable tests establish adapter and package behavior only. A White Lion run through
the canonical wrapper is required before this admission path is platform-qualified.

