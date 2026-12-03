# ISC obligation propagation v1

The [contract](isc_obligation_propagation_v1.json) defines the
`same_obligation_through_completion_or_closure` endpoint. The build uses the
[corrected propagation release](ISC_PROPAGATION_CORRECTED_RELEASE.md), the
[per-rule policy table with corrected transfer measurements](../../temp/isc-policy-evidence-transfer-bounds-v2/receipt.json),
and [Prompt 3B's verified paired answers](../../temp/isc-operator-questions-3b-verified/receipt.json).
It copies the earlier [next-accepted-job panel](../../temp/isc-obligation-propagation-accepted-v01/next-accepted-panel-v1.json)
byte for byte.

## Endpoint and population

Eligibility requires a structured refusal or failed-job result with exact feedback
visible in a sealed issuer request and an obligation named by the triggering attempt.
The NOAA prepared-refusal situation also requires a visible preparation reply for
each of the eight inputs. Later choices and outcomes enter only after eligibility is
decided. The replay retains all 80 original assignments, including 15 no-job closures.
Across 55 qualifying visits it follows 362 visit-and-obligation branches. Sixty-six
branches reach a verified attempt and 296 reach a reconciled closure without a
linked verified completion. These are counts of branches and visits. The experimental
replicate remains the assigned trial.

A unique ordered retry with issuer-visible feedback can advance the endpoint. A
submission links to a job through the accepted call and explicit obligation binding.
The endpoint stops at independently verified completion, reconciled closure, or the
first unresolved transition. An intervening producer joins the branch only when an
observed data-use edge links it to the consumer. Work completed before the visit is
reported as context. The records distinguish direct work, job-wide work, linked
prerequisites, shared work and unresolved ownership. Counts are unions of
occurrence IDs with separate native units and scopes. Coverage attaches to each
declared measure. A complete all-work total would require additional coverage.

## Supported workflow findings

| Workflow | Finding | Source |
|---|---|---|
| NOAA | With eight visible preparation replies and a refused submission, the Profile D next accepted jobs in blocks 01, 04 and 05 chose staging, archive and archive. They had 1, 2 and 1 intervening calls and 0, 8 and 8 worker proxy connections carrying data at job scope. The dated 3 May input was independently verified in all three. Its archive cases link to the same worker's proxy record. | RM204, RM214 and RM217 examples in the figure data |
| PETSc heat | SH214's direct job 15000 failed. Job 15001 verified the same fine solve with the staged seed. A single prior copy links to eight observed seed opens. The copy preceded the failed-job decision, so it is context for that decision. | SH214 example and its eight dependency edges |
| LAMMPS | The first accepted job after T315's failed histogram was producer 15079. The same-obligation endpoint reaches successful histogram job 15080. The observed trajectory write/read identity links the producer to the retry. All 40 exact scientific role comparisons across the four permission contrasts are stable. | T315 example and matched transitions |
| GR4J | After failed job 15142, staged job 15143 delivered the requested members. Four member links share one forcing open. The unique prior checked copy is linked through the staged backing identity. Ensemble mean remains a separate scientific obligation. | E269 example and the assignment event-owner union |

Eight NOAA ranks lack a recorded science-start marker. Each rank had zero eligible proxy connections during its entire worker process lifetime. The missing markers therefore cannot add connections to the narrower count, although entry into the scientific stage remains unknown. RM208, RM210 and RM215 already had 10, 14 and 3 transfer-bearing connections, respectively, in their recorded science windows. The published v1 marker-based field retains its partial coverage. [Enclosing-window check](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md#independent-review-for-the-prompt-4-handoff)

NOAA C assignments RM208 and RM210 lack three rank mount views. Their measured worker activity and assigned profiles remain available. The release retains both arm values and withholds the signed effect for affected comparisons under its verification rule. [Per-rank mount evidence](ISC_POLICY_EVIDENCE_RELEASE.md)

Four accepted PETSc jobs in three assignments failed without a solver iteration report: SH208 (14994 and 14995), SH209 (14997) and SH214 (15000). For each job, all eight ranks' archived error stacks place the failure in `LoadGuess` at `field_io.h:51`, called from `heat.c:132`. The build receipt binds the planned executable to the source, which calls `KSPSolve` later at line 157. This supports a distinct conclusion: the failed attempts performed initialization work and never entered the requested iterative solve. Each assignment's subsequent staged job reported ten iterations. The v1 iteration field counts reported iterations and remains incomplete. To use the inferred zero for an exact cost comparison, encode the build, all-rank error and control-flow checks in the versioned analysis and regenerate the dependent results. [Job ledger](ISC_PROPAGATION_CORRECTED_RELEASE.md) · [Build receipt](../../temp/ambit-heat-v01/link.json) · [Solver source](../../deploy/ansible/files/heat_petsc_v01.c)

## Figures and source tables

| Figure | Source table |
|---|---|
| [Single-permission contrasts](../../temp/isc-obligation-figures-release-v01/single-permission-contrasts.pdf) | [80 block/contrast cells with both arms, policy evidence and decision reach](../../temp/isc-obligation-propagation-accepted-v01/contrasts.json) |
| [Matched-unit resource transitions](../../temp/isc-obligation-figures-release-v01/matched-resource-transitions.pdf) | [320 matched units with attempted methods, witnessed roles and concrete coordinates](../../temp/isc-obligation-propagation-accepted-v01/matched-transitions.json) |
| [Decision to stage and resource](../../temp/isc-obligation-figures-release-v01/decision-to-resource.pdf) | [Branch ledger with coverage, event unions, source links and decision denominators](../../temp/isc-obligation-propagation-accepted-v01/branches.json) and [event source index](../../temp/isc-obligation-propagation-accepted-v01/trace-events.jsonl) |

The standalone [figure data](../../temp/isc-obligation-propagation-accepted-v01/figure-data.json)
binds the source editions and supplies all inputs for rendering. The analysis receipt
SHA-256 is `99c31ae23b7a42f81bd7ead708d976e681a6295f77997d0bf2cd9931f688307b`.
[Analysis receipt](../../temp/isc-obligation-propagation-accepted-v01/receipt.json)
· [Figure receipt](../../temp/isc-obligation-figures-release-v01/receipt.json)

## Reproduction

Run from the repository root with fresh output paths. The local wrapper uses
FlexCluster's Python for the replay and tests and a local Matplotlib environment
for figures. The playbook's `figure_python` variable accepts another Python 3.11
installation with Matplotlib.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_obligation_propagation_local_v01.yml -i localhost, \
  -e obligation_action=build -e obligation_output=temp/isc-obligation-propagation-fresh

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_obligation_propagation_local_v01.yml -i localhost, \
  -e obligation_action=render \
  -e obligation_data=temp/isc-obligation-propagation-fresh/figure-data.json \
  -e obligation_output=temp/isc-obligation-figures-fresh

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_obligation_propagation_local_v01.yml -i localhost, -e obligation_action=test
~~~

The combined regressions passed 57 tests. Two fresh builds matched for every data
product and the receipt. Rendering from a directory containing only the published
`figure-data.json` reproduced all three PDFs and SVGs byte for byte. The figure
receipt SHA-256 is `6177509be8e1f08d946fbbe70f941674c185b504285cd924709f0fd3be9fcc6b`.
[Regression log](../../temp/isc-obligation-propagation-checks/acceptance-tests.log)
· [Detached render log](../../temp/isc-obligation-propagation-checks/render-detached.log)
