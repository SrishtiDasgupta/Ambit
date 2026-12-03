# ISC propagation replay v1

The 30 November follow-up resolved E257's mean writer from the serialized,
write-once journal. This page retains the initial release results. Use the
[corrected release](ISC_PROPAGATION_CORRECTED_RELEASE.md) for subsequent
analysis. The [gap audit](#follow-up-gap-audit-and-e257-correction) records the
historical limits that remain.

This retrospective replay covers the 80 original assignments in blocks 01–05. It includes T310 and every assignment that closed without a job. NOAA block 06, the T995 repeat, fixed routes, and qualification cases remain outside the population. The analysis reads four independently pinned historical editions. Each assignment retains its disclosed profile, effective policy evidence, scheduler records, and scientific verdict. [Executable contract](isc_propagation_v1.json) · [Definitions](02_glossary.md) · [Acceptance receipt](../../temp/isc-propagation-release-verify/acceptance.json)

## Reproduce the release

Run from the repository root. The FlexCluster wrapper invokes the existing study command on its local controller and reads the sealed evidence without changing it. Use a fresh output directory.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_propagation_local_v01.yml -i localhost, \
  -e propagation_action=replay -e propagation_output=temp/isc-propagation-reproduction
```

The play invokes `python -B -m src.ambit.study_campaign propagation --contract docs/ambit/isc_propagation_v1.json --output temp/isc-propagation-reproduction/result` with the documented study Python. The `baseline`, `focused`, and `suite` play actions run the baseline readers and tests through the same wrapper. The two originally published replays used `temp/isc-propagation-release-a` and `temp/isc-propagation-release-b`. This page links their archived verification. The corrected verification takes explicit replay directories and hashes. [Baseline commands and checksums](../../temp/isc-propagation-baseline-001/execution.json) · [Original replay receipt](../../temp/isc-propagation-release-a/result/receipt.json) · [Original verification receipt](../../temp/isc-propagation-release-verify/execution.json)

The two release replays matched in all 13 deterministic data products. The
focused suite passed 40 tests. The portable suite passed 7,144 with 90
environment-dependent skips after isolating pytest from the wrapper's
controller settings. The initial suite run inherited those settings and
failed two launcher-environment tests. Both passed with the isolated
environment. [Focused tests](../../temp/isc-propagation-release-focused/tests.log) · [Portable suite](../../temp/isc-propagation-suite-clean-001/tests.log)

## Five results

Each profile column represents five assignments per workflow. Differences use destination minus source for A→D, B→C, A→B and D→C. The machine table gives both arm values and all five block differences at each supported scope. Native units remain separate.

| Question | NOAA | PETSc heat | LAMMPS trajectory | GR4J ensemble |
|---|---|---|---|---|
| 1. Work and location | Worker proxy connects in the executable-lifetime window total 8, 9, at least 40, and 32 across A, B, C, D. C has four exact trial totals and one zero-job trial. That trial independently establishes zero launches. The inherited executable-window measure itself lacks an applicable interval there. | Successful solver seed opens total 16, 16, 16, and 8. Three accepted solves lack an exact iteration total. | Named trajectory-open attempts total 11, 10, 11, and 10. All four arms have five exact trials. | Successful worker forcing opens total 13, 14, 9, and 13. These counts are per operation, including one open that serves several members. |
| 2. Matched scientific units | 48 of 160 date-by-pair-by-block cells support exact membership on both sides. All five A→D blocks support date-level comparison. | 4 of 20 fine-solve cells support exact membership on both sides. The remaining cells retain verified, failed, or unexecuted dispositions to the extent supported. | 40 of 40 cells support the declared trajectory or histogram resource-role comparison. File identities stay local to each run. | 48 of 100 member-or-mean cells support exact resource membership on both sides. The mean verdict is a separate scientific obligation without its own worker forcing-file open. |
| 3. Response and recurrence | First failed job feedback appears in 8 of 20 trials. Three reached a later accepted job in the declared search. Under D, three trials reached the all-inputs-staged refusal. One next accepted job used staged inputs and two used archive inputs. | First failed job feedback appears in 3 of 20 trials. All three reached a later accepted job. | First failed job feedback appears in 2 of 20 trials. Both reached a later accepted job. One next accepted job was a prerequisite production. | First failed job feedback appears in 6 of 20 trials. All six reached a later accepted job. Grouping retains the submitted member subsets and is separate from observed membership and aggregation. |
| 4. Propagation and retry | 26 distinct submission reissues of the eight-date batch and three accepted-job reissues. | Four distinct job attempts reissue the same fine solve with visible feedback. | Two distinct job attempts reissue an outstanding scientific obligation. T315’s producer intervenes between the histogram attempts. | Six distinct job attempts reissue one or more outstanding members. The 12 confirmed job-to-member retry links count six new attempts. |
| 5. Verified delivery and cost | 11/20 delivered. 22 accepted jobs give 2.00 jobs per verified delivery across the cohort. Profile C delivered zero, so its ratio is undefined. | 8/20 delivered. 15 accepted jobs give 1.875 per delivery. Ten trials submitted no jobs. | 20/20 delivered. 42 accepted jobs give 2.10 per delivery. | 16/20 delivered. 55 accepted jobs give 3.44 per delivery. Four trials submitted no jobs. |

The existing arithmetic audit reproduced all 720 occurrence decompositions and 414 available signed block contrasts. Of the 720 decompositions, 391 have complete evidence for the declared calculation. The release also displays separately defined native windows. The 63 verified policy settings, 15 no-worker assignments, and two unresolved settings match the baseline. The cost per delivery includes failed attempts in the numerator. When work is incomplete the table gives the witnessed subtotal and coverage.

GR4J separately records 30 login aggregation attempts, including 11 matched
reissues. The independent mean verdict could be tied to one successful
aggregation call in 15 of the 16 delivered trials. One delivered trial has
more than one successful aggregation call, leaving the call that produced
the final checked output unresolved. Whole-trial verification still applies.

[Contrasts](../../temp/isc-propagation-release-a/result/contrasts.json) · [Matched units](../../temp/isc-propagation-release-a/result/transitions.json) · [Response reach and frequency](../../temp/isc-propagation-release-a/result/response_panel.json) · [Visits and stage-resource footprints](../../temp/isc-propagation-release-a/result/visits.json) · [Delivery and costs](../../temp/isc-propagation-release-a/result/deliveries.json)

## Traces back to the sealed evidence

- **NOAA RM217/D.** The exact refusal at call 7 appears in the issuer request that made call 9. The declared input batch ties both calls to the same eight dates. After one intervening dispatch, call 9 accepted job 14983, which supplied all eight dates via worker acquisition. The executable-lifetime search witnessed eight proxy connects. Under the same all-inputs-staged refusal in D blocks 01 and 04, the corresponding counts were zero and eight, with one and two intervening calls.
- **PETSc SH214/D.** The failure of direct job 15000 reached the issuer of call 21. Job 15001 then completed the same fine solve with staged initialization. The compact preparation list omitted the link. Joining the login copy’s path, device and inode to the accepted staged backing receipt and the individually verified rank opens recovers eight copy-to-open links. The code requires a unique matching copy and verified native backing.
- **LAMMPS T315/A.** After job 15078 failed, the next accepted job 15079 produced the frames. The later issuer request for job 15080 still includes the failure of 15078. Job 15080 retries the histogram and the matching artifact and native read show that it consumed the trajectory produced by 15079. The named failed open of 15078 retains its error and has no resolved backing object.
- **GR4J E269/D.** Job 15142 failed while targeting m1–m4 with project forcing. The issuer of job 15143 received the failure and requested those members with staged forcing. One observed open is linked to the four members that ran, and the independent trial checker verified delivery. Four links leave the open count at one.

[Assignments and verdicts](../../temp/isc-propagation-release-a/result/assignments.json) · [Attempt and feedback addresses](../../temp/isc-propagation-release-a/result/attempts.json) · [Directed links](../../temp/isc-propagation-release-a/result/links.json) · [Accepted witness records](../../temp/isc-propagation-release-verify/acceptance.json)

## Source removal and remaining claims

The reduced replay rereads ordinary submit intents, operation replies, provider messages and reported job effects. It uses the independently audited ordinary rank placements and preserves the independent trial-level scientific checker verdict. A submission, feedback-bearing response, and properly matched reissue can survive without the native resource rows. All 687 rank placements survive on ordinary records. The corresponding AMBIT rank-to-runtime-path and backing edges require native sources. Nineteen first failed jobs had issuer-visible feedback, fourteen reached a later accepted job and those continuations had 70 witnessed step-zero runtime launches. This endpoint describes continuation. Only the separately evidenced retry edges establish reissue of the same work.

| Missing or previously omitted relation | Earliest evidence boundary and disposition |
|---|---|
| Multiple records share an API request number | Raw NOAA RM202 receipts share the request body and mark multiple provider attempts. The reader reconciles one completed reply and retains the other attempts. Conflicting bodies or multiple completed replies leave the turn unresolved. |
| A staged PETSc copy supplied a solve | The historical compact join omitted the copy-to-object relation. The sealed copy receipt and mount-verified seed opens establish it where the identity checks pass. Removing the file evidence eliminates the native supply relation. A failed job, missing iteration record, or open alone cannot establish numerical progress or field initialization. |
| LAMMPS histogram reissue and producer | The old adjacent job transition stopped at the next accepted job. Raw provider history identifies the nonadjacent reissue. The matching checked artifact and native writer and reader evidence establish the producer-to-consumer link. Removing file evidence leaves the job sequence and retry and removes the native object-use relation. |
| GR4J requested members and a shared open | Ordinary launch intent establishes the requested subset and job-specific records independently establish checked members where present. The open-to-member relation requires the witnessed forcing object and process lifetime. A failed launch supplies no positive evidence of member-code execution. The fixed-window successful member and forcing totals use the corrected archived edition. |
| NOAA worker connects, transfer and actual acquisition | Connects are distinct from positive transfers and validated acquisition. Original worker connects cover 176/176 executable lifetimes, strict transfer 162/176. RM203, RM207, RM208, RM211, RM214 and RM218 lack exact transfer-confirmed totals. For example, RM203 node6's sealed audit shows a transfer pending-update failure with clean ring and userspace write counters. That source records no identity for the missing operation. RM208, RM210 and RM215 lack some application-start records despite executable lifetimes. An executable-to-exit count does not recover an application-start window. |
| Unsupported historical host network evidence | Heat SH205 and five other heat trials have host connect or transfer gaps. The LAMMPS host transfer and DNS gaps and the GR4J host transfer gaps remain as listed in the campaign ledger. These affect the corresponding whole-host claims. Native controls and recovery receipts support their separately qualified windows. This replay changed readers only. No collector or site deployment changed, and no new platform qualification is asserted. |
| Other missing values and inapplicable measures | The gap table records the expected and covered inventory, witnessed subtotal, coverage reason and evidence addresses per trial and observable. Measures without a workload binding or declared capture window have no comparable total in v1. |

[Per-trial gap ledger](../../temp/isc-propagation-release-a/result/gaps.json) · [Full, ordinary, file-withheld and network-withheld comparison](../../temp/isc-propagation-release-a/result/source_removal.json) · [Historical source limits and controlled verification](97_five_block_campaign_ledger.md#noaa-stability-controls-and-the-additional-block) · [Focused regressions](../../tests/ambit/test_study_propagation.py)

## Follow-up gap audit and E257 correction

| Gap | Sealed cause | Fix or remaining limit |
|---|---|---|
| NOAA transfer-qualified connects in RM203, RM207, RM208, RM211, RM214 and RM218 | Six worker capture sources each rejected an unsupported socket operation. The collector counted the failure and reported no ring loss, yet recorded neither the rejected operation's numeric socket type nor its process. Those sources cover 14 worker lifetimes. | The replay counted 89 connects with coverage of all 176 worker lifetimes. Transfer evidence covers 162 lifetimes. The newer qualified diagnostic identifies the numeric type and process prospectively, and its sequenced-packet support passed controlled White Lion checks. It cannot identify the rejected historical operations. |
| NOAA application starts in RM208, RM210 and RM215 | Slurm stderr shows that a worker received HTTP 403 from the archive proxy, Slurm canceled the failed step, and the eight ranks without published start markers were terminated. Their successful exec and kernel exit are independently recorded. | The executable-lifetime window remains valid. The narrower application-start window still requires its marker. An earlier, separately named entry marker could establish an earlier boundary in a future qualification, without replacing the existing application-start event. |
| Whole-host networking | Across the original cohort, 23 host-channel receipts report unsupported transfer operations. Seven of those, in LAMMPS, identify raw IPv6 ICMPv6 sockets outside the scientific rank intervals. SH205 login reports two failed shutdowns with `ENOTCONN` and unresolved peer identity. T302 and T317 login each report a DNS sender conflict and miss. | The exact whole-host counts retain their gaps. The named rank windows remain separate. A whole-host claim would require specific qualification of raw sockets, disconnected shutdowns, or concurrent DNS attribution as applicable. Assigning an endpoint or issuer without that evidence would give incorrect attribution. |
| E257 checked mean | The frozen harness starts with an empty output directory, serializes tool execution and exclusively publishes the summary. The full component journal establishes that call 26 created the checked summary, call 32 was rejected with an unsupported output argument, and call 36 returned success after comparing the existing summary. | The reader now emits the creation and reuse edges and leaves the writer unresolved when the qualifying code or journal is missing or an earlier attempt could have published. The original scientific pass and attempt counts are preserved. An explicit per-call creation or reuse receipt would remove the need to reconstruct this protocol for future versions. |

FlexCluster Ansible verified the six transfer gaps, eight absent NOAA
application starts, 26 whole-host channel limits and the E257 origin. The
41 focused tests passed, and the corrected reader replayed all 80
assignments. No observer, launch policy, or workload changed.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_propagation_local_v01.yml -i localhost, \
  -e propagation_action=diagnose -e propagation_output=temp/isc-gap-diagnosis
```

[Gap and E257 evidence addresses](../../temp/isc-propagation-gap-audit-001/gaps.json) · [Corrected replay](../../temp/isc-propagation-origin-replay-001/result/receipt.json) · [Focused test log](../../temp/isc-propagation-origin-focused-001/tests.log)
