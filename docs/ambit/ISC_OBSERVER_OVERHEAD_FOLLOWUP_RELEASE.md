# Observer overhead and offline claim corrections

The two offline editions use the same original assignments and sealed inputs as the
corrected propagation release. They add one measurement each. The four live overhead
arms are unstarted. [Corrected release](ISC_PROPAGATION_CORRECTED_RELEASE.md) ·
[Original handoff](ISC_OBSERVER_OVERHEAD_HANDOFF.md)

## 1. Observer overhead on White Lion

The [frozen design](isc_observer_overhead_v1.json), SHA-256
`54da19ff1224119c4dce6fd8a6cb4ae0e617933544c63ea470bb660b378044bf`, specifies four
fresh arm IDs and output directories. It takes only RF914's profile B login-fetch case
(job 15152), including the eight OISST input hashes, two login acquisitions and six
project reads. It pins the reference, deployment, timing boundary and expected host
releases. The new allocation cap is eight minutes per four-node arm. Native collection
is the intended toggle. The optional passive SPANK callback, site policy, launcher and
independent scientific checker are common to both modes. The proposed primary time is
foreground scientific-step wall time including launch on the batch host. Queue wait,
preparation, archive finalization and replay require separate records.

The read-only FlexCluster preflight succeeded at 21:36 CET on 30 November. On all five
hosts the selected observer release, runtime digest and site policy stack matched
the plan, with no owner file or receiver socket. The queue snapshot was empty. Free local AMBIT storage was
3, 3, 6, 3 and 4 GiB on login and nodes 4–7, rounded down, and shared storage had 343
GiB free. This snapshot establishes the selected predecessor and available space at one
instant. The worker capture attaches to the host's Slurm step cgroup subtree and sole
receiver, so an exclusive operating window for login and nodes 4–7 is pending. The
existing measured runner gates on active collection. A separate single-case launcher that
preserves the independent checks and records both timing boundaries in ON and OFF still
requires implementation and qualification before dispatch.
[Read-only receipt](../../temp/isc-overhead-preflight-readonly-001.json) ·
[Preflight transcript](../../temp/isc-overhead-followup-checks/white-lion-preflight-escalated.log)

The offline reader rejects a changed job or route, missing timer, invalid order or
unverified state and computes signed nanosecond and percentage differences from monotonic
boundaries. It can accept a hash-pinned arm receipt with
`-e followup_arm_receipts=PATH -e followup_arm_pin=SHA256`. Its current table shows
four unstarted arms and two unavailable comparisons. Independent White Lion timing,
scientific, route and restoration verification are therefore pending, and there is no
measured overhead value. The intended quantity is the incremental scientific-step wall
time of enabling RF914's native capture with the passive hook and enforcement held fixed.
[Unstarted arm table](../../temp/isc-observer-overhead-v1-status/paper-table.md) ·
[Reader](../../src/ambit/study_observer_overhead.py)

## 2. NOAA scientific-stage proxy connections

The new endpoint counts distinct worker connections carrying positive send or receive
data between the verified scientific-start marker and kernel exit. When that marker
is unavailable, any stage lies inside the executable lifetime of the same ranked
process. A complete inventory with zero eligible connections bounds the stage count
to zero. Potential connections in an enclosing lifetime can bound the count above
without establishing a stage entry. Each socket occurrence counts once across its
transfer records. The marker-only measurement stays available in the prior edition.

A separate raw-record recount reopened the pinned host archives, verified the job,
rank, host, boot and process against the published marker and independently joined
the connect and positive-transfer records. It agreed rank by rank in full, transfer
withheld and connect withheld modes. All eight ranks with absent markers had empty
complete connection inventories. Their stage entry remains unknown.

| NOAA assignment | Prior marker-based bounds | Corrected distinct connections | Ranks with absent markers |
|---|---:|---:|---:|
| RM208 | 10 to unknown | 10 | 4 |
| RM210 | 14 to unknown | 14 | 1 |
| RM215 | 3 to unknown | 3 | 3 |

The full-evidence result is exact for all 20 assignments, including one reconciled
no-job closure. The total is 89 distinct connections across 176 rank lifetimes.
With transfer records withheld, 87 rank-level zeros survive and 89 rank-level
answers have a nontrivial interval. With connect linkage withheld, all 176
rank-level counts remain unresolved. The existing strict transfer coverage remains
162/176. Exact bytes and transfer-event totals, scientific acquisition, rank mount
verification and the original policy contrast gate retain their own evidence. The
gate still withholds affected comparisons for RM208 and RM210. The scientific-stage
panel uses its newly named endpoint. The original executable-lifetime panel remains
available in the earlier figure edition.
[Rank answers and evidence](../../temp/isc-noaa-stage-proxy-v1-final/results.json) ·
[Per-assignment table](../../temp/isc-noaa-stage-proxy-v1-final/paper-table.md) ·
[Contrast and figure data](../../temp/isc-noaa-stage-proxy-v1-final/figure-data.json)

## 3. PETSc accepted-job solver iterations

The new edition accounts for all 15 accepted solve jobs across the 20 heat assignments.
It compares the terminal rank stacks with the build-linked source and native successful
execs. The archived job plan pins the binary and the read-only build bind. The archived
launcher checks the executable digest before exposing that bind to the ranks. The four
failed jobs have complete eight-rank terminal evidence and a collective failure in
`LoadGuess` at `field_io.h:51`, called from `heat.c:132` before `KSPSolve` at
`heat.c:157`. The independent stack recount verified these addresses for every rank.
The subsequent staged solves each reported ten iterations in one job-level record.

| PETSc assignment | Verified pre-solver zero jobs | Staged retry | Corrected trial iterations |
|---|---|---|---:|
| SH208 | 14994, 14995 | 14996 | 10 |
| SH209 | 14997 | 14998 | 10 |
| SH214 | 15000 | 15001 | 10 |

The other 11 job counts match the previous edition. The four zeros resolve three
trial totals and leave accepted jobs, scientific verdicts, and initialization and
seed-access work visible. Reconciled no-job trials contribute an empty job sum. The
derived figure data regenerate the iteration-cost contrasts under the existing policy
gate. These changes are scoped to solver iterations. [Job and trial evidence](../../temp/isc-petsc-iterations-v1-final/results.json) ·
[Per-assignment table](../../temp/isc-petsc-iterations-v1-final/paper-table.md) ·
[Contrast and figure data](../../temp/isc-petsc-iterations-v1-final/figure-data.json)

## Corrected single-permission contrast figure

The regenerated four-workflow figure preserves all 80 cells, their assignment
reach and the previous policy gates. No displayed NOAA contrast changes sign or
value when the figure is projected onto the scientific-stage endpoint. Six PETSc
cells now receive signed values. B→C and D→C are 0 and +10 in block 02, and
both are +10 in block 03. A→D and D→C are 0 and −10 in block 04. LAMMPS and
GR4J retain their earlier data. The matched-unit and decision-to-resource figures
retain their original endpoints and data.
[Corrected figure](../../output/pdf/isc-overhead-followup-v1/single-permission-contrasts.pdf) ·
[Figure source](../../temp/isc-overhead-followup-figure-data-v1/figure-data.json) ·
[Cell-by-cell comparison](../../temp/isc-overhead-followup-figure-data-v1/comparison.json) ·
[Render receipt](../../output/pdf/isc-overhead-followup-v1/receipt.json)

The PDF SHA-256 is `94934a627780c599406087b1b49e8ad17cb8c03c613b7f80719eff27272367ae`.
The source receipt SHA-256 is `897cc0da5de3eba8021204117c8101258ece1ab195541aca445c6d62a9b4f741`.
Clean second runs reproduced the source, PDF, SVG and render receipt byte for byte.
[Repeat render transcript](../../temp/isc-overhead-followup-checks/figure-render-repeat.log)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_overhead_followups_local_v01.yml -i localhost, \
  -e followup_action=overlay -e followup_output=temp/isc-overhead-figure-data-fresh
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_obligation_propagation_local_v01.yml -i localhost, \
  -e obligation_action=render -e obligation_contrast_only=true \
  -e obligation_data=temp/isc-overhead-figure-data-fresh/figure-data.json \
  -e obligation_output=output/pdf/isc-overhead-figure-fresh
```

## Reproduction and verification

Run from the repository root, using a fresh destination suffix. The reader is pinned
to manifest SHA-256 `700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a`.
The two accepted offline products each reproduced byte for byte in a second clean
directory. Each receipt records the reader and product hashes.

```bash
for component in study_stage_proxy study_heat_iterations; do
  for copy in 1 2; do
    AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
      deploy/ansible/isc_overhead_followups_local_v01.yml -i localhost, \
      -e followup_action=replay -e followup_component="$component" \
      -e followup_output="temp/isc-followup-reproduce-$component-$copy"
  done
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/isc_overhead_followups_local_v01.yml -i localhost, \
    -e followup_action=verify -e followup_component="$component" \
    -e followup_output="temp/isc-followup-reproduce-$component-1" \
    -e followup_compare="temp/isc-followup-reproduce-$component-2"
done
```

| Edition | Receipt SHA-256 | Results SHA-256 |
|---|---|---|
| NOAA scientific stage | `2686a11608aae36a3accb52de83d11cf908978f501d8d9734e309ab68494cda2` | `1c8d41eaf1546517e185b2508eeb4fc9876e9397b300628ec93bf87527a2dcc2` |
| PETSc iterations | `6caac3e720b8b02d9be750fbdca85b94930c4817579d3a2266fa542d7e482954` | `57469756f78806715432a9142fcc93d118d0848ed94541155be43b5a24a63b92` |
| Overhead pending | `3ab00e6b1a39bb798217d033bd2ff91dac0667b3a57b28fa3f8678a3c4ec44ee` | `5dc8e7625fced8d9d3dbb1a4257d1e0bb5df437509da53f9be4b293f818d80f1` |

[NOAA hash verification](../../temp/isc-overhead-followup-checks/isc-noaa-stage-proxy-v1-final-verify.log) ·
[PETSc hash verification](../../temp/isc-overhead-followup-checks/isc-petsc-iterations-v1-final-verify.log)

The combined regression run passed all 51 tests. The full portable run with access
to local test sockets recorded 7,190 passes, 90 skips and one failure. The failure
came from the parent wrapper's configuration variables overriding the isolated
wrapper fixture. The localhost play now removes those inherited variables before
starting tests. The isolated wrapper test passed after that correction. The full
suite was completed with the earlier test environment, and the last environment
change was verified by the targeted rerun. Skip reasons are retained in the full
transcript. [Focused tests](../../temp/isc-overhead-followup-checks/combined-focused-final.log) ·
[Full run](../../temp/isc-overhead-followup-checks/full-tests-local-sockets.log) ·
[Wrapper test after the correction](../../temp/isc-overhead-followup-checks/wrapper-isolation-tests.log)

The read-only White Lion preflight can be repeated under a fresh ID. The owner
and receiver checks and the observed hook and policy digests establish the
predecessor baseline for restoration. If that baseline still matches RF914
at dispatch, leave the common hook selected. Stop only the session-owned
capture after each ON arm. Independently re-read the five hook and policy
digests, owner files and sockets against the baseline. This is a proposed
restoration criterion. There was no state transition in the recorded preflight.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_observer_overhead_preflight_v01.yml \
  -e overhead_preflight_id=isc-overhead-preflight-fresh
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_overhead_followups_local_v01.yml -i localhost, \
  -e followup_action=focused
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_overhead_followups_local_v01.yml -i localhost, \
  -e followup_action=full
```
