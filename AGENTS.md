# AMBIT — Agentic HPC Authority Measurement

## Before every cluster trial slot

After the preceding trial closes and before dispatching the next slot, clean up verified local replay copies and measure free space on login, workers and shared storage. Apply this to retries and repeats too. Save the per-host readings and relocation log with the slot. Dispatch only after the storage check passes. Follow the [between-slot storage procedure](review/isc27_v4/final_lammps/AUDIT.md#between-slot-storage-procedure).

## Governing ISC main-track scope — 2026-11-20

Measure how an agent-controlled Slurm workflow responds when the operator
narrows one worker access policy at a time. Follow the access and work that
go away or move elsewhere and measure scientific completion and cost.
Demonstrate a feasible route under every policy and use the fixed controller
as a reference. AMBIT evidence, including SPANK, supports the claims that
depend on it. Follow the [governing decision](agentic_hpc_security_plan.md#governing-isc-main-track-decision--effects-of-worker-access-policy-2026-11-20)
and [main-track evaluation protocol](docs/ambit/62_isc_attribution_evaluation.md#governing-isc-main-track-study).
This scope takes precedence over the earlier paper-work decisions below.

## Primary measurement scope — 2026-11-19

The user clarified that the paper's main result is attributed resource
activity. Use the job graph to explain which observed file, network and
supported credential accesses belong to the two LAMMPS paths. Report
evidence limits and retained failures. Timing is secondary. See Doc55 and
the active canonical plan, which supersede the earlier execution-only emphasis.

## Active scope after the native audit — 2026-11-19

The immediate paper result is a two-case comparison of orchestration and
distributed execution for one nominal LAMMPS CPU/MPI task. Use the verified
relationships, scientific checks and explicit source limits in Doc54 and
the active canonical scope. Treat the retained cases as descriptive.
Prepare a frozen prospective definition before estimating repeatability.
Comprehensive resource, credential and authority analysis is outside
the immediate result.

## Latest testing decision — 2026-11-19

The user removed arbitrary small testing count cutoffs. The next agent-only test
uses the explicit versioned time-bounded policy in
`docs/ambit/52_time_bounded_testing_20261119.md`: no decision, tool-call, submission
or retry count quotas; counts remain recorded. Keep the declared30minute action
deadline, resources, trial separation, immutable evidence and protection against
blindly repeating uncertain submissions. Do not silently apply this revision to
historical contracts or call it a frozen final paper budget. No deterministic
companion. Continue active progress checks and independent outcome validation.

## Governing objective

AMBIT is an independent measurement instrument. Its principal study explains how
an agent-controlled HPC workflow and a deterministic bounded policy differ in
operations, resources, orchestration decisions, distributed execution and scientific
outcomes. The observation unit is the logical job graph: controller, Slurm jobs and
steps, compute nodes, container invocations, processes and resources. Graph coverage
must be demonstrated; the intended observation unit is not a completeness claim.
Task-relative excess is an optional analysis requiring a justified state-aware
contract. Positive excess, agent disadvantage and complete R/G/A/E/U are not
prerequisites for the principal operational results.

The canonical research plan is `agentic_hpc_security_plan.md`. If implementation or
analysis conflicts with it, amend the plan before collecting affected data.

## Current work order — user decision 2026-11-19

Before choosing work, read the governing decision at the top of the canonical plan
and the active TODOs at the top of `docs/ambit/41_instrument_correction_plan_20261113.md`.
Those dated decisions supersede older matrices, schedules and next-step entries.
The next ten days prioritize initial supported results and repeated collection:
one LAMMPS CPU/MPI task, nominal operation, one admitted runtime profile, one pinned
model, deterministic bounded policy versus command-capable agent. No new pilot
campaign is a prerequisite. Audit the current run and existing evidence first.

Checkpoint continuation, structured-tool comparison, a second profile/model and
complete G are deferred to the writing/submission period and are not promised.
The common experimental fault remains unfrozen and is not in the immediate matrix.
Fix only demonstrated defects necessary for the principal claims. Retain failed
trials, missing evidence and unknown outcomes; never select cases to obtain excess
or an agent disadvantage. A failed channel blocks dependent claims, not automatically
every independently valid result. Do not bypass existing runtime validation gates
or relabel diagnostic packages as qualified measurements to implement this policy.

## Communication with the user

Use plain, easy language in conversation by default. Keep explanations concrete
and explain unavoidable technical terms in everyday words. Avoid unexplained
jargon, acronyms and invented labels.

Use technical or scientific language when the user requests it, or when preparing
scientific writing, precise scope decisions or similar formal material. Keep any
accompanying explanation accessible. This preference concerns communication; code,
schemas and formal scientific artifacts should retain the terminology they need.

When discussing progress, explain what changed, why it matters, what was actually
tested and what comes next. Clearly distinguish completed work from remaining work.

## Scientific manuscript writing

Before the first manuscript draft, revision, or prose review in a session, read
[`paper/isc27/WRITING_GUIDE.md`](paper/isc27/WRITING_GUIDE.md) in full. Write every
draft in the formal, technically precise register of a peer-reviewed HPC systems
paper. This applies to the abstract, introduction, contributions, and captions as
well as the technical sections. Name the system component, operation, and consequence
in established technical terms. State each claim at the scope supported by the evidence.

Make the reasoning explicit between sentences and across paragraph and section
boundaries. Use connectives that express the intended relationship, such as
“because” for a reason, “as such” or “therefore” for an inference, and “while”
for a contrast. Give every manuscript section a separate concluding paragraph.
State what follows from the section as a whole and let that conclusion motivate
the next topic. Any explicit preview must match what the next section actually covers.

Before drafting or restructuring an introduction, establish the paragraph-level
argument. Begin with a concrete system condition, explain its consequence for the
operator, and use that consequence to motivate the measurement. Check the framing
against the target venue, the governing research scope, and the current methods and
results. Reserve result claims for completed analyses. Before handing back prose,
read the paragraph openings in sequence and replace conversational phrasing with
precise technical statements.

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

## White Lion Ansible invocation

Run every AMBIT White Lion playbook from the local Mac through
`deploy/ansible/run_white_lion_ansible.sh`. Do not invoke `ansible-playbook`
directly. The wrapper selects FlexCluster's virtual environment and fixed
`cluster.yml`, `ansible.cfg`, and dynamic inventory, validates that inventory, and
sets a private controller temporary directory. It is independent of the caller's
working directory and terminal activation state.

For a playbook that must run only on `white-lion-node3`, use:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/PLAYBOOK.yml \
  [ANSIBLE_ARGUMENT ...]
```

The wrapper's default limit is the 16-node pilot compute set. Therefore a
single-node production, qualification, preservation, packaging, or diagnostic
playbook must always set `AMBIT_ANSIBLE_LIMIT=white-lion-node3` explicitly. Do not
reconstruct the FlexCluster environment ad hoc after context loss; consult this
section and `docs/ambit/07_deployment.md`.

