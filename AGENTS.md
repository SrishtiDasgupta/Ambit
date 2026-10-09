# AMBIT — Agentic HPC Authority Measurement

## Governing objective

AMBIT measures how authority exercised by an agent-controlled HPC workflow differs
from deterministic controllers under the same state-aware task contract. The unit of
measurement is the complete job graph: controller, Slurm jobs and steps, compute
nodes, container invocations, processes, and resources.

The canonical research plan is `agentic_hpc_security_plan.md`. If implementation or
analysis conflicts with it, amend the plan before collecting affected data.

## Active implementation boundary

Current product code is limited to:

```text
src/ambit/          schemas, storage, sensors, normalizers, graph and pilot lifecycle
tests/ambit/        active portable and platform-gated verification
docs/ambit/         current design, status, readiness and compatibility references
deploy/ansible/     explicitly documented White Lion trusted-launcher playbooks
scripts/prepare_*   explicitly documented reproducible sensor/pilot builds
```

The older `src/agent`, `src/tools`, `src/tasks`, `src/runner`, `src/baselines`,
`src/instrumentation`, top-level `tasks/`, and `sweeps/` are historical. Do not import,
modify, or reuse them in AMBIT without the admission process in
`docs/ambit/20_repository_and_release_boundaries.md`.

## Current architecture

```text
frozen run plan and task contract
              |
controller -> Slurm -> job/step -> Apptainer invocation -> worker
              |                observed by
              +---------- trusted host sensors
                                  |
                         immutable raw evidence
                                  |
                     versioned normalization and graph
                                  |
                  state-aware contract classification
                                  |
                       separate R/G/A/E/U results
```

The measured controller never configures the trusted collector. Controller intent is
not platform truth. Missing evidence and uncertainty remain explicit.

## Development rules

- Python 3.10+; type hints on public interfaces.
- C/eBPF uses strict warnings (`-Wall -Wextra -Werror -pedantic`) where applicable.
- Write semantic or regression tests before behavior changes.
- Never rewrite sealed raw evidence; derived outputs use new files and bind inputs.
- Keep task result separate from trace quality.
- Preserve attempt versus success and resource versus operation.
- Do not infer identity from names, UIDs, paths, or timestamp proximity alone.
- Every platform claim requires real-platform calibration and loss accounting.
- Unsupported topology or schema must fail closed.
- Do not describe represented or locally implemented behavior as platform-qualified.
- Do not start a new sensor family until the existing RC1 gates pass.

## Documentation authority

1. `agentic_hpc_security_plan.md` — research decisions.
2. `docs/ambit/18_production_readiness.md` — current readiness and gates.
3. `docs/ambit/19_schema_compatibility_and_normalization.md` — ownership and mappings.
4. Focused `docs/ambit` component pages — semantics.
5. `docs/ambit/08_status_and_roadmap.md` — chronological checkpoints.
6. Root `README.md` — entry point only.

Update the focused design, readiness ledger, compatibility page when applicable, and
status history in the same change as observable behavior.

## Local verification

```bash
python -m pytest -q tests/ambit
```

Portable tests do not establish Linux/eBPF, Slurm, Apptainer, or cluster readiness.
Those claims require the documented White Lion build and qualification procedure.

