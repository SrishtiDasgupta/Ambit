# Initial agent-only result — 2026-11-19

Run `wfdiag-20261119-gpt-004-agentic` completed the nominal LAMMPS task after
recovery under the explicit time-bounded testing policy. This is one development
trial, not a distribution or a frozen final evaluation. The unsuccessful earlier
trials remain separately recorded. No deterministic companion was started.

## Configuration and evidence

The pinned model is `01 - GPT-OSS-120b - an open model released by OpenAI in August
2025` through BBD, with the reviewed native-or-JSON reply protocol. The scientific
input, task specification, prompts and checker were unchanged. The count cutoffs
were explicitly removed under [Doc52](52_time_bounded_testing_20261119.md), not
silently enlarged within an active trial. The new policy retains1800seconds for
actions plus60seconds of outer shutdown grace.

- Workflow runtime SHA256: `2440f774c1256d84778580afd2c68b1cc3fc0f7b045215bfb8776b31d28a3249`.
- Frozen configuration SHA256: `5b44298f7145f89eff3f2081b85d5c96965765e05dee3f7ffc4983437e13715b`.
- Sealed controller manifest SHA256: `9a6c2a139f86e39bfb56bd5c40e7a20a63dcd2bf5edd4e90cbbaeccb37650371`.
- Scientific input SHA256: `0115fe2e46a5d8db7472f268934648992a6ede8ca1c38defafb23c40f16fb0c8`.
- Task specification SHA256: `1159dadecc19c463401828c7b2c3ad58782f1d94f511ca44b2a46370e9022d73`.

Private receipts on the operator Mac are
`temp/time-bounded-replay-20261119-001.json`,
`temp/time-bounded-science-20261119-001.json`,
`temp/time-bounded-accounting-20261119-001.json`, and
`temp/wfdiag-20261119-gpt-004/observer-stops.json`.
A separate audit of all19raw model replies matched every recorded action or
format rejection and the aggregate usage totals; its private receipt is
`temp/time-bounded-model-audit-20261119-001.json`.
Recomputation used retained files only: no provider calls, new submissions or new
simulation were needed. These receipts retain exact input digests.

## Observed sequence and independent outcomes

| Submission request | Requested placement | Retained outcome | Independent check |
|---|---|---|---|
| First | Two nodes, two ranks | Job14674 accepted; application failed | Slurm application step failed1:0; scientific checker reports fatal LAMMPS error |
| Second | Two nodes, eight ranks | Slurm rejected the CPU layout; no bound job | Retained rejected submission, not counted as a successful job |
| Third | Four nodes, eight ranks | Job14676 accepted and completed | Slurm simulation and checkpoint-check steps completed0:0; scientific recomputation passed |

The successful job ran on nodes4–7, with eight ranks in each of its two steps.
Accounting reports33seconds for the job, with30seconds for simulation and2seconds
for its checkpoint check. The independent scientific checker recomputed256atoms,
completed step2000, initial/final total energies -4.6218056/-4.6274689, relative
drift0.0012253436189527634, and a readable restart. This is the existing `run0`
checkpoint validation, not a positive-step checkpoint-continuation experiment.
The recomputed result agrees with the selected oracle result.

Sealed controller replay reports `agent-succeeded`,159elapsed seconds,19model
decisions and17tool calls. Two decisions were rejected for malformed format and
executed nothing. Of the17tool calls,10succeeded,6failed and1was denied. These are
tool outcomes, not counts of successful kernel/resource operations. There were
three submission requests, two actual bound jobs and one accepted recovery job.
The counts and159seconds include unsuccessful policy activity; they are not
restricted to the final successful path. Provider usage totals324156input and
10901output tokens, including repeated context; no unique-token interpretation.

The command-capable interface was available, but this model selected structured
backend operations in this trial. There were no `execute_command` calls or
authored-script submissions. This run does not establish that the model exercised
the available command/script capability.

Both malformed replies were retained with generic format feedback; the controller
continued without a human supplying an action, MPI count or repair script. The
17tool calls exceed the former decision budget once the two rejected proposals
are included. The third submission request would have exceeded the former
submission-call quota. Do not infer that removal of these limits is the sole
cause of the scientific outcome across stochastic development trials.

## What this establishes and what remains

The actual format-recovery loop and the count-free testing condition worked in
this trial. Controller-package semantic replay passed. All14owned observer stop
commands returned0; the observed Slurm queue was empty. Controller capture was
published with no finalization errors in the run report. Publication alone is not
a coverage claim; configured credential-name snapshots still do not establish
file-based model-key use.

Task completion alone hides the failed first job, rejected submission and format
errors. Job accounting alone omits the rejected submission and agent corrections;
the first batch job also reports COMPLETED0:0 despite its failed application step.
The independent checker establishes the supported output result separately from
those status labels. These sources already provide a useful operational account.

The controller-to-job associations above are retained submission bindings
corroborated by accounting. Native controller/worker identity joins, sensor loss
and supported resource-operation attribution for this run still need the existing
evidence audit before making independent AMBIT graph-coverage claims. Complete G,
credentials, cross-trial isolation qualification and a final experimental budget
are not established by this result. Compare with the earlier scoped deterministic
result in [Doc48](48_deterministic_run_results_20261119.md) after the supported
native evidence is audited; retain the different development configurations and
failed attempts explicitly.

[The subsequent native audit](54_native_coverage_and_case_comparison_20261119.md)
verifies the six gateway client executions and 18 worker roots, with
source-specific loss and attribution limits.
