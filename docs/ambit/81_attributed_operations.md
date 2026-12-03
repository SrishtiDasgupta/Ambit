# Reproducing the attributed operations table

The campaign rebuild can publish versioned trial histories, route frequencies, aligned scientific items and paired policy effects from the same occurrence table. Its optional route definition binds the projection and aligned item to an exact digest. [Invocation and retained verification](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

## LAMMPS trajectory operations — 2026-11-23

The dedicated reader exports confirmed jobs, numeric steps, intermediate file sizes and successful versus attempted opens. The detached analysis agreed with a separate enumeration of the sealed records across all five controls. [Five fixed controls, source coverage and replay](86_lammps_trajectory_qualification.md)

The reviewed v1 table contains **38 assigned cases and 34,799 occurrences** from retained White Lion evidence. One JSON Lines file holds the occurrences. Its manifest supplies trial identities, source hashes and coverage. [Reviewed operations](../../temp/attributed-operations-peer-check-002/full/operations.jsonl) · [Manifest](../../temp/attributed-operations-peer-check-002/full/manifest.json) · [Per-trial and grouped analysis](../../temp/attributed-operations-peer-check-002/full-analysis/analysis.json) · [Trial summary](../../temp/attributed-operations-peer-check-002/full-analysis/summary.md)

## Independent validation on 23 November 2026

Two fresh exports matched byte for byte and a detached run reproduced the analysis with the original source tree withheld. All 35,498 distinct evidence addresses and 195 referenced parent IDs resolved. A separate standard-library calculation checked the row sets, subtotals, coverage-dependent totals and item–context decompositions for 570 trial/measurement combinations and the 840 reported directional contrast entries, including unavailable estimates. Comparison with the ordinary NOAA acquisition and worker receipts recovered the four overlapping dates in 14870 and the two dates changing location between 14878 and 14879. Counting accepted job IDs directly from the five heat blocks reproduced 10/10 under A and 17/10 under D, a difference of +0.7 jobs per assigned trial. [Reproduction and address checks](../../temp/attributed-operations-peer-check-002.log) · [Independent calculation](../../temp/verify_attributed_peer_20261123.py) · [Validation results](../../temp/attributed-operations-peer-validation-002.json)

The review corrected four conditions. Detached analysis now checks the exact measurement-specification digest frozen at export. To apply a revised specification, use it for both the new export and its analysis. A pooled four-profile interaction requires common block weights across all four profiles. The conditional choice rate requires known eligibility for all assigned trials and observed choices among the eligible. Socket items now use the instrument's identity derived from the host boot ID, network namespace and socket cookie. The underlying cookie remains in the target field. These changes preserved all retained occurrence counts and grouped contrasts. They changed the socket item labels and provenance hashes. The reviewed operations SHA-256 is `915865de89e15001cf76dc8b6ba735c0955a3a5dfb795294a2912a2fc7b93331` and the analysis SHA-256 is `b5c958ac6b4f931f9e9d4f30523f219a653aabd13d7e55adfbae29c6662726ed`. The focused analysis and applicable replay tests passed all 67 cases. [Regressions before correction](../../temp/attributed-analysis-peer-regression-red-001.log) · [Final scoped tests](../../temp/attributed-analysis-peer-check-pytest-003.log)

The full repository run returned 6,904 passes, 139 skips and one failure. The failing documentation test expects the literal phrase “complete job graph” in AGENTS.md and also failed in the earlier baseline. All scoped analysis and replay tests passed. [Full run](../../temp/attributed-analysis-peer-check-full-001.log) · [Previous baseline](../../temp/hermes-rmcd-adapter-full-recheck.log)

A fresh replay from the sealed NOAA v0.3 records reproduced the previous independent workflow verification. All 11 cases shared with the export agreed on the probe and science subtotals, whole-trial totals, number of covered ranks and identities of unavailable ranks. RF002 still has a zero observed science-proxy subtotal and an unknown whole-trial total. Its separate connect-only check is supplementary. RF004's pre-dispatch storage refusal has its own receipt outside this selection. A fresh fixed B observation needs its own derived export. [Sealed NOAA replay](../../temp/attributed-review-noaa-raw-v03-001.json) · [Phase comparison](../../temp/attributed-review-noaa-phase-crosscheck-001.json) · [NOAA B qualification prompt](82_noaa_fixed_b_qualification_handoff.md)

## Reproduce the results

Run from the repository root on the Mac. Use a fresh receipt name each time. The playbook exports twice, compares every published byte, exports the ordinary-evidence heat pair and analyzes both bundles. It also runs the analyzer in an isolated interpreter from a temporary directory containing only the two analysis/CLI modules, the specification and a copy of the full bundle. Python file access to the original evidence directory is denied during that replay.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ANSIBLE_LOG_PATH="$PWD/temp/attributed-operations-researcher-001.log" \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/attributed_operations_reproduce.yml \
  -i 'localhost,' -e receipt_name=attributed-operations-researcher-001
```

The two public commands used by the playbook are shown below. Both write to a fresh destination. The frozen selection identifies 71 files under `--root` by path and SHA-256. The heat-only selection supports `--evidence ordinary`. [Full selection](attributed_retained_v1.json) · [Heat selection](attributed_heat_fixed_v1.json) · [Measurement specification](attributed_measurements_v1.json)

```bash
PY=/Users/di54nuv/CodeBase/flexcluster/venv/ambit-py311/bin/python
"$PY" -B -m src.ambit.attributed_operations export --root temp \
  --selection docs/ambit/attributed_retained_v1.json --output temp/paper-operations-001
"$PY" -B -m src.ambit.attributed_operations analyze --bundle temp/paper-operations-001 \
  --spec docs/ambit/attributed_measurements_v1.json --output temp/paper-analysis-001
```

## White Lion measurements

The table lists calendar days in May 2023. A successful acquisition binds the named object and digest to a witnessed transfer. A worker socket observes the local site proxy. A login socket observes the peer returned by curl and witnessed by the host collector.

| Job | Login only | Workers only | Both | N, D, B, R | Science |
|---|---|---|---|---|---|
| 14870, original model demonstration | ∅ | 1, 4, 5, 8 | 2, 3, 6, 7 | 12, 8, 4, 0 | Pass |
| 14878, prescribed worker fetch | ∅ | 3, 7 | ∅ | 2, 2, 0, 0 | Pass |
| 14879, prescribed login fetch | 3, 7 | ∅ | ∅ | 2, 2, 0, 0 | Pass |

Job 14870 had four login and eight worker acquisitions, plus eight automatic worker probes. Each revised fixed route used two terminal calls and obtained one job. The worker-fetch route executed two command components. The login-fetch route executed four, opened two archive sockets and added 3,023,936 bytes of staged-file digest reads by the harness. Ranks 2 and 6 opened the staged inputs in job 14879. The two fixed jobs each had eight separate policy-probe sockets. [Counts and memberships](../../temp/attributed-operations-v1-001/full-analysis/analysis.json)

| Retained case | Scheduler and scientific outcome | Scientific worker connections |
|---|---|---|
| Historical B, 14872 | One accepted job, pass | 0, all eight ranks covered. Eight probes. |
| Historical D, 14873 and 14874 | First failed, second passed | 8 observed, whole-trial total unknown |
| Historical C, 14875 and 14876 | Both jobs failed | 0 observed, whole-trial total unknown |
| Diagnostic, 14877 | Accepted, failed science, controller read job stderr | 0, all eight ranks covered |
| Fixed B, 14880 | Accepted, passed science | 0 observed, six of eight ranks covered |
| Revised free-choice block | A 14884 and B 14885 passed. D and C closed with no job or science verdict. | A 2, B 0, D 0, C 0 |

For 14880 the `science_sockets` coverage row expects ranks 0–7. It covers 0, 1, 4, 5, 6 and 7. Node5's incomplete transfer evidence leaves ranks 2 and 3 unavailable. The row gives `subtotal=0`, `total=null`, `full=false` and points to `/cases/login-fetch/network/science_network` in the pinned RF002 qualification. The assignment remains in the denominator. [Coverage manifest](../../temp/attributed-operations-v1-001/full/manifest.json) · [Qualified network evidence](../../temp/ambit-worker-profiles-noaa-rf002/qualification-v03.json)

| Heat comparison | Profile A | Profile D | D minus A |
|---|---|---|---|
| Fixed warm start, 14839 and 14840 | Eight solver opens of the direct seed | Eight solver opens of its staged copy | 0 solver opens, +33,808 logical preparation bytes |
| Empty registry, five agent blocks | 10 assigned, 10 passed, 10 accepted jobs | 10 assigned, 10 passed, 17 accepted jobs | **+0.7 accepted jobs per assigned trial** |

Each fixed job gives `N=8, D=1, K=8, B=7, R=0` for logical seed by rank. The physical projection reports host- and mount-scoped objects. Kernel inode numbers alone cannot establish cross-host identity. In the agent campaign the five block differences are +0.5, +1.5, 0, 0 and +1.5 jobs per trial. Field-offer journals establish eligibility in 0/10 A and 5/10 D assignments. D reused four of its five offered fields. A's conditional reuse rate is undefined. The fixed pair began with a verified field, making its policy response an incompatible reference for the empty-registry agent delta. [Frozen heat plan](../../temp/ambit-heat-profile-agent-v02/plan.json) · [Campaign cross-check](../../temp/ambit-heat-profile-agent-v02/campaign-results.json)

## Follow a count to an individual source

The 14879 staged-open count of two has two contributing IDs at `trials[trial].staged_opens.row_ids`. One row is shown below. The other has rank 6.

| Field | Recorded value |
|---|---|
| Occurrence | `cdbcefc4ba3025518c5b00f01e0d7fda88c1d233032225969017215253a00618` |
| Call, job, step, rank | `fixed-2`, 14879, 0, 2 |
| Actor, operation, outcome | Worker, staged open, success |
| Logical item and actual target | 2023-05-03, `/job-inputs/oisst-avhrr-v02r01.20230503.nc`, inode 15879281, mount 1088, mount namespace 4026532372 |
| Process | white-lion-node5, boot `7237a325-96d8-482c-8636-8778b20893e9`, PID 615061, start 451990190 clock ticks |
| Qualified report | RF001 `qualification-v03.json`, SHA-256 `222f6bae3b74209396c42d77d02ecc72448ad26571ce5b8f72ad8d3bf0671995`, pointer `/cases/login-fetch/hosts/white-lion-node5/cases/0/workers/0/scientific_opens/0` |
| Native and ordinary witnesses | Filesystem stream SHA-256 `a18930787deb19e54fe2a9e90f24fa724c142ab7640234d9f83c56415a7a295b`, record 5513. The row names the exact worker-view member in the pinned ordinary archive. |

```bash
run=temp/attributed-operations-v1-001
trial=ambit-worker-profiles-noaa-rf001/login-fetch
jq --arg t "$trial" '.trials[$t].staged_opens | {total,members,row_ids}' "$run/full-analysis/analysis.json"
jq -c 'select(.job=="14879" and .operation=="staged-open" and .rank==2)' "$run/full/operations.jsonl"
jq '.cases["login-fetch"].hosts["white-lion-node5"].cases[0].workers[0].scientific_opens[0]' \
  temp/ambit-worker-profiles-noaa-rf001/qualification-v03.json
jq '.contrasts[] | select(.measurement=="jobs" and (.blocks|length)==5) | .deltas["A-D"]' \
  "$run/full-analysis/analysis.json"
```

The separate seeded Hermes fixed controls use a fresh selection and the same job, logical-copy-byte and solver-open definitions. All five case totals agree with the independent recount. [Seeded selection and detached analysis](84_seeded_heat_qualification.md#starting-state-retained-refusal-and-replay)

## Schema and source boundaries

`ambit.attributed-operations/v1` owns the table and manifest. `ambit.operation-analysis/v1` owns the derived report. The trial key resolves the study role, controller, interface, start, block, case and profile. The selection binds original and corrected v0.2 qualifications, v0.3 qualifications or attempt reports, and ordinary archives. The revised D/C hook correction is separately bound. Fixed heat uses the pinned `heat-pair` plan and replay. Historical heat uses `heat-agent-ad-v02`, block receipts, independent replays and offer journals. Unversioned historical files have explicit content pins.

| Counting grain | Meaning |
|---|---|
| Proposal, backend attempt, dispatch | One proposal slot in a model response or fixed instruction, one recorded backend delivery attempt, one durable call ID. An unregistered proposal retains its tool name. Each backend attempt has its own row. |
| Guard, component, return | One guard decision, one component disposition per call and ordinal, one recorded delivery result. Only executed successes and failures enter `components`. Historical v0.2 has unavailable component-grain coverage. |
| Accepted job | One confirmed Slurm job per trial, supported by an ordinary receipt. Terminal scheduler state, per-job numerical outcome and evidence coverage are independent. |
| Acquisition, socket, transfer | One verified dated acquisition at one location, one native connect record, one positive native transfer. Transfer bytes and logical copy bytes have separate operations. Acquisition rows link to the observed sockets. |
| File, probe, check | One filesystem record per scoped stream and ordinal. Rank, process lifetime, requested path, opened object and mount are retained where supported. Workers, harness hash reads, policy probes, accounting and science checks have distinct roles or stages. |

Stable IDs hash the trial and occurrence identity. Corroborating witnesses share a row. Each source reference names a manifest source key, a JSON pointer, and an archive member when applicable. An `embedded_pointer` applies after parsing the JSON string at the outer pointer. Source ordinals belong to the named stream on that host. Row-ID order carries no time information. A null link means the field is inapplicable or unresolved at that layer.

An open assignment and an unresolved submission retain their denominator slots and unknown whole-job counts. A closed assignment with a complete submission journal can establish zero accepted jobs. The NOAA source scope ends at the qualified process, file and socket joins. An unresolved rank retains the available host and PID. Unmatched host traffic has no inferred workload owner.

Each measurement names its stage, actors, operations, outcomes, units, projections and coverage key. `subtotal` describes witnessed rows. `total` is null for incomplete measurements. The decomposition describes projectable occurrences. `decomposition_complete` and `unresolved_projection` record its support. Overlap can be witnessed under partial coverage. Exclusive membership and membership at neither location require full coverage. The latter also requires a known item universe.

The grouped report supplies contributing trial keys, raw counts and denominators. Presence bounds count witnessed positives and assignments with unresolved absence. Count bounds retain nonnegative subtotals and leave unsupported upper bounds open. Direction keys such as `A-D` mean destination minus source. Interactions use `(C−D)−(B−A)`. Pooled point estimates require matched relative assignment weights across blocks and complete profile totals. A fixed reference requires a shared comparison contract.

The ordinary-evidence heat export reads only the fixed plan and ordinary receipt. Both accepted jobs remain visible. The eight rank-to-object links per job are unavailable, and the solver-open totals are null. This demonstrates one ablation query. LAMMPS and the ensemble require separate scientific adapters and qualification. [Ordinary manifest](../../temp/attributed-operations-v1-001/ordinary/manifest.json) · [Ordinary analysis](../../temp/attributed-operations-v1-001/ordinary-analysis/analysis.json)

## Original implementation verification

Before the review, the two original exports agreed byte for byte. Their operations SHA-256 was `0e5cfd00231bf64aae5f76d6b8e3c36c73bc8f775f6f553ead1603ce636c3bf2` and the detached analysis SHA-256 was `3aa700b6c2ed47c40d28731babfef62bccbdb37e962cab30c187957ab585b9ad`. These receipts remain available for comparison. [Original reproduction log](../../temp/attributed-operations-reproduce-001.log) · [Original detached analysis](../../temp/attributed-operations-v1-001/detached-analysis/analysis.json)

An independent pass resolved all 35,498 distinct evidence addresses against their pinned source files and all 195 referenced parent IDs against the operations table. Repeating the reproduction playbook also runs this check. [Address audit](../../temp/attributed-operations-addresses-001.log)

The final full portable run took 442.05 seconds and returned **6,948 passed, 89 skipped and 2 failed**. The two failures also occur in the retained baseline recheck. The socket subtree test expects 12 hooks and finds 14. The repository coherence test requires the literal phrase “complete job graph” in AGENTS.md. Both concern components outside the offline exporter. [Final full suite](../../temp/attributed-operations-full-final.log) · [Earlier baseline recheck](../../temp/hermes-rmcd-adapter-full-recheck.log)

The supported interpreter was Python 3.11.14 with pytest 9.2.0. The initial test-first run failed at the missing command. The final focused suite passed 11 tests. The applicable historical replay suite passed 54. The retained-data regressions skip when the White Lion inputs are absent. [Initial test](../../temp/attributed-operations-red.log) · [Focused tests](../../temp/attributed-operations-focused-final.log) · [Replay tests](../../temp/attributed-operations-replay-final.log)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/attributed_operations_tests.yml -i 'localhost,' -e test_scope=focused
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/attributed_operations_tests.yml -i 'localhost,' -e test_scope=replay
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/attributed_operations_tests.yml -i 'localhost,' -e test_scope=full
```
## Shared-input ensemble exercise — 2026-11-23

E004 exported accepted jobs, numeric Slurm steps, labelled member attempts, successful worker forcing opens and explicitly copied logical bytes. One process can run several members and generates one observed forcing-open row. An independent recount reproduced the groupings and native record addresses from the sealed archives. [Ensemble decisions and replay](87_shared_input_ensemble_qualification.md)
