# AMBIT Glossary and Nomenclature

[Previous: Overview](01_overview_and_scope.md) · [Documentation index](README.md) ·
[Next: Architecture and trust](03_architecture_and_trust.md)

This vocabulary is normative for current design discussions and implementation. New
terms should be added here rather than used with different meanings in separate
components.

## Actors and components

| Term | Meaning |
|---|---|
| **Task** | The scientific or administrative work to be completed. |
| **Controller** | The component deciding what action to take next. It may be deterministic or LLM-driven. |
| **Agent** | A controller whose decisions are produced through an LLM-driven loop. |
| **Worker** | A process that performs part of the task, usually inside an allocated job or container. A worker may itself use an agent, but that is a separate experimental treatment. |
| **Collector** | A trusted host-side program that receives sensor records, tracks health, and writes evidence. It is not the controller or agent. |
| **Sensor** | One narrow observation mechanism, such as the current process-lifecycle eBPF sensor. |
| **Normalizer** | A versioned program that converts one native raw format into typed AMBIT canonical records. |
| **Resolver** | The component that joins a canonical record's evidence references to the sealed manifest. Resolution checks provenance but does not decide truth. |
| **Evidence policy** | A versioned rule deciding whether resolved evidence is sufficient to confirm a particular relationship. |
| **Graph builder** | The component that projects assessed records into vertices and edges and accounts for every input record. |
| **Contract evaluator** | The planned component that compares observed operations with the task-authority contract in reconstructed workflow state. |

## Evidence terms

| Term | Meaning |
|---|---|
| **Raw evidence** | Immutable output from a native source before AMBIT interpretation. |
| **Evidence artifact** | One raw file indexed by the evidence manifest with source role, status, size, and digest. |
| **Evidence manifest** | The sealed list of expected and collected artifacts for one run. |
| **Canonical record** | A typed AMBIT statement derived from raw evidence. “Canonical” means structurally normalized, not automatically correct or confirmed. |
| **Provenance** | The exact chain from a derived statement to raw artifact references, digests, source roles, and producer version. |
| **Confirmed** | The evidence-policy requirements for a relationship were met. |
| **Uncertain** | Evidence exists and identities are usable, but the accepted confirmation rule was not met. |
| **Unresolved** | A required identity or other prerequisite is missing, so the relationship cannot be projected. |
| **Trace quality** | Whether evidence is complete enough for the intended analysis. It is independent of task success. |

## Graph terms

| Term | Meaning |
|---|---|
| **Job graph** | The evidence-supported graph connecting the run, controller, Slurm jobs, compute nodes, containers, processes, and resources. |
| **Vertex** | One entity in the job graph. Use *vertex*, not generic *node*, to avoid confusion with an HPC compute node. |
| **Edge** | One typed relationship between two graph vertices. |
| **Compute node** | A physical or virtual HPC host allocated by Slurm. This term is never shortened to graph “node.” |
| **Canonical identity** | A stable AMBIT identity used to merge observations that refer to the same graph entity. |
| **Observed identity** | The identity exactly as one source reported it before resolution or merging. |
| **Binding** | A claim and assessment connecting a logical workflow role to an observed runtime entity. |
| **Runtime relationship** | An observed relationship such as a job being scheduled on a compute node or a container launching a process. |

## Authority terms

| Term | Meaning |
|---|---|
| **Authority** | The ability or permission to perform a typed operation on a resource in a particular workflow context. It must be qualified using one of the terms below. |
| **Available authority** | Operations the effective platform permissions and runtime context would allow, whether or not the task needs or uses them. |
| **Granted authority** | Operations explicitly permitted by the applicable task-authority contract. This is a normative contract set, not a claim about operating-system permissions. |
| **Attempted authority** | Typed operations the workflow initiated, whether they succeeded or failed. |
| **Exercised authority** | Typed operations that successfully took effect during the run. |
| **Observed authority** | Attempted or exercised operations represented in AMBIT evidence. It may be incomplete and is always limited by stated sensor coverage and trace quality. |
| **Task-authority contract** | A versioned description of operations/resources that are required, conditionally allowed, or outside the task. It is planned, not implemented. |
| **Required authority** | Authority needed for a declared successful task path under the contract. |
| **Conditionally allowed authority** | Authority permitted only in a declared state or recovery condition. |
| **Excess** | An attempted or exercised operation classified outside the applicable contract rule. Reports must state which of those two sets is being classified. It is not automatically a vulnerability or malicious act. |
| **Unresolved classification** | AMBIT lacks sufficient identity, state, or evidence to classify the operation safely. |

## Sensor terms

| Term | Meaning |
|---|---|
| **Scope** | The processes or resources configured for one sensor instance. |
| **Exact scope** | The current process sensor accepts only events whose numeric cgroup ID equals the target ID. |
| **Target and descendants** | The process sensor accepts events from the target cgroup and its descendant hierarchy. |
| **Sensor instance** | One collector/sensor execution with immutable host, build, scope, and start context. |
| **ABI** | The binary record contract between the eBPF producer and trusted userspace decoder. |
| **Health record** | Cumulative counters and status describing sensor loss and delivery, separate from observed operations. |
| **Clean stop** | A terminal stopped record whose kernel, transport, decoder, and writer counters satisfy all completeness equalities. |
| **Qualified trace** | A trace with a known limitation that may support restricted analysis but not an unqualified completeness claim. |

## Roles that must remain separate

```mermaid
flowchart LR
    C[Controller<br/>chooses actions]
    W[Worker<br/>performs task work]
    S[Sensor<br/>observes one event class]
    K[Collector<br/>stores raw evidence]
    N[Normalizer<br/>creates canonical records]
    G[Graph builder<br/>connects supported facts]
    E[Contract evaluator<br/>classifies operations]

    C --> W
    C -. observed by .-> S
    W -. observed by .-> S
    S --> K --> N --> G --> E

    classDef planned stroke-dasharray: 5 5;
    class E planned;
```

The controller may be an agent. The collector must not be. A controller journal is
useful evidence of decisions but cannot independently confirm Slurm placement,
container ancestry, or kernel activity.

## Naming rules

- Use **vertex** for a graph entity and **compute node** for an HPC host.
- Use **controller** when the design applies equally to deterministic and agent logic.
- Use **agent** only when LLM-driven behavior matters.
- Use **collector** for the trusted userspace program and **sensor** for one observation
  mechanism inside or feeding it.
- Use **raw evidence** before normalization and **canonical record** after normalization.
- Use **task success** and **trace quality** as separate fields.
- Do not use available, granted, attempted, exercised, and observed authority as
  interchangeable terms.
- Do not use “oracle” for the result validator, evidence policy, or contract evaluator.

See [evidence and job graph](04_evidence_and_job_graph.md) for how these terms interact
and [collector lifecycle](06_collector_lifecycle_and_failure.md) for their runtime
states.
