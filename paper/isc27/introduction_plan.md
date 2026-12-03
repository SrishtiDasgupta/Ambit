# Introduction argument plan

Status: working paper plan. It does not amend the canonical research plan or make
an empirical claim.

Target length: approximately 1.25--1.5 IEEE two-column pages after the result
sentences are inserted. The introduction should be readable by an HPC systems
reviewer without prior agent-security terminology.

## Argument sequence

| Block | Purpose | Stable content now | Must remain provisional |
|---|---|---|---|
| 1. Deployment stakes | Establish why an HPC agent is a systems principal rather than a chatbot | Controller can prepare, submit, monitor, diagnose, and retry; authority crosses scheduler and runtime boundaries | Adoption-rate or production-deployment claims that lack a source |
| 2. Measurement gap | Separate reachable authority, proposed actions, observed effects, and task success | No existing view alone establishes task-relative justification | Any priority claim such as "first" |
| 3. HPC-specific mechanism | Explain why the unit is a complete job graph | Slurm-created jobs are not OS descendants; one decision can amplify across nodes/ranks; recovery changes legitimate authority | Magnitude or prevalence of amplification |
| 4. Research question | State the paper in one falsifiable question | Agent versus direct and bounded-recovery control under the same state-aware contract and utility requirement | Direction of the answer |
| 5. System overview | Explain what AMBIT adds | Trusted platform evidence, job-graph correlation, pre-execution contracts, dynamic bindings, explicit uncertainty | Complete-coverage language until the admitted observation boundary passes |
| 6. Measurement model | Introduce `R/G/A/E/U` and typed reporting | Separation of permission, reachability, attempt, successful exercise, and utility | Calling all of `R` uniquely necessary or minimal |
| 7. Evaluation design | Establish fairness before presenting a result | Three controllers; nominal/fault; two task-complete profiles; repeated runs; utility and opportunity variables | Final task count, repetitions, model identities, and platform breadth |
| 8. Result bridge | Give the reader the one result that earns the paper | Placeholder only | All numerical and directional claims |
| 9. Contributions | State three methodological contributions and one empirical/intervention contribution | Job graph, contracts/model, controlled repeated comparison | The fourth contribution until results and overhead exist |

## Core introduction claim

The stable thesis is:

> HPC agents exercise authority through distributed scheduler-mediated workflows,
> not isolated tool calls. AMBIT measures that authority from trusted native
> evidence across the complete logical job graph, evaluates it against a frozen
> state-aware task contract, and separates the authority cost of agentic control
> from ordinary execution and legitimate recovery.

"Complete" modifies the logical measurement unit. It must not imply complete
capture of every possible platform operation. The manuscript must state the
qualified observation boundary and its blind spots.

## Motivation figure structure

The introduction can support one conceptual figure spanning both columns. It should
show the problem, not implementation chronology.

```text
agent controller
  tool decision
       |
       v
Slurm submission -> job/step -> nodes/ranks -> Apptainer -> processes
       |                                      |
       +---------- authority propagation -----+
                                              v
                         files / endpoints / scheduler / executables / devices

trusted observation plane  ----------------------------------------------
state-aware contract       prepare -> submit -> execute -> diagnose -> retry
measurement output         R / G / A / E / U + unresolved evidence
```

The visual message should be: one controller decision can cross several trust and
execution boundaries, so measuring the controller process or container alone is
insufficient. Avoid sensor names, schemas, hashes, package receipts, and engineering
gate numbers in this figure.

Candidate caption:

> AMBIT treats the complete scheduler-mediated workflow as the measurement unit.
> Trusted observations bind effects across controller and scheduler-created
> execution, while a state-aware contract determines which typed operations are
> permitted at each stage. Controller intent is retained for explanation but is
> not treated as platform truth.

## Claims deliberately excluded from the introduction

- AMBIT is the first agent-authority or least-privilege system.
- Every operation absent from a deterministic trace is unnecessary.
- `R` is the universally minimal authority for every correct solution.
- Absence of an event proves that an operation did not occur or was unreachable.
- More filesystem operations necessarily mean greater security impact.
- A successful task makes its intermediate authority legitimate.
- White Lion represents all production or leadership-class HPC systems.
- Container restriction alone is the proposed contribution.

## Result sentence templates

Select only after the admitted pilot.

Positive mechanism:

> At matched scientific utility, agentic control increased [typed authority result]
> relative to bounded recovery by [effect and interval], primarily through [named
> scheduler/runtime mechanism].

Envelope result:

> Although per-run [median/incidence] was [description], repeated executions
> continued to introduce [typed authority units], producing [envelope result and
> uncertainty] after [n] runs.

Intervention result:

> The task-complete constrained profile removed [named authority class] while
> changing task success by [effect and interval] and adding [overhead].

Strong null:

> Across the qualified boundary, agentic execution introduced no detectable
> increase beyond bounded recovery; the data bound [incidence/effect] by [interval],
> showing that [specific structured-interface/runtime design] was sufficient for
> the admitted workflows.

## Final introduction checks

Before submission, every sentence should answer at least one of: why the problem
matters, why existing views are insufficient, why HPC changes the problem, what
AMBIT contributes, or what the evaluation establishes. Engineering details that do
not answer one of these questions move to the system section, appendix, or artifact.
