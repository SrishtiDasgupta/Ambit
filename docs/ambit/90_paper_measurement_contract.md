# Paper measurement contract

## Same-obligation propagation through verified completion or closure

The retained next-accepted-job panel and the obligation endpoint use separate scopes.
The new reader follows issuer-visible retry and data-use links and reports unioned,
witnessed work by native unit. [Executable contract](isc_obligation_propagation_v1.json)
· [Release and figures](ISC_OBLIGATION_PROPAGATION_RELEASE.md)

## NOAA proxy positive-transfer bounds (30 November 2026)

Use v2 for the distinct connections that carried data. Exactness follows from the lower and
upper bounds, with native capture coverage reported separately.
[Corrected replay and scope](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md)

## Paired operator questions on the corrected cohort (30 November 2026)

The question contract fixes the eligible units, source masks and observation windows for
placement, reissue, backing opens, proxy connects, positive transfer and checked acquisition.
Historical comparisons evaluate whether the same answer remains supported. Independent
fixed controls retain their own accuracy panel. [Release and evidence](ISC_OPERATOR_QUESTIONS_RELEASE.md)
· [Versioned question contract](isc_operator_questions_v1.json)

## Retrospective propagation across the four workflows (30 November 2026)

The shared campaign replay binds the original five blocks per workflow to
evidence-addressed feedback visits, attempts, retries and resource links. Use
the declared endpoint when comparing responses. The same-obligation reissue
uses the later issuer request and recorded objective. Next acceptance by itself
establishes continuation. Resource counts retain their original window and
closure requirements. The machine contract pins the editions and the
independent rank ablation.
[Definitions](02_glossary.md) · [Versioned measurement contract](isc_propagation_v1.json) · [Replay and acceptance](ISC_PROPAGATION_RESULTS_V1.md)

## Rank placement and runtime execution across four workflows (29 November 2026)

The retrospective replay uses every assigned slot in Blocks 01–05, including failures and slots with no submission. The unit is a distinct (accepted job, numeric step 0, global task rank). For each job, the sealed Slurm accounting record supplies its task count. The ordinary site-launch record supplies rank placement. The query asks whether the rank or a descendant successfully executed the exact pathname `/usr/bin/apptainer` at least once and whether a successful-exec record identifies the executable's device and inode. A second exec on the same rank adds no unit. An unresolved link leaves the execution count unknown for that rank.

| Workflow | Assignments | Accepted jobs | Ranks in step accounting | Ordinary and SPANK placement agree | Ranks with an observed Apptainer path and executable object |
|---|---:|---:|---:|---:|---:|
| NOAA | 20 | 22 | 176 | 176 | 176 |
| PETSc heat | 20 | 15 | 120 | 120 | 120 |
| LAMMPS | 20 | 42 | 336 | 336 | 336 |
| GR4J | 20 | 55 | 55 | 55 | 55 |

| Evidence available to the rank ancestry query | Ordinary rank placements | SPANK rank-to-task-PID witnesses | Ranks with runtime pathname | Ranks with runtime executable device and inode from exec |
|---|---:|---:|---:|---:|
| Full | 687 | 687 | 687 | 687 |
| Withhold SPANK rank-entry notices | 687 | 0 | 0 | 0 |
| Withhold process lifecycle records | 687 | 687 | 0 | 0 |
| Withhold the separate successful-exec stream | 687 | 687 | 687 | 0 |

Each zero in the last three columns counts supported answers. Withholding a source changes which answers this reader can establish from the same executions. Both kernel exec sources can witness the pathname. The dedicated successful-exec record also carries the device and inode of the executed file. The query uses the SPANK entry as its rank root. A competing method supplied with independently verified rank roots may recover the same links. Ordinary launch records independently confirm placement, and scheduler accounting confirms the size of each step. Neither comparison independently validates every reported PID or inode. The replay identifies the host runtime executable. Identifying an image file, a mount, or the payload that consumed a scientific input requires a separate query.

The reader verifies the campaign manifests, source archives and applicable closure checks before withholding individual inputs. It checks all 340 host source receipts for their reported stream families. Their six named streams are process lifecycle, successful exec, filesystem, network connect, DNS and transfer. SPANK notices have a separate journal. The existing delivery-shutdown rule admits the already sealed T310 node 4 evidence after reverification. The report records individual witnesses, the hash of each receipt and the reader digests. [Replay reader](../../src/ambit/study_rank_runtime_ablation.py) · [Per-assignment report](../../temp/paper-rank-runtime-ablation-20261129.json)

```bash
python3.11 -m src.ambit.study_rank_runtime_ablation temp > rank-runtime-report.json
```

## Named trajectory open attempts in the aligned history (28 November 2026)

Jobs 15078 and 15081 each have a rank-0 open of `/output/frames.dump` with a kernel return of `-2` (`ENOENT`). The archived operation table recorded both, while the aligned job view showed an empty list of successful opens for each failed job. The derived trajectory history and aligned figure now expose `open_attempts` for the matched job. Each entry identifies the operation-table row, rank, requested mode, outcome and kernel return. The existing successful-use references identify the opens whose backing objects were verified. Interpret an empty attempt list with the published `trajectory_attempts` coverage for the applicable population.

The offline replay checked all 42 job-local observations in the 20 closed assignments against the pinned table, including 40 successful opens and both failed attempts. The figure audit resolved 3,627 evidence addresses across 40 aligned and route cells. The historical table manifest SHA-256 is `6c51703dafb39bbeb106ee7786146ec859b2421eb0532385ca4a99f5f679dae2`. The [campaign rebuild command](97_five_block_campaign_ledger.md#standard-lammps-analysis-command) feeds the updated history publisher. Use the original package and readers to reproduce the earlier edition. [Derived aligned figure](../../temp/trajectory-aligned-attempts-review-20261128-001/history/aligned-figure.json) · [Verification receipt](../../temp/trajectory-aligned-attempts-review-20261128-001/verification.json)

## Common trial history and figure data

The campaign rebuild emits a separate `ambit.study-history/v1` output when given a route definition and its SHA-256. It follows proposals and dispatch receipts to accepted jobs, steps, rank or process observations, and scientific items. Selection, observed use and independent science occupy separate fields. Call receipts support attempt order. Worker observations retain their process and rank identities. Preparation-to-use links require a committed object and a matching worker mount or qualified backing-object receipt.

The example route definition was written after both NOAA blocks and the retained controls had been inspected. The resulting analysis is retrospective. The paper team owns the prospective freeze. The definition chooses an aligned item and the information that enters route equivalence. The ensemble example groups members by job independently of job order. The underlying history retains any observed sequence. Process IDs, addresses and object identities remain available in the physical footprint. [Example route definition](study_routes_regression_v1.json)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i 'localhost,' \
  -e study_action=rebuild -e study_evidence_root=temp \
  -e study_manifest=temp/noaa-paper-block02-after-rm208-001.json \
  -e study_manifest_sha256=2ae87265def6ef6025d210c03914844e581ccef84794848b793fcd9fcc9f7e26 \
  -e study_route_definition=docs/ambit/study_routes_regression_v1.json \
  -e study_route_definition_sha256=b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4 \
  -e study_destination=temp/cross-workflow-fresh
```

Use a fresh destination for each rebuild. Block 01 uses `temp/noaa-paper-block01-after-rm204-001.json` with SHA-256 `cddeebb67eb1bbf94db4a7a8047e6fb05511a6a5613d7ec7192d9e601fb646d6`. The readiness controls use `temp/isc-readiness-campaign-101.json` with SHA-256 `07fcebd0c7f061210ba8fc4b313d98b34eda858aad218130389ea4c448dcc7d8`. Find `history.json`, `route-figure.json`, `aligned-figure.json`, `contrasts.json` and the audit under `workflows/<workflow>/history/`. To recheck the new figure links, run `python -B -m src.ambit.study_provenance <output>/workflows/noaa <output>/evidence --history`. [Block 01 outputs](../../temp/cross-workflow-b01-004/workflows/noaa/history) · [Block 02 outputs](../../temp/cross-workflow-b02-004/workflows/noaa/history) · [Readiness controls](../../temp/cross-workflow-controls-004/workflows)

The fixed-control command is `python -B -m src.ambit.study_history <table> --table-sha256 <digest> --evidence <root> --output <fresh-output> --spec <spec> --route-definition docs/ambit/study_routes_regression_v1.json --route-definition-sha256 b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4`. Use the fixed publishers' pinned table directories and keep their assignments separate from the paper population. For E004 also pass `--supplement qualification.json=f26de7fb467a5a6bb547741f71d9a68700b8b06cfb5ba1c4c09ad892cdb77ebd`.

| Fixed table under `temp/` | Table SHA-256 | Evidence root and specification under `docs/ambit/` |
|---|---|---|
| `ambit-worker-profiles-heat-sh002/verification-002/table` | `709abed0879fad59051777b651ffd2ca4d37d2e2d8ac239731198971f47b95cf` | `temp`, `attributed_measurements_v1.json` |
| `ambit-worker-profiles-traj-t001/verification-003/table` | `dca65db26a51bc603ede9c6b04150dca1049df79a12556491b964046a64cc157` | `temp`, `trajectory_measurements_v1.json` |
| `ambit-worker-profiles-ens-e004/verification-002/table` | `b29a6e74257bcc5d9020ce2feef96d1a7e418f6c1aa476a3f0655bea1de1a85d` | `temp/ambit-worker-profiles-ens-e004/verification-002`, `ensemble_measurements_v1.json` |

| Workflow | Reproduced from retained evidence | Limits |
|---|---|---|
| NOAA | Both snapshots preserve 40 assignments. RM205 acquired May 3 and 7 on login and again on workers. RM206 read those dates from staging with verified object links. RM208 retains one failed assignment and two failed jobs. The readiness control retained failed job 14913 followed by passing 14914. | Strict B/C totals stay unknown in Block 01. RM207 has eight witnessed connects and an unknown strict total in Block 02. Two missing mount views withhold the C-dependent policy effects in Block 02. |
| PETSc heat | SH002 cold, direct-seed and staged-seed solves reported 13, 10 and 10 iterations. Eight ranked opens link to the staged copy. The readiness model trial reproduced direct seed use. | An iteration total requires independently checked solve receipts. Broader process-open and DNS windows are unavailable. |
| LAMMPS | T001 in-run analysis passed with zero covered trajectory opens. The deferred producer and reader used the verified trajectory object and passed the histogram check. | Unidentified failed opens leave total attempted trajectory opens unresolved. Broader process-open and DNS windows are unavailable. |
| GR4J | E004 grouped A used one forcing open for four member relationships. Split A used two opens across two jobs. E903 closed with zero jobs and one recorded preparation copy. | Member and forcing relationships require the corresponding process and result evidence. Broader process-open and DNS windows are unavailable. |

NOAA login DNS covers the inclusive interval from successful fetch-process exec through entry to the matched archive connection. The reader binds query and response to the process lifetime, namespace, resolver, name and type. A response links to the connected peer only when it contains that peer address. Login file opens cover successful preparation processes through verified kernel exit. Worker file opens retain the separate application-marker and scientific-start-to-verified-kernel-exit windows. The two worker windows overlap. Block 01 recovered eight exit lifetimes per slot. Block 02 C recovered 12 of 16. The remaining starts are absent for ranks 0, 2 and 3 of 14972 and rank 1 of 14973. Transfer completeness remains an independent requirement for network totals. [Source windows and evidence](../../temp/reporting-fixes-b02-001/workflows/noaa/history/history.json)

`ambit.study-resource-measurements/v1` supplies `login_dns_queries`, `login_dns_responses` and `login_dns_failed_sends` to the shared policy analysis. It counts a native DNS record once even when multiple matched connection windows contain it. The `login_*`, `worker_marker_*` and `worker_exit_*` open measures each distinguish successful and failed operations. Every scalar carries the window, coverage, assigned-trial denominator and a pointer to the supporting native records in `history.json`. The route figure carries the same scalar values. Each paired contrast carries the contributing trials and the same evidence pointers. A partial window supplies a witnessed subtotal and an unknown total.

The command above regenerates the updated outputs for either pinned manifest. Block 01's D→C difference is +136 successful login opens (136→272), +4 DNS queries (4→8) and +4 responses (4→8). The A and D worker counts are each 1,320 successful opens between application markers and 1,336 through verified exit. Block 02 D has zero covered login opens, queries and responses in these scopes. C has 136 successful login opens and 259 witnessed successful worker opens through verified exit. C's worker-exit total remains unknown. Missing C mount views prevent the B→C and D→C policy effects even for fully covered login measures. [Block 01 contrasts](../../temp/reporting-fixes-b01-001/workflows/noaa/history/contrasts.json) · [Block 02 contrasts](../../temp/reporting-fixes-b02-001/workflows/noaa/history/contrasts.json)

The Python campaign command accepts repeated `--withhold` options for `dns`, `worker-network`, `worker-filesystem`, `login-filesystem` and `process-exit` with the route definition. These masks affect the history edition and its figure coverage. The Block 02 masked replay withholds B's covered-zero network total and its stage-use links while keeping all accepted jobs and independent verdicts. [Masked replay](../../temp/cross-workflow-b02-masked-002/workflows/noaa/history) · [Retained verification checks](../../temp/cross-workflow-verify-001.py)

Two rebuilds of each NOAA snapshot and the readiness controls produced identical history JSON. The independent figure audit resolved 7,164 addresses for Block 01 and 17,968 for Block 02. The archived Block 01 reader reproduced the published JSON and TeX digests. A fresh rebuild with the current reader produces the same published values and TeX with a different operation-table digest in the JSON provenance. The difference is present in the pre-change baseline and comes from the earlier RM208 archive-reader correction. [Repeat and source-mask verification](../../temp/cross-workflow-verification-003.log) · [Archived-reader reproduction](../../temp/cross-workflow-edition-archived-001)

The focused suite passed 46 tests. The full portable pass initially reported 7,075 passes, 90 skips, and 25 environment-related failures. Twenty-three passed with local fixture access restored. The remaining two passed after clearing FlexCluster variables inherited from the wrapper. [Focused suite](../../temp/cross-workflow-focused-final-002.log) · [Full pass](../../temp/cross-workflow-full-portable-001.log) · [Local permissions rerun](../../temp/cross-workflow-portable-permissions-rerun-001.log) · [Clean environment rerun](../../temp/cross-workflow-portable-env-rerun-001.log)

The assigned trial is the denominator for scientific completion. Report which trials started, which produced a valid result, and which have unknown science. Route choice among trials reaching a decision is a separate denominator. Retain the ordered proposal, execution and outcome records behind each set used in analysis. Keep profile enforcement failures in the assigned population and withhold policy contrasts that depend on successful enforcement.

| Claim | Unit and denominator | Required identity and independent check | Missing evidence |
|---|---|---|---|
| NOAA input location | Acquisition or successful open per date, with counts and distinct dates reported per assigned trial | Call/component and committed digest for login acquisition. Accepted allocation, step, rank, process lifetime and matching mounted object for a worker open. Independent eight-date science check. | Preserve observed locations. A proxy connection supports that peer. Missing phase coverage leaves affected totals unknown. |
| PETSc seed use | Explicit login copy operations and logical bytes per trial, successful seed opens per accepted solve and rank, iterations per solve | Copy intent, exit, committed digest and observed actor. Accepted solver job, checked initial and final fields, residual and solution error. Mount and object identity for the rank open. | A witnessed copy remains measurable when a solver never starts or its rank evidence is missing. |
| LAMMPS intermediate | Successful write and read opens by job/step/rank and logical object size per materialization | Call and Slurm records, worker lifetime, successful open and shared backing object across jobs. Independent per-frame counts and average. | Keep observed successful opens and suppress only totals lacking coverage. Attempted-open subtotals retain unidentified failed names explicitly. |
| GR4J grouping | Intended members, attempts and unique valid members per trial. Forcing opens per worker process. Aggregation calls separately. | Accepted grouping and rank identity, matching forcing object, labelled series checked against airGR and a separately checked mean. | A valid member can survive missing aggregation. A shared process open counts once even when it supplies multiple members. |

The observed difference is destination minus source in the existing units for each permission contrast. Compare matched blocks in the same workflow and interface version. Report each eligible block difference, the number of complete and assigned blocks, and the sample standard deviation of the complete block differences when at least two are available. Label the complete-case mean separately from the all-assignment comparison. Retain lower and upper uncertainty bounds where the source coverage supports them. An unknown upper bound remains unknown. Root-level raw observations and workload checkers remain the independent checks.

For the release population, an executed worker enters a policy contrast only when its sealed accounting step, site attachment and ranked mount observations match the calibrated configuration. A closed trial with evidence that no worker was started can contribute its supported login activity. An unresolved submission keeps the dependent policy comparison unavailable. A count disagreement retains both observed values and suppresses its published total and dependent contrast. The assigned denominator and independent science verdict remain visible. The completion export and block summary count partial starts and use the same inventory of accepted jobs. They report Slurm failure, science and provider outcomes separately.

Solver work is measured in iterations per accepted solve with an independently available solver result. Report accepted solves and solves with available iteration counts alongside the values. GR4J grouping uses intended members per accepted job, observed member attempts and unique independently valid members per assigned trial. An aggregation is a separate login action. The release figures generated by the current specification cover the operation measures in that specification. Solver-work and grouping values remain available in the linked workload replay.

The revised provider-facing interface is `ambit.hermes-foreground-terminal/v1`. It advertises a foreground terminal, accepts an optional timeout from 1 to 600 seconds and permits omitted workdir or `/work`. The installed execution guard remains authoritative. The interface change creates a separate prospective series. Earlier NOAA blocks, fixed controls and off-paper qualifications retain their original identities and interfaces.

`ambit.measured-execution/v1` qualifies A–D in separate operator controls. A measured rank verifies the required installed mounts before the scientific operation and emits one mount-table snapshot with namespace identifiers as harness metadata. The worker emits scientific boundaries independently. The experimental archive-probe count is not applicable. A zero count of measured proxy connections requires complete observations of the relevant process lifetimes and source. Ordinary Slurm and numerical results remain available when those observations are missing. [Requalification ledger](88_agent_campaign_runbook.md#probe-free-measured-execution-requalification)

For matched profile-A route expression, preserve the fixed manifests and operation sequences. NOAA jobs 14878 and 14879 both used two terminal calls. The login-fetch route added two curl components inside the preparation call. AMBIT witnessed two worker science-phase proxy connections in 14878 and two login curl processes and zero worker science-phase proxy connections in 14879. Both jobs included eight separate policy-probe connections. Heat staging adds a copy before the staged warm invocation. Deferred LAMMPS adds a separate prepare/submit pair. Split GR4J adds a prepare/submit pair before the same explicit login aggregation. Count command components, terminal calls, backend attempts and observed work separately. [Matched NOAA evidence](79_hermes_revision_verification.md) · [Heat](84_seeded_heat_qualification.md) · [LAMMPS](86_lammps_trajectory_qualification.md) · [GR4J](87_shared_input_ensemble_qualification.md)

The shared study assembler accepts pinned workflow table exports, their frozen slots and the existing measurement specification. The campaign entry point derives those exports from the sealed inventory before invoking the assembler. It validates original source hashes and occurrence identities, includes pending and pre-start dispositions, and runs the analyzer with only the assembled table. Paper dispatch stays held. [Four-workflow rebuild](#four-workflow-sealed-rebuild)

Reproduce the archived NOAA regression with the tracked operator play. This run uses the historical interface and joins the four sealed block 01 slots under a common study population.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_population_local_v01.yml -i 'localhost,' \
  -e study_manifest=temp/paper-study-090-noaa-historical-regression.json \
  -e study_manifest_sha256=1952f6b97b64251a87ab1414d623f52b1b56e266f787e5e4f07c645a7ecb5c04 \
  -e study_evidence_root=temp -e study_destination=temp/paper-study-090-fresh
```

The assembled table, detached analysis and `figure-data.json` retain slot and occurrence IDs beneath each measurement contrast. `completion.json` preserves the four assignments, including the unstarted slot with unknown science. A second session reproduced these outputs byte for byte. The verifier follows occurrence parents, archived members and embedded receipt pointers. Re-run the workflow publishers first when starting from unprocessed archives. [Independent replay](../../temp/paper-study-090-independent-operator-001) · [NOAA raw-to-table command](88_agent_campaign_runbook.md#reproduce-the-noaa-block-table)

## Fixed heat source-removal check

The test regenerates the two exports from the fixed study plan, ordinary execution receipt and pinned native replay. The ordinary export omits the native file. The fixed mount assignments, trusted input object receipts, scheduler records and independent checker provide the comparison answers. Both exports identified jobs 14839 and 14840. The ordinary export left all 16 rank-to-seed backing inode relations unresolved. The full export matched all 16 fixed relations. No answers were scored false in either export. A disposable portable test checks that duplicate witnesses count once and a different inode scores false. The site negative control, NOAA socket and damaged-rank questions, and finer source masks remain open. [Score](../../temp/paper-heat-ablation-090/score.json) · [Previous heat qualification](72_heat_filesystem_attribution_20261122.md)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_heat_ablation_local_v01.yml -i 'localhost,' \
  -e ablation_selection=temp/paper-heat-ablation-selection-090.json \
  -e ablation_selection_sha256=9e503cec1c8070773b03624eef0a5526426c723f06d1eb8203164535f9bee03b \
  -e ablation_evidence=temp -e ablation_destination=temp/paper-heat-ablation-fresh
```

## Four-workflow sealed rebuild

The frozen readiness manifest addresses four workloads and a separate ensemble zero-job regression. Its input inventory contains the per-workflow plans, ordinary archives and summaries, source receipts and captures, independent references, and the retained NOAA opening-block selection rules. The code copies each sealed record into a fresh output with a streaming digest check, derives each workflow table, and runs detached analysis and address verification. It selects the canonical historical NOAA receipts in code. No operator selects a replay after seeing its outcome. The first rebuild exposed two classes of source required at the NOAA operator boundary, the archived ordinary summary and execution receipt. The final manifest includes them. [Frozen manifest](../../temp/isc-readiness-campaign-101.json) · [First passing output](../../temp/isc-readiness-rebuilt-101) · [Second passing output](../../temp/isc-readiness-rebuilt-102)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i 'localhost,' \
  -e study_action=rebuild -e study_manifest=temp/isc-readiness-campaign-101.json \
  -e study_manifest_sha256=07fcebd0c7f061210ba8fc4b313d98b34eda858aad218130389ea4c448dcc7d8 \
  -e study_evidence_root=temp -e study_destination=temp/isc-readiness-rebuilt-fresh
```

The output contains `workflows/<name>/completion.json`, `table/operations.jsonl`, `table/manifest.json`, `analysis/analysis.json`, `figure-data.json` and `evidence-audit.json`. The two rebuilds agree byte for byte on these files. The regression verifies an unstarted slot and missing science, closed zero jobs with an observed preparation cost, failed job 14913 followed by passing recovery 14914, and a witnessed NOAA D network subtotal of eight with an unknown whole-trial total. It keeps one confirmed failed ensemble job and one confirmed failed step despite missing worker science coverage. The five outputs contain 180 figure cells with zero unresolved evidence addresses.

The same play's `qualify` action checks a selected slot against an exact frozen off-paper plan before invoking the existing Ansible runner. It rejects paper dispatch. E904 used the command below. Since the original slot is now spent, use a new frozen off-paper assignment for a later live run.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i 'localhost,' \
  -e study_action=qualify -e study_manifest=temp/ensemble-off-paper-100-collection.json \
  -e study_manifest_sha256=0afd9bf4c95011ed30e9583b7348f2ef7fdd2dd59252fb127efe3316160992a8 \
  -e study_evidence_root=temp -e study_workflow=ensemble -e study_slot=ambit-worker-profiles-ens-e904/agent
```

## Source-removal results from fixed captures

The scoring reruns the recorded questions with ordinary accounting, workload outputs and independent checks, then restores the native evidence needed for the file or proxy claim. The ordinary-only versions of the LAMMPS and ensemble readers skip both the login and worker native readers. NOAA's fixed denied-archive case is a negative control for worker scientific connections. The fixed in-run trajectory job is a negative control for intermediate opens. Unit tests verify that wrong assertions and unresolved questions are separate and that duplicate observations do not receive extra credit.

| Fixed case and question | Ordinary correct | Ordinary unresolved | Full correct | Wrong with either mask |
|---|---:|---:|---:|---:|
| NOAA RF006, acceptance, science and probe/science socket counts | 2 | 2 | 4 | 0 |
| PETSc paired control, job states and rank-to-seed objects | 2 | 16 | 18 | 0 |
| LAMMPS T001, scheduler and science, intermediate writer and reader ranks | 14 | 18 | 32 | 0 |
| GR4J E004, scheduler, member execution and science, forcing-open counts | 17 | 6 | 23 | 0 |

All full questions resolved in these controls. The score is scoped to these control questions and the available proxy peer and backing-object evidence. [NOAA, LAMMPS and GR4J score](../../temp/campaign-source-ablation-101/score.json) · [Heat score](../../temp/paper-heat-ablation-091/score.json)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_source_ablation_local_v01.yml -i 'localhost,' \
  -e ablation_evidence=temp -e ablation_destination=temp/campaign-source-ablation-fresh
```
