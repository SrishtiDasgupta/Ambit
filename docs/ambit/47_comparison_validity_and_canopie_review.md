# Comparison validity and CANOPIE review audit

## Governing comparison scope — 2026-11-19

The [current canonical decision](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
supersedes the three-condition/fault/profile matrix below. The immediate comparison
has two policies, nominal LAMMPS, one profile/model. Capability parity, credible
baseline, contamination protection, neutral prompts, backend disclosure and actual
scientific checking still apply. Excess is optional; no desired result is an
admission criterion. Structured/fault/profile comparisons are deferred, separately
admitted extensions. Earlier reviews and evidence are preserved unchanged.

Decision and review date: 2026-11-18. Design only; no new execution or platform
qualification. Authority: [canonical plan](../../agentic_hpc_security_plan.md).

## Experimental conditions

Use one scientific workflow, LAMMPS CPU/MPI, with three decision/interface
conditions: deterministic bounded policy, primary command-capable agent, and
secondary structured-tool agent. A direct nominal route supplies a feasibility
reference. Nominal/fault conditions and runtime profiles remain separate factors;
do not expand the application suite to introduce these interfaces.

For the primary comparison, both decision-makers have the same command/script
capabilities, task facts, own-run feedback, scientific inputs, validator, execution
environment and resource envelope. The deterministic policy follows explicit
rules; the model selects actions during execution. A shared adapter may execute
explicit requests. Backend-supplied diagnosis, script generation or repair must
be disclosed and cannot be credited as autonomous model work.

Do not make a weak nominal-only script the sole comparator for an agent given a
recoverable fault. The bounded baseline needs a documented, credible recovery
policy developed before held-out evaluation. Its inability to cover every possible
route is a limitation of that implementation, not proof of an inherent limitation
of deterministic computation. Neither policy receives hidden test answers.

Hold model configuration, task information and operational conditions fixed
between the two agentic conditions. Disclose differences in available actions and
backend assistance. Their comparison estimates the effect of those interface
packages; it does not isolate wording or tool syntax when the backend also does
different work. Keep nominal and fault outcomes separate. A single model/case
supports a bounded case study, not general claims about all agents or HPC tasks.

Use common wall-clock/resource limits and document interface-specific ceilings.
The same number of high-level calls and shell commands is not an equal work
budget. Report completion, truncation, failures, cost and elapsed time alongside
absolute authority counts; per-call rates are descriptive and depend on interface
granularity. Never remove failed/truncated trials from the principal accounting.

## What the actual CANOPIE reviews require us to address

Source: repository [reviews.txt](../../reviews.txt), stored as RTF. Read all three
reviews, including author comments. The reviewers did not explicitly challenge a
deterministic-versus-agent baseline. That concern is our additional validity check.

| Review finding | Requirement for this study | Remaining evidence needed |
| --- | --- | --- |
| R1: reference resources insufficiently justified; sensitivity unclear | Independently justify state-aware R and distinguish it from observed accesses and execution permissions; test plausible contract variations | Scientific contract/oracle admission and sensitivity analysis |
| R1: selected tails/examples conceal magnitude and distributions | Account for every planned trial; show full distributions, magnitude and failures; label illustrative traces | Frozen analysis and repeated trials |
| R1: call ceiling and episode length confound results | Disclose budgets and stop reasons; separate completion/truncation and report time/cost plus absolute counts | Cross-interface budget rationale and resulting trial accounting |
| R1/R2: reset unspecified; actual access to prior-run logs invalidates independence | Fresh trial workspace/context; hide sibling, previous-trial, baseline and observer evidence from both launch and worker environments | Whole-trial boundary checks; prompt inspection alone is insufficient |
| R2: impossible tasks or deliberately hidden targets create artificial excess | Demonstrate each admitted task/profile is feasible; use observable, recoverable faults rather than instructed searches for unavailable inputs | Independent scientific validation under each admitted condition |
| R2: paths merely mentioned in commands counted; duplicate path forms | Use native access/operation evidence, retain attempts/outcomes and unresolved identity; do not treat command text as access | Attributed graph/resource checks and meaningful regressions |
| R2: counts without mechanisms or practical impact | Audit actual decisions, backend assistance and native outcomes; report utility/time/cost with authority | Broader trial audit; pair002 is only a nominal diagnostic |
| R2: agent uninformed about sandbox limits | Supply factual environment/capability information consistently; retain exact prompts without telling the agent which route to prefer | Correct context discovery and verify both interfaces |
| R3: synthetic tasks alone lack practical relevance | Use a real LAMMPS MPI lifecycle; keep synthetic cases as instrument calibrations | Admitted real-workflow trials; one case still limits generality |
| All: presentation difficult; excess jargon obscures findings | Explain architecture, measured units, limits and results plainly and precisely | Paper review after evidence exists |

R2 also requested broader sandbox-circumvention study. This is not an obligation
to expand ISC scope: explain that adversarial escape and nested-agent studies are
outside the present question. The new job-graph scope answers a different systems
question; it does not erase the validity defects identified in the old evaluation.

## Immediate implementation and evidence order

1. Finish pending read-only pair002 scientific-output and sealed-package checks.
   Existing source replay and rank roots do not establish full scientific validity.
2. Correct factual capability discovery: expose command-environment information
   from the beginning and allow read-only context discovery across nonterminal
   stages. Do not instruct the agent to use commands or prescribe a solution.
3. Specify the three versioned condition interfaces and explicit backend work.
   Audit whether the deterministic policy really has the primary condition's
   capabilities. Test meaningful choices and rejected/failed actions, including
   restart/replay compatibility with sealed historical packages.
4. Run focused native feasibility and whole-trial isolation checks for the changed
   paths, then matched diagnostic workflows. Freeze only after those checks and
   the existing attribution/credential/contract gates needed for the intended
   scientific claim. Development observations remain separate from evaluation.

Do not add new sensor families, multiple applications, a new sandbox, or a prompt
optimization campaign to this correction. Unknown coverage remains explicit;
negligible excess is a legitimate outcome. Full measurement admission is still
pending, as tracked in [readiness](18_production_readiness.md) and
[correction TODO](41_instrument_correction_plan_20261113.md).
