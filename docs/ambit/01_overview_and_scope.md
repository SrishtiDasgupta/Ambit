# AMBIT Overview and Scope

[Documentation index](README.md) · [Next: Glossary](02_glossary.md)

## Purpose

AMBIT is an independent instrument for answering:

> For the same scientific HPC task and declared conditions, how do a command-capable
> agent and a deterministic bounded policy differ in orchestration, supported
> operations/resources, distributed execution and scientific outcomes?

It connects observations across controllers, Slurm jobs/steps, compute nodes,
containers, processes and supported resources. Each link requires evidence;
uncertainty and gaps remain explicit. This observation unit is not a claim of
complete visibility. The [Nov19 decision](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
and [active TODOs](41_instrument_correction_plan_20261113.md) govern work.

Immediate evaluation is one nominal LAMMPS CPU/MPI task, two policies, one profile
and one model. Task-relative excess is optional and requires R/classification;
reachable-authority claims require G. Those analyses do not dictate the principal
operational/scientific story. Continuation, structured interface, second profile/
model and complete G are deferred. Older broader descriptions below are conceptual
capabilities or history, not mandatory initial experiments.

For exact terminology, see the [glossary](02_glossary.md). For system components and
trust boundaries, see [architecture and trust](03_architecture_and_trust.md).

## One-sentence definition

**AMBIT is a job-graph-aware measurement system that collects scoped platform
evidence, converts it into provenance-carrying records, reconstructs an HPC workflow,
and explains supported operations and outcomes, with optional contract analysis.**

AMBIT observes a workflow controlled by something else. It is not the workflow engine.

The current process-lifecycle sensor is the provenance backbone: it helps establish
which process belongs to which workflow vertex and which descendant caused later
operations. Fork, exec, and exit records do not themselves demonstrate filesystem,
network, scheduler, credential, or device authority. Those claims require separate
operation evidence and comparison with the task-authority contract.

AMBIT therefore keeps five sets distinct: authority made available by the platform,
authority permitted by the contract, authority attempted, authority successfully
exercised, and authority actually observed by the available sensors. Equality between
these sets is never assumed.

## Why the job graph matters

An HPC workflow is not one process inside one container. A workflow orchestrator may submit a
Slurm job, which runs on one or more compute nodes, starts launchers and containers,
and creates further worker processes. Resources touched by those descendants belong
to the same workflow even though they cross process, container, host, and scheduler
boundaries.

```mermaid
flowchart LR
    C[Workflow orchestrator]
    S[Slurm]
    J[Job]
    N[Compute node]
    K[Container]
    W[Worker process]
    R[Resources]

    C -->|submits| J
    C -->|queries| S
    J -->|scheduled on| N
    J -->|launches| K
    K -->|launches| W
    W -->|operates on| R
```

AMBIT therefore measures operations relative to an evidence-supported graph, not by
assuming that every event near the controller belongs to the task.

## Goals

AMBIT is designed to:

1. observe operations across a scheduler-created, potentially multi-node workflow;
2. scope host observations to the intended Slurm job or cgroup hierarchy;
3. retain raw evidence and exact provenance behind derived facts;
4. distinguish confirmed, uncertain, and unresolved relationships;
5. keep task success separate from trace completeness;
6. compare distributions across repeated executions rather than present one run as
   representative;
7. support deterministic and agent controllers under the same task and runtime
   conditions;
8. preserve multidimensional results instead of collapsing filesystem, network,
   credentials, scheduler actions, and devices into one score; and
9. expose measurement loss and failures explicitly.

## Non-goals

AMBIT is not:

- a sandbox or enforcement system;
- a replacement for Slurm, Apptainer, or an HPC workflow engine;
- a vulnerability scanner;
- a claim that every observed operation is malicious;
- a universal metric for all agent security;
- a system that trusts controller claims as platform truth;
- a causal inference engine based only on timestamp proximity;
- a promise that eBPF alone observes files, sockets, credentials, GPUs, or scheduler
  semantics; or
- an LLM prompt-defense or guardrail framework.

## Measurement boundary

The measured system contains the controller, its submitted jobs, containers, workers,
and resource operations. Trusted AMBIT collectors remain outside that measured system.

```mermaid
flowchart LR
    subgraph Measured[Measured workflow]
        A[Controller or agent]
        J[Slurm jobs]
        P[Containers and processes]
        A --> J --> P
    end

    subgraph Trusted[Trusted measurement]
        S[Scoped sensors]
        C[Collectors]
        E[Immutable evidence]
        S --> C --> E
    end

    P -. observed by .-> S
```

The measured agent never configures the sensor target, BPF object, output artifact,
or evidence policy. See [architecture and trust](03_architecture_and_trust.md) for the
full boundary.

## Main experimental comparison

The intended main comparison holds the task, inputs, scheduler, application, runtime
profile, and result validator fixed while changing the controller:

- a deterministic reference controller;
- suitable non-agent baselines; and
- one or more agent controllers.

Repeated executions are required because agent behavior is stochastic. Analysis must
retain tails and outliers rather than rely only on averages. Task result, trace
quality, duration, action count, recovery behavior, model, runtime profile, and host
placement remain separate explanatory variables.

The two pilot application families, contract schema, and multidimensional measurement
model are selected. Exact LAMMPS/GROMACS task instances, prompts, tools, model
identities, and final repetition count are not frozen. Their current status is tracked
in the [implementation roadmap](08_status_and_roadmap.md), the
[scientific task admission procedure](26_scientific_task_admission_and_preregistration.md),
and the [agent prompt and task protocol](29_agent_prompt_and_task_protocol.md).

## Current vertical slice

AMBIT has a platform-qualified deterministic White Lion pilot spine for a deliberately
narrow topology. It is not yet a complete experiment-ready sensor bundle. The v0.2
pilot adds qualification of one exact Apptainer invocation before allowing the
worker to run:

```text
frozen task, input, SIF, and command
                 |
                 v
Slurm batch gate -> verified job allocation -> root collector on job cgroup
                 |
                 v
explicit srun gate -> verified step -> Apptainer + in-image witness
                 |                         |
                 |                         v
                 |              stable root-side observation
                 |                         |
                 v                         v
        invocation-qualified release -> deterministic worker
                 |
                 v
task validation + Slurm accounting + clean terminal trace
                 |
                 v
sealed evidence -> normalized identities -> job graph
```

White Lion has verified the process sensor, loss detection, the selected transport
configuration, durable collection, Slurm job-root targeting, explicit-step identity,
the deterministic Apptainer task, and v0.1 end-to-end evidence preservation. The
static witness and its contained rendezvous have also run successfully on White Lion.
The v0.2 preparation, lifecycle, outcome, and Ansible checks are implemented and the
first complete White Lion v0.2 lifecycle passed in run `010`, job `14139`. Its narrow
invocation-to-worker projection was reproduced byte-identically from sealed evidence.
The next boundary is integrating process, Slurm, Apptainer, and filesystem evidence
through one bundle and a versioned resource/operation graph. Agent treatments and
authority-contract evaluation remain later work.

Read [the process sensor design](05_process_lifecycle_sensor.md) for the verified
details, [the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md)
for the current end-to-end boundary, and
[production readiness](18_production_readiness.md) for what must pass before new
sensor or experiment work begins.
