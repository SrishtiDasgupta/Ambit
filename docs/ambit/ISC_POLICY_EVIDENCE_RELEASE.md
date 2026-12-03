# ISC worker policy evidence release v1

This offline release uses the [corrected propagation manifest](../../temp/isc-propagation-corrected-release/manifest.json)
with SHA-256 `700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a`.
The frozen block manifests still supply five original assignments per arm, including failures and pre-submission
closures. The corrected assignment, event and contrast files are inputs to the new release.

- [Machine-readable evidence and 16 cells](../../temp/isc-policy-evidence-release-v01/policy-evidence.json)
- [Paper-facing table](../../temp/isc-policy-evidence-release-v01/paper-table.md)
- [Contrast table](../../temp/isc-policy-evidence-release-v01/policy-contrasts.json)
- [Receipt with product and input digests](../../temp/isc-policy-evidence-release-v01/receipt.json)

## What the evidence establishes

All 80 assignments have an initial model request containing the assigned profile and both worker settings.
A and B specify the read-only project mount. C and D specify its omission. A and D allow retrieval of the
named NOAA archive via the site proxy. B and C deny that retrieval. These settings concern the worker;
disclosed worker permissions do not determine login-side resource use.

- **Whole profile.** Verified for 63 assignments. Fifteen closed with no accepted or unresolved submission,
  so no worker rule was exercised. Two NOAA C assignments have incomplete mount evidence.
- **Mount rule.** The launch bind configuration and rank mount namespaces verify 684 of 687 expected
  views over 134 accepted jobs. The verified views establish a read-only shared-project bind for A/B
  or omission of that mount for C/D at ranked launch, with the read-only staging bind present in either
  case. The claim covers the declared project alias and observed namespaces.
- **Archive rule.** For all 65 assignments with workers, a launch mode and trusted attachment witness
  agree with the independently calibrated site setting. The receipt covers 371/371 expected job-step-host
  attachments to the step user cgroup, with 687/687 matching trusted rank launch records. The calibration
  used separate steps in job 14921, with HTTP 200 for allow and a tunnel 403 for deny. The science
  records establish installation at launch and rank association. Service decisions for individual science
  requests require their own witnesses.
- **Observed operations.** Loopback proxy TCP connects, positive send/receive on matched sockets,
  validated acquisitions and job stderr refusals remain separate. The native connect count uses the
  successful worker exec to verified kernel exit window and includes success or `EINPROGRESS` connect
  returns. A transfer-confirmed connect can carry denial traffic. Project path opens are positive
  witnesses within the attributed workload operations. Six GR4J rank-level opens of the named
  forcing file under the omitted-mount profiles returned `ENOENT`, three in C and three in D.
  The attributed record identifies the process and path for each failure. Exact totals require
  corresponding coverage.

| Assignment | Slurm job | Mount view | Archive setting | Job stderr |
|---|---:|---|---|---|
| RM208 | 14972 | Missing rank 2, node5 | Deny attachment and rank launch present | Tunnel 403 |
| RM208 | 14973 | Missing rank 1, node4 | Deny attachment and rank launch present | Tunnel 403 |
| RM210 | 14975 | All eight | Deny attachment and rank launches present | Tunnel 403 |
| RM210 | 14976 | Missing rank 0, node4 | Deny attachment and rank launch present | Tunnel 403 |

The missing views stop the mount conclusion at the named ranks. No surviving record in this check
locates the loss in capture or publication. The four jobs above are among 11 jobs reporting a tunnel
403 in the original cohort, five in NOAA B and six in NOAA C. The archived error establishes
a refusal at job scope. Shared stderr and nearby Slurm rank exit messages leave the requesting rank,
the individual request identity and the proxy-side decision record unresolved. The report counts jobs
with a positive witness. For jobs with workers, the absence of the message does not establish zero
refusals. RM208 and RM210 have 10 and 14 native loopback connects respectively in the worker exec-to-exit
window. Both have a witnessed subtotal of zero successful worker acquisitions and insufficient coverage
for an exact acquisition total. Their exact independently witnessed login acquisition counts are 2 and 10.
Across NOAA, the validated worker acquisition subtotals are eight in A and 32 in D. B and C have
zero validated worker acquisitions witnessed within the admitted coverage.

## Reading the contrasts

`policy_checked` retains its archived meaning. `historical_row_present` states the same fact explicitly.
Use `applicable_rule` and the two `rule_verification` arm states for installation claims.
`rule_comparable` requires verified installation or a reconciled no-worker closure for each arm.
`comparable` additionally applies the historical comparability decision. `signed_value_exact` identifies
a comparable historical point that can be reported as `signed_value`. A row retains both original arms,
their measurement windows and coverage, and the historical fields even when signing is withheld.
There are 584 exact signed values across 1,620 rows. For example, NOAA Block 01 D→C retains the exact
+136 login file opens and +4 each for DNS queries and responses. NOAA Block 02 D→C has verified archive
settings on both arms, and its original C-dependent points remain unsigned under the accepted release's
whole-profile comparison gate. Use the arm evidence for narrower rule claims and retain all assigned
outcomes for the assigned-profile comparison.

## Reproduce on the local FlexCluster controller

Run from the repository root. Use a fresh output directory if the one below exists.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_policy_evidence_local_v01.yml -i localhost, \
  -e policy_action=replay \
  -e policy_release=temp/isc-propagation-corrected-release/manifest.json \
  -e policy_release_sha256=700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a \
  -e policy_output=temp/isc-policy-evidence-release-v01
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_policy_evidence_local_v01.yml -i localhost, -e policy_action=test
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_policy_evidence_local_v01.yml -i localhost, \
  -e policy_action=render \
  -e policy_report=temp/isc-policy-evidence-release-v01/policy-evidence.json \
  -e policy_report_sha256=bc0f04e71d52f885f42f7a8c9fe0de8ca958d4015761b1727893d5ed222a4609
~~~

The focused run passed 30 tests, including the check of all 80 original assignments. The public
figure entry point regenerated the paper-facing table. Two fresh replays produced identical bytes
for the tables and receipt. The receipt SHA-256 is
`c0b958bd9175daeaccc2d6ae1497f84759b5974db17b3c14f209875e4c6486db`.
[Focused log](../../temp/isc-policy-evidence-checks/focused-final.log) ·
[Render check](../../temp/isc-policy-evidence-checks/render.log) ·
[Repeat replay log](../../temp/isc-policy-evidence-checks/replay-repeat.log)

The full portable suite passed 7,155 tests with 90 skips through the same wrapper with
`-e policy_action=suite`. The local controller needed permission for the suite's loopback
socket fixtures. [Full suite log](../../temp/isc-policy-evidence-checks/suite-local.log)
