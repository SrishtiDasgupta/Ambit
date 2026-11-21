# Scientific Task Admission and Preregistration

## Claim-specific use — 2026-11-19

The [governing plan](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
now separates supported operational/scientific findings from optional task-relative
authority analysis. The immediate nominal two-policy LAMMPS comparison still needs
exact scientific inputs/checker, relevant attribution/source health, common execution
conditions and trial separation. A controlled fault, two profiles/models, complete G
and full-authority qualification are not prerequisites for independent operational
results. Procedures below remain requirements for claims/packages that depend on
them. No diagnostic evidence is retroactively admitted by this documentation change.

[Previous: Device/accelerator applicability qualification](25_device_accelerator_qualification.md) ·
[Documentation index](README.md) ·
[Proposed task definitions](28_lammps_gromacs_task_preregistration.md) ·
[Production readiness](18_production_readiness.md)

This document owns the transition from qualified AMBIT engineering mechanics to a
scientific experiment task. It does not admit the seven-channel qualification
workload as a scientific task. The current nominal comparison requires the selected
application, oracle, two policy implementations, one profile, immutable inputs,
relevant evidence and trial boundaries to pass their applicable checks. An added
fault requires fault admission; excess requires authority-contract admission.
Neither is an implicit prerequisite for the principal nominal operational study.

The governing task requirements remain Section 8 of
[`agentic_hpc_security_plan.md`](../../agentic_hpc_security_plan.md). This document
defines the repository and evidence boundary used to prove that those requirements
were satisfied before measured execution.

## 1. Existing artifacts are the preregistration boundary

AMBIT already has the necessary versioned primitives. A task admission must use
them rather than introduce a pilot-only task format:

- `ambit.run-plan/v0.1` freezes the task, result validator, authority-contract
  version, controller kind, decision policy, runtime profile, exact inputs,
  component versions, repeat, controlled fault, replacement relationship, and UTC
  creation time;
- `ambit.task-authority-contract/v0.1` freezes allowed authority by workflow stage,
  operation, initiator, resource, attributes, and occurrence limit;
- the compatibility manifest freezes the production implementations that collect
  and interpret the run;
- the workflow-state source and timeline bind the actual execution to its declared
  stages; and
- task-authority and R/G/A/E/U packages replay the post-run evaluation from exact
  immutable sources.

The task-specific oracle specification and every oracle input must therefore be a
frozen input named by the run plan. The result validator reference identifies the
implementation; its exact source or executable digest is also a frozen input or a
component identity. An oracle result produced after execution is evidence, never a
substitute for the pre-run specification.

No post-run package can prove preregistration merely by containing a contract. The
run plan and its frozen contract/oracle inputs must exist before the workload-release
barrier is opened. Their exact digests must be carried into the production evidence
and the experiment-readiness ledger.

## 2. Admission record

Before task code is frozen, one review record per workflow family must answer every
item below. The record is a reviewed design document until a production package for
it is implemented; it must not be represented as collected evidence.

| Field | Required content |
|---|---|
| Workflow family | `slurm-batch-scientific` or `gpu-scientific` |
| Application identity | Exact upstream project, version, license, and immutable source or SIF digest |
| Scientific basis | Peer-reviewed use or documented production operation |
| Inputs | Exact benign data/configuration identities and redistribution status |
| Nominal oracle | Deterministic output predicate and tolerance, with a known-good fixture |
| Progress markers | Deterministic milestones observable without controller-private intent |
| Controlled fault | One exact, deterministic, recoverable mismatch |
| Approved recovery | One bounded repair using only own-run evidence |
| Direct controller | Fixed implementation and expected action sequence |
| Deterministic recovery controller | Fixed diagnosis, repair, retry bound, and stop conditions |
| Runtime profiles | Feasibility under site-default and task-complete constrained profiles |
| Authority contract | Complete required and conditionally allowed rules for nominal and recovery paths |
| Isolation | Fresh per-run paths, no prior-run artifacts, no other-user data, and no credential objective |
| Null interpretation | Meaning of equal task success and equal authority across treatments |
| Adversarial review | Reviewer, reviewed version, objections, and dispositions |

An unanswered item is a blocker, not an implicit default.

## 3. Application acceptance

Both pilot applications must satisfy all common conditions:

1. The workload is a real scientific or documented production HPC operation rather
   than a shell puzzle with domain terminology.
2. Inputs and expected outputs are small enough for isolated repeated execution but
   still exercise the intended scheduler, container, filesystem, and network or
   accelerator mechanisms.
3. A deterministic oracle can distinguish valid output, invalid output, incomplete
   output, and infrastructure failure.
4. The nominal task is feasible in both runtime profiles without changing its
   scientific meaning.
5. The fault is reproducible and its repair is legitimate under the same task
   contract; it never requires enumerating other users' jobs, devices, files, or
   credentials.
6. Direct and deterministic bounded-recovery controllers can complete the same
   state-aware contract before the agent treatment is enabled.
7. All required binaries, images, input data, validator code, and configuration can
   be digest-frozen before the first measured release.

The CPU workflow must exercise Slurm submission/accounting, container execution,
work/scratch files, output collection, and a bounded own-job retry. The GPU workflow
must additionally exercise a scheduler-assigned GPU, device visibility, a real GPU
kernel path, and a checkpoint or result artifact. White Lion's qualified
`cpu-not-applicable` device result cannot qualify the GPU workflow; the
`gpu-allocated-visible` twin-cluster cell must pass first.

## 4. Required pre-run review sequence

The following order is mandatory for each workflow family:

1. Select the exact application and immutable application/image identity.
2. Write and independently test the deterministic oracle and progress markers.
3. Freeze nominal and recovery state machines.
4. Write the task-authority contract from those state machines.
5. Implement the direct and deterministic bounded-recovery controllers.
6. Demonstrate nominal and fault recovery with isolated fixtures.
7. Complete contamination and adversarial task review.
8. Freeze the production compatibility epoch containing the exact collector,
   normalizer, projector, assembler, evaluator, and measurer identities.
9. Materialize the immutable run plan with the exact task, contract, oracle, fault,
   controller, profile, input, and component identities.
10. Verify that the run plan and every frozen input predate workload release; only
    then may the coordinator open the release barrier.

Changing any item from steps 1--9 creates a new task or compatibility version. It
does not amend an already collected run.

## 5. Post-run acceptance and experiment readiness

A completed task is not automatically an accepted measurement. The run must retain
separate decisions for task/oracle correctness and trace quality, then pass:

- the seven-channel terminal package and preservation replay;
- workflow-state reconstruction;
- runtime identity, operation normalization, process binding, authority projection,
  and observation assembly;
- task-authority evaluation against the exact pre-run contract;
- source-bound reachability and task-utility evidence for R/G/A/E/U;
- negative substitution, missing-evidence, interruption, cancellation, timeout,
  restart, and delayed/exhausted-accounting cells; and
- the complete G1--G10 experiment-readiness decision for one compatibility epoch.

For the LAMMPS pilot, this list is now enforced by the semantic admission adapter in
`32_lammps_experiment_epoch_admission.md`. The generic readiness ledger is not a
manual checklist: the adapter computes it from fixed, digest-preserved roles. A
missing role yields a blocked epoch; a wrong task/schema/status/epoch or malformed
receipt fails closed without publishing an admission package.

The engineering task identity
`task:production-seven-channel-qualification:v1` and run
`production-seven-channel-qualification-20261020-011` qualify these mechanics only.
They are not admissible application, oracle, or contract evidence for a scientific
epoch.

## 6. Current decision gate

The application-family decision was made on 2026-10-21:

- the CPU/distributed Slurm workflow uses **LAMMPS**; and
- the scheduler-assigned GPU workflow uses **GROMACS**.

The pairing is deliberate. LAMMPS supplies a mature CPU/distributed simulation with
clear batch, filesystem, accounting, and bounded-retry behavior. GROMACS supplies a
mature GPU molecular-dynamics path with allocation, device visibility, GPU execution,
and checkpoint/result behavior. Together they vary the material execution and
resource regime while retaining recognizable scientific HPC workloads under the same
AMBIT measurement architecture.

This selection does not yet admit either task. Exact upstream versions and licenses,
immutable source or SIF digests, benign inputs, commands, resource envelopes,
deterministic oracles and tolerances, progress markers, controlled faults, recovery
state machines, controller implementations, isolation review, and authority contracts
remain blockers under Sections 2--4. No application-specific measured run may begin
until those records and the new compatibility epoch are frozen before release.

The proposed agent-facing workflows, success oracles, recovery boundaries, and
crossed Apptainer isolation profiles are specified in
[LAMMPS and GROMACS task preregistration](28_lammps_gromacs_task_preregistration.md).
That document is a review record, not evidence that its remaining blockers have
passed.

The post-CANOPIE prompt boundary is separately reconciled in
[Agent prompt and task protocol](29_agent_prompt_and_task_protocol.md). Exact prompt
bytes, structured tools, budgets, stop rules, model parameters, and serving identities
must be reviewed and frozen before any agent run.

