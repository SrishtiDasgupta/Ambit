# Phase 2 — planning notes

Working notes for what follows the CANOPIE submission. Maintained as files so
they can be diffed and tracked; the earlier browser artifact is superseded and
should not be consulted.

**Status:** planning. No Phase 2 code written yet.
**Started:** 2026-08-17.

## Read in this order

| File | What it settles |
|---|---|
| [`00_product.md`](00_product.md) | What we are building and who for |
| [`01_landscape.md`](01_landscape.md) | Who else is in this space, what is contested, what is ours |
| [`02_openshell.md`](02_openshell.md) | The reference target and the two gaps in its policy language |
| [`03_privilege_model.md`](03_privilege_model.md) | Task / policy / access — the formal model, and its honest prior art |
| [`04_method_ablation.md`](04_method_ablation.md) | Layer ablation: the experimental method |
| [`05_studies.md`](05_studies.md) | The four studies, each with a test and a stated negative result |
| [`06_architecture.md`](06_architecture.md) | Seams, composition engine, record format, GUI |
| [`07_extensions.md`](07_extensions.md) | Ambit as a base framework: where it goes after Phase 2 |
| [`08_plan.md`](08_plan.md) | Two tracks, cut order, risks to resolve by email |
| [`09_delegation_build.md`](09_delegation_build.md) | **Start here to build.** First artifact, refactors, tests |
| [`10_new_repo.md`](10_new_repo.md) | `ambit` repo layout and conventions; draft README in [`new_repo_README.md`](new_repo_README.md) |

## The one-paragraph version

We build a **containment testbed**: point it at an agent, a task suite and a
set of sandbox compositions, and it reports what each isolation layer bought
you. The reference target is NVIDIA OpenShell, whose declarative policy file
doubles as our reference specification. The method is layer ablation. The four
studies measure what the policy language cannot express (delegation,
accelerators), what each layer marginally buys, and whether our instrument can
be trusted at all.

## Standing decisions

- Phase 1 is closed. `ws_canopie114s1.pdf` is submitted and final — do not
  propose edits to it.
- The old GPU metrics (GAS/GMVR/GIF) stay dead. The accelerator work is a
  different question; see `02_openshell.md`.
- NED/FSD/CES survive as paper metrics only. The product surfaces **sets**,
  not scalars; see `03_privilege_model.md`.
- OpenShell is the flagship adapter, never the only target.
