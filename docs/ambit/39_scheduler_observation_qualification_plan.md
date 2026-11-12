# Scheduler observation: qualification after the feasibility checkpoint

Status: planned acceptance criteria, not implemented or platform-qualified coverage.
This is the execution breakdown of existing TODO 4 in
[production readiness](18_production_readiness.md), not another research workstream.

## Starting evidence

Build 007 / diagnostic 006 demonstrated nine two-host query request/response links
for pinned Slurm objects: eight zero codes and one code 2017. A type-2050 response
remains unsupported. Two isolated clients failed connection opening. Those failures
do not demonstrate permission denial or a dropped established connection. The
one-day exploratory checkpoint is complete; its proof is not production admission.

## Implementation and acceptance order

| Block | Required implementation and evidence | Closure condition |
|---|---|---|
| 1. Operation semantics | Capture native request type, protocol version and operation-specific target/result fields for the admitted query, submit and cancel routes. Bind each interpretation to the exact implementation and raw request lifecycle. | Positive and negative platform cases independently corroborate the typed operation and result. Unsupported types remain unknown. Command names and helper intent cannot supply missing semantics. |
| 2. Identity and failure qualification | Validate process/object lifetimes, connection/request reuse, concurrent identical requests, interruption, mutation and collector loss for the declared routes. Include ordinary commands and direct library clients without mandatory gateway routing. | Each supported join has native identity evidence; ambiguous joins and lost records prevent affected completeness claims. Qualification states which routes and versions were exercised and what remains unsupported. |
| 3. Integration | Normalize admitted observations into the existing operation/graph model and source-neutral scheduler coverage assessment. Bind the workflow actor independently; retain raw references, attempt/result/delivery distinctions and uncertainty. | Integrated replay challenges omission, duplication, foreign-run substitution and changed inputs. Coverage follows evidence and declared scope, never a caller-supplied completeness flag. |

The first implementation step is block 1's request metadata and replay regressions.
The prototype currently links bytes and selected return codes; that does not yet
identify every scheduler operation or target. Inspect the pinned implementation
before selecting fields; do not decode arbitrary payloads or add unrelated probes.
Portable semantic regressions precede behavior changes. Native builds and live
qualification remain user-executed, with fresh evidence destinations and exact pins.

## Outcome rules

- A failed connection does not establish a service refusal or authorization denial.
- A service decision and its delivery to the client are separate observations.
- Accepted submission requires an evidenced job identity before graph binding.
- Accepted cancellation does not prove that the job has stopped; terminal state
  needs independent scheduler evidence.
- Unknown response types, missing targets and ambiguous attribution remain explicit.
- Executed operations do not establish reachable authority G. TODO 8 still needs
  independent evidence, including actions the workflow did not exercise.

## Scope and stop conditions

Use the existing admitted platform and task-relevant scheduler operations. No new
workload, mandatory gateway, cluster-protection product or universal Slurm claim is
introduced. The represented RPC schema is not a live producer: authentication,
dispatch and other fields must not be synthesized where capture provides no proof.

If a required operation or route cannot be justified, record the specific blocker
and its dependency on TODOs 7–9/13. Reforecast the readiness target rather than
extending an exploratory checkpoint or weakening acceptance criteria silently.
The existing Nov 20 target remains a planning target, not a duration guarantee.
Independent work on concurrent replay and operational readiness remains tracked
under TODOs 10 and 12; this plan does not authorize the deferred oracle redesign.
