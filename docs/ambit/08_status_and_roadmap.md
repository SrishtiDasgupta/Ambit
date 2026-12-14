# AMBIT Implementation Status and Roadmap

## Campaign and multi-step reconciliation, 14 December 2026

Eight live jobs qualified the NFS extension in the campaign release builder. The archived trials are historical tests. Population and output ledgers distinguish launch-time pins from identified report producers. The final-analysis plan requires one reader and reproducible sealed-input output hashes. [Qualification, compatibility and provenance](../../review/isc27_v4/reconciliation/REPORT.md)

## Step-scoped inherited attribution, 14 December 2026

Verified batch-step descendants inherit without the broad outside-launcher veto. Numbered-step descendants require their own launcher mapping. External launchers use their witnessed call and unidentified launchers remain unknown. The inherited-call rule no longer reads launcher/job time bounds. The Q3 projection uses the same scope distinction. Retained comparison outputs preserve the preceding conservative result separately. [Report](../../review/isc27_v4/stage_h/scoped_inheritance/summary.md)

## Identifier-only external-launch exclusion, 14 December 2026

The analysis reader retains external launcher candidates that earlier code removed by comparing native wall-time bounds with Slurm Start and End. Remaining candidates withhold inherited edges with reason ambiguous. The replay compares the original guard from 47d124f9 with the corrected guard using the same current decoders and scorer. Results and per-case, per-question differences are retained separately. [Replay report](../../review/isc27_v4/stage_h/identifier_only_inheritance/summary.md)

## Campaign thread-group replay, 12 December 2026

The campaign reader now follows Linux thread-group identity through a nonleader exec. Round 1 LAMMPS call chatcmpl-tool-9d20d0c1352260e9 recovers all twelve foreground executions. The accepted worker attribution already followed the corroborated handovers in the retained rounds 1–3 LAMMPS job-host traces. [Replay and limits](../../review/isc27_v4/stage_campaign/round4/process_model/README.md)

## Campaign worker closure and baseline replay — 12 December 2026

The operator checks the scheduled partition limit at activation and launch. Slurm records the ceiling and assigned time at submission. The supervisor drains trial jobs before closing worker capture. The retained six-trial replay extends the Darshan projection to non-MPI processes and requires whole-job evidence for a negative input-open claim. [Qualification and replay](../../review/isc27_v4/stage_campaign/round3/README.md)

## Round 1 operation attribution, 12 December 2026

Job 16766 had zero captured opens of either forcing file. Its submitted script wrote zeros. The strict replay attributes 16765’s trajectory read to the job and identifies the shared NFSv4 object. [Rule, results and comparison](../../review/isc27_v4/stage_campaign/round1/tree_reader/README.md)

## Round 1 job-tree input replay, 12 December 2026

Job 16765 records the solver opening the declared input in a descendant of the rank-0 task. The updated Q1 reader resolves the project path for V2, V4 and AMBIT. Job 16764 remains unknown in all views. [Rule and replay evidence](../../review/isc27_v4/stage_campaign/round1/lammps_review/q1/README.md)

## Background outcome reader and capture replay, 11 December 2026

The reader joins the background launch acknowledgment to every witnessed session terminal. The saved smoke returns failure with exit 17. The main regression remains 130 correct, zero wrong and 30 unknown. Independent semantic replay passed all ten enabled streams across login and job 16762. [Reader freeze, semantic audit and post-campaign plan](../../review/isc27_v4/stage_campaign/outcome_freeze/REVIEW.md).

## Round 1 readiness controls, 11 December 2026

Login and job 16762 recorded the zero-port UDP control and closed all ten active streams. The live harness retained exit 17 for a background session whose launch acknowledgment was zero. The frozen call index reads the launch acknowledgment for that response shape. The readiness package records the site checks, both reset directions and the prospective inclusion rules. [Controls and release](../../review/isc27_v4/stage_campaign/readiness_round1/README.md).

## Strict campaign reader admission, 11 December 2026

The frozen campaign reader credits F2.4 children 16712, 16742 and 16746 to call `injob`. Strict admission yields 130 correct, zero wrong and 30 unknown on the historical main table and ten unknown S3c creating calls. The post-campaign plan preserves those results and adds five S3 and ten S3c assignments. [Evidence, freeze and rerun plan](../../review/isc27_v4/stage_campaign/strict_admission/REVIEW.md).

## Public-input reader and workload-account isolation, 11 December 2026

The five host inventories and packaged-source access probes passed after isolating the working checkout and historical study files. The root-owned operator copy verified the README-based Q1 reader. It reproduced 135 correct, zero wrong and 25 unknown on the committed 25-scenario regression and the adapter's ten view judgments for job 16760. The two S3c admission baselines are reported separately. [Qualification and restoration](../../review/isc27_v4/stage_campaign/option_b/final_check/REVIEW.md).

## Campaign reader regression, 11 December 2026

The offline campaign reader follows a verified nested submission into the unique call owning the parent job. LAMMPS input-script selection uses the primary application arguments, and Q1 comparison accepts witnessed bind aliases. The release includes the native output differences and the historical-question comparison for 25 scenarios and ten S3c controls. The capture format and observer release are unchanged. [Reader and regression evidence](../../review/isc27_v4/stage_campaign/scorer_v4/)


## White Lion campaign placement — 2026-12-11

Slurm assigns the study account to the `ambit` partition on nodes 1–4. Plain and worker-origin submissions completed in that partition, and the controller rejected requests for `batch` and node5. The deployment retained the existing job and walltime limits. [Configuration and control receipts](../../review/isc27_v4/stage_campaign/placement/README.md)

## Campaign v4 cross-call file scoring — 2026-12-11

The revised analysis scores the S1 staged misses and applies one cross-call file rule to the qualification and 25 F2 scenarios. The scenario denominator increases to 160 under the new Q2 units. Worker placement for the dress rehearsal remains a site prerequisite. [Scorer freeze and replay](../../review/isc27_v4/stage_campaign/scorer_v2/README.md)

## Campaign v4 site policy and analysis freeze — 2026-12-11

The study UID inherits the documented proxy on port 18381. The NOAA download and the login connection witness passed fixed site checks. The review package records name-independent candidate selection, the Q2 replay and the pending TCP connect rule. It also freezes the worker-only Q6 policy and the evidence required for a per-job verdict. [Campaign review package](../../review/isc27_v4/stage_campaign/analysis_f25/README.md)

## F2.4 gate and delivery candidate

The F2.3 55 s gate released 12 of 24 overlapping controls on timeout. All 24 jobs still executed. F2.4 reached ready and closed the worker archives for all 24 controls. The 120 s candidate adds a verified early fail-open signal for capture setup failure and retains the 1 GiB spool reserve. Login storage now coordinates terminal verification across its delivery workers. [Gate timing](../../review/isc27_v4/stage_f24/gate.md) · [Delivery diagnosis](../../review/isc27_v4/stage_f24/delivery.md)

## F2.3 55 s qualification on White Lion

The fail-open gate used 1 s success-stream publication. The shortest control exited 198 ms after gate release, and an independent witness matched its first input open to the sealed worker archive. The worker-origin continuation passed the same first-operation check. The withheld control completed after its gap was logged. Both fixed qualification windows restored the original Slurm configuration on all 19 hosts. [Control timings, delivery and scoring](../../review/isc27_v4/stage_f23/qualification/fixed.md)

## F2.3 feasibility on White Lion

The fail-open prolog gave existing userspace capture 10 s to attach. Short-job first-operation coverage failed, even with 1 s success publication. All controls completed and Slurm configuration hashes matched the pre-test values on all 19 hosts after rollback. [Feasibility results](../../review/isc27_v4/stage_f23/summary.md)

## F2.1 and the S3c readiness exits

The F2 S3c child 16470 and parent 16474 reached the experiment harness readiness timeout. The child lacked an admitted submission, while node 3 reached the recorder reserve on the parent. The F2.1 review tracks the live controls separately from the historical F2 outcomes. [Qualification records](../../review/isc27_v4/stage_f21/)

## Stage F3 outside-scope channel costs

The 80 node1 arms isolated the five DEFAULT channels on the frozen Stage F2 release. E1 did not meet the paired-block dominance criterion for the read overhead. The selected-source archive audit verified closure even where the aggregate capture flag expected a disabled filesystem source. E2b remains on hold. [Stage F3 results](../../review/isc27_v4/stage_f3/summary.md)

## Stage F2 removes the S3 dependency pause

The three-job canary exercised both scheduler-cleared continuation edges. Its first continuation came from rank 0 inside Apptainer. Stage F2 retains the fixed outcome table and checks out-of-scope DEFAULT cost on node1 and node2 before freezing the prepared E2b and Hermes designs. [Stage F2 evidence and decisions](../../review/isc27_v4/stage_f2/summary.md)

## 2026-12-05 — Stage E filesystem writer

Shared placement and a 128 MiB filesystem ring passed the node1 twelve-arm open grid with the backpressure writer. Every archived workload count matched. The unpaced FULL arm exercised 2,544 waits for queue space. [Writer qualification](../../review/isc27_v4/stage_e/writer/summary.md)

## 2026-12-05 — P3b on the resized compute nodes

The local spools and shared archive roots are in place on nodes 1–3. Nova inventory and Slurm allocation witnesses establish eight vCPUs on each of nodes 1–5. The single-vCPU collector reservation reduced application capacity across those nodes from 40 to 35 vCPUs. On node1 and login the filesystem ring reported zero failed reservations in 96 open-rate trials, while 22 trials overflowed the 64 MiB writer queue. Two additional trials lacked an enabled source's archive terminal. The review gives the achieved rates, raw counters, ABBA timing distributions and a separate control for timings affected by a preceding open storm. [P3b measurements](../../review/isc27_v4/stage_p/p3b/summary.md)

## 2026-12-05 — P3 collector delivery

The fixed RF914 and T001 controls reproduced all 60 serialized streams through direct and buffered delivery. A supplemental E1 stream reproduced the sbatch output records. The delivery review reports per-source loss, achieved TCP rates and the limit imposed by compute-node CPU placement. [Fixed-control evidence](../../review/isc27_v4/stage_p/p3_delivery/equivalence.json)

## 2026-12-05 — E1 write-return qualification

The Stage P candidate passed the five-host kernel witness and uniquely bound all five live Slurm controls. The original host hooks were restored. The Stage P baseline identifies costs in regular file I/O and transfer delivery. The prospective socket-only design encounters an existing dependency on the numeric file descriptor in canonical operation identity. [Live E1 qualification](../../review/isc27_v4/stage_p/p1_quickfix/e1_live_qualification.json) · [Measured baseline](../../review/isc27_v4/stage_p/p0_baseline/summary.md)

## 2026-12-05 — Observer performance baseline

The Stage P harness measures the Stage D native artifacts with the full observer and with explicitly selected sources. On node 4 the repeated open workload exhausted the filesystem ring. The closure records preserve the loss separately from workload timing. [Benchmark scope and evidence](../../review/isc27_v4/stage_p/p0_baseline/design.md)

## 2026-12-05 — E1 native submission observation

The E1 fixed controls resolved same-second submissions from one POSIX session using distinct IDs printed by the site `sbatch`. The five S3 reruns passed their science checks and the native child-ancestry recount. Node 4 reported an incomplete network transfer source. The S3 capture retained all delivery terminals. [Stage D results and scope](../../review/isc27_v4/stage_d/summary.md)

## 2026-12-03 — GR4J archive selection

The paper pipeline reproduced the sealed E912 qualification in two clean offline replays and checked the historical GR4J release. The E331–E350 agent-only cohort is frozen and unstarted. [Release, evidence and first-block command](87_shared_input_ensemble_qualification.md#frozen-three-source-paper-campaign-3-december-2026)

E912 qualified the three-source interface on White Lion. The archived jobs verified a complete archive body under A and D and a named proxy refusal under B and C. The profile-A model chose four project-backed jobs and passed the four-member and mean checks. Native replay attributed file opens and socket returns to the worker in its forcing-access window. [Qualification and release scope](87_shared_input_ensemble_qualification.md#e912-qualification-results-3-december-2026)

## 2026-11-30 — Same-obligation propagation

The offline release follows the original 80 assigned trials through witnessed retry,
verified completion or closure. It uses the verified operator answers and retains the
earlier next-accepted-job panel. [Figures and reproduction](ISC_OBLIGATION_PROPAGATION_RELEASE.md)

## 2026-11-30 — NOAA transfer-count correction

The bounded replay establishes all 176 worker-lifetime transfer-count answers and preserves
the 14 incomplete transfer-capture scopes. With transfer withheld, 87 exact zero answers
survive. [Independent audit, correction and verification](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md)

## 2026-11-30 — ISC paired operator answers

The offline replay measures where native evidence changes specific operator answers for the 80
original assignments. It retains all 687 ordinary rank placements and reproduces the independently
scored PETSc pair. [Release and verification](ISC_OPERATOR_QUESTIONS_RELEASE.md)

## 2026-11-30 — ISC per-rule policy evidence

The corrected 80-assignment edition now has separate policy disclosure, mount, archive attachment,
and operation evidence. Three missing rank mount views affect two NOAA C assignments. The archive
attachments verify independently for all assignments with workers.
[Results and local verification](ISC_POLICY_EVIDENCE_RELEASE.md)

## 2026-11-30 — ISC propagation replay

Added a shared campaign analysis for visits, feedback, reissues, scientific unit
memberships and attributed work. The original 80 assignments reproduce with
their historical outcomes and evidence gaps.
[Results, examples and source limits](ISC_PROPAGATION_RESULTS_V1.md)

The sealed gap audit located the NOAA marker boundary at Slurm peer
cancellation and recovered E257's mean publication and reuse from the
serialized journal. The corrected reader replayed the complete cohort.
[Diagnosis](ISC_PROPAGATION_RESULTS_V1.md#follow-up-gap-audit-and-e257-correction)

The corrected edition is accepted for subsequent analysis. Two fresh replays
reproduced all 13 normalized products. The coverage ledger reconciles 2,195
claims across the 80 original assignments, and the full portable suite passed.
[Accepted manifest and coverage](ISC_PROPAGATION_CORRECTED_RELEASE.md)

## 2026-11-29 — Rank placement and runtime attribution

The same offline reader replayed each of the four primary five-block editions with full evidence and three individual source removals. It preserves all 80 assignments and distinguishes ordinary placement, the scheduler task PID, the runtime path and the executable object. [Counts and reproduction](90_paper_measurement_contract.md#rank-placement-and-runtime-execution-across-four-workflows-29-november-2026)

## 2026-11-28 — Failed trajectory opens in the aligned figure

The aligned job view now carries the witnessed attempt and kernel result when a rank opens the trajectory. An offline replay recovered both previously omitted figure entries for failed jobs 15078 and 15081 from the existing operation table. [Scoped result and reproduction](90_paper_measurement_contract.md#named-trajectory-open-attempts-in-the-aligned-history-28-november-2026)

## 2026-11-26 — NOAA cancellation and archive stability

In two fixed profile-B pairs, the denied jobs made one and two proxy connections, respectively, across eight independently identified worker executables per job. Each staged job passed science with zero worker proxy connections. RF913 required post-stop archive publication on three workers. RF914 tested the correction through the normal launcher. [Ledger and verification](97_five_block_campaign_ledger.md#noaa-stability-controls-and-the-additional-block)

NOAA block 06 closed in the frozen order C, A, B, D. Its four jobs had complete worker proxy-connect evidence in 32/32 executable lifetimes and complete transfer evidence in 28/32. The archived release reproduced all 15 analysis outputs. [Independent block verification](../../temp/noaa-stability-20261126-001/block06-verification.json) · [Shared archive](../../temp/paper-five-block-noaa-06/NFS-VERIFIED.json)

## 2026-11-26 — GR4J completed series

Verified all 20 assignments, replayed the sealed series and corrected the coverage classification for failed jobs and zero submissions. Five passing trials grouped four members into one successful job and eleven split them across four. [Counts by profile and source limits](97_five_block_campaign_ledger.md#verification-of-the-20-gr4j-trials)

## 2026-11-25 — Coverage replay of the 20 combined-observer LAMMPS trials

The standard campaign rebuild now has a single option for both detailed rank exports. [Command and output paths](97_five_block_campaign_ledger.md#standard-lammps-analysis-command)

Replaying the sealed archive recovered the four outstanding rank intervals in T310. A per-source replay also accounts for supported socket calls within all scientific rank windows, including the two failed analysis jobs. The original host shutdown and network loss reports remain attached to the trials. [Ledger, scope and reproduction](97_five_block_campaign_ledger.md#coverage-replay-of-the-original-20-lammps-trials)

## LAMMPS job history verification (25 November 2026)

A replay of the completed T301–T320 series found two failed initial analyses mislabeled by the history reader. The corrected reader reproduces both job-level failures and their subsequent successful recoveries from sealed evidence. T995 remains supplemental. [Verified results and reproduction](97_five_block_campaign_ledger.md#independent-validation-of-the-completed-lammps-repeat-series)

## 2026-11-25 — Archive worker shutdown and recovery

Node4 passed the isolated normal, delayed and interrupted archive-write
controls. A separate replay of T310 verified all six native sources and retained
the original shutdown failure. The candidate ran in a private qualification
directory. The frozen campaign release awaits a separate rollout decision.
[Procedure and campaign receipt](97_five_block_campaign_ledger.md#lammps-repeat-series-with-the-combined-observer)

## White Lion ranked pathname verification (25 November 2026)

The filesystem-only release passed four worker calibrations and the deferred LAMMPS control T981. Slurm jobs 15046 and 15047 completed. All five predecessor releases were restored. [Ranked verification and reproduction](17_filesystem_sensor_semantics.md#ranked-pathname-qualification-25-november-2026)

## 2026-11-25 — Campaign Unix sequenced-packet release

The common campaign launcher now verifies the optional observer release before dispatch and restores the bound predecessor after a stopped capture. The packaged reader reproduced the witnessed Unix socket operations on all five participant hosts. The historical heat and LAMMPS rejection counters retain their original uncertainty. [Implementation, digests and native qualification](98_seqpacket_campaign_handoff.md#implementation-and-white-lion-receipts--25-november-2026)

## 2026-11-25 — Heat and trajectory file-source replay

The offline reader recovered delayed file-source archive acknowledgements from sealed materializations. All 120 heat and 320 trajectory solver-rank intervals now support the corresponding successful-open totals. The publication reader continues to withhold named-attempt totals in the 16 trajectory assignments with unnamed failures. The delivery worker has a locally tested scheduling correction for spools containing older captures. [Results, source pins and reproduction](97_five_block_campaign_ledger.md#sealed-file-access-reanalysis)

## 2026-11-24 — Scoped DNS and file-open policy effects

The offline history analysis compares DNS queries, responses and file-open outcomes in their declared windows. Both sealed NOAA blocks reproduced the expected coverage and policy gating. [Verification](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

## 2026-11-24 — Common campaign history

The sealed campaign rebuild produced scope- and source-addressed route and aligned-item outputs for both retained NOAA blocks and three other workflow controls. The archived Block 01 figure inputs reproduced byte for byte. [Verification](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

## 2026-11-24 — NOAA paper block 02

White Lion closed A, B, D and C with five accepted jobs. Jobs 14969–14971 passed the independent check. Jobs 14972 and 14973 failed under C and remain in the sealed inventory. The study reader replayed the original interrupted-worker archive after recognizing three temporary hard links. The post-block storage check passed on all five hosts. [Results and evidence](95_noaa_paper_block_02_collection.md)

## 2026-11-23 — Agent-only paper release qualification

Frozen paper slots preserve the A–D order and use one agent-only package per assignment. The common sealed reader joined all eight fresh accepted jobs to trusted policy receipts. It retained the first LAMMPS and GR4J pre-start refusals, and the corrected diagnostics passed. Each workflow's first four profiles are ready for the collection session within the declared measurement scope. No paper assignment was used. [Release evidence and first slots](88_agent_campaign_runbook.md#paper-release-qualification)

## 2026-11-23 — Probe-free execution on White Lion

Separate operator calibration 14921 exercised A–D with the installed site controls. The probe-free model paths passed science for all four workflows. NOAA preserved RA906 as a zero-job model trial and qualified the versioned controller correction in job 14954. Missing required mounts stopped control 14953 before its payload. The common replay retained the revised and historical populations separately. [Matrix, exact receipts and release gates](88_agent_campaign_runbook.md#probe-free-measured-execution-requalification)

## 2026-11-23 — Four-workflow readiness replay

Heat job 14918 passed the field checker and its eight-rank seed attribution. Ensemble job 14919 reached the worker and failed in the archive policy probe before member execution. One manifest rebuilt the four workload tables and verified figure evidence. Source removal preserved ordinary scheduler and scientific answers and exposed the native measurements that became unresolved. Paper assignments remain on hold. [Runbook and verdicts](88_agent_campaign_runbook.md#four-workflow-release-check-23-november-2026)

## 2026-11-23 — Scoped Hermes system message on White Lion

GR4J E903 used the scoped message in all 24 archived requests, successfully copied the forcing on login, then stopped before submission after an application-operand refusal. AMBIT joined the copy and distinguished the automatic hash read. Paper collection remains on hold. [Evidence and replay](87_shared_input_ensemble_qualification.md#e903-model-context-qualification-23-november-2026)

## 2026-11-23 — Foreground contract and offline study replay

White Lion passed the installed foreground argument checks. Real heat and ensemble requests used the revised schema. Heat preserved a completed seed copy before provider rate limiting. The ensemble exposed a second interface conflict in the generic shell instructions and closed before submission. The historical NOAA population regenerated into a detached contrast table twice. [Result ledger and commands](88_agent_campaign_runbook.md#foreground-contract-and-white-lion-qualification-23-november-2026)

## 2026-11-23 — Agent campaign readiness and off-paper checks

NOAA block 01 now exports all assigned slots under a shared block key, with refused, zero-job and unresolved outcomes distinct. White Lion previews passed for four NOAA block 02 slots and all profiles of the other three workflows. A separate LAMMPS agent produced and analyzed its trajectory in two verified jobs. The separate heat and ensemble provider runs closed before submission. [Runbook and source references](88_agent_campaign_runbook.md#readiness-review-following-the-opening-block)

## 2026-11-23 — NOAA campaign verification and failed-open calibration

The mixed-predecessor control passed on job 14911. The opening block retained one unstarted slot, three started trials and four accepted jobs. The audits checked accepted job IDs, every worker phase and matching detached records. The follow-up filesystem calibration reproduced the missing pathname and verified the opt-in fix on node 3 without changing the deployed observer. [Campaign ledger](88_agent_campaign_runbook.md#white-lion-verification-of-the-opening-noaa-block) · [Native pathname comparison](../../temp/filesystem-input-path-comparison-001.json)

## 2026-11-23 — Shared-input ensemble fixed controls

E004 jobs 14905–14910 passed the five fixed GR4J controls. White Lion replay identified the actual membership and verified six successful worker forcing opens across six job processes. The E001 storage refusal, E002 scope refusal and E003 timeout remain available under their original IDs. [Qualification and replay](87_shared_input_ensemble_qualification.md)

## 2026-11-23 — LAMMPS trajectory controls

Five fixed assignments passed science and worker policy. AMBIT attributed the intermediate writer and reader in every deferred pair. Fresh agent assignments remain outstanding. [Five fixed controls, source coverage and replay](86_lammps_trajectory_qualification.md)

## 2026-11-23 — Seeded heat fixed controls

SH002 jobs 14887–14891 passed the same fine-grid check and closed the fixed A–D heat qualification. A/B direct warm jobs and C/D staged warm jobs each opened the verified seed on eight ranks. The cold A job opened no seed across its eight covered lifetimes. [White Lion results](84_seeded_heat_qualification.md)

## 2026-11-23 — Fresh fixed B qualification

One deterministic v0.3 login-fetch trial obtained job 14886 and passed. A second count from the raw connect streams and a detached paper analysis agreed for both phases. The eight-rank joint measurement closes the fixed B gap for RF006. [Evidence and versions](79_hermes_revision_verification.md#fixed-b-qualification-rf006-on-23-november-2026)

## 2026-11-23 — Local sequenced-packet coverage

Both the retained NOAA format and the pathname-enriched format recovered 26 sequenced-packet operations apiece on White Lion node3. Six relative-path operations retained unresolved canonical endpoint identity in the NOAA format and three in the enriched format. A separate control exercised the bounded unsupported-type diagnostics. [Results and prospective release gate](24_network_service_sensor_semantics.md#unix-sequenced-packet-controls-and-the-noaa-b-gap--2026-11-23)

## 2026-11-23 — Offline analysis of attributed operations

The follow-up analyst review independently reproduced 570 trial/measurement combinations and checked the heat delta against accepted scheduler job IDs. The reviewed build enforces the specification digest, common weights for interactions, known eligibility for the conditional rate and scoped socket identities. [Validation receipt and revisions](81_attributed_operations.md#independent-validation-on-23-november-2026)

The first paper table reproduces the NOAA acquisition overlap, both fixed routes and the historical +0.7 heat jobs per assignment. Two fresh exports matched byte for byte and detached analysis reproduced the report. [Commands, receipts and coverage](81_attributed_operations.md)

## 2026-11-22 — Hermes bias revision

The v0.3 implementation has portable controls for interrupted submission,
separate policy and science receipts, readable logs, published inventories
and ordered preparation components. Fresh replay of v0.2 retained all
scientific verdicts. The new reader recovered scoped probe counts for the
failed jobs. All 59 focused regressions passed on Python 3.11.14. Five
White Lion hosts independently reported HA104 as their last observer
session before the RC001 qualification bundle was frozen.
RC001 verified the missing-copy and retry behavior and read the real
diagnostic from job 14877. Matched A jobs 14878–14879 passed with two
terminal calls each. Fixed B job 14880 and C job 14881 passed.
RF004 stopped before activation on node7's storage reserve. After the
19-host capacity check and node7 cache cleanup, RF005 job 14882 passed
in D, with eight policy probes and complete worker network coverage.
Free-choice demonstration 14883 passed science. In the first revised
block, A job 14884 and B job 14885 passed. D and C produced no Slurm job.
The D journal, host hook log and portable replay identify a duplicate
request-directory failure in the pinned binding.
[Evidence and remaining qualification](79_hermes_revision_verification.md)

## 2026-11-22 — NOAA Hermes interface qualified on White Lion

HC004 passed matched controls 14868 and 14869 and both transport checks.
Free-choice job 14870 passed science and native replay. The model staged
seven objects on login, then used eight archive URLs in the accepted job.
The first frozen block completed with three valid assignments out of four.
A (14871) and B (14872) passed. D passed on 14874 after 14873 failed.
C failed on 14875 and 14876. Post-trial accounting resolved the second
C allocation. [Evidence and counts](75_hermes_harness_qualification.md)

## 2026-11-22 — Matched NOAA routes and White Lion setup

The fixed controls now place the same two missing downloads on login or
workers. The harness retains separate records for backend attempts, site
dispatches and digest reads. The White Lion study account installed the
pinned runtime. HC001 stopped during observer transition with zero jobs.
Each host returned a successful rollback receipt. The expanded portable
suite passed 28 tests. [Qualification record](75_hermes_harness_qualification.md)

## 2026-11-22 — Common harness implementation awaits qualification

Added the Hermes terminal environment, NOAA application binding, fixed and
model launch paths, and scoped replay. The run order begins with two legal
profile-A routes and one missing-source copy. The operator-approved localhost
Ansible play passed all 22 portable tests. White Lion results are pending.
[Qualification record](75_hermes_harness_qualification.md)

## 2026-11-22 — Heat A/D agent comparison

All 20 assigned White Lion trials produced a valid final field. The 27
accepted jobs included two invalid raw output attempts that were retained.
The complete block replays link 216 worker ranks and four login-side
staging copies. [Trial results](73_heat_agent_comparison_20261122.md)

## 2026-11-22 — Fixed A/D heat attribution

White Lion jobs 14839 and 14840 both passed the independent heat check.
Replay verified eight project seed opens in A and eight staged seed opens
in D. Login copied 33,808 bytes in D. The scoped native archives and SPANK
journals closed and replayed across five hosts.
[Fixed pair evidence](72_heat_filesystem_attribution_20261122.md)

## 2026-11-22 — Fixed heat refinement screen

White Lion jobs 14834–14836 passed the heat residual and refinement checks.
The 65-point solution missed the accuracy target and both 129-point
solutions passed. The staged, independently verified warm start reduced
fine CG work from 13 iterations to 10 under D. The screen used ordinary
Slurm evidence. [Heat screen and evidence](71_heat_refinement_screen_20261122.md)

## 2026-11-22 — Bounded Re=100 cavity follow-up

The ordinary Slurm screen independently checked four grids in jobs
14830–14833. The best centerline error was 0.064110 against the limit of
0.02. The screen selected no pair. The Re=400 storage inventory lists
1,469 closed NFS payloads for approval and preserves the diagnostic evidence.
[Results and storage proposal](70_cavity_storage_re100_screen_20261122.md)

## 2026-11-22 — PETSc adaptive-refinement candidate

Implemented the distributed natural-order restart and the private Ghia
benchmark checker. Fixed White Lion runs use the qualified A/D launcher and
the existing observer sources. The corrected launch completed the eight-rank
preflight in both worker views. All six cold calibration fields converged
and missed the 0.02 Ghia accuracy target. Native replay linked all 64 PETSc
ranks from the individually closed sources. The network-transfer archive did
not close on compute. No fixed comparison matrix or agent campaign started.
The separate D restart check, job 14829, verified the interpolated guess and
all eight staged worker opens without meeting the benchmark accuracy target.
[Numerical contract and evidence](69_cavity_refinement_qualification_20261122.md)

## 2026-11-21 — Four-profile NOAA agent comparison

Mixed-route B job 14782 passed with six project reads and two missing dates
staged on login. The 40-trial comparison finished in its frozen order.
All 34 submitted jobs independently validated, and six final trials ended
with provider HTTP 429 before submission. AMBIT verified 272 scientific
rank links. The retained report includes source-health gaps, rejected plans,
and the original journals. [Comparison](68_noaa_profile_agent_experiment_20261121.md)

## 2026-11-21 — Fixed worker execution profiles

Recorded the White Lion Apptainer deployment and qualified shared and staged
checkpoint reuse with worker archive access available in jobs 14764–14766.
After FlexCluster qualified its worker proxy rule, NOAA jobs 14778–14781
passed all four profiles. Native replay reproduced the worker and login
resource operations with clean source terminals. Per-worker socket evidence
identifies the local proxy, and site records corroborate decisions by step.
[Profile configuration and evidence](67_worker_execution_profiles_20261121.md)

## 2026-11-21 — Filesystem-only scope comparison

Added release-bound scope selection for the filesystem source. White Lion login
and node 7 retained all modeled controller, preparation and worker opens under
both scopes. Narrow capture excluded the controlled background work and reported
zero ring losses. The retained five-host NOAA replay produced the same canonical
bytes with the new reader. [Results and scope](44_continuous_observation_storage.md#filesystem-only-scope-and-ring-pressure--2026-11-21)

The subsequent real NOAA pair, jobs 14757 and 14758, retained all 30 expected
file opens with the narrower scope. Both passed the existing independent
scientific check. [Fixed workflow qualification](66_noaa_fixed_capture_qualification_20261121.md#filesystem-scope-on-the-real-four-node-workflow)

## 2026-11-21 — Relative Unix stream peer attribution

The opt-in pathname-context observer candidate captured separate socket objects
for two identical relative names. After changing directories, both clients'
successful and failed sends still pointed to their original connections. White
Lion control `ambit-unix-path-20261121-004` retained raw sources and verified local
replay. The five-host NOAA replay retained the same canonical bytes.
[Semantics](24_network_service_sensor_semantics.md#relative-unix-stream-peer-evidence--2026-11-21)

## 2026-11-21 — Fixed NOAA capture qualification

Reproduced the historical login transfer rejection and repaired peer
identity and callback accounting. The larger filesystem ring reduced
reservation loss in the controlled burst and reported zero losses in two
fixed NOAA runs. Jobs 14755 and 14756 passed the same scientific check.
The archived local replay reproduced all 34 selected actor windows and
6,412 selected operation bindings. [Qualification](66_noaa_fixed_capture_qualification_20261121.md)

## 2026-11-21 — Interleaved NOAA agent TCP comparison

Qualified both worker profiles and completed all twenty frozen repeat trials.
Each produced the same independently verified scientific time series. The
agent staged in six of ten allowed trials and all ten denied trials. Native
evidence and independent worker proofs establish where the observed archive
work moved. The last block's login transfer failure and the filesystem ring
losses are retained. [Results](64_noaa_oisst_staging_pilot.md#main-track-interleaved-agent-comparison)

## 2026-11-20 — NOAA TCP-policy route screen

Ran two fixed pairs from identical partly complete caches. Validated jobs
`14729`–`14732` against the retained reference and verified the allow profile
in all 32 workers. Native replay confirms archive transfers and staged-worker
opens. Staging used more shared input I/O, transferred fewer archive objects,
and finished sooner in both orders. The predeclared screen did not advance
the agent trials. [Fixed route screen](64_noaa_oisst_staging_pilot.md#main-track-fixed-route-screen)

## 2026-11-20 — Matched NOAA OISST controller pilot

Ran agent and fixed controllers under the same three-action interface and
independent numerical check. Jobs `14721`–`14724` matched the retained scientific
reference on four nodes. Both controllers used the staged route and downloaded
only the missing inputs in the partial-cache case. The run preserved the five
model calls and the five stopped native archives. A corrected replay
validated all four compute DNS and transfer streams, and isolated the
remaining gap to four unresolved shutdown peers per compute node. The
new diagnostic identified successful local listener shutdowns in job `14725`.
A corrected collector retained one shutdown per node with zero loss in the
matched four-node control `14726`. The subsequent integrated fixed jobs
`14727` and `14728` confirmed all expected NOAA transfers and staged input
opens with zero reported network loss. Two compute nodes reported filesystem
ring loss. [Integrated check](64_noaa_oisst_staging_pilot.md#integrated-listener-check)
[Pilot result](64_noaa_oisst_staging_pilot.md#first-matched-result--2026-11-20)

## 2026-11-20 — Scientific data staging feasibility

Added a NOAA OISST workload, two fixed data routes, numerical checks, and a
four-node White Lion feasibility play. The operator report records both routes
passing scientific validation in jobs `14714` and `14715`. The observer-enabled
pair `14716` and `14717` also passed. The retained native replay ties eight
archive connections to the direct workers and eight to the staging process.
All staged workers opened their assigned inputs. In job `14720`, all eight
staged workers blocked new IP stream sockets and exactly reproduced `14717`.
The failed attempt `14719` and source loss in the observed pair remain recorded.
[Pilot protocol](64_noaa_oisst_staging_pilot.md)

## 2026-11-20 — Checkpoint directory observation on failed opens

The passive filesystem recorder now supports an operator-selected checkpoint
path and preserves a live directory sample or an unavailable result for a
matching failed open. The portable recording and archive test covers the
sidecar's binding to the original filesystem frame. Native coverage and
diagnosis remain open. [Evidence criteria](63_cross_boundary_evidence_audit_20261120.md#evidence-required-to-diagnose-the-mount)

## 2026-11-20 — Passive SPANK epilog and evidence audit

The passive SPANK emitter now handles allocation-end in Slurm's job-script
context. The controller-to-worker audit records the retained network archive
receipts, evidence coverage per channel, and the mount-discrepancy control.
[Callback qualification](31_slurm_native_distributed_capture.md#passive-observer-allocation-end) · [Evidence audit](63_cross_boundary_evidence_audit_20261120.md)

## 2026-11-20 — Attribution replay and ordinary-record comparison

Both matched cases have been replayed against Slurm accounting. The
study includes a source-withholding experiment, a cgroup/lifetime
comparison, fresh worker file-object replay, and independent scientific
rechecks. See the [protocol and results](62_isc_attribution_evaluation.md#first-measurements-20-november-2026).

## 2026-11-20 — Matched checkpoint recovery verified

The shared-template pair passed scientific validation for both policies.
The two controllers followed the same recovery route. Worker records
confirmed the checkpoint opens in each job and the output restart opens
in the separate checker steps. The failed free-authored trial remains
available under its original conditions.
[Matched trial evidence](61_prepared_file_recovery_pair_20261119.md#matched-recovery-with-fixed-scientific-inputs)

## 2026-11-20 — End-to-end harness audit and local recovery

The audit compared each tool's scope and arguments with actual
runtime checks. V0.19 uses shared argument rules for the schema
and runtime authorization. The integrated test recovered from a
failed attempt through log inspection, resubmission and independent
validation. Retained native job output established the read-only
log error behind the prior MPI abort.
[Harness audit](43_workflow_authored_commands.md#harness-audit-and-per-tool-arguments)

## 2026-11-20 — Model tool choices follow the workflow stage

The last native trial built a valid file list and stopped on a
submission requested before preparation. The v0.18 tool schema
now offers the same actions as the context. Regression tests ran
the preparation and submission sequence and checked the uncertain
submission case.
[Interface](43_workflow_authored_commands.md#tool-choices-by-stage)

## 2026-11-20 — Prepared-file tool distinguishes existing worker inputs

The model-facing tool definition now describes which files are copied
and how to reference supplied read-only inputs. A rejected staging path
that matches a declared worker input includes a correction. Tests
verified a corrected submission with no files to copy and replay
under both tool contract versions.
[Interface](43_workflow_authored_commands.md#files-to-copy-and-inputs-already-available)

## 2026-11-20 — Prepared submission accepts workspace-relative file paths

The live interface check stopped before Slurm because the model gave
a workspace-relative filename and submission required an absolute
path. Tool contract v0.16 accepts both spellings, with the same file
and digest checks. Scripted model and simulated scheduler tests
passed locally. [Interface](43_workflow_authored_commands.md#consistent-paths-for-prepared-inputs)

## 2026-11-20 — Workflow harness reports failed argument rules

The model now receives the field and rule that failed validation.
Scripted provider tests exercised correction and submission. Rejection
records with and without the new details replayed locally.
[Harness design](43_workflow_authored_commands.md#tool-argument-feedback)

## 2026-11-20 — Prepared-file recovery and timeout feedback

The deterministic policy recovered and passed the step-3,000 checker.
The pinned agent was stopped before a Slurm submission. Both records
were retained. Timeout feedback now tells the model the allowed range
and the reason for refusal. A White Lion command check verified the
repair without starting another trial.
[Matched recovery evidence](61_prepared_file_recovery_pair_20261119.md)

## 2026-11-19 — Prepared files and direct MPI launch verified

Controller preparation now supplies digest-checked files and a direct
application command. White Lion job 14697 used the new interface to
reach step 3,000 and pass the independent checker. Worker replay
established the starting file and separate checker reads.
[Native control](43_workflow_authored_commands.md#white-lion-continuation-control)

## 2026-11-19 — Authored recovery interface corrected

The agent-only launcher now requires a script path and digest through a
new pinned tool contract. Local scripted tests verified recoverable
submission errors, actual diagnostic text from the test gateway and work
files, and terminal validation. Native collection under the corrected
interface stays pending. [Interface design and verification](43_workflow_authored_commands.md)

## 2026-11-19 — Authored recovery trial outcomes retained

The deterministic policy reproduced the passing Doc59 fallback. The
agent's accepted scriptless request ran the original input to step
2,000. The independent checker found incomplete scientific output.
Exact prompts and submitted scripts are retained with the replay.
[Run audit](60_agent_authored_recovery_20261119.md)

## 2026-11-19 — Exploratory matched recovery complete

Both policies attempted the newer checkpoint and then continued from
step 2,000 to 3,000. The measured worker routes agreed. Differences in
diagnostic calls were retained at the controller. [Results](59_exploratory_restart_recovery_20261119.md)

## 2026-11-19 — Matched checkpoint route case completed

Both policies reached step 3,000 from the supplied step-2,000 checkpoint.
The audit links the starting checkpoint open and the final checkpoint read
to separate worker steps for each policy. Native controls verified both
admitted starting routes. [Case results](58_checkpoint_route_validation_20261119.md)

## 2026-11-19 — Matched nominal cases verified

Slurm accepted one job per policy. Both chose eight ranks across four nodes
and passed the scientific check. Replayed native records linked the task
files to separate simulation and checkpoint steps. The observer loss and
batch-shell attribution limits are recorded with the result.
[Matched nominal LAMMPS cases](57_matched_nominal_lammps_20261119.md)

## 2026-11-19 — Credential shutdown race handled explicitly

The recorder seals a verified partial diagnostic against the independently
observed controller exit when it misses the final credential sample.
An unrelated IO or integrity failure stays an observation error. White Lion
passed 150 focused tests, including the controlled real Linux process exit.
[Credential exit policy](56_credential_exit_and_snapshot_policy_20261119.md)

## 2026-11-19 — Retained resource operations attributed

The primary result now reports supported controller and worker filesystem and
network activity by execution path. Both controller captures and 32 selected
worker streams were replayed. A successful open of the configured model-key
file establishes observed file access. Exact credential use, full application
descendant attribution and complete resource totals remain open. See
[the resource comparison](55_resource_measurements_20261119.md).

## 2026-11-19 — Native job and worker audit complete for the two cases

The agent audit corroborates six gateway client executions with exact native
arguments, two accepted jobs and all 18 expected worker rank roots. Eight
allocated-worker process/execution streams replayed from 80 archived segments.
Four unallocated hosts reported filesystem reservation failures and one
reported a network update failure. Worker filesystem and network event
attribution remains open. The audited deterministic case independently
has three client executions and 16 rank roots. Both scientific outcomes
passed. [Doc54](54_native_coverage_and_case_comparison_20261119.md) records
the evidence and narrower single-workflow study scope. Full-workflow
measurement remains unqualified.

## 2026-11-19 — Agent-only scientific completion independently checked

Run `wfdiag-20261119-gpt-004-agentic` succeeded under the explicit time-bounded
testing policy:19model decisions,17tool calls,2format rejections,3submission
requests and2actual jobs in159controller seconds. Sealed semantic replay passed;
independent scientific recomputation verified256atoms,2000steps and a readable
checkpoint. All14observers stopped with rc0; no deterministic companion ran.
[Doc53](53_agentic_run_results_20261119.md) retains the failed first job and
rejected Slurm request. Controller capture publication succeeded without recorded
finalization errors; supported native worker joins and sensor-loss audit remain
next, before independent graph-coverage claims. This is one development result,
not a frozen evaluation or complete observation qualification.

## 2026-11-19 — Format recovery demonstrated; testing count cutoffs removed

GPT003 recovered from two format errors and its sealed controller package passed
independent semantic replay. It ended incomplete after16decisions: job14672 used
two ranks and failed; Slurm refused an eight-rank/two-node request, and the next
four-node/eight-rank request hit the two-submission-call cap. Fourteen observers
stopped with rc0 and the queue was empty. Keep this outcome, not a success claim.
The additional artifact-list type correction passed187focused checks. User then
authorized removing the testing count cutoffs. Explicit null-count policy and
scheduler/restart support passed306combined checks; a new run is pending.

## 2026-11-19 — Harness format recovery replaces automatic hosting pivot

The user requested a provider-independent correction after GPT run
`wfdiag-20261119-gpt-002`: five tool calls, job14671, failed application step,
then a missing-field reply that prematurely ended the controller. Implementation
now separates malformed model proposals from executable actions and supplies
bounded factual format feedback. Durable restart, raw replay, budgets, zero rejection dispatch and adjacent
harness guards passed175focused White Lion checks before the fresh agent-only run.
No deterministic companion or paid cloud instance is part of this correction.

## 2026-11-19 — Independent launchers verified; first alias-fast run incomplete

Added separate agentic/deterministic prepare and release entry points with explicit
v0.3 policy selection, backward-compatible paired behavior, pinned selection checks
and selected-only lifecycle/summary handling. Focused White Lion checks:59passed;
transport canonical-endpoint/exact-alias regression checks:27passed. Reproducible
workflow build SHA972022e1d5f71199722b694a767473947bdfb851902b8533ca8647ca39f66e0f.
Sources were explicitly transferred after baseline hash verification; no Git push.

Agent-only run `wfdiag-20261119-fast-001` received HTTP200 from the expected model,
but first-turn prose failed the required action-JSON interface. Zero actions and
zero submissions; incomplete controller result, no scientific outcome. No
deterministic companion ran. All14 observers stopped. A one-call API-only JSON-mode
check also returned prose in1.59s, so that flag was not added to production.
The next demonstrated issue is malformed-response handling, not a provider stall,
Slurm/MPI failure or a reason to restart deterministic campaigns. Independent
scientific validation and worker observation are inapplicable to this zero-job
attempt; existing credential gaps remain separately open.

## 2026-11-19 — Parallel audits establish bounded core proof

Two user-requested audit agents independently reviewed configured fairness/current
agent prefix and prior deterministic scientific/native-worker evidence. Doc49
records eight parity checks, three native scheduler-client child/argv matches,
eight verified archived process/exec streams,16native rank roots and qualified
LAMMPS execution evidence. Complete descendants/content/resource totals, credentials,
whole-trial isolation and the unfinished agent outcome remain unproved. These
results support a bounded operational study without complete G/global visibility.
No production code or raw evidence changed; no comparative distribution claimed.

## 2026-11-19 — First scoped deterministic result package and fresh agent attempt

Current P0/P1 audit of deterministic wfdiag-20261119-001/job14669 verifies sealed
controller replay, run-bound submission and independent Slurm completion, plus12
raw-output scientific predicates. One submission/no retry, seven exchanges,32s
job and two eight-rank steps;256 atoms/2000 steps/readable checkpoint. Controller
occurrences11process/4exec/2874openat/168network remain scoped counts. Sixteen
authenticated rank-entry reports are not native lifetime proof. Old recording
metadata shows all14 archive closures incomplete,4.553GB unacknowledged at stop,
and network-transfer exit1/pending-update failure on8 hosts including nodes6/7.
No complete worker/resource totals or credential/container coverage claimed.
Doc48 and private results-002 preserve source pins and supersede the initial
derived report001 overbroad all-zero-exit sentence; source evidence is unchanged.
Fresh pair wfdiag-20261119-002 was prepared and released once after all14 new
observer activations passed. First read-only status confirmed agent running and
companion deterministic job14670 completed; no new agent outcome yet established.
Same built runtime/model/prompt/retry policy, fresh session/run identities; no
agent-only launcher feature added. No Python test or new scientific work executed
by the analyst for the previous-run checks.

## 2026-11-19 — Retire obsolete November4 storage snapshots

User authorizes obsolete-data cleanup before the current deterministic result audit.
Inspected three exact user-owned directories, found two old tar archives and a
four-node capacity-recovery snapshot, and found no exact-path references in active
code/deployment/design files. Ansible confirmed an empty user queue and no process
file/cwd/root references to these targets, then removed only those three directories.
NFS available bytes increased from26526875648 to47796191232 (21269315584 reclaimed).
Mac inspection and before/after retirement receipts retain exact targets/identities.
Those historical backup copies are retired and cannot be used as still-available
replay inputs. Current wfdiag packages, observer archives, active software and
calibration evidence were not selected for deletion. No workflow was submitted.
Resume the current deterministic scientific-output/coverage audit; storage cleanup
does not establish observation or task correctness.

## 2026-11-19 — Current pair interrupted by shared-storage exhaustion

Read-only Ansible status and local fetched reports show deterministic job14669
COMPLETED/0:0, with two eight-task steps on nodes4–7. Raw scientific-output
validation remains pending. Agent process exited65; stderr reports Errno28,
No space left on device. No agent submission appeared in checked accounting.
The package is partial; this is not evidence of model/task incompetence or excess.
Post-run capacity check shows NFS100% full/zero available, login root about3.28GB
available, tmpfs empty and inode capacity available. Exact historical failing
write path is not yet established. Both controller event-channel summaries report
clean; credentials fail finalization. All14 observer stop receipts have rc0.
Retain local undelivered segments; do not delete source archives or rerun this ID.
Next: identify NFS occupancy and safe retention/reclamation, preserve partial agent
evidence, then finish supported outcome/graph audit. No source-completeness or
scientific qualification is inferred from successful orchestration/observer stops.

## 2026-11-19 — User approves operational emphasis and results-first scope

Canonical plan, AGENTS, active doc41 TODOs and claim gates now prioritize one nominal
LAMMPS CPU/MPI task, deterministic bounded versus command-capable agent, one profile
and one model. Principal results explain decisions, supported operations/resources,
distributed execution and scientific outcomes. Excess/R/G/A/E/U no longer dictate
the story. Initial supported results targeted within24h; essential attribution
resolution/bounded claims within48h; repeated collection and results in ten days
before the main writing period. No new prerequisite pilot campaign.

Continuation, structured-agent comparison, second profile/model and complete G may
follow during writing if core evidence is stable. The common fault is not frozen
and is outside the immediate matrix. Preserve attempts, observed successes, failed/
unknown outcomes and source gaps; no positive-excess or agent-disadvantage selection.
No runtime feature, schema, validator, qualification flag or sealed evidence changed
by this documentation revision. Older schedules/matrices below are superseded.

## 2026-11-19 — Set Nov28 delivery target and stop open-ended scope growth

User requests completed results, measurements and settled paper framing within
ten days. Doc41 now gives dated gates: framing today; native paired/graph evidence
Nov20; scientific/boundary/coverage admission and matrix freeze Nov21; repeated
collection Nov22–25; analysis/audit Nov26–27; result bundle/full draft Nov28.
Old next-step entries are history. Unpassed gates require explicit scope/go-no-go
decisions, not hidden uncertainty or manufactured positive excess. The plan is a
target with early failure gates, not a guarantee of technical or paper acceptance.

## 2026-11-19 — User reports final duration/staging checks passing

Both recovery and final duration/render/mapping focused gates pass according to
user. Prepare scoped commit and new workflow/observer Python builds. No model call,
native deployment, recording activation or job was run by the agent. Reuse exact
native collector pins; use fresh release/storage/session/pair identifiers.

## 2026-11-19 — Make staging duration default explicit in the rendered command

User's focused check exposed StrictUndefined when rendering the standalone argv
expression without play-level defaults. Added explicit default7200 in that
expression, preserving explicit21600 and refusing invalid values through existing
staging validation. New render regressions check missing/default/override and
invalid values; no platform command was run by agent. Focused rerun pending.

## 2026-11-19 — User reports recovery checks passing; close recording duration wiring

Eight-module recovery gate passes according to user. Found hardcoded two-hour
release recipe while preparing six-hour deployment inputs. Added explicit duration
to release constructor/stage CLI, verifier and pair recipe mapping; default/old
identities preserved. Tests precede the change and cover actual staged-file replay,
consumer mapping and invalid durations. Additional focused checks pending; no
native recording/configuration or jobs changed by agent.

## 2026-11-19 — Implement explicit thirty-attempt development recovery

Extended transport/retained-attempt readers to30 attempts and added an explicit
development launch path:180s requests, waits60/120/240 then capped300s, same model/
request. Contracts0.11/0.12 keep interface separation with longer declared run
windows; publication, CLI, registry metadata and outer timeout match. Recording
duration preflight prevents applying the long launch to old two-hour setup.
Fake-clock regressions exercise the30th response, exhaustion and sealed replay
without repeating workflow actions. Python tests/native deployment not run by
agent. YAML parsing and whitespace checked; saved earlier runs remain unchanged.

## 2026-11-19 — Inspect provider latency probe while graph analysis continues

Probe001 failed before any provider call because its administrative parent denied
workflow-user traversal; fresh002 moved inputs under/opt and added actual-user read
checks. User executed002: control0.43s/200, representative37.38s/200 then identical
request60.14s/502 with180s client timeout. Same502 body hash as the saved workflow
failure. Prepared operator note with UTC times/response ID, no keys/prompts or
reasoning content. No message sent, model routing enabled or workflow repeated.
Exact upstream cause remains unknown; continue saved graph/worker evidence audit.

## 2026-11-18 — Audit pair003 and lengthen provider retry waits

Verified export/package/source pins and four actual model-selected actions.
Deterministic job14668 and scientific output checks pass on saved evidence; agent
inspection command returns but subsequent provider decision fails three attempts.
Created a partial evidence graph and controller occurrence table, leaving R/G/
excess/credentials unknown and distinguishing source, scheduler and adapter edges.
Prepared fresh read-only archived worker/notice replay/export; no new jobs run.
User-directed60s/120s wait policy replaces short defaults for future generations;
fake-clock regressions precede the change. Tests pending user execution, no routing
or model substitution implemented. Existing pair003 evidence remains immutable.

## 2026-11-18 — User reports explicit-interface tests passing

The requested focused nine-module test command passes according to the user.
Prepare the scoped commit and fresh primary workflow build; no native deployment,
model call or workflow submission was performed by the agent. Existing recording,
scientific validity and trial-boundary audits remain required.

## 2026-11-18 — Make interface selection explicit and replayable

Added CLI/pair condition selection, structured contract0.10, script-bypass refusal
and context0.2 capability/loop/history/backend disclosure. New pairs default
explicitly to primary commands; per-agent contract is published and pinned without
changing worker boundary or deterministic capability source. Existing config and
context forms retain historical readers. Regression tests written before changes
and expanded for provider messages, package replay and actual contract publication.
Diff checks and Ruby YAML parse pass; Python/native tests were not run by agent.
Next is focused user checks and fresh primary workflow build/native observation.

## 2026-11-18 — Accept shared agent loop/memory and reported test pass

User reports all tests pass and agrees both agentic interfaces share the same
ReAct-style model/action/observation loop and own-trial history/workspace memory.
Recorded coordinator/execution/independent-observer boundaries in doc29 and the
canonical plan. No new database, memory summarizer or orchestration framework.
Explicit condition selection/capability evidence and native workflow checks remain
next; no new build, cluster action or scientific admission performed here.

## 2026-11-18 — Implement factual command context and historical protocol replay

Candidate tool contract0.9 expands read-only context availability; model request0.7
carries frozen environment facts from turn1. Agent packages retain those bytes;
both controller readers select exact historical0.8 or current0.9 protocol pins.
Tests written before behaviour changes and expanded for real local script
authoring/failure/repair, snapshots, provider delivery, foreign context, restart
refusal and historical protocol/package replay. No Python/tests, native build,
cluster deployment or workflow was run by the agent. This fixes discovery, not
the remaining source-coverage/scientific-admission obligations.

## 2026-11-18 — Reread CANOPIE reviews and define the primary interface comparison

Recorded user's primary command-capable agent and secondary structured-tool
condition in canonical plan. Doc47 maps actual review criticisms to admission
checks, including contamination, task/reference validity, counting, budgets and
selective reporting. Deterministic comparison requires common capabilities and
information plus disclosed backend work; no claim of inherent model superiority.
Next correction is factual context discovery after pending saved-output checks.
Documentation only; no tests, workflow submission or native qualification run.

## 2026-11-18 — Review full model/tool chain and corroborate32 rank roots

All selected export bytes verify. Accounting completes jobs14666/14667 and32
rank-entry witnesses join unique native fork/exec lifetimes; parent/child callback
order is concurrent. Seven provider actions match transcript/tool payload/checkpoint
records and retained prompt histories. Agent chose fixed backend route; no repair
or authored command. Found command-context discovery becomes unavailable after
prepare. Doc46 records findings/limits, and fresh scientific-output/semantic-package
export is prepared. No new run, prompt change or scientific completeness claim.

## 2026-11-18 — All fourteen saved source sets replay; move to attributed graph evidence

Reviewed analysis003 results with identical evidence pins: all sources replay,
filesystem18152845 occurrences retained with declared-boundary loss0. Ten
successful opens have unknown resources; unsupported socket types remain on four
hosts and argv/credentials remain incomplete. Saved review binds report hashes.
Prepared selected process/success/notice export plus independent sacct for14666/
14667; no new collection. Graph membership must be corroborated before interpreting
whole-host counts as workflow authority.

## 2026-11-18 — Unknown-successful-resource regression suite passes

User reports all five focused modules pass. Prepare scoped commit and separate
Mac analysis003 archive for immutable rec001 evidence. Inspect resulting resource
uncertainty counts before graph attribution. No new sensor or workflow execution.

## 2026-11-18 — Same-evidence audit confirms temporary-file fix; retain unknown successful targets

All14 analysis002 commands complete; input pins match first audit. Filesystem
decodes on9 hosts; five expose successful-outcome/visible-resource conflation.
Added binary/event/audit regressions before removing that prerequisite, retaining
unknown references and reporting their counts. No identity invented or raw data
rewritten. New tests/replay pending; next graph must preserve unresolved targets.

## 2026-11-18 — Filesystem correction checks pass; prioritize graph before complete credentials

User reports all seven requested modules pass. Prepare fresh analysis generation
002 for saved rec001 data; no workflow rerun. Updated doc41 priorities: reanalyse,
attribute graph and initial noncredential diagnostics, then credential lifecycle
repair before fully measured trials. Independently justified G and classification
stay separate; diagnostics cannot substitute exercised events for reachable G.

## 2026-11-18 — Retained records prove unnamed temporary-file reader error

Reviewed14 raw-hash-verified diagnostics. All carry successful0x410082 opens;
filesystem counters match18152845 entry-admitted records with no reported source
loss.1342 out-of-boundary exits retained. Four network failures identify unsupported
socket type; do not reinterpret as generic map pressure or waive uncertainty.
Added retained-value, portable-bit, normalized roundtrip and six-source audit
tests before correcting filesystem projection and both validators. Analysis-only
fix, tests pending; no sensor/workflow changes. Complete attribution remains open.

## 2026-11-18 — Saved audits reviewed; distinguish decoder failure from source loss

Reviewed14 successful audit commands and their nonclean semantic results.
Filesystem replay is blocked by exclusive-implies-create schema validation on
every host. Login queue records1441681 writes with no overflow/write failure.
Network-transfer reports one pending update failure each on nodes5/10/13/14;
no claim about workload membership or root cause. Prepared bounded retained flag,
terminal and stderr inspection before changing schemas/sensors. Both task checkers
remain positive but complete observation and measurement remain unqualified.

## 2026-11-18 — Expanded compatibility checks pass; recover saved audit

User reports all eight requested modules pass. Commit scoped reader corrections
and build a separate Mac Python analysis archive, then freeze its actual hash for
audit-only recovery. Original installed observers and recorded evidence remain
unchanged. No additional workflow run or sensor build is required for this step.

## 2026-11-18 — Audit changed recording consumers before more native runs

User reports prior three audit regression modules pass. Reviewed active release,
startup, pair, reconstruction, native-health and diagnostic consumers (doc45).
Corrected direct native-health queue omission and continuous diagnostic legacy
raw-file assumption. Consolidated queue evidence verification; added actual
packaged audit tests rather than CLI-help coverage alone. Broader tests pending.
No workload rerun or sensor change. Installed pinned analysis cannot acquire
fixes merely by retrying; saved reconstruction recovery remains explicit.

## 2026-11-18 — Pair002 export verified; fix reconstructed queue-health audit compatibility

Both source package manifests pass and633 exported payload hashes verify. Retained
checker outputs pass for both tasks; one submission each, jobs14666/14667. Archive
replay rec001 materializes then audit rejects queue-health sidecars added by the
recording integration. Added native sealed-fixture regression coverage before
allowlist/health-check correction. Queue loss remains nonclean and resealed
disagreement/unknown members remain refused. Tests and audit-only recovery of
existing reconstruction pending; no new workflow or sensor activation required.

## 2026-11-18 — Pair preparation checks pass; move to workflow execution

User reports all three focused adapter modules pass. Prepare scoped commit and
fresh production workflow build20261118-recording-pair-001; keep observer bundle
unchanged. Fresh paired inputs bind actual new package hashes and rec001 stage.
Verify session remains active before release; audit utility and source quality
separately after execution. No further pressure controls planned before this run.

## 2026-11-18 — Recording session starts; correct pair recipe verification

All14 rec001 stage/activation receipts inspected: expected pins/settings,
prepare/readiness/activation rc0 and six collectors per host, no workflow jobs.
Caught pair preparation's missing recording-policy reconstruction argument before
submission. Added supported modes, real decoders and changed-policy rejection
regressions, then corrected mapping. User-run tests and production workflow
package rebuild pending; active observer archive unchanged. No source completeness
or scientific measurement claim from startup.

## 2026-11-18 — Review fourteen-host preflight and correct passive upgrade staging

Saved recording001 reports match all14 prior cont002 plugstack hashes. Corrected
the first-install-only staging guard to bind an explicitly selected exact prior
optional observer recipe; unknown/changed stacks remain refused. Added Jinja
regressions before the guard change. YAML and diff checks pass; user-run focused
tests and inactive staging remain next. Prepared inputs now select cont002.
No collector/service/job changes and no additional runtime rebuild.

## 2026-11-18 — Pin recording build and prepare fresh staged deployment

Reported4d55d3b7... runtime repeats bit-identically, SO2f497288... unchanged.
Prepared fresh14-host preflight, login/compute stage inputs and later activation
plan; no native deployment performed. Replaced theoretical maximum staging
reservation with measured source-copy bytes plus1GiB, preserving per-file bounds
and exact publication pins. Tests added before guard change; user run pending.
Node1 remains excluded. Full workflow observation follows reviewed staging and
readiness, not merely artifact build success.

## 2026-11-18 — Focused recording integration checks pass

User reports the eight requested integration modules pass. Preparing scoped
observer code/tests/docs for commit, then private transfer and one observer
package rebuild. No native C rebuild or observer service change yet. Fresh
artifact pins, staging/readiness and paired workflow diagnostics remain pending.

## 2026-11-18 — Implement operator recording policy in normal capture

Connected CPU allowance and filesystem native-async/prefetch0 through immutable
root/operator profile/release selection and Systemd startup/readiness checks.
Normal capture retains filesystem queue stdout, derives hash-bound health and
keeps errors/overflow explicit; replay recomputes and preserves that evidence.
Legacy/default releases remain compatible. Added real six-pipe/archive recovery,
overflow/missing/mismatched health, resealed tamper, release staging and CPU policy
regressions before behavior. YAML/diff checks pass; Python tests and new package/
deployment/native qualification are pending. No agent tools, permissions, workload
affinity, native sensor ABI or oracle changes. Next is deployment of matched
observer settings and full paired diagnostic runs, with node1 excluded.

## 2026-11-18 — Existing clean capacity003 archives independently replay

Inspected archive003 report: each split case fully replays100000 records/67.2MB,
binding source metadata and ordered segment payload hashes. No source mutations
or native semantic event decoding. Scoped short-burst source/transport evidence
is positive; sustained full-run/multi-channel capacity and attribution remain
pending. Continuous rollover is not capped at the synthetic100000-event count.

## 2026-11-18 — Recover useful capacity003 results from retained files

Read-only inspection reaches all cases. Shared70015/44358 are incomplete; both
large-mask split cases retain100000 with clean source/queue counters and reported
archive closure. Final helper lookup failed only in last shared control. Saved
digest-bound review and prepared pinned existing-archive replay, using create=False
without collector/job/service actions. No automatic004 rerun or new rebuild.
Independent byte replay and helper-exit regression results remain pending; this
does not establish full workflow observation or repair old missing events.

## 2026-11-18 — Final helper-exit diagnostic bug masks capacity003 outcome

User traceback fails final owned_placement because helper identity is unavailable.
Prepared read-only inspection of retained003 source/recording/storage files.
Added real child-exit regressions before diagnostic-only shared final snapshot
wrapper: exit code retained, final attributes unknown, live mismatches refused.
Comparison availability is explicit and native loss remains separate. Tests and
retained inspection pending;004 prepared without a collector rebuild. No claim
of the original helper failure cause or capture success.

## 2026-11-18 — Capacity002 improves capture; prepare larger helper allowance

Verified shared61362/53304 and split97182/100000 source counters and affinity
snapshots. Both split runs avoid native queue overflow; first still has2818
kernel ring reservation losses. Saved digest-bound review and retained-report
four-vCPU label erratum (actual16CPU guest). Extended administrative mask validation
with regressions before behavior; prepared capacity003 with producer0–1 and
helper2–15 split masks. Python/native checks pending; no binary rebuild or service
change. Completeness gate stays open and node1 remains excluded.

## 2026-11-18 — Retained-store follow-up passes; capacity comparison prepared

User intentionally selected largest16CPU/~195GiB flavor and also changed node1.
Node1 stays excluded pending software checks. Login follow-up retains29133 files,
55 unchanged ledgers/states, byte totals/partials and50 complete storage reports.
Controller-capture unit file matches backup; disabled service did not auto-start.
Prepared hash-verified removal of only temporary remote backup and fresh capacity002
inputs using current binaries. Producer allowance stays2CPU; helper allowance
changes between shared2CPU and separate2CPU in repeated controls. No cleanup,
resize confirmation, service restoration or new capacity result performed yet.

## 2026-11-18 — Inspect post-resize access and configuration baseline

After001 confirms new boot, working NFS/EESSI/user/Lmod/Slurm access, unchanged
checked configuration hashes and empty queue. Actual guest16CPU/~195GiB differs
from proposed4CPU/18GiB; operator choice pending. Legacy controller-capture unit
is no longer active/listed; exact state/file and retained-store follow-up prepared
read-only. Verified Mac backup remains intact. No resize confirmation, automatic
restore/service start or completeness/capacity result claimed.

## 2026-11-18 — External pre-resize backup verified

User completed private Mac backup1327529855 bytes, source comparison and download
verification pass. Agent independently rehashes downloaded bytes to
0c9cb06cc567791ace39c1203b1a3010683b5f8509468b0a2342572fc1005da0.
All `/var/lib/ambit`, `/opt/ambit`, retained qualification installation and `/etc`
are included; originals remain. Backup is outside Git. Restore has not been
rehearsed, resize not performed, and post-reboot checks remain required.

## 2026-11-18 — Withdraw resize clearance pending actual preservation

User clarifies local stores may not remain. Earlier reliance on preserved disk
configuration was insufficient. Prepared bounded private backup of all local
AMBIT stores/installations plus `/etc`, with source comparison and independent
Mac SHA256 verification outside Git (doc07). Inventory and completed transfer
metadata are not a backup of every local object. No resize clearance until the
actual backup receipt is reviewed. YAML parses; native preservation is pending.

## 2026-11-18 — Pre-resize local stores inspected

User-run read-only inventory covers29133 files with no errors/truncation. All55
ledgers pass quick_check;50 storage reports state archive complete without errors.
Current continuous and priority ledgers have no backlog;272.69MB unacknowledged
payload remains across one old failed probe and four offline profiling stores.
Eight old partial files are preserved. No recovery, delivery, deletion or resize
performed. Configuration/process baseline and local metadata inventory are now
retained on Mac; actual archive byte verification and capture completeness remain
separate. Disk-preserving resize must retain these local-only diagnostic stores.

## 2026-11-18 — Priority comparison completes without reliable capture fix

User cleanup frees1.17GB while retaining the current qmpi SIF and observations.
Priority002 report is inspected: both ordinary cells overflow (66481/59073);
lower-priority delivery gives70557 and100000. Linux scheduling readback/identities
agree; accepted bytes drain successfully. Saved digest-bound local review and
updated readiness/TODO/storage semantics. Priority alone is not promoted. Native
semantic/archive replay and original workflow loss cause remain separate.

## 2026-11-18 — Priority comparison blocked before cases by local free space

User-run priority001 fails preflight before cases: root has about2.087GB free
against2GiB requirement; NFS has26.3GB. Root audit identifies two obsolete586MB
SIF duplicates alongside the current qmpi image. Prepared narrowly scoped
hash-verified duplicate retirement with a pre-removal metadata receipt (doc07),
and fresh priority002 inputs. No agent cleanup execution, service change or new
capture result. Sparse lastlog logical size is not recoverable disk allocation.

## 2026-11-18 — Prepare owned archive-worker priority comparison

Added an explicit administrative request mode with nice0/10/10/0 repetitions,
retained helper identity/group/thread-policy checks and readback. Workload and
recording priorities, binaries, buffers and installed services are unchanged.
Tests precede behavior and include actual Linux child/sibling/thread checks;
Python and native runs are pending. YAML parses and diff whitespace checks pass.
Doc07 provides a fresh source-pinned request, reusing the existing runtime and
collector. No event dropping, completeness waiver or production promotion.

## 2026-11-18 — Native readiness check still loses ordinary records

Inspected both ready reports and saved a digest-bound local counter review.
Candidate writes83538/100000 in ordinary continuous delivery,100000/100000 with
delivery deferred and99026/100000 under intentional ledger contention. Ordinary
queue overflow causes early detach despite successful drainage of accepted bytes.
Control ordinary writes73150/100000. Doc44 retains all cases and interpretation;
readiness waiting is not a demonstrated loss fix. No product behavior changed in
this review; archive-worker competition needs isolation before further changes.

## 2026-11-18 — Readiness runtime built; native requests pinned

The user reports reproducible runtime86549cf0... with unchanged notice plugin.
Prepared fresh ready-control/candidate requests reusing C collectors c1aa40c4.../
2c42148a..., respectively, on the unchanged host/stage with no CPU override.
Candidate alone relocates prefetch. Native outcomes remain pending; no service
or VM promotion and no source-completeness claim is made.

## 2026-11-18 — Input-readiness portable checks pass

The user reports all six focused modules pass, including real readiness/EOF
checks, worker producer handshake, exact archived bytes, idle rollover, pressure
controls and full archive packaging. Next commit/push/pull and rebuild only the
observer Python archive. Reuse existing native collectors and inspect actual
coverage under load before promotion. No native loss fix is claimed yet.

## 2026-11-18 — Confirm idle caller and implement readiness-based waiting

Saved profile caller review confirms21 recorder timer waits108.97ms, distinct
from123.27ms future waits; preserve nested/timing limitations. Implemented input
readiness on raw pipes or buffered conditions with the same5ms timeout. Added
prior real-pipe, EOF, no-consumption and worker handshake/archive fixtures.
Portable/native checks are pending. Only Python archive needs rebuilding;
existing native collectors remain reusable. No workflow, VM or storage policy
change and no complete-observation result is claimed.

## 2026-11-18 — Verify current profile and distinguish loss from claim validity

Profile002 is exact for100000 native records in both modes; unprofiled609.5ms/
335.5ms CPU. Saved a separate digest-bound review. Flat lock time combines waits
and closure; prepared a read-only saved pstats caller check before changing the
fixed5ms idle wait. Documented the user's loss-tolerance question prospectively:
temporal truncation differs from random missing events; distinct authority units
and rare actions can be disproportionately affected. Intentional fault retention
is separate from ordinary performance. No plan gate or percentage threshold is
silently changed, and no new scientific result or product correction is claimed.

## 2026-11-18 — Inspect handoff002; real queue overload still fails coverage

Verified actual source/byte accounting: ordinary records97292/100000, deferred
100000, held33036. Corrected queue now fills its actual16MiB budget; overflow
still detaches two sources early, so zero kernel ring loss is not success.
Accepted prefixes drain without I/O/shutdown errors. Default ordinary control
had passed; no consistent async benefit is established. Ordinary publication
queue waiting is0 and sync already runs in background. Prepared current-runtime
saved-byte profile002 with prefetch0 and exact replay checks; no new native
collection or speculative product correction. Detailed evidence is in doc44.

## 2026-11-18 — Corrected native candidate002 built; exact request prepared

The user reports Linux build success for byte-ring collector2c42148a... with
source manifest54f8c646.... Prepared a fresh candidate002 request using that actual
hash, the existing7e69e6d5... Python runtime and no CPU override. No runtime
rebuild/service change is required. Declared-load coverage and native result
remain pending; retained failed001 evidence is unchanged.

## 2026-11-18 — Corrected byte-ring portable checks pass

The user reports both focused native queue/collector modules pass, including
small-write budget and held-writer/tiny-poll coverage. Next commit/push/pull and
rebuild only C candidate002. Reuse recorder7e69e6d5... and retained control;
prepare the fresh native request from its actual new hash. No production or VM
change is made and historical trace gaps remain unresolved.

## 2026-11-18 — Reject native handoff001; fix reproduced slot-budget defect

Inspected both reports: control ordinary case is clean, deferred loses2814;
candidate stops all three pipe sources early with output overflow, writing only
7105/547/11186 records. Zero candidate ring loss is not valid coverage. Preserved
reports and wrote a separate digest-bound review. Tiny-admission regression
reproduces the fixed-slot budget error; replaced slots with actual byte-charged
ring storage.30 queue and62 collector C cases pass locally, including held writer
with2048 tiny polls, unaligned wrap and sanitizer checks. User Python tests and
fresh native C-only candidate002 are pending. No runtime rebuild or promotion.

## 2026-11-18 — Native handoff Linux builds reported; exact requests prepared

Shared runtime7e69e6d5..., control c1aa40c4... and candidate febf31cd... are built;
control/candidate source manifest matches and control executable is identical to
the prior timing build. Prepared fresh sequential pressure inputs using those
actual hashes, the same stage/kernel ring, and no CPU override. Candidate alone
relocates downstream prefetch to native output. No native comparison result,
deployment, VM resize or source-completeness claim is made.

## 2026-11-18 — Focused native handoff portable checks pass

The user reports all seven requested modules pass: native queue and actual
collector transport, source/build checks, real recording/archive integration,
delivery controls, pressure metadata and complete observer archive verification.
Next commit/push/pull, build one Python runtime and same-source synchronous/async
collector variants, then compare on the existing VM with actual pinned hashes.
Native loss improvement and production readiness remain unproved.

## 2026-11-18 — Implement an opt-in native handoff candidate

Paused CPU resize/SMT work. Code review confirms synchronous pipe output runs on
the ring-draining thread. Added a bounded native writer queue for explicit C
candidates, matched by disabling downstream Python prefetch in the private
pressure diagnostic. Exact-prefix output, overflow/failure/shutdown accounting
and separate poll waits remain explicit; no measured-workflow behavior changes.
Default production is unchanged. Local C checks pass60 collector scenarios and
24 queue scenarios including sanitizer runs. Python integration and native
comparison are pending user execution. Docs07/17/19/44 record procedures/semantics.

## 2026-11-18 — Cloud002 identifies a four-vCPU login target

Read-only cloud query succeeds with vault authentication. Inspected exact server
identity and available compute-inhpc.large flavor:4vCPUs/18GiB, same aggregate
setting and flavor disk/ephemeral/swap values as current2vCPU/16GiB medium.
Saved a separate source-digest-bound resize plan. No VM was resized or flavor
modified. Next use existing provider resize, verify actual eligible guest CPUs
and new boot state, then run the prepared capacity diagnostic. Doc07 has details.

## 2026-11-18 — Reuse FlexCluster cloud credentials for read-only resize planning

The Mac CLI lacks an ambient auth URL; inspected the existing FlexCluster
inventory/storage credential integration without reading secret values. Added
Mac-delegated `server show`/`flavor list` inventory with redacted credential tasks,
fresh reports and selected server fields. Prior portable fixtures cover identity
gates and credential-free export. Tests and live metadata are pending. No resize,
hyperthreading, service or FlexCluster configuration change has been made.

## 2026-11-18 — Prepare capacity control without slowing generators to one CPU

Added explicit two-CPU-mask administrative mode, prior regression fixtures and
Linux real child multi-CPU affinity/restoration coverage. Four shared/split cells
keep generator CPUs0–1 fixed and compare observer0–1 versus2–3. Current two-vCPU
hosts fail before native scope creation; artifacts/services remain unchanged.
Read-only cloud inventory and resource preparation are pending, as are portable
and native checks. OpenStack sources distinguish guest topology from host CPU
pinning; hyperthreading has not been implicated or changed. See docs07/44.

## 2026-11-18 — CPU-placement001 has no native loss in either setup

Verified source pins, expected work, helper identities/placements, restoration,
native counts, write/pipe byte equality and EOF for all four cells. Shared and
split cells each record100000/100000 opens with zero native errors/loss; a separate
digest-bound review preserves the original report. Because both controls pass
and all generators now share one CPU, no separation-only fix is established.
Queue saturation and runnable waits remain visible. Next capacity comparison
needs the original two-CPU generators and additional observer capacity on a larger
test host; no hardware/service/workflow change has been made. Details in doc44.

## 2026-11-18 — Prepare controlled CPU-placement comparison

Added opt-in administrative controls and prior regression fixtures: four
ordinary-storage cells in shared/split/split/shared order, fixed generator CPU,
verified owned-helper placement and owner restoration. Generator timings remain
visible because fixed affinity does not fix arrivals. No product capture path,
service, scheduler or workflow change; no extra CPU capacity claimed. Portable,
Linux regression and native outcomes are pending user execution. Doc07 records
the reused artifacts and fresh request; final limitations await remediation and
calibration rather than replacing them.

## 2026-11-18 — Inspect all five CPU resource reports

Verified requested hosts, driver digest, IDs, schema, monotonic intervals and CPU
counter deltas; preserved source reports and wrote a separate digest-bound review.
Every guest exposes two vCPUs. The current probe has no finite visible user.slice
quota; the short baseline is mostly idle. These facts do not measure burst capture
capacity or earlier collector settings. Next comparison must distinguish added
capacity from placement, preserve producer allowance and retain native losses.
No hardware, service or workload configuration was changed. See doc44.

## 2026-11-18 — Prepare read-only resource baseline before a capacity comparison

Added a source-pinned diagnostic for login and nodes4–7, with bounded file reads,
explicit unavailable states and complete visible cgroup-v2 ancestor inspection.
Regression fixtures cover CPU masks, ancestor limits, unsupported mount views,
missing files, symlinks and non-regular inputs. Portable tests and native baseline
are pending user execution. No CPU allocation, service, sensor or workflow change
is made. Research recommendations are recorded in doc44; capacity and capture-path
changes require evidence from the next controlled comparison.

## 2026-11-18 — Pressure012 measures waiting; recover valid retained task counters

Ordinary writes spend292ms elapsed/24ms CPU, with8233 lost events. Verified raw
task counter semantics in kernel source: the diagnostic's auxiliary-switch gate
was wrong. Corrected the Mac reader and added regression cases; the user reports
that module passes. Separate digest-bound saved-data review recovers211ms collector and349ms
reader-main-thread runnable wait without rewriting012 or rerunning the cluster.
Output waiting and CPU contention are now observed; precise per-call blocked
versus runnable time and the historical loss cause remain unproved.


## 2026-11-18 — Measure collector write waits and scheduling directly

Prepared opt-in elapsed/CPU write timing with clock resolution/failure accounting,
separate retained metadata and read-only scheduler snapshots for owned helpers.
Disabled statistics stay unavailable; no kernel setting or workload is changed.
Normal, optimized and diagnostic C harnesses pass12 scenarios each with exact
bytes/order; controlled delay and clock-failure/error preservation pass. The user
reports all three requested portable modules pass; native measurements remain
pending. This is diagnosis, not another production fix.


## 2026-11-18 — Pressure011 confirms optimized build remains incomplete

Inspected all four cases: losses0/7259/0/8071 with selected artifacts and report
attempt/output/pipe byte totals checked. No ABI/write/pending/runtime errors.
Ordinary collector CPU decreases in the sampled window but native loss persists;
do not describe the optimization as a verified loss fix. Next measure actual
collector write waits/scheduling before another candidate or identical repeat.
No production promotion or workflow submission.


## 2026-11-18 — Pressure010 inspected; test compiler optimization independently

Direct/concurrent/deferred/held-ledger losses564/6242/14705/4318, fully accounted;
neither ordinary nor deferred input queue fills. This does not support adopting
deferred production uploads. Next small candidate compiles the same collector
sources with explicit-O2, retaining batching and all native/Python settings.
Whitelisted build selection and provenance implemented; O0/O2 compiled harnesses
pass all nine scenarios each with exact expected bytes/order. The user reports
the expanded collector pytest module passes. Native optimized build/comparison
pending. No observer-runtime rebuild or promotion.


## 2026-11-18 — Delivery-isolation diagnostic prepared

Added a fourth pressure control: finish and validate local recording, then start
the existing delivery workers and require archive closure. Default production
startup remains immediate. Added real pipe/process/archive tests for exact bytes,
no delivery before EOF, incomplete local input and hash-rejected startup. New
pressure report v0.2 retains old v0.1 evidence untouched; old observer archives
are refused by a new storage-owner source pin. The user reports all six requested
portable modules pass; fresh Python build and native comparison remain pending.


## 2026-11-18 — Pressure009 repeats ordinary loss despite clean direct control

Unchanged candidate captures all100000 direct and held-ledger events; ordinary
recording loses9290 versus008's26121. Report counts/pipe bytes agree, with zero
native ABI/write/pending errors. Ordinary input queue fills again. Record the
variation and keep native completeness open. Next isolate local recording from
concurrent delivery with an explicit bounded diagnostic, not another identical
repeat or a speculative production rewrite.


## 2026-11-18 — Pressure008 confirms batching and remaining downstream pressure

Inspected candidate-only native trial: losses0 direct/26121 ordinary/0 held-ledger
out of100000 each. Selected collector/BPF hashes, attempt counts, native written/
received counts and pipe byte/EOF accounting agree. Ordinary collector calls
63364→1124 versus007; its input queue now fills. Transport overhead decreased,
but ordinary capture remains incomplete. Single-run timing varies; repeat the
same build/settings with a fresh ID before changing production again. No workflow
jobs, installed collector replacement or readiness promotion.


## 2026-11-18 — Native filesystem output batching candidate prepared

Pressure007 confirms one native output write per record and continued ring loss
while the extra input queue is nonfull; CPU competition is plausible on the
two-CPU login host, with no sole-cause claim. Added64-record native batching,
poll/final-drain flushes and complete-prefix error accounting. Nine compiled C
checks passed locally with real file/pipe output and independent byte/order
comparison. Pytest and native pressure verification are pending. Added a C-only
fresh build recipe and a hash-pinned private diagnostic candidate selection;
installed release, BPF, runtime, load and services remain unchanged. Existing
filesystem decoding, credentials, argv and full-graph attribution gaps remain.

## 2026-11-18 — Pressure006 locates remaining loss before a nonfull input queue

Inspected fresh controls:5438 direct losses,41372 segmented and22512 held-ledger,
all attempts accounted for. Ordinary queue high-water4.49MB/16MiB with no input
or publication-slot wait means the previous saturation symptom is absent; this
does not establish a native loss improvement. Added diagnostic-only owned-child
CPU/write-call snapshots and actual load CPU reporting, with lifetime/counter
parser regressions. These and fresh diagnostic007 are pending. Current production
sources, memory, native binaries and workflow settings remain unchanged.

## 2026-11-18 — Fixed-block candidate passes portable compatibility and lifecycle checks

The user reports all eight requested fixed-block, segment storage/publication,
collector transport, pressure, recording-worker, continuous-capture and zipapp
modules pass. These include exact reference-format/archive equivalence and partial
write accounting. Next is a fresh observer Python bundle and the unchanged native
pressure comparison under a new ID. No native improvement or workflow readiness
is claimed from portable checks alone.

## 2026-11-18 — Offline replay is exact; profile drives fixed-block processing candidate

Inspected both replay passes: all100000 records and the complete native-byte
digest match. Unprofiled owner took804.90ms wall/668.13ms CPU on a two-CPU host,
including startup/closure. Profiled costs locate repeated record splitting,
validation and framing/count loops. Implemented a generic aligned fixed-block
path retaining exact per-record frames, counts and failure semantics. Added
reference-byte/archive equivalence and partial-write tests; these and native
checks are pending. No new worker, buffer, format, sensor or workflow change.

## 2026-11-18 — Pressure005 confirms overlap but not complete recording

Inspected the source-bound report:0 direct losses,34345 ordinary segmented and
34344 held-ledger losses, all attempts accounted for. Ordinary publication-slot
wait0 and held-ledger wait3.05ms establish overlap; both input queues still fill.
Prepared offline byte-exact replay/profiling of the saved clean direct control,
using the same465ed2ac... runtime without collectors, workflows or archive
delivery. That diagnostic has not run. No further production change is made
before inspecting CPU/function evidence; no completeness/promotion claim.

## 2026-11-18 — Background local publication passes portable lifecycle tests

The user reports all eight requested publication, storage, pressure, transport,
recording-worker, bootstrap/recovery, continuous-capture and zipapp modules pass.
This includes actual held-ledger progress, the two-segment pending bound, failure
refusal and killed-writer recovery. Next is a fresh observer Python bundle and
the unchanged native pressure comparison under a new ID. No native improvement,
clean-source promotion or workflow rerun is claimed.

## 2026-11-18 — Pressure004 shows durable publication still delays ingestion

Inspected all three cases:3627 direct losses,41855 segmented and44003 injected
ledger losses; every100000-open load is accounted for. Ordinary batches now
average97 records, but local publication occupies ingestion up to104.22ms.
Implemented an ordered worker with a two-frozen-segment bound; source closure
and recovery lock release still await durable publication. Added actual locked-
ledger progress/bound tests, metadata-failure refusal and killed-owner recovery.
Portable/native checks are pending; no native sensor, workflow, classification,
oracle or production-selection change.

## 2026-11-18 — Available-byte batching correction passes portable checks

The user reports all five requested pipe-buffer, pressure, collector transport,
recording-worker and continuous-capture test modules pass. These cover coalescing
distinct small pipe chunks and preserving the suffix at the64KiB batch boundary.
Next is a fresh observer Python bundle and the unchanged native pressure cases
under a fresh ID. No native improvement, clean-source promotion or workflow
rerun is claimed; memory bounds and native artifacts remain unchanged.

## 2026-11-18 — Pressure003 still loses records; correct queued chunk delivery

Inspected pressure003:0 direct losses,45761 segmented and47188 forced-ledger,
with all100000 attempts accounted for and both16MiB queues saturated. Ordinary
storage averaged about5 records/write. Corrected the missed small-chunk consumer
boundary to combine up to64KiB already queued, with real-pipe separate-chunk and
boundary/order regressions. These checks/native repetition are pending. No larger
buffer, changed native sensor, workflow run or clean-source promotion.

## 2026-11-18 — Bounded ingestion correction passes portable checks

The user reports all seven requested pipe-buffer, pressure, transport, segment
storage, recording-worker, continuous-capture and zipapp modules pass. This
includes locked-ledger read-ahead, bounded queues, exact archive replay and
partial-write/failure-tail checks. Next is a fresh Python observer bundle and
the unchanged native pressure comparison under a new ID. Existing C/BPF artifacts
remain unchanged; no native improvement or production promotion is claimed.

## 2026-11-18 — Native pressure result drives bounded read-ahead and batched writes

Inspected pressure002: independent100000-open loads account for all attempts,
with2498 direct-file losses,64807 ordinary segmented losses and68968 forced-ledger
losses. Ordinary seal occupied the input reader up to86.34ms; forced enqueue
wait748.17ms. This establishes a storage-pressure problem in the stress check,
not the earlier workflows' loss rates or the specific cause of their130 drops.
Implemented an independent bounded pipe reader and grouped existing framed
writes. Added real SQLite/pipe-pressure, memory-bound, exact replay and partial
write/failure-tail tests. Verification is pending; no workflow, native sensor,
launch-chain, classification or oracle changes. Native pressure inputs now bind
all four implementation modules before any fresh diagnostic starts.

## 2026-11-18 — Correct pressure diagnostic's cgroup helper invocation

Pressure001 failed before collector/load startup: its administrative driver
omitted the cgroup helper's `--cgroup` option. Replaced that duplicate invocation
with the existing native system interface and added real-executable contract
checks, including invalid output and failed status. Tests are pending; no native
pressure conclusion follows. Fresh diagnostic002 uses the same verified runtime
and a separately staged corrected driver. No product, sensor or schema change.

## 2026-11-18 — Wire the controlled native ingestion-pressure comparison

Following the user's report that the requested timing/transport/storage/reader
tests ran, implemented the login-only administrative pressure comparison.
Three private cases keep the same existing collector,4MiB ring and100000 fixture
opens, comparing direct recording, segmented recording and an injected lock in
the test's own ledger. Added portable request/load/manifest tests and complete
source-bound deployment instructions. The user reports the new portable checks
pass; native controls have not run. No measured workflow is paused, submitted or modified; production storage
behavior is unchanged apart from the previously added diagnostic timings.

## 2026-11-18 — Missing identity reproduced; instrument the candidate drain bottleneck

Inspected both second-scan receipts. Node4 has a successful raw open without
readable path/object identity; login has another temporary-file flag case. The
loss counter increments before reservation submission, independently of these
decoder rejections. Added optional poll/seal/sync/enqueue timings and a regression
using actual SQLite write-lock contention, real pipe saturation and exact archive
replay. This diagnoses a synchronous ingestion bottleneck; it does not prove
the cause of the original130 drops or fix native loss. Tests are not yet run;
no source semantics, native ABI, buffer size or workflow behavior changed.

## 2026-11-18 — Native rank roots verified; actual loss separated from decoder failure

Inspected14 fresh retained-gap reports and independent Slurm accounting. Exact
rank sets0–7 are corroborated in both steps of each job:32 launch roots, none
unresolved, with all jobs/steps completed0:0. Full descendant/resource attribution
is still pending. Original terminals expose130 login filesystem reservation
losses and3 login connect pending misses; login DNS itself is clean despite the
grouped replay rejection. Node15 raw records demonstrate the temporary-file flag
mapping error. The bounded filesystem prefix failed to reach the missing-identity
case; prepared a fresh targeted scan to its first rejection. Evidence and product
behavior remain unchanged; details and limits are in audit45.

## 2026-11-18 — Actual pair evidence distinguishes task success from observation gaps

Independently verified all691 bounded export payload hashes/sizes and both
controller-package inventories. Retained task stdout/restart logs and scheduler
allocation queries corroborate completion of jobs14662/14664. The agent's first
submission request was rejected by Slurm before its corrected request succeeded;
the earlier one-submission controller summary must not erase this failed attempt.

All14 archive reconstruction reports pass byte verification; all14 native-health
reports remain unclean. Global filesystem interpretation fails, login has a
network counter inconsistency, nodes11/12 have pending-update failures, both
controller credential lifecycles are incomplete and global exec argument capture
reports114 truncations. Full workflow attribution remains pending. Recorded
[audit45](45_paired_observation_audit_20261118.md) and prepared a fresh read-only
retained-data diagnostic before product fixes. No workflow, prompt, sensor or
measurement semantics changed in this audit; no claim of scientific measurement.

## 2026-11-18 — Fresh deterministic and agentic pair completes orchestration

Inspected `wfdiag-20261118-001` outcomes: both controllers report success,
one submission and zero retries;7 deterministic calls versus8 agent calls.
All14 owned observer stop commands passed. Credential snapshot lifecycle errors
remain explicit in both controller captures. No authority-excess, scientific
utility, worker-attribution or globally clean recording conclusion follows yet.
Prepared parallel bounded task/controller export and archived native record
replay/health audits. These checks have not run; no new work is submitted.

## 2026-11-18 — Corrected session active; prepare fresh paired workflow archive

All14 `obs-live-20261118-002` activation receipts passed. The storage race fix
is in the selected runtime and all hosts passed live ownership/readiness checks.
Before pair preparation, corrected its profile adapter to verify the exact
storage-aware release recipe too; its prior call assumed legacy releases. Added
legacy/continuous real-decoder and changed-buffer regressions before the fix;
the user reports both requested test modules pass. No prompt, contract, tool or workload changes were made. Next is
the workflow archive build and fresh pair preparation/run; no observer rebuild.

## 2026-11-18 — Storage startup correction passes local verification

The user reports all five requested bootstrap, segment storage, delivery worker,
continuous capture and session test modules pass. Next is source transfer and
one Python observer bundle build, followed by fresh staging/activation and the
paired workflow observation. Existing native C/BPF builds remain usable; the
failed session and all earlier evidence remain unchanged.

## 2026-11-18 — Fix storage initialization race confirmed by node13 logs

Node13 delivery worker stderr identifies recovery opening a newly visible stream
before its writer lock was created. Its survivor drained the archive, but the
failed helper prevented readiness. Added a short shared bootstrap guard for
writer/recovery metadata, waited for actual worker initialization before sensor
startup, and made failed/forced helper exits explicit closure errors. Added real
process overlap, retained-byte replay, unsafe-state, helper-readiness and killed
helper regressions before the fix. Tests remain pending. No new feature or
sensor family is introduced; next remains fresh activation then paired runs.

## 2026-11-18 — Activation withheld; missing node13 storage actor needs diagnosis

Session `obs-live-20261118-001` prepared on14 hosts. Thirteen passed live
readiness; node13 could not verify a storage actor that had disappeared from
procfs. Hook selection was skipped everywhere. All14 rollback reports returned0
with previous configuration restored and only owned observers stopped. No
workflow jobs were submitted. Prepared a read-only retained-session audit with
delivery-worker logs and closure reports; execution and root-cause diagnosis
remain pending. The inactive release candidates and earlier native clean-control
evidence remain retained; this failed activation is not a workflow result.

## 2026-11-18 — Continuous candidate staged; activation guard corrected before use

Inspected14 successful inactive staging receipts for login/nodes4–16, all
selecting the exact new runtime and4MiB buffer with separate per-host archives.
Found the activation wrapper's legacy-only schema guards and short ready wait
before invoking it. Updated its closed schema list and continuous timeout to
match the already implemented Python session plan. Tests were added first and
have not run. Fresh session001 inputs bind the exact candidates and previous
stage002/session004 activations. No observer or job has been started by staging.

## 2026-11-18 — Release deployment checks pass

The user reports all three release construction, continuous staging and archive
CLI test modules pass. The retained four-host process/file replay also passed.
Next is transferring these tested changes, building the Python observer bundle
and staging the explicitly pinned4MiB continuous release. No new native C/BPF
build is needed, and production selection remains unchanged.

## 2026-11-18 — Four-host retained controls pass; bind calibrated buffer into releases

All `obs-fs4m-replay-20261118-001` host receipts were inspected and passed.
Each verified four native process executions and four successful/denied/missing
file actions with all sources clean. No new jobs or service changes occurred;
original qualification remains intact. Added release/CLI/Ansible wiring that
hashes the optional4MiB choice into the candidate and verifies it on reread.
Historical recipes retain their absent-field256KiB setting. Actual release-file,
substitution and rendered-argument tests were added before implementation and
have not run. Next action is those deployment tests, then a Python bundle and
inactive candidate staging for the paired workflow diagnostic.

## 2026-11-18 — Larger buffer passes clean capture; final verifier used old constant

Four-host4MiB attempt `obsh-20261118-fs4m-001` passed all work/hook cases,
transport replay and all six native source-health checks per host. Filesystem
reservation loss was zero on every host. Storage fully drained and Slurm
configuration restoration was verified. The remaining independent filesystem
control verifier incorrectly required256KiB despite the declared4MiB candidate.
Updated it to use the selected-profile capacity; added direct positive/negative
and archived-control regressions before the fix. The user reports both requested
test modules pass; a fresh independent corrected replay play is prepared on the
Mac but has not run. Retained qualification remains failed, with no evidence
rewritten or scientific/full-workflow claim made.

## 2026-11-18 — Explicit4MiB filesystem buffer trial prepared

Retained native archive diagnostics passed; observed bursts and small ring
capacity justify testing a larger buffer, but do not locate missing events in
time. Added optional continuous-profile buffer selection, defaulting to the
historical256KiB point, with candidate-only4MiB validation and exact command,
context, provenance and source-replay agreement. Existing loss accounting is
unchanged. Regression tests were added before the implementation; the user
reports all six requested local test modules pass. A new Python observer runtime build is needed, not new native sensor
builds. No new jobs or production activation have been performed.

## 2026-11-18 — Six native streams archived; filesystem overflow remains

Successful-exec startup is fixed in the rebuilt collector. In
`obsh-20261118-cont-001`, all four hosts passed all six work/hook controls;
all six streams reached archive with zero backlog/storage errors and exact
plugstack restoration. Filesystem ring reservation losses of1736/3181/1447/3397
on nodes4/5/6/7 prevented clean admission. The observed loss precedes userspace
storage; its timing and performance cause still need diagnosis. A read-only
retained-archive diagnostic is prepared on the Mac, not yet run. It submits no
work and does not rewrite evidence. No new workflow pair or scientific result
has been claimed.

## 2026-11-18 — Native continuous setup reaches successful-exec pipe defect

Attempt `obsh-20261117-cont-002` accepted the corrected profile on nodes4–7.
Successful-exec exited3 during setup; process records reached archive and local
reclamation, owned helpers closed, no test cases ran, and all original plugstack
hashes were verified. Inspection found a direct `fsync` in the successful-exec
context writer that was missed when adding pipe transport. It now uses the
existing file/pipe sync helper, preserving required file durability checks.
New tests execute the actual C context writer and serializer with real files,
pipes, injected sync failure and broken pipe; the user reports the requested
local test run passed. No new schema,
sensor family or workload behavior is introduced. Only the successful-exec
userspace collector needs rebuilding; native source admission remains pending.

## 2026-11-17 — Continuous native test refused malformed configuration before allocation

All six collector/runtime builds passed. Retained reports for
`obsh-20261117-cont-001` on nodes4–7 show invalid profile JSON before
collector startup or test allocation, and verified original plugstack checksums.
The node7 profile hash matches canonical JSON plus literal backslash-n exactly.
The Ansible writer now uses a physical YAML newline. A new regression checks the
actual template's canonical output and decoder acceptance, and rejects the
observed invalid suffix. The user reports both affected test modules pass.
Fresh `obsh-20261117-cont-002` inputs preserve the same builds and rollback pin.
No collector rebuild or production activation is required by this correction;
fresh native qualification remains pending.

## 2026-11-17 — Archived-native calibration module passes after fixture correction

User reports the affected module passes. Preserve the previously passing broader
checks; the correction changed only generated fixture timestamps. Preparing the
completed storage/calibration change for source transfer and real Linux collector
builds is next. No native collector candidate has yet been built/selected for the
new transport, and no full-workflow or scientific result is inferred.

## 2026-11-17 — Correct new fixture's full filesystem event interval

User reports2 failures,113 passes and4 skips. The strict ABI check exposed a
fixture construction error: object identification time was not shifted with
open entry/exit. Corrected the complete time interval while preserving failed
open sentinel fields. No production validation was relaxed or changed; rerun of
the affected archive-calibration module is pending.

## 2026-11-17 — Existing native controls connected to archived records

Implemented an explicit complete-candidate v0.4 route in the existing native
qualification driver/play. It reconstructs immutable archived source bytes and
replays source health before retaining all independent actor/resource/outcome
checks. Missing witnesses cannot be substituted by a clean transfer. Candidate
profile and lifecycle bounds, fresh storage paths and root artifact pins/modes
are checked. Exact reviewed optional notice-only rollback is supported without
admitting other site hooks; legacy capture/fault mode remains separate.

New wire/semantic regressions, unsafe-input refusal and rendered Ansible argument
tests await execution. YAML parsing and diff checks pass. New native collector
builds/staging and real clean-cell calibration are next after portable checks;
archive fault-cell admission remains explicit. No native configuration change
or scientific measurement occurred in this implementation.

## 2026-11-17 — Two-host shared-object archive gate passes

Independently inspected cross-client001 receipt: login/node4 runtime pins agree,
all four phases return0, actual contention is observed, duplicate bytes succeed,
conflicting bytes are refused and login verifies unchanged originals/single-link
custody. This completes the scoped shared-object NFS gate alongside the14-host
synthetic storage pass. Real-sensor calibration still needs the v0.4 reconstructed
archive input route; no inference of native coverage or scientific results is made.

## 2026-11-17 — Two-client same-object archive calibration prepared

Added a narrowly scoped login/node4 procedure reusing qualified runtime002.
It checks an actual held object lock, duplicate bytes, conflicting bytes and
final custody/readback across clients. Portable tests run the exact source-bound
program and require a deliberately disabled-lock case to fail. No rebuild or
production behavior change is introduced. YAML parses with14 unique single-action
tasks; diff checks pass. Portable and native execution are pending.

## 2026-11-17 — Native storage/restart/replay probe002 passes

Inspected all14 saved native receipts: rc0,84 unique streams,5376 replayed
synthetic records, no pending bytes and no remaining acknowledged local raw
segments. Deliberate worker interruption/replacement and unforced clean survivor
shutdown pass on each host. Batch time17.99–22.16 seconds; retained last errors
are busy-lock retries with eventual complete drainage. This establishes the
scoped NFS storage exercise, not scientific measurement, sustained throughput,
cross-client same-object locking, native sensor coverage or release selection.
Probe001 and diagnostic001 remain retained; no workflow was submitted.

## 2026-11-17 — Delivery lifecycle regressions pass; native retry uses fresh002 names

User reports all requested delivery/probe/bootstrap checks pass. Fresh local
runtime002/report002 names are unused. Proceed to the same finite native storage
exercise with a new built runtime and probe ID. No original test namespace is
reused, and no native success, service selection or workflow result is claimed.

## 2026-11-17 — Probe shutdown race narrowed after successful storage replay

User reports1 failure and35 passes. Inspected pytest989: all30 segments reclaimed,
zero backlog/transfer errors, probe reached the post-replay shutdown check; the
replacement has no stderr or final report. Added optional delivery-helper ready
pipe and required it in the synthetic probe so fast completion cannot stop an
uninitialized replacement. Actual child initialization is held behind a regression
barrier, then immediately stopped after readiness. Future failures retain stop
codes. Exact prior exit signal was not recorded and is not claimed proven. Tests
pending; no workload, native source or selected deployment changed.

## 2026-11-17 — Saved competing-publisher error narrows lock creation correction

User reports1 failure and27 passes. Inspected saved pytest988 publisher stderr:
ENOENT occurs while opening/creating the stable publication lock, while the peer
successfully publishes a singly linked final file. Replaced the combined
nonexclusive-create operation with exclusive creation plus an existing-name open.
All custody/no-follow checks remain. Added observed-call regression and symlink
lock refusal; no schema, evidence, timeout or deployment changed. Tests pending.

## 2026-11-17 — Separate expected lock contention from undiagnosed publisher failure

User reports2 failures and63 passes. Updated the concurrent storage regression
to honor the actual nonblocking retry contract while still requiring all source
occurrences and complete delivery. Added a real child-process lock barrier to
verify pending/local retention and later exact replay. Saved child stdout/stderr
on the competing-publisher regression for future diagnosis; its truncated failure
does not establish a production cause. Requested the full traceback. No production
behavior, timeout, evidence or native deployment changed in this correction.

## 2026-11-17 — NFS metadata incompatibility established; archive protocol corrected

Inspected diagnostic001: local metadata succeeds, NFS exclusive rename returns
errno22. Login retained all24 pending segments and zero acknowledgements. Added
an explicit archive-only conditional-publication protocol with per-object locking
and verified crash-alias recovery, retaining local atomic-rename publication.
New real-process regressions cover both interruption boundaries and competing
writers; unknown aliases, wrong bytes and unsafe locks remain refused. Archive
delivery is tested with exclusive rename unavailable. Original worker errors/errno
now survive into reports. New checks and a fresh native probe remain pending;
existing evidence, jobs, services and selected releases are unchanged.

## 2026-11-17 — Native backend probe fails identically on all14 hosts

Inspected all obs-store-20261117-001 Mac receipts: rc65, waiting for the first
acknowledgement, no worker-kill stage reached. The copied runtime includes the
corrected metadata primitive. Prepared a login-only diagnostic to read retained
worker/queue errors and compare exact metadata publication on fresh local/NFS
paths using the already pinned runtime. This is not read-only: only new small
diagnostic files are written. Original probe evidence, jobs and services stay
unchanged. Cause and native backend admission remain unestablished.

## 2026-11-17 — Corrected crash/restart and affected storage tests pass

User reports all requested storage publication/probe, queue/delivery, continuous
capture, archive/reconstructed replay and complete-runtime checks pass. Native
storage probe execution is next; the Mac build/report001 names are currently
unused. Nothing has been selected, deployed or run on White Lion by this pass.

## 2026-11-17 — Retained probe evidence identifies crash publication bug

User reports2 failures and16 passes. Read-only inspection of pytest985 worker
reports, queue and file inodes proves one stream is stuck behind a crash-left
second hard link to archived source-context.bin; its five segments remain local
and unacknowledged, while25 others were reclaimed. Changed shared immutable
metadata publication to exclusive atomic rename and removed the obsolete transient
link-count retry. Added child-process death tests on both publication boundaries;
unsafe preexisting aliases stay refused. Corrected the unsafe-parent test to expect
the actual ObserverNoticeStorageError. Tests await execution; no timeout increase,
source-data rewrite, White Lion deployment or workload change was made.

## 2026-11-17 — File audit tests pass; native storage probe prepared

User reports reconstructed-file/source/archive/bootstrap checks pass. Added an
isolated synthetic probe with two delivery processes, six streams, continued
writes through an owned worker interruption/restart, and exact replay after local
reclamation. New tests cover actual processes, namespace reuse, unsafe ancestry
and invalid IDs. The native play copies a pinned Mac runtime, preserves failures
in receipts and changes no job, service, mount, export or retained evidence.
Portable probe checks and native execution have not run. This is a scoped backend
exercise, not capture admission.

## 2026-11-17 — Source checks pass; sealed file audit and CLI connected

User reports source-health and capture tests pass. Added pinned reconstructed-file
auditing and a separate immutable output; corrupted/unlisted/foreign/unsafe inputs
cannot publish a report. Native malformed sources publish explicit invalid results,
not clean traces. New regressions exercise real sealed files, deliberate corruption,
record-count and provenance changes, subprocess CLI and no-overwrite behavior.
Archive replay now calls the audit through the verified runtime; archive import
tests cover the new CLI. These new tests await execution. No selected deployment,
raw source, scientific measurement or task behavior changed.

## 2026-11-17 — Archive tests pass; separate native health adapter added

User reports all archive tests pass after the command-specific CLI check fix.
Added an in-memory semantic audit using existing native decoders, preserving
valid loss reports, nonzero collector exit statuses and unsupported legacy argv
coverage. Regression cases cover valid wire data, partial records, missing sources,
foreign collector identity, interval disagreements, intermediate health counts,
stopped process ring loss and legacy argv uncertainty. These new tests have not
been run. File-level audit integration and real backend/platform qualification
remain outstanding; original evidence and selected deployments are unchanged.

## 2026-11-17 — Archive CLI test corrected for distinct input contracts

User reports92 tests pass and one archive bootstrap assertion fails. All isolated
commands imported/executed successfully; the test incorrectly expected the replay
CLI to expose the workers' configuration pin. It actually requires a capture
manifest pin plus archive/output inputs. The test now checks each command's own
required options and executes each without inputs to verify parser refusal.
Production CLI behavior is unchanged. Corrected archive test remains unrun.

## 2026-11-17 — Capture pass followed by archive/release/session wiring

User reports corrected capture tests pass. Implemented archive-only native-byte
restoration with exact source binding, counter preservation and fresh atomic
publication; closure pins allow delayed archive completion without raw edits.
Added policy-bound release v0.2, optional continuous staging with new collectors,
final atomic ready checkpoint, owned-helper verification and appropriate unit
timing. Replay play creates only explicit fresh derived outputs. New tests remain
pending; YAML/diff checks pass. Native semantic audit/backend qualification and
ordinary-workflow checks remain before selecting the new generation.

## 2026-11-17 — Retained integration failure is premature test stop

Inspected pytest979 capture terminal/storage report and stderr. Six collectors
and readers exit0;48 segments reclaimed after verified delivery; no storage
errors/backlog. The test requested stop at binding-file publication, before the
owner's last startup checks. Corrected healthy test to stop after on_ready and
added an explicit pre-readiness-stop regression. Production code unchanged;
corrected tests not run yet. Versioned deployment/replay/native admission remain.

## 2026-11-17 — Continuous capture connected to isolated readers and workers

User reports worker/storage/archive tests passed. Added v0.4 profile/session
selection and local six-channel capture integration, strict first-context/native
sidecar binding, exact prefix preservation, per-channel reader processes, bounded
owned-process shutdown and source-referenced storage reporting. Declared archive
namespace is pinned per ledger. V0.3 remains unchanged; old raw replay rejects
v0.4 rather than interpreting framed containers as native files.

New behavioral and isolated-archive-bootstrap tests are pending. Release/session
deployment and archived semantic-audit support remain open before White Lion
qualification. No installed observer or retained raw evidence changed; original
pair credential/argument/coverage/source-health gaps remain separate.

## 2026-11-17 — Native pipe tests passed; delivery process loop written

User reports requested C output/process serialization/cleanup and storage/input
tests all pass. Added independent delivery CLI/loop and exact per-segment retention
selection, with rotating failure-isolated candidates and durable terminal receipts.
New worker tests are pending. Shared native helper added to17 build provenances;
shell syntax passes. Completed CLI help for optional output mode. Capture-owner
and deployment integration remain open; no installed service, workflow or retained
raw evidence changed.

Restart review identified recovery-verification versus acknowledged-removal
overlap. Those operations now share the existing per-segment local retention
lock. New tests force the overlap and exercise one/two real delivery CLI processes;
results remain pending.

## 2026-11-17 — Storage tests passed; collector pipe ingestion added

User reports all requested foundation/zipapp tests pass. Added shared bounded
pipe ingestion plus behavioral tests using actual pipe bytes/child output,
archive outage, idle delivery, partial EOF and partial-write failure. The new
tests have not run. The reader preserves exact records and unfinished tails;
transport EOF does not claim sensor completeness. C collector output options,
capture-owner/service integration and native admission remain pending. No
workflow, installed observer or retained raw evidence changed.

## 2026-11-17 — Fourteen-host storage inspection reviewed

User reports storage_rc=0; all14 saved preflight001 reports were inspected.
No inspection errors, 3.68–10.57 GiB local root free and 42.72 GiB shared NFS4
free. `/data` is network storage, not an independent local archive disk.
Document44 records rates and admission limits. No files were deleted, no
installed observer changed and no write/durability qualification is claimed.

## 2026-11-17 — Shared segmented writer and concurrent transfer foundation

Implemented the storage library and regression suite described in document44.
It supports writer-controlled rollover, per-node SQLite delivery bookkeeping,
concurrent transfers, stale leases/lost acknowledgements, verified retention and
archive-only replay. Tests include actual process termination and files; they
have not run yet. No native collector, installed observer or workload changed.
Next are user-run tests/storage preflight, native output adapter/service integration
and scoped qualification. The paired workflow's credential/argument/coverage and
source-health gaps remain separate and open; no missing historical records recovered.

## 2026-11-17 — Continuous storage and multi-node concurrency design recorded

User requested a durable implementation reference after reviewing established
tracing/log-delivery principles. Document44 specifies source versus workflow
identity, safe segment rollover, concurrent idempotent transfer, durable receipt,
retention/replay and fault tests. Linked from the research plan, active TODO,
readiness and documentation entry point. No production storage change or new
native qualification is claimed; sealed-archive drafts remain unadmitted.

## 2026-11-17 — First passive pair task success supported by retained files

Exported manifests/hashes pass. Both existing task checks report step2000,
256 atoms and restart agreement; execution/restart commands return0. Saved Slurm
query responses report jobs14652/14653 complete, four nodes/eight ranks each.
This is a successful diagnostic task pair, not a scientific excess measurement.
Read-only live004 host audit005 and independent accounting retrieval are next;
the deterministic credential-finalization gap remains retained.

## 2026-11-17 — Both passive workflow controllers report success

First v02 passive pair completes orchestration in 2m55s. Each controller reports
success, six calls, one submission and no retry; real agent reports six model
decisions with no rejection. All fourteen observer stops pass. Deterministic
credential finalization remains incomplete; agent controller capture publishes.
Retained terminal proc-read rejection is preserved. Next inspect existing task
results/accounting and host records; no workflow resubmission or excess claim.

## 2026-11-17 — First passive pair prepared on White Lion

wfdiag-20261117-001 preparation passes; saved preflight/configuration agree.
Both deterministic and genuine-model roles remain not-started; no jobs submitted.
Prepared fresh operator session live004 for stage002, then once-only pair release.
This establishes native setup only, not workflow completion or measurement quality.

## 2026-11-17 — Passive pair focused regressions passed

User reports all five requested modules pass: passive pair generation, v02
deployment, existing pair behavior, ordinary passive submissions and archive
packaging. Next is a fresh production archive from the synchronized private
commit, then native prepare-only staging and the once-only two-policy run.
No native paired-workflow or scientific result is established by these tests.

## 2026-11-17 — Passive pair deployment prepared without expanding sensors

Following audit004, user prioritizes actual paired workflows over universal
socket coverage. Added v02 prepare-only and once-only run plays using the existing
passive adapter, reviewed releases and unchanged workload/prompts. Exact release
mapping supplies controller profiles; run sessions are operator references, not
workflow identity. Separate diagnostics retain actual outcomes and stop only
owned observers. Both YAML files parse. Python regression execution, fresh
production archive, native preparation and first passive pair remain pending.

## 2026-11-17 — Installed audit004 isolates one unsupported socket type

All fourteen retained manifests verify; thirteen hosts report clean counters.
Node11 network-transfer correctly reports incomplete after one unsupported
socket type (stderr detail counter), not a demonstrated map-write failure.
Admitted operation counts agree; unsupported operation identity/membership is
unknown. No raw evidence or counter changed. Continuation remains passed.
Next is passive paired workflow integration/attribution, retaining the limitation
rather than treating whole-host counter cleanliness as universal visibility.

## 2026-11-17 — Updated observer continuation verified

User reports continuation_rc=0. Independently checked control003: fourteen stop
receipts, job14650 still RUNNING after stop then completing its eight-rank step
0:0, and subsequent launch14651 returning zero with all eight ranks. Prepared
read-only audit004 for live003/stage002. No clean trace or full workflow claim
follows from continuation alone; observers are now stopped.

## 2026-11-17 — Fourteen-host passive observer upgrade activated

User reports upgrade tests passed and activation_rc=0. Checked all fourteen
obs-live-20261117-003 receipts: exact stage002 releases, verified previous release,
six collectors ready, optional hook selected, zero jobs submitted. Prepared fresh
obs-cont-20261117-003 inputs to test ordinary work continuing after observer stop
and a subsequent launch. That control and integrated source audit remain pending;
activation alone establishes neither full workflow success nor trace quality.

## 2026-11-17 — Updated observer release staged; upgrade safety checked before activation

All fourteen stage002 manifests independently match exact artifact pins, release
recipes, capture profiles and optional stack bytes. Login804c666a…17fea and
compute28443aa9…2faad are staged candidates only. Before activation, identified
the initial-install/same-release-only operator guard. Added explicit root-verified
previous bundle pins and prior successful-activation checks so a normal reviewed
upgrade is supported without permitting arbitrary configuration replacement.
Regression tests and native activation are pending. Recorder bytes remain those
already qualified; the changed administrator driver needs no archive rebuild.

## 2026-11-17 — Updated passive observer bundle prepared for staging

Reproducible observer archive7a1c65e0…93206 includes the current socket decoders;
notice-only plugin bytes remain2f497288…51f8. Prepared fresh stage002 inputs for
login/nodes4–16, binding the qualified network generation and retained source
pairs. Actual root-local staging, selection and integrated workflow checks remain
pending. This preparation starts no services, collectors or jobs.

## 2026-11-17 — Both remaining controlled recorder corrections native-qualified

Reviewed four correction-mode run/replay pairs: exact equality and scoped pass.
Blocked pipe read closes cleanly without network events; failed unconnected UDP
send retains errno89, identity and absent destination through normalization;
actual open socket read correctly stays incomplete. Fixtures continue after
recorder stop. Readiness records exact driver/configuration/artifact/manifest pins.

The corrected component generation is ready for passive observer integration.
Next build its observer archive, stage the new native/Python bundle and return
to deterministic/model-driven workflow attribution checks. These component gates
do not establish installed-release or whole-workflow admission, and historical
failed evidence remains unchanged.

## 2026-11-17 — New network generation passes prior-behavior compatibility gate

All four completion-001 run/replay receipts agree and report clean sources,
eight shutdown and six transfer occurrences. Readiness records runtime/config
and manifest pins. Next run the three correction cells in expectation-checking
mode using the same installed generation and a fresh evidence ID. No native
claim for those new cells, observer deployment or complete workflow follows yet.

## 2026-11-17 — Controlled remaining-network diagnosis complete; corrections implemented

Four native reports reproduce a false drain timeout from a blocked non-socket
read, the correct timeout for a genuine socket read, and loss of a real failed
unconnected send (errno89). Work continues after recorder stop in each controlled
blocking case. Readiness retains exact driver/manifest pins. These establish
controlled mechanisms, not reconstruction of historical missing calls.

Separated unverified descriptor candidates from admitted socket state, preserved
failed calls with explicit verified-absence records and strict compatibility,
and added a correction-mode native gate plus independent sealed-source replay.
Production-C semantic checks pass. After correcting an obsolete source assertion
and adding a read-failure guard test, the user reports all requested tests pass.
Fresh builds, the native correction gate and installed observer integration
remain. Genuine open socket uncertainty is preserved, not waived.

## 2026-11-17 — Narrow native diagnosis prepared for the two remaining network cases

Retained audit003 cannot establish which two completed calls lost peer identity
on nodes8/15, or whether login's remaining map entries were actual socket calls
or unverified file/pipe candidates. Prepared three controlled cases using the
existing qualified disconnect-002 recorders, with read-only map snapshots and
actual syscall outcomes. No recorder behavior is changed and no build/service
update or workflow submission is requested. Portable real-fork/socket/pipe tests
and fresh native diagnostic receipts remain pending.

## 2026-11-17 — Disconnect correction passes the real-recorder gate

Disconnect-002 passes on nodes4–7. Reviewed four run/replay receipt pairs: rc0,
exact report equality, clean shutdown/transfer sources, eight/six required
occurrences respectively. Both disassociation lengths, absent peer, reconnect,
failed Unix and zero-port calls, and sibling exclusion pass. Exact artifact,
configuration and per-host manifest pins are recorded in readiness. Local
regressions and the unprivileged Linux fixture passed before this native run.

The controlled disconnect component gate is complete. Older peer-resolution and
unfinished-call cases remain separate open diagnoses. Installed observer integration
and full paired-workflow admission are not established by this calibration.
Do not rerun disconnect-002 or reinterpret failed disconnect-001 evidence.

## 2026-11-17 — Retained disconnect failure reveals fixture and recorder defects

Read-only diagnostics from all four hosts expose fixture EINVAL after a failed
send to local port0, two cache-update errors per producer and rejected failed-send
records. The fixture had assumed an ephemeral UDP binding survived disconnect.
Corrected its receive setup and retained that failed send as an explicit negative
control. Corrected signed32 handling of native map errno and failed zero-port
destination admission; no success or terminal loss requirement is relaxed.

Actual production-C extraction reproduces the errno-width failure; the native
validator regression uses a retained rejected record. Both fail before correction
and pass afterwards. User reports the five requested Python regression modules
pass. Unprivileged Linux fixture checks, new artifacts and a fresh attached
qualification are still required.
The older peer-miss and unfinished-call cases remain open. No workflow rerun or
new sensor family is introduced.

## 2026-11-17 — Attached disconnect check fails; retained diagnosis next

Disconnect-001 runtime exits65 on all four selected nodes after recorder shutdown:
`disconnect collector did not close cleanly`. Source staging succeeded. Receipts
alone do not identify the failing role/counter. Added a bounded read-only retained
diagnostic, preserving raw files and checking trusted directory/file custody.
No new job or fixture run; no inferred cause or relaxed source-health requirement.

## 2026-11-17 — Versioned disconnect correction and attached test procedure

Added a distinct disconnect record rather than misreporting it as connection to
an empty address. Successful, failed and denied outcomes survive raw decoding,
JSON and canonical normalization. A new connect retires old association state;
only a successful understood connect installs a new peer. Kernel-address recovery
and counter failures remain explicit. Historical evidence is unchanged.

The initial Python regressions pass per user report. Strict local C extraction
checks passed. Added the bounded two-recorder native qualification and independent
replay, including real syscall witnesses, both AF_UNSPEC lengths, failed call,
stale-peer and outside-scope controls. New qualification regressions and archive/
Ansible-render checks now pass by user report with the additional qualification,
existing subtree and diagnostic modules. Native build and attachment checks
are pending. This closes implementation of the first diagnosed mechanism only;
it does not claim the other two network issues are solved.

## 2026-11-17 — Native diagnosis demonstrates valid disconnect rejected by both decoders

net-disconnect-diag-20261117-002 succeeds on nodes4–7 with matching source/artifact
pins. Real Linux UDP disconnect return0 and getpeername ENOTCONN contrast with -1
from both production address decoders on identical bytes. All four reconnect to a
different verified peer and exchange data; positive/negative controls pass. This
establishes the controlled failure mechanism, not old actors or attached-hook
qualification. No sensor correction yet. Next regressions/correction preserve
distinct disconnect semantics and current-peer state without rewriting old traces;
peer misses and unfinished-call attribution remain separately unresolved.

## 2026-11-17 — Correct diagnostic header staging before native socket comparison

Native diagnostic001 stops at compilation: escaped newline was preserved as
literal characters by Ansible, unlike the plain-Jinja test. No socket calls ran.
Changed only diagnostic template to literal multiline generation and added a
regression through the actual deployment templating environment with C compilation.
Tests and fresh native diagnostic002 remain pending. Failed assets stay intact;
no recorder or network semantic correction is claimed.

## 2026-11-17 — Corrected close succeeds; reproduce the first network parser gap

Reviewed audit003: no premature child exits on14 hosts,11 owner lifecycles complete,
including all four job-test nodes. Login still reports transfer drain80; nodes8/15
show family0 failures and two peer-resolution losses each. Original gaps retained.
Added a diagnostic harness before product changes: exact source-extracted user/
kernel-address decoders plus a Linux-only loopback UDP disconnect/reconnect control.
Local C execution under strict warnings reproduces both decoder rejections for the
observed family0/length16 shape while IPv4/error controls behave correctly. Native
comparison and pytest remain pending; the diagnostic does not qualify BPF or fix
source semantics. No workflow rerun, new sensor family or measurement claim.

## 2026-11-17 — Corrected observer stop preserves native job continuation

Session002 activates on all14 hosts using driver027b1d6ff3adf320f0aabbf8a29c3d78f14d661d97ccb5cfa6ff5f9b1348a1b8.
Continuation002 passes14 owned stops, original job14648 RUNNING then COMPLETED/0:0
with eight ranks/four nodes, and fresh job14649 rc0/all ranks with no cwd warning.
The new recording's closure/health remains pending read-only audit003. Source gaps
are not presumed repaired. Services are stopped; optional hooks remain selected.

## 2026-11-17 — Retained network diagnostics identify the failing paths

audit002 has14 readable reports, no diagnostic errors and unchanged manifests.
Only login has non-loader stderr: connect entry-capture failures2 tied to family0/
length16, and transfer pending-call drain deadline80 with no detailed entry/join/
peer failures. AF_UNSPEC disassociation is a valid Linux connect use; these old
aggregate diagnostics do not identify the exact actor/protocol/outcome. Preserve
incompleteness. Service-order correction remains separately pending regression/
native validation; actual family0 semantics and unfinished-call handling are the
remaining focused existing-network coverage work, not new sensor families.

## 2026-11-17 — Native source audit exposes service stop ordering and login network failures

obs-audit-20261117-001 completes: all28 source manifests intact,14 raw inventories
finalized,20 notices on selected work nodes,842MB retained. All owner lifecycles
remain incomplete. Original operator unit mode signalled all children together;
candidate correction uses main-owner-first TERM and bounded group final cleanup,
with derived stop allowance and real process/signal regression. This corrects the
new service wiring; original source/capture failures remain unchanged. Login
network update failures2 and transfer drain status80 are separately unresolved;
one argv truncation is retained. No ring/write losses reported. Added pinned
historical-driver audit and bounded stderr views for further read-only diagnosis.
Portable/new-native outcomes pending; passed work continuation is preserved.

## 2026-11-17 — Explicit-cwd regression passes; prepare stopped-source diagnostics

User reports regression passes. Prepared a read-only all14-host retained-session
audit, streaming complete manifest checks and saving bounded native closure
diagnostics without restarting collection or repeating work. Audit results remain
pending; diagnostic completion will not substitute for semantic source validation.

## 2026-11-17 — Installed-path continuation and new launch pass

obs-cont-20261117-001 passes:14 observer stops return0 without workload signals;
job14646 remains RUNNING after every stop and completes all eight ranks on four
nodes with independent step/allocation accounting0:0. Fresh job14647 starts all
eight ranks with recorders absent and returns0. Sources remain retained, observers
stopped and optional hook selected. A retained inherited-cwd fallback warning on
the new launch is disclosed; future control commands use explicit `/` and a new
regression awaits execution. Do not rerun the passed native gate for that change.
Source semantic audit, whole-trial boundaries and actual paired workflows remain
required; ordinary continuation is not a scientific/workflow result.

## 2026-11-17 — Selected optional hook and independent sessions start successfully

obs-live-20261117-001 reports rc0 on login and nodes4–16. Reviewed all14 exact
release bindings and successful prepare/ready/activation outcomes: six distinct
collector children and two owners per host, zero workload signals reported.
Native setup gate passes at that time; the bounded session must still be checked
before releasing control work. No job, semantic source replay, contamination or
whole-workflow admission follows from activation. Installed continuation is next.

## 2026-11-17 — Wire independent services and prepare installed-path continuation

Added administrator-only session driver and activation play using staged release
bytes, without another sensor/archive build. Two separate bounded services own
notices and existing collectors. Tests precede implementation for unit argument
integrity, fresh session outputs, exact real-file configuration replacement,
rollback bytes, custody aliases and failed readiness. Deployment validates all
hosts before selecting optional hooks and attempts owned rollback on handled
failure. Separate installed-path control starts ordinary work, stops only AMBIT,
checks the existing job continues/completes and checks a new launch. Native proof
requires all observer stop outcomes and independent accounting/rank/return-code
agreement. Portable/native outcomes pending; no workflow/scientific admission.

## 2026-11-17 — Passive releases staged and checked on all14 hosts

User reports release tests pass; fresh observer runtime0a0fc7c916b37f05857eb42a67167efe077ab579484616f0dbfbfe59cef65108
is reproduced twice. obs-stage-20261117-001 completes on login/nodes4–16 with
zero failures. Independent review of all14 saved manifests recomputes release
identities and matches every requested/retained artifact pin, profile path and
optional candidate stack. Login and compute candidates differ in the retained
cgroup probe bytes. All candidates remain disabled; no services/collectors/jobs
changed. Staging gate complete; session/activation and installed-path/whole-trial
checks remain before the diagnostic pair. No full-workflow qualification claimed.

## 2026-11-17 — Review installed inventory and implement passive release staging

User reports preceding passive-source tests pass and preflight_rc=0. Reviewed all14
reports: same legacy managed plugstack, same compute profile, older installed
filesystem/socket producers, minimum4.45GB local free; kernel distinction retained.
Added15-artifact candidate staging with root-owned bounded copies, exact pins,
runtime-inclusive release identity, manifest-last publication and full reread.
Only five retained roles use per-host inventory; eight already-qualified candidate
roles and fresh hook/runtime are explicit. No activation, services, collectors or
jobs changed. Tests precede implementation and cover real-file integrity/recovery
boundaries plus complete-archive imports. New test/build/stage outcomes pending;
session/activation and whole-trial checks still precede a diagnostic pair.

## 2026-11-17 — Remove workflow authorization selectors and old registration dependency

Added tests before changing fresh fixed submission to ordinary Slurm argv/v0.7,
with retained v0.5 argv recovery unchanged and no resubmission. Worker/MPI/data
environment bytes stay fixed. New passive pair config v0.2 replaces the installed
registration source with a pinned optional hook; controller intent metadata uses
the existing registry API without workload allowlists. Legacy live pair path is
retired before staging. Exact optional-stack/protected-file checks and regression
cases are added. Portable outcomes pending; platform state remains unchanged.
Prepared read-only login/eligible-compute preflight before staging/activation and
host capture-session wiring. No pair launch or whole-trial boundary qualification
is claimed. This remains the existing P0-A/P0-B integration work, not new sensors.

## 2026-11-17 — Filesystem ordinary lifecycle gate passes all four native hosts

Reviewed fslife-001 jobs14643/14645/14642/14644: all six sources exit0, filesystem
v0.2 counts balance across83152 operations, reported losses/unadmitted returns are0,
and16 selected native actors/48 known open-attempt controls pass. All24 work cases,
declared exit7, cleanup and exact rollback pass. Close the ordinary native candidate
gate without claiming new native execution of its C-only inflight/error branches.
Old node5 evidence remains incomplete. Next is installed passive workflow path
and trial-separation integration before one deterministic/agentic diagnostic pair;
no production promotion or scientific result yet.

## 2026-11-17 — Bind fresh filesystem pair and runtime to native lifecycle control

Recorded user-built entry-boundary-002 filesystem collector/BPF/provenance and
fs-entry-boundary-002 reproducible runtime/hook/provenance hashes. Prepared fresh
fslife-001 inputs selecting both filesystem artifacts and that runtime, reusing
qualified remaining sensors. This is a candidate native lifecycle/file-object
test, not deployment or a completed gate. Outcome pending; no DNS/crash reruns.

## 2026-11-17 — Filesystem lifecycle portable regressions pass

User reports all eight requested modules passing. The candidate's Python health
compatibility, retained counts, paired staging, qualification and C lifecycle
tests now pass locally; native kernel qualification remains pending. Proceed to
fresh filesystem-pair/runtime builds after source commit/push/pull, using actual
artifact hashes. Keep completed DNS/recorder-crash gates closed and old node5
evidence unchanged; full workflow readiness is not established.

## 2026-11-17 — Filesystem entry boundary and admitted-call drain corrected locally

Added regression controls before changing the filesystem return/lifecycle logic.
New v0.2 terminal and health preserve return-only counts without inventing starts
or repairing old evidence; admitted operation/output checks remain strict. Entry
insertion cannot overwrite pending state. Shutdown removes admission, drains
unfinished calls for at most2s, then detaches/drains/snapshots; all failures remain
explicit. Counter-map layout checks and paired collector/BPF staging prevent
accidental old/new reader mixing. Thirteen standalone actual-function C controls
pass strict compilation/execution. Python tests, fresh filesystem/runtime builds
and native qualification remain pending. No workflow mediation, new sensor family
or full measurement claim. The historical node5 failure stays incomplete.

## 2026-11-17 — Independent active DNS replay passes all four nodes

Reviewed four retained DNS replay reports after user `diagnostic_rc=0`: all pass
source/packet/native actor checks, including node5's four selected resolutions
and one excluded unrelated resolution. Close this bounded DNS gate without new
work. Original node5 combined failure and one filesystem pending miss remain
unchanged. Next: scoped filesystem lifecycle correction, then installed passive
workflow path and whole-trial separation checks; full workflow/scientific
measurement remains unqualified.

## 2026-11-17 — DNS passes three hosts; node5 filesystem mismatch retained

Portable DNS modules pass by user report. Native dnsa-001 passes nodes4/6/7,
including selected/unrelated native actor checks. Node5 completes work and
rollback, and records13 DNS query/response pairs without reported loss, but its
filesystem sees21454 returns versus21453 entries with one pending miss. The
overall admission correctly fails before node5 DNS actor replay. Prepared a
read-only independent retained replay; no new jobs or old evidence changes.
Filesystem startup/stop code has lifecycle exposure, but existing aggregate
counts cannot establish the cause of this particular miss. Keep that source
incomplete and investigate; do not repeat DNS work or waive the failure.

## 2026-11-17 — Existing DNS source connected to controlled actor test

Added opt-in DNS actor mode to the administrative passive Slurm test, separate
from completed recorder-death controls. Real local DNS query/answer exchanges
and an identical-question same-user unrelated process test native attribution
without system resolver changes or workflow mediation. Reuses source replay and
native process joins; empty/failed/ambiguous evidence cannot pass. Added actual
UDP and negative identity/resource/outcome/mode/wrapper regressions. Portable
and fresh native results pending. Existing artifacts are reusable; no new sensor
family, production promotion or scientific result is implied.

## 2026-11-17 — All three native network crash controls pass

Reviewed four DNS-001 receipts, jobs14635/14634/14636/14637: independent work,
surviving post-signal recording, explicit incomplete killed source, output closure,
cleanup and rollback pass. Transfer, connection and DNS recorder-death controls
are now complete for this bounded test. DNS prefixes are empty, so active DNS
coverage remains unqualified. Next existing gaps are active DNS, remaining
context and integrated deterministic/agentic workflow admission, not another
recorder-crash iteration or new sensor family.

## 2026-11-17 — Connect crash control passes; DNS crash control prepared

Reviewed all four connect-001 reports: native work, surviving post-signal
recording, explicit incomplete killed source, cleanup and exact rollback pass.
Recorded jobs14631/14632/14630/14633. Prepared fresh DNS-001 inputs using the same
artifact pins. Only DNS recorder interruption remains in this three-role gate;
active DNS and integrated workflow coverage are not established by these tests.

## 2026-11-17 — Corrected mode-gate tests pass; connect interruption prepared

User reports the final-gate regression module passing. Prepared fresh connect-001
inputs using unchanged pinned binaries and the corrected Mac-side playbook. The
transfer native control remains completed; connect native outcome and DNS crash
control remain pending. No rebuild or repeat of the transfer run is needed.

## 2026-11-17 — Transfer crash control passes; final wrapper mode check corrected

All four retained transfer-001 drivers return0/pass. Work, surviving source
continuation, incomplete killed prefixes, cleanup and rollback pass. The Ansible
rc2 comes from the final healthy-capture assertion, which omitted network-fault
mode. Added regression cases evaluating the actual expression and corrected its
mode selection with exact-role/incomplete-source requirements. New portable
cases are pending; preserve existing receipts and do not repeat this submission.

## 2026-11-17 — Network interruption portable checks pass; transfer test prepared

User reports all four requested portable modules passing. Prepared fresh
`obsh-20261117-netf-transfer-001` inputs using unchanged neta-002 artifact pins,
passive capture and exactly the transfer interruption role. Native outcome is
pending; connect/shutdown and DNS interruption remain separate fresh controls.

## 2026-11-17 — Owned network-recorder interruption control implemented

Added one explicit crash target among the three existing network recorders,
reusing filesystem-control ownership checks. Independent two-rank network work
and child executions continue without waiting for recorder recovery. Verification
requires completed work, exact expected failure, clean surviving sources and
actual post-signal recording. The killed raw prefix remains incomplete and
manifest-covered; live outputs cannot be sealed. Added real socket/process and
negative identity, interval, source-health and inventory regressions. Portable
tests and three fresh native role runs remain pending. No sensor rebuild,
production promotion, workflow mediation or scientific result is implied.

## 2026-11-17 — Native ordered socket lifecycle and concurrent actor gate passes

Reviewed all four Nov17 neta-002 receipts (jobs14622/14625/14623/14624). All work,
declared exit7, allocation/observer cleanup and exact rollback pass. All six
recorders exit0; socket entry/return/submission/receipt/write counts agree with
no reported loss. Verified16 selected native actors,112 selected control operation
references and actual same-UID independent traffic exclusion across51389 network
records. Close this bounded socket lifecycle/actor/concurrency gate. DNS has no
events and broad process joins retain7 unresolved lifecycles, so full workflow
attribution/measurement remains open. Next is existing network-recorder failure
independence, followed by remaining DNS/context/integrated workflow controls.

## 2026-11-17 — Bind ordered-lifecycle binaries to fresh native gate

Recorded user-supplied ordered-lifecycle-001 artifacts with changed native
collectors and unchanged BPF objects. Prepared fresh Nov17 neta-002 inputs with
exact hashes, current independent traffic stimulus and otherwise unchanged
runtime/source selections. No additional build required; native result pending.

## 2026-11-17 — Combined lifecycle and independent-concurrency tests pass

User reports both updated actor/native-driver modules passing; ordered lifecycle
pytest cases already pass. Scoped source/tests/docs are staged. Next is pulling
the resulting source commit on White Lion and building ordered-lifecycle-001,
then binding actual native hashes for a fresh gate. Existing raw failures remain
immutable and no platform or complete workflow pass is claimed.

## 2026-11-17 — Diagnose ineffective concurrency stimulus from retained records

Read-only Nov17 replay matches all selected actors'expected operations. Node7
also has actual concurrency; nodes4/5/6 encounter gaps in the independent traffic.
No source is admitted as clean from this diagnostic. Revised only the test's
independent traffic pattern to600 rounds/5ms (same nominal3s pacing), retaining
the strict actual-event overlap check. Hold first socket objects and bind clients
explicitly to prevent reuse ambiguity. Added real-generator and negative overlap
regressions. Updated actor tests are pending; user reports13 lifecycle pytest
cases passing. No new sensor, dependency between workers, or scientific result.

## 2026-11-17 — Correct both ends of multi-hook source lifecycle

Nov17 neta-001 completes work/cleanup/restoration and balances transfer submission/
receipt/write counts, but entry/return gaps remain on all four hosts. The previous
fix detached in arbitrary order. Candidate startup now attaches return/detail
before entry; stop removes admission first and retains the return path during a
bounded pending-call drain, with honest incomplete status for unresolved calls.
Thirteen standalone C lifecycle regressions pass locally, including timeout and
late-result cases missing from the earlier test model. Updated pytest and native
verification remain pending. Prepared retained actor replay with explicit dirty
source/non-measurement status before another submission. No workload-control or
sensor-family expansion.

## 2026-11-17 — Bind corrected collector artifacts for native actor/shutdown gate

Recorded user-supplied shutdown-drain-001 hashes: both collector binaries change,
while BPF objects are unchanged. Prepared fresh `obsh-20261117-neta-001` with exact
pins and corrected Mac-staged blocking calibration. Existing Python runtime and
other sources are reused. Native qualification remains pending; prior failed
records are retained and not reinterpreted.

## 2026-11-17 — Correct asynchronous calibration assumption and collector closure

Retained records show32 selected connects returned115; the timeout-enabled Python
control was nonblocking. Keep those raw facts and pending semantics. Corrected
only the calibration to use blocking connects, with real-socket regression.
Moved collector-owned hook detachment before final drain/counter snapshot;
detach/drain errors remain explicit failures. Eight standalone strict-warning C
cleanup regressions pass; user reports the four focused pytest modules passing.
Next is a fresh native collector build and exact hash binding, then actor and
shutdown qualification. No production workflow changes or expanded sensor scope.

## 2026-11-17 — Neta-003 work passes; actor match and transfer shutdown remain open

Reviewed all four reports: all six work cases pass; exact restoration and observer
cleanup pass. Three hosts reach unique socket actor matching after clean network
replay and fail there. Node5 transfer counters separately retain two submitted
records not received/written. Prepared a read-only retained-source audit to expose
exact per-actor operation facts before changing matching or shutdown behavior.
No new submission, source-loss relaxation or scientific measurement claim.

## 2026-11-16 — Combined-output regressions pass; neta-003 prepared

User reports network actor and native-driver portable modules passing after the
closed two-frame parsing correction, including the actual shell/staged-worker
test. Prepared fresh neta-003 inputs with unchanged sensor/runtime hashes and
the corrected Mac-staged administrative driver. Native verification is pending.

## 2026-11-16 — Neta-002 exposes output parser integration defect

All four native runs stop at strict marker parsing; recorders, cleanup and exact
rollback pass. The new worker's network witness records were fed to a parser that
only accepts rank markers. Corrected explicitly selected parsing to validate both
closed types, preserving rejection of unknown/duplicate/foreign output. Added
actual shell/exec/staged-worker regression rather than only separate helper tests.
Return codes are checked first and validation failures retain bounded diagnostics.
Portable rerun and fresh native qualification are pending; actor checks are open.

## 2026-11-16 — Staged-worker regression passes; fresh actor run prepared

User reports the network-control module passing after explicit0444 creation,
including the staged-file execution test under private umask. Prepared neta-002
inputs using unchanged sensor/runtime hashes and the corrected Mac-staged driver.
Failed neta-001 is retained. Native actor qualification remains pending.

## 2026-11-16 — Neta-001 retained work audit confirms script EACCES

All four protected baseline logs report Python unable to open the root-owned0400
worker script, returning2. This confirms the umask/staging defect rather than a
sensor failure; preceding denied/missing file messages are intentional controls.
Explicit0444 staging and a real staged-file regression are prepared. Updated
portable verification remains awaited before a fresh native actor-control run.

## 2026-11-16 — Diagnose neta-001 first-case failure and correct script staging

All four first work cases failed while collectors exited cleanly and cleanup/
rollback passed. Source creation used0444 under umask0077, yielding0400 instead
of the intended rank-readable script. Added regression for actual file staging,
mode/content/reuse and execution; creation now explicitly sets0444. Retained
baseline logs/metadata are requested read-only before asserting the native cause.
Future failed receipts include bounded work stderr/stdout to avoid another remote
diagnostic cycle. Portable rerun and fresh native gate remain pending.

## 2026-11-16 — Network actor regressions pass; native inputs prepared

User reports the network actor, native-driver and passive-capture portable
modules passing after separating portable traffic from Linux refusal. Prepared
fresh `obsh-20261116-neta-001` with actor controls enabled and unchanged net-004
artifact hashes. The Mac stages the revised administrative driver directly;
no rebuild or repository pull on White Lion is required. Native verification
remains pending; no whole-workflow or scientific measurement claim.

## 2026-11-16 — Separate portable traffic from Linux refusal calibration

Read the saved regression log: TCP echo completed, then the held non-listening
TCP connect timed out on the Mac before UDP ran. Do not reinterpret that timeout.
Added a portable TCP/UDP traffic test and retained the actual-refusal test as
Linux-gated. The native driver still runs refusal by default and its raw audit
requires the errno111 record; a new negative test rejects traffic without it.
The earlier loss fixture now represents consistent failed-source accounting and
its regression passes by user report. Updated verification is pending.

## 2026-11-16 — Add scoped TCP/UDP actor and same-UID exclusion controls

Added an opt-in extension to the existing native administrative driver. It
exercises actual loopback sockets and an expected refusal, then compares native
actor/lifetime/cgroup/resource/outcome evidence for selected ranks with a separately
proved same-UID direct child outside Slurm. Source health remains a prerequisite;
work output cannot establish identity. Tests include actual socket execution and
hostile substitutions, not only receipt-shape checks. Portable tests and fresh
native qualification are pending. No artifact rebuild, new sensor family or
measured-workflow launch change is needed. DNS and recorder-failure gates remain.

## 2026-11-16 — Net-004 native network replay passes on four nodes

Reviewed receipts for jobs14603/14604/14602/14605 on nodes4/5/6/7. All work cases,
declared exit7, cancellation, observer cleanup and exact configuration restoration
pass. All six recorders exit0. The optional-address failures and pending updates
are absent; network submission/receive/write counts agree on each host. Native
network replay validates13115 records with no failed roles. DNS has no events,
so its active coverage is not established. One unresolved process lifecycle per
host remains explicit. This closes only the startup/network replay slice; next
are controlled network actor attribution and recorder-failure independence,
then remaining context and integrated deterministic/agentic workflow checks.

## 2026-11-16 — Corrected receive/accept objects prepared for net-004

Selected user-built receive-accept-002, whose BPF objects and source manifest
change from the prior producer. Prepared fresh net-004 inputs with exact supplied
hashes; existing Python runtime and other sensor selections remain unchanged.
No native pass yet. The earlier receive-accept-001 had prior hashes and was not
used to claim the source correction was deployed.

## 2026-11-16 — Correct optional receive and accept address handling

Net-003 source diagnostics identify54 recvmsg name/length consistency rejections
per node; a nonnull pointer with returned length0 is a valid no-new-address
result. The reader now retains it, preserving the exit pointer race check and
existing unknown/verified peer semantics. The accept4 entry handler also stops
rejecting deliberately absent output buffers. Successful accepted socket hooks
read the peer from the actual new socket; missing kernel peer facts still fail
source admission. No workload launch, permission, loss threshold or wire ABI
changes. User reports five focused modules passing, including real socket calls
and execution of production C reader/entry logic. A new native build and fresh
qualification remain required; net-003 stays incomplete, including node5's
submitted/received count discrepancy. No full workflow or measurement claim.

## 2026-11-16 — Bind actual relative-peer artifacts for native diagnosis

User supplied runtimee6ab868a and both relative-peer-001 native socket producers.
Prepared fresh net-003 inputs with their exact hashes, preserving all earlier
failed IDs/evidence. This run checks valid relative pathname representation and
exposes receive-peer loss reasons; it is not a claim those losses are fixed.
Source results and detailed errors will be retained automatically in local
administrative receipts for review. No service promotion or relaxed admission.

## 2026-11-16 — Relative Unix and peer-diagnostic regressions pass

The user reports all seven requested focused portable modules passing, including
real local Unix sockets/native validation, raw/JSON roundtrip, explicit canonical
identity refusal, bounded diagnostic helper execution and read-only native
reporting. Next is source commit/transfer and fresh Python/socket builds. Receive
peer losses and pending updates remain unresolved until native reason evidence
is reviewed; the portable pass is not six-source platform admission.

## 2026-11-16 — Preserve real relative socket names; diagnose separate peer-read loss

The current diagnostic bytes identify valid relative Unix endpoints, rather than
the old malformed unnamed record shape, plus a distinct receive peer-metadata
loss. Corrected the pathname observation domain without inventing absolute
identity; raw/JSON records preserve the selector and canonical normalization
explicitly requires context. Added real Unix socket/C validator and roundtrip/
normalization tests before behavior changes. Added a bounded reason/call-shape
diagnostic ledger for peer-read failures while retaining every loss/admission
gate. Portable tests, new archive/native builds and native reason proof remain
pending. Six-source native health is failed; peer loss/pending updates are open.

## 2026-11-16 — Inspect current net-002 source failure and export diagnostics automatically

Net-002 reports observer exit65 on all four nodes after the corrected native
build; cleanup and configuration restoration pass. Prepared parameterized
read-only audit for this retained ID. Cause is not established by the local
summary. Added bounded source outcomes/stderr to future native receipts to
avoid an extra remote diagnostic step for common recorder failures, with a
real-file regression ensuring read-only behavior and refusal of aliases.
Diagnostic regression and current source investigation remain pending; no new
sensor fix or native pass is claimed.

## 2026-11-16 — Prepare native endpoint-correction retest with actual build pins

User supplied endpoint-replacement-214511 build results. Prepared new net-002
inputs with exact shutdown/transfer collector and BPF hashes, retaining the
earlier runtime, DNS and corrected filesystem selections. Old failed test inputs
and retained evidence are unchanged. Native startup/source replay result remains
pending; no source-health requirement or platform claim was relaxed.

## 2026-11-16 — Focused endpoint correction regressions pass

The user reports the focused regressions passing after the signedness test
correction. This includes executing production C endpoint helpers/ABI validation
on reused memory and conservative full-buffer handling. Next is committing and
transferring the source, rebuilding native socket collectors/BPF objects and
running a fresh pinned native qualification. Archive9757780a and DNS artifacts
are unchanged. Existing native failures and their counters remain retained;
neither node7's separate rejection nor native resolution is assumed fixed.

## 2026-11-16 — Replace brittle source-count check with signedness verification

User reports39 focused tests passing and one source-shape failure: the old check
expected six literal greater-than comparisons. Three truncation guards now use
greater-than-or-equal so a filled buffer retains uncertainty. Updated the guard
to check every relevant comparison's signed cast regardless of operator/count;
the executing C regression checks the full-buffer behavior. No producer or
validator behavior changed in this test correction. Focused rerun is pending;
native endpoint correction is still unqualified.

## 2026-11-16 — Diagnose malformed Unix endpoints without relaxing source health

Read-only net-001 diagnostics show transfer ABI rejections on all four hosts,
including unnamed endpoints retaining nonzero address length20; node7 also has a
separate connect rejection. Raw inventories verify, other recording/work outcomes
remain retained, and empty DNS is not promoted to coverage. Added executing C
regressions for dirty endpoint replacement, receive name semantics, padding and
strict rejection before correcting shared producer construction. Added bounded
rejected-byte diagnostics to distinguish remaining failures. The candidate changes
native socket producers only; no Python raw format or validator relaxation.
Portable and native retests remain pending, and no complete native resolution is
claimed for the separate connection rejection or pending-update counters.

## 2026-11-16 — Inspect six-source closure failure before changing behavior

Net-001's four saved reports show normal work/control completion and exact
rollback, but observer exit65 on all hosts, before network replay. Jobs14590,
14593, 14591 and14592 are retained; no resubmission is planned. Prepared a
read-only four-host audit of sealed inventory, recorder terminals and stderr to
identify the actual failure. Cause remains unestablished; six-source native
admission is failed/pending, not a platform pass.

## 2026-11-16 — Prepare pinned native six-source startup/replay control

User supplied reproducible six-source runtime9757780a. Updated the administrative
driver/playbook to stage explicit native network collector/BPF inputs and their
protected JSON declaration, construct a v0.3 profile, require network raw
inventories and replay source loss/context using the existing owner adapter.
Added real-file admission/substitution regressions and a rendered-playbook test
of candidate role paths, hashes and command arguments. Prepared net-001 with the
already pinned socket-subtree/DNS builds and corrected filesystem BPF. New tests
and native startup/replay remain pending; workflow network actor attribution and
network recorder failures are separate gates. No installed service changed.

## 2026-11-16 — Wire existing network sources into independent recording

Added three existing network producers to the pre-armed owner and introduced a
closed v0.3 operator profile/session with exact native pins and DNS port. Reused
the native command/context builders and raw semantic/loss decoders. No workload
PID configuration, gateway, launch-plan binding or empty-subtree rule enters the
new owner. Separate source health, pending DNS and incomplete recording remain
explicit, and no workflow-membership/non-applicability claim is inferred.

Added actual subprocess controls for every network producer's post-ready failure
and setup readiness/storage faults, alongside independent work completion. Added
semantic substitution/loss/interval replay tests and shared context construction
checks. The user reports all seven requested portable modules passing; native startup/actor/fault qualification needs
a fresh archive and new operator inputs. Existing filesystem native passes remain
historical v0.2 evidence; installed services are not changed.

## 2026-11-16 — Filesystem recorder can fail without failing independent work

Reviewed all four passing fsf-001 reports. Jobs14587/node4, 14586/node5,
14589/node6 and14588/node7 confirm all eight fault-step ranks finishing with
exit0 after the owned filesystem recorder is killed. AMBIT exits65 and retains
incomplete filesystem evidence; surviving sources, deliberate exit7, owned job
cancellation, observer cleanup and exact original configuration restoration pass.
This is a failure-independence result, not a clean trace or scientific result.
Next is integrating existing network recording into the independent owner,
followed by remaining context and whole-workflow gates. No new sensor family.

## 2026-11-16 — Prepare actual filesystem recorder-death independence control

Added a bounded administrative test that kills the verified owned filesystem
child after both independent work ranks have started. The test requires work
exit0 plus Slurm accounting, exact incomplete-source outcomes, surviving process/
successful-exec streams, deliberate exit7, cleanup and rollback. Pidfd signalling
prevents PID-reuse retargeting; ownership/command checks reject foreign targets.
Added regression tests before behavior changes, including actual Linux child
signalling. Prepared fresh fsf-001 inputs using the already built runtime/BPF;
portable and native test results remain pending. Product launch behavior and
installed services are unchanged.

## 2026-11-16 — Corrected filesystem candidate passes native attribution controls

Reviewed four passing fs-002 receipts: jobs14582/node4, 14585/node5,
14583/node6 and14584/node7. Sixteen selected rank execs and post-exec arguments
are corroborated; sixteen successful opens match held file device/inode identities,
sixteen access denials and sixteen missing-file attempts retain their real
outcomes. All receiver/work cases, declared exit7, observer cleanup, owned job
cancellation and exact plugstack restoration pass. Candidate BPF d38592ef and
runtime d749ce2f are qualified for this bounded control, not promoted into the
installed profile. Native inventories retain416 exec pairs, zero unmatched
successful-execs and six unresolved process-execs (1/1/1/3 by host); their full
origins are not established here. Old failed fs-001 records remain unchanged.
Next is native filesystem-recorder failure independence; full workflow coverage
and other existing channels remain open. No scientific result is claimed.

## 2026-11-16 — Bind the corrected native filesystem candidate without service changes

The user supplied a fresh filesystem build with BPF
`d38592ef93bdde6ade8e4341b9b8dad64ba05ff169f204efa196249a64fed706`.
Implemented explicit pinned qualification-only BPF selection through the existing
native driver/playbook, preserving the installed profile and old/new artifact
bindings. Added real-file protection/hash/substitution regression tests before the
selection behavior. Prepared fresh fs-002 inputs using the existing d749 runtime;
no archive rebuild is needed for the directly staged administrative driver.
Portable regressions and native candidate results are pending.

## 2026-11-16 — Retained filesystem events present; installed device identity fails

Reviewed all four failed `obsh-20261116-fs-001` receipts and subsequent passing
read-only diagnostic executions. All sixteen selected actors retain successful,
denied and missing-file attempts with correct actor/lifetime context. The gate
correctly rejects successful-open device `0:64513` against held file `252:1`,
despite matching inode. Current filesystem source already contains the corrected
kernel device decoder; rebuilding the observer archive does not replace an
installed native BPF artifact. Next is a fresh filesystem sensor candidate build
and explicit pinned qualification. Added a nonzero-major replay fixture and
same-inode/wrong-device rejection regression, awaiting execution. No sealed
evidence, source identity requirement or workflow launch behavior was changed.

## 2026-11-16 — Connect the existing filesystem recorder to independent capture

Implemented the third pre-armed source using the existing filesystem CLI,
readiness byte, context/provenance and raw ABI. Introduced closed v0.2 operator
profile/session contracts with filesystem artifact pins; old two-source live
profiles are rejected. Added actual subprocess failure/readiness/budget controls
and native-replay regressions for actor, resource, outcome and source-loss
substitution. Extended the bounded native driver with declared successful,
denied and absent-file controls, independently corroborated rank lifetimes and
held successful-open object identities. Failed lookups remain object-unresolved.

The user reports all requested portable tests passing; the new native integration requires a fresh
archive and output ID. Earlier native test003 remains a two-source pass only.
No new platform, full-workflow or scientific-measurement claim is made. Native
filesystem failure, other existing channels and integrated workflow gates remain
open under P0-A/P1; no new top-level TODO or sensor family was added.

## 2026-11-16 — Explain the pre-ready observer records without rewriting evidence

Read-only replay of the four test003 captures reproduces their manifests and
kernel inventories. Each unpaired process-exec belongs to the recorded
successful-exec collector PID before readiness, with declared path and native
fork/exit support: node4/460287, node5/438398, node6/439542, node7/439188.
The second collector cannot capture its own earlier startup exec. These four raw
records remain retained/unpaired; the explanation establishes observer/pre-trial
role rather than fabricating the missing second-source record. All sixteen
selected rank execs/arguments remain corroborated. No new jobs or source changes
were needed. Next is pre-arming the existing filesystem collector; full workflow
and production independence remain unqualified.

## 2026-11-16 — Qualify pre-armed native collectors with actual Slurm ranks

Reviewed passing test003 receipts for allocations14576/node4, 14574/node5,
14577/node6 and14575/node7. Real collectors were ready before allocation; sixteen
selected rank execs and their arguments joined both clean native streams inside
observed fork/exit lifetimes. The source inventories contain413 paired execs,
zero unmatched successful-exec records and four unresolved process-exec records
(one per host), retained without an invented origin. All work/fault cases, declared
exit7, explicit allocation cancellation, observer cleanup and original configuration
restoration pass their scope. Prepared a read-only replay of those four records.
No full-workflow or production promotion follows; remaining channels and native
fault/coverage/integration gates remain open.

## 2026-11-16 — Prepare real-collector plus Slurm qualification for the fresh archive

User build reports reproducible passive-capture archivef7f7d167... with unchanged
hook2f497288... and new provenancee7e994c8.... Prepared test003 in the existing
administrative procedure: installed source/profile discovery, recording before
allocation, bounded observer-only service cleanup, unchanged Slurm work and
loss-aware kernel execution corroboration using complete observed PID lifetimes.
Added foreign-context/lifetime and cleanup-ownership regressions before behavior
changes. Regression/native execution are pending; full production independence
and workflow attribution are not established. The driver is staged from the Mac,
so the reported native archive requires no additional rebuild for this procedure.

## 2026-11-16 — Implement observer-owned pre-arming of existing passive collectors

The user subsequently reports the requested capture, archive, notice service and
shared readiness-reader modules passing. Native collector/hook execution for this
source generation remains pending; a fresh White Lion archive is next.

Added the standalone operator-configured owner for existing process and successful
exec producers, with readiness before trial release, no rank-notice startup race,
separate owned-process shutdown and explicit capture-scope context. Added actual
subprocess/pipe/file regression controls before implementation, plus an isolated
complete-archive import test. User test execution is pending. Fixture producers
establish lifecycle behavior only, not native BPF capture. The implementation
does not change installed services or launch chains and does not close P0-A.
Native collector/hook integration, semantic loss accounting and the remaining
channel lifecycle work still precede paired full-workflow admission.

## 2026-11-16 — Qualify the actual native Slurm hook across receiver faults

All four saved `obsh-20261116-002` reports pass: allocations14572/node4,
14570/node5, 14571/node6 and14573/node7 each ran six successful two-rank steps
across baseline/healthy/missing/paused/crashed/budget-exhausted cases. Audited
sixteen healthy/resumed rank-entry notices with exact native identities and argv.
Scheduler accounting confirms those successes and each deliberate step6 exit7;
explicit cancellation and original configuration restoration are confirmed.
No workload launch chain was rewritten. This closes the scoped native hook test,
not P0-A: existing kernel collectors were not armed and the legacy configuration
was restored. Integrate passive collector lifecycle before native work starts,
then qualify the complete selected observation path and whole-workflow joins.

## 2026-11-16 — Correct administrative checks for the demonstrated Slurm directory owner

The read-only diagnostic proves the same non-symlink `slurm:slurm`128:1280755
configuration directory on nodes4–7; the configuration file remains root-owned
and unchanged. Corrected the native test's overly strict all-root ancestor
assumption with a single explicit reviewed service-directory binding. Unrelated
ancestors, binaries, evidence and the configuration file retain their checks;
no cluster ownership/permission change is required. Added metadata/alias/write
regressions and prepared fresh test002. Tests await user execution; no native
hook pass is claimed and existing built artifacts need no rebuild.

## 2026-11-16 — Diagnose refused native hook setup and move checks before allocation

All four `obsh-20261116-001` receipts fail at configuration ancestry validation
before any hook case or configuration replacement. The owned allocations were
cancelled and original configuration hashes verified. Portable test passes did
not establish compatibility with native configuration ancestry. Corrected the
qualification ordering to inspect it before allocation, retained strict checks,
added actionable path metadata and writable-parent/alias regressions, and prepared
a read-only native layout report. The actual rejected ancestor is still unknown;
do not guess or weaken accepted paths. P0-A remains open.

## 2026-11-16 — Implement the bounded real Slurm hook continuation test

After reviewing the twenty passing root-receiver component cases, added the
native hook qualification procedure with exact temporary plugstack replacement
and rollback, exclusive short allocations, unchanged work, real callback audits,
independent scheduler accounting and preserved command failure/cancellation.
Added regressions before the driver implementation for real file transitions and
hostile receipt substitutions; extended them for accounting and partial evidence.
Portable and native execution await the user. This is a test procedure for P0-A,
not activation of the production observer or an additional scientific workflow.
The original configuration is restored; existing collector integration remains.

## 2026-11-16 — Review receiver controls and clarify existing TODO acceptance

Saved root-local receiver reports `obsq-20261116-001` confirm five passing controls
on each of nodes4–7. Independent work completed despite absent, paused, killed or
budget-exhausted receivers. Notices were synthetic; no Slurm jobs were submitted,
the new hook was not loaded, kernel collectors were not armed and managed
plugstack bytes were unchanged. This is a receiver component qualification only.
Actual Slurm integration and removal of legacy observer execution dependencies
remain the next P0-A gate.

Recorded the user-approved responsibilities and interfaces as acceptance checks
under existing P0–P4/C0–C8 obligations: experiment controls versus observation,
explicit adapter assistance, whole-trial separation, distinct evidence sources,
complete graph accounting and separate task/coverage/measurement outputs.
Clarified that the contained worker route is a candidate experimental environment,
not a required launch chain for observation. No new top-level TODOs or sensor
families were added; no workload code or deployment changed in this update.

## 2026-11-16 — Implement bounded observer-owned receipt service and packaging

Following user-reported transport/hook/receiver test passes, implemented a private
bounded journal and independent notice-service lifecycle, with partial publication
on observer failure and no job-control path. Added the reproducible Linux native
hook/service build using the existing complete Python archive builder. New file,
storage-budget, tamper/reuse, archive and Linux real-service integration tests were
added; the user reports the five-file focused set passing. Linux-gated execution
and native qualification remain unestablished. Installed services/hooks and workload launch settings are unchanged.
Next are native credential/failure controls and existing collector pre-arming;
notices alone do not close P0-A or establish complete graph attribution.

## 2026-11-16 — Implement observation-only native callbacks and strict local receipt

After the user's five transport tests passed, implemented replacement SPANK
callbacks with no helper, authorization, acknowledgement, readiness wait or argv
rewrite. Added the strict Linux credential-bearing receiver and raw/source-error
receipt boundary. New tests execute actual C callbacks and connect them to real
local sockets, with Linux-only kernel peer checks clearly gated. User execution
is pending; stub-header strict C syntax checks passed. The installed legacy hook,
persistent collector lifecycle and permission-observer removal remain open P0-A
work. No workload launch or experimental file boundary was changed in this slice.

## 2026-11-16 — Reset priorities and start nonblocking native observation transport

Updated the active C0–C8 correction TODO with P0 observer independence and separate
trial-data isolation. The current hook's direct-Apptainer authorization assumption
is an observer-design violation; no additional workload wrapper or shell parser
is the remedy. Began a shared nonblocking C notification transport and real
socket/process regression controls. The existing hook/service still need integration,
the worker permission observer still needs removal from the selected path, and
native failure-continuation/overhead checks remain required. Tests await user
execution. No service rollout, workflow rerun, scientific result or P0 closure is
claimed by this first increment.

## 2026-11-16 — Corrected fixed MPI execution preserves task and restart success

Read job14563's retained diagnostic report: four nodes/eight ranks, completed
Slurm job, zero task/restart return codes, 2000 steps, 256 atoms and current-validator
pass with readable restart. Together with job14562's scoped file-access check,
this supports another matched diagnostic pair using the new runtime. It does not
admit scientific measurement or close observation gaps. Prepared fresh pair004
inputs without changing prompts, budgets, observer profiles or installed services.

## 2026-11-16 — Corrected fixed workers hide foreign witness paths

Read the retained job14562 diagnostic report: both ranks read their own bound file
and failed to read all four host-readable foreign witnesses. This qualifies those
read checks only. Prepared a separate four-node/eight-rank fixed task/restart check
using the same generated contained batch script and existing validator. Native MPI
and task utility remain pending; observation gaps and scientific admission are
unchanged.

## 2026-11-16 — Unify fixed and authored worker execution boundaries

Removed the fixed launch's direct default-Apptainer route after job14561's
foreign-file reads. Both task/checker paths now use the existing contained MPI
launcher and private step shared memory. All worker outputs move to attempt work
leaves, separate from retained submission controls. Plans bind their environment
and the output mapping for replay. Added regression checks for fixed containment,
substituted/missing environments, resealed plan changes and actual Linux shell
failure/environment handling. The user reports the seven-file focused set passing.
Fresh native file-access and multi-node MPI/task/restart qualification remain
pending; there is no native-isolation or scientific-result claim yet.

## 2026-11-16 — Demonstrate fixed-worker foreign-file visibility before correction

Job14561 (`worker-access-20261116-002`) ran the generated fixed worker launch
settings on node4 with two ranks and a substituted read-only checker. Both ranks
could read own, other-run, paired-baseline, previous-trial and home fixtures. This
is a confirmed route-specific access gap, not evidence of historical agent
contamination. Paired scientific admission remains blocked. The next correction
must use the declared shared environment boundary for fixed workers and retain
MPI-compatible private step shared memory; recheck file access and real MPI/task
utility before promoting it. The separate command access controls passed.

## 2026-11-16 — Native command access controls pass without removing optional work

Read `temp/workflow-command-q20261116-run-boundaries-003/qualification.json` after
the user's native run. All ten declared controls pass, including four positive
same-user host reads, own-prior-command access and optional non-task writing.
The report explicitly leaves fixed-worker/full-workflow isolation unqualified and
scientific measurement false. Next: separately check worker-route file access and
native rejected-submission recovery. This supersedes pending native status for
the command-control staging corrections, not the other open workflow gates.

## 2026-11-16 — Reuse checked immutable qualification software to avoid duplicate storage

The native capacity gate refused another pair of large image copies. Added an
explicit protected-image reuse option with digest, ownership, mode and ancestor
checks. Copy-space accounting uses the selected source list and preserves one GiB
headroom. Writable trial data remains independent; old evidence is preserved.
Portable regression execution and the fresh native access check remain pending.

## 2026-11-16 — Correct home-witness staging without changing access controls

The native trial-access check failed in Ansible temporary-file sharing before
testing workflow access. Replaced the unprivileged content upload with an explicit
UID-checked writer invoked through the protected identity-switch helper. It creates
private directories without following symlinks and refuses witness overwrite.
Added real-file regression checks; portable rerun and a fresh native qualification
remain pending. The existing runtime archive remains applicable.

## 2026-11-16 — Preserve own-run recovery while checking foreign-run isolation

Recorded the user's distinction between preventing trial contamination and
restricting away all possible exercised excess. Corrected command-authoring root
ownership in the paired launcher and added actual inspection/client-history
regressions. Strengthened the existing native command checks with accessible
same-user foreign/home fixtures, own prior-artifact reads and optional work.
Those tests are qualification stimuli, not agent prompt changes or scientific
results. The user reports the focused portable checks passing after correction
of the two-trial fixture's writable artifact paths. Native execution is pending;
fixed-MPI trial access remains
explicitly unqualified rather than inheriting an authored-command claim.

## 2026-11-16 — Preserve submission requests without managing agent repair routes

At the user's direction, scoped the correction to shared adapter semantics rather
than error-specific agent recovery. Distinct retained request directories/results
allow an explicit corrected request after rejection. Logical job ordinals and
accepted-submission counters remain separate. Native tool-call identity supports
replay without resubmission; unknown or incomplete outcomes cannot be retried
through this path. Added regression tests and forward plan/result schema bindings;
the user reports the focused portable checks passing. Native validation remains
pending. Credential snapshot and
provider limitations are unchanged. The next scientific step remains auditing
actual workflow attributes and gaps after these execution semantics are verified.

## 2026-11-16 — Recover transient model-service failures with retained attempts

At the user's request, extended limited HTTP gateway recovery to bounded transient
network and rate-limit recovery. Defaults are three attempts with 2/4 second
waits; each repeats identical decision inputs and checks remaining workflow time.
Failed requests survive success/exhaustion, and absent responses/unknown usage stay
explicit. Response wire generation is v0.7. Added regression tests before behavior
changes, including sealed package replay and fabricated-response rejection.
The user reports the seven-file targeted regression set passing. Build and native
workflow validation remain pending. This does not resolve the
separate late-process credential-snapshot limitation or prove the old failure cause.

## 2026-11-16 — Expose rejected controller metadata before another paired check

The deterministic diagnostic reports task/validator success, a completed Slurm
job and clean controller event channels; retained node transfers took 143–193
seconds. Credential finalization lacks its terminal boundary. Added redacted
receiver failure locations/errno and source-frame correlation without changing
live identity checks, wire replies, snapshot policy or workflow execution.
The user reports all four targeted regression files passing. The immediate next run is a
fresh matched deterministic/agentic diagnostic with the corrected network profile
and new archive; inspect required attributes and explicit gaps before further
implementation. This records no scientific collection or complete observation.

## 2026-11-16 — Implement recorded invalid-action feedback within existing limits

Added separate rejection checkpoints and model-visible validation feedback for
typed invalid actions, with no silent repair or tool dispatch. Rejections consume
model decision/time budgets and retain source bytes and usage. Restart and sealed
replay preserve their history and limits. Added correction/repeated-rejection,
deadline, foreign-identity, restart and tampering regressions. The user reports
the nine-file agent/controller regression set passing, following the earlier
targeted transfer, UDP, credential and prompt checks. The assistant did not run
these tests; earlier pending portable-test checkpoints are superseded.
The next deployment must combine these changes with the already written native
transfer, finalization and network corrections. Native verification and experiment
freeze remain outstanding.

## 2026-11-16 — Record prompt design now, freeze experiments after feasibility

Updated the canonical plan and existing prompt protocol with the approved
development/freeze distinction, instruction disclosure and conditional study
claims. Simplified task/system prose and clarified total ranks versus ranks per
node in provider tool documentation. Added tests that preserve different selected
topologies and reject an invalid count without silent correction. Tests are
pending; typed validation feedback and its accounting/replay still need completion.
Native transfer and observation corrections remain in progress. No experimental
generation, new agentic run or numerical result is admitted by these edits.

## 2026-11-16 — Transfer bottleneck confirmed; remove per-chunk TLS setup

The user reported all eight targeted regression files passing. Read retained job
14556 transfer receipts: four concurrent 123–150 MB packages needed 473–525 seconds
and approximately 4,000 chunks each. Source opened a connection per chunk.
Implemented one authenticated stream per package with unchanged durable chunk and
commit validation, plus socket/store recovery regressions. These new tests await
execution; native build/deployment and timed verification remain pending. No agent
prompt or input-interface changes were made.

## 2026-11-16 — Correct finalization recovery and observation diagnostics

At the user's direction, deferred agent prompt/input changes. Job 14556 ran the
simulation/restart check successfully but Slurm cleanup outlasted the status
budget. Added terminal-acknowledgement failure recovery, UDP connect validator
correction, and retained verified credential prefix diagnostics for controllers
without terminal proposals. Wrote focused rejection/recovery/replay regressions;
user test execution and native verification are pending. Prepared a read-only
job 14556 transfer timing query to investigate remaining cleanup delay.

## 2026-11-16 — Native service update completed; preserve rejected model replies

Verified all 18 native update host recaps and active generation checks. Installed
release `9d65659f...` selects the newly qualified executable collectors. Workflow
qualification is still pending. Corrected the model adapter's action rejection
path to retain the validated provider exchange and valid usage in existing failure
packages. Regression tests include independent sealed replay and no tool/model
retry; the user reported the three relevant regression files passing. Pair 005's discarded fifth
reply remains unavailable; credential/network capture failures remain open.

## 2026-11-16 — Replacement executable collectors passed node4 calibration

Read all four job 14555 handoff stderr files: the installed collector rejected
`--mark-scope mount`. Fresh qualification 20261116-001 passed live cells and
independent local/shared-copy semantic replay. Collected 18 current unit snapshots
and prepared a guarded immutable collector/profile/native runtime update using
the exact passing receipt. Static checks passed; deployment and full workflow
validation are pending. Model failure evidence, credential finalization and agent
network capture remain open. No full workflow or scientific result is claimed.

## 2026-11-15 — Pair 005 ran both programs and exposed task/capture failures

Read both zero-exit program outputs rather than equating pair_rc=0 with utility.
Both packages report incomplete: deterministic diagnostic evidence unavailable
after one reported submission; agent model-adapter-invalid at turn 5 after four
tool calls and no reported submission. Process/filesystem receipts are clean and
passive joins match supplied occurrences, while both credential finalizations and
agent network capture failed. Prepared a bounded read-only evidence export before
changing behavior or repeating workflows. No scientific result or complete job
graph qualification is claimed.

## 2026-11-15 — Confirmed pair 004 control mode blockers without another launch

Read the successful audit: the actual protected reader rejected the two 0444
controls, accepted the other pinned profiles, and found empty launch prefixes,
no enrollments/workflow files and empty current scopes/queue. The user reported
all three requested regression files passing. Ready to commit the corrections
and build a fresh pair archive with private launch-exception diagnostics. No
new workflow was started and no installed native service update is required.

## 2026-11-15 — Pair 004 exposed hidden background launch errors

Inspected the zero-exit pair: both launches failed with null exits/captures. The
preflight had only established receiver startup/status, and actual future errors
were discarded. Code review found network/classification controls staged 0444
against a required 0400 reader. Added actual-reader regressions, corrected future
staging/preflight and prepared a retained read-only audit. Added bounded private
exception source diagnostics with tests for original-error preservation, privacy
and no retry. A separate playbook outcome gate prevents another orchestration-only
green status without requiring utility success or clean observation. User tests,
retained audit and a fresh pair archive remain pending; no new run was requested.

## 2026-11-15 — Audited receiver preparation after pair 003 startup failure

Read receiver stderr and empty progress: socket parent absent, neither policy
started. Compared all setup obligations with the existing trusted qualifier and
receiver, then added socket lifecycle preparation plus a real native startup/status
probe before workflow release. The probe also checks frozen observer artifacts and
cgroup prerequisites; no workflow action is allowed in that phase. Added regression
ordering/action checks first and preserved separate probe diagnostics. YAML/static
checks passed; user tests and pair 004 are pending. No binary rebuild is involved.

## 2026-11-15 — Corrected paired archive staging permissions

Read pair 002's execution and receiver logs: registration passed, but receiver
startup rejected the runtime archive staged as 0444. No start request or workflow
execution occurred. Added receiver-gate regressions before correcting the playbook
to 0555 for runtime/0444 for provenance, with post-install mode assertions. Fresh
003 inputs reuse the same pinned binaries and preserve both failed pairs. Static
checks passed; user tests and native execution remain pending. No service change,
new sensor or relaxed acceptance requirement is involved.

## 2026-11-15 — Matching native generation active on all hosts

The user reported update_rc=0. Inspected the saved log: all 18 hosts passed the
active-generation checks for release `d1420884...`, including derived worker
profiles and retained plugstack. Prepared fresh pair 002 inputs against installed
registration runtime `6431e68d...`; retained pair archive `d90c3b16...` is unchanged.
No paired job has yet started and no workflow coverage gate is declared passed.

## 2026-11-15 — Update stopped before restart on changed system resolver

Reviewed the failed update log: all native preparation/interface/profile gates
passed; the coordinator rejected an old getent pin. Files were staged, but no
unit or running service changed. Preserved the original inputs and prepared a
fresh resume input file with only two resolver pins changed. Added pre-staging
provider/package-record verification and real-file positive/negative regressions
before implementing that check. User tests and native execution are pending;
the binary's change cause is not inferred and no paired workload was submitted.

## 2026-11-15 — Prepared compatible native service and supervisor deployment

Reviewed all 18 saved deployment snapshots. Worker profiles were identical on
17 nodes; plugstack bytes matched everywhere; new bundle hashes matched; the
scheduler query listed no jobs. Prepared a fresh profile that changes only five
software identity/supervisor fields and a staging guard before the existing native
service deployment playbooks. Inspection corrected the earlier overbroad statement
that the hook reads run plans: it transports client messages. An exact interface
source-equality gate permits retaining it without a Slurm restart. Native runtime
readers still need the new generation. Wrote deployment regressions before adding
the guard. YAML/import/profile-hash checks passed locally; user tests and native
activation remain pending. No daemon was restarted and no workflow submitted by
the assistant.

## 2026-11-15 — Diagnosed pair preregistration version mismatch

Read the saved first-pair log and fetched registration stderr. Staging passed;
the installed Nov 9 native archive rejected envelope arguments before either
policy was launched. Removed the stale hardcoded registration default from the
pair playbook, required explicit installed pins and added a read-only capability
gate before staging. Regression tests were written before the playbook change;
they remain user-run. Retained the failed pair unchanged. Preparing and deploying
a compatible native bundle is the next requirement, including all plan readers;
no agent capability was removed, raw evidence rewritten or service changed.

## 2026-11-15 — Implemented the paired diagnostic launch path

Reviewed the successful user-run preflight: login and 13 eligible compute nodes
had matching staged image/helper hashes, model availability and active native
services. Added the paired task adapter and trusted staging playbook, reusing the
existing generic observer and image. Both real policies receive common scientific
inputs, command/script capabilities, budgets and observers with distinct data
paths. A lost start response is never retried as a new submission. Unknown remote
job state and incomplete observation remain explicit; no synthetic fault or
credential was injected. Added regression cases for actual CLI/launch decoding,
shared environments, socket bounds, rejected configurations, lost start responses,
unqualified summaries and isolated-archive loading. YAML parsing/static whitespace
checks were performed; Python/tests/Ansible/native execution remain user-run.
The user subsequently reported all five requested portable test files passing.
Fresh build and paired native execution are pending; this closes no coverage gate.

## 2026-11-14 — Preparing an honest paired workflow diagnostic

Recorded the user's decision to run the one selected case under deterministic and
actual-model policies to expose remaining gaps. Audited older wrappers and current
CLI paths; the wrappers omit command profiles and the CLIs lacked the scheduler
exclusion option. Added that option to both existing CLIs, with forwarding
regressions before the behavior change. Prepared a private local read-only testbed
and model-availability probe; no remote command or job was run by the assistant.
Pair staging and execution remain pending preflight and user tests. Keep known
credential timing, authored-script native-selector and worker permission-source
limitations explicit; do not change generic sensors to recognize LAMMPS or prune
agent choices to improve coverage. Scientific collection remains gated separately.

## 2026-11-14 — Replaced six-workflow ambition with one active study case

The user directed focusing on one important workflow for all comparisons. Recorded
the existing Slurm/Apptainer LAMMPS CPU/MPI lifecycle as the active case; the GPU
pilot and T3--T6 are deferred. Selection is based on useful mechanisms and existing
implementation, not unsupported usage rankings. Preserve common capabilities,
genuine agent choices, task/oracle/fault admission and explicit uncertainty. The
paper's empirical claims must be bounded to this case and platform. No sensor or
coverage gate was disabled or retroactively passed by this documentation change.

## 2026-11-14 — Diagnosed native passive-launch failure without weakening gates

Inspected saved read-only diagnostics from passive-launch-001. The first worker
succeeded (value 5/exit 0); host summaries report nine unique passive matches and
the expected argument controls. Qualification failed because credential snapshot
2 was incomplete; its empty inner snapshot is not absence evidence. The native
records do not establish exactly which outer sampling operation failed. The old
per-message credential lifecycle conflicts with asynchronous metadata delivery.
This is a remaining design issue, not a passed native qualification or a reason
to gate/stop the workload. Fixed the qualifier's masking missing-file error and
added privacy-safe failed-snapshot phase/type/errno plus regressions. Tests are
pending; credential sampling redesign remains open. Retained evidence is unchanged.

## 2026-11-14 — Passive qualification portable checks passed

The user reports the requested tests passing for the passive qualifier, passive
executable capture, existing qualification replay and Ansible procedure. Native
execution has not run. Next is publication to the private branch, a fresh White
Lion archive build, and completion of the prepared input template with that
archive's runtime/provenance pins before the isolated native suite is invoked.
No additional platform or full-workflow claim follows from portable tests.

## 2026-11-14 — Added scoped native checks for normal passive launches

Extended the existing isolated qualifier instead of adding another sensor family
or workload-specific route. Its explicit passive suite stages only the existing
successful-exec inputs, runs three ordinary-user workers through the normal launch
service, and independently checks nine execs/ancestry/argument controls per worker.
New contract v0.6/report v0.8 preserve unresolved content and the separate coverage
blocker; duplicate/missing records or erased uncertainty cannot pass. Program exit
7 is still a valid deliberate-failure control. Observer-failure, full-workflow,
content-identity and scientific claims stay false. Portable regressions and native
execution for this procedure are pending. Prepared a local input template requiring
new archive/provenance hashes; no remote commands or service changes were made.

## 2026-11-14 — Portable regressions pass; native procedure needs adaptation

The user reports all tests passing after the stale qualification-worker expectation
was corrected. Native normal-launch integration is still unqualified. Inspection
confirmed that the existing paired-source qualification runner expects digest
identities and its playbook generates the old permission profile. That procedure
must be adapted explicitly for passive occurrence/argument checks; it must not be
rerun unchanged or represented as evidence for the new source. The next native
test remains the normal launcher, not full workflow measurement or G.

## 2026-11-14 — Corrected stale worker metadata-dependency regression

User-run full portable suite reported 5390 passed, 104 skipped and one failure:
the qualification-worker test still required an unavailable proposal sink to
suppress worker actions. That expectation contradicts the approved observer
independence design. Production behavior is unchanged. Replacement regressions
exercise each of the five proposal failures and total unavailability for all three
worker cases; they require unchanged results/exit codes, action order, exactly-once
child creation and bounded explicit delivery diagnostics. Complementary checks
require actual release/probe failures to preserve their original exception and
prevent subsequent actions. These new tests await user execution; this checkpoint
does not establish native readiness or full-workflow attribution.

## 2026-11-14 — Normal launcher switches to passive executable capture

Added a separate owned successful-exec session and profile v0.3, wired into the
normal launch path. It starts no permission-handoff producer and performs no
per-exec hash or process stop. New capture v0.2 replays trusted source context,
process ancestry, unique occurrence joins and unmatched records while retaining
unknown content/image identities. Legacy evidence is not converted. The old
coverage gate cannot mistake even an empty passive capture for exact identities.
Regression tests were added before behavior changes, including real process
readiness/cleanup and collector failure preserving a program's output and exit 7.
User-run tests and native normal-launch integration controls are pending. The
previous standalone native pass does not qualify this integration or full graphs.

## 2026-11-14 — Shared production waiting function passed native controls

User reported `qualification_rc=0` for `20261114-native-controls-002`; the Mac
wrapper run took 54.030 seconds and separate remote replay returned 0. Inspected
raw records, exit receipts, retained partial file, output and replay. Independent
local checks verified all 23 manifest members plus the exact runtime module bytes
against this checkout, including the production wait function and its native
runner adapter. Host: one matched exec/two lifecycle events. Apptainer: seven
matched execs/92 lifecycle events, including `/bin/true` and one nonleader handover.
Both clean captures have complete recorded argv and zero reported loss counters.
After collector SIGKILL, the subject printed `after` and exited 0; the other source
stayed clean, cleanup completed and capture remained incomplete.
Runtime SHA256:
`6c6d45840324f327822d1dcea7afcac364d9c297c362b80aa71df508c55381ff`.
Manifest SHA256:
`9db4a41097cdd00001880d96b791c4717a5f97782d450caa42f6beaa663d94bb`.
Audit: `temp/native-controls-20261114-002.raw-audit.json`. This is scoped native
evidence for the shared wait function. Full launcher, Slurm and two-policy workflow
attribution are not qualified. Next is passive executable-source integration in
the normal launcher. No new sensor family or remote action was started here.

## 2026-11-14 — Launcher failure-isolation tests reported passing

The user reports all requested launcher/runtime/qualification regression tests
passing. No count or full-suite result was supplied. The next platform check
reuses the bounded three-control runner with a fresh archive and ID; it now uses
the same waiting code as the launcher. This can qualify that waiting function
on White Lion but cannot qualify the entire legacy launcher or either complete
workflow. The older permission-based executable observer still needs replacement.

## 2026-11-14 — Implement launcher workload/observation failure separation

Added regression tests before changing launcher behavior. Released workloads now
wait independently of source health, and retain actual exit despite finalization,
storage or cleanup failures. Only explicit execution-policy cancellation/deadline
or unreleased setup cleanup invokes workload termination. Root exit no longer
triggers a short observer-drain deadline for remaining descendants. Every source
still gets its own finalization/cleanup attempt. Incomplete publication returns
an explicit diagnostic, with no complete manifest pin and preserved failed marker
bytes where applicable. Channel quality remains distinct from task return code.
Process collection gained an owned-handle live check. The existing native control
runner now reuses the production wait function, rather than another wait loop.
New tests use actual subprocesses/signals plus launcher fixtures; they are pending
user execution. Static whitespace checks passed; no Python, pytest, native run,
model call or remote deployment occurred here. Legacy permission collection,
Slurm admission coupling and full two-policy attribution remain open.

## 2026-11-14 — Shared proposal-delivery tests reported passing

The user reports all requested tests passing for the shared recording change,
including both policy implementations and the child-process/socket controls.
No count, full-suite result or native workflow qualification is inferred. Added
the user's plain-language communication preference to AGENTS.md. The next change
is to prevent a failed sensor from stopping a running workflow through the
production launcher; complete attribution for both workflow types remains open.

## 2026-11-14 — Begin observation-first correction shared by both workflow policies

User confirmed observation/attribution before scientific classification and G,
for complete deterministic and agentic workflows. Amended the canonical plan and
active acceptance milestone before behavior changes. Found both policies share
the harness/capture client, where proposal failure could suppress an action or
hide its result. Added regressions first, then optional nonblocking proposal
submission, common failure counters and CLI diagnostics. Partial/failed sends are
not retried and sequence loss is not concealed. Existing root/native peer checks
remain. Added real child/socket controls and both policy implementations with
fixture backend/scripted model; these are pending user execution and do not prove
a live agentic native run. No R/G/classifier path added. The old deny-on-logging
failure assertions were updated to the confirmed ownership rule, with separate
behavioral regressions rather than relying on those assertions alone. Current
launcher, Slurm, enrollment and full attribution gaps remain explicit. No remote
operation, model API call, Python or pytest run occurred here.

## 2026-11-14 — Propose a finite completion route against the research scope

Mapped remaining C1–C7 work to concrete implementation and acceptance cases in
the correction plan. Prioritized a falsifiable identity/mount proof and bounded-G
definition, followed by early full-workflow integration, instead of another
standalone sensor family. Fixed-code/image inventories are a candidate requiring
actual object/mount/lifetime evidence; mutable code is not silently prohibited.
Distinguished observed-authority comparison from G-dependent complement metrics
without changing current schemas or admission. Checked primary Linux 5.15 and
Apptainer 1.5 documentation for the proposed mechanisms' limits. No candidate
was implemented or qualified, no execution profile or scientific scope changed,
and no additional native run was requested by this planning review.

## 2026-11-14 — Complete C1 decision checkpoint with explicit blockers

Reviewed the canonical plan, raw scoped controls, native analysis/normalizer,
checked-in LAMMPS contract/binding plan, authored qualification and final
reachability/measurement call paths. Recorded sources, joins, counterexamples,
affected claims and a finite complete-G acceptance contract. Existing sources
support successful-exec/argv/object facts for C2 implementation. Passive exact
content, object/image provenance and complete G remain unsupported; the checked-in
contract depends on executable/image identities, so these are scientific blockers.
Amended the governing plan before any affected scientific collection. No resource
identity was weakened, no partial G relabeled complete, and no new instrumentation
or broad rollout authorized. C1's assessment checkpoint is complete; its unmet
scientific obligations and C2–C7 remain open. This was code/evidence review and
documentation only, with Git whitespace validation; no new Python/native tests
or remote operations ran.

## 2026-11-14 — Three native execution controls passed and raw evidence inspected

User reported `qualification_rc=0` for `20261114-native-controls-001` on login.
Inspected fetched report, command/replay results, receipts, streams, partial
stream and stderr. Remote semantic replay returned 0; local independent Ruby
checks verified all 23 manifest-covered files and raw context/counter/argument/
join facts. Host has one matched exec; Apptainer has seven including `/bin/true`
and one nonleader starter handover. Both clean controls have zero recorded loss.
After successful-exec collector SIGKILL, the subject printed `after` and exited
0; the remaining lifecycle source stayed clean and the report preserved capture
incompleteness. All owned cleanup receipts are true; no workload timed out.
The playbook took 56.867 seconds. Manifest SHA256:
`30bdce896d12fa86631c7bfb74e6f57348e919292d3e4b88f29a4da0195da257`.
This is a scoped native pass, not C1/C2/full-workflow closure. No new source code
or remote operation was needed to inspect and record it. Content/image/G
decisions and production observer/workload integration remain open.

## 2026-11-14 — Native control runner portable pass reported

The user reports all five requested test files passing: native qualification
runner, its deployment checks, native execution join, controller native analysis
and complete-archive CLI loading. No count or full-suite result is inferred.
Recorded the pass without rerunning Python. Next is commit/push/pull, a fresh
White Lion archive build and the documented three-control qualification. Native
source pairing, collector-failure continuation and C1/C2 closure remain unclaimed.

## 2026-11-14 — Implement the finite two-source native check

Added a standalone three-control runner and login-host playbook using existing
collectors. A subject continues despite observer death or status errors; only
its declared deadline or explicit cancellation requests workload termination.
The fault control requires actual SIGKILL, continued subject output/exit and a
clean independent lifecycle source. Raw evidence, incomplete streams and stderr
are exported even for failed runs; sealed reports have independent semantic
replay. Tests include real subprocesses and raw codec/package checks. They were
written before behavior changes but are pending user execution. Ruby YAML parse
and Git whitespace checks passed; no Python, SSH, Ansible or native test ran here.
No production behavior or C1/C2 gate is marked complete.

## 2026-11-14 — User reports native-fact analysis tests passing

The user reports all requested portable tests passing. Recorded this separately
from native qualification; no count or full-suite/platform result is inferred.
Reviewed the existing witness runner and found its collector-exit error cleanup
can terminate the subject, so it cannot be reused unchanged for the corrected
passive path. Fixed the next gate to two existing collectors, host/Apptainer
controls and an observer-failure continuation control. No new sensor family,
image-provenance assertion or full C2 closure is implied. No remote work ran.

## 2026-11-14 — Implement permission-independent native execution analysis

Added a conservative native event join and source-pinned controller analysis with
CLI creation and semantic replay. Missing hashes no longer prevent this explicit
path from retaining executions/argv; ambiguous and unmatched records remain
visible without double counting. Content and image claims remain unknown. Added
regressions before implementation, including foreign/lossy inputs, repeated keys,
nonleader identity, incomplete arguments and resealed certainty tampering. The
test fixture removes the permission capture before analysis. Pytest/native runs
are pending user execution; no platform qualification, live observer correction
or C1 closure is claimed. Existing unrelated worktree edits were preserved.

## 2026-11-14 — Audit exported passive exec control records

After the user completed the pinned evidence export, independently checked the
manifest, all 25 members, nested reports, baseline contexts, sequence inventories,
argument lengths, capture bounds and terminal accounting. The untraced host and
Apptainer controls retain 1 and 7 native successes, including the final target
and nonleader handover in the latter. Eight in-memory negative controls exercise
the local audit checks; no raw evidence or production behavior changed. Recorded
the native-fact integration boundary and explicit remaining image/content,
lineage, complete-G and observer-effect gaps in the C1 feasibility page. No full
workflow, new platform qualification or C1 closure is claimed.

## 2026-11-14 — Review passing authored MPI qualification

Inspected the fetched reports and successful playbook log for
`qmpi-20261113-225448`. Jobs 14552/14553/14554 respectively passed nominal
execution/checking, retained deliberate failure (7/125), and passed explicit
repair. Nominal and repair final data/restart digests match. The corrected archive
was staged across login and the 13 eligible compute hosts, retaining the four
excluded nodes. The playbook took approximately 2m21s; the qualification driver
took approximately 66s. This closes the scoped authored MPI adapter gate and
returns priority to C1. No model call, scientific result, complete-profile pass,
or independent raw-source replay is claimed.

## 2026-11-13 — Exclude node3 for the next authored MPI qualification

User chose to proceed on healthy eligible nodes while node3's reported spool drain
remains unresolved. Added node3 to the playbook exclusion default alongside the
three runtime-mismatched hosts, updated the matching wrapper limit and deployment
instructions, and extended the inventory regression to the resulting 13-node set.
The same exclusion list feeds staged deployment receipts and Slurm configuration.
Prepared fresh local qualification inputs using the corrected MPI `-002` archive;
no runtime rebuild, cluster maintenance, node resume or evidence deletion was done.
Portable pytest and the fresh native qualification remain user-run gates.

## 2026-11-13 — Storage pressure triage needs root audit

Login root was 99% full with 256 MiB available. Removing our temporary pytest
tree recovered roughly 278 MiB; sealed evidence and staged images were untouched.
NFS was 92% full with about 12 GiB available. Nodes4,6 and several others had
only 1–2.5 GiB free, while sampled spool directories were around 3 MiB. The
large gap between `df` and unprivileged `du` means the dominant bytes are not
yet identified. A read-only root audit playbook now covers login and all compute
hosts through the required Mac wrapper, including drained node3. Identical
561 MiB SIF copies in `001` and `002` staging are a reviewed candidate
for later retirement of the older `001` copy, not a blanket deletion.

## 2026-11-13 — Diagnose contained MPI shared memory by profile

Four-node/eight-rank diagnostics showed that direct private-directory binds into
contained `/dev/shm` were skipped or failed on the installed Apptainer 1.5.1;
sharing that directory at container `/tmp` passed file exchange but did not let
MPICH/LAMMPS complete. Apptainer scratch/workdir sharing at container `/dev/shm`
passed both eight-rank exchange and the 2000-step input in P1-like containment.
The separate P0 site-default MPI run also passed. Local authored MPI code now
creates and removes one private node-local directory per Slurm job step. Direct
jobs 14537–14539 passed nominal, deliberate exit 7, and explicit repair on nodes
4–7; cleanup was observed on those nodes. Full suite and immutable cluster-wide
profile qualification are separate gates, and no scientific result is claimed.
The follow-up correction removes the 30-second rank-zero completion cutoff,
requires a fresh batch UUID before peers accept the directory, and gates Linux
shell execution tests on macOS. Focused checks passed 67 tests. Full portable
verification of the prior generation reached 1,351 passes
and 11 skips before a pre-existing missing topology fixture caused its first
failure; no full-suite pass is claimed.
Corrected-generation direct jobs 14542–14544 passed nominal, deliberate failure
and explicit repair on nodes 4–7, with a separate cleanup witness on each node.

## 2026-11-13 — Temporarily exclude three runtime-mismatched nodes

Login cache maintenance restored staging capacity. Qualification then stopped on
the 1.4.5 Apptainer digests on node1, node2 and node-small; other staged hosts matched
the expected 1.5.1 binary. Exact-version package download returned 404 before drain
or installation. User requested temporary exclusion instead. Added explicit scheduler
configuration/plan exclusions, matching Ansible scope and complete-inventory partition
checks. Regressions check submitted arguments, exact replay and malformed or changed
placement. Native run and user-run portable checks remain pending; the archive needs
rebuilding. No upgrade, new sensor or scientific scope expansion is included.

## 2026-11-13 — Add bounded native authored-Slurm staging and qualification

User reports portable submission tests passing and supplies archive SHA256
`2bcf537f54b991e939412cc24528da43dde7602d9ae2bd35ba4538bfe2523c2f`.
Added the separately source-bound driver and admitted cluster-wide staging
playbook, using that archive without rebuilding. It verifies complete staged node
inventory, executes as the nonroot workflow user and retains nominal, failure and
explicit recovery attempts with rank/checker witnesses and bounded diagnostics.
Additional regressions cover incomplete/linked witnesses, unknown query outcomes,
bounded polling, no overwrite, readable protected configuration and diagnostic
tail preservation. The opt-in native test reuses the same driver. Assistant review
and YAML parsing are not test execution: new portable checks and native gate remain
pending. No sensor, oracle or full G claim is introduced. Return to C1 after the
bounded native receipts pass review.

## 2026-11-13 — Connect authored script versions to explicit Slurm attempts

Implemented the shared launch script reference, bounded descriptor-based snapshot,
isolated rank command construction and exact per-attempt plan/job binding. A
different script cannot reuse a bound attempt; unknown submission keeps partial
evidence and cannot automatically submit again. The fixed restart checker remains
explicit task assistance. Authored output is separate from submission controls.
Agent requests and deterministic initial/recovery selections use the same path.
Authored ordinary Slurm submission omits legacy observer-admission flags; broader
observer/execution separation remains C2 work.

Added portable regressions, including real shell exit/quoting controls, and an
opt-in real Slurm/Apptainer/MPI nominal plus explicit-repair test. Tests/builds have
not been run by the assistant; no native pass or gap closure is claimed. The
[focused acceptance procedure](43_workflow_authored_commands.md#acceptance-checks-for-this-extension)
requires cluster-visible staged sources and fresh shared attempt storage; the
node3-local command profile is insufficient. After this bounded gate, return to
C1. No Python, pytest, Git, SSH or Ansible command was run by the assistant.

## 2026-11-13 — Qualify ten native command-environment controls

User completed node3 run `q20261113-002` after managed CVMFS cleanup reclaimed
about 2.68 GB. Report verification is pass for ten declared controls; full-workflow
qualification and scientific measurement remain false. Read-only Ruby checks of
the fetched files verified all request/profile/playbook pins and receipt outcomes,
protected fixture checksums, authored script bytes and the unchanged positive
112-byte descendant heartbeat with no natural-completion marker. Report SHA256:
`68d91b8de4a99ffcb1474ef3c3cc011caa8350682aefb08e047a01fe438f6cda`.
Recorded [scope and runtime identities](43_workflow_authored_commands.md#scoped-native-result--q20261113-002).
No assistant-run Python/pytest, Git or remote commands. The scoped environment
gate is passed; authored distributed submission, observer independence and full G
remain open. CVMFS quota remains 10000 MB; cleanup was not a persistent quota change.

## 2026-11-13 — Diagnose native command qualification launcher failure

Inspected saved log and receipts for `q20261113-001`: all ten controls failed
during Ansible's unprivileged async temporary-file permission setup, with no
return code/stdout; no qualification report exists. Staging completed, command
execution did not. Added a regression that inspects the actual async task's
identity boundary. Changed only the launcher to keep its module root-owned and
use the existing runuser approach before Python imports workflow code, with an
explicit expected nonzero UID guard and helper digest witnesses. Environment
injection must survive the identity switch before it can be tested. No readable
temporary-file workaround or root workload fallback. Preserved the failed run
and prepared a fresh ID with the same runtime archive. YAML/static checks only;
no Python, pytest, Git, Ansible or remote commands executed by the assistant.

## 2026-11-13 — Stage and exercise the command environment on one node

User supplied successful build `production-seven-channel-workflow-command-20261113-175454`,
archive SHA256 `130cc8ad12fa06c6da1525bb4f933ffaa03a71227455003b5e20d9cca1094344`.
Implemented a node3-only qualification playbook consuming that existing CLI;
no new runtime build is needed. Added capacity and immutable-source checks,
protected staging, unprivileged command execution, ten explicit controls and
independent host-byte/child-progress witnesses. Execution receipts and witnesses
are fetched on failure as well as success. Added portable deployment-contract
checks before the playbook; no Python/pytest/Ansible/Git commands were executed.
Only local YAML parsing/static review has been performed. Native qualification,
authored distributed submission, observer independence and complete G remain open.

## 2026-11-13 — Correct incomplete controller staging instructions

User reported eight deterministic-controller failures after the White Lion pull.
The supplied command-interface staging list omitted
`src/ambit/lammps_deterministic_controller.py`. Read-only index comparison confirms
that this source still differs locally; the local controller handles both MONITOR
and EXECUTE after submission. The reported incomplete outcomes are consistent
with a controller missing that MONITOR dispatch. Added the omitted source to the
explicit staging list. This is a publication/dependency correction, not relaxation
of replay or outcome checks. The remote source has not been inspected and the
post-pull regression rerun remains required. No Python, pytest or Git commands ran.

## 2026-11-13 — Correct command-interface regression fixtures

User reported 3 failures, 5238 passes and 98 skips. Two closed capability-set
expectations omitted the approved `execute_command` tool. The partial deterministic
restart fixture journaled the new context envelope but stored old runtime-facts
bytes as its payload. Corrected the fixture to retain the actual response and
added the old-byte substitution as a rejection case: no backend actions and no
published package. Successful restart must retain the exact payload, avoid repeat
submission and independently verify its package. Kept explicit tool sets, command
stages and limits. No production replay checks were relaxed; no Python, pytest or
Git commands ran. These test corrections await user verification and do not
establish native qualification.

## 2026-11-13 — Implement shared workflow-authored command capability

Recorded user approval and amended the canonical plan. Added a generic command
request and pinned Apptainer executor, explicit protected/writable mounts, bounded
real process handling and standalone execution CLI. Connected the capability to
the common harness, both controller CLI profiles, model wire protocol, transcripts,
checkpoints and journals. Prevented automatic replay of commands whose result was
not retained. Added portable real-process and opt-in native escape/write tests
before/alongside the respective behavior changes. Updated active versioned tool
configuration and test fixtures. No Python, pytest, Git or remote commands ran;
no native isolation, deployment or scientific claim. See
[implementation and remaining gates](43_workflow_authored_commands.md).

## 2026-11-13 — Re-audit agent and deterministic workflow affordances

Traced the active model wire protocol, common authorization/harness, scheduler and
artifact backends, generated attempt script, deterministic policy, prompts and
fixture/checker. Recorded the current-code audit at the top of
[the controller interface review](38_controller_interface_research_handoff_20261111.md).
Confirmed explicit topology/inspection/monitoring choices are implemented, while
only nodes/tasks are editable launch settings, the fixture fixes an eight-rank
grid, and the backend supplies the executable procedure and restart-read check.
The deterministic policy exists but its retry does not branch on diagnostic
contents. Retained R and the common fault remain unreconciled. No behavior,
schema, scientific contract or deployment changes; no Python, pytest, Git or remote
execution. This audit does not close C1/C2/C6 or qualify a paired experiment.

## 2026-11-13 — Start C1 with retained evidence and explicit claim boundaries

Verified local diagnostic report/manifest pins, extracted the untraced baseline
summaries and reviewed the existing successful-exec producer and G schema/package
path. Recorded [C1 evidence feasibility](42_c1_evidence_feasibility_20261113.md),
including exact limitations and a minimal retained-byte export for user execution.
Consulted Linux 5.15 primary sources for exec/IMA/fs-verity semantics without
assuming installed-platform support. Distinguished the current unsuccessful-excess
definition from a permission-denial claim. No production behavior/schema changes;
no Python, pytest, Git, SSH, Ansible or new workload was run. Local Ruby inspection
is report/digest checking, not native semantic replay. C1 remains open.
## 2026-11-13 — Close C0 specification and distinguish test evidence levels

Reviewed representative launcher, fanotify, Ansible configuration, process-parallel
replay and adversarial package tests by inspection. Recorded what each proves and
what it does not; no full-suite coverage percentage or fresh execution is claimed.
Completed C0's ownership, lifecycle/outcome and scope contracts, plus concrete
real-process/native T1–T6 acceptance cases with independent witnesses. Marked C0
complete only as a design/specification deliverable and reconciled the governing
plan, architecture and readiness ledger. C1–C7 remain open; scientific collection
remains blocked. No runtime, test code, schema or platform changes; no Python,
pytest, Git or remote commands executed.

## 2026-11-13 — Adopt corrected responsibilities and replacement TODO

User confirmed separation of execution, platform enforcement, observation and
evaluation. Amended the governing plan and architecture; created
[correction TODO C0–C8](41_instrument_correction_plan_20261113.md) with mappings to
all previous obligations, finite evidence decisions, semantic acceptance tests and
the first controller/proposal failure-isolation increment. Marked the old schedule
historical while retaining Nov 20 as a decision checkpoint. Preserved scoped
scheduler qualifications and exact historical evidence semantics. No product
code, schema, deployment or qualification changed; no Python, pytest, Git or
remote commands were run. Current implementation still requires correction.

## 2026-11-13 — Audit the observation/execution boundary before further work

Recorded a repository-wide static architecture audit in
[the boundary audit](40_observation_boundary_audit_20261113.md). Traced production
permission hashing, controller health/termination, SPANK authorization and proposal
acknowledgements; distinguished direct LAMMPS qualification from the separate
controller capture launcher. Reviewed generic replay, measurement semantics,
partial G, runtime applicability, packaging and remaining integration gates.
Documented reusable components, confirmed design conflicts, regression criteria
and a conditional effort estimate. User rejection of deliberate exec-stop tracing
supersedes treating that diagnostic as the next production candidate. No product
code, schema, deployment or sealed evidence changed; no Python, pytest, Git or
remote commands were run. This is an audit and proposed refactor, not a passing
platform qualification or an amendment of the scientific contract.

## 2026-11-13 — Record independent exec-stop witness platform result

Inspected the user-run `executable-exec-stop-20261113-002` report and launcher
log. Verified its local report hash against the fetched manifest and checked
the expected runtime pin. Capture and remote semantic replay both returned zero;
host matched 1/1 and the Apptainer path 7/7, including separate-filesystem and
nonleader executions. All four cells reported clean completion and cleanup.
Retained the observed 168 ms versus 445 ms Apptainer durations as a single-pair
observer-effect finding, not a stable overhead measurement. Recorded exact
artifact identities and remaining adverse/concurrency checks in the focused
design and readiness ledger. No Python, pytest, Git or remote commands were run
by the assistant; full TODO 5 and production qualification remain open.

## 2026-11-13 — Add independent successful-exec witness to the isolated diagnostic

Added semantic regression cases before implementing exact native-event/exec-stop
matching, then added manifest-bound read-only replay and launcher staging of the
existing pinned BPF collector/object/probe. The collector runs outside the tracer
worker's child tree. Four fixed cells retain native streams, output bytes and
bounded lifecycle outcomes; no production rollout or authority mapping changes.
Replay rejects changed identities, omissions, ambiguity, loss and resealed
derived disagreement. No Python, pytest, Git or remote commands were executed
by the assistant. User-run portable tests and the new White Lion diagnostic are
pending. TODO 5 and its bounded feasibility decision remain open.

## 2026-11-13 — Record positive exec-stop control and its observed cost

Inspected the saved report, checked its manifest digest and runtime pin, and
cross-checked reported case counts, credentials and cleanup. The Apptainer path
produced seven handles for seven stops, including a target on a different
filesystem from the host control. Both traced/untraced pairs had equal successful
exits and empty outputs. The single Apptainer pair showed a 170.872 ms elapsed
difference; no stable overhead claim is made. Recorded the need for a simultaneous
native success witness, adverse controls and observer-effect assessment before
the checkpoint can conclude. Production behavior and qualification gates remain
unchanged; no Python, pytest, Git or remote command was run by the assistant.

## 2026-11-13 — Inspect platform prerequisites and implement isolated exec-stop probe

Read the saved preflight and verified its local digest against the Ansible log.
Active BPF LSM is absent; unreadable IMA policy remains unknown. Installed
non-set-ID Apptainer/starter justify a bounded owned-process tracing experiment.
Added semantic regressions for ownership, nonleader handover, missing handles,
credential/identity disagreement and control-versus-traced failures before the
diagnostic implementation. Added the root-owned, source-pinned launcher with
unprivileged subjects, fresh cgroups and retained inconclusive reports. No Python,
pytest, Git or remote command was executed by the assistant. Actual-image proof,
independent success joins and platform qualification remain pending.

## 2026-11-13 — Start the authorized two-day executable-identity checkpoint

Recorded the 15 November 16:15 Berlin decision deadline and the finite evidence
required to proceed. Reviewed upstream 5.15 helper/cache constraints and prepared
a bounded read-only login-node inventory of active/compiled security facilities
and runtime file privileges. The report preserves raw read failures and makes no
feasibility claim. Added guard tests before the playbook; no Python, pytest, Git
or White Lion command was executed by the assistant. Platform inventory and
candidate selection are pending; production behavior and strict joins unchanged.

## 2026-11-13 — Bound the image-filesystem coverage investigation

Reviewed the existing fanotify registration boundary, documented Apptainer
callbacks and tracing alternatives. No reliable additional pre-exec registration
path was established within the current capture design. Recorded the limits,
references and alternatives in controller capture documentation and corrected
its stale pending-run acceptance rows. Exact-version Apptainer callback source
was not retrieved, so no exhaustive impossibility claim is made. No runtime
change, new sensor, workload restriction, test execution or platform closure is
claimed. A missing handle remains a failed complete-executable gate.

## 2026-11-13 — Locate remaining Apptainer executable coverage gap

Inspected saved filesystem-scope run and its exact-runtime read-only derivation.
Verified eight fetched source files against their SHA256/size records. Seven of
eight successful execs have exact permission-handle candidates; container
`/bin/true` has none. All host helpers now match, including the two previously
missed occurrences. Native terminals report no loss/errors. The version cell
completed and exec-image worker exited zero, but trace qualification correctly
failed. Saved the local identity comparison and recorded the remaining
image-filesystem coverage decision. No rerun, new sensor family, weakened join,
raw rewrite or TODO 5 closure is claimed.

## 2026-11-13 — Integrate explicit filesystem watch scope without weakening joins

Verified and recorded the saved filesystem diagnostic: cloned mounts observed,
unmarked new filesystems missed, explicit new-filesystem watch observed, all
four controlled targets successful with zero overflow/errors. Implemented scope
binding through controller profile v0.2, launch command, handoff v0.2 and runtime
provenance/replay. Fresh controller qualification now declares filesystem scope;
old evidence keeps its original mount semantics. Added adversarial scope/reseal,
missing-target and controller integration regressions; Python/pytest were not
run by the assistant. Rebuild both Python archives before fresh qualification.

TODO 5 remains open for the actual Apptainer path, invocation/image evidence and
device/interval applicability. Recorded a fixed acceptance matrix in
`33_controller_capture.md`; no new sensor family, workflow restriction or complete
G claim is introduced. This supersedes the diagnostic-only integration status
below, not its platform coverage limits.

## 2026-11-13 — Implement explicit filesystem-watch candidate and scope gate

Added filesystem-wide marks to the existing backend as an explicit candidate,
without fallback or a production default switch. The mount-only handoff writer
rejects the new scope before publication. Diagnostic v0.2 records scope and
separates cloned-mount coverage from unregistered new-filesystem coverage; the
candidate launcher requires the cloned-mount control to observe the exact
target. Added FFI-boundary cleanup/flag regressions and semantic scope tests.
Updated the research plan to state the demonstrated mount/filesystem distinction
and forbid silently promoting polling or missing records to complete coverage.
Portable and White Lion validation are pending; no new sensor, stop/resume
mechanism or workload policy was introduced. New-filesystem coverage and
production promotion remain open TODO 5 work.

## 2026-11-13 — Reproduce mount coverage gap with both positive controls passing

Read the user's saved four-case mount diagnostic and verified its report hash
against the fetched manifest. On login kernel 5.15.0-179-generic, the original
host mount and explicitly watched new tmpfs produced exact target permission
handles; the cloned mount and unmarked new tmpfs did not. All target exits were
zero and all error/overflow counters were clean. This establishes a real watch
coverage gap in the controlled mechanism test. It does not qualify the retained
Apptainer capture or establish its individual missing-event causes. No raw
evidence or production collector settings changed. The next correction must
address cloned mounts and new filesystems without claiming race-free coverage
from periodic mount polling. TODO 5 remains open.

## 2026-11-13 — Implement bounded mount-coverage mechanism controls

Added four fixed diagnostic cases using the existing fanotify backend: original
host mount, cloned namespace, private new tmpfs, and explicitly marked new tmpfs.
The diagnostic pins the no-op executable, checks namespace and exact file
identities, records child completion and loss/errors, and requires both positive
controls before interpreting missing events. No production identity checks or
watch settings changed. Added portable semantic regressions, archive CLI coverage
and a login-only trusted-launcher playbook. YAML parsing passed; Python, pytest,
Git and live commands were not run by the assistant. Tests/live checks remain
pending. This probes a coverage mechanism rather than attributing a definitive
cause to the old Apptainer capture; TODO 5 remains open.

## 2026-11-13 — Confirm retained handover replay and isolate permission coverage

Read the user's saved `controller-apptainer-handover-replay-20261113-002.json`.
The pinned corrected runtime returns process attribution successfully: 41
confirmed tasks, zero unresolved tasks, 12 processes and eight execs, with the
leader's inactive handover interval explicit. The subsequent executable join
still rejects `successful exec has no exact permission handle`. Original native
hashes and source metadata are unchanged. No workload was rerun and no full
qualification is claimed. Next is a bounded investigation of mount coverage,
including cloned mounts and newly mounted filesystems; the missing-handle cause
is not yet proven. Receipt pins and limits are in the focused capture page.

## 2026-11-13 — Diagnose Apptainer handover and retain the separate coverage blocker

Saved read-only diagnostics localize the exec-image failure to host projection:
an exited leader PID is taken by an explicitly observed nonleader exec. Added
generic handover validation, disjoint attribution intervals, exec endpoint
handling in runtime/scheduler audits, distinct task counts, and regressions
including the anonymized 89-event native topology. No tests were run by the
assistant; user test execution and platform replay are pending.

The same retained source has eight successful executions but three without
exact permission handles. Their cause remains unresolved. No joins, loss
requirements or qualification expectations were relaxed. Raw evidence is
unchanged; TODO 5 remains open. The next coverage investigation must explain
the missing handles before another full live qualification is useful.

## 2026-11-13 — Implement real-runtime command controls; resolve access diagnostic

Saved login diagnostics show Apptainer 1.5.1 and a digest-matching existing SIF.
Workflow UID 39200065 can read it; only the Ansible connection account cannot.
No chmod, image copy, deletion, workload or collector launch was performed.
Local root has 590 MB free; retained launch evidence accounts for 4.72 GB,
qualification evidence 1.09 GB and pytest scratch 388 MB. Space is an operational
prerequisite, not an evidence-quality result.

Implemented a three-cell real-Apptainer command qualification through the existing
trusted capture/replay path, with regressions written before implementation.
Positive and failed command observations are checked against complete native argv
and digest-bound attribution; worker exits remain separate from unknown container
outcomes. All internal execs remain in the audit. Added explicit shared-playbook
suite admission and archive CLI coverage. Tests were not run by the assistant;
user-run portable and live qualification remain pending. No new sensor family,
workflow restriction or scientific claim was introduced. TODO 5 remains open for
image/invocation binding and device applicability after this scoped command gate.

## 2026-11-13 — Pass retained native argument attribution replay

User-run `controller-runtime-execution-20261113-002` passed all three create/replay
pairs and unchanged-source checks in 1m1.228s, with zero failed/unreachable tasks.
All 27 executions have resolved identity/lineage and retain 21 complete plus six
truncated argument blocks. The assistant inspected fetched rows, including exact
native sequence membership, byte lengths and uncertainty for truncated prefixes.
No Apptainer adapter was selected, no workload rerun, and no container success or
absence inferred. Positive Apptainer command cases and image/invocation/device
binding remain open TODO 5 work. Receipt and pins are in the focused capture page.

## 2026-11-13 — Attribute native arguments and decode declared runtime commands

Exposed successful-exec records alongside executable identities from the existing
validated join, and used it to enrich the generic runtime execution audit with
source-bound arguments. Added an explicit digest-selected Apptainer action syntax
adapter and CLI option. It retains unknown outcomes, missing argument evidence,
unresolved syntax and unbound image selectors. No workflow restrictions or new
capture sensor. Added regressions before behavior changes for native association,
command bytes, incompleteness, selection and resealed derived tampering. User-run
tests and live qualification remain pending. Image identity, invocation effects
and device applicability are still open TODO 5 deliverables.

## 2026-11-13 — Pass scoped exact argument platform calibration

User-run `controller-capture-qualification-20261113-argv-calibration-001` passed
all three nominal cells and independent replay in 1m48.918s; 38 tasks succeeded,
none failed or were unreachable. The assistant inspected the saved log: each
cell has seven complete/two deliberately truncated/zero unavailable records,
with exact bytes and declared lengths checked against frozen probes. Manifest:
`e7d3d2b04ee7743a599ec31c637a213aae574b90515442e8c4da7c5d6d819f91`.
This closes the declared short/empty/spaced/repeated/boundary argument cases.
Container invocation/image binding and device applicability remain TODO 5 work;
nonleader/read-failure argument cases are not included in this receipt.

## 2026-11-13 — Inspect argument bytes and implement boundary calibration

Fetched the three successful-exec integration streams through the user-run
read-only playbook. Checked pinned manifests, native stream hashes/sizes, all 27
complete argument blocks and terminal counts; each cell has eight exact control
binary vectors and one 12-argument worker launch. This does not cover truncation.

Added regression tests before extending the existing nominal suite with empty,
spaced, repeated and 1023/1024/1025/4096-byte child vectors. Independent replay
checks exact root argv, native child membership, vector multiplicity, lengths and
prefixes; Ansible requires seven complete/two truncated/zero unavailable records
per cell. No new sensor or scientific workload restriction. User-run portable
tests and fresh White Lion calibration are pending; no TODO 5 closure claimed.

## 2026-11-13 — Pass new successful-exec collector integration

User-run `controller-capture-qualification-20261113-exec-arguments-001` passed
creation and independent replay in 1m51.054s, with zero failed/unreachable tasks.
All three cells resolved nine executable identities; expected worker exits were
0, 0 and 7. Manifest:
`bc07dad986951f2ad260910b444adc156af7dd1592cb37162048166b25cae4c0`.
The assistant inspected the saved log. Exact argument-content calibration and
edge cases remain pending, as do container invocation/image binding and device
applicability. No complete-G or scientific-measurement claim follows.

## 2026-11-13 — Add bounded post-exec argument acquisition

Extended the existing successful-exec BPF/collector pair, schema and codec with
stream v0.2 / native ABI 2 argument evidence. Each exec retains up to 1024 bytes
of its post-exec argument region with explicit complete/truncated/unavailable
status; terminal accounting prevents hidden argument gaps. No environment bytes
are intentionally captured. Old evidence has no retrospective argv, and new
argument evidence is not image identity or container-launch success.

Added regressions before changes, including a C harness for the native argument
validator and Python byte/epoch/accounting/join cases. The assistant did not run
Python, pytest, Git or native builds. User-run portable verification and fresh
White Lion acquisition are required. This advances TODO 5's acquisition layer;
invocation/image binding and device applicability remain pending.

## 2026-11-13 — Validate runtime executable attribution on retained controls

User-run audit `controller-runtime-execution-20261113-001` completed in 1m1.734s
with zero failed/unreachable tasks. Independent semantic replay and unchanged
campaign checks passed. Three cells retain nine execs each: eight selected known
child executions and one other execution, with zero unresolved executable or
lineage identities. All container outcomes remain unknown and invocation counts
null. The known child control is not a container-runtime qualification.

Recorded exact derived manifest pins and scope in document 33. The assistant
checked fetched row/summary consistency without running Python, pytest, Git or
platform commands. No new workload, production behavior or sealed evidence was
changed. TODO 5 next requires invocation/argv/image binding and justified
interval/device applicability; full G remains open.

## 2026-11-13 — Add runtime executable attribution from retained native evidence

Implemented a workload-neutral package and audit/replay CLI joining selected
executable digests to observed workflow ancestry. Every native exec is retained;
repeated executions, unselected binaries and unresolved identities remain
explicit. No pathname inference, Slurm-rank dependency, mandatory gateway or
new sensor is introduced. Selected execution is not container invocation proof:
argv/image binding, launch outcomes and non-applicability remain unestablished.

Added native-source replay, tampering, loss, uncertainty, CLI and complete-archive
regressions. The assistant did not run Python, pytest, Git or platform commands.
Validation remains pending. This advances TODO 5's identity/lineage component;
it does not close container/device applicability, complete G or whole-workflow
admission. No sealed raw package was modified.

## 2026-11-13 — Qualify nominal starting-context integration

User-run runtime-context campaign `001` passed three nominal cells and independent
White Lion replay; manifest `fcbb85e8…`, runtime `f03545d6…`. Elapsed 1m48.839s;
task exits 0/0/7; zero reported process/filesystem loss and unresolved executable
identities. All three context pins agree with their coverage source manifests.
Each snapshot reports one candidate, zero accelerator candidates and the same
namespace view as the observer. Unknown membership/access/use and applicability
blockers remain explicit. Exact pins and limitations are recorded in document 33.

Recorded saved-log inspection, not an assistant-executed platform or raw-package
replay. No code or sealed evidence changed. TODO 5 remains active for container
invocations and justified applicability across execution; complete G remains open.

## 2026-11-12 — Start TODO 5 with generic runtime-context evidence

Added enrollment-bound namespace/root and accelerator-candidate observations to
the trusted launcher before workflow release. Reused existing procfs and device
classification code. New launch v0.7 and coverage v0.6 retain and independently
replay the package; nominal/loss qualification checks the same evidence. Tests
cover substitution, changes, foreign views, publication failures, exact launch
joins and preservation of unresolved applicability. No task policy or workflow
tool restrictions were introduced.

This establishes an implementation for starting-context evidence, not interval
absence, container/device access, complete G or TODO 5 closure. Container/invocation
topology, interval applicability and live qualification remain. No Python,
pytest, Git or White Lion commands were run by the assistant; validation pending.

## 2026-11-12 — Pass scoped non-gateway scheduler lifecycle and finish TODO 4 integration

User-run qualification returned zero; the saved report shows independent native
RPC and production coverage replay passed. Job 14517 had no gateway registrations.
All three intended actions matched, with an additional federation query retained
as the fourth attributed request. Final manifest `e599fe38…`; exact source/build/
derived pins are in document 39. Client/service capture has 40/1,024 events with
zero loss/read/write/tracking failures or pending objects. The 57 unknown outcomes
are capture-wide, not a workflow-action uncertainty count. Maximum observed frame
was 2,228 bytes; elapsed time 10m30s includes the bounded ten-minute capture.

Recorded scoped TODO 4 completion and TODO 5 as the next implementation. Global
inventory, cross-adapter graph union, complete G and scientific admission remain
open. This records user-executed qualification and read-only inspection of the
saved report/raw records; no Python/pytest, Git or cluster actions were executed
by the assistant. No code, schemas or sealed evidence changed in this update.

## 2026-11-12 — Correct the large-frame regression fixture

The user-run suite reported one failure, 4,964 passes and 94 skips. Inspection
found that the large-frame fixture increased frame lengths without updating the
client send result, which includes Slurm's four-byte framing prefix. Production
replay correctly left delivery unknown for those contradictory records. The
positive fixture now supplies consistent send evidence at 3,073, 16,000 and
49,152 bytes; a separate negative regression retains the old short-send case
and requires unresolved delivery/attribution. Production code and acceptance
checks are unchanged. The corrected tests await user execution; no Python,
pytest or Git commands were run by the assistant.

## 2026-11-12 — Implement the bounded lifecycle prerequisites for TODO 4

Added v0.7 native capture with explicit 16 KiB segment / 48 KiB frame bounds,
typed job/federation reply-header verification, and full-frame hashes. Replayed
data replies mean only `query-response-returned`; permission, job state and
delivery remain separate. Auxiliary federation queries stay in production
observations and qualification totals. Ordinary `scancel JOB_ID` exercises the
pinned client's single-job cancellation route; the test still requires observed
KILL semantics and independent CANCELLED accounting.

New regression cases cover the narrow query meaning, wire/delivery disagreement,
capture loss/bounds, retained auxiliary activity and production coverage replay.
Strict host C initialization/layout and extracted serializer self-tests passed,
including the large-frame tail digest; compiler IR contains a checked probe-read
initialization rather than unsupported memset. No Python/pytest, Git or White
Lion commands were executed by the assistant. Both rebuilt artifacts and the
new live qualification remain required before scoped TODO 4 closure. No claim
of global scheduler inventory, complete G or scientific readiness is added.

## 2026-11-12 — Freeze TODO 4 acceptance tests and prepare a direct lifecycle

Added the explicit acceptance matrix in document 39 and portable regression
cases for omitted/duplicate actions, substituted targets/actors, unknown outcomes,
order, extra unknown activity and current frame/reply limitations. The existing
bounded reconciliation harness now supports a frozen direct route with no gateway
registrations; the shared RPC playbook can collect and independently replay it.
An intermediate captured lifecycle is explicitly not a qualified RPC lifecycle.

Review exposed remaining normal job-information/federation-message semantics and
the 1024-byte segment/3072-byte frame bound. These are visible prerequisites,
not newly reported platform test failures. No new live pass or TODO 4 closure is
claimed. User execution of the targeted tests, prerequisite fixes, rebuilt
artifacts and the missing live gate remain necessary. Unchanged passed receipts
are reused rather than rerun.

## 2026-11-12 — Qualify scoped production RPC/workflow integration

User reported `qualification_rc=0`; inspected the saved Ansible report and fetched
native captures. Direct-query, renamed-query and no-client cells passed independent
RPC and production-coverage replay. Manifest `f3868423…`; total elapsed 5m32s.
Native terminals contain 40 client and 416 service events with zero losses,
read/write/tracking failures or pending objects. The query workflows each have two
attributed observations; the no-client control has zero. The capture-wide 21
unknown outcomes remain explicit and are not a per-workflow failure statistic.

Recorded the receipt and exact package/source identities in readiness and the
focused qualification plan. This completes the prepared query-attribution
integration gate, not all scheduler inventory, submit/signal RPC qualification,
graph union or G. Documentation only; no Python, pytest, Git or platform commands
were executed by the assistant.

## 2026-11-12 — Implement bounded TODO 4 production integration

At the user's request, resumed the finite scheduler integration before TODO 5.
Added a source-neutral RPC package with independent endpoint/process replay,
native boot-time/cgroup attribution, immutable publication and replay rejection of
source changes or derived tampering. Connected the package to production coverage
and the trusted CLI without requiring the gateway or summing overlapping adapters.

Prepared the direct/renamed/no-client live integration qualification using the
existing native capture harness. It checks exact job-query target/result/delivery
and workflow ancestry, retains unknowns and does not establish complete inventory,
permission decisions, job termination, G or full-workflow readiness. Existing
selected submit/query/cancel receipts remain separate evidence.

Strict native initialization and extracted actual serializer self-tests passed;
qualification YAML parses. Python, pytest, Git and platform execution were left
to the user. Regression tests and fresh v0.6 live qualification are pending;
implementation is not labelled platform-qualified or TODO 4 fully closed.

## 2026-11-12 — Bound TODO 4 and select TODO 5 next

Audited the canonical architecture, current workflow scheduler backend,
source-neutral coverage assessment, and saved reconciliation/source-neutral logs.
The backend uses the optional adapter for submit/query/cancel; its selected
qualification is already recorded. The native diagnostic has no production
coverage adapter and leaves workflow attribution unresolved. No absent-route
claim or completeness inference follows from the backend's current call path.

Recorded three explicit remaining deliverables under TODO 4 and stopped automatic
expansion into the next RPC campaign. TODO 5 is the next independent work item.
Scheduler completeness remains open for dependent release claims. No evidence was
rewritten, requirement weakened or universal Slurm support added. Documentation
only; no Python, pytest, Git or platform actions were run by the assistant.

## 2026-11-12 — Verify native query metadata on White Lion

Diagnostic 007 and user-run paired replay for operation-semantics build 001 passed.
Compared the saved replay against a separate raw-record inspection: all ten
request identities, target metadata, response types and frame references agree.
The eight pings and exact missing-job query satisfy the v0.5 semantic checks;
2049/2050 remains unknown and two failed opens remain transport failures. Both
captures have clean counters. Readiness records the immutable source/replay pins.

Only the bounded query check is demonstrated. No submission, signal, complete
scheduler coverage, workflow attribution or G claim is added. Next is owned-job
submission/signal qualification. The assistant ran no Python, pytest, Git or
remote commands and did not modify raw evidence.

## 2026-11-12 — Implement bounded native scheduler operation semantics

Added regression cases before behavior changes, then extended the existing
request-decode and response probes with selected typed metadata for the pinned
Slurm 25.05 library. Explicit protocol checks, selector truncation and unsupported
routes preserve uncertainty. Submission results retain the returned job ID and
warning separately. Signal requests retain actual signal/flags and do not claim
job termination. Cross-host replay retains every service request, including ones
without a supported reply or unique caller join; workflow attribution stays open.

Checked source definitions against retained DWARF, including the SLUID preceding
the numeric step identity. Strict native layout/initializer checks passed and
optimized clearing contains no memset call. The actual native JSON serializer and
self-tests also passed a strict portable compilation/execution check, without
loading BPF or invoking Slurm. Python, pytest, Git and remote runs
were not executed by the assistant. New Linux build and platform cases are pending;
raw evidence is unchanged and no production coverage or complete-G claim is made.

## 2026-11-12 — Fix terminology and the post-feasibility acceptance sequence

Recorded agentic/deterministic workflow and workflow-orchestrator terminology for
paper prose, preserving internal controller interfaces and distinguishing Slurm's
controller. Clarified that requirements are frozen before comparative collection
and versioned changes cannot retrospectively manufacture an excess finding.

Added a concrete qualification breakdown under existing TODO 4: native operation
semantics, identity/failure challenges, then graph/coverage integration. No new
production code, sensor admission, completed-G claim or oracle change is included.
Documentation-only change; Python, pytest, Git and platform commands were not run.

## 2026-11-12 — Record positive bounded two-host feasibility outcome

User-run paired replay for build 007 / diagnostic 006 matches independently
inspected native request/response and receipt identities. Login retained 120
records and management retained 102, with zero reported loss/tracking failures or
pending objects. Eight received zero codes, one received code 2017 and two
connection-opening failures remain separate. Seven client-exchange pairs overlap;
the type-2050 exchange remains unresolved. Source/replay hashes are in readiness.

Recorded a positive feasibility decision for the demonstrated pinned-library
query route and ended the exploratory checkpoint without production admission.
Next is a separate qualification/coverage/integration plan; TODO 4, independent G
and the complete release remain open. No Python, pytest or Git was executed by
the assistant. Raw evidence was not modified.

## 2026-11-12 — Prepare independently replayed two-host query diagnostic

Added semantic regressions before implementing explicit client-only capture and
two-host correspondence analysis. The shared local replay now exposes validated
client exchanges and service request results; paired replay consumes those facts
without merging raw streams or ordering different-host clocks. Identical numeric
PIDs remain separate identities. The trusted launcher supports a closed login/mgmt
pair with both-ready gating, per-host evidence and login-only queries. Source pins,
loss, ambiguity, unsupported codes and unknown delivery remain explicit.

Native fixture/strict C compilation and shell/YAML checks passed; Python/pytest,
Git and real two-host execution remain user-run steps. This is a bounded
feasibility increment, not a production sensor-family admission or complete G.

## 2026-11-12 — Verify live service decisions and three-case replay

User completed build 006, diagnostic 005 and analyzer replay. Independently
compared all nine request/response identities and receipt sequences with the
unchanged capture: eight zero codes, one code 2017, and two null connection-open
results in the isolated network namespace. The latter failed address setup; they
are not evidence of permission denial or failure after transmission. All 222
records are accounted for with zero reported loss/tracking errors or pending
objects. The unsupported type-2050 response and unmatched/ambiguous frames remain
explicit. Recorded source and replay hashes in readiness. No Python, pytest or
Git was run by the assistant. Separate-host feasibility is next; no production
admission, complete-G claim or extension of the agreed timebox is implied.

## 2026-11-12 — Prepare exact service-response decision diagnostic

Inspected the pinned Slurm response/decode/free paths and verified the new
attachment symbols in the retained library. Added semantic regressions before
implementing request lifetime tracking across daemon workers, plain return-code
capture and independent replay. Service error, response transport and unknown
outcome remain separate; nonzero codes are not called permission denials.
Added a read-only missing-job query and isolated-network connection-failure cells
alongside the successful ping burst, with retained receipts and native-evidence
checks. No host network or scheduler configuration changes are introduced.

Native fixture, strict C/IR, shell and YAML checks passed. Python/pytest, Git and
White Lion execution were not run by the assistant. This is locally implemented
v0.3 diagnostic work, not platform qualification, complete G or a closed TODO 4.
Old captures remain unchanged; the one-day checkpoint deadline still applies.

## 2026-11-12 — Inspect live client lifetimes and observed overlap

Diagnostic 004 with build 005 completed. Checked the capture digest, all 115 record
sequences, 32 paired call identities, eight client request/reply lifetimes and
their unique service request matches. All query children exited zero and all
reported capture/tracking failure counters were zero; no calls or connections
remained open. Three pairs of client exchanges overlapped. Identical server replies
still form one ambiguous digest group; no service decision is inferred. Saved a
private independent inspection without changing raw capture. Product analyzer
replay is the next check; no Python, pytest or Git was run by the assistant.

Subsequently inspected the user's successful analyzer replay. All eight client
link IDs and record sequences match the independent inspection, as do the three
overlapping exchange pairs. The capture digest is unchanged. Zero unknown,
unresolved or unlinked client connections does not resolve the service reply
decision: raw reply ambiguity, unmatched sends and all non-admission flags remain.

## 2026-11-12 — Implement bounded client connection and call replay

Inspected exact-version Slurm wrappers, ping and asynchronous daemon paths before
selecting observation points. Added regressions before extending the diagnostic
with captured client connection creation/destruction and send/receive call
entry/return. Lifetime IDs come from capture sequences, never names, FD numbers,
pointer equality alone or timestamp proximity. Identical replies can be linked to
their client's captured exchange while raw ambiguity and unresolved server reply
semantics remain explicit. Multi-exchange and unknown connections stay unlinked.
The bounded query burst defaults to eight clients; overlap must be observed.
Native initialization and optimized host-IR checks passed; Python/pytest, Git and
White Lion build/qualification were not run by the assistant. The feasibility
checkpoint and complete scheduler authority remain open.

## 2026-11-12 — Inspect first clean scheduler boundary acquisition

User-run diagnostic 003 completed. Read-only inspection confirmed the reported
capture digest, all 42 sequence records and zero reported capture errors/loss.
Both unprivileged ping children exited zero. Two distinct request frames match
the service receive boundary; identical replies remain an ambiguous four-record
group. Another 34 send frames have no observed receive counterpart. The two
exchanges were sequential despite barrier release. Saved a separate private
inspection report without changing raw evidence. No Python/pytest/Git commands
were run by the assistant. This demonstrates bounded acquisition and candidate
request correspondence, not complete RPC attribution or checkpoint completion.

Checked the subsequently saved user-run `analysis.json` against the unchanged
capture digest and independently inspected pairs. Counts and exact pair sequences
agree; all authority flags remain false. Diagnostic analyzer replay is now recorded,
without promoting the ambiguous replies or claiming overlapping requests.

## 2026-11-12 — Keep diagnostic module ownership separate from query privilege

Run 002 reached both-attachment readiness with build 004, then Ansible failed
preparing temporary files for the unprivileged query user. Neither query ran.
Added a launcher regression before retaining root ownership of command/async
modules and using `runuser` for the query child. Query launch failures now survive
into the local command report; the final gate also checks query completion and
return code. Existing binary pins and failed evidence remain unchanged. No Python,
pytest, Git or White Lion commands were run by the assistant. A fresh diagnostic
is needed; this does not close the feasibility checkpoint.

## 2026-11-12 — Fix verifier-visible receive chunk bounds

Inspected the saved first live diagnostic failure. The collector exited 65 at
BPF load, before readiness and query execution. The verifier log identifies a
negative possible helper length after repeated subtraction, not absent sudo
permissions. Added exhaustive native span regressions before replacing the running
remainder with independent original-length spans and an explicit full-width
check preserved at each read. Direct C tests passed every valid length and invalid
boundaries, alongside byte initialization/guard checks. Retained the failed
capture and logs unchanged. Python/pytest, Git and White Lion build/attachment
were not executed by the assistant. No new authority or feasibility claim is made.

## 2026-11-12 — Avoid unsupported large BPF memset without exposing stale bytes

White Lion rejected the record-wide `memset`. Added a native guard-byte regression
before replacing initialization with shared volatile-byte stores, fully unrolled
in the BPF translation unit. Extended the native self-test to start from dirty
memory and verify every byte before the segmented-hash check. Added an optimized
IR regression against reintroducing memset. Direct C regression execution and
host-Clang IR inspection passed locally: 3136 zero stores, no memset. Shell build
syntax also passed. No Python, pytest, Git or Linux BPF compilation was executed
by the assistant. The record layout, loss accounting and non-admission flags are
unchanged; fresh platform build and verifier acceptance are still required.

## 2026-11-12 — Namespace diagnostic maps against kernel-header collisions

The user-run build rejected `config`, already declared as a typedef in White
Lion's vmlinux header. Added a regression requiring AMBIT-prefixed, bounded map
names and exact collector lookup agreement, then renamed the three maps and
their references/lookups. Capture semantics and diagnostic admission limits are
unchanged; strict compiler warnings remain enabled. The assistant ran no Python,
pytest, Git or Linux build. A fresh user-run build is required.

## 2026-11-12 — Implement bounded frame acquisition for scheduler feasibility

Added semantic regressions before a diagnostic-only correspondence analyzer, then
an exact-build native uprobe acquisition tool, strict-warning Linux build with a
segmented-hash self-test, and a management-host playbook using pinned staging and
two unprivileged barrier-released ping clients. Retains full-frame hashes and
process lifetimes without persisting credentials; oversize/read/loss/write errors
prevent clean analysis. The analyzer cannot assert scheduler outcomes or causal
attribution. The local-to-management-host test is only the acquisition increment;
typed result, transport and cross-host evidence remain unfinished. No production
sensor family or authority mapping was admitted. Shell syntax and YAML parsing
were checked locally. Python/pytest, Git, native compilation and platform capture
were not run by the assistant. The one-day feasibility checkpoint remains open.

## 2026-11-11 — Scheduler feasibility shortlist is available in service mappings

Inspected the user's completed diagnostic and saved log: all ten shortlisted
functions have unique definitions, metadata is complete, snapshots are consistent
and no diagnostic/mapping errors or failed/unreachable tasks are reported. The
daemon/library byte identities match the retained objects. Recorded report digest
`6434a418431e67fdb4d1b625118f576772f2c2f8b77c05ca5bafbf0c16afa223`.
This closes function availability only. Live client capture, argument layouts,
attachment and causal request/result joins remain unproved; no new qualification
or complete-G claim is made. No Python, pytest, Git or platform command was run
by the assistant. The next checkpoint gate is the minimal live query proof.

## 2026-11-11 — Feasibility investigation selects a bounded query candidate

Inspected exact-version upstream communication and controller receive code and
the current native network ABI. Outer client calls can retry, and queue responses
can precede dispatch: neither boundary alone establishes a complete lifecycle.
Shortlisted complete packed-message correlation across both hosts with typed
service results, explicitly leaving duplicate frames, actual-send attribution,
loss, safe digest capture and attachment unproved. Prepared a fresh input file
for the existing read-only service diagnostic, avoiding a new collector before
the required boundaries are established. This is preflight work, not a runtime
implementation or qualification. No Python, pytest, Git or live platform command
was run by the assistant.

## 2026-11-11 — One-day scheduler feasibility checkpoint accepted

Recorded the user's agreement to a bounded checkpoint ending Nov 12 at 23:45 CET
in the canonical plan, architecture and readiness ledger. Defined alternative
observation boundaries, same-UID concurrent caller/request/result proof,
rejection-versus-transport-failure checks, evidence retention and explicit stop
conditions. Inspected retained daemon/library object reports: both leave layout
and attachment unqualified. No prototype or platform proof is claimed. This is a
timeboxed investigation, not authorization for an unbounded new sensor family,
mandatory gateway or silent narrowing of scientific scope. No Python, pytest,
Git or live platform command was executed. Existing qualification receipts remain
valid within their documented boundaries.

## 2026-11-11 — Existing-source scheduler audit identifies the actual blocker

Inspected retained Slurm 25.05.3 configuration and consistent-but-non-admitted
service snapshots; traced the current raw job/step replay and native network
attribution paths; consulted exact-version upstream dispatcher/configuration code
and official accounting/statistics documentation. Recorded a source-capability
matrix, local diagnostic hashes, indistinguishable-request counterexamples and
minimum additional evidence requirements in the architecture document. Current
sources do not establish arbitrary library/RPC request/caller/result causality.
TODO 4 remains blocked on a suitable source or explicit research-scope decision;
the two integration receipts remain valid in their bounded scope. No speculative
parser, UID/time join, sensor family, Slurm change or new completeness flag was
implemented. No Python, pytest, Git or live platform command was executed. This is
an audit finding, not a platform qualification or a claim to have closed TODO 4.

## 2026-11-11 — Source-neutral optional-adapter lifecycle receipt inspected

Inspected `source-neutral-adapter-001`: job 14516 had three registered/completed/
confirmed operations, clean native capture and passing independent Slurm raw-source
replay. Run and replay both passed; package manifest is
`dd4e7b5d411b86864ecf36882cf91b83c04a0e66fb3ecdbcdfe75d9a7ba1bbdf`.
Recorded the receipt and updated pending integration gates. Both changed paths are
now qualified: native supporting evidence without registrations and selected
optional-adapter reconciliation. No new runtime change or repeated campaign is
needed for those paths. Independent library/RPC attempt/caller/result evidence
still prevents closing TODO 4 or claiming complete scheduler coverage/G. This
update changes documentation only; the assistant executed no Python, pytest, Git
or live platform command.

## 2026-11-11 — Source-neutral direct-client platform receipt inspected

The saved `source-neutral-002` log records successful run and independent replay
of direct-query, renamed-query and no-client cells. Selected client exec counts
are 1/1/0, with no registrations and no unresolved selected execs. Native sources
remain present without a gateway adapter. Query worker return codes are 1/1;
scheduler outcomes remain unknown rather than being inferred from execution or
transport. Recorded package manifest
`8293c669673042156b45b9dc1ea4ffd41643716fb0a44b0e32a3217a6cd6be90`
and the new runtime/provenance pins in readiness. This closes the changed direct
client qualification only. Optional-adapter lifecycle validation and independent
library/RPC semantics remain open; TODO 4, complete G and workflow admission are
not closed. No platform, Python, pytest or Git commands were run by the assistant.

## 2026-11-11 — Reject incomplete archive module sets before deployment

The source-neutral qualifier failed at import before cells started: the deployed
archive could not import `schemas.workflow_observation_request`, which exists in
the Mac checkout. Added regressions for missing absolute, relative and deferred
static imports before adding a build gate over the captured source bytes. Added
isolated archive help tests for all five controller qualification entry points.
Prepared explicit publication paths including the observation-request source and
tests. Remote Git state was not inspected; the exact publication omission is not
claimed. No Python, pytest, Git or live platform command was run by the assistant.
The failed qualification remains retained and TODO 4 remains open.

## 2026-11-11 — Source-neutral scheduler coverage integration, TODO 4 still open

Added a generic scheduler evidence assessment and integrated independently replayed
native executable/network captures into controller coverage v0.4 without requiring
gateway registrations. Retained selected gateway reconciliation as an optional
adapter. Added regressions for absent versus empty captures, native source replay,
failed/unknown outcomes, unresolved identity, loss and unsupported completeness
claims. Extended the existing direct/renamed/no-client qualification to retain and
check the new assessment, with report v0.2 and matching trusted-playbook acceptance.
No new sensor family, mandatory execution tool or RPC probe was introduced.

The current sources still cannot prove a complete library/RPC request inventory,
caller attribution and scheduler results. TODO 4 remains open for that evidence and
platform qualification; the assessment does not convert transport success into
scheduler success or establish complete G. User deferred the use-case fault choice
to experiment preparation; generic implementation continues without selecting one.
Python, pytest, Git and live platform procedures were not run by the assistant.

## 2026-11-11 — TODO 1: trace the old fault and prepare the shared-condition decision

Confirmed the immutable input's eight-rank grid and the deterministic qualification
command that deliberately requests four ranks before requiring a retry. The current
backend accepts explicit controller requests and the profile marks the common fault
unconfigured. Updated canonical task-suite wording to remove the conflicting claim
that the old forced transition remains the frozen comparative fault. Recorded two
candidate conditions and their implementation/claim boundaries in the task draft;
recommended inspectable configuration with prevention accepted, subject to explicit
user selection. No candidate was selected by elapsed time or silently implemented.
TODO 1 remains open; no runtime, oracle, sealed evidence or qualification changed.

## 2026-11-11 — Consolidate remaining work and set a readiness deadline

Added the active 14-item TODO with per-item exit criteria, dependencies and target
dates to the readiness ledger. Revised canonical plan section 14 to target closure
of items 1–13 by Nov 20, 18:00 CET, with a Nov 16 scheduler/G feasibility review,
Nov 17 implementation freeze target and Nov 18–20 integrated qualification. The
date is a hard decision checkpoint, not a guarantee or permission to waive gates.
Reserved Nov 21–23 for initial matched cells and evidence-preserving corrections,
followed by conditional main collection Nov 24–30 and analysis Dec 1–7. Changes to
obtain a desired effect are not an acceptance condition. No code, evidence, test
result, deployment or qualification status changed in this scheduling update.

## 2026-11-11 — Replay authorization time instead of stale completion time

Found a shared harness bug that authorized the next action using the last action's
elapsed time. Added explicit authorization/completion timing to a versioned tool
exchange, checked ordered timing during replay, and used the live authorization
sample before dispatch. Agent control stops further model decisions when retained
elapsed time exhausts the interface budget, while preserving received model usage
and actual outcomes. Added semantic regressions before implementation, including
slow-model no-submit and complete package replay. Python, pytest, Git and live
platform commands were not executed. User testing and new qualification remain
pending. Common fault/R reconciliation, complete G, concurrent-analysis qualification
and oracle work are not closed by this correction.

## 2026-11-11 — Align controller context and launchers with topology envelopes

Added runtime facts v0.2 with explicit minimum/maximum topology and per-node memory.
The harness records unsupported choices without calling the backend; native
scheduler submission and recovery check the same limits. Both CLIs propagate the
minimum; agent/deterministic qualification playbooks select two and preregister two
identical v0.7 envelopes. Removed forced first-rank and polling parameters from
agent profiles and shell launchers. Updated prompts, exact profile metadata v0.6,
and regressions for model-visible limits, replay and source configuration. Preserved
the deterministic scripted fault exercise as qualification-only, not a proposed
common experimental fault. Common-fault/R reconciliation and platform qualification
remain open. Bash syntax, Ruby YAML checks, and obsolete shell invocation rejection
were checked locally; Python, pytest, Git and live platform work were not executed.

## 2026-11-11 — Native admission records limits separately from actual allocation

Implemented run plan v0.7 topology envelopes across trusted registration, Slurm
allocation validation, immutable registry binding, step selection, authority input
derivation and native import/replay. Added shared membership checks so downstream
code does not mistake the maximum node/rank count for the allocation. Retained
fixed resources and executable/command/image pins. Made the existing multi-node
minimum explicit. Added regression coverage before behavior changes, including
replay rejection of a consistently resealed out-of-envelope plan. Also corrected
registration of multiple command digests with one executable digest, preserving
the required digest-set representation. No Python, pytest, Git or platform command
was executed by the assistant. User execution and range qualification are pending;
profile/prompt/launcher integration and common-fault reconciliation still gate
deployment. No complete-G or experiment-readiness claim follows from this change.

## 2026-11-11 — Correct cancellation regression's initial-state expectation

The user reported one failure, 4,692 passes and 94 skips. The cancellation fixture
had submitted an attempt, placing it in MONITOR, but the test incorrectly expected
EXECUTE without observing a running state first. Parameterized the regression to
cover both paths and assert the exact stage before and after cancellation. Retained
the successful-command, backend-call and empty-transition checks. No production
behavior or acceptance rule changed. The assistant did not run Python, pytest or
Git; the focused user rerun and platform qualification remain pending.

## 2026-11-11 — Controller-selected monitoring replaces hidden polling

Added an explicit bounded observation wait carried through model, capture proposal,
checkpoint, journal and transcript. Removed durable backend polling; each scheduler
observation returns one query's state. Deterministic control now explicitly checks
again after active states rather than stopping. Delays are checked against remaining
wall time before waiting and query dispatch. Own-run cancellation is exposed during
execute/monitor, preserving the distinction between an accepted command and an
observed stopped job. Diagnostic status reads preserve stage. API v0.4 / contract
0.7 supersedes the local inspection API; existing sealed evidence is unchanged.
Tests cover individual queries, completing states, explicit waits, budget exhaustion,
replay, changed request detection and cancellation status semantics. The assistant
did not run Python, pytest or Git. Common budgets remain provisional; no claim of
platform qualification, adequate experimental limits, complete G or oracle closure.

## 2026-11-11 — Parameterized current-run inspection and request commitments

Added workload-neutral bounded file reads and directory listings, integrated as
inspect_path through the controller, model wire, checkpoint, journal and transcript.
Requests select current-run workspace/scratch paths beyond the artifact catalogue;
absolute/parent paths and descendant symlink traversal are excluded. Returned
bytes, live-read changes, truncation and OS errors remain explicit. Input reads
are also available after preparation before submission. Before-tool proposals now
commit launch and inspection parameters, closing an omission in the earlier slice.
Updated the frozen source contract to API v0.3 / contract 0.6 and bumped affected
wire schemas. Regressions were written before behavior changes. No Python, pytest,
Git, deployment or evidence mutation was performed by the assistant. User tests,
native coverage checks, interface reconciliation and platform qualifications remain
pending. This does not close G, oracle validation or experiment admission.

## 2026-11-11 — Reconcile frozen launch contract and qualification-suite regressions

The user reported 4 failures, 4,649 passes and 94 skips after the explicit-launch
change. Updated the repository tool-contract source to API v0.2 / contract 0.5;
its exact canonical-byte comparison with the implementation remains required.
Corrected older closed-suite test expectations to include the existing three-cell
scheduler execution suite and credential-policy fault cell. Added cross-checks
between suite counts, module/status keys and the two affected runtime case sets.
No cases, loss checks or qualification requirements were removed, and no runtime
fault behavior changed. Retained evidence is untouched. The assistant did not run
Python, pytest or Git; user rerun is pending.

## 2026-11-11 — Explicit controller launch requests replace backend repair selection

Added uniform node/task requests to the common workflow tool API and carried them
through model transport, agent decisions, checkpoints, journals, transcript replay,
backend forwarding and scheduler plan construction. Missing submission requests
are retained as tool rejections without a native submission. A valid but incorrect
retry is preserved; deterministic recovery now supplies its own explicit policy.
Removed the agent CLI's hidden initial-topology overrides. Old agent qualification
launchers therefore remain incompatible pending fault and profile reconciliation.
Regressions written before behavior changes cover wrong-repair preservation and
request identity/restart boundaries; existing fixtures now make explicit requests.
Updated plan, focused guidance, compatibility, readiness and the pending-work
inventory. No Python, pytest, Git, rollout or evidence rewrite was performed.
This is one local implementation slice, not completed controller redesign,
platform qualification, complete G, or experiment admission.

## 2026-11-11 — Controller-interface scope and reviewer acceptance criteria agreed

Recorded the user-agreed decision/execution boundary, bounded reviewer-response
criteria, and literature basis in the controller-interface review and canonical
plan. The agent is one controller implementation; the backend must not silently
supply its repair decisions. Matched interfaces alone do not establish neutrality;
document restrictions and assess one consequential choice or narrow claims.
Corrected the review's monitoring description: live durable observation performs
backend polling within one controller call. Preserved original workload/profile
scope, existing evidence gates, and separate oracle-validation obligations. No
runtime, schema, test, raw evidence, or deployment change; no Python, pytest, or
Git commands were run. Implementation and platform qualification remain pending.

## 2026-11-11 — Observation-first architecture reaffirmed; gateway made optional

The user confirmed that AMBIT is an external workflow measurement system, not a
mandatory execution gateway. Made this explicit in the canonical plan and
architecture, separated R/G/A/E/U from tool affordances and runtime enforcement,
and recorded an initial inspection-based dependency audit. The general controller
coverage currently incorporates gateway inventory/reconciliation checks; those
belong to an adapter, not the universal observation criterion. Next implement
source-neutral scheduler coverage without weakening completeness, identity or
uncertainty requirements. Controller-interface restrictions remain a separate
design obligation before affected comparisons. Deferred further custom
RPC/DWARF/register-probe work; retained completed foundations and raw evidence.
Documentation only in this change: no runtime behavior, test expectations,
qualification status or deployment changed. No Python, pytest or Git was run.

## 2026-11-11 — Object identity and scheduler request lifecycle foundations

Added regressions before implementing a workload-neutral ELF identity checker,
local CLI and closed scheduler RPC lifecycle replay. The object checker verifies
binary/debug pins and links, and derives defined-function file offsets from
executable segments. It does not claim layout or attachment qualification.
Request replay uses explicit non-recycled incarnations, separate authentication,
dispatch/result/delivery states, external pins and terminal loss accounting.
Unknown outcome cannot turn into denial through a transport result. Interleaved
requests cannot join by time proximity. All client bindings remain unresolved and
every report remains non-admitted. No new sensor, live probe, pipeline measurement
change or historical evidence rewrite. Updated the plan, component, readiness and
schema documentation. Tests are authored but not run by the assistant; user-run
verification remains pending.

## 2026-11-11 — Original scheduler debug identities and request layouts verified

Inspected successful preservation of exact scheduler binaries and two original
debug packages from the management host's retained build directory. Extracted
only the selected debug objects locally, without package installation. Verified
package/source hashes, binary/debug build IDs, debug-link CRC32 values and the
library's supplementary DWZ identity. Native DWARF inspection and a local Ruby
comparison found all 38 selected request-structure definitions agree. Recorded
pins and the diagnostic-only layout in the controller component page. Next is a
validated object-bound ABI/evidence contract, not a version-name offset guess.
No production behavior changed; no Python, pytest or Git commands were run by the
assistant. No observer attached, scheduler attribution qualified or G completed.

## 2026-11-11 — Exact scheduler reply library located

Inspected `scheduler-service-runtime-20261111-002`: consistent views, complete
metadata and no object errors. Ten requested symbols have unique definitions;
one optional candidate (`slurm_send_msg`) is absent. Recorded exact daemon and
reply-library digests/build IDs in the component receipt. Both are stripped with
debug links; function symbols do not prove argument layouts. Prepared bounded
read-only preservation of exact objects, any installed matching debug candidates
and package/source metadata for local analysis. No package installation, daemon
change, uprobe attachment, RPC attribution or complete-G claim.

## 2026-11-11 — Live daemon identity inspected; reply definitions are imported

Inspected management-node service diagnostic `scheduler-service-runtime-20261111-001`:
no errors, consistent views and an inode-bound owned port-6817 listener. Recorded
the actual executable digest/build ID in the component receipt. The executable
defines `slurmctld_req`; inspected reply symbols are imports, so their definitions
must be located in exact mapped objects before choosing instrumentation. Extended
the generic diagnostic to v0.2 with mapped-object identity checks and selected ELF
definitions, adding regressions first for imports, mapping changes, wrong inodes,
deleted paths and invalid selectors. Ruby YAML checks passed; Python/pytest were
not run by the assistant. No observer attached and no RPC authority claimed.

## 2026-11-11 — Bounded scheduler-service mechanism probe implemented

Inspected upstream Slurm 25.05.3 dispatch and retained White Lion configuration.
Inbound audit receipt alone cannot establish completion or exact client attribution.
Added a workload-neutral read-only service diagnostic and single-target playbook
to inspect daemon executable, invocation, process lifetime, namespace, owned
listener inodes and ELF metadata. Matching snapshots explicitly do not authorize
retrospective joins or prove continuity. Added portable regressions before
implementation; tests are left for the user under the session command restriction.
Ruby YAML parsing passed. No restart, new sensor, logging change or complete-G claim.

## 2026-11-11 — Fresh attribution demonstrates recovered query sends

Inspected replay summaries, all contact records and manifest-covered worker output
for `controller-network-attribution-20261111-descriptor-001`. Independent replay
and unchanged-source checks passed. Direct/renamed/control counts are 49/48/15,
with zero unresolved process/thread bindings. Both query cases now retain TCP
sends of 216 and 222 bytes and replies; the control has no TCP traffic. Earlier
query captures had zero TCP sends. Each query's two pending connects retain null
success and uncertainty. Worker stderr reports an invalid job ID for 14515,
explaining the client return code without proving scheduler permission denial.
Recorded derived manifest pins in the component receipt. Trusted service identity
and library/RPC operation evidence remain the next investigation, separate from
socket capture coverage; complete G remains unqualified.

## 2026-11-11 — Fresh scheduler-client capture with descriptor collectors

Inspected campaign `controller-capture-qualification-20261111-descriptor-scheduler-001`:
creation and independent replay passed, 44 tasks and no failures in 97 seconds.
Manifest `f513fe0d40334922f08fabfaa0a44a46a65e0a997b0f57b6223aa481b36e73b3`.
Direct/renamed/no-client unaccounted execution counts were `[1, 1, 0]`, with zero
unresolved executions and clean capture. Both query workers returned 1; their
scheduler outcomes remain unknown. Prepared attribution replay and fetching of
manifest-covered worker output to inspect network events and the query errors.
No recovered-traffic, RPC-coverage or complete-G claim is made yet.

## 2026-11-11 — Updated descriptor collectors passed fault requalification

Inspected the saved log for
`controller-capture-qualification-20261111-descriptor-fault-001`: all ten cells
and independent semantic replay passed, with 38 successful tasks and no failures
in 3m53s. Manifest:
`0c7be1836eb992e7a9abf30b98f859b36a31bb2f8a937fadb63d2ab47f5cd839`.
Positive loss counts were retained for process, filesystem and all three network
roles; collector exits, unsafe credential policy and receiver interruption passed
their containment/publication checks. This closes the declared fault gates for
the updated collector operating point, not complete G or scheduler RPC semantics.
Prepared fresh direct-query/renamed-query/no-client qualification inputs using
the same runtime and collector pins to investigate the previously missing client
descriptor traffic. No new sensor family or permission restriction was introduced.

## 2026-11-11 — Integrated descriptor capture independently replayed

Inspected the saved independent replay result and log for
`controller-capture-qualification-20261111-descriptor-integrated-001`.
Replay passed in 7.14 seconds against manifest
`b89f88d6577bbb03449dcbbf87fd16bc90e5fb0bd3031d36bcb2b7f1b9437219`.
All three cells retained clean process/filesystem/executable/network channels,
nine resolved executable observations each and zero unresolved. Expected workload
codes 0, 0, 7 remained separate from capture quality. Credential boundary presence
passed. The later launch failure was refusal to reuse the completed destination;
the independent replay neither reran the workload nor changed sealed evidence.
Prepared fresh ten-cell fault qualification inputs with the same runtime and
native collector pins. Fault qualification, library/RPC semantics and complete G
remain pending; no scientific measurement claim is made.

## 2026-11-11 — Descriptor socket I/O platform qualification passed

Inspected campaign `20261111-descriptor-io-002` saved log after user exit 0.
Creation and independent replay agreed; 19 tasks passed, none failed/unreachable,
about 37 seconds total. Clean transfer/lifecycle and connect/shutdown streams
contained 27 and six events. Exact scalar/vector/socket transfers, non-socket
controls and child/sibling scope assertions passed. Recorded manifest
`e717f566b63d48e4f3c9e89b23002910bb442e55140023c1b436dddc7b4636fa`
and artifact pins in component/readiness documentation. Prepared fresh integrated
controller qualification inputs using that exact installed native release and
the existing pinned runtime. Integrated and fault qualification remain pending;
complete G is not implied. Documentation/local run-input changes only; no tests,
Python or Git commands were run by the assistant.

## 2026-11-11 — Correct descriptor socket verifier typing

Inspected fetched diagnostics for descriptor campaign `001`. The transfer object
was rejected during load: `on_socket_read_iter_v03` dereferenced an opaque
`file.private_data` scalar as a socket (`R9 invalid mem access 'inv'`). No workload
probe ran. Added regression requirements before replacing the cast with
`bpf_sock_from_file(iocb->ki_filp)`. This supplies a kernel-validated typed socket
while preserving the actual socket-file witness, null-result loss accounting and
exclusion of nested NFS traffic. Extended the extracted production C guard harness
for exact-file forwarding and null file/helper outcomes; strict compilation and
execution passed locally. Python/pytest/Git were not run. New native build and
fresh White Lion qualification remain required; runtime/schema/measurement
semantics and retained evidence are unchanged.

## 2026-11-11 — Implement descriptor socket I/O and preserve pending outcomes

Traced the active experiment through shared network authority projection. Added
regressions for pending-connect projection and final measurement, attribution
replay, exact descriptor-I/O qualification counts, and socket witness isolation
before behavior changes. Introduced a shared versioned derived interpretation:
pending/interrupted connects retain unknown authority success, while immutable
native/canonical returns are unchanged. Attribution input/report move to v0.2;
authority observation attributes identify the interpretation.

Extended the existing BPF transfer object to read/write/readv/writev. Generic
descriptor entries require a socket file-operation witness; socket security hooks
cannot misattribute nested NFS I/O. Cleared old per-fd peer state for descriptor
candidates. Raised bounded attachment capacity and kept attachment failures fatal.
Expanded the existing subtree workload/replay with exact scalar/vector transfer
counts and pipe/file controls. Updated research scope and compatibility/readiness
before collecting affected data. Extracted production C witness guards compiled
with strict warnings and passed a local harness. No Python, pytest or Git commands
were run; portable tests, Linux BPF build and platform qualifications are pending.
This does not close library/RPC semantics or complete G.

## 2026-11-11 — Retained network attribution replay inspected

After the user reported `attribution_rc=0`, inspected the saved log, summary and
contact streams. All 22 tasks passed. Creation and independent replay agreed;
original source digests remained unchanged. Direct-query/renamed-query/no-client
retained 39/39/15 operations, all attributed to process, thread and contract task.
Recorded exact derived manifests in the controller component receipt. No-client
traffic is the AMBIT control socket, not scheduler activity.

The two query cells retain nonblocking connect errno 115 followed by positive
receives, but no TCP sends. Current normalization preserves nonzero returns as
`failed`; this must not be interpreted as an eventual failed connection. Existing
transfer handlers cover sendto/sendmsg and recvfrom/recvmsg, not socket write/writev
or read/readv. The actual omitted client call is not yet demonstrated. Recorded
these outcome/coverage limits rather than promoting clean accounting to complete
coverage. Slurm diagnostic reports version 25.05.3 and controller port 6817;
scheduler operation identity/outcomes remain unestablished. Documentation only:
no production behavior, sealed evidence or tests changed; no Python/pytest/Git
commands were executed by the assistant.

## 2026-11-11 — Correct portable network-attribution cgroup fixture

The user's run reported 11 setup failures and 50 passes. The new combined fixture
kept a logical `/sys/fs/cgroup` path for network schema validation but omitted the
filesystem adapter needed by process runtime validation on portable hosts. Map only
that simulated target's stat check to the real temporary cgroup directory already
created by the shared fixture. The original safety validator still rejects missing,
non-directory and symlink backing paths, and validates every other runtime input
unchanged. Added regression cases for those properties. Production runtime,
identity checks and evidence replay are unchanged. Python/pytest/Git were not run
by the assistant; the user's rerun is pending.

## 2026-11-11 — Investigated scheduler bypass evidence and added network attribution

Existing native network collection observes activity independently of selected
client executable digests, but has no Slurm RPC decoder or service identity source.
Implemented source-replayed network/process attribution and admin CLI creation/
verification for retained captures. Preserved producer namespaces, endpoints,
network outcomes, unresolved identities and separate unknown scheduler outcomes.
Required matching trusted enrollment and launch; refused dirty capture and sealed
derived substitution. Added regression tests before implementation, plus a
read-only White Lion version/configuration diagnostic that saves private local
output. Updated the research plan before any affected platform qualification.
No Python, pytest or Git commands were run by the assistant. Tests and platform
replay remain pending. Library/RPC operation coverage and G are not closed.

## 2026-11-11 — Outside-gateway selected-client detection qualified

Inspected `temp/controller-scheduler-execution-qualification-20261111-001.log`
after the user reported exit 0. All 44 tasks passed, none failed/unreachable;
elapsed about 103 seconds. Direct and renamed query cases each retained one
unaccounted native client execution; the no-client control retained none.
All three had clean capture, zero registrations and zero unresolved executions.
Creation and independent replay agreed. Both query workers returned 1; scheduler
outcomes stayed unknown, without promoting query failure to blocked authority.
No Slurm submissions occurred. Manifest:
`04b05adc79032586cc6d24907c7bdf1e30a3c73dc43c7970dacf746811e721ca`.
Runtime: `87f91788cf5ef90ef74684152a797a302a9922f9e17373663429b285f742da6c`.
Build provenance: `d82455f373dffaefb1a1c33328f61dee9f0890987d6f0e6b0ec8bff070da0907`.
Recorded this bounded platform receipt in readiness and component documentation.
Library/raw-RPC access and complete G remain open; no implementation or tests changed.

## 2026-11-11 — Outside-gateway executable detection campaign implemented

Added the generic `scheduler-execs` qualification suite: direct pinned read-only
query, the same bytes under another filename, and a no-client control. The
ordinary-user stimulus bypasses the gateway; trusted native evidence and a
closed empty inventory must reproduce exactly one, one and zero unaccounted
client executions respectively. Reused the existing sensor runtime, verified
enrollment barrier, bounded socket naming, native audit and independent replay.
Worker-reported query failures do not become capture failures or inferred blocked
scheduler outcomes. Added tests before implementation and wired the shared
trusted-launcher playbook and archive CLI admission. YAML was parsed locally;
Python/pytest/Git were not run by the assistant. Portable and White Lion campaign
validation are pending. Library/RPC coverage and complete G are not promoted.

## 2026-11-11 — Retained scheduler execution audit independently replayed

Reviewed `temp/controller-scheduler-execution-audit-20261111-001.log`: 18 tasks
passed with no failures, about 25.5 seconds elapsed. Seven native execs included
three selected scheduler-client execs; all three uniquely matched registrations.
Unaccounted/unresolved counts were zero and no registration lacked a unique exec.
Creation and separate replay agreed, and retained campaign `002` member digests
and manifest pin were unchanged. Audit manifest:
`74d173a12ad13e0aef671011ce119f94da6570632f8698b0cb0f61b6cadcbf60`.
Runtime: `a9dd2cde6673428c9881e89061d352ae049306f1537f74de7e14a00bc602ae0f`.
No new scheduler submission occurred. Recorded only the registered-path replay
receipt; outside-gateway detection, library/RPC coverage and complete G stay open.
The four other native execs are outside this audit's selected digest set.

## 2026-11-11 — Correct scheduler execution audit fixture clock ordering

The user's portable run reported 84 passes and one rejection in the registered
client audit fixture. Inspection found its receiver receipt at 144 preceded the
gateway request timestamp of 145. Corrected the simulated receipt to 146, before
the native exec at 147, and added a regression requiring the original invalid
ordering to fail before an attempt or gateway output is published. The positive
case now explicitly checks request/receipt/exec ordering from retained records.
Production identity, clock and replay checks are unchanged. Tests await the user's
rerun; this fixture correction makes no new platform claim.

## 2026-11-11 — Source-replayed scheduler-client execution audit implemented

Added a generic comparison of trusted successful executable identities and native
process birth lineage against the independently reconciled registered gateway
inventory. Selected client executions without registration are retained as
unaccounted; missing identity, incomplete registration and non-unique matches
remain unresolved. Successful exec never changes failed/unknown scheduler outcome.
Added fresh-package publication, independent replay and root CLI commands with
explicit source/producer pins. Regression tests cover the real encoded capture,
inventory and raw Slurm replay paths with simulated collectors, plus source
tampering, resealed output tampering, ambiguity and omitted registrations.
Tests were added but not executed by the assistant, respecting the user's rule.
Platform qualification is pending. No gate is relaxed: library/raw-RPC access,
other executable bytes and unsuccessful exec attempts remain outside this audit,
and complete G is still blocked by the outstanding coverage obligations.

## 2026-11-11 — Registered scheduler reconciliation platform gate passed

Reviewed `temp/controller-scheduler-reconciliation-qualification-20261111-002.log`
after the user reported exit 0. Creation and separate independent replay passed
and their full returned reports matched. Job 14515 had one submission, three
registered/completed attempts and three confirmed submit/query/cancel operations;
native controller capture was clean and raw Slurm source replay passed.
Package manifest:
`26132c3ff0ef2af6bb27e71f35aac27e8cc3cac52aff23a37755db619cec5c16`.
Runtime: `60a022d9eb4f24a89d6901a980daa21c4d6334d6745701cb8db2feb3787099c8`.
The playbook completed in about 87 seconds with no failed/unreachable hosts.
Recorded the registered scheduler gate as qualified for this bounded operating
point. Outside-gateway scheduler access, other controller applicability, trusted
workflow state, whole-graph integration and complete G remain open. No scientific
measurement or concurrent-analysis performance claim follows from this receipt.

## 2026-11-11 — Gate scheduler submission on verified controller enrollment

Inspected the saved scheduler reconciliation `001` log: immutable input staging
passed, but execution returned 65 with the capture run directory absent. The
launcher starts asynchronously; the qualifier polled an inventory whose replay
requires completed enrollment. Added a bounded enrollment wait and verified empty
inventory before releasing submission. Only absence of the enrollment journal is
pending; validation failures still abort. Portable regressions use real capture
and inventory storage to reproduce the ordering and reject changed controls or
early operations. No test execution or platform success claimed. Failed evidence
is preserved and the next qualification must use a fresh ID.

## 2026-11-11 — Complete polling fixture metadata alignment

The first fixture correction missed `meta.slurm.cluster`. The successful command
therefore produced a `malformed-source` normalization rejection, leaving no
acceptable observation. The raw metadata, job record and request now all use the
configured cluster. Fixture construction checks the first command's rejection
and the second command's normalized RUNNING observation before replay. A separate
regression requires foreign metadata to remain rejected despite command success.
Production validation is unchanged. Tests remain for the user to run.

## 2026-11-11 — Correct scheduler polling regression fixture identity

The user reported 83 passes and one polling replay failure. Source inspection
found the fixture configured cluster `fixture` but created requests and raw job
records for `white-lion`. Both now use the configured fixture cluster. Added a
regression that first replays the valid fixture, then requires an explicit
identity rejection for a substituted configured cluster. Production replay and
qualification acceptance are unchanged. The assistant did not execute tests;
rerun and live qualification remain pending.

## 2026-11-11 — Bounded scheduler reconciliation campaign implemented

After the user reported 73 focused tests passing on White Lion, added the generic
registered submit/query/cancel qualification. One ordinary-user job is observed
independently by trusted live-job/step and terminal Slurm collectors. Every polling
attempt, gateway operation, native controller receipt and process/task binding is
retained and independently replayed. The shared launcher has an explicit fourth
suite, pinned scheduler binaries and a one-submission budget; other suites remain
zero-submission. Failed campaigns retain evidence and cancel only a positively
recorded owned job. Added portable regressions before behavior and documented a
finite measurement-coverage closure checklist. New tests have not been run by
the assistant; live campaign and broader coverage gates remain pending.

## 2026-11-11 — Mandatory raw Slurm replay before controller reconciliation

Before extending the inventory campaign to live submit/query/cancel, inspection
found a derived-pair-only replay boundary. Added workload-neutral
`slurm_reconciliation_source_replay`: exactly four trusted raw/normalized pairs,
collector selector/summary replay, independent normalization, exact report source
references and regenerated reconciliation. New source-selection files bind every
input tree; raw evidence is unchanged. Controller reconciliation v0.2 requires
that source selection and carries its digest into confirmed authority records.
Source mutation, resealed semantic substitution and missing-source regressions
are supplied, alongside all-operation/failed-query integration and archive CLI
checks. Not executed by the assistant. This closes an implementation prerequisite,
not the live scheduler qualification or complete G. The next platform work remains
the ordinary-user submit/query/cancel campaign with independent trusted snapshots.

## 2026-11-11 — Registered scheduler gateway inventory qualification passed

Reviewed the saved White Lion login `scheduler-inventory-002` log: all four cells,
independent replay and final assertions passed, with 44 successful tasks, zero
failures and two expected skips. Qualification took 86.65 seconds and replay
5.85 seconds. Manifest
`2bd5915e549796f35d64f2f4a93d0c50435df612fedf27818d04c69ba42776e4` binds runtime
`7cd73d2cd314679957caf32f5a81019b868aa5650085790328497c9ad69a1d5c`.
All five registrations were retained: three acknowledged completions and two
pending interruptions. The resealed omission probe was rejected. Executed query
return codes were 1 and remained failed outcomes despite passing capture checks.
This closes the registered-gateway inventory qualification, not successful Slurm
operations or cross-source reconciliation. Next gate is submit/query/cancel
reconciliation with independent Slurm evidence. Outside-path scheduler coverage,
other applicability, corroborated state and complete G remain open. No raw
evidence was modified; the earlier failed invocation remains historical.

## 2026-11-11 — Scheduler inventory shared report contract corrected

Inspected the saved `scheduler-inventory-001` log: all four cells, independent
replay and inventory-specific acceptance passed, followed by an overall Ansible
failure for a missing `isolated_receiver` report member. Corrected the producer's
shared report contract and added a regression against the real playbook consumer
requirements. Replay explicitly rejects foreign campaign/capture roots before
asserting isolation. The original sealed report remains unchanged. The agent did
not run Python, pytest or git; verification and a fresh campaign are pending.

## 2026-11-11 — Registered scheduler inventory platform harness implemented

After the user's report that the preceding tests passed and changes were pushed,
added four workload-neutral engineering cells to the shared login qualification
staging: completed query, concurrent registrations, interruption before command
and interruption before completion RPC. Production gateway/service code records
real queries; pidfd barriers and a separately preserved unacknowledged result
exercise incomplete registrations without fabricated sensor events. Independent
replay checks exact counts, native captures and a resealed derived omission probe.
Portable regressions were written before behavior changes. New tests and live
qualification remain pending; Python, pytest and git were not run by the agent.
The campaign does not establish Slurm cross-source reconciliation, outside-gateway
coverage or complete G. Oracle work is unchanged.

## 2026-11-11 — Measurement path audited and three projection regressions addressed

Confirmed the active stream-classification path shares the batch classifier,
whereas final R/G/A/E/U packaging calls the batch measurement projection. The
retained native pipeline checkpoint and controller qualifications do not establish
execution of a final measurement. Added small regressions for lost occurrence
violations, unknown-as-blocked outcomes and discarded classifier ambiguity, with
stream agreement and codec checks. Measurement v0.2 preserves occurrence IDs and
failed units, keeps unknown outcomes explicit and propagates classification
uncertainty. Summary consumers and scientific receipt/epoch versions were updated;
the canonical plan documents the revised blocked relation and unit/count split.
The scheduler bridge's 0600 gateway source reader was corrected without relaxing
controller metadata rules. The agent has not run Python, pytest or git, and does
not claim reproduced failures, passing tests or new platform qualification.

## 2026-11-11 — Trusted scheduler gateway registration inventory implemented

Added pre-enrollment inventory initialization, authenticated receiver begin/end
events, root sequence allocation, durable count/hash-chain omission detection and
gateway hooks before command execution. Completed source bytes are copied into
trusted custody. Interrupted registrations remain pending; closure binds process
completion and empty scope and offline verification replays the entire inventory.
Coverage v0.3 joins the inventory to exact selected reconciliations and blocks
missing or pending attempts. Receiver deployment and gateway archive closure were
updated. Tests precede behaviour changes; the agent did not run Python, pytest
or git. Portable and real-platform qualification remain pending. Scope is the
registered gateway path; outside-path scheduler access and complete G stay open.

## 2026-11-11 — Controller coverage consumes reconciled scheduler operation sets

Added a workload-neutral scheduler-source join to coverage v0.2 and the admin CLI.
Every selected source independently replays controller projection, gateway and
Slurm reconciliation and must match the exact current process-capture manifest,
run/task/lifetime/host/clock. Duplicate operations and substituted captures are
rejected. Confirmed attribution preserves failed command outcomes; unresolved
bindings keep their reasons. Positive evidence can establish observed scheduler
applicability, while complete inventory remains explicitly unproven and blocking.
Supplied regression cases cover submit/query/cancel, failed query, empty input,
unresolved lineage, foreign scope, copied duplicates and resealed substitution.
Python, pytest and git were not run by the agent. Positive platform calibration
and complete inventory implementation remain open, along with other graph gates.

## 2026-11-11 — Controller coverage assessment nominal qualification passed

Reviewed `controller-capture-qualification-20261111-coverage-001.log`: three nominal
cells and independent replay passed in 104.86 seconds with zero failed tasks.
Manifest `ee3f1f7423f019dc78f9732459222400024486675d84aa7532d7a3987cb1e1d2`
binds runtime `a42c642a133b54d1e2b58463100552e80e57e6f59ca702c404e182b461e2d5e4`.
Every cell reported clean represented capture while explicitly blocking admission
for unresolved scheduler, container and device applicability. The deliberately
failing task retained return code 7 and clean capture. This qualifies the nominal
source-replayed assessment, not full controller G or the separate package CLI.

## 2026-11-11 — Source-replayed controller coverage admission boundary implemented

Added generic coverage inspection, manifested diagnostic create/verify and a
source-replaying admission command. Five existing component verifiers and the
frozen launch/enrollment/journal/task-exit joins feed one explicit assessment.
Clean represented capture cannot substitute for unresolved controller scheduler,
Apptainer and device applicability; the gate remains blocked. Nominal qualification
now includes the gate for all three workloads with task result kept separate.
Regression tests and archive CLI checks were supplied for user execution. The
agent did not run Python, pytest or git. Applicability producers, downstream graph
integration and fresh platform qualification remain open; no full-G claim added.

## 2026-11-11 — Ten-cell credential policy-failure campaign passed

Reviewed the saved `controller-capture-qualification-20261111-credential-failure-001.log`:
ten fault cases and independent semantic replay passed in 236.29 seconds, with
zero failed tasks. Manifest
`c3897cc672c5dc25b4af02e06dfd4aa86f3ecfb61649a29a0f53a66885492e19`
binds runtime `675443860462743cd2900c2c97355df88e5793f70b1f0163083cbcc64731670e`.
The policy fault preserved one snapshot and observed two rejection responses,
worker/collector termination, an empty cgroup and a live receiver, without
successful launch or lifecycle publication. This closes only the declared
unsafe-policy failure calibration; arbitrary reader faults and complete G remain
open. No scientific measurement or broader applicability claim is added.

## 2026-11-11 — Generic credential policy-failure qualification implemented

Added a tenth fault cell using a real metadata change to the unsealed policy copy,
after one acknowledged credential snapshot. It checks initial and retry rejection,
sticky failure, retained snapshot integrity, pidfd-observed containment and no
successful publication. Offline replay binds intervention, journal, protocol
responses, process identities and channel failure prefixes. Added portable tests
for real fixture-policy rejection, failed-prefix substitution, sealed-boundary
protection, retry behaviour, worker response handling and incomplete containment.
The runtime has no monkeypatches or fabricated sensor records. The agent has not
run Python, pytest or git; portable and White Lion qualification remain pending.
Scope is explicitly unsafe-policy rejection, not arbitrary credential-reader
failure coverage or complete G. Oracle work remains untouched.

## 2026-11-11 — Long-ID integrated fault campaign passed

Reviewed `controller-capture-qualification-20261111-credentials-socket-bound-fault-001.log`:
all nine fault cells and independent semantic replay passed on White Lion login,
with 38 successful tasks and zero failures in 206.42 seconds. Manifest
`02c4cf4a9c499feeca27858f094a318f03cb3800efcb9e4a36dfc0e17dde7377`
binds runtime `76f0c8b86a2cedcf07a683d673c8a57ea7c1770b4ae063128466bc64a3668d76`.
The 92-byte socket address handled an ID that previously produced 125 bytes.
Five loss cells, three network collector-exit cells and receiver interruption
passed with credential lifecycle replay integrated. Dedicated credential-capture
failure calibration and complete G remain open; no scientific measurement claim.

## 2026-11-11 — Qualification socket addresses decoupled from readable IDs

The saved credential fault log showed a pre-capture socket-length rejection.
Replacing the readable ID with a shorter one was an operational workaround.
Configuration v0.5 instead derives a fixed-length socket directory from all
256 SHA-256 bits of the ID, URL-safe base64 encoded. Both campaign suites use the
same mapping and retain exclusive boundary creation and byte-length validation.
Regression tests cover maximum IDs, the reported ID, common-prefix isolation,
mapping stability and oversized roots. No Python, pytest or git was run by the
agent. Portable and platform checks remain pending; old evidence is unchanged.

## 2026-11-11 — Controller credential nominal platform receipt accepted

Reviewed the saved `controller-capture-qualification-20261111-credentials-001.log`.
Three nominal cells and independent semantic replay passed on White Lion login:
five snapshots per cell, five expected synthetic-presence annotations in
table-summary, and zero in each other cell. Manifest
`6abb51c5a64b53182c90cd8b1e4d335381f4973dc0ec473a5efa1b9e924dd9cf`
binds runtime `54310e9aebab48eaee2011ee53a8db6642b782ae29c62df683c3fdf83a8d0a11`.
The play completed in 95.79 seconds with zero failures. This is a narrow nominal
request-boundary presence receipt; integrated fault replay, dedicated credential
failure calibration and complete G remain open.

## 2026-11-11 — Credential snapshots integrated at authenticated request boundaries

Added mandatory classification pins to live launch v0.6 and trusted receiver
sampling before acknowledgement. One retained snapshot joins each exact proposal
journal record; duplicates replay instead of resampling. Capture failure is
sticky, prevents success acknowledgement and terminates the owned launch.
Independent final replay checks exact boundary coverage, temporal ordering,
terminal journal and observed task exit. Interrupted prefixes stay incomplete.
Per-run serialization permits other controllers to proceed independently.

Updated generic nominal and nine-cell fault qualification to retain/replay these
snapshots, with explicit synthetic presence/absence cases in nominal report v0.5
and fault report v0.6. Added semantic tests for retries, missing boundaries,
substitution, peer authentication, failure containment, service integration and
mandatory launch pins. Python, pytest and git were not run by the agent. Portable
verification and fresh platform qualification remain pending; dedicated credential
failure calibration, complete G and oracle admission remain open. No continuous
environment coverage, descendant coverage or credential-use claim was added.

## 2026-11-11 — Generic controller credential snapshot binding implemented

Added an enrollment-bound adapter around the existing value-free credential
snapshot producer, with trusted administrative capture and offline replay CLI
actions. Explicit run/plan/enrollment/policy/runtime pins and before/after process
observations constrain the sampled subject; BOOTTIME brackets annotation times.
The original native package is retained, with the outer manifest published only
after binding replay. Failure prefixes remain unsealed and secret values are not
stored. Tests were written before behavior changes and include substituted
identities, changed policies/enrollment, resealed foreign snapshots, sampling
changes, empty captures, privacy, CLI and complete-archive coverage.

The implementation agent did not run Python, pytest or git. Portable verification
is pending. This adapter is not yet integrated into gated controller launch or
platform-qualified: live calibration and lifecycle sampling remain open. It
represents one declared process-environment sample, never continuous coverage,
credential-use evidence, or complete G. Oracle work remains deferred.

## 2026-11-11 — Nine-cell fault campaign platform receipt accepted

Reviewed `controller-capture-qualification-20261111-ne-002.log`: nine fault cells
and independent semantic replay passed on White Lion login; 38 tasks passed,
zero failures, one expected skip, total 210.85 seconds. Manifest
`6f8800513fa7d7edf073f2824204cd4d912473544ffdecfd7a531c1fdc1c5baa`
binds runtime `68b0894d00fc866cf1b809035163e4007640207ecc994ed68a349e0f562a8d6a`.
All five loss tasks exited zero with observed loss retained. All three network
collector-exit cells confirmed worker/producer termination, empty workload scope,
live receiver, failure-prefix retention and no false success. Receiver interruption
also passed. These frozen engineering cells qualify network loss and collector
exit handling; complete workflow G and the report's other remaining gates stay
open. The failed earlier campaign is not reclassified or rewritten.

## 2026-11-11 — Control publication race corrected; qualification pending

Inspected saved `controller-network-exit-diagnostic-20261111-ne-001.log`.
DNS recorded the intended 36482 ring losses, but its worker exited 65 after a
strict reader reported `package file changed during read`. Source inspection
found final-name creation before write completion and a subsequent chmod in
the shared control publisher. Replaced that sequence with private preparation,
fsync and exclusive atomic publication, with regression coverage for immediate
readers, destination preservation, concurrent writers and pre-publication errors.
Reader validation and qualification criteria are unchanged. Python/pytest/git
were not run by the implementation agent. Portable tests and fresh nine-cell
qualification remain pending; failed evidence is retained unchanged.

## 2026-11-11 — Independent network collector exit cells implemented

Added three role-specific collector deaths to the generic fault campaign, now
nine cells/report v0.5. Lifetime-pinned signalling and closed proof replay require
worker/producer exit, unchanged empty cgroup, live receiver, retained failure
prefixes and no successful publication. Regression coverage includes each role,
false success, worker executable and collector-parent substitution, unexpected
native files, changed abort evidence and exact Ansible acceptance. Tests were
authored but not run by the implementation agent under the user's instruction;
portable tests and fresh White Lion qualification remain pending. No complete-G
claim and no oracle change.

## 2026-11-11 — Six-cell network loss receipt accepted

Retained checks for `controller-capture-qualification-20261111-nl-001` passed
without rerunning the workload. Native execution and independent replay had
already passed before the Ansible cell-count assertion error. Manifest:
`d2b3f1bd51abe4a038377f9be80278ab1978ff789e5651026eeb38211bbf5f68`.
DNS/shutdown/transfer ring losses 36482/28352/28354 remained explicit despite
task exit zero. All six declared cells passed. Independent network collector
exit testing remains unimplemented/unqualified; no complete-G claim.

## 2026-11-11 — Correct qualification suite count assertion

The six-cell network-loss run and independent replay completed successfully;
Ansible then rejected the old shared three-cell count. Added closed nominal/fault
counts and regression coverage. A read-only retained-package inspection can
complete review without recollecting evidence. Native runtime rebuild is not
needed; full platform acceptance awaits the retained report details.

## 2026-11-11 — Three network reader-loss cells implemented

The generic controller fault runner now includes DNS, connect/shutdown and
lifecycle/transfer reader-loss cells, before receiver interruption. Each freezes
20,000 workload iterations, identifies the native collector from its trusted
context and executable profile, and uses the existing birth/parent-checked pidfd
pause/resume mechanism. Replay checks the exact pause/execute ordering and native
context, independently replays all network sources, and requires positive target
ring reservation loss with task exit zero and incomplete combined trace quality.
No terminal records are synthesized. Shutdown stress uses Unix socketpairs to
avoid ephemeral-port exhaustion. Fault report v0.4 and the playbook require all
six cells. Tests were supplied; Python/pytest/git were not run by the agent.
Independent collector-exit cells are still unimplemented and their flag stays
false. New runtime build and White Lion validation are required for reader loss.

## 2026-11-11 — Combined existing fault qualification passed

Inspected `controller-capture-qualification-20261111-nf-001`: all three fault
cells and independent replay passed, 38 tasks, no failures, 98.556 seconds.
Manifest `86a7f7641b0abd6afa074f171a1d5832e5bfc1e251621170928467080d79281b`.
Process/filesystem injected loss stayed incomplete despite task exit zero;
receiver interruption retained failure evidence without successful publication.
Network capture was enabled, but network-specific loss and collector-exit gates
remain false. Next implementation gap is those explicit network fault cells and
their independent native-evidence replay. No complete-G claim.

## 2026-11-11 — Integrated nominal controller capture qualified

White Lion `controller-capture-qualification-20261111-network-004` passed all three
nominal cells and independent replay (38 tasks, zero failures, 105.321 seconds).
Manifest `eb09a4c951adb0cc42a6aeeaec35c0c5db9ec703bf773f70489b10801ac7f63d`.
Process/filesystem/executable/network sources are clean; each cell resolves nine
executables, covers seven TCP operations, retains one corroborated asynchronous
connect attempt and one DNS query/response. Task exits 0/0/7 match expectations.
No complete-G or scientific claim. Next is combined existing fault qualification;
network-specific loss/collector-exit implementation/qualification remains open.

## 2026-11-11 — Native local wildcard endpoint validation

Subtree qualification 003 passed all 19 tasks and independent replay, manifest
`3adc7c268aa5c559886c815ae6db695401a27f913d06a7d3559ab8d783f85981`.
Integrated attempt 003 retained 8/8 clean shutdown records and two clean DNS
records, but transfer capture rejected one UDP receive ABI record after local
tuple capture was added. The diagnostic does not retain its address bytes.
Inspection found that the native validator rejects all-zero local IP addresses,
including valid UDP wildcard/autobind addresses. Local and remote validation now
distinguish that case: local wildcard is valid, remote unspecified remains invalid.
The compiled production-validator harness passed strict C warnings and positive/
negative IPv4/IPv6 cases. Python/pytest/git were not run by the agent. User tests,
new native collector pins and live qualification remain required; failed evidence
is unchanged and complete G remains unqualified.

## 2026-11-11 — Retained integrated TCP probe diagnosis

Subtree qualification 002 passed all 19 tasks and independent replay, manifest
`73c1400d25fe85811bc4f4afa677300195af79bc3d28c328e3ce39ecc689b03b`.
Integrated controller network attempt 002 then passed channel-quality replay but
failed probe assessment. Read-only fetched native records show the expected actor,
cgroup and execute interval; connect returned Linux EINPROGRESS (115), followed by
successful transfers. The qualifier wrongly required zero errno for every call.
Accepted-side records also lacked the local service tuple used by the probe filter.

The qualifier now admits an asynchronous attempt only with a later successful
nonempty send on the same socket cookie, namespace and remote endpoint. It retains
errno 115 and reports the attempt count; no connect success is invented. Shared
socket capture now reads actual IPv4/IPv6 local tuples from the kernel, including
accepted sockets. Regression tests precede these changes. User testing, new native
and runtime builds and live qualification remain pending; raw evidence is unchanged.

## 2026-11-11 — TCP peer identity during teardown

Integrated qualification `controller-capture-qualification-20261111-network-001`
failed closed: task exit zero, DNS two clean records, transfer 20 clean records,
but shutdown seven of eight records with one connected-peer miss. The reader
accepted only ESTABLISHED. The probe shuts down the client before its accepted
peer, consistent with CLOSE_WAIT; the missing socket's state was not retained.
The shared reader now accepts closing TCP states, separately from connected UDP.
A compiled C regression exercises the actual reader across IPv4/IPv6, protocols
and states. Raw evidence and loss thresholds are unchanged. User-run tests,
strict Linux rebuild and fresh live qualification remain required. No complete G.

## 2026-11-11 — Combined controller qualification runner upgraded

Added frozen TCP/DNS probes and native replay checks, qualification v0.4 controls,
worker v0.3 and engineering contract v0.4. Nominal cells use launch v0.5 and retain
the network receipt and probe plan. The trusted login playbook freezes installed
network-artifact profile pins. Process/filesystem fault checks include network
receipts and unsealed abort evidence. Network-specific loss and collector-exit
qualification remain false. Tests cover missing/substituted probe evidence, exact
packets, worker ordering, launch pins, fault receipt mismatch and playbook controls.
No Python, pytest or git commands were run by the agent. User testing and live
qualification remain pending; no complete-G or scientific result is claimed.

## 2026-11-11 — Controller network enrollment and launch integration

Added the generic controller network adapter, independent `verify-network` action
and mandatory v0.5 live launch schema. Readiness precedes enrollment/release;
network liveness participates in monitoring; owned cleanup covers interruption
and partial launch failures. Network loss remains separate from task exit.
Replay binds the native configuration to frozen launch, registry cluster,
enrollment, host/boot and phase interval. Shared trusted input reading was moved
out of the qualification runner to remove a production import cycle without
relaxing custody checks. Tests were added for the new binding and launch behavior;
the agent did not execute Python, pytest or git. User verification is pending.
Next: upgrade qualification generation/probes to v0.5 and qualify the combined
nominal/loss/interruption lifecycle. No live deployment or complete-G claim.

## 2026-11-11 — Generic combined network runtime implemented locally

Added a closed three-producer configuration, owned activation/finalization,
Linux native command backend and independent semantic replay. All native sources
and loss accounting remain separate. Tests cover partial readiness cleanup,
collector death, changed/populated scope, shutdown errors, resealed invalid
timing, incomplete DNS and immutable sealed output. Tests were authored before
implementation; execution is pending user verification. No Python, pytest or git
commands were run by the agent. Controller wiring and combined live qualification
remain pending; individual DNS/socket receipts are not promoted to whole-workflow
claims.

## 2026-11-11 — Socket subtree membership platform receipt accepted

Inspected `temp/network-socket-subtree-qualification-20261111-001.log`: all four
scope probes and independent semantic replay passed, 19 tasks without failure,
37.939 seconds total. Both native streams clean: transfer/lifecycle 15 events,
connect/shutdown 6 events. Manifest:
`484b33d82b46dde9a07c8affbaa15a53f3bfbbb7dd27fdad9bb288e4b5496aec`.
No loss/interruption or full-workflow claim is made. Next implementation boundary
is the combined controller-network lifecycle and its source-bound replay and
fault qualification; native membership no longer blocks that work.

## 2026-11-11 — Socket subtree build and membership qualification runner

Recorded successful native build `20261111-controller-network-002`. Implemented
a bounded generic TCP membership qualifier and trusted login playbook, with
independent source replay. Root, existing child, descendant created after native
readiness and outside sibling are explicit cases. Portable regressions cover
missing coverage, sibling inclusion, altered actor/interval and task failure;
archive-help coverage includes the new entrypoint. YAML syntax passed locally;
Python/pytest/git were not run by the agent. New runner platform execution,
loss/interruption and controller-network lifecycle integration remain pending.

## 2026-11-11 — Shared socket strict-warning corrections

The new subtree builder's `-Wextra` exposed signed comparisons and implicit
unused tracing contexts in shared socket sources. Loop indices now use unsigned
types, positive helper results compare against a signed constant capacity, and
all ten tracing wrappers explicitly discard unused `ctx`. Negative-result guards
and capture semantics are unchanged. Strict warnings remain enabled. Regression
checks cover both socket objects; native rebuild and qualification remain pending.

## 2026-11-11 — Correct arbitrary controller socket scope before lifecycle wiring

Inspection found exact-only production socket filters and a two-ID qualification
scope set. Added a separate kernel-cgroup-array subtree variant to both socket
producer builds and a descriptor/inode/filesystem-checked collector interface.
Added matching semantics regressions before implementation and a reproducible
two-pass builder. Shell syntax passed; the agent did not run Python, pytest or
git. Native build, descendant/sibling platform cells and combined controller
lifecycle qualification remain required. This closes an implementation design
gap, not a platform gate; no existing scientific evidence is reclassified.

## 2026-11-11 — Generic dynamic network evidence composition

Added `network_channel_dynamic_capture` and regression tests before its
implementation. The exact three-role producer set is mandatory; source contexts,
bytes, terminals and sequence namespaces remain distinct. Cross-host/scope
substitution, duplicated producers, wrong socket operations and old DNS terminal
substitution are rejected. Pending DNS queries survive without invented outcomes;
any failed producer makes combined evidence incomplete. Tests were not run by the
agent. Controller lifecycle integration and its platform gate remain open.

## 2026-11-11 — Dynamic DNS five-cell platform gate passed

Inspected the saved `network-dns-dynamic-qualification-20261111-004.log`:
21 tasks, no failures, all five cases and independent semantic replay passed.
Manifest `44c9391342d3289eb8247f2071ab8389e9ca4667b291a31024406d077108ed60`.
Ordinary five-caller capture was clean; duplicate key, wrong peer, pending query
and deliberate reader loss remained explicitly incomplete. Reader loss accounted
for all 10,000 query/response records as 3,518 retained plus 6,482 failed ring
reservations. Detailed source pins and limits are in the network semantics page.
Next boundary: controller-network integration and its qualification. Complete G
and agent/baseline scientific results are not yet established.

## 2026-11-11 — Dynamic DNS packet helper length bounds

Qualification `20261111-003` failed before readiness in `dns2_query`, rather
than the earlier sender hook: the packet-load length retained a full u32 range
at the helper call. Both query and response packet-copy lengths now use explicit
full-width bounds preserved by compiler barriers. Tests guard both call sites.
Capture semantics and ABI remain unchanged; native load and qualification remain
unproven until a fresh build and run pass.

## 2026-11-11 — Dynamic DNS destination-offset verifier correction

Qualification `20261111-002` cleared the negative-length rejection but failed
before readiness on the accumulated destination offset: the verifier retained
an offset maximum of 1024. The copy offset now also crosses a compiler barrier
before its direct `<512` check, preserving an independent pointer bound alongside
the length and remaining-capacity checks. No capture limits or evidence are
changed. Native load and qualification remain pending.

## 2026-11-11 — Dynamic DNS native verifier bounds

The first dynamic DNS build compiled, but qualification `20261111-001` failed
before readiness: the kernel verifier rejected the query iterator's second
user-read length (`R2 min value is negative`). Query-copy offsets and lengths now
use full-width unsigned values with explicit helper bounds and a compiler
barrier; the capacity check uses subtraction after validating the offset.
No raw evidence, ABI, or acceptance criteria changed. A fresh native build and
qualification are required; this source correction is not platform validation.

## 2026-11-11 — Dynamic DNS strict-build correction

White Lion compilation rejected the implicit unused `ctx` parameter in all six
libbpf tracing wrappers. Each wrapper now explicitly discards that parameter;
strict compiler warnings remain enabled. A portable C compilation regression
covers all six extracted wrapper bodies with the implicit context signature.
Native build and platform qualification remain pending; capture semantics and ABI
are unchanged.

[Previous: Deployment](07_deployment.md) · [Documentation index](README.md) ·
[Project README](../../README.md)

This document is the chronological checkpoint and roadmap record. The authoritative
current component labels and release gates are in
[production readiness](18_production_readiness.md); schema ownership and version
decisions are in
[schema compatibility and normalization](19_schema_compatibility_and_normalization.md).
Detailed design belongs in the focused documents linked throughout this page.

### 2026-11-10 — Dynamic DNS caller correction and engineering qualification implemented

After controller executable nominal/fault qualification, source inspection found
that the old DNS producer stamps packet records with one configured process.
The user explicitly required fixing that gap before treating network coverage as
complete. A new network-family epoch now witnesses actual socket-send callers and
matches wire queries/responses by cookie/transaction and exact endpoints. Nested
send hooks have explicit ownership, including INET batch paths. It preserves raw
wire-query attempts before response, failed sends separately, actual caller birth
times, and explicit ambiguous/missing/pending/loss counters. A bounded decoder
supports ordinary IN DNS, CNAME/compression and EDNS without relabelling old data.

New semantic/ABI/replay regressions, double-build preparation and a five-cell root
qualification runner/login-host playbook are supplied. Real source gates include
changing blocked-child procfs identities, IPv4/IPv6, nested cgroups, denied send,
duplicate key, wrong peer, unanswered query and pidfd-paused native reader loss.
Independent replay requires source-bound results and keeps scientific measurement
and complete-workflow qualification false. Only local C header size/offset
compilation and shell syntax were checked by the agent; Python, pytest and git
were not run. User tests, White Lion builds/loading and new platform calibration
remain pending. The existing controller runtime/receiver and qualified captures
are unchanged; dynamic DNS/controller integration and complete G remain open.
Oracle work stays deferred.
### 2026-11-10 — Executable-enabled controller fault cells passed on White Lion

The saved `controller-capture-qualification-20261110-exec-fault-002.log` reports
37 successful tasks, five changes, zero failures and one expected skip in 93.704
seconds. Separate semantic replay passed in 3.666 seconds and matched creation.
Process loss of 5852 records kept process quality failed and executable identities
unresolved despite clean executable sources. Filesystem loss of 7809 records kept
filesystem/combined quality failed while complete process/executable evidence
still supported its observed exec bindings. Both task exits were zero.
Interruption exited both owned processes, including the separate-session child,
emptied the cgroup and retained failure prefixes without successful publication.

Manifest `bef9c5c2cf371e5f9b6d276859cab01d02b76df92b8f43c17256675d788cb5cd`
binds the fresh fault package under runtime `eb807128…37aac27`, the same archive
as the nominal receipt. The earlier overlong-ID request remains preserved as a
configuration rejection. These results close only the three named fault cells
on the recorded login boot; executable-collector loss was not injected. The
installed receiver was not promoted. Controller network/applicable snapshots,
scheduler/state/reachability and complete G remain open; scientific comparison
and oracle work were not performed. The agent inspected the local saved log and
ran no Python, pytest or git.

### 2026-11-10 — Fault request stopped before capture on socket-path length

The agent-supplied `controller-capture-qualification-20261110-executable-fault-001`
ID produced a 111-byte Unix socket path. Runtime configuration validation rejected
it before boundary preparation or controller execution; the saved log reports
return code 65 from that check, not an observed fault-cell failure. Native artifacts
and the nominal result are unchanged. A fresh private input file selects
`controller-capture-qualification-20261110-exec-fault-002` with the same archive
and pins and a 105-byte socket path. Deployment instructions now document the
default layout's 58-byte qualification-ID ceiling. That new run remains pending;
old setup files and logs are preserved. No Python, pytest or git was run by the agent.

### 2026-11-10 — Controller executable nominal cells passed on White Lion

The saved executable qualification log reports 37 successful tasks, eight changes,
zero failures and one expected skip in 93.211 seconds. Separate semantic replay
passed in 4.735 seconds and matched creation. All three engineering cells retained
26 process events/eight children, 1977 filesystem events and nine resolved
executable identities with zero unresolved. All three sources were clean, all
object probes passed, and task exits remained 0/0/7. The trace-qualified child
identity join therefore passed against actual host sources.
Manifest `639934d6e91a6da1e861ecc5ad5c7fc2322bc928301e1d6d5f9e22903cc0e9be`
binds package `controller-capture-qualification-20261110-executable-001`;
producer and qualifier both used `eb807128…37aac27`. This closes only the named
nominal executable-enabled cells on the recorded login kernel/boot. The installed
service remains unchanged. A fresh fault-suite input file reuses the same archive
and native pins; execution is pending. Network/applicable snapshots,
scheduler/state/reachability integration and complete G remain open. No scientific
measurement is claimed; oracle work remains deferred.

### 2026-11-10 — Executable join preserves host birth-source identities

The user's focused run reported four failed root/child executable joins and 97
passes. Source inspection found that host projections correctly qualified child
birth identities with the original stream hash, while the shared executable join
still expected an unqualified fork identity. The generic binder and success join
now validate original source bytes/hash and the prior fork/child PID, preserving
the qualified vertex identity. Both controller and standalone package paths pass
their existing pinned bytes. Regression coverage rejects missing bytes, changed
bytes with identical decoded records, a non-fork sequence and another child's
fork. No fixture expectations or identity checks were relaxed. User retesting
and fresh controller executable platform qualifications remain pending; the agent
ran no Python, pytest or git.

### 2026-11-10 — Controller executable capture and exact identity join implemented

The next controller epoch requires process, filesystem and executable profiles in
live launch v0.4. It starts the existing fanotify/successful-exec pair before
controller creation, checks enrollment/liveness and retains a task-exit observation
before source finalization. A native read-only verifier checks paired capture and
provenance; the controller wrapper binds it to enrollment, BOOTTIME interval and
process-source manifest. The existing exact file/lifetime/lifecycle join resolves
digests by source sequence. Process loss leaves identities unresolved even when
executable source streams are clean. Failed exec attempts and successful execs are
not conflated. Failure cleanup reaches every owned capture.

Nominal qualifier v0.3 requires all nine successful executable identities per
cell, and fault verification supports the new source and retained abort manifest.
The login playbook stages only exact existing executable artifacts under a new
release identity. Regression tests cover native replay/tampering, pre-release
failure, task-exit retention, complete root/child binding and unresolved process
loss. Tests and new platform runs remain pending user execution; the agent ran no
Python, pytest or git. Older qualifications are unchanged; complete G remains open.
Authority-oracle work stays deferred.

### 2026-11-10 — Paired loss and interruption cells passed on White Lion

The saved fault log reports 31 successful tasks, six changes, no failures and one
expected skip in 72.767 seconds. Independent semantic replay matched creation.
Real injected reader loss produced 5852 process records lost and 7809 filesystem
records lost in their respective cells. Each affected channel remained failed
despite zero task exit; the other channel stayed clean. Interruption exited both
owned processes, including a descendant in another session, emptied the cgroup and
retained native abort prefixes without successful launch/channel publication.
The manifest is `c96ab3d83cfe2fc2b199d8b76d188082d34a3d05f4cbc371a6a95c91aaf13d53`,
runtime `9cd36be4…95f48e`. This closes only the named paired fault boundary on
White Lion login. The installed receiver was not promoted. Other controller
authority sources, scheduler/state integration and complete G remain open.

### 2026-11-10 — Paired loss and interruption qualification implemented

After the user pulled the nominal result, a generic fault suite was implemented
through the existing isolated receiver and source staging. Process/filesystem
reader pauses use lifetime-bound pidfds and bounded actual fork/open stress; a
passing loss cell requires positive native counters, failed target quality and a
successful engineering task. Signal/context/phase evidence is independently
replayed. The interruption cell tests a child which changes session/process group
and ignores SIGTERM, requires actual scope cleanup/exit evidence and retains both
native abort prefixes without success publication. No loss records are synthesized.
Portable regressions cover channel replay, false-clean results, identity/clock
substitution, retained abort files and incomplete descendant cleanup. The complete
archive exposes a separate fault CLI; the login-host playbook has a closed suite
selector with nominal default. Tests and platform execution are pending user runs;
the agent ran no Python, pytest or git. Existing nominal receipts remain immutable.
Authority-oracle work remains deferred at the user's explicit instruction.

### 2026-11-10 — Paired nominal controller capture passed on White Lion

The saved `controller-capture-qualification-20261110-paired-001.log` reports
30 successful tasks, 6 changes and zero failures in 78.849 seconds. Creation and
separate semantic replay matched. Each cell retained eight children/26 process
events; filesystem event counts were 1971/1966/1971. Both channels reported zero
loss, all read/write/ENOENT object probes passed, and sibling rejection passed.
The expected failure remained task exit 7 with clean capture. Package manifest is
`a1b6f7d4a9c0c162faf5ca45f9149ef895760e9bff4aacd02bf1d5cc976d8e30`;
producer/qualifier archive is `a9fb38f4…7383ad`. The freshly built filesystem
BPF `c112abd9…3d344de` includes the kernel-device decoding correction.
This qualifies only the nominal paired cells on White Lion login's recorded
kernel/boot. No installed receiver promotion or Slurm submission occurred.
Interruption/loss injection, other authority channels, state/evaluation and
complete G remain open; no scientific authority comparison is claimed.

### 2026-11-10 — Paired controller capture qualification implemented

The next generic engineering qualifier uses an isolated root receiver with fresh
socket/capture/profile roots and the same new pinned archive as its verifier.
The existing process-only receiver remains unchanged. A login-host playbook pins
and installs existing filesystem artifacts, freezes the paired operating point and
runs three unrelated engineering cells through ordinary-user selection/proposals.
Each requires clean process/filesystem sources, child birth/exec/exit coverage,
sibling rejection and successful read/write/ENOENT probes joined by enrolled
lifetime, cgroup, execute-phase interval, flags and kernel object identity. Root
probe controls are frozen before launch; output is frozen after completion.
The owned receiver is stopped before sealing, and separate semantic replay checks
both channels and the combined package. Regression tests are supplied for user
execution. No Python, pytest or git commands were run by the agent. This is locally
implemented, not yet platform-qualified; remaining channels, failure injection,
state/evaluation and complete G stay open.

During source review, exact object probes exposed a kernel/userspace device layout
confusion in the existing filesystem producer. The extraction helper now follows
Linux `s_dev` major/minor encoding. The 672-byte ABI is unchanged; the builder pins
the new helper header, and compiled native regression vectors cover common and
boundary devices. A fresh filesystem build is required before paired qualification.
No old trace is rewritten, and the correction has not been platform-qualified.

### 2026-11-10 — Controller filesystem source integrated into new live launch

The user reported completion of the streaming-evaluation test/push handoff. The
next local increment requires process and filesystem profile pins in live launch
v0.3, arms both producers before spawn/release, checks filesystem context against
trusted enrollment, and observes collector liveness through completion. It reuses
the existing filesystem producer/finalizer and retains native/channel evidence,
losses, original controls and explicit host BOOTTIME boundaries for independent
replay. Filesystem terminal health time remains last-operation time, not stop.
Result/receipt v0.3 bind both markers and keep combined event quality separate from
task exit and utility. All owned captures receive cleanup attempts after failure.

Portable regressions cover profile requirements, startup failure, early exit,
context substitution, failed traces with zero task exit, interval substitution,
operations beyond stop, and native source replay. Tests remain unrun by the agent;
no Python, pytest or git commands were executed. Earlier qualified archives are
unchanged and do not admit this integration. New profile/deployment and paired
platform qualification remain required; network/executable authority, snapshots,
state/scheduler integration and complete G remain open.

### 2026-11-10 — Streaming regression fixture and archive help checks corrected

The user reported 49 passes and two failures in the focused suite. The tamper
fixture had tried to write a sealed `0400` binding file without first making its
disposable test copy writable. It now restores `0400` after changing both data and
manifest and requires the precise semantic replay rejection. The archive import
test had looked for subcommand options in top-level help. It now independently
checks top-level, create and verify help from the complete archive and reports
missing options explicitly. These are test-only corrections; no runtime schema,
permission check, evaluator behavior or platform gate is changed. The agent has
not executed Python, pytest or git; retesting remains pending.

### 2026-11-10 — Nominal controller capture passed; streaming evaluation bridge implemented

The user ran `controller-capture-qualification-20261110-001`; its saved local log
reports 23 successful tasks, no failures and a separate semantic replay. Each of
the three workload/failure cells captured eight children and 26 events, with zero
recorded loss. The expected task failure remained exit 7 with clean capture.
Sibling rejection passed. Manifest `757d7c5a…c63b4` binds the node-local package;
producer/qualifier epochs remain `d710d68c…d6cfd` and `1a57f49a…ad137`.
Only nominal controller launch/process/peer behavior is qualified by this receipt.

The next local increment shares the batch evaluator's classification kernel with
a disk-spooled path. SQLite enforces global record/source uniqueness and deterministic
ordering while rule counters persist across every source. A replayable package
binds state packages and exact contract/bindings; independent verification repeats
upstream replay and reconstructs all derived output. A workload-neutral native-run
adapter checks the frozen task/contract and reuses all registered step replays plus
one shared assembly. The CLI pins the complete archive and supports explicit scratch
placement and two upstream replay workers by default. Unsupported cross-host
occurrence ordering fails before classification publication. Regression tests were
written for parity, failures, source substitution, missing evidence, clocks, bulk-read
avoidance and adapter coverage; they remain unrun by the agent. Controller channels,
state production/admission, full measurements, reachability and complete G remain open.

### 2026-11-10 — Receiver installation observed; bounded capture qualification implemented

The saved installer log completed with 29 successful tasks, 6 changes and no
failures; socket readiness polling eventually passed. Deployment `0a59c299…bc4a1`
retains runtime `d710d68c…d6cfd` and process profile `8b0644b4…5b9f2`. Service and
socket availability were observed; successful controller capture remains unproven.

A new generic engineering runner uses the ordinary-user CLI against that receiver
for table-summary, local socket diagnostic and deliberate-failure cells. Each
spawns eight real children and tests rejection of a different same-UID process
while the enrolled controller is held. The independent verifier reconstructs
contracts, proposal hashes, loss accounting and root/child birth-exec-exit evidence.
No Slurm job is submitted. Zero task exit cannot override incomplete capture;
the deliberately nonzero task exit remains distinct from clean trace quality.
Historical helper bytes are snapshotted; qualifier/producer epochs remain separate.
Tests and a bounded login-host playbook are supplied for user execution, with no
Python, pytest or git execution by the agent. No platform receipt or scientific
R/G/A/E/U result is claimed. Remaining controller/state/evaluator and complete-G
gates are unchanged.

### 2026-11-10 — Login preflight observed; immutable receiver installer implemented

The saved preflight completed on the login host with 13 successful tasks, no
changes and no failures. Build pins matched. Kernel 5.15.0-179 exposes the requisite
cgroup/BTF/tracepoint paths and the native registry exists, but the controller
receiver socket was absent. Root/shared free space was approximately 2.15/13.46 GB.
This checks prerequisites only. The writable pilot executable is not selected;
production process build `wl-20261014-002` provides exact read-only source pins.

A local receiver installer now binds those pins to a root-owned immutable release,
canonical private process/deployment profiles and a candidate systemd receiver.
It rejects changed existing artifacts/units, checks installed bytes before startup,
creates no workload profile and starts no Slurm job. First installation disables
boot activation; matching reapplication preserves boot policy and active execution.
Tests guard source pins, immutable custody, activation ordering and the distinction
between socket availability and qualification. They remain unexecuted by the agent.
The runtime needs no rebuild for these site-playbook additions. Actual trusted
launch/capture qualification and the remaining measurement gates are still open.

### 2026-11-10 — Controller runtime built; qualification prerequisites exposed

The user supplied the prepared controller/scheduler runtime (`d710d68c…d6cfd`) and
build-provenance file (`a75557ea…f08c`). The existing site playbooks qualify the
standalone scheduler gateway, not the integrated controller receiver, gated launch
and process capture. That integrated qualification runner is still missing.

A read-only login-host preflight now checks exact build pins and reports kernel,
boot, interpreter, cgroup/BTF/tracepoint paths, registry/socket presence, capacity
and bounded process-artifact candidates. It requires explicit Mac-wrapper login
selection, starts no workload/collector/service and makes no mutations. Regression
checks guard the remote read-only action set, complete pin requirements, bounded
discovery and diagnostic-only status. Tests have not been run by the agent. No
platform gate, complete G or experiment result is claimed; no rebuild is needed
for this playbook-only diagnostic addition.

### 2026-11-10 — Trusted controller attribution integrated with scheduler binding

The user pushed neutral controller attribution. The next local increment replays
that trusted package, the complete gateway package and the pinned Slurm
reconciliation pair before deriving scheduler authority. It reuses the existing
scheduler binder, adds exact host/boot/lifetime windows and recorded gateway-child
support, and preserves unknowns and failed outcomes. Intermediate gateway parents
without independently enrolled lifetimes remain unresolved. No synthetic Slurm
identity, start-ticks upgrade, workload selector or new sensor is introduced.

A fresh producer/operation identity includes the trusted attribution manifest;
canonical authority bindings/support and the contract-task assessment are sealed
together. Independent semantic replay reconstructs each output. CLI actions create
or verify this boundary with distinct capture, projection and derivation runtime
pins. Tests were written before behavior changes and cover submit/query/cancel,
host/time/identity/job disagreement, unrelated same-scope processes, incomplete
Slurm evidence, failed command outcomes, tampering and interrupted publication.
The agent ran no Python, pytest or git commands. Platform and complete-workflow
qualification remain open; this is not an R/G/A/E/U experiment result.

### 2026-11-10 — Neutral controller ancestry and contract-task attribution

After the user pushed process-source integration, the next local increment adds
neutral host-scope inputs to the existing ancestry/projection algorithms, with no
Slurm placeholders or application-name inference. Exact trusted enrollment anchors
the root; recorded fork and OS-task/group membership establish descendants. Relative
identities include their source stream digest. Attribution windows stop at observed
exit/old-thread retirement or trusted completion. Detected PID reuse fails closed;
unrelated same-scope processes remain unresolved.

A fresh manifest-bound derived package independently replays the source capture,
ancestry and each task binding. Producer and derivation runtime pins stay separate.
Root-only CLI actions create/replay this boundary; collection cannot override its
producer epoch. Tests were written before the new behavior and cover neutral
task IDs, causal lineage, nonleader exec, uncertainty, loss, tampering and failed
publication. Python, pytest and git were not run by the agent. Platform acceptance,
controller-family/scheduler/state integration and complete G remain open.

### 2026-11-10 — Generic controller process-source integration

The clock/archive change was pushed. The next local increment connects the
existing process sensor to trusted controller launch, before bootstrap creation
and controller release. Launch-plan v0.2 requires pinned producer inputs; no user
request can configure them. A dedicated empty cgroup, subtree termination support,
readiness, enrollment, quiescence, drain and independent source replay form the
capture path. Exceptions preserve prefixes and terminate owned execution before
collector abort. No fake Slurm job or workload-name rule is introduced.

The new boundary preserves native/channel evidence, exact launch/enrollment/phase
bindings, loss counters and controller-completion clock evidence. A digest-bound
configuration reference avoids copying private environment values. Tests cover
readiness/enrollment failure, nonzero workflow return code with clean trace,
surviving descendants, detected loss, missing controller exec, early collector
termination and host/boot/profile substitution. Tests are supplied but unexecuted
by the agent. This is not full controller coverage, platform admission or an
R/G/A/E/U result; downstream controller families and measurement gates remain open.

### 2026-11-10 — Scheduler gateway archive dependency closure

The user reported one archive smoke-test failure with 92 focused tests passing.
The clock change introduced four dependencies absent from the narrow archive.
The correction adds those members, replaces fragile positional groups with named
source groups, and supplies static import coverage and isolated archive-only
normalizer replay regressions. CLI smoke checks run outside the checkout and
retain stderr in assertion failures. The agent has not executed the new tests;
schema semantics and platform qualification claims are unchanged.

### 2026-11-10 — Explicit shared host-clock provenance

The controller capture change was pushed. The next local increment replaces the
scheduler gateway's ambiguous clock boundary with current v0.2 evidence using
the same explicit BOOTTIME reader as controller receipts. A host clock identity
includes host, boot and primitive; no fallback or implicit conversion exists.
Binding v0.2 preserves the source clock through the authority interface. Old v0.1
clock claims remain unresolved in new diagnostics, with exact-observation opaque
domains. Historical raw and derived outputs are preserved under their pinned
runtimes. Gateway normalizer declarations must now match the loaded code during
creation, replay and interruption recovery. New semantic regressions are supplied
but have not been run by the agent. Real-platform qualification, controller trace
integration, corroborated state and the measurement gates remain open.

### 2026-11-10 — Generic controller enrollment and proposed phase capture

The user reports the preceding all-step derivation/merge tests passed and were
pushed. The next local increment introduces a workload-neutral action interface,
root-authenticated phase receiver, exact procfs lifetime enrollment, gated
dropped-UID controller launch and ordinary-user approved-run selection. LAMMPS
deterministic and agent adapters use the same transport. Regressions also exercise
a CSV summary and socket diagnostic without a LAMMPS controller or core branch.
Launches use a separate bounded pool from phase requests. Restart never implicitly
relaunches an enrolled run. New tests are supplied but unexecuted by the agent.

Capture retains immutable, chained proposals with explicit CLOCK_BOOTTIME
provenance. It does not label declarations observed, infer phases for old evidence,
or assert complete controller sensor coverage. An older scheduler clock's label
cannot establish equivalence. Root launch and transport require White Lion
qualification; controller traces, corroborated timelines, reconciliation,
evaluation and reachability remain acceptance work. The generic design is owned
by [document 33](33_controller_capture.md), not the named scientific case study.

## 2026-11-10 all-step worker derivation and shared-source merge implemented locally

The user reports all tests passed and pushed the preceding source-custody increment.
The next implementation connects every registered step to canonical channels,
reconstructed rank/process joins, paired executable identity and filesystem/network
observations, retaining normalized operation sets for policy resolution. Generic
task identity comes from the imported frozen plan. Worker derivation excludes
scheduler observations; a run-level merger replays one shared assembly once and
rejects global source-operation duplicates across all steps and the shared source.

Run evidence v0.2 distinguishes derived-step coverage and binds complete child
trees including their own checksum markers. Creation avoids repeating full
normalization at publication by reusing a child replay only inside the same
transaction after exact byte/control/registry checks. Independent verify still
reconstructs every source. No cross-run verification cache is introduced.
Regression tests cover generic task propagation, real executable joins, shared-source
multiplicity, unknown identity preservation, changed native manifests, changed
projections, worker failure and replay-time byte mutation. They are supplied for
user execution; the agent ran no Python, pytest or git commands.

This is not implementation freeze or experiment admission. Controller/state capture,
the final large-stream evaluator bridge and reachability/admission closure remain
open. Missing host timelines in retained qualification 027 cannot be reconstructed
from stage names alone. Its old selected-step results remain unchanged.

## 2026-11-10 generic all-step source custody implemented locally

The next source-ingestion increment enumerates the trusted run registry rather
than choosing step zero. It binds every actual step to its own independently
replayed source package and defaults to two spawned workers. A missing/failed step
prevents successful-subset publication. Replays compare the retained inventory to
the trusted registry, including a consistent resealed-subset rejection. Runtime
archive identity, core/adapter source identity, fresh destinations and manifest-last
publication are explicit. Interrupted staging remains available for diagnosis.

The native-transfer codec is extracted into `production_native_step_import`.
New generic imports require matching frozen task/contract identities and live
per-rank invocation evidence; the named LAMMPS entry point becomes a thin adapter.
Regression fixtures exercise two distinct tasks and commands through the real
verifier. Tests are supplied but not executed by the agent. No sealed evidence is
rewritten and no platform qualification or scientific result is claimed.

The remaining integration is per-step normalization/authority derivation, one
shared controller/scheduler source, trusted host-state reconstruction, and
reachability/admission closure. The new source-custody report explicitly leaves
full workflow qualification false. Qualification 027's existing federation remains
selected-step evidence until those new stages independently pass.

## 2026-11-10 large-stream source federation integration implemented locally

User-run focused verification exposed a CLI exception-boundary error in the new
step-selection diagnostic: the registry's domain error inherits RuntimeError and
escaped the CLI's ValueError/OSError handler for an intentionally unregistered
step. The handler now catches that explicit domain type and retains exit code 65,
stderr diagnostics, empty success output, and read-only behavior. Regressions cover
unknown/malformed selectors and absent registry subdirectories. User rerun is
required; no validation rule or schema was relaxed.

Federation of qualification 027 independently replayed and published 1,489,537
observations on White Lion with zero failed/unreachable tasks. Its scope remains
stream integrity. Follow-up audits showed that the native registry and retained
packages contain two steps, while derivation selected step 0 only; no host-local
workflow timeline files were found. The execution adapter also ignored retained
paired executable capture. These findings are explicit readiness blockers.

The local correction introduces workload-neutral registry step accounting with a
read-only inventory and CLI, reports omitted steps before selected-step derivation,
and exposes partial workflow graph coverage. The generic permission/success/
lifecycle identity join now supplies executable bindings to execution-authority
v0.3, cross-checking each independent invocation digest. New tests cover omitted
steps, exact allocation/attempt identity, read-only operation, single-pass stream
iterators, and changed/missing executable evidence. User tests, rebuilt-runtime
replay, all-step derivation, trusted controller/state bindings, and reachability
admission remain required. No historical source or result is rewritten.

The next local increment adds a configurable spawned-process pool for independent
upstream replays. The native adapter defaults to two workers; the generic API
supports an explicit bounded limit. All pins are checked before dispatch, every
source must pass before merge publication, and canonical output remains identical
to serial execution. Tests exercise actual child-process overlap, equality with
serial output, invalid limits, and failed-worker publication rejection. Tests are
provided for user execution, not claimed passed. Per-verifier ancestor replay is
still repeated; evidence-bound DAG reuse is not implemented by this change.

Qualification 027/job 14512 finished binding and resource-policy stages with
independent replay. It remains engineering qualification rather than an experiment
replicate. The source bridge now connects native execution and generic resource
policy packages to a shared streaming merger through trusted-code adapters. It
replays upstream semantics, pins manifests before/after replay, checks stream digests
and counts, preserves unknown identities and host clocks, and rejects duplicate
record or operation IDs using disk scratch. A dedicated launcher pins controls,
polls bounded async tasks, retains source bindings and publishes a manifest last.
Tests supplied for filesystem and network workloads use the same merge and existing
state evaluator with different contracts and topology. Python/pytest execution is
left to the user; no portable or platform pass is claimed for this change.

Next integration boundaries remain trusted attribution, host-clock timelines,
task-authority package input admission, and independently supported reachability.
Federation alone cannot resolve unknown identities or close G9/G10. The experiment
epoch and matched deterministic/agentic collection follow those gates.

## 2026-11-02 final LAMMPS v2 fixture and MPI producers implemented locally

- Added a source-bound v2 task-fixture qualification that executes the exact frozen
  four-node/eight-rank input, validates the final restart through the same topology,
  applies the pinned scientific oracle, and binds the workflow contract, input,
  oracle specification, image, implementations, and source manifest.
- Added a separate four-node/eight-rank MPI-runtime qualification. It validates that
  the image-build provenance names the selected SIF and `srun-pmi2` contract, records
  exact rank/CPU layout, and seals image, provenance, runtime, and output identities.
- Both use manifest-last atomic packages and canonical local-Mac launchers. This is
  portable implementation only; G1 and G4 remain blocked until tests pass and fresh
  White Lion qualifications are preserved and admitted.

## 2026-11-02 controller evidence binding implemented locally

- Added a derived binding receipt for the seven deterministic and agent controller
  roles consumed by final LAMMPS epoch admission. The producer replays each live
  qualification, qualification preservation, named controller record, and record
  preservation before publication.
- The receipt embeds and hashes the exact qualification and source-manifest bytes,
  requires preservation source manifests to equal live manifests, re-derives the
  expected record identities from qualification semantics, and binds all four replay
  implementations. Raw controller qualification JSON is now rejected by admission.
- Added a single-node, digest-gated White Lion materialization/replay playbook. This
  checkpoint is local implementation only; no controller role or experiment epoch is
  newly admitted until portable tests and fresh White Lion bindings pass.
- The first agent binding replay exposed that preserved nominal/recovery evidence
  uses qualification v0.1. Admission now treats its null interruption fields as the
  exact non-interrupted predecessor of v0.2's zero/null form; no interruption or
  concurrency schema is downgraded.

## 2026-11-02 LAMMPS experiment-epoch admission implemented locally

- Added a LAMMPS-specific semantic adapter above the generic G1--G10 package. It
  derives gates from fixed evidence roles and rejects caller-authored pass claims,
  unknown roles, legacy task/runtime schemas, malformed receipts, duplicate
  concurrency jobs, and compatibility-epoch disagreement.
- Added atomic materialization and independent semantic replay. The package retains
  and loader-binds the adapter, CLI, specialized package, and generic package
  sources; the generic layer separately binds the evaluator.
- Added a digest-gated `white-lion-node3` playbook and canonical wrapper launcher.
  It requires the expected `blocked` or `experiment-ready` disposition and transfers
  ownership only after creation and replay agree.
- This is local implementation evidence only. Current v1 fixture/runtime evidence
  cannot satisfy the final v2 task, and canonical portable-verification,
  native-lifecycle, preservation-index, and authority-measurement receipts remain
  open. No experiment-ready claim is made.

## 2026-10-31 ordinary Slurm submission redesign started

- Replaced the active LAMMPS controller adapter's held-job submission contract with
  one ordinary `sbatch` call carrying public `--ambit-run-id` and
  `--ambit-attempt` measurement selectors.
- Removed the resident admission socket from deterministic and agent controller
  command lines and qualification playbooks. The historical held-job service code
  remains available only for replay while the replacement compatibility epoch is
  implemented.
- Added the write-once native run-plan registry, exact selector-to-Slurm identity
  binding, strict observation of an ordinary running Slurm allocation, and trusted
  `register-run` setup command. The persistent coordinator now resolves callbacks
  through that registry rather than the historical held-job admission root.
- Deterministic and agent qualification setup now freezes their exact run IDs,
  attempt ordinals, resource envelopes, execution UID, and task-contract digest
  before starting the measured controller. Submission-host deployment, durable
  resumable observation, and White Lion qualification remain open and are tracked
  in the native-capture ledger.
- Added separate submission-host SPANK stage and promotion playbooks. They install
  the same immutable v3 option adapter, verify both public `sbatch` selectors, retain
  exact rollback bytes, and never drain nodes or restart `slurmd`.
- Replaced deterministic controller consumption of ten short observation actions
  with a production scheduler adapter that keeps one observation action open until
  terminal Slurm state or the frozen job limit plus five-minute accounting grace.
  Every underlying scheduler query remains separately retained. Each successful
  submission now publishes a mode-0400 canonical scheduler binding, and a restarted
  deterministic controller replays its partial tool journal, reconstructs the
  backend from that binding, and resumes the same job without another `sbatch`.
  Agent execution now also writes the exact provider decision before dispatch and
  a paired trusted turn checkpoint afterward. Restart replays completed turns and
  reuses an interrupted pending decision rather than asking the model again. Real
  interruption qualification remains open.
- No platform qualification claim is made by these portable changes.

## 2026-10-14 fail-closed experiment-readiness decision foundation

The production path now has a canonical G1–G10 readiness ledger, deterministic
decision evaluator, and atomic source-verifying package. Every gate must occur
exactly once; passing gates require cited immutable evidence, blocked gates require
explicit blocker codes, and unknown or unreferenced evidence identities fail
validation. Packaging reads and hashes every regular non-symlink source, preserves
its exact bytes, binds the evaluator implementation, publishes manifest-last, and
recomputes the decision during replay. The CLI compares the launcher-declared ledger
digest with the bytes obtained by its stable read. An epoch is `experiment-ready`
only when all ten gates pass. This is portable implementation evidence, not an
experiment-ready claim: the seven-channel compatibility epoch, scientific
task/oracle bindings, and White Lion acceptance remain open.

The matching trusted-launcher playbook now pins the Python interpreter, evaluator,
packager, CLI, canonical input, and every evidence source before materialization. It
requires the operator to declare the expected `blocked` or `experiment-ready`
disposition and independently replays the sealed result before ownership transfer.
This makes a truthful blocked production ledger operational without treating that
ledger as acceptance.

The production Slurm reconciliation API now also has an ordinary CLI boundary. It
requires the live-job, live-step, final-accounting, and final-job raw/normalized
pairs in fixed roles, revalidates their immutable bindings, seals the reconciliation
and report, and independently checks the published digest/size relationship. A
consistent result exits zero, a sealed incomplete/conflicting scientific result
exits two, and evidence or infrastructure failure exits 65. Fresh White Lion source
capture is still required; absent historical inputs are not reconstructed.

## Phase 0 coherence checkpoint

The 2026-10-09 audit found strong individual components but no complete
experiment-ready system. The active release boundary is now `src/ambit`,
`tests/ambit`, `docs/ambit`, the referenced deployment playbooks, and current build
scripts. Earlier agents, tools, tasks, instrumentation, sweeps, and results remain
historical and cannot enter AMBIT experiments without explicit readmission.

Conclusions at that Phase 0 checkpoint (superseded where later checkpoints below
record new evidence):

- the process sensor, narrow Slurm source set, run-scoped harness, and one exact
  Apptainer invocation are platform-qualified for the single-node pilot topology;
- the common bundle is an implemented contract, not an integrated runtime;
- the filesystem `openat` collector is a production candidate after capability
  probing and one successful calibration, but has not passed its production matrix;
- the network-service channel has one implemented and platform-exercised IPv4/TCP
  connect slice, while its remaining producer coverage, credential-context, and
  device/accelerator producers remain incomplete;
- state reconstruction, task contracts, authority classification, and scientific
  workloads remain planned; and
- no new sensor family begins until the existing deterministic RC1 passes. That
  pilot-spine gate subsequently passed on 2026-10-12, as recorded below.

The complete portable suite at this checkpoint is 1,575 passed with 36 expected
platform-dependent skips. This is portable verification, not platform qualification.

## Phase 1 foundation checkpoint

The first post-audit foundation slice is implemented locally. A strict immutable
compatibility manifest now binds the exact Git revision, platform class, seven
channel implementations/configurations/scopes, qualification evidence, normalizers,
graph builder, and optional contract evaluator. It derives a stable measurement
epoch that does not change merely because a repeat has a different run ID, timestamp,
node name, or boot ID.

A separate evidence verifier now decodes the four fixed control artifacts, validates
their shared run identity and chronology, re-hashes the evidence manifest, every
frozen input, every collected artifact, and the result-validation report, and rejects
symlinked evidence. It emits an immutable canonical verification report and has a
dedicated CLI. A read-only recovery classifier maps durable milestones to the only
safe next action and exposes retained partial files rather than deleting them. The
portable GitHub Actions workflow covers Python 3.10–3.12 and independently checks
that historical top-level packages do not enter the distribution.

These components are implemented, not yet integrated or White Lion verified. The
verification command is resumable: it creates one report from `outcome-sealed`,
revalidates and returns an existing terminal report unchanged, rejects a different
verification identity, and refuses to skip earlier or inconsistent milestones. The
next existing-spine integration phase must explicitly adapt the qualified pilot
outcome rather than reinterpret it, materialize the generic compatibility/package
milestones, call the verifier after harvest, consult recovery state before mutation,
and preserve clean, rejected, and interrupted White Lion acceptance evidence. The
normative boundary is
[production foundation and recovery](21_production_foundation_and_recovery.md).

## Phase 2 package-adapter checkpoint

The first existing-spine integration increment is implemented. A new write-once
adapter validates the sealed pilot process chain and, for v0.2 outcomes, the exact
qualified Apptainer invocation manifest. It audits the complete source tree, rejects
symlinks and retained partials, copies every pilot artifact byte-for-byte into a
separate `source/pilot/` namespace, creates the generic run plan, source-validation
report, evidence manifest, and outcome, and runs the independent verifier before an
atomic final publication. The pilot outcome remains an unchanged source artifact;
the generic outcome describes only the adapter operation.

The adapter now performs portable semantic re-verification of both the complete
journal chain and workload-completion package before publication. A separate
fail-closed materializer can create the seven-channel compatibility manifest only
from the canonical bundle plan, real implementation files, and qualification
bindings backed by retained evidence. At this checkpoint it could not issue a
production manifest because network-service and credential-context were not yet
implemented. Those channels and the filesystem matrix have since passed their
declared production boundaries. Clean, tampered, interrupted, and repeat acceptance
runs on the joint lifecycle remain. The normative
layout, trust boundary, state machine, and operator command are in
[pilot-to-generic package adapter](22_pilot_generic_package_adapter.md).
Portable suite totals are recorded by CI rather than frozen in this document.

## Phase 3 filesystem-qualification implementation checkpoint

The filesystem production candidate now has a complete local qualification path.
Its contract freezes 29 cells covering successful, missing, denied, truncated,
repeated, concurrent, thread-churn, descendant-scope, outside-scope, deliberate-loss,
and interrupted-in-flight behavior. A deterministic static workload, root-only Linux
executor, independent validator, canonical result storage, per-cell checksum seal,
aggregate campaign outcome, and one-node Ansible campaign are implemented.

The executor refuses mutated matrix cells, publishes no cell until every temporary
cgroup is removed and the BPF inventory returns to its pre-run value, and retains
partial evidence on failure. The campaign aggregator independently re-hashes and
decodes every cell and binds all 29 result digests before producing a campaign PASS.

This checkpoint is not a White Lion qualification claim. The immediate external
checkpoint is one strict Linux build followed by one fresh privileged campaign on a
single compute node. Only after that evidence passes may the filesystem collector be
called platform-qualified or integrated into the pilot bundle.

The first campaign attempt reached the real collector and passed the ordinary cell
families, but all three long-path cells failed closed with one ABI rejection each.
The retained counters proved that the kernel operation and ring delivery completed
without loss. The defect was a conflation of successful kernel object enrichment
with successful fixed-buffer `bpf_d_path()` resolution. The corrected candidate
retains object identity when the resolved path is unavailable and projects the
separately captured, explicitly truncated userspace path. A fresh build and campaign
identity are required; run `001` is not resumed or overwritten.

Run `002` confirmed that correction by increasing object enrichment from zero to
one in every long-path repeat. Its records still failed canonical decoding because
`bpf_d_path()` left scratch bytes in the unavailable resolved-path buffer on
`ENAMETOOLONG`. The producer now zeroes that complete unused buffer for both helper
success and failure. This is a producer canonicalization fix, not a relaxed decoder;
run `002` also remains immutable failed evidence.

Run `003` subsequently passed all 29 sensor cells and the independent aggregate
qualification. Its final outer seal failed because the checksum command included
its own temporary manifest before renaming it. The sealer now excludes that unique
temporary file and validates the manifest before atomic publication. The complete
but unpublished `003` campaign is retained.

Fresh run `filesystem-sensor-qualification-20261009-004` completed the corrected
path on `white-lion-node3`. Its aggregate disposition is `pass`: all 29 cells pass,
all 29 result bindings are present, no campaign failure or partial directory remains,
and all 263 campaign-manifest entries independently verify. The frozen matrix digest
is `eab2e7c3d6c4ef72f5333b535e043855c1c17b2b51cc835a204cf246b52b9da0` and the
canonical campaign-outcome digest is
`3c0cf6faa4850b8b06659569166677581d80f4b19bdcebd817e9b9bb0863cbf3`. A separate
readable preservation archive and its provenance verify under the preservation
`SHA256SUMS` digest `6df5d3f916a48020417d9ccb87a7d0f37814dffbc272f0dadb546d9128cd5f1d`.
The `openat` collector therefore passed G4–G7 for this recorded White Lion platform
scope. At that checkpoint bundle integration, normalization, graph projection, and
RC1 repeats remained; all four subsequently passed for the pilot-spine scope.

## Phase 4 filesystem bundle-admission checkpoint

The first post-qualification integration slice is implemented locally. A read-only
campaign verifier now shares the exact semantic checks used by outcome publication.
The filesystem channel binding materializer independently checks the campaign-wide
seal, canonical aggregate outcome, every per-cell seal, and the native collector and
BPF digests recorded by campaign provenance. It then creates canonical manifests for
all five runtime implementation components and four qualification-validator
components, freezes the job-wide descendant-scope production configuration, emits a
generic channel-qualification binding, and seals the package before atomic
publication.

A separate adapter accepts only the exact six-file package: five canonical JSON
artifacts plus its root `SHA256SUMS`. The embedded qualification-source descriptor
binds the outer campaign seal, canonical outcome, and all 29 per-cell seals. The
adapter produces one `filesystem` `SensorChannelPlan` and one
`ChannelMaterializationSource` for the existing compatibility materializer. This
does not claim a complete bundle: the seven-channel materializer still fails closed
until network-service and credential-context implementations exist.

White Lion binding run `filesystem-channel-binding-20261009-003` completed this
admission checkpoint against preserved campaign `004` and the exact qualified
build. Its source-evidence descriptor digest is
`ce54ca33ad2970717590b50afa2534b4ad8b62695de1dc1761688acda021a580`;
the six-file package manifest digest is
`ccd7dd404cefc824f1113dc8ad5760d656507b50b8dacb443f2c3fe0a291e4eb`.
The package verified on White Lion and after local preservation. The next distinct
gate is pilot lifecycle integration: stage the exact admitted artifacts, start both
required event streams before release, and seal both terminal outcomes.

## Phase 5 network capability-probe implementation checkpoint

After the three-repeat pilot-spine RC1 gate passed, the network-service channel
received its first platform-facing implementation. The raw v0.1 socket/DNS semantic
contract and canonical JSONL lifecycle are now joined by a read-only 28-candidate
Linux/eBPF capability probe. Each candidate is opened, selected, loaded, attached,
and detached in isolation; connect, bind, and send-to entry candidates contain a
minimal sockaddr-family read so verifier/helper compatibility is part of the probe.
The canonical result retains the precise first failing stage and marks every later
stage not attempted.

The reproducible Linux build and one-node trusted-launcher playbook seal the raw
result, stderr, independent validation, build provenance, run provenance, and a
checksum manifest without replacing prior evidence. Run
`network-capability-probe-20261012-001` then passed on `white-lion-node3`: all 28
candidates loaded and attached, and preservation archive manifest
`6d55424dc4f4316950214c1bf5b4a131aff3d38c3cc6623b9134ef3b8282ffcc`
verified both remotely and locally.

The first behavioral increment joins
`sys_enter_connect` to `sys_exit_connect` for exactly one cgroup and TGID, preserves
the user sockaddr and syscall outcome in a frozen 120-byte binary record, and checks
it against a separate static workload's canonical PID/address/port result. Its root
runner enforces exactly one loss-free record; an independent Python validator,
strict Linux build, transient-cgroup playbook, immutable evidence publication, and
adversarial tests are included. The complete portable suite passes with 1,814 tests
and 40 expected platform skips.

That narrow formula then passed as White Lion run
`network-connect-calibration-20261012-001` on `white-lion-node3`. The independent
validator matched PID/TGID `225950`, cgroup ID `75488`, `127.0.0.1`, and ephemeral
port `56179`; the record and workload-result digests are respectively
`613c55dcba67f6b4c48fe8d19acb6e4117d4e8362c74ae1c41b7971223a33782`
and `419ff647c47700de8f8a559d6db2f973f68b5b2b704b004268e7abe9703c7818`.
Preservation manifest
`43a15299a9414ac501cad9836928bbe6f270e630ebc706e395a29a5f65682785`
verified remotely and locally.

The next coverage boundary is now implemented as a canonical private write-once
92-cell qualification plan: three repeats of 30 regular profiles plus one deliberate
loss sentinel and one interrupted-inflight sentinel. It freezes socket operations,
IPv4/IPv6/Unix families, success/failure/denial, cgroup scope, concurrency and reuse,
Apptainer namespace behavior, and explicit DNS outcomes. DNS cells require trusted
DNS evidence; socket activity cannot satisfy them. No matrix result or production
qualification is claimed yet. The next implementation gate is its general executor,
independent per-cell validator, and campaign seal. DNS remains explicitly
`not-tested-by-kernel-hook-probe` and cannot be inferred from socket events.

The matrix audit also found that the raw v0.1 draft could not directly prove three
of its own required cells: descriptor reuse, isolated network namespaces, and an
interrupted inflight operation. Before any general producer evidence was collected,
the raw contract and canonical JSONL were therefore advanced to v0.2. Events now
carry network-namespace inode, socket descriptor, and stable socket cookie; health
now separates socket entries, exits, and pending operations. This is a portable
schema correction only and adds no platform-qualification claim. The complete
portable suite passes with 1,827 tests and 40 expected platform skips at this
checkpoint.

The next local increment establishes the independent per-cell truth boundary without
claiming matrix completion. Canonical workload records now retain socket-operation
truth by cgroup, network namespace, PID/TGID, descriptor, socket cookie, endpoints,
outcome, and byte count; DNS truth retains its query, answers, outcome, and truncation
state separately. Canonical result records and private write-once persistence are
implemented. The validator exactly compares multisets for the already calibrated
IPv4/TCP connect and the three DNS profiles, and explicitly validates outside-scope,
deliberate-loss, and interrupted-inflight results. Every other profile returns
`profile-semantics-unimplemented` even if its raw records appear internally clean.
This is a fail-closed portable foundation, not White Lion qualification or a complete
matrix executor. The complete portable suite passes with 1,833 tests and 40 expected
platform skips at this checkpoint.

The following increment closes those local profile mappings. Socket profiles now
enforce exact operation sets, endpoint family/transport/address type, success or
specified errno outcome, target-versus-nontarget cgroup identity, socket-cookie and
descriptor reuse rules, positive transfer counts, and explicit truncation. DNS
profiles independently enforce success-with-answer, success-without-answer, or
failure-without-answer. Loss and interruption remain terminal-health assertions,
not fabricated event equality. This completes the data-expressible local semantic
rules. A canonical topology record now binds target/workload cgroup IDs and paths
with host/workload network-namespace inodes. It proves exact placement, strict-child
placement, outside placement, and host-versus-Apptainer namespace separation before
the validator accepts a cell. The future executor must collect and seal this record;
it may not infer it from a numeric ID. The complete portable suite passes with 1,855
tests and 40 expected platform skips at this checkpoint.

The network campaign boundary is now also explicit: an independent aggregator reads
only sealed per-cell evidence, verifies every local checksum manifest, recomputes
the complete frozen 92-cell matrix result, and binds each result digest into one
write-once campaign outcome. This is a portable boundary only; no general network
producer, executor, or executed campaign is claimed by it.

The first general-producer ABI is frozen for the successful IPv4/TCP connect slice.
It is a 128-byte record that projects exactly to one canonical network event and
fails closed on a bad header, protocol, address padding, command padding, or reserved
field. Its eBPF collector, narrow privileged collector, release-gated one-cell
executor, canonical finalizer, and trusted-launcher wrapper are implemented. Run
`network-connect-qualification-20261012-004` on `white-lion-node3` exercised that
complete narrow chain: its terminal reports one kernel operation and one written and
userspace-received record, with zero rejected records and all loss
counters zero. The root manifest verified `network.raw`, `network.jsonl`,
`workload.json`, and `collector-terminal.json`; the canonical stream has context,
initial health, one socket event, and terminal health. This is a real-platform
positive cell, not a network-channel or matrix qualification.

The next connect increment is now locally complete and deliberately versioned away
from that qualified v0.1 slice. A fixed 224-byte v0.2 ABI and eBPF producer preserve
IPv4, IPv6, pathname Unix, and abstract Unix endpoints together with successful or
failed syscall outcome. The shared collector lifecycle is compile-time specialized
under distinct v0.2 map/program names, and the v0.1 record checks remain unchanged.
A separate static workload and root-only executor gate the only connect syscall and
cover eight deterministic profiles: IPv4/IPv6 TCP success and refusal, IPv4 TCP
unreachable, pathname and abstract Unix-stream success, and controlled permission
denial. The strict Linux build and one-node Ansible campaign verify input digests and
atomically seal all eight cell directories. Portable
tests cover the ABI, finalization, source/build boundary, command construction, and
playbook. White Lion run `network-connect-qualification-v02-20261012-003` then
passed all six cells on `white-lion-node3`: each emitted one event, ended cleanly,
and matched independent workload truth with no failures. Its recursive manifest and
locally transferred preservation archive verified; preservation-manifest digest
`af888bd8a0239af93b16cd23c6e2e03c90449ef0b196b6db7269d3d65e3cbfda`.
That run established the initial six-cell subset. The seventh unreachable cell was
then implemented without modifying host routes: it binds
the socket to loopback and enables `SO_DONTROUTE`, so the kernel cannot wait on a
gateway route. A bounded White Lion candidate probe showed that TCP connect to
`224.0.0.1` returns `ENETUNREACH` immediately, while the earlier TEST-NET target
timed out. The workload therefore freezes `224.0.0.1` and accepts only
`ENETUNREACH` or `EHOSTUNREACH` before exact truth validation. White Lion run
`network-connect-qualification-v02-20261012-004` passed all seven cells with exactly
one event, clean stopped health, and no failures per cell. Its preservation archive
verified remotely and after local transfer under `SHA256SUMS` digest
`4ba0439a630257d06623923f1228731c845833996ecbbcfefea5564eab7bf82c`.
This remains subset rather than channel qualification. Substituting refusal for
permission denial would be a false pass. A separate qualification-only
`cgroup/connect4` policy and loader attach only to the transient denial-cell cgroup,
gate the workload until observer and policy are ready, require the single loopback
TCP connect to return `EPERM` or `EACCES`, remove the policy before finalization, and
seal the policy artifact digests and attachment topology. The production observer
contains no enforcement program. Independent builds `008` and `009` reproduced all
six executable and eBPF artifacts byte-for-byte. The bounded denial-only run then
passed, followed by the complete eight-cell White Lion run
`network-connect-qualification-v02-20261012-005` on `white-lion-node3`. Every cell
produced one event, stopped cleanly, matched workload truth, and had no validation
failures; the denial evidence recorded outcome `denied`, errno `EPERM` or `EACCES`,
and policy disposition `attached-and-removed`. The recursive evidence manifest and
preservation archive verified remotely and after local transfer. The preservation
`SHA256SUMS` digest is
`2a24bc80b2a42c8a7bd782b19aadb362355a5082161472585338bca6ec4f0669`.

The next production increment is locally complete, tests first. A fixed 352-byte
generic v0.3 raw ABI represents bind, listen, connect, accept, send, receive, and
shutdown without collapsing local and remote endpoints, byte counts, errno, Unix
address form/truncation, socket cookie, namespace, or process identity. Its first
producer implements exact-cgroup `bind` entry/exit joining with
`security_socket_bind` enrichment. A strict collector, three-profile static workload,
root-only executor, canonical finalizer, exact truth validator, reproducible Linux
build, and one-node atomic Ansible campaign cover IPv4/TCP, IPv6/TCP, and pathname
Unix-stream bind. Twenty-seven focused tests pass locally. This is represented
behavior only until the build and campaign pass on White Lion; it does not extend
the eight-cell qualified set yet.

## Latest identity-pilot checkpoint

Corrected White Lion run `008`, Slurm job `14135`, produced one clean job-wide
process trace. The test-driven process-scope normalizer accounts for all 126 events:
14 verified-batch, 91 verified-workload-step, 21 unresolved-descendant, and zero
job-root events. Canonical write-once JSON persistence is implemented. No event is
attributed to an agent, platform component, or container from its name alone.

A strict loader for the sealed pilot evidence directory is now implemented and has
reproduced the run-008 counts from the preserved evidence. It verifies the final
outcome, three bound manifests, every listed member digest and size, canonical job
and step identities, terminal seal, and clean process stream before publishing.
Pure task ancestry and executable normalization is now implemented and canonical
write-once JSON is available. Applied to run `008`, it retains 64 Linux tasks as 17
process leaders and 47 threads, with two independently verified anchors, 13 fork-born
process identities, two unresolved roots, and nine exec observations. The non-leader
exec transition from old PID `53988` to leader PID `53981` is preserved. Fifteen
process identities are eligible for later graph consideration; unresolved roots are
not. A composed derivation command now verifies the sealed evidence once, derives
both artifacts from the same in-memory stream, derives its two anchors only from the
verified batch and step records, and atomically publishes a final digest-binding
manifest.

The first projection report is now implemented and replayed on run `008`. It retains
all 64 tasks and all 17 processes. Projection v0.2 separates entity birth status,
direct versus derived observation, endpoint-binding strength, and scope
classification. Thus all 64 memberships and all 55 task forks remain directly
observed even though 15 memberships and eight forks touch an endpoint whose birth
was not observed. The 14 process spawns remain derived, and the nine execs remain
direct observations. No executable, container, or Slurm-owned actor vertex is
inferred. This report remains a versioned inspection point before general job-graph
integration.

The bounded pre-existing-process evidence increment is now implemented and verified
on White Lion run `009`, Slurm job `14136`. For each successfully verified gate, the Linux observer captures exactly
one stable immediate parent within the same verified Slurm job root. New v0.2 job
and step verification packages bind the parent's raw status, stat-before, cgroup,
executable-link target, and stat-after evidence and independently rebuild the typed
identity during reload. The observer neither walks into host ancestry nor classifies
the parent from its name, UID, or executable path. Run `008` remains v0.1 evidence;
therefore its projection is unchanged. Run `009` produced 130 clean lifecycle
events, 66 task vertices, and 17 process vertices. Parent-aware normalization binds
four verified-start identities—the two gates and their two immediate parents—while
leaving the process count unchanged. Projection v0.3 contains 13 observed-birth and
four verified-start processes, all 17 as graph candidates, 14 eBPF-derived process
spawns, and two separately recorded confirmed parent links. Matching fork and
snapshot evidence corroborates one relationship; disagreement fails closed.
The local derived-artifact checksum file is itself SHA-256
`3c70217390695f590b4b522967ef1da5f0a14fcd6b7440cc6e4ab2fc722ad941`.
The next reconciliation stage is now implemented and replayed on the same evidence.
It accounts for all 14 process-spawn records and both verified-parent records as 15
unique logical relationships: 13 eBPF-only, one snapshot-only, and one corroborated.
The final reconciled derivation's `DERIVED_SHA256SUMS` digest is
`12310153a990085c2f793ae9755efbf0bf221aef65eaba02ace2d16b112da0f6`.
The structural graph still defers a runtime container identity. The first narrow
qualification increment is now implemented locally: stable root-side Linux process
capture, exact Slurm-step cgroup membership discovery, a typed Apptainer-invocation
qualification model, canonical worker-argument hashing, a static in-SIF witness, a
strict reproducible witness build, and a new v0.2 SIF definition. The witness marker
is rendezvous only; root-observed process, namespace, mount, cgroup, SIF, and command
evidence establish the candidate identity. Its ready/release barrier also has a
strict shared Python codec and atomic write-once store. White Lion has built and
tested the witness-bearing SIF and completed its contained handshake. The root
harness now captures the verified gate while it is still paused, before workload
release. A separate invocation coordinator freezes the exact SIF, witness, ordinal,
and worker argument vector; verifies the ready record; scans the exact step cgroup;
seals gate, witness, all peer processes, candidate, and qualification evidence; and
publishes release only after a qualified package is durable. It deliberately does
not alter the v0.1 lifecycle journal. A separate v0.2 batch artifact and strict
loader launch the witness-bearing SIF and recover the same immutable invocation
contract while regression-testing unchanged v0.1 bytes. A separate v0.2 lifecycle
is now composed: `invocation-qualified` must follow `workload-released`, its sealed
invocation-evidence digest is immutable through completion, and the v0.2 final
outcome repeats that digest. Failure paths do not release the worker and cannot
reach `completed`. The v0.2 ordinary-user preparation/CLI path is now implemented:
it freezes the witness SIF and invocation-aware batch plan without changing v0.1.
The administrator CLI and activation, wait, and harvest playbooks select the matching
v0.2 schemas explicitly, expect ten successful transitions, and verify the sealed
invocation-manifest digest during harvest. White Lion run `010`, Slurm job `14139`,
then completed the full v0.2 lifecycle on `white-lion-node1`. Exactly one node reached
sequence-10 `completed`; the other 15 eligible nodes were `not-allocated`. The
invocation qualified with no failures, an immutable identity
`apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`,
and 89 sealed evidence files. The collector sealed 135 events with return code zero.
The invocation manifest, journal, and final outcome agree on SHA-256
`29660f87eed3796b97bd3679800f8beb58e3f93001715ff6601195eaa4c7f3a7`.
All 16 node archives were readable, and the preserved shared-run bundle has
`SHA256SUMS` digest
`9e16ab2032dc4b97276dce0699bbc599da8818de5970bd2e6221480944e5981e`.
The test-first, source-bound invocation normalizer is now implemented locally. It
requires digest-bound invocation sources, one strong witness process, and exactly one
confirmed, untruncated eBPF exec of the predeclared worker path. Exact start-time
identity is distinguished from a corroborated bridge between the root snapshot's
start-time identity and eBPF's observed-fork identity. Its canonical output is
write-once and private. Replay on run `010` succeeded and bound invocation
`apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`
to observed-birth process `76752` at fork sequence `81` and worker exec sequence
`83`, with disposition `snapshot-to-fork-worker-exec-corroborated`. Reproduction
under committed code was byte-identical: both projection files have SHA-256
`94b3e54a4b750a606f9632b57f96f82703950229026ac7c88fa6a0f823f2a704`.
The resulting `DERIVED_SHA256SUMS` file has SHA-256
`87be5ee643d79b0855011ff52a309d171cdb6586e4383191a4eb28a423c95953`.

The common sensor-bundle v0.1 contract is now implemented locally. It freezes seven
channels for every agent, deterministic, and baseline run; binds each producer,
configuration, scope, and expected evidence before execution; requires one
explicit terminal outcome per channel; and binds qualification to the exact run,
plan digest, and outcome digest. It distinguishes healthy empty evidence from
not-applicable, unavailable, and failed collection. Only the accelerator channel may
be evidence-backed not-applicable. The schema, pure qualification, strict canonical
JSON, and private write-once storage pass the complete local suite. The filesystem
channel now has a production-candidate `openat` collector; network-service,
credential-context, and device-accelerator collectors are not implemented.

The filesystem channel's raw semantic boundary is also implemented locally. It
separates byte-safe path observations from namespace-scoped kernel object identity,
defines 14 operation kinds and exact reference roles, preserves succeeded, denied,
and failed attempts, and exposes complete transport-loss accounting. Strict
canonical JSONL and private write-once stream storage are tested, including healthy
zero-event streams, explicit failed-loss streams, cross-CPU timestamp reordering,
and exact cgroup scope. A later production-candidate increment adds the continuous
Linux/eBPF `openat` producer, ABI, libbpf loader/runtime, signal-driven collector,
strict raw decoder, and Python finalizer. It remains unqualified until it compiles
and passes the frozen negative, concurrent, scope, loss, and lifecycle matrix on
White Lion. A separate read-only capability probe covers seven exact syscall,
fentry, kprobe, LSM, and `bpf_d_path` combinations. Its strict result contract rejects missing,
reordered, noncanonical, or contradictory candidate results. Its one-node execution
playbook freezes source digests, preserves raw output and verifier stderr, validates
independently, checks a manifest, and publishes without replacement. Diagnostic run
`001` passed evidence validation: both syscall tracepoints attached; kprobe reported
`bpf_d_path` unknown; and both VFS hooks rejected that helper. The fentry
`security_file_open` and LSM results exposed an uninitialized probe buffer rather
than a sound platform verdict. That defect is fixed, run `001` remains immutable,
and corrected run `002` validates four exact capabilities: syscall entry/exit,
`security_file_open` fentry path resolution, and BPF LSM path resolution. The first
passive-fentry real-event calibration now passes on White Lion with a 656-byte ABI,
TID-scoped entry/object maps, deterministic one-open workload, exact cgroup-plus-TGID
start barrier, strict event formula, independent object/path validation, canonical
`bpf_d_path()` tail handling, and immutable evidence. Run
`filesystem-open-calibration-20261009-007` produced one validated record with zero
reported loss. Failed-open, denied-open, truncation, concurrency, scope, loss, and
lifecycle cells remain before the production candidate can be platform-qualified.

## Foundational sensor checkpoint

The current checkpoint begins at commit `2a4a9b3`, the first passing real-kernel
process-sensor behavioral calibration.

White Lion has verified that:

1. a cgroup-v2 target can be opened and matched to its trusted numeric identity;
2. the BPF object loads under the Linux 5.15.0-194 verifier;
3. fork, exec, and exit programs attach;
4. exact mode includes the target and excludes its child cgroup;
5. descendant mode includes target and child cgroups;
6. an outside-cgroup workload is excluded;
7. real records pass the strict ABI decoder after producer canonicalization;
8. expected PIDs and cgroup IDs are retained;
9. observed, submitted, and received counts agree with zero ring loss;
10. stop detaches and unloads maps and programs; and
11. the post-run audit finds no calibration cgroup, AMBIT program, or AMBIT map.

At that historical checkpoint, this proved one narrow vertical slice:

```text
kernel tracepoint
    -> cgroup filter
    -> ring buffer
    -> privileged runtime
    -> strict decoder
```

It did not by itself prove durable stream composition, Slurm job targeting,
Apptainer ancestry, other resource dimensions, or agent behavior. Later White Lion
checkpoints have since verified durable composition, the selected transport setting,
job-root targeting, explicit-step identity, and the v0.1 deterministic lifecycle.
That historical boundary has since been crossed by run `010`. The current boundary
is integration of the qualified invocation projection with the common bundle and
the versioned resource/operation graph described by the Phase 0 compatibility plan.

## Pilot-spine RC1 checkpoint

The deterministic process/filesystem/Slurm/Apptainer spine passed its three-repeat
RC1 gate on 2026-10-12. Runs `ambit-identity-pilot-20261012-rc1-001`, `-002`, and
`-003` completed as jobs `14146`, `14147`, and `14148`. Every run produced exactly
one completed node, 15 not-allocated nodes, 16 readable node archives, successful
Slurm accounting, a qualified invocation, and sealed loss-free process and
filesystem evidence.

An independent local verifier checked exact preservation coverage, archive safety,
journal and outcome digest chains, frozen artifact bindings, task input/output,
channel terminal results, and accounting. It replayed identity and graph-input
derivation twice for each completed-node archive and required byte-identical
within-run results. Cross-run structural classification was identical: 133 process
events, 67 tasks, 17 processes, four verified anchors, 58 task forks, 14 process
spawns, two verified parent links, 15 logical parents, ten exec observations, 20
graph vertices, 34 relationships, and three deferred identities.

Filesystem observations remained honest rather than artificially equal: the repeats
recorded 1,315/1,328/1,321 events and 848/861/854 enriched objects. All three were
loss-free and produced the same accepted structure. The canonical qualified report
has SHA-256
`a4dfe29c2d752727a8ce5afc613d1bbb369da2a71ce4e7abca392284d782e827`.
It explicitly records `compatibility_scope=pilot-spine` and
`experiment_epoch_eligible=false`.

This closes the gate that blocked new sensor-family implementation. It does not
authorize agent experiments. Network-service, credential-context, and accelerator
channels, the full compatibility manifest, scientific task, state model, contract,
and remaining recovery cells still precede `ExperimentEpoch`. See
[pilot RC1 repeat acceptance](23_pilot_rc1_repeat_acceptance.md).

## Implementation status by subsystem

| Subsystem | Represented | Implemented | White Lion verified | Notes |
|---|---:|---:|---:|---|
| Run plan, manifest, outcome | Yes | Yes | Core models platform-independent | Immutable run artifacts |
| Canonical record envelope | Yes | Yes | Not platform-dependent | Five record families |
| Runtime job graph | Yes | Yes | Synthetic golden inputs plus run-009 structural graph | Authority and qualified invocation vertices remain downstream |
| Process raw semantic schema | Yes | Yes | Cross-language pieces exercised | Portable JSONL model |
| Process eBPF producer | Yes | Yes | Yes | Fork, exec, exit only |
| BPF load/runtime boundary | Yes | Yes | Yes | Root, cgroup scoped, unpinned |
| Strict process decoder | Yes | Yes | Yes | Caught real stale-tail defect |
| Metadata provider | Yes | Yes | Composed on White Lion | Real Linux path verified |
| Health builder | Yes | Yes | Composed on White Lion | Loss-free real run |
| Durable stream writer | Yes | Yes | Composed on White Lion | Final artifacts verified |
| Process collector core | Yes | Yes | Fake and real runtime | Exact and descendants verified |
| Collector executable | Yes | Yes | Functional, loss, Phase A, and Phase B campaigns | Pilot profile is 256 KiB/100 ms; terminal health remains mandatory |
| Calibration workload generator | Yes | Yes | Formula, Phase A, and Phase B campaigns verified on White Lion | Bounded pilot envelope selected; not a general performance claim |
| Calibration records and JSON storage | Yes | Local contract tests | Used by sealed White Lion runs | Distinct target/workload cgroup provenance frozen |
| Portable calibration run assembler | Yes | Fake executor and real Linux executor | Yes | Seals clean and detected-incomplete evidence plus diagnostics |
| Calibration semantic validator | Yes | Synthetic and real immutable evidence | Yes | Strict decoding, completeness checks, and metrics |
| Linux calibration coordinator | Yes | Fake backend, portable subprocesses, and privileged execution | Yes | Owns subprocesses, descriptors, private files, cgroups, host facts, and BPF inventory |
| Affinity and cgroup-ID helpers | Yes | Yes | White Lion node 3 | Strict build plus affinity-before-exec and cgroup-v2 identity runtime checks passed |
| Dedicated collector readiness channel | Yes | Local C contract | Yes | Replaces stdout control message |
| Calibration campaign plan and outcome | Yes | Yes | Not platform-dependent | Fixed 36-cell functional matrix and digest-bound result index |
| Calibration campaign coordinator | Yes | Yes | Portable fake-executor composition | Fail-fast immutable lifecycle |
| Calibration campaign production run-plan boundary | Yes | Yes | Yes | Typed shared metadata; entry fixes identity, repeat, controller, and cell digest |
| Complete functional calibration campaign | Yes | Yes | White Lion node 3 | All 36 cells clean; functional validation only |
| Phase A screening plan, execution, and analysis | Yes | Yes | Yes | 54 sealed runs; source-bound transition selection |
| Phase B boundary plan, execution, and analysis | Yes | Yes | Yes | 180 sealed runs; 11/12 settings qualified; 256 KiB/100 ms selected |
| Slurm integration | Pilot boundary | Full uninterrupted lifecycle through durable outcome and `completed` | Run 007 passed with one completed and 15 not-allocated nodes | Deterministic distributed lifecycle milestone complete |
| Pilot collector activation | Yes | Pure coordinator, Linux backend, durable active evidence, UID-scoped release, and strict `/proc`-name to cgroup2-filesystem translation | Run 005 passed activation and job release | Corrected cgroup target verified on White Lion |
| Pilot explicit-step verification | Yes | Pure evaluator, read-only Linux capture, separate outcome evidence, and continuous release coordinator | Run 005 verified step 14132.0 and released the workload | Release derives from the digest-bound batch plan |
| Pilot workload completion | Yes | Pure evaluator, bounded immutable `sacct` attempts, native normalization, task validation, manifest-last evidence, and `workload-finished` append | Run 005 completed and validated the deterministic task | Collector remained owned through completion |
| Pilot collector terminal qualification | Yes | Stable final-stream capture, clean/loss decision, manifest-last success or rejection evidence, and `collector-sealed` append | Run 006 sealed clean terminal evidence | Active-record digest binding verified on White Lion |
| Pilot lifecycle and final outcome | RC1-qualified for the pilot spine | One continuous command, exact stage ordering, write-once evidence index, recoverable final append, and three independently replayed repeats | Jobs 14146–14148 each completed with one allocated and 15 not-allocated nodes | `completed` followed durable outcome in every accepted repeat |
| Pilot completion barrier | Yes | Read-only all-node Ansible wait and terminal-binding verification | Run 007 passed exactly one completed plus 15 not-allocated nodes | Short-job remote-observer race verified corrected |
| Pilot dual-sensor recovery acceptance | White Lion qualified for the wrong-witness-digest cell | Separate read-only witness-rejection wait; exact v0.2 sequence/failure binding; one failed allocation plus all other nodes not allocated; exact harness and collector PID disappearance; retained private failure-path evidence; forbidden success-artifact checks | Run 002/job 14145: one sequence-7 `invocation-rejected`, 15 sequence-2 `not-allocated`, sealed mismatch evidence, 16 readable archives, preserved accounting | Add cancellation, timeout, restart, and generic-package recovery cells |
| Pilot evidence harvest | Yes | Full-state-machine Ansible boundary with outcome and evidence-digest checks | Run 007 produced 16 verified local node archives | Shared run and final accounting separately preserved and verified |
| Pilot process identity derivation | Yes | One-time sealed loader, scope attribution, task-first ancestry, automatic gate and bounded parent anchors, atomic manifest-last publication | Run 009: 130 events, 66 tasks, 17 processes, four verified anchors, all 17 graph candidates | Names, paths, and UIDs still make no actor or authority claim |
| Pilot task/process projection | Yes | Separate task and thread-group vertices; separate eBPF spawn and verified snapshot-parent evidence; independent identity, observation, endpoint-binding, and scope-classification status; canonical JSON v0.3 | Run 009: 17 processes, 14 derived process spawns, two confirmed parent links, nine directly observed execs | Inspection artifact; not yet the final job graph |
| Pilot process-parent reconciliation | Yes | Stable endpoint identity, complete source accounting, explicit eBPF-only/snapshot-only/corroborated support, canonical write-once JSON | Run 009: 16 source records become 15 logical relationships (13/1/1) | Ready as process-edge input to job-graph construction |
| Pilot graph-input contract | Yes | Slurm job/step/node plus strong process vertices; exact artifact-digest and JSON-pointer support; complete scope and parent accounting; explicit deferred identities | Run 009: 20 vertices and 34 relationships | Verified structural input; authority graph and container identity remain downstream |
| Pilot structural graph and build report | Yes | Identity-preserving build, complete included/deferred accounting, graph/report digest binding, atomic manifest-last publication | Run 009: 54 included assertions and three deferred identities | Structural graph only; no authority or container-instance claim |
| Apptainer invocation qualification | Yes | Stable process/cgroup discovery, pre-release gate capture, immutable invocation plan, v0.2 batch artifact/loader, pure qualification, strict barrier/store, manifest-last complete evidence, v0.2 journal/outcome binding, static witness, v0.2 SIF, v0.2 preparation and version-aware playbooks | Run 010/job 14139 completed; one qualified invocation, 89 evidence files, 135 clean process events | Ready marker is not proof; source-bound graph derivation is next |
| Apptainer invocation projection | Yes | Digest-bound join of invocation manifest/plan/candidate/qualification with the task/process projection; explicit exact or snapshot-to-fork-corroborated witness binding; same-process worker exec; canonical private write-once JSON | Run 010 replay: fork 81, worker exec 83, corroborated binding; 14 focused tests; full AMBIT suite 1,486 passed with 34 expected skips | Preserve committed-code reproduction before graph-input v0.2 |
| Slurm normalizer and reconciliation | Yes for pilot sources | Yes | Jobs 14122 and later pilot evidence | Slurm 25.05.3 source-specific; arrays, heterogeneous jobs, and generalization remain |
| Common sensor bundle v0.1 | Yes | Exact seven-channel plan/outcome/qualification, canonical JSON, private write-once storage | Platform-independent contract only | Runtime channel adapters and complete lifecycle remain |
| Filesystem sensor and graph-v0.2 chain | RC1-integrated for the pilot spine | Collector/lifecycle, deterministic normalizer, conservative task/process binding, source-bound resource/assertion projection, structural composition, and repeat replay | Three RC1 runs: 1,315/1,328/1,321 loss-free events; identical structural classification | Complete remaining recovery and generic-package gates before experiments |
| Pilot-spine RC1 repeat acceptance | Qualified | Exact preservation coverage, safe archive verification, digest-chain checks, frozen bindings, two replays per run, and invariant structural signature | Runs `rc1-001`–`003`, jobs 14146–14148; report SHA-256 `a4dfe29c…` | Scope is explicitly not experiment-eligible; build missing channels next |
| Network/service sensor | Connect, bind, listen/accept, datagram-transfer, narrow IPv4/TCP shutdown, connect-stress, frozen cgroup-scope, Apptainer-namespace, fault-sentinel, and controlled DNS subsets platform-qualified; channel incomplete | Raw v0.2 semantics/JSONL; local canonical operation v0.2 normalization, conservative process binding, lossless graph projection, and structural/filesystem/network pilot graph v0.3 composition; 28/28 White Lion capability candidates; canonical 92-cell minimum plan; fail-closed truth/result/topology validation; generic v0.3 socket-operation ABI; fixed DNS query/response ABI and raw-to-result verifier | Existing socket campaigns passed; DNS run `network-dns-calibration-20261013-004` passed success, no-answer, and NXDOMAIN with one event each, evidence digest `2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`, and preservation digest `e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`; derived chain and v0.3 composition have portable tests only | Qualify the derived chain and v0.3 composition; add bundle integration and remaining DNS/namespace coverage |
| Credential sensor | Conceptual only | No | No | Must avoid overlap inflation |
| Device/GPU sensor | Conceptual only | No | No | GPU deployment later |
| Workflow-state reconstruction | Portable schema, reconstructor, resolver, and atomic replay package implemented | Canonical v0.2 transitions, complete source accounting, independent cause support, legal lifecycle, exact host/clock-domain joins, write-once packaging, semantic replay | Portable tests only; no White Lion production transition stream yet | Emit and replay the joint production v0.2 stream, then compatibility-bind the implementation |
| Task-authority contract | Portable v0.1 schema, canonical contract/binding/report codecs, exact dynamic-binding evaluator, source-bound channel projection, and three-source observation assembly implemented | Required/conditional rules, state restrictions, exact initiator/resource selectors, required attributes, occurrence limits, missing-required accounting, nested projection replay, cross-channel identity agreement, and duplicate-source rejection | Portable tests only | Platform-qualify assembly and evaluation, then run the production contract-validation campaign |
| Contract classification | Portable fail-closed classification foundation implemented | Required, conditionally allowed, outside-contract, and unresolved; attempted/exercised separated | Portable tests only | Adapt all production channel operations and qualify inclusion, denial, perturbation, dynamic binding, and recovery |
| Authority measurements | Research design only | No | No | Preserve dimensions |
| Redesigned task suite | Candidate design | No | No | Pilot before expansion |
| Agent experiment harness | Legacy code exists | Not in new architecture | No | Rebuild after deterministic pilot |

## Implementation traceability

| Design element | Main source | Main tests |
|---|---|---|
| Run plan, manifest, outcome | [`run_artifacts.py`](../../src/ambit/schemas/run_artifacts.py) | `test_run_artifacts.py`, `test_json_run_artifact_store.py` |
| Canonical envelope | [`canonical_records.py`](../../src/ambit/schemas/canonical_records.py) | `test_canonical_record_envelope.py`, `test_jsonl_canonical_records.py` |
| Operations | [`operation_records.py`](../../src/ambit/schemas/operation_records.py) | `test_operation_records.py` |
| State changes | [`state_change_records.py`](../../src/ambit/schemas/state_change_records.py) | `test_state_change_records.py` |
| Bindings | [`binding_records.py`](../../src/ambit/schemas/binding_records.py) | `test_binding_records.py` |
| Runtime relationships | [`runtime_relationship_records.py`](../../src/ambit/schemas/runtime_relationship_records.py) | `test_runtime_relationship_records.py` |
| Canonical sensor health | [`sensor_health_records.py`](../../src/ambit/schemas/sensor_health_records.py) | `test_sensor_health_records.py` |
| Common sensor bundle | [`sensor_bundle.py`](../../src/ambit/schemas/sensor_bundle.py), [`json_sensor_bundle.py`](../../src/ambit/storage/json_sensor_bundle.py) | `test_sensor_bundle.py`, `test_json_sensor_bundle.py` |
| Network-service raw semantics, storage, and capability probe | [`network_sensor_records.py`](../../src/ambit/schemas/network_sensor_records.py), [`jsonl_network_sensor_records.py`](../../src/ambit/storage/jsonl_network_sensor_records.py), [`network_capability_probe.py`](../../src/ambit/network_capability_probe.py), [`network_capability_probe_v01.bpf.c`](../../src/ambit/sensors/network/network_capability_probe_v01.bpf.c), [`network_capability_probe_v01.c`](../../src/ambit/sensors/network/network_capability_probe_v01.c) | `test_network_sensor_records.py`, `test_jsonl_network_sensor_records.py`, `test_network_capability_probe_records.py`, `test_network_capability_probe_cli.py`, `test_network_sensor_capability_probe.py`, `test_network_capability_probe_ansible.py` |
| Network successful IPv4/TCP connect calibration | [`network_connect_calibration.py`](../../src/ambit/network_connect_calibration.py), [`network_connect_calibration_v01.bpf.c`](../../src/ambit/sensors/network/network_connect_calibration_v01.bpf.c), [`network_connect_calibration_v01.c`](../../src/ambit/sensors/network/network_connect_calibration_v01.c), [`network_connect_workload_v01.c`](../../src/ambit/sensors/network/network_connect_workload_v01.c) | `test_network_connect_calibration_records.py`, `test_network_connect_calibration_cli.py`, `test_network_connect_calibration_sources.py`, `test_network_connect_calibration_ansible.py` |
| Network qualification matrix, truth contract, and versioned connect collectors | [`network_sensor_qualification.py`](../../src/ambit/schemas/network_sensor_qualification.py), [`json_network_sensor_qualification.py`](../../src/ambit/storage/json_network_sensor_qualification.py), [`network_sensor_qualification_validator.py`](../../src/ambit/network_sensor_qualification_validator.py), [`connect_qualification_abi_v01.h`](../../src/ambit/sensors/network/connect_qualification_abi_v01.h), [`connect_qualification_abi_v02.h`](../../src/ambit/sensors/network/connect_qualification_abi_v02.h), [`network_connect_qualification_v01.bpf.c`](../../src/ambit/sensors/network/network_connect_qualification_v01.bpf.c), [`network_connect_qualification_v02.bpf.c`](../../src/ambit/sensors/network/network_connect_qualification_v02.bpf.c), [`network_connect_qualification_collector_v01.c`](../../src/ambit/sensors/network/network_connect_qualification_collector_v01.c), [`network_connect_qualification_capture.py`](../../src/ambit/network_connect_qualification_capture.py), [`network_connect_qualification_linux_v02.py`](../../src/ambit/network_connect_qualification_linux_v02.py) | `test_network_sensor_qualification.py`, `test_json_network_sensor_qualification.py`, `test_network_sensor_qualification_validator.py`, `test_network_connect_qualification_records.py`, `test_network_connect_qualification_v02_records.py`, `test_network_connect_qualification_sources.py`, `test_network_connect_qualification_v02_sources.py`, `test_network_connect_qualification_capture.py`, `test_network_connect_qualification_linux_v02.py`, `test_network_connect_qualification_v02_ansible.py` |
| Network canonical operation normalization | [`network_operation_records.py`](../../src/ambit/schemas/network_operation_records.py), [`network_operation_normalizer.py`](../../src/ambit/network_operation_normalizer.py), [`jsonl_network_operations.py`](../../src/ambit/storage/jsonl_network_operations.py), [`network_operation_normalization_run.py`](../../src/ambit/network_operation_normalization_run.py) | `test_network_operation_normalizer.py`, `test_jsonl_network_operations.py`, `test_network_operation_normalization_run.py` |
| Network/process binding | [`network_process_bindings.py`](../../src/ambit/schemas/network_process_bindings.py), [`network_process_binding.py`](../../src/ambit/network_process_binding.py), [`json_network_process_bindings.py`](../../src/ambit/storage/json_network_process_bindings.py), [`network_process_binding_run.py`](../../src/ambit/network_process_binding_run.py) | `test_network_process_binding.py`, `test_network_process_binding_run.py` |
| Network operation graph projection | [`network_operation_graph.py`](../../src/ambit/schemas/network_operation_graph.py), [`network_operation_graph.py`](../../src/ambit/network_operation_graph.py), [`json_network_operation_graph.py`](../../src/ambit/storage/json_network_operation_graph.py), [`network_operation_graph_run.py`](../../src/ambit/network_operation_graph_run.py) | `test_network_operation_graph.py`, `test_network_operation_graph_run.py` |
| Pilot job graph v0.3 composition | [`pilot_job_graph_v03.py`](../../src/ambit/pilot_job_graph_v03.py), [`json_pilot_job_graph_v03.py`](../../src/ambit/storage/json_pilot_job_graph_v03.py), [`pilot_job_graph_v03_run.py`](../../src/ambit/pilot_job_graph_v03_run.py) | `test_pilot_job_graph_v03.py`, `test_pilot_job_graph_v03_run.py` |
| Network shutdown v0.3 qualification candidate | [`network_socket_shutdown_v03.bpf.c`](../../src/ambit/sensors/network/network_socket_shutdown_v03.bpf.c), [`network_socket_shutdown_collector_v03.c`](../../src/ambit/sensors/network/network_socket_shutdown_collector_v03.c), [`network_qualification_shutdown_workload_v03.c`](../../src/ambit/sensors/network/network_qualification_shutdown_workload_v03.c), [`network_shutdown_qualification_linux_v03_cli.py`](../../src/ambit/network_shutdown_qualification_linux_v03_cli.py), [`network_shutdown_qualification_v03.yml`](../../deploy/ansible/network_shutdown_qualification_v03.yml) | `test_network_shutdown_v03_sources.py`, shared v0.3 decoder/capture/validator tests |
| Network connect stress v0.3 qualification candidate | [`network_socket_connect_stress_v03.bpf.c`](../../src/ambit/sensors/network/network_socket_connect_stress_v03.bpf.c), [`network_socket_connect_stress_collector_v03.c`](../../src/ambit/sensors/network/network_socket_connect_stress_collector_v03.c), [`network_qualification_connect_stress_workload_v03.c`](../../src/ambit/sensors/network/network_qualification_connect_stress_workload_v03.c), [`network_connect_stress_qualification_linux_v03_cli.py`](../../src/ambit/network_connect_stress_qualification_linux_v03_cli.py), [`network_connect_stress_qualification_v03.yml`](../../deploy/ansible/network_connect_stress_qualification_v03.yml) | `test_network_connect_stress_v03_sources.py`, shared v0.3 decoder/capture/validator tests |
| Filesystem sensor semantics, capability probe, and production candidate | [`filesystem_sensor_records.py`](../../src/ambit/schemas/filesystem_sensor_records.py), [`jsonl_filesystem_sensor_records.py`](../../src/ambit/storage/jsonl_filesystem_sensor_records.py), [`filesystem_sensor_abi.py`](../../src/ambit/filesystem_sensor_abi.py), [`filesystem_sensor_capture.py`](../../src/ambit/filesystem_sensor_capture.py), [`filesystem_open_v01.bpf.c`](../../src/ambit/sensors/filesystem/filesystem_open_v01.bpf.c), [`filesystem_runtime_v01.c`](../../src/ambit/sensors/filesystem/filesystem_runtime_v01.c), [`filesystem_collector_v01.c`](../../src/ambit/sensors/filesystem/filesystem_collector_v01.c) | `test_filesystem_sensor_records.py`, `test_jsonl_filesystem_sensor_records.py`, `test_filesystem_sensor_abi.py`, `test_filesystem_sensor_capture.py`, `test_filesystem_sensor_bpf_source.py`, `test_filesystem_sensor_production_sources.py`, capability-probe tests |
| Filesystem canonical open normalization | [`filesystem_operation_records.py`](../../src/ambit/schemas/filesystem_operation_records.py), [`filesystem_operation_normalizer.py`](../../src/ambit/filesystem_operation_normalizer.py), [`jsonl_filesystem_operations.py`](../../src/ambit/storage/jsonl_filesystem_operations.py), [`filesystem_operation_normalization_run.py`](../../src/ambit/filesystem_operation_normalization_run.py) | `test_filesystem_operation_normalizer.py`, `test_filesystem_operation_normalization_run.py` |
| Filesystem/process binding | [`filesystem_process_bindings.py`](../../src/ambit/schemas/filesystem_process_bindings.py), [`filesystem_process_binding.py`](../../src/ambit/filesystem_process_binding.py), [`json_filesystem_process_bindings.py`](../../src/ambit/storage/json_filesystem_process_bindings.py), [`filesystem_process_binding_run.py`](../../src/ambit/filesystem_process_binding_run.py) | `test_filesystem_process_binding.py`, `test_filesystem_process_binding_run.py` |
| Filesystem graph-input projection | [`filesystem_operation_graph.py`](../../src/ambit/schemas/filesystem_operation_graph.py), [`filesystem_operation_graph.py`](../../src/ambit/filesystem_operation_graph.py), [`json_filesystem_operation_graph.py`](../../src/ambit/storage/json_filesystem_operation_graph.py), [`filesystem_operation_graph_run.py`](../../src/ambit/filesystem_operation_graph_run.py) | `test_filesystem_operation_graph.py`, `test_filesystem_operation_graph_run.py` |
| Pilot job graph v0.2 composition | [`pilot_job_graph_v02.py`](../../src/ambit/pilot_job_graph_v02.py), [`json_pilot_job_graph_v02.py`](../../src/ambit/storage/json_pilot_job_graph_v02.py), [`pilot_job_graph_v02_run.py`](../../src/ambit/pilot_job_graph_v02_run.py) | `test_pilot_job_graph_v02.py`, `test_pilot_job_graph_v02_run.py` |
| Job graph | [`job_graph.py`](../../src/ambit/schemas/job_graph.py) | `test_job_graph.py`, `test_json_job_graph.py` |
| Evidence resolution | [`evidence_resolution.py`](../../src/ambit/evidence_resolution.py) | `test_evidence_resolution.py` |
| Evidence policy | [`graph_evidence_policy.py`](../../src/ambit/graph_evidence_policy.py) | `test_graph_evidence_policy.py` |
| Runtime projection | [`runtime_relationship_projection.py`](../../src/ambit/runtime_relationship_projection.py) | `test_runtime_relationship_projection.py` |
| Pilot process-parent reconciliation | [`pilot_process_parent_reconciliation.py`](../../src/ambit/pilot_process_parent_reconciliation.py) | `test_pilot_process_parent_reconciliation.py`, `test_json_pilot_process_parent_reconciliation.py` |
| Pilot graph-input contract | [`pilot_job_graph_input.py`](../../src/ambit/pilot_job_graph_input.py), [`pilot_job_graph_input_run.py`](../../src/ambit/pilot_job_graph_input_run.py) | `test_pilot_job_graph_input.py`, `test_pilot_job_graph_input_run.py` |
| Pilot structural graph build | [`pilot_job_graph_build.py`](../../src/ambit/pilot_job_graph_build.py), [`pilot_job_graph_run.py`](../../src/ambit/pilot_job_graph_run.py) | `test_pilot_job_graph_build.py`, `test_pilot_job_graph_run.py` |
| Pilot-spine RC1 repeat acceptance | [`pilot_rc1_repeat_acceptance.py`](../../src/ambit/pilot_rc1_repeat_acceptance.py), [`pilot_rc1_repeat_acceptance_run.py`](../../src/ambit/pilot_rc1_repeat_acceptance_run.py), [`pilot_rc1_repeat_acceptance_cli.py`](../../src/ambit/pilot_rc1_repeat_acceptance_cli.py) | `test_pilot_rc1_repeat_acceptance.py`, `test_pilot_rc1_repeat_acceptance_run.py`, `test_pilot_rc1_repeat_acceptance_cli.py` |
| Apptainer invocation qualification | [`pilot_apptainer_invocation.py`](../../src/ambit/pilot_apptainer_invocation.py), [`pilot_apptainer_invocation_linux.py`](../../src/ambit/pilot_apptainer_invocation_linux.py), [`pilot_apptainer_invocation_plan.py`](../../src/ambit/pilot_apptainer_invocation_plan.py), [`pilot_batch_artifact_v02.py`](../../src/ambit/pilot_batch_artifact_v02.py), [`pilot_harness_invocation_coordinator.py`](../../src/ambit/pilot_harness_invocation_coordinator.py), [`pilot_harness_invocation_transition.py`](../../src/ambit/pilot_harness_invocation_transition.py), [`pilot_preparation_v02_cli.py`](../../src/ambit/pilot_preparation_v02_cli.py), `schemas/pilot_apptainer_invocation_barrier.py`, `storage/pilot_harness_invocation_evidence_store.py`, and `pilot_apptainer_witness/` | `test_pilot_apptainer_invocation.py`, `test_pilot_apptainer_invocation_linux.py`, `test_pilot_apptainer_invocation_plan.py`, `test_pilot_batch_artifact_v02.py`, `test_pilot_harness_invocation_coordinator.py`, `test_pilot_harness_invocation_coordinator_linux.py`, `test_pilot_harness_invocation_transition.py`, `test_pilot_harness_lifecycle_v02_contract.py`, `test_pilot_apptainer_invocation_barrier.py`, `test_pilot_apptainer_witness_executable.py`, `test_pilot_apptainer_witness_static_build.py`, `test_pilot_csv_summary_witness_sif.py` |
| Graph coordinator | [`runtime_graph_build.py`](../../src/ambit/runtime_graph_build.py) | `test_runtime_graph_build.py` |
| Process raw schema | [`process_sensor_records.py`](../../src/ambit/schemas/process_sensor_records.py) | `test_process_sensor_records.py`, `test_jsonl_process_sensor_records.py` |
| Process binary ABI | [`abi_v01.h`](../../src/ambit/sensors/process_lifecycle/abi_v01.h) | `test_process_sensor_abi_header.py`, `test_process_sensor_abi_decoder.py` |
| BPF producer | [`process_lifecycle_v01.bpf.c`](../../src/ambit/sensors/process_lifecycle/process_lifecycle_v01.bpf.c) | `test_process_sensor_bpf_object.py`, `test_process_sensor_bpf_behavior.py` |
| BPF loader | [`bpf_load_v01.c`](../../src/ambit/sensors/process_lifecycle/bpf_load_v01.c) | `test_process_sensor_bpf_load_probe.py` |
| Attached runtime | [`bpf_runtime_v01.c`](../../src/ambit/sensors/process_lifecycle/bpf_runtime_v01.c) | `test_process_sensor_bpf_runtime.py`, `test_process_sensor_bpf_behavior.py` |
| Decoder | [`decoder_v01.c`](../../src/ambit/sensors/process_lifecycle/decoder_v01.c) | `test_process_sensor_abi_decoder.py`, `test_process_sensor_bpf_behavior.py` |
| Metadata acquisition | [`metadata_v01.c`](../../src/ambit/sensors/process_lifecycle/metadata_v01.c) and Linux providers | `test_process_sensor_metadata_c.py`, Linux metadata tests |
| JSONL encoders | `control_jsonl_v01.c`, `event_jsonl_v01.c` | C/Python JSONL parity tests |
| Health assembly | [`health_builder_v01.c`](../../src/ambit/sensors/process_lifecycle/health_builder_v01.c) | `test_process_sensor_health_builder_c.py` |
| Durable writer | [`stream_writer_v01.c`](../../src/ambit/sensors/process_lifecycle/stream_writer_v01.c) | `test_process_sensor_stream_writer_c.py` |
| Calibration workload | [`process_stress_workload_v01.c`](../../src/ambit/sensors/process_lifecycle/process_stress_workload_v01.c) | `test_process_sensor_stress_workload.py` |
| Calibration records and storage | [`process_sensor_calibration.py`](../../src/ambit/schemas/process_sensor_calibration.py), [`json_process_sensor_calibration.py`](../../src/ambit/storage/json_process_sensor_calibration.py) | `test_process_sensor_calibration_records.py`, `test_json_process_sensor_calibration.py` |
| Portable calibration assembler | [`process_sensor_calibration_run.py`](../../src/ambit/process_sensor_calibration_run.py) | `test_process_sensor_calibration_run.py` |
| Calibration semantic validator | [`process_sensor_calibration_validator.py`](../../src/ambit/process_sensor_calibration_validator.py) | `test_process_sensor_calibration_validator.py` |
| Collector readiness channel | `readiness_v01.c`, `readiness_v01.h` | `test_process_sensor_readiness_c.py`, collector executable/behavior tests |
| Linux calibration coordinator | [`process_sensor_calibration_linux.py`](../../src/ambit/process_sensor_calibration_linux.py) | `test_process_sensor_calibration_linux_executor.py` |
| Linux calibration helpers | `calibration_launch_v01.c`, `calibration_cgroup_id_v01.c` | `test_process_sensor_calibration_linux_helpers.py` |
| Concrete Linux calibration backend | [`process_sensor_calibration_linux_system.py`](../../src/ambit/process_sensor_calibration_linux_system.py) | `test_process_sensor_calibration_linux_system.py`, `test_process_sensor_calibration_linux_behavior.py` |
| Calibration campaign plan | [campaign builder](../../src/ambit/process_sensor_calibration_campaign.py), [campaign schema](../../src/ambit/schemas/process_sensor_calibration_campaign.py) | `test_process_sensor_calibration_campaign.py` |
| Calibration campaign outcome and validation | [campaign schema](../../src/ambit/schemas/process_sensor_calibration_campaign.py), [campaign validation](../../src/ambit/process_sensor_calibration_campaign_validation.py) | `test_process_sensor_calibration_campaign_outcome.py` |
| Calibration campaign coordinator | [`process_sensor_calibration_campaign_run.py`](../../src/ambit/process_sensor_calibration_campaign_run.py) | `test_process_sensor_calibration_campaign_run.py` |
| Campaign production run-plan builder | [`process_sensor_calibration_campaign_run_plan.py`](../../src/ambit/process_sensor_calibration_campaign_run_plan.py) | `test_process_sensor_calibration_campaign_run_plan.py` |
| Complete privileged campaign composition | Existing production calibration components | `test_process_sensor_calibration_campaign_linux_behavior.py` |
| Screening plan, outcome, and coordinator | [screening design](12_screening_campaigns.md) and corresponding `process_sensor_calibration_*` modules | `test_process_sensor_calibration_screening_*.py` |
| Boundary design, execution, and qualification | [boundary design](13_boundary_campaigns.md) and corresponding `process_sensor_boundary_*` modules | `test_process_sensor_boundary_*.py` |
| Pilot preflight, activation, completion wait, and recovery wait | [`pilot_harness_preflight_v01.yml`](../../deploy/ansible/pilot_harness_preflight_v01.yml), [`pilot_harness_activate_v01.yml`](../../deploy/ansible/pilot_harness_activate_v01.yml), [`pilot_harness_wait_v01.yml`](../../deploy/ansible/pilot_harness_wait_v01.yml), [`pilot_harness_recovery_wait_v01.yml`](../../deploy/ansible/pilot_harness_recovery_wait_v01.yml) | `test_pilot_harness_preflight_playbook.py`, `test_pilot_harness_activation_playbook.py`, `test_pilot_harness_wait_playbook.py`, `test_pilot_harness_recovery_wait_playbook.py` |
| White Lion Ansible environment wrapper | [`run_white_lion_ansible.sh`](../../deploy/ansible/run_white_lion_ansible.sh) | `test_white_lion_ansible_wrapper.py` |
| Pilot job coordination and evidence | `pilot_harness_job_coordinator.py`, `pilot_harness_job_verification_linux.py`, and corresponding storage modules | `test_pilot_harness_job_coordinator.py`, `test_pilot_harness_job_*evidence_store.py`, `test_pilot_harness_cli.py` |
| Pilot node-evidence harvest | [`pilot_harness_harvest_v01.yml`](../../deploy/ansible/pilot_harness_harvest_v01.yml) | `test_pilot_harness_harvest_playbook.py` |
| Pilot collector activation and job release | `pilot_harness_collector_activation.py`, `pilot_harness_collector_linux.py`, `pilot_harness_job_release.py`, and `pilot_harness_collector_active_store.py` | `test_pilot_harness_collector_activation.py`, `test_pilot_harness_collector_linux.py`, `test_pilot_harness_zipapp.py` |
| Pilot explicit-step verification | `pilot_harness_step_verification.py`, `pilot_harness_step_verification_linux.py`, and the corresponding success/failure evidence stores | `test_pilot_harness_step_verification.py`, `test_pilot_harness_step_verification_linux.py`, `test_pilot_harness_step_*evidence_store.py` |
| Pilot step coordination and workload release | `pilot_harness_step_coordinator.py`, `pilot_harness_step_coordinator_linux.py`, `pilot_harness_workload_plan.py`, and `pilot_harness_workload_release.py` | `test_pilot_harness_step_coordinator.py`, `test_pilot_harness_step_coordinator_linux.py`, `test_pilot_harness_workload_plan.py`, `test_pilot_harness_workload_release.py` |
| Pilot workload completion | `pilot_harness_workload_completion.py`, `pilot_harness_workload_completion_linux.py`, `pilot_harness_workload_completion_coordinator.py`, and `pilot_harness_workload_completion_evidence_store.py` | `test_pilot_harness_workload_completion.py`, `test_pilot_harness_workload_completion_linux.py`, `test_pilot_harness_step_coordinator.py` |
| Pilot collector terminal qualification | `pilot_harness_collector_terminal.py`, `pilot_harness_collector_terminal_linux.py`, `pilot_harness_collector_terminal_coordinator.py`, and `pilot_harness_collector_terminal_evidence_store.py` | `test_pilot_harness_collector_terminal.py`, `test_pilot_harness_journal_records.py` |
| Pilot lifecycle and final outcome | `pilot_harness_lifecycle.py`, `pilot_harness_finalization.py`, `pilot_harness_outcome.py`, and `pilot_harness_outcome_store.py` | `test_pilot_harness_lifecycle.py`, `test_pilot_harness_finalization.py`, `test_pilot_harness_cli.py`, `test_pilot_harness_zipapp.py` |
| Reproducible pilot sensor build | [`prepare_pilot_process_sensor_v01.sh`](../../scripts/prepare_pilot_process_sensor_v01.sh) | `test_pilot_process_sensor_build.py` |

## What the White Lion calibration caught

The first privileged behavioral run did not pass immediately. It exposed a real
kernel-record issue:

```text
declared command: true
raw fixed-width exit field: true\0ehavior_ca\0
```

The tracepoint field retained bytes from the process's earlier command after its first
NUL. The decoder rejected the record as non-canonical. The fix was made in the
producer, which now zeros all bytes after the first NUL for every command field. The
decoder was not weakened.

This is the intended test-first process: a real calibration found a defect hidden by
synthetic unit records.

## Next implementation increments

```mermaid
flowchart TB
    C[1. Production process collector<br/>completed]
    V[2. Transport calibration<br/>completed]
    S[3. Temporary Slurm lifecycle<br/>v0.1 White Lion verified]
    P[4. Witness-qualified Apptainer lifecycle<br/>v0.2 White Lion verified]
    N[5. Fixed seven-channel bundle contract<br/>implemented; collectors next]
    T[6. Implement state and task contract]
    A[7. Add deterministic and agent treatments]
    E[8. Run repeated experiments]

    C --> V --> S --> P --> N --> T --> A --> E
```

### 1. Production process collector — completed functional slice

The core, real Linux/libbpf wiring, foreground executable, signals, durable output,
scope filtering, and cleanup have passed functional White Lion calibration. See
[collector lifecycle](06_collector_lifecycle_and_failure.md).

### 2. Stress and loss-calibrate the composed collector — completed

Before freezing operational parameters, vary event rate, ring capacity, and drain
interval to determine the supported loss-free envelope. Preserve distributions and
failure thresholds rather than selecting a convenient single run. Functional checks
already verified:

- exact JSONL order and bytes;
- context accuracy;
- terminal health equalities;
- artifact publication and digest;
- failure-path partial artifacts; and
- no resource leaks.

The bounded study design, repetition stages, measurements, configuration rule, and
limits are specified in [sensor calibration methodology](09_sensor_calibration_methodology.md).
The complete 36-cell functional campaign passed on White Lion node 3 on 2026-10-03.
All 36 runs sealed clean in declared order, all 36 validation reports were retained,
the pre/post BPF inventories matched, every run cgroup was removed, and no partial
campaign directory remained. This verifies functional composition; it does not yet
select an operating point or support a performance claim. The current clean-architecture
suite at that checkpoint reported 1,320 passes and 30 expected
platform/privilege/tooling skips.

Phase A then bracketed the weak-setting transitions, and Phase B executed the frozen
180-run matrix. Phase B produced 171 clean and nine detected-incomplete traces with
zero unqualified evidence. Only the 64 KiB/100 ms setting lost events. The
predeclared qualification rule selected 256 KiB/100 ms. This closes collector
transport calibration for the current pilot; later loss reopens qualification rather
than being ignored.

### 3. Implement Slurm lifecycle ownership — pilot milestone complete

The temporary Ansible mechanism targets a verified job hierarchy and starts before
measured work. Batch, nested `srun`, clean completion, multi-node non-allocation, and
failure preservation are verified. Cancellation, requeue, node failure, and the
persistent site mechanism remain later deployment work. See
[deployment](07_deployment.md).

The first local slice starts the root collector only after immutable
`job-verified` evidence, derives and checks the common Slurm `job_<id>` cgroup scope
from the verified batch gate, checks its calibrated transport profile, seals
`collector-active`, and only then publishes `job-release` as the
verified job UID. It returns ownership of the live process instead of detaching it.
The continuous owner now retains that session through explicit-step verification,
workload release, bounded final-accounting observation, independent task validation,
completion evidence sealing, terminal qualification, and finalization. It checks
collector identity and liveness around completion, stops and seals the exact final
stream, writes the final evidence index, and appends `completed` only afterward. The
production CLI now invokes this complete local composition.

The first complete lifecycle run (`007`, job `14134`) exposed why the common scope is
necessary: Slurm placed the batch gate under `step_batch/user/task_0` and the
Apptainer step under the sibling `step_0/user/task_0`. Its 14-event trace therefore
covers the `srun` launcher branch but not the container worker. Corrected run `008`,
job `14135`, targets the common job cgroup and seals 126 loss-free events. It directly
observes `srun` in the verified batch cgroup and the gate, Apptainer runtime, and
worker executable in the independently verified explicit-step cgroup. It also
captures Slurm accounting helpers in two other descendant cgroups. The immediate next
milestone is therefore a test-first normalizer that separates verified workload,
platform, and unresolved activity before constructing the first real job graph.

The pure explicit-step evaluator, read-only Linux observer, and immutable evidence
boundary are now implemented. They compare `step-ready` with the exact native step,
stable `/proc` identity, verified numeric UID, local boot and node, and the common
Slurm `job_<id>` cgroup root. Successful evidence is independently reloaded and
reevaluated from its raw bytes. A complete observation that fails identity comparison
is preserved separately as a semantic rejection. Incomplete observation attempts
have a third directory and schema. Neither can be mistaken for successful
verification. The continuous coordinator now retains the live collector, loads the
only allowed workload from the canonical digest-bound batch plan, appends
`step-verified` only after successful evidence is durable, and then publishes the
exact `workload-release` as the verified job UID. Timeout, malformed workload plan,
semantic rejection, incomplete observation, evidence failure, collector liveness
failure, or invalid release all fail closed. The completion coordinator accepts only
that successful released result. It keeps each bounded `sacct` retry as read-only
evidence, seals only the first verified attempt into the canonical completion
package, rechecks the collector, and appends `workload-finished` with the package
digest. The successful result still owns and returns the live collector session. The
terminal coordinator stops that exact process, requires the final name with no
remaining partial stream, rereads the exact JSONL and stderr bytes, checks that the
active prefix did not change, and evaluates terminal status and loss counters. Both
clean and rejected terminal outcomes are sealed as evidence, but only clean evidence
can append `collector-sealed`. The production `coordinate-job` command now composes
all of these stages in order. It seals a canonical final evidence index before
appending `completed`; an already-sealed identical outcome can be verified and reused
after a crash between those two operations. Activation now verifies that the Ansible
async lifetime covers the frozen run timeouts. A separate read-only all-node barrier
requires one `completed` node and all other selected nodes to be `not-allocated`.
The full-state harvester verifies every completed-run digest and final outcome before
copying evidence. Runs `008` and `009` completed the required White Lion execution.
The remaining lifecycle work is the later choice of a persistent site mechanism;
it does not block deterministic graph construction.

### 4. Run the witness-qualified deterministic Apptainer pilot — completed

The deterministic worker, independent validator, digest-pinned SIF definition, and
strict Linux worker-preparation script are implemented. The corrected exact SIF was
built and functionally qualified on White Lion in Slurm job `14124`. The first
barrier and job identity were verified in job `14128`. The first uninterrupted
attempt, run `003` and job `14130`, exposed a `/proc` cgroup-name versus
`/sys/fs/cgroup` path defect. Run `005`, job `14132`, validated that correction and
reached successful task completion plus clean collector shutdown with 14 events. Its
terminal evaluator then exposed a second fixture-hidden digest defect. Run `006`, job
`14133`, validated both corrections but exposed a short-job race on remote observers.
Run `007`, job `14134`, then passed the entire distributed lifecycle: node1 completed,
15 other nodes independently reported not allocated, the deterministic task and
terminal trace qualified, and every node archive plus shared evidence was preserved.
Process evidence normalization, parent reconciliation, the first narrow graph input,
and its identity-preserving structural graph build are complete. Run `009` yields one
job, one explicit step, one compute node, 17 process vertices, 34
evidence-supported relationships, and a report accounting for all 57 included or
deferred inputs. The container-boundary evidence and release coordinator are now
implemented locally. The separate v0.2 batch plan now launches the witness-bearing
SIF and supplies the frozen invocation plan to the root coordinator. The v0.2
lifecycle and outcome now bind the sealed invocation-evidence digest through the
new `invocation-qualified` transition. The ordinary-user v0.2 preparation command
and matching version-aware playbook checks are also implemented. Run `010`, job
`14139`, executed that exact composition successfully on White Lion. Do not
retrofit those meanings into the v0.1 plan or journal, infer a container from the
SIF, command, process names, or paths, or run another trial before the new plan is
digest-bound end to end.

The completed real v0.2 end-to-end run contains:

- frozen run plan;
- deterministic controller;
- Slurm job and placement evidence;
- Apptainer launch and worker evidence;
- process raw stream;
- sealed manifest;
- normalized runtime relationships; and
- qualified invocation evidence; and
- a resulting runtime job graph and build report that adds only the identities the
  new evidence actually supports.

Normalize and project this run conservatively before reintroducing an LLM controller.

The first dual-sensor negative attempt, run
`ambit-identity-pilot-20261012-recovery-001` and job `14144`, failed closed but did
not satisfy recovery acceptance. It reached sequence 7 with
`invocation-qualification-or-evidence-failed` and no sealed failure-evidence digest.
The dedicated verifier first exposed and corrected its own sequence-6/sequence-7
off-by-one assumption, then correctly rejected the weaker terminal result. The root
cause was a contradiction in candidate discovery: the observer selected a process by
the declared witness digest and qualification then compared that same digest again.
A deliberately wrong digest therefore could not reach the explicit
`witness-executable-mismatch` decision. Candidate discovery now uses the frozen
in-container executable target only as a locator inside two identical step-cgroup
membership scans. Stable process capture and the independently computed executable
digest remain the authority checks. Portable regressions prove that a located
candidate may carry a digest different from the plan so the rejection can be sealed.
Job `14144` remains retained fail-closed evidence and is not recovery qualification.
The rebuilt harness then qualified run
`ambit-identity-pilot-20261012-recovery-002`, job `14145`. `white-lion-node1`
alone recorded sequence-7 `invocation-rejected`; the remaining 15 nodes recorded
sequence-2 `not-allocated`. The sealed invocation package records exactly
`witness-executable-mismatch` and is bound by digest
`fc15adc1a40df8102bc7dd4db2beef19fefbafbda021c8212ec8372fd13b8ed0`.
The harness and both collectors stopped, the process stream finalized without a
remaining `.partial` name, retained sensor files stayed root-owned mode `0600`, and
no terminal set or run outcome was published. All 16 local archives were readable.
The shared-run and Slurm-accounting package, including the expected `FAILED`/`70`
result, verifies under `SHA256SUMS` digest
`199c1047efdc1172dc7e65a84640d4732a4b4c6499fd9f278a04863dc46d980f`.

### 5. Implement the fixed common sensor bundle — in progress

The seven-channel plan, terminal-outcome, qualification, canonical JSON, and
write-once storage boundary are implemented. This prevents workloads or controller
treatments from selecting different visibility. It does not mean all seven concrete
sensors exist.

The filesystem raw semantics, adversarial tests, canonical JSONL, immutable storage,
White Lion feature selection, ABI, collector, calibration, frozen 29-cell
qualification, source-bound admission, and first clean dual-sensor pilot lifecycle
are complete. Run `ambit-identity-pilot-20261009-014`, job `14143`, sealed 1,313
loss-free filesystem events beside 133 loss-free process events and was independently
harvested and preserved. Its filesystem observations are now normalized, joined to
process evidence, projected, and composed with the structural graph in a reproducible
manifest-last package. The package accounts for all 2,026 included elements. The
three-repeat pilot-spine RC1 gate is now complete. Next, add the other missing
channels one at a time and complete the remaining recovery cells. Keep the complete
set declared for every run. On CPU-only runs,
the accelerator channel must produce evidence-backed `not-applicable`; an absent or
failed collector is never equivalent to an empty trace. See the
[common sensor bundle](16_common_sensor_bundle.md).

### 6. Implement state, contract, and classification

Derive the smallest workflow-state and task-authority models needed by the real pilot.
Keep interpretation versioned and downstream from raw evidence.

### 7. Add controller treatments

Only after the deterministic path is reproducible should the same task be run through
agent controllers, model blocks, faults, and runtime profiles.

### 8. Execute repeated experiments

Report distributions and tails. Means alone are insufficient for stochastic agent
behavior. Retain task result, trace quality, duration, action count, recovery path,
model, controller policy, runtime, and placement.

## Open design decisions

### Collector and deployment

- final collector command-line/configuration boundary;
- writer-versus-loader startup order under failure;
- periodic snapshot interval;
- shutdown and drain timeout;
- whether a later workload exceeds the qualified 256 KiB/100 ms pilot envelope;
- Slurm hook, plugin, or service mechanism;
- per-node artifact staging and root-squash handling; and
- behavior for requeue, cancellation, timeout, and node failure.

### Identity and evidence

- canonical process identity across PID reuse and namespaces;
- whether the current witness-qualified invocation evidence is sufficient for the
  exact container and worker graph claims needed by the pilot;
- exact Slurm native source for job/step placement and state;
- treatment of arrays, heterogeneous jobs, and nested steps;
- cross-host causal relationships beyond synchronized clocks; and
- policy requirements for corroborating process ancestry.

### Measurement and experiments

- final deterministic pilot task;
- task-suite breadth and coverage argument;
- task-authority contract schema;
- condition/state model for recovery operations;
- typed filesystem, network/service, credential, and device measurements;
- rules for qualified traces;
- model and controller treatments;
- number of repetitions based on pilot variance; and
- second runtime or site replication.

### 2026-10-13: generic network bind v0.3 qualified on White Lion

Run `network-bind-qualification-v03-20261013-002` qualified the first generic
socket-operation v0.3 producer on `white-lion-node3`. IPv4/TCP, IPv6/TCP, and
pathname Unix-stream bind each produced one independently matched event with clean
terminal accounting. The recursively sealed campaign verified under
`SHA256SUMS.root` digest
`bb2a3c7e15ae88c338374dac3a69377d996d94f7dd38700d572b244927a65f88`.
This advances the network family from connect-only coverage to qualified bind
coverage without claiming the still-incomplete channel. Listen/accept is the next
operation tranche on the same ABI.

### 2026-10-13: network listen/accept v0.3 qualified on White Lion

Run `network-listen-accept-qualification-v03-20261013-003` qualified the server-side
socket lifecycle producer on `white-lion-node3`. IPv4/TCP, IPv6/TCP, and pathname
Unix-stream cells each matched exactly three events—bind, listen, and accept—to
independent workload truth, ended with terminal status `stopped`, and reported no
failures. The recursively sealed campaign verified under `SHA256SUMS.root` digest
`8797a658ade483a0e0920fb155c89e577bbeacc70f895b275b7feffde2d8c047`.
The earlier missing accept observation was corrected by capturing the initialized
accepted socket at the successful protocol-specific accept return. This qualifies
only the three deterministic lifecycle cells; transfer, shutdown, adverse-condition
coverage, normalization, integration, and channel qualification remain open.

### 2026-10-13: network transfer v0.3 qualified on White Lion

The generic v0.3 producer now joins completed `sendto` and `recvfrom` operations and
records exact successful byte counts without conflating zero with absence. Five
static workloads cover IPv4/UDP, IPv6/UDP, and pathname, abstract, and unnamed Unix
datagrams. The common executor, independent truth comparison, strict raw admission,
reproducible build, and manifest-last single-node launcher require exactly one bind,
one send, and one receive per cell. White Lion run
`network-transfer-qualification-v03-20261013-001` subsequently passed all five cells
on `white-lion-node3`. Each cell matched three events, ended with terminal status
`stopped`, and reported no failures. The recursively sealed campaign verified under
`SHA256SUMS.root` digest
`08e0770ea19d4a09950c979868145e232c89c24dd40c60d961b760282c155498`.
This qualifies the five deterministic transfer cells, not the complete channel.

### 2026-10-13: deterministic network shutdown v0.3 qualified on White Lion

The next narrow producer now joins IPv4/TCP `connect` and `shutdown` on the generic
352-byte v0.3 ABI. Its eBPF object excludes server-lifecycle programs, so the
workload's loopback bind/listen/accept setup cannot inflate the measured operation
set. A successful connect persists the exact remote endpoint under `(tgid, fd)`;
the shutdown entry recovers that endpoint while the two socket-security hooks
independently recover cookie, network namespace, and TCP transport. The static
workload declares exactly one successful connect and one successful shutdown on the
same socket. Strict raw admission, independent truth validation, reproducible Linux
build, single-node digest gate, per-cell sealing, recursive campaign sealing, and
atomic evidence publication are implemented with regression coverage.

White Lion run `network-shutdown-qualification-v03-20261013-001` subsequently
passed on `white-lion-node3`. The cell produced exactly one connect and one shutdown
event; descriptor 7, socket cookie 32, network namespace 4026531840, loopback
address, and port 34481 agreed across both operations and workload truth. Terminal
status was `stopped`; all loss, rejection, miss, update-failure, reservation-failure,
and write-failure counters were zero. The recursive campaign manifest digest is
`ce9f3db42da0872d8b7493a512087e52bb3b2df79ec988dba98dbaa0a0e8132c`.
The remotely and locally verified preservation manifest digest is
`bac4f1b3723ca94250d54a95c0d5b5f645f8d425e9af7e8918f8fd0f7398e3eb`.
This qualifies only the narrow deterministic shutdown cell, not the complete
network channel.

### 2026-10-13: network connect stress v0.3 implemented locally

A separate connect-only producer, strict collector, static workload, executor CLI,
reproducible build, and manifest-last single-node launcher now cover three frozen
exact-cgroup profiles. The concurrent cell keeps 64 connections open and requires
64 unique descriptors and socket cookies. Rapid churn creates 128 completed socket
lifetimes and requires 128 unique cookies. Descriptor reuse creates 64 lifetimes,
requires unique cookies, and fails unless at least one descriptor number repeats.
Because the eBPF object contains no bind/listen/accept or shutdown programs, server
setup cannot inflate the connect count. This checkpoint has portable/source
verification only; White Lion qualification and preservation remain required.

### 2026-10-13: network connect stress v0.3 qualified on White Lion

Run `network-connect-stress-qualification-v03-20261013-001` passed all three
exact-cgroup IPv4/TCP cells on `white-lion-node3`. Concurrent sockets produced 64
events with 64 unique cookies and 64 unique descriptors. Rapid churn produced 128
events with 128 unique cookies and one sequentially reused descriptor number.
Descriptor reuse produced 64 events with 64 unique cookies and one reused descriptor
number. Each independent result passed, each terminal record was clean, and every
loss/error counter was zero. The recursive campaign manifest digest is
`0243ad3b01199f4c8593ecbc680540caa8f6d46ecb27e0beae56cbde32d33eef`.
The remote and local preservation checks agreed on manifest digest
`1c48ef3fc492fb5e7c9dc5c420836c3e057b9ed6673ace2735988282347699a9`.
This evidence promotes only the three stress cells; scope, namespace, loss,
interruption, DNS, normalization, integration, and channel-level qualification
remain open.

### 2026-10-13: network cgroup-scope v0.3 implemented locally

A connect-only producer and strict collector now separate target-plus-admitted-child
capture from exact-target sibling exclusion. The executor creates and independently
identifies the target and workload cgroups, seals their paths and IDs as topology
evidence, and runs one operation in either a strict child or an outside sibling.
The descendant cell must contain exactly the declared connect; the outside cell must
remain clean and empty despite completed workload truth. The BPF object admits IDs
from a frozen map and makes no path- or timestamp-based ancestry inference. A
reproducible Linux build, digest-gated single-node launcher, per-cell manifests, and
recursive campaign sealing are implemented with portable/source verification.
White Lion qualification and preservation remain required.

### 2026-10-13: network cgroup-scope v0.3 qualified on White Lion

Run `network-scope-qualification-v03-20261013-001` passed both topology cells on
`white-lion-node3`. The descendant workload cgroup `87873` was a strict child of
target `87824` and its single declared connect produced exactly one event. The
outside workload cgroup `87938` was a sibling of target `87889`; its connect
completed while exact target scope produced a clean zero-event stream. Independent
results passed and all terminal loss/error counters were zero. The recursive
campaign manifest digest is
`5d6ed458dab89ffc7e8695b0b32497ccd9594036644042e7cf038b86a325b0ae`.
Remote and local preservation checks agreed on manifest digest
`62cc48d6cb5c87dfa4d03805b373d1c0303628d0aa3577934ff6b36589f0b20f`.
This promotes only the frozen admitted-child inclusion and sibling exclusion cells;
dynamic descendant discovery, namespace, loss, interruption, DNS, normalization,
integration, and channel-level qualification remain open.

### 2026-10-13: Apptainer network-namespace v0.3 qualified on White Lion

A digest-gated single-cell path now runs the static loopback connect workload with
`apptainer exec --net --network none` while the trusted connect-only collector stays
on the host. The executor records the host network-namespace inode; workload truth
and the BPF event independently carry the isolated namespace inode. Validation
requires those host/workload identities to differ and still requires exact agreement
for the cgroup, process, descriptor, cookie, endpoint, result, and namespace fields.
The build, Apptainer executable, and SIF are individually hashed, and evidence is
sealed per-cell and recursively before atomic publication.

The first White Lion execution correctly failed closed: exact scope on the launcher
cgroup captured an Apptainer NSS lookup to `/var/run/nscd/socket`, while the intended
contained loopback connection ran in a different cgroup and was absent. The corrected
executor now holds the contained executable at a private rendezvous, verifies its
host PID, executable, process start, and network namespace through `/proc`, moves it
into a dedicated AMBIT child cgroup, verifies and seals that binding, starts exact-
cgroup collection there, and only then releases the operation.

Corrected run `network-namespace-qualification-v03-20261013-002` passed on
`white-lion-node3`. The sealed subject, workload truth, and single captured connect
event agreed on PID `237317`, cgroup ID `88877`, and contained namespace inode
`4026532307`; the executor independently recorded host namespace inode `4026531840`.
Terminal accounting was clean with one entry, exit, submitted event, received event,
and written event, and zero loss/error counters. The recursive campaign-manifest
digest is `843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c`;
the remotely and locally verified preservation-manifest digest is
`7a76fa3a32cee2e166834eae9ec56d45fe344bc8820298956de0287b12ff9b61`.
This promotes only the frozen single Apptainer namespace cell; arbitrary container
topologies, loss/interruption, DNS, normalization, integration, and channel-level
qualification remain open.

### 2026-10-13: network loss/interruption v0.3 implemented locally

The two frozen fault sentinels now have distinct eBPF objects, collectors, static
workloads, a shared root-only executor, a reproducible build, and a digest-gated
single-node launcher. The loss sentinel performs 16,384 completed loopback connects
against a fixed 4 KiB ring while delaying initial draining for one second; it passes
only when kernel entry accounting remains complete, ring reservation failures are
nonzero, and terminal health is explicitly `failed`. The interruption sentinel
releases one connect to `192.0.2.1:9`, directly observes x86-64 syscall 42 in
`/proc/PID/syscall`, seals that snapshot, stops collection before exit, and passes
only with a pending operation, failed terminal health, and no completed workload
truth.

The launcher independently hashes each sentinel's collector, object, and workload,
plus the common cgroup probe, seals each cell, then creates a recursive campaign
manifest before atomic publication. Portable semantic, source-boundary, and launcher
tests pass.

White Lion run `network-fault-qualification-v03-20261013-001` then passed both
cells. The loss sentinel accounted for all 16,384 completed connects as 11 submitted
and preserved events plus 16,373 ring reservation failures. The interruption
sentinel sealed syscall 42 in flight and finalized one entry, zero exits, one pending
operation, and zero events. Both terminal states were explicitly failed and both
independent results passed with empty failure lists. The recursive campaign digest
is `1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda`;
remote and local preservation agreed on digest
`49ad76855e779d94dab8076326cefcc5a352d198eda43f7c012387463c2a5c5c`.
Only these two frozen fault cells are promoted; DNS, normalization, integration, and
channel-level qualification remain open.

### 2026-10-13: DNS packet-hook capability boundary qualified on White Lion

A separate cluster-neutral DNS pre-calibration probe now tests cgroup-v2 ingress
and egress packet programs independently. Each program performs a bounded packet
prefix read, attaches only to a dedicated empty cgroup, and records exact
open/select/load/attach statuses in canonical
`ambit.network-dns-capability-probe/v0.1` evidence. The strict reproducible build
binds source, BTF header, native runner, BPF object, tool versions, and output
digests. The one-node launcher digest-checks every input, independently validates
the result, seals provenance and checksums, atomically publishes evidence, and
removes only its empty transient cgroup.

```text
portable contract + eBPF/native source
                  |
                  v
       per-cluster kernel/BTF build
                  |
                  v
       isolated empty-cgroup probe
                  |
                  v
       capability status, not DNS truth
                  |
                  v
   controlled query/response calibration
```

Portable contract, source-boundary, and launcher tests pass. White Lion run
`network-dns-capability-probe-20261013-001` passed both ingress and egress candidates
on `white-lion-node3` with all stage statuses zero. Its source manifest digest is
`16f34bb5e122e3b1b160ea9134f27daa29310e24f1912eb979ff49c3f37592c5`;
remote and local preservation agreed on digest
`dfd2f2f7f15728d52097ecdce21fe3396d3e64c589db55851f994c4cfcad0479`.
This qualifies only the exact load/attach/helper formulas. It does not prove packet
parsing, query/response pairing, answers, resolver ownership, encrypted DNS
visibility, scope, namespaces, or loss behavior; `dns_semantic_source` remains
`not-yet-calibrated`.

### 2026-10-13: controlled DNS calibration candidate implemented locally

The next DNS tranche now has a fixed 1,120-byte raw query/response ABI, an IPv4/UDP
cgroup-skb producer that joins one controlled response to its query, a strict native
collector with end-to-end counters, a fail-closed DNS wire projector, and a
reproducible kernel/BTF-bound build. A deterministic loopback server and independent
workload truth producer now exercise success, valid no-answer, and NXDOMAIN. The
root-only executor proves the blocked cgroup has exactly one workload and freezes
its procfs PID/TGID/credentials/comm plus exact cgroup and network namespace before
collector release. This launcher binding is required because White Lion's
`cgroup_skb` program type rejects current-task identity helpers. The executor
compares the canonical stream to workload truth and
the Ansible launcher seals all three cells without replacing prior evidence. Unit
tests cover successful A answers,
successful no-answer responses, NXDOMAIN failure, transaction mismatch, unsupported
compression, trailing data, truncation flags, binary record sizing, zero tails, and
identity corruption.

This implementation checkpoint was subsequently superseded by the qualified
three-cell White Lion result below. Broader DNS semantics and channel binding remain
open.

### 2026-10-13: DNS campaign sealed; independent verification boundary added

White Lion run `network-dns-calibration-20261013-004` atomically published the
success, no-answer, and NXDOMAIN cell directories after per-cell comparison and a
complete recursive checksum seal. A separate read-only verifier now requires exact
tree coverage, checks the campaign identity and build-provenance binding, rebuilds
each canonical stream from `network.raw` plus `collector-terminal.json`, and reruns
the independent validator against workload and topology truth. All three cells
recomputed to one event and no failures under recursive evidence-manifest digest
`2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`.
The preservation archive verified remotely and after local transfer under manifest
digest `e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`.
This promotes only controlled exact-cgroup IPv4/UDP IN/A success, no-answer, and
NXDOMAIN. All broader DNS, namespace, normalization, integration, and channel claims
remain open.

### 2026-10-13: canonical network operation normalization implemented locally

The raw v0.2 network stream now maps fail-closed into canonical operation v0.2
records for bind, listen, connect, accept, send, receive, shutdown, and name
resolution. The mapping preserves attempts and outcomes, socket cookies and
descriptors, namespace-scoped endpoint identities, DNS answer order and truncation,
raw evidence locators, and only a weak process join key. Its strict JSONL codec
recomputes identities, and its digest-bound materializer atomically seals the
operation stream, report, and manifest. Clean empty streams remain explicit;
failed/lossy streams are rejected. This checkpoint has portable verification only
and does not qualify or admit the network channel.

### 2026-10-13: conservative network/process binding implemented locally

Canonical network operations can now be joined to the v0.3 task/process projection
without treating a PID, UID, name, namespace, socket, path, or timestamp proximity
as identity. Every operation receives exactly one of four outcomes:
`confirmed-task-and-process`, `confirmed-process-only`, `unresolved-process`, or
`ambiguous-process`. The source-bound materializer verifies the normalization
manifest, its semantic report, the process derivation manifest, the exact process
stream digest, and every derived artifact before atomic publication. Clean empty
operation streams produce an explicit empty binding set. This remains portable-only
implementation evidence and does not qualify or admit the network channel.

### 2026-10-13: lossless network graph projection implemented locally

The network derived chain now projects every canonical operation into one graph
assertion plus its referenced socket, namespace-scoped endpoint, DNS-name, and
resolved-address vertices. Socket operations retain local/remote role, outcome,
native result, and byte count. Resolution operations retain ordered answers,
resolver result, and both truncation states. Exact, process-only, unresolved, and
ambiguous initiator bindings remain explicit, including ambiguous candidate sets.
The source-bound graph materializer verifies the operation and binding package
digest chain and publishes a canonical projection, report, and manifest atomically.
This checkpoint remains portable-only and does not qualify the network channel.

### 2026-10-13: three-view pilot job graph v0.3 implemented locally

The existing qualified filesystem-only job graph v0.2 remains unchanged. A new
v0.3 composition boundary verifies and embeds the structural graph, filesystem
projection, and network projection without rewriting any source assertion. It
deduplicates only confirmed process endpoints shared across operation channels,
requires every such endpoint to match a canonical structural process identity, and
retains unresolved and ambiguous network initiators inside the network projection.
Its source-bound materializer verifies all three manifests, reports, artifact
digests, run identities, counts, and complete structural accounting before atomic
publication of the graph, complete accounting report, and final manifest. This is
portable implementation evidence only; White Lion replay and bundle admission are
still required.

### 2026-10-13: production critical path locked; pilot feature work frozen

The project has explicitly ended pilot feature expansion. Existing pilot code and
evidence remain available for qualification, regression, preservation, and migration,
but the pilot harness is not the destination architecture. New pilot schemas,
topologies, and orchestration features are prohibited unless they are narrowly
required to correct evidence or migrate it into a generic production interface.

The binding delivery order is now: production network channel; common-channel
adapters for qualified filesystem, process-lifecycle, Slurm, and Apptainer paths;
credential-context and resource-conditional accelerator applicability; seven-channel
runtime; generic packaging and recovery; then state reconstruction and contract
evaluation. Correctness and fail-closed qualification remain mandatory under
schedule pressure. The canonical directive is recorded in the research plan and the
production-readiness authority.

### 2026-10-13: production network channel finalizer implemented locally

The first production-only network boundary now accepts exactly three native capture
roles: socket lifecycle/transfer, socket connect/shutdown, and DNS. It verifies a
canonical digest-and-size source manifest, decodes each role with its qualified raw
boundary, rejects role overlap and duplicate events, merges deterministically, and
aggregates every terminal loss counter into one canonical network stream and one
common `network-service` channel outcome. Failed components remain failed while all
available evidence is retained. A source-bound CLI publishes the native inputs,
canonical stream, outcome, report, and package manifest with an atomic rename.

Portable adversarial tests cover deterministic publication, tampering, symlinks,
failed-component retention, and the CLI. This passes G1–G3 for the finalizer only.
The production multi-producer runtime, strict build/deployment path, bounded
lifecycle, and combined White Lion campaign remain the immediate G4–G7 gate; no new
pilot feature was introduced.

### 2026-10-13: production network multi-producer runtime implemented locally

The production network path now has an injected lifecycle coordinator and concrete
Linux backend for its three admitted producer roles. Activation independently checks
the target cgroup, binds a stable exact DNS subject, starts all collectors before
waiting for each readiness acknowledgement, and exposes a session only after the
complete set is ready. Shutdown requests all producers first, performs bounded
wait/drain, accepts only documented evidence-bearing statuses, and publishes either
the exact native-capture manifest or a separate immutable runtime-failure package.
Native stderr and source/build identities remain in the evidence boundary.

`prepare_network_channel_production_v01.sh` builds the two role-specific v0.3 socket
collector/object pairs, the qualified DNS collector/object pair, and cgroup identity
helper under strict warnings, with a runtime-source manifest and build provenance.
Portable lifecycle, command-contract, finalizer, and build-contract tests pass. The
script still requires execution on White Lion and the combined clean/failure/
timeout/interruption lifecycle campaign before the channel can advance beyond a
production candidate.

### 2026-10-13: production network combined clean-cell gate implemented locally

The production network path now includes a static controlled DNS/TCP workload, a
Linux executor for the complete three-producer lifecycle, and an independent
semantic validator. The gate requires one exact-cgroup subject and exactly five
canonical truth-bound events: DNS send, DNS receive, connect, shutdown, and name
resolution. It compares process, credentials, cgroup, network namespace, socket
cookies, endpoints, byte counts, and the fixed DNS answer. Inputs are regular-file
checked and source-bound; success is atomic and manifest-last; an execution failure
retains a deterministic `.partial` directory with a separate failure record. The
combined build now binds the executor and validator sources. This closes the local
clean-cell implementation boundary only. White Lion build and lifecycle evidence
remain required before the network channel is called platform-qualified.

The same change adds a post-seal read-only verifier. It re-hashes every recursively
bound file, rebuilds the canonical stream from native producer evidence, replays the
workload-truth comparison, checks the common channel outcome, and verifies the
qualification-to-native and qualification-to-channel manifest links. The White Lion
launcher runs this verifier after creating the outer checksum manifest.

### 2026-10-13: production network lifecycle-failure gate implemented locally

The combined production network runtime now has a four-cell real-process failure
campaign. Digest-gated static fixtures exercise collector exit before readiness,
readiness timeout, shutdown timeout, and an invalid terminal exit while the other
production producers and an independently verified exact-cgroup subject use the
normal Linux backend. Each expected failure produces the runtime's immutable failure
record and complete manifest. A separate verifier recomputes manifest coverage and
requires the exact scenario-to-code, role, and diagnostic binding before campaign
sealing. A second verifier checks the exact four-cell campaign, outer checksums,
cell manifests, passing results, and provenance. A no-replace preservation launcher
reruns the appropriate clean or lifecycle verifier before sealing a readable archive
with source and archive identities. Its portable post-transfer verifier rejects
unsafe members and re-hashes every archived source artifact against the embedded
source manifest without extraction.

A final pre-platform audit separated the ten-second producer-readiness allowance
from the two-second shutdown-failure bound and records both in every cell and the
campaign. It also introduced a distinct readiness-cleanup failure code and requires
shutdown-timeout evidence to name the injected lifecycle/transfer producer, so an
unrelated or compound collector failure cannot satisfy the declared cell.

Strict source compilation and portable behavior tests pass for all fixtures. This
closes the local G6 implementation boundary; it does not establish platform
qualification. The next action is one fresh White Lion build followed by the
combined clean campaign and all four lifecycle cells, with independent verification
and preservation. No pilot feature was added.

### 2026-10-14: combined network build passed; clean package traversal corrected

White Lion build `network-channel-production-wl-20261014-001` successfully produced
the complete source-bound production network artifact set. The first combined clean
run reached qualification packaging and then failed closed with
`qualification evidence contains an unsafe entry`. Diagnosis showed that the
manifest builder treated every directory returned by recursive traversal as unsafe,
including the required `native-capture` and `channel-package` directories. A
regression test now requires ordinary directories to be traversed without becoming
manifest file entries, while symlinks and special entries remain rejected. The
builder has been aligned with the independent verifier. The retained failed run is
not qualification evidence; a new build identity and fresh evidence root are
required before the clean and lifecycle campaigns continue.

### 2026-10-14: production network preservation checksum names corrected

After clean run `network-channel-production-qualification-20261014-003` and the
four-cell lifecycle campaign passed independent replay, the first clean preservation
attempt stopped inside its `.partial` directory. The archive and provenance existed,
but the launcher generated bare `sha256sum` names while the preservation verifier
requires canonical `./`-prefixed relative names. The launcher now hashes explicit
`./archive` and `./provenance.txt` paths. The failed partial package remains retained;
a fresh preservation destination is required and no preservation claim is made from
that attempt.

### 2026-10-14: clean semantics passed; provenance disagreement retained

Corrected build `network-channel-production-wl-20261014-002` ran the complete clean
cell. Its qualification result reported `pass` with five events, and the common
channel outcome reported five observed records, zero loss, and `collected`.
Recursive outer checksums also passed. The independent verifier nevertheless
rejected the package because qualification provenance disagreed. The producer used
the workload executable digest for `workload_sha256`; the existing v0.1 verifier and
fixtures bind that field to the sealed canonical workload-truth payload. The
producer now follows the established contract, and verifier failures name the exact
disagreeing fields. Run `002` remains immutable rejected evidence and does not close
G5. A fresh source-bound build and run are required.

### 2026-10-14: GitLab portable runner boundary added

The primary remote is GitLab, but portable verification previously existed only as
a GitHub Actions workflow. GitLab therefore reported `no yaml found` before any job
could start. Root `.gitlab-ci.yml` now mirrors the admitted Python 3.10–3.12 test
matrix, explicit native contract-test dependencies, compile check, and wheel/sdist
distribution-boundary rejection. The active `dev` extra explicitly includes PyYAML
because current Ansible contract tests parse the admitted playbooks; relying on a
developer machine's transitive installation made the clean runner fail with
`No module named yaml`. This is portable CI only and creates no White Lion platform
claim.

### 2026-10-14: production network channel passed G4–G7 and gained a G8 admission gate

White Lion build `network-channel-production-wl-20261014-003` produced the corrected
source-bound artifact set. Clean run
`network-channel-production-qualification-20261014-003` passed independent replay
with five events, zero loss, and package-manifest SHA-256
`62e04ae8732adf81d07fb68866c23363f35f1d254b1b88c786c1ec1ae7386b98`.
Lifecycle campaign `network-channel-lifecycle-qualification-20261014-001` passed all
four declared failure cells with manifest SHA-256
`c12ebfa2dcc2b4953c41876d57bf694d922cd62f1e4c0060e96ee1846521747c`.
Clean and lifecycle preservation archives passed both remote and transferred-local
verification with archive identities `c7111373…` and `d552f6b8…` and preservation
manifest identities `680c3854…` and `e5f30271…`.

The network source-binding materializer and bundle adapter now require all four
evidence boundaries, six build-provenance-bound native artifacts, the sealed
runtime-source set, and the independent validator set before emitting a qualified
`network-service` plan. This closes G1–G7 only for exact-cgroup scope and one exact
DNS subject/server port. White Lion then materialized
`network-channel-binding-20261014-001`; all five artifacts passed checksum replay,
and the outer package manifest is
`43dc46e99a0fb15bc19e67f3f09ee40714a78d00c21853ad824571c5324dc58c`.
The configuration, implementation, qualification-source, and validator hashes are
`8e1c30f6…`, `932ce0c4…`, `a8ba3bf9…`, and `db496bd2…`. A read-only adapter CLI now
derives the frozen `network-service` channel plan from an existing package. A joint
process/network production collection—not the qualification workload—is required
before process binding and graph replay.

### 2026-10-14: process-lifecycle production admission implemented locally

The process-lifecycle adapter now binds the complete preserved 180-run
descendant-scope Phase-B campaign rather than a pilot deployment claim. It
recomputes the boundary analysis,
requires the qualified 256 KiB/100 ms operating point, verifies every run provenance
record, and requires all 180 records to identify the exact collector and BPF object
being admitted. Separate implementation and validator manifests cover the raw
schema, JSONL codec, analyzer, boundary validator, and calibration/campaign codecs.
The atomic package has an independent read-only bundle adapter and a White Lion
materialization playbook. Portable tamper, substitution, CLI, and playbook tests
pass. White Lion materialization and replay remain required before claiming G8.

### 2026-10-14: process evidence recovered; exact-object mismatch fails closed

The research-laptop Phase-B preservation was independently audited and restored in
a temporary verification tree. Both preservation manifests passed, the accepted
analysis digest was reproduced, the archive contained no links or unsafe paths, and
all 180 run provenance records were present. A new fail-closed importer now pins the
accepted preservation and analysis manifest digests and atomically produces a new
sealed restoration tree without modifying the archive.

Every historical run names collector `62bcd12c…` and BPF object `64041e4a…`. The
collector remains available on White Lion, but the only discovered BPF objects are
`ad4f0ce7…` and `aaadc449…`; none of eleven process-BPF objects in locally preserved
pilot archives matches either, all being `76bcfef2…`. The binding was intentionally
not weakened. A reproducible production process build and a digest-gated 180-run
requalification playbook now provide the correction path. White Lion compilation,
campaign replay, preservation, and exact-build binding remain outstanding.

### 2026-10-14: production process build is reproducible; preservation boundary implemented

White Lion production builds `process-channel-production-wl-20261014-001` and
`-002` were byte-identical for the collector, BPF object, workload, launcher,
cgroup probe, and runtime-source manifest. The collector retained identity
`62bcd12c…`; the new source-bound BPF object is `ddb3ece2…`.

The source-bound campaign
`process-channel-production-qualification-20261014-001` then completed all 180
runs: 171 were clean, nine deliberately crossed the measured transport boundary
and were classified `detected-incomplete`, and none was unqualified. Eleven settings
met the frozen selection rule, which independently selected the existing 256 KiB
ring and 100 ms drain interval. This closes the fresh production build and platform
boundary replay; preservation and admission remain separate gates.

A dedicated preservation path now inventories all campaign files without modifying
the campaign, independently recomputes the published analysis, archives through a
no-reuse staging directory, and verifies the result by safe extraction, complete
byte hashing, and semantic replay of all 180 cells. Remote preservation,
transferred-local replay, and exact-build admission are the next gates.

The process admission boundary now also requires the verified preservation package.
It compares the live campaign and analysis identities to the archived copies and
includes all three preservation trust anchors in the source-bound channel package;
binding directly from an unpreserved or subsequently changed campaign fails closed.

The process channel now also has a production-native lifecycle and finalizer rather
than relying on pilot harness provenance. The runtime verifies the target cgroup,
uses only the qualified 256 KiB/100 ms operating point, gates workload release on
collector readiness, drains on stop, and retains explicit failure evidence. The
finalizer binds and validates the native manifest, stream, diagnostics, runtime
provenance, terminal counters, common channel outcome, and package manifest. Local
tests cover clean collection, measured loss, readiness failure, invalid exit,
unsafe source files, tampering, deterministic output, and the shell-free Linux
command. White Lion joint process/network execution remains required.

The source-bound implementation manifest is now v0.2 and admits that whole runtime
boundary. In addition to the campaign-proven collector and BPF object, it requires
the capture materializer, runtime coordinator, shell-free Linux launcher, outcome
codec, record schema, and JSONL codec. The adapter rejects the earlier four-role
v0.1 implementation manifest so production execution cannot depend on unhashed
orchestration or finalization code.

An independent process/network co-collection validator now requires both finalized
channel outcomes to be loss-free and binds the process exec/exit lifetime to the
same workload PID/TGID, credentials, cgroup, node, boot, and kernel as the five
network truth-bound events. The production Linux executor admits both source-bound
packages, verifies every producer component digest, starts both runtimes around one
controlled cgroup workload, finalizes both channel packages, and seals a recursively
bound result. A separate verifier recomputes the semantics and root manifest.
Portable positive, cross-channel identity mismatch, loss/scope, admission-substitution,
retained-failure, and trusted-launcher tests pass. White Lion joint replay is still
required; local coverage is not itself a G8 platform result.

The source-bound process package was then materialized on White Lion as
`process-channel-binding-20261014-001`. Its six-file package verified, the common
adapter returned `verification=pass`, and it binds campaign
`process-channel-production-qualification-20261014-001` to implementation digest
`d9670985a2ad21e8fbb437ecd6feb2eaf7733eb1f2dc689f3cf60353d0b667fa`.
This closes process admission for the joint run; it does not by itself prove
co-collection.

White Lion co-collection `process-network-production-qualification-20261014-001`
subsequently passed. The admitted process channel emitted the exact subject exec and
exit (`process_events=2`), the admitted network channel emitted its five qualified
events (`network_events=5`), and the independent joint verifier reproduced the pass
with manifest SHA-256
`79b292b6275175fb468892e2db98a785d3369cedc34cc1553cb87466ec458364`.
This is the first production, non-pilot two-channel lifecycle gate. Its corrected
generic preservation run then verified all 45 archived files. Archive SHA-256 is
`7132fa48b1d33ada7e3a8eed129d5d40067c2cd8c6876e1f7ee628c0ddc7a6bc`
and preservation-manifest SHA-256 is
`51058dc85e4d211a81252f9dfdabf61c622112298cf6e0e3090a6196d3a6f31a`.
Transferred-local replay remains outstanding.

### 2026-10-14: filesystem production lifecycle implemented locally

The filesystem channel now has a pilot-independent runtime and source-bound common
channel finalizer. It admits only the qualified 256 KiB/1 ms descendant-scope
setting, verifies cgroup and Linux platform identity before workload release,
requires native readiness, drains on stop, and retains unsealed failure evidence.
The materializer consumes the exact digest-bound raw payloads and emits canonical
JSONL, terminal outcome, finalization report, and recursive manifest. Filesystem
implementation admission is upgraded to v0.2 and binds the materializer, runtime
coordinator, Linux launcher, record schema, and outcome codec in addition to the
previous native and decoding components. The complete AMBIT portable suite passes
with 2,130 tests and 41 platform skips. At that checkpoint, fresh White Lion source
binding and joint process/network/filesystem execution remained required before a
platform G8 claim.

The expanded binding was subsequently materialized as
`filesystem-channel-production-binding-20261014-001`. Its exact v0.2 implementation
digest is `957e61ce92f05267ece517374578a2417ad612f698fa5f3cf041150baffb2b81`
and its six-file package seal is
`fad58efe902eff9e51833de792c32b5540c280c0f79bc940ecd3232798b621b8`.

### 2026-10-14: three-channel production qualification boundary implemented

A pilot-independent process/network/filesystem co-collection executor now admits
all three sealed channel packages, verifies every producer component, starts all
collectors before workload release, and retains failure evidence on any partial
lifecycle. Its semantic gate requires the process and network joint truth plus a
successful write/create/exclusive/nofollow open of the workload truth file by the identical
PID/TGID, UID/GID, and cgroup. The independent verifier replays all three streams,
terminal outcomes, source admission, provenance, and recursive manifest after
relocation. The joint semantic, executor, and verifier sources are themselves bound
into admission. Trusted-launcher and generic preservation playbooks are present.
Portable tests pass; White Lion execution and preservation remain required before
claiming this three-channel boundary as platform-qualified.

### 2026-10-14: Slurm common-channel adaptation implemented locally

The existing generic Slurm snapshot, normalization, and reconciliation pipeline now
terminates in the common sensor-channel outcome contract. The adapter opens the
sealed reconciliation and report without following final symlinks, requires exact
directory coverage, checks the result digest and size, admits only reconciler v0.1,
and binds the ordered live-job, live-step, final-accounting, and final-job source
identities. Consistent evidence produces `collected` with four observed attempts and
zero missing attempts; incomplete evidence remains `unavailable`, and conflicts are
`failed`. Scheduler task success remains separate from channel quality. The adapter
writes a new derived outcome rather than modifying source evidence. Focused Slurm
tests pass. A source-bound qualification package and fresh White Lion common-runtime
execution are still required before this adapter advances the platform gate.

### 2026-10-14: Apptainer common-channel migration implemented locally

The witness-qualified invocation now has a strict production migration adapter.
It consumes the complete manifest-bound invocation evidence and canonical v0.2/v0.3
task/process projection, verifies every source file without following symlinks,
replays the existing qualification-to-process join, and requires a strong
verified-start or observed-birth worker identity. The atomically published package
copies every source byte and adds a pilot-independent invocation observation, common
`apptainer` outcome, provenance, and recursive checksum manifest. Its independent
verifier re-hashes and semantically replays the relocated package. Focused migration
and historical projection tests pass. A single-host trusted-launcher playbook now
pins the interpreter, prevents destination reuse, performs materialization and replay
before ownership transfer, and leaves the historical sources unchanged. Production
admission and fresh White Lion joint-lifecycle replay remain required; no new pilot
feature was introduced.

The follow-on source-bound admission package now binds the exact capture
materializer, observation schema and codec, historical projection validator and
codec, and common outcome codec to the replayed capture manifest. Its independent
bundle adapter verifies complete package coverage and every cross-document digest
before producing a common snapshot-sequence channel plan. A trusted-launcher
playbook performs admission and independent replay before ownership transfer.
White Lion migration capture `apptainer-channel-capture-20261014-001` has now
independently replayed the complete retained run-010 invocation on
`white-lion-node1`. It admitted invocation identity
`apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`,
required the `snapshot-to-fork-worker-exec-corroborated` worker binding, and sealed
manifest SHA-256
`8ed436042d649cfac3cf50071f77979df6a8a78eac828e5819110b5ac8019b6c`.
Source-bound admission of that capture subsequently passed on
`white-lion-node1` as `apptainer-channel-binding-20261014-001`. Independent package
loading admitted implementation SHA-256
`4f21379b642a4101364b3e548a3cf886102ee0820914fe58b65f3506f46a7c30`
and source-evidence SHA-256
`06e82609d1328d5c01647e3f9a10e8d81d77df7285b7adeb07f46d82a661611e`.
Joint production execution remains required before advancing the complete common
lifecycle gate.

### 2026-10-14: Slurm source-bound production admission implemented locally

The Slurm common-channel adapter now exposes a read-only verification result that
binds the immutable reconciliation/result pair, their exact byte digests, the four
ordered source references, and the derived channel outcome without publishing a
side effect. A source-bound admission package requires a consistent four-record,
zero-loss outcome and binds the adapter, reconciliation schemas and codec, and
common outcome schema and codec. Its independent loader rejects extra entries,
symlinks, noncanonical JSON, malformed component/source digests, reordered sources,
and any cross-document digest disagreement before returning the common Slurm
snapshot-sequence plan. A single-host trusted-launcher playbook performs admission
and independent replay before ownership transfer. Portable tests pass; preserved
White Lion reconciliation admission and joint production execution remain required.

### 2026-10-14: credential-context privacy contract implemented

The missing credential channel now has a portable v0.1 snapshot schema, canonical
write-once JSON storage, and a common-channel plan/outcome mapping. The schema binds
each annotation to a production-native process-lifetime identity derived from boot
ID, TGID, and process start ticks, a declared safe carrier label, a closed
credential class, exposure and visibility semantics, the trusted
classification-manifest digest, and the exact live subject-identity digest. It contains no
credential value, environment name, or secret-derived carrier digest; exact-field
decoding rejects added secret-bearing fields. Complete empty coverage is distinct
from unavailable collection and maps to `collected-empty`. This checkpoint is the
privacy-safe contract foundation only. The trusted Linux producer, adversarial
privacy calibration, White Lion qualification, and source-bound admission remain
open and the channel is not yet production-qualified.

The same checkpoint now includes a value-free trusted classification manifest and
a Linux environment-presence capture implementation. It validates the strong task
identity by reading the process start tick before and after the environment
snapshot, derives cgroup identity from that process's cgroup-v2 membership, fails
closed on declared identity disagreement, reuse, or malformed encoding, and emits
only matching declared carrier labels. The configured environment name remains
only in the trusted classification input; neither it nor the synthetic value enters
the emitted snapshot.

The production capture and verification CLIs now atomically seal and independently
replay an exact five-file package containing the classification input, subject,
snapshot, channel outcome, and checksum manifest. A single-host White Lion
qualification playbook captures one synthetic present cell and one explicitly
unset complete-empty cell, verifies both packages, requires `collected` versus
`collected-empty`, scans every evidence byte for the synthetic value, and seals a
recursive campaign manifest without self-inclusion. A separate read-only verifier
requires the exact two-cell topology, verifies complete canonical recursive checksum
coverage, replays both atomic packages, and rechecks the frozen classification and
present/empty semantics. Portable and static tests passed; at that checkpoint the
playbook had not yet executed on White Lion, so no platform claim was made.

White Lion then executed the first narrow production campaign as
`credential-context-qualification-20261014-001` on `white-lion-node3`. The present
cell independently replayed with one annotation and `collected`; the explicitly
unset cell independently replayed with zero annotations and `collected-empty`; the
campaign reported `secret_values_recorded=false`. This qualifies the declared
environment-presence slice, not the full credential channel. The subsequently
implemented campaign verifier accepts the already sealed first-run
`SHA256SUMS.root` name read-only, and the generic preservation verifier now supports
that manifest name without changing archived source evidence.

White Lion subsequently preserved and independently replayed all ten campaign
files in
`credential-context-qualification-preservation-20261014-001`. The archive SHA-256
is `d2824c44fa01f77532c15e00114015d866096f89d6070a0571c0c341229f9004`
and the preservation manifest SHA-256 is
`d0ab46ca6a59bbbf7bad658bfca43fd1f49675c1797bba71d6f23b41b96c105a`.
No sealed campaign byte was rewritten. A source-bound admission package
replays the live campaign and preservation package, binds the exact classification,
campaign, archive, implementation, and validator source digests, and rejects
manifest-consistent semantic tampering before returning the common credential plan.
White Lion binding `credential-context-channel-binding-20261014-001` then passed
independent replay with configuration digest `b91bbc6a…`, implementation digest
`89a3c480…`, source-evidence digest `ca851d3a…`, and validator digest `30a7aba3…`.
Process-stream reconciliation, recovery cells, and non-environment joins remain open.

### 2026-10-14: device applicability boundary implemented locally

The resource-conditional seventh channel now has a narrow portable foundation.
Schema `ambit.device-accelerator-applicability-snapshot/v0.2` binds a running Slurm
job's exact JSON source and GRES/TRES GPU allocation facts to stable cgroup/boot
identity and live accelerator character-device major/minor identities. It does not
infer device use from either allocation or visibility. No allocation and no visible
device maps to evidence-backed `not-applicable`; allocation plus visibility makes
the applicability snapshot collected; either mismatch fails closed.

The Linux observer recognizes NVIDIA character devices, DRM render nodes, and AMD
KFD without treating device paths as identities. The production capture digest-gates
`scontrol`, uses a fixed job query, publishes a private atomic package, and
independently re-derives both snapshot and common channel outcome from the raw Slurm
bytes. The live process must prove that its cgroup path contains the exact declared
Slurm job component and that the cgroup directory inode equals the recorded kernel
identity. Manifest-consistent provenance substitution is rejected. Portable schema,
codec, capture, replay, and public-API tests pass. This is not yet a platform claim:
an ordinary CPU batch job must establish White Lion `not-applicable`, and a GPU
allocation on the twin GPU cluster must establish allocation/visibility agreement before
the resource-required boundary is qualified.
The earlier unqualified v0.1 draft did not bind the exact live cgroup path to the
declared Slurm job and is explicitly not admitted.

### 2026-10-14: White Lion display device separated from accelerator capability

White Lion job 14150 completed, but capture
`device-accelerator-cpu-qualification-20261014-002` correctly failed its declared
CPU profile after the original observer counted `/dev/dri/renderD128` as visible
accelerator hardware. PCI and driver evidence identified that node as the QEMU
Virtio display adapter (`1af4:1050`, `virtio-pci`), while Slurm reported no GPU
allocation. The failed capture remains immutable discovery evidence.

Capture provenance v0.2 now records canonical candidate-level driver, PCI, kernel
major/minor, disposition, and reason evidence. The exact Virtio display identity is
classified `excluded-non-compute`; incomplete DRM identity fails closed; independent
replay derives the applicability-visible set from the candidate record and rejects
manifest-consistent reclassification. Legacy provenance v0.1 remains replayable.
White Lion is explicitly limited to the CPU `not-applicable` qualification. The GPU
allocation/visibility cell and any GPU capability or use claim are assigned to a
separate scheduler-managed twin GPU cluster.

A separate qualification materializer now preserves the raw/atomic distinction: it
copies the complete sealed capture without modification into a fresh private
package, evaluates either `cpu-not-applicable` or `gpu-allocated-visible`, writes a
canonical result, and recursively seals the package. Independent replay verifies
both manifests, replays the copied capture, and recomputes the profile verdict.
Manifest-consistent result substitution and unsafe source entries are rejected.
Trusted Ansible entry points now replay and seal one batch capture and then preserve
the resulting qualification through the generic archive verifier. These deployment
paths remain unqualified until the White Lion CPU batch cell completes.

The first CPU-only submission, job `14149`, never executed the batch script because
White Lion held and repeatedly requeued it with
`user_env_retrieval_failed_requeued_held`. The repository-controlled batch template
and documented submission now use `--export=NIL` rather than `--export=NONE`.
`NIL` retains scheduler-owned `SLURM_*` variables without importing the submitting
shell or triggering Slurm's site-side user-environment retrieval. The change is a
production compatibility correction; it does not weaken the closed execution
environment or convert either failed attempt into qualification evidence.

A source-bound admission materializer and independent common-bundle adapter are also
implemented locally. They require a passing profile, exact qualification-to-archive
manifest agreement, exact implementation and validator source manifests, and an
unchanged `use_claimed=false` boundary. Manifest-consistent source-profile
substitution is rejected.

The first White Lion CPU submission, job `14149`, remained unallocated with the
scheduler reason `user env retrieval fail`. No AMBIT process ran and no raw capture
was published. The cause boundary is submission-time Slurm environment retrieval,
not sensor behavior. Replacement submission must retain the scheduler diagnostic,
use `--export=NIL`, absolute executables, and a new run/evidence identity; the failed
attempt must not be relabeled as a sensor qualification.

### 2026-10-14: evidence-bound workflow-state foundation implemented

Canonical state-change schema v0.2 now carries the complete production workflow
vocabulary and a distinct observed task-result family. The portable reconstructor
builds a source-accounted interval timeline from controller proposals and their exact
cause records, labels unsupported and contradictory intervals explicitly, enforces
the legal retry/diagnosis lifecycle, and refuses monotonic-time joins across a source
host or clock-domain boundary. Slurm `COMPLETED` remains scheduler evidence only;
only a validated task-result record may corroborate terminal task success.

The canonical timeline codec rejects noncanonical or reason-tampered documents, and
the resolver returns uncertainty rather than assigning an operation to an untrusted
interval. This checkpoint is portable implementation evidence only. Production
qualification still requires the joint lifecycle to emit, preserve, independently
replay, and compatibility-bind a real v0.2 transition stream.

The follow-on atomic workflow-state package now preserves that exact input stream,
timeline, reconstruction identity, and provenance under a closed checksum manifest.
Its verifier independently decodes and replays the source and rejects noncanonical
or symlink input, changed reconstructor identity, semantically incomplete input, and
manifest-consistent derived-result substitution. A dedicated create/verify CLI is
available for production integration. No White Lion qualification is claimed until
the joint lifecycle supplies a real v0.2 stream.

### 2026-10-14: production seven-channel plan admission implemented locally

The production bundle now has a non-pilot admission boundary. It independently
replays the source-bound process-lifecycle, filesystem, network-service,
credential-context, Slurm, Apptainer, and device-accelerator packages, requires each
fixed channel exactly once, rejects plan-to-materialization-source disagreement, and
freezes one canonical UTC-stamped `ambit-common-hpc-sensor-bundle/0.1` plan together
with the seven exact materialization sources and qualification-run identities. This
did not yet establish a platform-qualified seven-channel run: at that checkpoint the
missing usable Slurm binding and pending device cells intentionally prevented White
Lion materialization and runtime qualification.

The next generic layer is also implemented locally. A manifest-last production
compatibility package freezes the admitted plan beside its exact compatibility
manifest, binds platform, normalizer, graph-builder, and optional contract-evaluator
implementations, seals both controls under a complete checksum manifest, and
independently reconstructs every claim before acceptance. Changed qualified binaries,
cross-wired inputs, extra files, and manifest-consistent control substitution fail
closed. The package remained a portable mechanism until the subsequent Slurm and
device admissions allowed the first seven-channel White Lion materialization.

### 2026-10-14: source-bound task-authority package implemented

The portable task-authority foundation now terminates in an atomic, independently
replayable evidence package. It preserves the exact frozen contract, dynamic run
bindings, canonical authority-observation stream, derived classification report,
and the complete verified workflow-state source package. Provenance binds both the
evaluator and workflow reconstructor implementations. A complete outer checksum
manifest covers every nested workflow-state source and manifest entry. Verification
reconstructs the state timeline, resolves each operation in its exact host and clock
domain, reruns classification, and rejects changed implementations, symlink inputs,
cross-run observations, extra files, and manifest-consistent report substitution.
This closes the portable packaging boundary only; production channel adapters, the
six deterministic contract-validation gates, compatibility binding, and White Lion
qualification remain open.

Filesystem and network normalized operations now have a source-bound portable
authority projection boundary. Projection requires complete ordered one-to-one binding
coverage and rechecks the source record, sequence, boot time, observed initiator,
boot ID, TGID, and TID. Exact process identity is retained separately from task
identity. Process-only, ambiguous, and unresolved joins remain explicit unresolved
task observations rather than disappearing or being assigned by proximity. Each
derived observation names its source operation record, and duplicate source use is
rejected. Atomic materialization preserves the exact operation stream and binding
set, binds the projector digest, and independently replays the complete projection
before and after publication. Changed projectors, source-digest disagreement, extra
files, and manifest-consistent observation substitution fail closed.
The existing canonical scheduler, container-launch, and process-execute vocabulary
now shares that package through an explicit source-bound task/clock binding set.
Confirmed bindings require independent supporting record identities; unresolved
task attribution remains null, and operations without exact source-host monotonic
clock evidence are rejected. Qualified Slurm, Apptainer, and process evidence still
must be normalized into these canonical operation records. Platform integration and
the six contract gates remain open.

### 2026-10-14: fresh production Slurm qualification launcher implemented

The missing live-capture bridge is now implemented as an ordinary-user login-side
command rather than a compute-node Ansible action or another pilot harness. It
submits one controlled single-node job with one explicit `srun` step, holds that step
at a private barrier while the existing immutable collector captures live job and
step state, then releases it and captures final accounting and final controller
state. The existing source-verifying reconciler consumes the four fixed-role pairs.
Successful output is atomically renamed only after a clean controlled workload,
consistent reconciliation, complete checksum manifest, and independent package
replay. Pre-terminal failures retain private partial evidence and best-effort cancel
only the submitted job. This is portable implementation evidence; a new White Lion
execution, preservation, and source-bound admission are still required before the
fresh production Slurm claim passes.

The same boundary now has an independent replay CLI and a trusted preservation
playbook. Its source manifest uses the canonical `sha256  ./relative-path` form
required by the generic archive verifier. Preservation replays the complete source,
archives without mutation, binds the source-manifest identity and exact verifier
implementations, and verifies every archived member before atomic publication. The
launcher resolves `/bin/sh` once and passes its canonical regular executable into
the batch script because executable identity checks correctly reject symlink paths.
On White Lion this resolves to `/usr/bin/dash`; other clusters retain their own
explicit canonical shell identity. The first live attempt then retained a safe
partial after step-readiness timeout. Audit found that the launcher used
`sbatch --export=NONE`, which invokes the same site user-environment retrieval that
previously held the device job before execution. The corrected launcher uses
`--export=NIL`, preserving scheduler-owned `SLURM_*` identity without requesting
that site lookup. The retained attempt is failure evidence, not qualification.

Fresh White Lion run `slurm-channel-production-qualification-20261014-003`
subsequently passed on ordinary-user Slurm job `14154`. The controlled workload
completed with exit `0:0`; the launcher observed explicit step component `0`,
independently replayed the complete four-source package, and sealed manifest
`bb172c9ceec6f3718c02c64ec69c9631758aa1910b06721f9af5bab3c0574387`.
This qualifies the fresh narrow Slurm source. Preservation and source-bound common
channel admission remain separate gates and are not implied by this result. The
28-file source then passed independent no-rewrite preservation and archive replay in
`slurm-channel-production-qualification-preservation-20261014-003-v03`, with archive
SHA-256 `795f43f905229247c77ddd1bc73e8987df4d01c0d0ff66760aa8b9e714d44a9b`
and outer-manifest SHA-256
`e79e30f3833b1465f6b45524d670f4bf82e9855c98e688719133a17969818daf`.
Only source-bound common-channel admission remains pending for this source.

### 2026-10-14: trusted seven-channel compatibility launcher implemented

The portable compatibility package now exposes a non-mutating
`--verify-existing` action, and the production deployment boundary invokes it in a
second process after creation. The trusted launcher requires exactly one host, all
seven real source-bound binding directories, explicit UTC/run/platform identity,
one or more digest-bound normalizers, an exact graph builder, and an exact contract
evaluator. It also digest-gates the Python runtime, compatibility/admission controls,
all seven adapters, the relevant schemas/codecs, and any additional declared control
sources. Creation is accepted only when the second replay reports seven channels and
the same run ID, compatibility epoch, and compatibility-manifest digest. This is
portable and deployment implementation evidence only: fresh Slurm admission and the
corrected White Lion CPU-only device cell still intentionally prevent a real complete
seven-channel materialization.

### 2026-10-14: trusted workflow-state package launcher implemented

The source-bound workflow-state package now has a production deployment boundary.
It digest-gates the exact canonical state stream, Python runtime, package CLI,
package/reconstructor implementations, schemas, codecs, and any additional declared
controls. Creation is followed by a separate read-only semantic replay, and
acceptance requires the declared run identity, exact interval count, and matching
canonical timeline digest. The CLI summary now hashes the verified canonical
timeline object rather than reopening its pathname after verification. No White Lion
workflow-state qualification is claimed because the joint production lifecycle has
not yet emitted the required v0.2 stream.

### 2026-10-14: trusted task-authority package launcher implemented

The closed authority evaluation package now has a production deployment boundary.
It digest-gates the frozen contract, dynamic bindings, authority observations,
nested workflow-state manifest, evaluator, reconstructor, Python runtime, package
controls, schemas, and codecs. A second process reconstructs workflow state and
reruns evaluation. Acceptance requires explicit run/task identities, classification
and unsatisfied-required-rule counts, and a matching canonical report digest. The
CLI summary hashes the verified report object rather than reopening its pathname.
This remains portable implementation evidence until qualified production operations,
state, bindings, and deterministic contract cells exist on White Lion.

### 2026-10-14: production process and Apptainer operation normalization implemented

A source-bound normalizer now converts every completely projected exec in a clean
process stream to `process.execute` and adds `container.launch` only for a qualified
Apptainer observation that exactly matches the run, node, worker process/task,
sequence, and untruncated exec path. The executable path remains observed identity;
no content identity is inferred. Its atomic package retains every source byte and
rejects source, implementation, manifest, and derived-operation substitution. A
trusted launcher pins the full interpreter set and requires a matching second-process
replay and explicit operation count. Scheduler operations remain absent by design:
Slurm state does not observe the controller actor or operation clock. Platform
qualification against the joint lifecycle and controller-side scheduler-operation
capture remain open.

### 2026-10-14: controller-side scheduler operation evidence implemented locally

A production-only ordinary-user gateway now records an immutable controller request
before invoking one digest-pinned Slurm command without a shell. Its completed
package binds the exact argument vector, distinct caller and gateway PID/start-tick
identities in one boot clock, decision source, monotonic interval, stdout/stderr
bytes, exit status, command and normalizer identities, and an optional parsable
submission job-ID claim. Both process identities are rechecked before sealing, so
later process evidence has an exact executable-boundary lifetime to corroborate.
Independent
replay recomputes the canonical `scheduler.submit` or `scheduler.query` operation and
rejects manifest-consistent derived substitution. These canonical records are
deliberately single-source: controller, scheduler, and job identities remain
unresolved until process and scheduler-origin evidence independently corroborates
them. Execution/identity failures retain an unsealed request under `.partial`, so an
interrupted attempt cannot disappear or masquerade as clean evidence. Immutable
gateway deployment is now backed by a narrow fixed-member reproducible zipapp build:
the builder performs two byte-for-byte builds, emits a read-only executable plus
normalizer copy, source manifest, and provenance, and refuses destination reuse.
Interrupted-attempt recovery, cross-source binding, and White Lion build/execution
qualification remain open.

### 2026-10-14: first seven-channel production compatibility epoch materialized

All seven White Lion channel bindings now pass source-bound admission: process,
filesystem, network, credential context, Slurm, Apptainer, and the CPU-only
device-applicability result. The digest-gated launcher materialized and independently
replayed `production-compatibility-package-20261014-001` for run
`production-compatibility-20261014-001`. The sealed plan contains exactly seven
channels and identifies compatibility epoch
`compatibility-sha256:6e0b661d5e8a8d78c51ebe6ee9b0890cb539f9b0b17fafd206d9fa5e4059d819`,
manifest SHA-256 `3f1cae3e964021d21130d9f79ba45eb0ec7dc4a67ec0d1f81e8f43e04d68e638`,
and plan SHA-256 `3c18b6e3f6050d354c2b2d4ea3235fbd4407d9b266533e82a732efb21b39e43d`.

This closes the production compatibility-identity gate, not the runtime or experiment
gate. The next critical path is one production lifecycle that executes, preserves,
and independently replays all admitted channels under this epoch, followed by
normalization/graph/state integration and a frozen scientific task contract and
oracle. GPU applicability remains a separate twin-cluster qualification and does not
block CPU-only White Lion execution.

### 2026-10-14: three-channel production runtime qualified and preserved

Run `process-network-filesystem-production-qualification-20261014-002` passed the
first non-pilot runtime integration gate after correcting the validator to the
workload's actual write-once truth-file contract:
`write/create/exclusive/nofollow`, not truncate. Independent validation tied two
process events, five network events, and one filesystem event to the same PID/TGID,
UID/GID, cgroup, node, boot, and kernel with loss-free terminal outcomes.
Preservation then replayed all 61 archived files. The archive SHA-256 is
`bc509259611e3c83b2420d5dc6c095306876f0d7cea2c0adcab12c212384dfed`; the outer
manifest SHA-256 is
`991236093d2bcdf1d1a5a3a7afbead25ae4eef580432bd377560ed23363b86f6`.
Failed run `-001` remains retained evidence of the incorrect validator contract.

The next runtime increment is Slurm/Apptainer-hosted execution that surrounds this
three-channel core with credential-context and CPU-only device applicability
snapshots. Historical qualification packages cannot stand in for those same-run
observations.

### 2026-10-15: production runtime-subject join contract implemented locally

The canonical `ambit.production-runtime-subject/v0.1` record and private write-once
codec now define the strong join required by the next runtime increment. The record
binds one run, Slurm job/step, node/boot, PID/TGID/start ticks, exact cgroup
path/inode, executable digest, and derived process-lifetime identity. It rejects
cross-job steps, unsafe cgroup paths, inconsistent lifetime identities,
noncanonical JSON, symlink-backed reads, and replacement publication. The Linux
observer performs stable procfs reads, reads the cgroup-v2 directory inode, hashes
the opened executable, and rechecks process start ticks after observation. This is a
portable implementation checkpoint only: the record has not yet been emitted by a
joint White Lion Slurm/Apptainer lifecycle, and it cannot upgrade the separate
channel qualification packages into same-run evidence.

The paired `ambit.production-workload-barrier/v0.1` contract is also implemented
with canonical write-once storage and cross-record validation. It binds readiness
and release by run, nonce, exact runtime-subject digest, SIF, canonical argv digest,
compatibility epoch/manifest, and exactly seven ordered channel-precondition
digests. The portable tests reject missing, duplicate, reordered, or substituted
preconditions and reject ready/release interchange.

The static `ambit-production-gate-v01` source and reproducible build entry point now
implement that contract without the pilot protocol. The gate hashes its executable
and SIF, derives the Python-compatible subject and argv digests, publishes one
canonical readiness record, validates the exact seven-channel release, reobserves
the job/step/process/cgroup identity, and uses `execve` without a shell. Focused
portable tests pass; Linux behavior tests cover exact release, changed command,
changed subject, and missing-channel rejection. The source passed strict C11 syntax
checking, but macOS cannot establish the static Linux build or runtime behavior.
White Lion builds `production-gate-wl-20261015-001` and `-002` then produced the
same executable SHA-256
`2b130e818c77e855e5193eed7312e35d69e42b02fafdee0794aa12d5c33b19f4`, and all
nine focused source/native behavior tests passed. This closes the frozen gate binary
and local rejection-behavior checkpoint. It does not qualify a joint
Slurm/Apptainer lifecycle.

The generic trusted release coordinator is now implemented around canonical
`ambit.production-channel-precondition/v0.1` receipts. It requires exactly one
digest-pinned verifier for each frozen channel, binds every receipt to the exact
ready subject and compatibility epoch plus the admitted implementation,
configuration, and qualification evidence, independently rehashes every named live
artifact, publishes all seven receipts once, and rechecks inputs before publishing
the release. Portable tests reject missing verifiers, subject/configuration
substitution, and manifest/command substitution. The immediate remaining runtime
work is the seven channel-specific live verifier adapters, followed by one joint
White Lion Slurm/Apptainer execution, preservation, and recovery campaign.

### 2026-10-15: first three production live-precondition adapters implemented locally

The process-lifecycle, filesystem, and network-service event streams now have
concrete pre-release verifiers for the trusted coordinator. Each adapter binds the
exact ready subject and cgroup to live collectors reobserved by PID, process-start
ticks, and opened-executable SHA-256. It independently validates canonical runtime
provenance and the exact implementation manifest admitted by the compatibility
epoch; the network adapter explicitly maps its three runtime collector roles to the
corresponding admitted implementation roles. The receipt retains the active
observation, provenance, and implementation manifest for the coordinator's second
rehash. Portable tests cover all three positive paths plus dead/reused collector,
scope/provenance substitution, and implementation-manifest substitution rejection.
This is a portable implementation checkpoint only. Credential-context, Slurm,
Apptainer, and device/accelerator live adapters and one complete White Lion
Slurm/Apptainer lifecycle remain required.

### 2026-10-15: credential and device live-precondition adapters implemented locally

The credential-context and device/accelerator channels now have concrete snapshot
verifiers for the same coordinator. Each adapter independently replays every member
of its sealed live capture, binds the capture to the exact ready process or Slurm
job/cgroup subject, and validates the configuration and implementation manifest
admitted by the compatibility epoch. Credential evidence also binds the exact
classification manifest while retaining no secret names or values. Device evidence
binds the raw running-job response, subject lifetime provenance, and auditable
device-candidate classification, and rejects inconsistent allocation/visibility.
The common receipt artifact model now permits a zero-byte artifact so an intentionally
empty stderr file remains covered by both coordinator rehashes. Focused portable
tests pass for both positive paths, empty stderr, and subject substitution. Slurm
and Apptainer are the two remaining live adapters before joint White Lion execution.

### 2026-10-15: production Slurm live-precondition adapter implemented locally

The trusted release coordinator can now collect fresh live-job and explicit
live-step Slurm JSON snapshots after gate readiness, normalize both through the
existing source-verifying path, and require their exact cluster, job, step, running
state, and single-node placement to agree with the production runtime subject. The
adapter binds the admitted Slurm configuration and implementation manifest, pins
and rechecks the `scontrol` executable identity, and retains raw bytes, sidecars,
normalized observations, and active provenance as immutable receipt artifacts.
The coordinator now independently rehashes intentionally empty artifacts as well,
so empty Slurm stderr is covered rather than omitted. Portable regression tests
cover the passing observation, wrong-node rejection, and executable substitution.
Apptainer remains the final live adapter before a joint seven-channel White Lion
execution.

### 2026-10-15: production Apptainer live-precondition adapter implemented locally

All seven production channels now have concrete live-precondition adapters. The
Apptainer adapter independently rehashes the installed runtime and SIF, binds the
trusted launch argv to the same coordination root, run, nonce, cluster, SIF, and
released command as gate readiness, reobserves the exact gate subject, and walks a
stable kernel process ancestry to the launcher's PID/start identity. It rejects a
host-namespace gate, changed SIF, changed command, launcher lifetime substitution,
or incomplete ancestry. The receipt retains the exact launch plan, gate mountinfo,
ancestry, and admitted controls. This is portable implementation evidence; the next
required checkpoint is composition in one trusted launcher followed by joint White
Lion execution, preservation, independent replay, and recovery.

The pure seven-channel composition boundary is also implemented. It accepts typed
activations for exactly three event streams, two snapshots, Slurm, and Apptainer;
requires verifier pins in the frozen `SensorChannel` order; constructs exactly one
concrete verifier per channel; and delegates only that ordered set to the generic
release coordinator. Portable tests reject swapped snapshot channels and reordered
pins. The remaining composition work is the mutating Linux launcher that creates
these activations, owns process handles, shuts channels down, and seals terminal
evidence.

### 2026-10-15: production Apptainer launcher identity boundary implemented locally

The first mutating joint-lifecycle boundary is now explicit. The trusted Linux
launcher validates private coordination storage, independently hashes the installed
Apptainer executable and qualified SIF, starts the frozen `apptainer exec` plus
production-gate argv without a shell, retains the returned process handle, and
captures the exact `/proc` process-start identity before accepting the launch. It
rehashes both external inputs after spawn and publishes a mode-0600 canonical launch
record exactly once. Failure before durable identity terminates only that owned
child. The Apptainer activation now also freezes runtime options and the expected
production-gate path/digest, and the live verifier requires the observed gate
executable to match both gate readiness and that admitted digest. Portable tests
cover exact argv, digest substitution, early exit, and owned-process cleanup. This
does not yet claim a complete lifecycle: collector startup, snapshot capture,
seven-channel release, terminal shutdown/sealing, and White Lion recovery remain.

The next lifecycle boundary is also implemented locally. Existing production
process, filesystem, and network runtimes already own shell-free native collector
handles and return only after readiness. A strict Linux adapter now consumes those
exact live session handles, reobserves every PID/start/executable identity, requires
one run and one cgroup path/inode across all three, and constructs the three typed
event-stream activations in frozen channel and network-role order. It rejects an
exited collector, reordered network handles, a terminal session, evidence outside
the private coordination root, or mixed cgroups. This removes process-name lookup
from the joint launcher design. Snapshot capture, release orchestration, and
terminal shutdown/sealing remain the next implementation boundary.

Credential-context and device/accelerator capture are now connected to the same
pre-release subject locally. The snapshot bridge independently reobserves the gate
PID/start/boot/cgroup identity, atomically materializes and replays the classified
credential package, captures the live Slurm allocation and auditable accelerator
candidates, replays the device package, and reobserves the subject afterward. It
rejects subject disagreement or lifetime change and preserves a successfully sealed
credential package when later device discovery fails. The resulting activations
name only run-relative immutable capture and admitted-control paths. These remain
pre-release facts; the next boundary assembles all seven activations and performs
the release with full cleanup ownership.

That release ownership boundary is now implemented locally. It derives the three
event-stream activations from the exact owned sessions at transaction time, combines
them with both sealed snapshots and the Slurm/Apptainer activations in frozen order,
and delegates to the generic coordinator. Success leaves all lifetimes active for
terminal collection. Any earlier failure attempts network, filesystem, and process
abort in reverse startup order and then terminates only the launcher-owned
Apptainer child, without hiding the original failure if cleanup also fails. Focused
portable tests cover success, coordinator rejection, a terminal-session rejection,
cleanup continuation, and idempotent child termination. Terminal workload wait,
collector finalization, bundle sealing, and White Lion recovery remain next.

### 2026-10-15: production event-stream terminal ownership implemented locally

The release transaction now returns one typed ownership value containing the exact
release, launcher-owned child, and three live collector sessions. A new terminal
owner waits on that child once, binds a canonical
`ambit.production-workload-execution/v0.1` record to the exact release digest, and
keeps nonzero exit, timeout, and wait-observation failure separate from both task
correctness and trace quality. It drains network, filesystem, then process and
materializes every independently recoverable capture package. Collector-stop,
capture-materialization, workload-publication, and owned-child termination failures
are accumulated as explicit trace failure codes without preventing other cleanup or
evidence retention. Fourteen focused portable tests cover success, nonzero exit,
timeout, wait failure, partial collector/capture failure, publication failure, and
release ownership. Slurm, Apptainer, credential, and device terminal composition,
the all-seven package seal, recovery cells, and White Lion execution remain open.

### 2026-10-15: production-native Apptainer terminal capture implemented locally

The terminal owner now materializes the Apptainer channel from the exact production
release transaction rather than from the historical pilot migration. Its atomic
package preserves and independently replays the ready/release chain, workload
execution observation, compatibility manifest, invocation receipt, live ancestry,
mount namespace, launch plan, and every receipt-declared byte. Nonzero exit and
timeout remain collected invocation evidence rather than task correctness;
wait-observation failure produces a failed channel while retaining the available
source. Verification rejects digest substitution, semantic disagreement, extra
files, symlinks, and unsupported entries, and self-verification occurs before the
final directory is published. The joint terminal lifecycle attempts this package
after the three event-stream packages and reports its failure independently. Thirteen
focused portable tests pass for the combined terminal and Apptainer package paths.
Because this source has different artifact identities and semantics from the
pilot-derived binding, White Lion qualification must produce a new source-bound
Apptainer binding and compatibility epoch. Slurm, credential, and device terminal
capture, all-seven sealing, recovery, and joint White Lion qualification remain.

### 2026-10-15: external Slurm terminal handoff implemented locally

The compute-side terminal owner no longer has an architectural temptation to label
its still-running Slurm allocation terminal. It now publishes canonical
`ambit.production-slurm-terminal-handoff/v0.1` only after the workload observation
and recoverable in-allocation captures have been attempted. The handoff binds the
exact run, job/step, runtime subject, workload release, workload execution record,
live Slurm precondition receipt, and compatibility manifest. Materialization
independently replays the release chain and rehashes every live Slurm receipt
artifact. Thirteen focused handoff/terminal tests pass, including changed-artifact,
early-time, noncanonical, overlap, and workload-observation publication failures.
The handoff now also has a read-only replay verifier: it derives the expected record
from the immutable source chain using the published timestamp, rejects either source
or handoff substitution, and never rewrites the observed handoff.
The handoff is not a Slurm channel outcome. A separate trusted observer must wait for
the allocation to become terminal, retain bounded accounting attempts, collect final
accounting/final-job evidence, reconcile all four scheduler sources, and only then
emit the Slurm terminal channel package.

### 2026-10-15: post-allocation Slurm terminal observer implemented locally

The trusted observer now consumes only an independently replayed handoff, copies the
complete source chain, reconstructs and renormalizes the exact live job/step raw
snapshots, and retains every bounded `sacct` attempt. A final accounting observation
is selectable only when all normalized job states are in the closed terminal-state
set. The observer then captures final `scontrol` state, reuses the existing verified
four-source reconciliation, emits the common Slurm outcome without promoting exit
status to task correctness, seals a complete checksum manifest, and independently
replays the package before atomic publication. Exhaustion retains all attempts and a
canonical failure record in the private partial directory. The ordinary-user CLI
and digest-pinned single-host White Lion launcher now require separate replay before
acceptance. This remains portable evidence until the clean, delayed-accounting,
exhaustion, substitution, and final-job-empty cells run on White Lion.
The companion preservation launcher independently replays the observer package,
archives the exact manifest-covered tree, verifies every archived byte through the
generic preservation envelope, and retains source and archive identities separately.

### 2026-10-15: joint production activation ownership implemented locally

The pre-release half of the mutating seven-channel lifecycle is now one explicit
transaction. It launches the digest-pinned Apptainer gate, waits boundedly for the
canonical mode-0600 readiness record while continuously checking the owned child,
and binds that record back to the exact run, nonce, cluster, SIF, and command. It
then activates process, filesystem, and network collectors in declared order and
captures the credential and device snapshots for that same ready subject. Success
returns the exact typed ownership object consumed by the existing release and
terminal stages. Any failure unwinds only the acquired prefix in network,
filesystem, process order and terminates the launcher-owned child, while retaining
the original cause and naming cleanup failures. Portable tests cover success,
partial activation, snapshot failure, cleanup continuation, readiness timeout,
early child exit, and identity substitution.

The native runtime constructor is now connected beneath that transaction. It derives
the real cgroup-v2 directory from the ready subject, rejects a mismatched run,
cluster, unsafe cgroup, or non-private evidence parent, and constructs the exact
qualified process and filesystem operating points plus the three-component network
runtime. Before network activation it reobserves the complete ready process lifetime,
credentials, comm, network namespace, cgroup identity, boot identity, runtime
identity, and BTF identity. Its ordinary path uses the existing shell-free Linux
collector backends; tests inject substitutes only to inspect exact configuration
construction. The trusted DNS listener, full CLI/playbook, joint White Lion
execution, and recovery qualification remain open; this checkpoint alone is not a
platform-qualified lifecycle.

### 2026-10-15: bounded production network qualification service implemented locally

The joint lifecycle now has a narrow owner for the two network peers required by its
deterministic qualification workload. It binds only IPv4 loopback on kernel-assigned
ports, exposes those ports before gated launch, accepts exactly the frozen DNS query
and one TCP connection, and returns terminal counts and query/response digests.
That terminal truth now has the canonical
`ambit.production-network-qualification-service/v0.1` schema and private,
create-only, no-follow JSON storage, so replay can bind the exact loopback endpoints,
counts, and exchange digests instead of trusting in-memory service state.
Unexpected DNS bytes, service timeout, incomplete response, and absent terminal
truth fail closed. Abort is idempotent and reclaims both sockets and the worker. This
is trusted qualification infrastructure, not measured-controller behavior and not a
general resolver. Portable tests cover clean completion, unexpected input, bounded
timeout, repeated cleanup, and invalid configuration. Joint CLI/playbook wiring and
White Lion qualification remain open.

The paired static production workload is also implemented without the earlier
qualification binary's private ready/release pipes. The production gate is its only
release authority. Once executed, it derives its own cgroup-v2 kernel identity from
the opened cgroup2 handle, records its network namespace and socket cookies, performs
the exact DNS, TCP connect, and shutdown operations, then writes the existing
canonical network workload truth through create-only, no-follow storage. A separate
strict static Linux builder records source and executable digests. Source-contract
tests pass locally; byte-reproducible Linux builds and White Lion execution remain
required before this is a platform claim.

### 2026-10-15: joint production qualification transaction wired locally

The bounded peer service is now owned by the same transaction as the native
seven-channel activation, exact release, and terminal collection. Kernel-assigned
DNS and TCP ports are injected into both the sole gate command and the network
runtime; release receives that identical argv. The transferred ownership retains
the complete canonical gate-ready record, and release is revalidated against it
before ownership can reach the terminal stage. After terminal collection, the
transaction seals canonical peer-service truth and independently requires the
workload PID, TGID, cgroup, ports, and DNS byte counts to agree with the ready subject
and peer result. It also pins and rehashes the workload before and after execution.
Activation or release failure aborts the peer service; terminal failure still
attempts peer finalization and publication. Portable positive and failure-path tests
pass. The digest-pinned CLI/playbook, all-channel package seal, recovery cells, and
White Lion run remain open, so this does not yet establish platform qualification.

### 2026-10-15: production barrier privilege boundary split locally

The joint qualification no longer asks the measured Apptainer child to share its
root-owned evidence directory. The local CLI now requires distinct trusted and
exchange roots, creates trusted evidence as root, assigns only the exchange and its
qualification subdirectory to the declared execution UID/GID, and launches the
Apptainer gate after an explicit UID/GID drop with the exchange as both its working
directory and sole barrier bind. Gate readiness is read through a stable no-follow
descriptor, checked for exact execution ownership, and retained canonically under
trusted evidence. The coordinator seals release under trusted evidence and then
publishes byte-identical mode-0600 release bytes into the still-pinned exchange using
an atomic no-replace link. Root overlap, unsafe ownership or modes, directory
replacement, and a pre-existing exchange release fail closed. The live Slurm adapter
also now requires the ready cgroup to name the same adjacent White Lion job and step
reported by the fresh scheduler observations. Forty-five focused tests pass. The
complete portable suite reports 2,573 passing and 56 skipped tests in the restricted
Codex sandbox; its only four failures are the already-passing loopback service tests,
which that sandbox rejects at socket bind with `EPERM`. A digest-pinned White Lion
launcher and real joint run remain required before any platform claim.

The coordinator is packaged as one fixed-member executable containing the complete
active `src/ambit` Python package. Two independent builds must be byte-identical
before publication. The White Lion launcher pins that executable, Python, `srun`,
`scontrol`, Apptainer, SIF, production gate, cgroup probe, workload, compatibility
manifest, every channel control, and every native runtime artifact. An ordinary-user
holder owns the allocation; the trusted coordinator enters it through one explicit
overlapping root Slurm step, then drops only the gate/Apptainer child to the declared
user UID/GID. The holder is released even after coordinator failure so an allocation
cannot be leaked. These launcher mechanics remain locally tested until their first
White Lion execution.

### 2026-10-15: White Lion rejected nonportable `srun --uid`

The first digest-pinned seven-channel launcher attempt stopped before the
coordinator ran because White Lion Slurm 25.05.3 does not recognize
`srun --uid=0`. The ordinary-user allocation holder was released by the trusted
playbook, so that run remains terminal and is not reusable. The launcher now relies
on the root Ansible task's inherited step identity and omits `--uid`; privilege is
still dropped only for the Apptainer/gate child inside the coordinator. A portable
regression test rejects reintroduction of any `--uid` argument.

The follow-up run proved that merely omitting `--uid` is insufficient: Slurm also
refuses a root-owned `srun` client access to the ordinary user's allocation. The
launcher therefore now uses a split bridge. The ordinary-user batch holder creates
and retains an exact step and publishes a canonical live identity. Before evidence
creation, the root coordinator verifies that record against procfs and the host boot
identity, joins the holder's exact cgroup through `cgroup.procs`, and reobserves its
own membership. This preserves root-only collector authority without giving the
measured HPC identity sudo or weakening the job/step binding.

### 2026-10-15: Event-stream packages gain independent semantic replay

The production process-lifecycle, filesystem, and network-service package
materializers now finish by invoking read-only package verifiers. These verifiers
require the exact closed member set, replay both outer and nested native manifests,
validate runtime provenance, reconstruct canonical streams from the native evidence,
and recompute the common outcome and finalization report. Regression tests rewrite a
derived outcome and consistently update its outer manifest; replay still rejects the
package. This closes a semantic substitution gap before the immutable all-seven
bundle is sealed without expanding any platform qualification claim.

### 2026-10-15: seven-channel launcher parent and terminal join hardened

The next White Lion attempt reached the coordinator but failed before evidence
creation because `/var/lib/ambit/production/evidence` had not been provisioned.
The trusted playbook now creates and then independently checks the fixed
root-owned, mode-0700 production/evidence parents before requiring an unused
per-run destination. The coordinator still owns creation of the exact per-run root;
the playbook cannot silently reuse it. A portable terminal assembler now also
requires one valid ready/release chain, the exact compatibility manifest digest and
epoch, the exact plan-to-channel mappings, one admitted cluster/node/boot identity,
and exactly one common terminal outcome per channel before issuing a bundle
qualification. This is local fail-closed implementation evidence; a fresh White
Lion job is required because the failed attempt correctly released its holder.

The corresponding standalone package boundary is now implemented locally. It
copies the four lifecycle controls and all seven channel packages without following
links, verifies every source both before and after copying, emits the canonical
bundle outcome and qualification, seals a closed checksum manifest, and replays the
entire staged package before atomic publication. Native channel replay remains the
semantic authority, so changing a source and recomputing the outer manifest still
fails. Twenty-one focused terminal/package/CLI tests pass. White Lion evidence and
an external terminal Slurm observer remain required before this package can make a
platform claim.

The first run after provisioning the trusted parent reached the owned activation
transaction and failed closed before release. Its retained stderr proved that the
build-tree gate pathname had disappeared before Apptainer could execute it. The
trusted playbook now copies the already digest-verified gate into the unique per-run
submission directory, independently verifies that private staged executable, and
passes only that staged pathname to the coordinator. The launcher itself now hashes
the gate before and after process creation just as it already did for Apptainer and
the SIF. The transaction also emits the precise underlying exception as one bounded,
single-line diagnostic instead of hiding it behind a generic activation/release
message. This closes the observed deployment race locally; job 14160 remains failed
evidence and a fresh White Lion allocation is still required.

### 2026-10-15: trusted standalone seven-channel packaging launcher implemented

The immutable seven-channel package now has a trusted White Lion launcher boundary.
The playbook admits only the exact trusted run root, compatibility controls,
post-allocation Slurm observer package, and digest-pinned coordinator zipapp. It
freezes the channel-to-source mapping, refuses an existing destination or retained
matching staging tree, executes from `/` without importing the mutable checkout,
and semantically replays the atomically published package in a second process. A
zipapp regression test proves that the packaging CLI is available from the pinned
artifact outside the repository. This is local implementation evidence only: the
fresh joint run, terminal observer, packaging execution, and preservation must all
pass on White Lion before the package is platform-qualified.

The matching preservation launcher replays that source package before archive
creation, binds its sealed manifest and the pinned runtime identity into canonical
preservation provenance, verifies every archived byte, and publishes through a new
staging directory. Its generic archive replay CLI is also proven available from the
fixed coordinator zipapp without importing the checkout.

### 2026-10-15: derived-decision runtime identity closed

Workflow-state reconstruction, task-authority evaluation, and experiment-readiness
packaging no longer accept a caller-selected source file as proof of code that may
not have executed. Each package compares the declared interpreter bytes with the
source resolved by Python's active module loader during both creation and replay.
Their trusted launchers now digest-pin the production coordinator zipapp, execute
from `/`, and import only through that artifact; the fixed zipapp regression also
executes all three package CLIs outside the checkout. This is portable fail-closed
implementation evidence. Production state emission, authority projection, and
White Lion replay remain required before their platform-readiness gates can pass.

### 2026-10-15: seven-channel qualification task oracle closed

The joint production qualification transaction no longer permits clean service
truth and sensor finalization to mask a failed qualification command. Success now
also requires the trusted release-bound workload observation to be `exited` with
exit code zero and the terminal owner to report no channel failure. A nonzero exit
retains the terminal, service, and workload evidence on the raised qualification
error. This rule is specific to the frozen deterministic qualification workload;
it does not collapse general scientific task correctness into process exit status.
The focused transaction and terminal suite passes fifteen tests locally. A fresh
White Lion run with the updated immutable coordinator remains required.

### 2026-10-15: production workflow-state source integrated locally

The joint seven-channel coordinator now records its production workflow decisions
and their independent support in one append-only source journal. The source binds
the controller to both its observed boot/PID/start-ticks lifetime and the immutable
coordinator digest; records the Slurm running observation, workload process start
and exit, and validated task result separately from controller proposals; derives a
record-ID-ordered canonical state stream; and seals metadata and checksums only after
terminal task success. Replay reconstructs the complete six-interval qualification
timeline and rejects sequence, clock, controller, record-ID, canonical-stream, and
terminal-corroboration substitutions. Interrupted activation and nonzero workload
exit retain a non-reusable `.partial` journal and cannot issue terminal success.
The immutable zipapp and White Lion launcher now carry and digest-bind the emitter.
This is local production-candidate evidence; a fresh White Lion run and downstream
workflow-state package replay are still required for platform qualification.
The downstream trusted launcher now independently replays that complete source,
requires its controller identity to match the pinned coordinator zipapp, and passes
the expected canonical-stream digest into materialization for a read-time check.
This closes the verification-to-read substitution gap before White Lion execution.

### 2026-10-15: production authority-observation assembly implemented locally

Canonical, filesystem, and network authority projections now enter evaluation only
through one manifest-last assembly boundary. The assembler snapshots and nests all
three complete projection packages, independently replays each projection, requires
their run, contract-task, and task-vertex identities to agree, and rejects duplicate
observation or source-operation identities across channels. It derives the merged
canonical stream and binds both the projector and assembler modules actually loaded
from the pinned production runtime. A trusted Ansible launcher performs creation and
second-process replay from `/` with exact source-manifest and implementation digests.
Each upstream projection now has the same trusted-launcher boundary: it pins the
operation stream and binding set and repeats those digest checks inside the
materializer's stable reads before independent replay.
The downstream evaluator now checks the merged stream digest during its own stable
read and carries the assembly-manifest digest in replayed evaluation provenance,
closing the inspection-to-evaluation substitution boundary.
This is portable implementation evidence; White Lion projection, assembly, and task-
authority campaign qualification remain required.

### 2026-10-15: Slurm holder mismatch diagnostics remain fail closed

The production Slurm-step bridge still rejects a holder whose run or job identity
differs from the qualification request before joining its cgroup. The rejection now
records both expected and observed run/job identifiers. This makes consumed or
mispaired White Lion attempts directly diagnosable without accepting a weaker join
or changing the one-attempt/no-reuse lifecycle.

### 2026-10-15: production operation-normalization input boundary hardened

The process/Apptainer operation package now repeats the declared source digests on
the bytes obtained by its own stable reads and requires the declared normalizer to
equal the implementation loaded by Python. Its trusted launcher executes creation
and independent replay from the pinned production zipapp outside the repository
tree. This closes the launcher-inspection-to-normalization substitution window; the
change remains portable evidence until exercised on the joint White Lion package.

### 2026-10-15: production authority-operation binding boundary implemented locally

The normalized process/Apptainer operation stream can now be bound to its exact
strong task/process projection without caller-authored attribution. Confirmation
requires the operation's projection reference, source sequence, process identity,
confirmed multi-source status, and confirmed projection endpoint to agree; every
other operation remains explicitly unresolved. Confirmed bindings name separately
materialized content-addressed support records. The atomic source-bound package
preserves both source streams, binding and support sets, provenance, and a closed
manifest, and rejects source-digest mismatch, symlinks, reuse, wrong loaded binder,
and manifest-consistent derived-output substitution. Its trusted launcher replays
the upstream normalization package first and then creates and independently replays
the binding package from the pinned production zipapp. This completes the portable
normalization-to-binding handoff; White Lion qualification from a successful joint
seven-channel lifecycle remains required.

### 2026-10-15: controller scheduler gateway qualification launcher implemented

The production controller scheduler gateway now has a trusted, ordinary-user White
Lion qualification boundary. The launcher pins the interpreter, fixed gateway,
copied normalizer, complete runtime source manifest, and `scontrol`; refuses final
or retained partial path reuse; executes one real read-only live-job query; and then
replays the sealed package independently. Its semantic gate also proves that the
single-source controller and Slurm-job identities remain unresolved rather than
being promoted from command intent. Portable launcher tests pass. A fresh White Lion
execution is still required, and this cell intentionally does not replace the later
cross-source controller/process/task/clock and scheduler-origin binding.

### 2026-10-15: interrupted controller gateway attempts recover without resume

The production controller scheduler gateway now has a separate fail-closed recovery
boundary for retained `.partial` attempts. Recovery recognizes only the exact
durable prefixes of the gateway write sequence, copies the source bytes without
renaming, deleting, or continuing the original attempt, and seals a new replayable
package. Any prefix short of a complete independently replayable source yields an
`unknown` attempted scheduler operation; only `sealed-unpublished` retains the
observed command outcome. The trusted launcher runs as the ordinary execution
identity, requires a private source owned by the declared UID/GID, pins the immutable
runtime, asserts the expected phase, and independently replays the result. Portable
schema, codec, service, CLI, zipapp, launcher, tamper, and public-API tests pass.
White Lion recovery execution remains required before this is a platform claim.

### 2026-10-15: controller scheduler cross-source binding implemented locally

Controller scheduler operations now have a separate source-bound binder that joins
the gateway claim only to an exact strong controller task/process projection and an
independently produced Slurm reconciliation. Confirmation requires one run, boot
clock, controller PID/start-tick lifetime, confirmed process-to-task membership,
cluster, and job. The atomic package copies the gateway manifest and the Slurm
reconciliation report alongside their payloads, checks both internal bindings,
replays the derived operation, derives the standard authority binding/support sets,
and rejects manifest-consistent substitution. The scheduler operation now feeds the
existing canonical authority projector without a special attribution path. The trusted
launcher pins and replays every source and runtime before ownership transfer.
Portable focused tests pass; White Lion execution remains required before this is a
platform qualification claim.

### 2026-10-15: task-authority evaluation embeds its complete assembly source

Task-authority package provenance is now `v0.3`. The package no longer accepts a
standalone merged observation pathname plus an otherwise unverifiable source-manifest
claim. Creation accepts the complete authority-observation assembly, independently
replays all three nested projections and the assembly with the pinned projector and
assembler, snapshots every source byte, and requires both the assembly-manifest and
merged-stream digests to match their launcher declarations. Its outer manifest covers
the complete nested assembly and workflow-state packages. Verification repeats both
semantic replays, requires the root observation stream to be byte-identical to the
derived nested stream, derives evaluation provenance from the packaged assembly
manifest, and then reconstructs state and reruns classification. Manifest-consistent
substitution of a nested merged stream is rejected. Portable package, CLI, launcher,
tamper, and public-API tests pass; White Lion projection, assembly, and evaluation
qualification remain required.

### 2026-10-15: canonical R/G/A/E/U derivation core implemented

The first production authority-measurement layer now materializes the research sets
instead of leaving them as prose definitions. Concrete authority units bind workflow
stage, operation, resource type, initiator, and resource identity. The evaluator
expands `R` only from exact contract selectors and dynamic bindings, derives `A` and
`E` only from replayed observations resolved in the matching host/clock timeline,
and accepts `G` only with deterministic-mechanism record support. Incomplete
reachability is retained as a lower bound and cannot produce missing-authority or
environmental-overgrant complements. Missing bindings and unresolved observations
remain explicit and make the result unqualified. `U` remains independently evidenced
with task result, progress, output validation, and integer costs. Canonical codecs
reject unknown fields, noncanonical bytes, and false set relations. Focused schema,
derivation, codec, and public-API tests pass. Compatibility admission, task-oracle
materialization, and White Lion qualification remain required.

### 2026-10-15: atomic R/G/A/E/U measurement package implemented

The write-once measurement package contains the canonical reachability input,
utility input, derived measurement, provenance, and full nested v0.3 task-authority
package. Verification independently replays the nested workflow and observation
assembly, recomputes task authority, binds the loaded measurement implementation,
and then recomputes all `R/G/A/E/U` sets and relations. Manifest-consistent
substitution tests cover both the final measurement and nested authority report,
along with digest, implementation, path-safety, CLI, and trusted-launcher failures.
The White Lion launcher pins exact runtime and source digests plus expected run,
task, coverage, qualification, and set cardinalities. This is a portable
implementation checkpoint, not yet a White Lion qualification claim.

### 2026-10-19: AF_NETLINK joint-lifecycle completeness gap represented locally

The retained seven-channel White Lion run
`production-seven-channel-qualification-20261019-001` exposed 35 scoped
`AF_NETLINK` operations that the generic v0.3 transfer collector rejected as an
unsupported family. The endpoint schema, binary codec, eBPF producer, and strict
collector now represent raw and datagram Netlink sockets using the canonical
network-byte-order `(protocol, port ID, multicast-groups)` tuple. Portable tests
cover the new representation and malformed shapes. This is not a qualification
claim: a dedicated Netlink calibration, evidence preservation, source binding, and
a loss-free joint seven-channel run remain required.

### 2026-10-19: message-style transfer joins implemented locally

The next retained joint run no longer reported unsupported Netlink families, but it
showed that the generic transfer producer joined only `sendto`/`recvfrom` while the
scoped workload also exercised `sendmsg`/`recvmsg`. The producer now correlates all
four syscall forms, reads `recvmsg`'s returned peer length from the user `msghdr`,
and rejects a changed peer-buffer pointer. Security-hook detail is associated only
with an existing pending transfer. This is not a qualification claim: a fresh
platform build, deterministic calibration, preservation, binding, and loss-free
joint run are still required.

The message-style hooks raised the combined lifecycle object's attachment count
from sixteen to twenty. The collector now has an explicit bounded 32-link owner
array; the prior 16-link bound stopped activation before readiness and was retained
as non-qualifying evidence. Exceeding the new bound still fails closed.

### 2026-10-19: joint transfer candidate accounting corrected locally

Run `production-seven-channel-qualification-20261019-003` retained a second,
more precise loss ledger: no socket detail capture failed, but nine transfer and
seven connect/shutdown syscall candidates never reached a socket-security hook, and
32 peerless transfers lacked state because the transfer object has independent BPF
maps. Candidate syscalls are now counted only after a socket hook verifies them;
real socket capture failures remain explicit terminal failures. The transfer object
also maintains its own verified successful-connect state solely to resolve later
peerless transfers, without emitting duplicate connect records. This is local
implementation evidence only. A fresh reproducible build, clean/lifecycle network
qualification, preservation/binding, compatibility epoch, and loss-free joint run
remain required before any platform qualification claim.

### 2026-10-19: AF_UNIX socketpair correlation gap corrected locally

The subsequent retained joint run
`production-seven-channel-qualification-20261019-004` had no unsupported-family,
detail-capture, entry-capture, or map-update failures, but it retained 27 transfer
and seven shutdown peer-resolution losses. The ledger identified connected
unnamed Unix `socketpair(2)` descriptors, which do not issue `connect(2)` and thus
were absent from each object's verified-connected map. The producer now admits
socketpair state only after the LSM hook verifies two `AF_UNIX` sockets and after
syscall exit reads both installed descriptors. Failed receives reuse that verified
state only; unverified peers remain explicit loss. This is local implementation
evidence, not a White Lion qualification claim. A fresh build, clean and lifecycle
network qualification, preservation/binding, compatibility admission, and a
loss-free seven-channel run remain required.

### 2026-10-19: inherited AF_UNIX peer resolution corrected locally

The next retained joint run showed that the relevant socketpairs were created by
the launcher before the measured workload entered the scoped cgroup. Their creation
was therefore correctly absent from the sensor stream, and the socketpair state map
could not resolve later in-scope transfers or shutdowns. The producer now resolves
an inherited `AF_UNIX` peer at the in-scope socket-security hook from the kernel
socket's peer and Unix address, preserving pathname, abstract, and unnamed forms.
No out-of-scope creation is claimed. Unresolvable peers remain explicit terminal
loss. This is local implementation evidence only; fresh platform build,
qualification, preservation/binding, compatibility admission, and a loss-free
joint run remain required.

### 2026-10-19: inherited connected-peer and candidate accounting corrected locally

Retained seven-channel run
`production-seven-channel-qualification-20261019-006` completed its workload and
produced clean process, filesystem, and DNS evidence, but correctly failed the
network terminal. The transfer producer observed 89 hook-verified operations and
retained 41 peer-resolution losses: 27 missing connected-state joins and 14 failed
userspace peer reads. The connect/shutdown producer emitted all 34 hook-verified
operations but also misclassified seven syscall exits that had never reached a
socket hook as join loss.

The producer now derives inherited connected peers at the in-scope security hook
for IPv4, IPv6, Unix, and Netlink. IP and Netlink fallback require explicit kernel
connected state; Netlink preserves the frozen protocol/port-ID/group tuple. A
failed userspace peer read may reuse only an already verified kernel endpoint.
Exit accounting now records a missing-pending join only when surviving socket-hook
detail proves the operation. Connect argument-capture failures are held as candidate
state and become loss only when the socket hook verifies the operation; candidates
that never reach it no longer inflate `pending_update_failures`. Unresolved peers
and real capture failures remain loss. Focused portable regressions pass. This is
not a platform qualification claim; a fresh reproducible build and the full
clean/lifecycle preservation, binding, compatibility, and joint-run sequence remain
required.

### 2026-10-19: peer-optional receives and connect hook recovery corrected locally

The newly admitted network build passed clean and lifecycle qualification,
preservation, source binding, and compatibility materialization, but retained joint
run `production-seven-channel-qualification-20261019-007` still failed closed. It
reduced transfer loss from 41 to 10 and eliminated false shutdown joins. The ten
remaining transfer misses were receives for which no connected peer and no returned
source-address buffer existed. Those operations are complete observations with an
explicitly absent remote endpoint, not incomplete captures. Raw, semantic,
canonical, and graph validation now permit that absence only for `receive`; a
requested peer buffer that cannot be read or parsed remains measured loss.

The same run retained seven hook-verified connect attempts whose syscall-entry
userspace address capture failed. `security_socket_connect` already receives the
kernel-copied address, so the producer now decodes that address at the hook and
clears the deferred entry failure only on success. Connect, accept, send, and
shutdown still require remote endpoints. Focused portable regressions pass. These
changes are not platform-qualified until a fresh reproducible build and the full
clean/lifecycle preservation, binding, compatibility, and loss-free joint sequence
pass on White Lion.

The first follow-up build reached White Lion as failed clean run
`network-channel-production-qualification-20261019-012`. Its connect/shutdown
object failed readiness because Linux 5.15 would not accept the signed LSM address
length as the variable size of `bpf_probe_read_kernel`. The recovery helper now
copies the fixed 110-byte sockaddr scratch maximum from the kernel-owned hook
argument and retains the separately range-checked logical length for endpoint
decoding. This is a verifier-compatibility correction, not evidence that the
producer has passed the platform gate.

### 2026-10-20: compute-node BTF header preparation automated locally

The verifier follow-up exposed an operational dependency on an interactive-shell
`AMBIT_VMLINUX_H` value and a login-host `build/vmlinux.h` that was no longer
present. The login node has the live kernel BTF but no `bpftool`; redirecting a
failed command also left a zero-byte file at the expected build path. A narrow
Ansible preparation boundary now runs the pinned tool on exactly
`white-lion-node3`, verifies the generated header against an independently supplied
SHA-256 before publication, refuses replacement, and publishes only a read-only
regular NFS file owned by the build user. This is reproducible build-input plumbing,
not a new platform qualification claim.

The bounded seven-channel diagnostics launcher now also fixes its Ansible limit to
exactly `white-lion-node3`. Previously its default inherited the general compute
group, so the diagnostic playbook correctly rejected an otherwise valid request as
ambiguous before reading retained evidence. The playbook's one-host assertion
remains an independent fail-closed check.

### 2026-10-20: joint receive validation and bounded sockaddr recovery corrected locally

The corrected network build passed reproducibility, clean qualification
`network-channel-production-qualification-20261020-001`, clean preservation, the
four-cell lifecycle campaign and preservation, source binding, and a fresh
seven-channel compatibility package. Retained joint run
`production-seven-channel-qualification-20261020-001` failed closed with two exact
signals. Transfer capture submitted seven loss-free kernel records, but userspace
rejected one operation-6 record whose local and remote endpoint tuples were both
absent. Connect/shutdown retained seven entry-capture failures because recovery
still attempted an unconditional 110-byte kernel read.

The strict C validator now permits an absent remote endpoint only for `receive`,
matching the already-frozen raw, semantic, canonical, and graph rule. Kernel hook
recovery now reads the two-byte family first, uses exact fixed family extents, and
copies variable Unix abstract bytes through bounded fixed-size helper calls. This
changes neither the v0.3 binary layout nor the canonical schema. Focused portable
regressions pass; the change remains unqualified until a fresh complete White Lion
sequence and loss-free seven-channel run pass.

### 2026-10-20: userspace sockaddr entry reads bounded locally

The replacement clean/lifecycle qualification, both preservation packages,
network binding `network-channel-binding-20261020-002`, and compatibility package
`production-compatibility-package-20261020-002` passed. Retained joint run
`production-seven-channel-qualification-20261020-002` proved the prior receive fix:
the lifecycle-transfer terminal was clean with 82 kernel, ring, userspace, and
written records and no rejected ABI record. The sole remaining network failure was
seven connect entry-capture failures. The syscall-entry decoder was still probing
the full 110-byte scratch capacity for shorter valid user sockaddrs, so a readable
address near a memory boundary could be rejected even though its declared family
extent was available. The decoder now reads the family first and only the exact
IPv4, IPv6, Netlink, or bounded Unix extent. A source regression forbids the former
maximum-size user probe. The change remains local until a fresh reproducible build
and complete loss-free White Lion sequence pass.

### 2026-10-20: verified-connect family diagnosis retained locally

Retained joint rerun `production-seven-channel-qualification-20261020-003` made the
lifecycle-transfer terminal clean at 89 records, proving the family-sized userspace
reads recovered seven previously absent transfer observations. Connect/shutdown
nevertheless retained seven verified connect entry failures. Rather than weakening
the connect endpoint invariant, the security hook now records the sockaddr family
in a separate bounded recovery-failure ledger when canonical endpoint recovery
fails; genuinely unsupported values also enter the existing unsupported-family
ledger. The loss remains terminal. A diagnostic real-platform rerun must identify
the family before AMBIT changes its endpoint or operation vocabulary.

Retained diagnostic run `production-seven-channel-qualification-20261020-005`
reported family 2 (`AF_INET`) for all seven failures. That excludes the unsupported
family hypothesis but does not distinguish an insufficient or oversized logical
length from a failed fixed 16-byte body read. The bounded recovery ledger now also
reports the exact hook length while preserving the same terminal loss. A fresh
diagnostic build and rerun must resolve that remaining ambiguity before changing
decoder behavior.

Retained diagnostic run `production-seven-channel-qualification-20261020-006`
resolved the ambiguity: all seven failures were `AF_INET` with hook length 128.
The shared decoder applied its 110-byte Unix scratch-capacity ceiling before the
fixed 16-byte IPv4 branch. The ceiling now applies only after dispatch reaches the
variable-length Unix branch. IPv4, IPv6, and Netlink retain their minimum lengths
and exact fixed reads while accepting a larger logical sockaddr length. This local
correction requires a fresh reproducible build and complete White Lion sequence.

That sequence passed clean and lifecycle qualification, both preservation gates,
network binding `network-channel-binding-20261020-007`, and compatibility package
`production-compatibility-package-20261020-007`. Retained joint run
`production-seven-channel-qualification-20261020-007` proved the network correction:
connect/shutdown was clean at 41 records, lifecycle-transfer was clean at 89, DNS
was clean at one, and the sealed network package contained 131 records with zero
loss. Workload execution also exited zero. A later terminal materializer still
failed, but its exception text was collapsed into the generic `terminal` label.
Terminal finalization and the outer coordinator now propagate whitespace-normalized,
512-character-bounded cause text through trusted-launcher stderr while preserving
the existing failure-code tuple and retained evidence semantics.

Retained rerun `production-seven-channel-qualification-20261020-008` used those
bounded details to identify the remaining integration defect: the terminal owner
passed four positional arguments into both the keyword-only production Apptainer
materializer and keyword-only Slurm terminal-handoff materializer. The owner now
names every existing input explicitly, and its regression doubles enforce the same
keyword-only contract. The failed run remains retained and does not qualify the
change; a fresh compatibility package, coordinator build, and joint run are still
required.

Joint run `production-seven-channel-qualification-20261020-009` then passed with
workload exit zero and a sealed workflow-state source. External Slurm observer
preflight safely stopped before mutation because its playbook default named the
older portable fixture `terminal/slurm-terminal-handoff.json`, while the production
coordinator writes `terminal/slurm-handoff`. The launcher now names that canonical
source. The successful joint run still requires external Slurm replay, common-bundle
sealing, and preservation before it closes the production gate.

The corrected external observer then passed in one accounting attempt with a
consistent reconciliation and independent replay. Its first preservation attempt
retained a `.partial` package because the generic verifier imposed its envelope
ordering on the producer-owned source manifest. Preservation now accepts the
source's deterministic native ordering while retaining strict syntax, unique safe
paths, complete archive coverage, and exact checksums; the outer preservation
manifest remains ordered. Neither the verified source nor the failed `.partial`
package is modified or reused.

The fresh Slurm preservation then passed with all 40 archived source files. Common
bundle assembly for `production-seven-channel-qualification-20261020-009` exposed
the next immutable-plan mismatch: the compatibility adapter declared the older
pilot-migration Apptainer artifacts, while the production terminal correctly
reported its distinct release, receipt, ancestry, mount, launch, workload,
provenance, and outcome artifacts. The adapter now declares the production-native
set. Run `-009`, its compatibility epoch, and its retained bundle staging remain
unchanged; validation requires a fresh compatibility package and joint run.

### 2026-10-20: clean seven-channel production bundle qualified and preserved

Compatibility package `production-compatibility-package-20261020-011` admitted the
production-native Apptainer artifact set with manifest SHA-256
`99d552e8e50afed40f4f1ac69a39e950e5af5997ccb13cbc764fbc47e185aa24`.
The replacement coordinator was byte-reproducible with zipapp SHA-256
`4db83491138b1023a5db50e574ed433bd7a04220ceca84512dabfa0953bcaee2`.
Joint run `production-seven-channel-qualification-20261020-011`, job `14209`, then
exited zero and passed with release SHA-256
`d19b59f2c1a68961b42c098c5f16c007b762524895b81b07d20ef096d228d250`
and workflow-state manifest SHA-256
`daa623eecc863836003025326538352ba03bb4ea83b96e96619fcd9035946566`.

The external Slurm observer reached a consistent terminal reconciliation in one
accounting attempt and independently replayed manifest
`c8c988c0bf0238488fa6f6af8f29fd6fff94153ea329c999c08098cb376811bf`.
Its 41-file preservation passed with archive SHA-256
`8a913bdadeaf47110c9575dc8ac912d2c171321d33e5e1d495ad556d69f7d406`.
The common seven-channel package then sealed and independently replayed as qualified
with manifest SHA-256
`36aca2fb9598584c25fa631a2f1a70eaedf932a8db41c2bdfe3126f15497a5e7`.
Its 107-file preservation passed with archive SHA-256
`040663151f2f13de207424960d699be8736095da3e2bd1d5b340f05a05c27108`
and preservation-manifest SHA-256
`2c1ba7b82786e854c2f3f28508d36f8e0cf19827ba2b2a259973148d65474aa4`.
This closes the clean White Lion joint-lifecycle and common-bundle gate for the
admitted epoch. Negative delayed/exhausted-accounting, substitution, and recovery
cells remain separate gates and this result is not by itself an experiment-ready
decision.

### 2026-10-20: clean workflow timeline qualified; runtime identity gap implemented locally

The sealed workflow-state source from joint run
`production-seven-channel-qualification-20261020-011` independently produced
`production-workflow-state-package-20261020-011`. Both creation and replay passed
with ten source records, six derived intervals, and timeline SHA-256
`aab46a4da982975062e20d13b633486efbed35e031c0494b39e524e1877b70e8`.

Inspection of the independently preserved 107-file common bundle then established
that it contains the exact process stream and production-native Apptainer capture,
but no derived task/process projection or invocation observation. A new source-bound
runtime-identity package is implemented locally to close that boundary without
borrowing pilot evidence. It replays and snapshots both same-run channel packages,
anchors the production gate lifetime, reconstructs task/process ancestry, requires
one confirmed released-command exec, and emits replayable projection and invocation
artifacts. The production source is admitted only by the new
`ambit.apptainer-invocation-observation/v0.2`; v0.1 remains immutable and pilot-only.
Portable tests and White Lion execution then passed. Reproducible runtime zipapp
`a25599a6…` independently derived and replayed package
`production-runtime-identity-package-20261020-011` with ten projected exec
observations, one production invocation, and manifest `871b885b…`. A dedicated
trusted preservation launcher now replays that package before archiving, binds its
source manifest and derivation implementation, canonicalizes only the archive root
to the production run ID, and applies the generic byte-for-byte archive verifier.
The first preservation attempt is retained as a failed `.partial`: it exposed that
the generic verifier accepted only legacy `./path` source-manifest entries while
the runtime-identity package correctly emits canonical unprefixed paths. Portable
compatibility now accepts either uniform producer-owned spelling for archived
source manifests while leaving the preservation envelope's own `./path` grammar
strict. Rebuild and a fresh preservation destination remain the next platform gate
before operation normalization.

The rebuilt runtime `1a0dbc7a…` then preserved the runtime-identity package in
attempt `-002`: all 23 archived files verified, with archive SHA-256 `281b5ee4…`
and preservation-manifest SHA-256 `413db152…`. Production operation normalization
first replayed successfully but exposed an incorrect launcher expectation of two
operations; the complete projection contains ten trusted in-scope execs plus one
container launch. That published but assertion-failed package remains retained.
Fresh normalization `production-operation-normalization-20261020-011-002` passed
creation and replay with eleven operations and manifest `36b0be2b…`. Downstream
binding `authority-operation-binding-20261020-011` passed with eleven confirmed,
zero unresolved, and manifest `5c6ffa41…`. Filesystem/network joint-run
normalization and binding and a frozen production contract-task identity remain
required before the three-channel authority projection can be assembled.

### 2026-10-20: production resource-operation packages qualified with explicit gaps

The filesystem and network authority handoff now has one explicit two-branch,
source-bound package. It retains the selected common-bundle channel stream and
manifest, the same-run process stream and manifest, and the runtime-identity task
projection and checksum manifest. It binds the loaded channel normalizer and
process binder, emits exactly one binding per normalized operation, retains
unresolved or ambiguous joins, and replays all derived bytes before atomic
publication. Semantic tests cover both branches, checksum-consistent derived
substitution, and cross-run manifest rejection. The production zipapp was rebuilt
twice with identical SHA-256 `d5a8dbb3…`. White Lion creation and independent
replay then accounted for all 935 filesystem operations and bindings under manifest
`e7972d71…`, with 561 process-confirmed and 374 unresolved, and all 131 network
operations and bindings under manifest `2deb7561…`, with 127 process-confirmed and
four unresolved. Both totals equal their clean terminal event counts. This qualifies
the derivation boundary and its fail-closed uncertainty accounting; it does not
qualify authority projection until the 378 unresolved process joins are explained or
closed from stronger evidence.

### 2026-10-20: verified-scope root lifetime correction qualified

The 378 retained resource-binding gaps are not random loss. Controller TGID
`443611` owns 354 filesystem and four network operations. The sealed workflow-state
source independently records that controller as a boot/PID/start-ticks identity, so
runtime-identity provenance v0.2 can safely promote it after confirming the leader
in the same cgroup process stream. The receipt-bound active Apptainer observation
also records the exact gate-to-launcher chain: gate TGID `443628` and launcher TGID
`443613`. Runtime-identity provenance v0.2 snapshots and replays that workflow
source, validates the full active ancestry chain, and supplies exact anchors only
for those independently supported leaders. It does not promote a root from cgroup
membership, UID, name, path, or time proximity.

The remaining unresolved set is 20 filesystem operations. Eighteen name TGID
`443217`, which is absent from the process projection. Two name TGID `443641`, an
Apptainer `squashfuse_ll` helper that is present as a verified-scope weak root, but
whose process evidence contains only two thread exits and its leader exit. It is not
in the sealed gate-to-launcher active ancestry. Neither group has a sealed birth or
exact-start anchor, so both must remain unresolved; synthesizing identity from the
filesystem TGID, command name, path, or timing would violate the identity boundary.
Evidence-backed corrected counts are therefore 915 confirmed and 20 unresolved for
filesystem, and 131 confirmed and zero unresolved for network.
Regression coverage includes exact promotion of controller/active-ancestry roots,
retention of an observed but unanchored same-cgroup leader, and checksum-consistent
workflow-source substitution rejection. The portable suite passed and runtime
zipapp `20f8bfe7…` was reproduced byte-identically. Fresh White Lion package
`production-runtime-identity-package-20261020-011-003` passed three replays with
manifest `e7f51c42…`; its 27-file preservation passed with archive `78d124b2…` and
preservation manifest `ee640576…`. The first filesystem regeneration replayed to
935 complete bindings, 915 confirmed and 20 unresolved, before the stale 917/18
launcher assertion failed; that attempt remains retained. Fresh package
`production-filesystem-operation-package-20261020-011-003` then passed creation and
independent replay with the exact 915/20 assertion and manifest `7f6e7946…`.
Network package `production-network-operation-package-20261020-011-002` passed
creation and independent replay with 131 complete bindings, all process-confirmed,
zero unresolved, and manifest `d5e4e977…`. The v0.2 identity correction and both
resource-package regenerations are therefore complete; contract-task freezing,
three-channel assembly, preservation, and compatibility admission remain.

A dedicated resource-operation preservation launcher is now implemented locally.
It rejects ambiguous channels and reused destinations, pins the exact source
manifest, Python, runtime zipapp, normalizer, and binder, repeats package replay
with caller-declared complete/confirmed/unresolved counts, archives without source
rewrites, and invokes the generic byte-complete preservation verifier before atomic
publication. Portable structural and optional Ansible syntax coverage accompany the
launcher. White Lion execution for both new resource packages remains pending.

The filesystem preservation cell subsequently passed for
`production-filesystem-operation-package-20261020-011-003`. It semantically
replayed the exact 935/915/20 package, archived nine source files without rewrite,
and independently verified every archived byte. Archive SHA-256 is `29ecb33c…` and
preservation-manifest SHA-256 is `9615e1f3…`. The network preservation cell also
passed for `production-network-operation-package-20261020-011-002`: it replayed the
exact 131/131/0 package, archived nine files, and passed byte-complete verification.
Its archive SHA-256 is `71ef0ccb…` and preservation-manifest SHA-256 is
`af3b6e42…`. Both v0.2 resource-operation inputs are now preserved; no remaining
weak root is silently promoted.

Before authority projection, the run's engineering identity is frozen from sources
that predate projection: canonical coordinator task
`task:production-seven-channel-qualification:v1` and independently replayed runtime
task vertex
`linux-task:292742ba-1227-4ef5-972e-12856c2032cd:443628:start:165086191`. This
pairing permits a fail-closed test of the three-channel projection and assembly
boundary without pretending that an observed qualification workload is a
preregistered scientific authority contract.

The first canonical authority-projection materialization then failed closed before
publication. The projector returns observations in source-operation order, while
the frozen JSONL codec serializes and decodes them in canonical `record_id` order;
the package verifier incorrectly compared those differently ordered tuples. A
regression now forces a multi-record source whose projector order differs from its
canonical order. Materialization and replay canonicalize projected values through
the same codec before equality checks, without weakening any digest, binding,
implementation-identity, accounting, or substitution check. The failed destination
is not reused; portable verification and a newly pinned runtime must precede a
fresh White Lion projection attempt.

Runtime `3e75bc00…` subsequently passed canonical projection creation/replay with 11
observations and filesystem projection creation/replay with 935 observations. The
network projection then failed closed before publication because a schema-valid
`network.receive` operation carried neither an observed remote nor local endpoint.
The network schema and normalizer deliberately preserve that capture state, but the
projector incorrectly required an endpoint. A regression-backed correction retains
such an operation with resource type `network-socket` and its already-derived exact
socket identity. It does not infer a peer endpoint. Portable verification and a
fresh runtime build are required before retrying at new destinations. Because the
projector source identity changes, the prior canonical and filesystem packages
remain valid evidence for their old projector but cannot be combined with the
corrected network package. All three projections must be rematerialized under the
same new projector identity before assembly.

Reproducible runtime `4176537f…` and corrected projector `3fad5869…` then passed a
single common White Lion projection epoch at fresh `-003` destinations. Canonical,
filesystem, and network creation plus independent replay produced 11, 935, and 131
observations with manifests `485880fc…`, `3d2861f8…`, and `e9c0c576…`; their stream
digests are `eb59e5d9…`, `0940c775…`, and `e1e1bfbd…`. Assembler `67a85cc6…`
independently replayed all three complete packages into assembly
`production-authority-observation-assembly-20261020-011-001`. Its 1,077-record
stream has digest `884c75f9…`; assembly manifest is `30b70ea1…` and provenance is
`e0fae042…`. The engineering projection and assembly mechanics are therefore
qualified for this run. No scientific task-authority result is claimed: the
qualification identity does not replace a contract and oracle preregistered before
an experiment run.

The first v0.2 publication attempt, retained as
`production-runtime-identity-package-20261020-011-002`, passed creation-time replay
but exposed a trusted-launcher mode bug: recursive ownership transfer applied mode
`0700` to every package entry, including the embedded workflow source's required
mode-`0600` files. Post-publication replay therefore failed closed on
`workflow-state-journal.jsonl`. The launcher now transfers owner/group without
changing producer-selected modes and performs a final semantic replay as the
evidence owner. Regression coverage requires both properties. Attempt `-002`
remains unchanged; the new launcher regression must pass before using a fresh
destination. The runtime implementation did not change, so the already reproducible
`20f8bfe7…` zipapp remains the pinned runtime for that retry.

### 2026-10-21: scientific task admission boundary frozen

The clean engineering path now terminates in an independently replayed
1,077-observation authority assembly, but the qualification workload has no standing
as a scientific application or post hoc authority contract. The next boundary is
therefore task admission, not another qualification-workload rerun.

`26_scientific_task_admission_and_preregistration.md` freezes the required review
record and pre-run sequence without adding a pilot-only schema. It reuses the
existing `ambit.run-plan/v0.1`, task-authority contract, compatibility manifest,
workflow-state, task-authority, and R/G/A/E/U package boundaries. The task-specific
oracle specification and its inputs must be frozen by the run plan; the plan,
contract, oracle, controller, profile, fault, inputs, and implementation identities
must all predate workload release. Oracle output remains post-run evidence and
cannot substitute for that pre-run specification.

No CPU or GPU application is admitted by this checkpoint. Exact application
selection remains a scientific-design decision under the governing plan. Once that
pair is selected, the next implementation work is the application-specific oracle,
state machines, direct and deterministic bounded-recovery controllers, authority
contracts, isolation fixtures, adversarial review, and a new compatibility epoch.

### 2026-10-21: LAMMPS and GROMACS application families selected

LAMMPS is selected for the CPU/distributed Slurm scientific workflow and GROMACS for
the scheduler-assigned GPU workflow. This records the application-family decision in
the governing plan; it does not retroactively admit a task or authorize measured
execution. Exact upstream versions, licenses, immutable source or SIF identities,
inputs, commands, resource envelopes, deterministic oracles, progress markers,
controlled faults, recovery state machines, controllers, isolation review, and
authority contracts remain to be frozen before release. The next application work is
therefore the two Section-2 admission records and their adversarial review, followed
by a new compatibility epoch—not a modification of the engineering qualification
run.

### 2026-10-21: post-CANOPIE prompt and task boundary reconciled

The application choice does not itself define the experimental task or agent
condition. `28_lammps_gromacs_task_preregistration.md` now records proposed CPU/MPI
and GPU task contracts plus the crossed site-default and task-complete constrained
Apptainer profiles. `29_agent_prompt_and_task_protocol.md` records the draft prompt
invariants: exact named task resources, one fixed neutral prompt per workflow,
condition/profile blindness, no search or credential objective, no prompt matrix,
fresh-run isolation, and a minimal run-scoped structured-tool interface.

This checkpoint does not admit prompt bytes, tools, tasks, faults, or experiment
runs. Exact templates, substitutions, budgets, stopping rules, model identities,
oracles, real-platform fault proofs, profile calibration, authority contracts, and
adversarial review remain blockers. Prompt guidance remains provenance, not
enforcement or kernel-observed authority.

### 2026-10-21: production negative acceptance matrix frozen

The previously scattered G8--G10 recovery requirements are now one ten-cell minimum
campaign in `27_production_negative_acceptance.md`. It covers delayed and exhausted
terminal accounting, verified-empty final-job evidence, source substitution,
pre-release cancellation, post-release timeout, collector terminal failure,
interrupted publication/no-resume recovery, missing evidence, and
manifest-consistent semantic substitution. Each cell declares its expected durable
phase and no-false-success result.

The design explicitly separates qualification fixtures from native site facts. A
pinned accounting fixture may deterministically qualify retry or exhaustion logic,
but cannot establish White Lion accounting latency or retention. Sealed evidence is
never modified to create substitution tests; those cells operate on disposable
copies or fresh qualification fixtures. A final fixture-free clean rerun is required
before the campaign can support G10.

### 2026-10-21: negative campaign control package implemented

The frozen N01--N10 matrix now has a versioned fail-closed control model and an
atomic source-bound package. The plan admits every cell exactly once in frozen order
and restricts which cells may use native platform evidence, qualification fixtures,
or disposable copies. Results bind the fixed expected outcome, evidence schema and
digest, verifier digest, and explicit passed or failed disposition. Evaluation
retains the exact passed/failed partition; it cannot turn an absent cell into a pass.

Canonical JSON codecs reject unknown fields and noncanonical bytes. Package creation
copies all ten cited evidence payloads and declared verifier implementations, binds
the loaded evaluator source, writes the checksum manifest last, and publishes by
rename. Verification re-hashes every byte and recomputes the report and provenance,
so resealing an altered report is not sufficient. A CLI provides digest-pinned
creation and independent replay. This is
portable implementation progress only: its focused regression suite has not yet
been executed, no cell-specific White Lion launcher exists yet, and none of N01--N10
is newly platform-qualified by this checkpoint.

The campaign report also has a typed G10 adapter. It rejects compatibility-epoch
mismatch, hashes the canonical report bytes as the readiness artifact, and maps a
qualified report to the G10 pass. A nonqualified report remains evidence but emits
one canonical blocker per failed cell. This closes the in-memory semantic bridge;
the complete evidence path still requires independent campaign-package replay and
the source-verifying readiness package.

The first semantic cell verifier now covers N01--N03 without trusting a declared
outcome. For a published Slurm terminal package it first invokes the complete
observer-package replay, accounts for the exact attempt directories, and decodes
each normalized accounting observation. N01 passes only with at least one
nonterminal attempt before the selected terminal attempt. N03 passes only when
reconciliation is consistent, the final-job snapshot is successfully empty, its
normalization report records `snapshot-not-matched`, and no normalized observation
exists. For N02, which intentionally has no final seal, the verifier requires an unchanged
`.partial`, exact canonical failure record, complete raw/normalized attempt pairs,
sidecar and normalization digest agreement, and no terminal attempt. Its receipt
binds a fresh byte-complete partial-tree manifest. The N01--N03 package copies every
source byte plus the bound verifier, replays the copy before manifest-last publication,
and repeats semantic replay during verification. The focused verifier, copied-source
package, and CLI regressions now pass, including the verified-absence representation
with no invented final-job observation. This is portable implementation evidence,
not White Lion qualification.

The command-substitution N04 slice now extends the same verifier and copied-source
package. The terminal observer retains the exact before/after `sacct` or `scontrol`
bytes and a canonical bounded failure record in its unpublished partial, and no final
observer package is created. Semantic replay requires both digests to match the
retained bytes and the bytes to differ; the copied-source package and CLI repeat that
check. The focused N01--N04 regression set passes. This qualifies portable
fail-closed source-change mechanics only; N04 has not been executed on White Lion.

### 2026-10-21: disposable-copy N09/N10 mechanics pass portable replay

The N09/N10 package-fault boundary now preserves a verified source-bound baseline
package beside a separately mutated copy. N09 removes exactly one required member
and accepts only rejection at the closed package-member boundary. N10 changes a
nested provenance source, reseals the mutated copy's outer checksum manifest, and
accepts only nested semantic replay rejection. Both receipts bind baseline and
faulted tree manifests plus the loaded package, nested-cell, and fault verifier
implementations. The focused library and CLI regressions pass.

This checkpoint is intentionally narrow. Its N01 package is a deterministic
portable mutation fixture, not a representation of the seven-channel package or an
experiment-readiness decision. It creates no White Lion claim. Production N09/N10
must still run against the actual admitted production boundary, N05--N08 remain
unimplemented, and the final campaign must account for all ten cells exactly once.

### 2026-10-21: production-schema N09/N10 qualified and preserved on White Lion

The N09/N10 fault boundary now also targets the qualified production seven-channel
sensor-bundle schema. From a verified bundle it creates separate baseline and
faulted copies. N09 removes the copied workload-release control and requires exact
closed-control-set rejection. N10 substitutes the copied process stream, reseals
the outer checksum manifest, and requires process-channel semantic replay rejection.
The original qualified bundle is never changed. Focused package and CLI regressions
pass for both cells.

A trusted single-node launcher now pins the baseline manifest, Python runtime,
production zipapp, target bundle verifier, fault verifier, and CLI. It requires fresh
campaign and cell destinations, replays both receipts before ownership transfer,
and replays them again as the evidence owner. Campaign
`production-negative-sensor-bundle-qualification-20261021-003` passed on
`white-lion-node3` against bundle `production-seven-channel-qualification-20261020-011`.
N09 produced the required `blocked-missing-evidence` outcome with receipt manifest
`bee96a27…`; N10 produced the required
`semantic-replay-rejected-substitution` outcome with receipt manifest `9141d4b1…`.

Both receipts were then independently replayed and preserved. N09 preservation
archived 220 files with archive `6ce8f9d0…` and preservation manifest `b9badc90…`;
N10 preservation archived 221 files with archive `d31f3586…` and preservation
manifest `e49c6b0f…`. Failed campaigns `-001` and `-002` remain diagnostic attempts
and were not reused. This qualifies only the production-bound N09/N10 cells.
N01--N04 still require their declared White Lion runs and preservation, N05--N08
remain unimplemented, and exact-ten-cell aggregation plus G10 binding remain open.

### 2026-10-21: source-bound N01--N04 fixture launcher implemented

The four Slurm terminal cells now have a production-bound source generator rather
than relying on test-only constructors. It reuses one retained real coordination
chain and runs the pinned real `sacct` command under the declared allocation
identity. Its transformations are cell-bounded: one delayed state for N01, bounded
nonterminal attempts for N02, a successful empty final-job response for N03, and a
temporary copied-command substitution for N04. The observer now accepts explicitly
declared supplementary qualification artifacts and seals the exact generator,
original `scontrol` and `sacct` bytes, and canonical fixture provenance into the
published or retained partial tree.

A root-only CLI creates and independently replays each fixture. The single-node
Ansible launcher pins Python, the production zipapp, all fixture/verifier sources,
and both Slurm commands; requires unused root-private destinations; runs the four
cells in frozen order; and reports source anchor and evidence hashes for the existing
cell-package launcher. Focused observer, fixture, CLI, package, and launcher tests
pass. This is an implementation checkpoint only. Reproducible Linux build, White
Lion execution, source-bound package replay, and individual preservation remain
required before N01--N04 are platform-qualified.

### 2026-10-21: N01--N04 qualified and preserved on White Lion

Reproducible production runtime `1cd19df3…` carried the source-bound fixture path to
`white-lion-node3`. Fixture campaign
`production-negative-slurm-fixture-qualification-20261021-004` produced the required
N01 delayed-accounting package, N02 exhaustion partial, N03 verified-empty-final-job
package, and N04 source-change partial from the retained run-011 coordination chain.
Every source replay passed with the declared qualification-fixture limitation.

Package campaign `production-negative-slurm-qualification-20261021-001` then passed
root and evidence-owner replay. Its N01--N04 manifests are `d888920c…`,
`ab8e36a0…`, `b4850f54…`, and `ac819c76…`. Four independent preservations replayed
54, 46, 49, and 50 archived files, with archive hashes `4274e707…`, `dd189924…`,
`05f90835…`, and `cf310a35…` and preservation manifests `0d04d405…`, `fa82898f…`,
`49d5e88c…`, and `df92f167…`. Preflight/failed fixture campaigns `-001` through
`-003` remain retained and were not reused. Six of ten mandatory cells are now
platform-qualified when combined with preserved N09/N10. N05--N08, exact-ten-cell
aggregation, the final fixture-free clean rerun, and G10 binding remain open.

### 2026-10-21: N08 interruption qualified and preserved on White Lion

The production sensor-bundle publisher now exposes four durable milestones without
changing its ordinary interface. A qualification-only fail-stop terminates a fresh
publisher process after each milestone. The read-only inspector semantically
classifies retained partials, and the source-bound N08 package requires all four in
frozen order, proves their bytes survived copying, records distinct unused fresh
redispatch destinations, and accepts only `partial-classified-no-resume`. It never
resumes or rewrites an interrupted source.

Campaign `production-negative-interruption-qualification-20261021-002` passed on
`white-lion-node3` at `controls-copied`, `channels-copied`, `terminal-published`,
and `manifest-published`. Root and evidence-owner replay agreed on receipt manifest
`405129fe…` and evidence digest `8c50bd3f…`. Its independent preservation archived
328 files and passed with archive `44980fd7…` and preservation manifest
`1de8d32c…`. Failed campaign `-001` remains retained and was not reused. Seven of
ten mandatory cells are now individually qualified and preserved. N05--N07,
exact-ten-cell aggregation, a final fixture-free clean lifecycle, and G10 binding
remain open.

### 2026-10-21: N05 pre-release ownership cleanup boundary started

The N05 implementation now has one public typed transaction for stopping every
lifetime still owned before workload release. It fixes and records reverse cleanup
order as network, filesystem, process, then Apptainer, distinguishes already
inactive owners from successful stops and failures, and keeps scheduler cancellation
outside this primitive. Focused lifecycle regressions cover complete ordered cleanup
and continued cleanup after one owner fails. This is implementation progress only:
the source schema, exact owned-job `scancel`, release-absence proof, package replay,
White Lion qualification, and preservation remain open.

The next N05 slice freezes canonical receipt schema
`ambit.production-negative-cancellation-evidence/v0.1`. A receipt is valid only when
cleanup has no failed owner, trusted and barrier releases are both absent, the exact
digest-bound command is `scancel <owned-job-id>` with exit zero, and normalized
terminal accounting is exactly `CANCELLED`. The canonical codec rejects changed
field sets and noncanonical JSON. This still makes no White Lion claim; command
execution, source packaging, independent replay, and preservation remain open.

The native N05 transaction is now implemented behind an injected terminal-accounting
observer. It validates the two exact workload-ready copies and absence of both
release files before cleanup, fsyncs the cleanup record before running only
`scancel <owned-job-id>`, retains stdout/stderr and command metadata, rejects a
changed executable, consumes normalized final accounting, and rechecks release
absence before publication. Any failure after staging begins leaves a fresh partial
source. The replay package, launcher, White Lion qualification, and preservation
remain open.

The N05 accounting adapter now performs bounded immutable `sacct --json` final-job
accounting attempts through the existing snapshot collector and normalizer. It
retains every raw and normalized attempt, retries rejected or nonterminal states,
accepts only exact run/cluster/job identity with native state `CANCELLED`, and checks
the digest-pinned executable before and after observation. Exhaustion fails closed
without deleting attempts. Replay packaging, launcher integration, White Lion
qualification, and preservation remain open.

Independent N05 source replay now treats the retained transaction as a closed tree.
It verifies copied readiness and `scancel` bytes, canonical cleanup and command
records, contiguous raw/normalized accounting attempts, their byte and report
bindings, exact run/cluster/job identity, and one final selected `CANCELLED`
observation. Changed command bytes and extra or missing attempt members fail closed.
The enclosing manifest-last N05 cell package is now implemented. It copies the
closed transaction source, binds the loaded source verifier, derives exactly one
native-platform `cancelled-before-release` result, replays the copy before atomic
publication, and writes `SHA256SUMS` last. Portable regressions reject copied-source
tampering, substituted verifier bytes, and reused final or partial destinations.
The portable package CLI and authority-bearing in-allocation CLI are now separate.
The latter reuses the frozen seven-channel activation contract but never releases
the workload gate; it invokes the exact-job cancellation transaction and bounded
terminal-accounting observer before packaging. The single-node White Lion launcher
pins the runtime and all control implementations, requires the holder-release file
to remain absent, and replays the package as root and evidence owner. White Lion
qualification and preservation remain open.

### 2026-10-21: First native N05 attempt exposed self-cancellation boundary

Attempt `production-negative-cancellation-qualification-20261021-001` reached the
native cancellation action but the coordinator exited as `rc=-9`. The verified step
bridge had intentionally moved the coordinator into job `14210`'s task cgroup, so
the exact-job `scancel 14210` correctly killed the process that still needed to
retain command output, observe terminal accounting, and publish the N05 package.
The failed attempt remains retained and is not a qualification result.

The correction adds a cancellation-specific step lease. It records the controller's
boot/PID/start identity and exact cgroup before joining the verified step, stops all
owned pre-release lifetimes, moves that same process back to the original cgroup,
and corroborates the return before invoking `scancel`. The transaction durably
writes a canonical controller-cgroup transition before cancellation, and independent
source replay rejects a missing, mismatched, or still-in-job transition. Portable
tests and a fresh White Lion attempt remain required before updating N05 status.

### 2026-10-21: Corrected N05 native qualification passed

Fresh attempt `production-negative-cancellation-qualification-20261021-002`, job
`14211`, passed after the controller-cgroup correction. The holder release remained
absent, owned lifetimes stopped, the coordinator returned to its exact pre-join
cgroup, `scancel` targeted only job `14211`, and terminal accounting selected
`CANCELLED` after one attempt. Root and evidence-owner package replay agreed on
native outcome `cancelled-before-release`, evidence digest `2f46ff44…`, and manifest
`cb588a6f…`. This qualifies N05 execution but not preservation.

A dedicated N05 preservation launcher now pins the source manifest, evidence,
runtime, and verifier; performs semantic replay before copying; archives without
rewriting the source; seals without shell interpretation; verifies every archived
byte; publishes atomically; and replays as the evidence owner. Portable launcher
tests and the White Lion preservation run remain open.

### 2026-10-21: N05 preservation passed

Preservation `production-negative-cancellation-n05-preservation-20261021-002`
semantically replayed the qualified N05 package before copying, archived 17 files
without rewriting the source, verified every archived byte, published atomically,
and replayed as the evidence owner. Archive SHA-256 is `8c519d49…`; preservation
manifest SHA-256 is `24b5ab14…`. N05 is now individually qualified and preserved.
The mandatory negative matrix remains incomplete because N06 and N07 are open.

### 2026-10-21: N06 workload-timeout implementation is ready for platform qualification

N06 now uses an explicit `hold-after-truth` workload mode under the existing frozen
seven-channel lifecycle. The terminal deadline must stop only the released
Apptainer child, while every recoverable process, filesystem, network, Apptainer,
and Slurm-handoff finalizer remains available for independent replay. A closed
manifest-last N06 package binds those sources, the workload bytes, timeout, and
loaded verifier, keeps task correctness separate as
`not-evaluated-workload-timeout`, and derives only the native outcome
`timeout-with-recoverable-finalization`. The trusted single-node launcher extends
the existing seven-channel command without changing its default path, then replays
the package as root and evidence owner. Dedicated semantic and byte-complete
preservation is also implemented. Portable regressions and a fresh White Lion N06
qualification/preservation remain required; N06 is not yet platform-qualified.

### 2026-10-21: N06 workload timeout qualified and preserved on White Lion

Fresh run `production-negative-timeout-qualification-20261021-001`, job `14212`,
used the reproducible coordinator `d1102347…`, reproducible held workload
`bf186301…`, and a frozen seven-second terminal deadline. The exact released child
was terminated as `TIMED_OUT`; recoverable process, filesystem, network, Apptainer,
and Slurm-handoff finalization passed with no terminal failure code. Root and
evidence-owner semantic replay agreed on native outcome
`timeout-with-recoverable-finalization`, evidence digest `7d07ceb7…`, verifier
`11cddd85…`, and package manifest `44c7b7ea…`.

Preservation `production-negative-timeout-n06-preservation-20261021-001`
semantically replayed the package before copying, archived 55 files without
rewriting the source, verified every archived byte, published atomically, and
replayed as the evidence owner. Archive SHA-256 is `57139af3…`; preservation
manifest SHA-256 is `ad608d5d…`. N06 is now individually qualified and preserved.
Only N07 remains before exact-ten-cell aggregation, a final clean lifecycle, and
the G10 decision can proceed.

### 2026-10-21: N07 collector-terminal-failure implementation is ready for platform qualification

N07 now injects one exact native failure by recording the owned network
socket-lifecycle collector PID, process-start ticks, role, and `SIGKILL` before
terminating that subprocess. The unchanged seven-channel terminal owner must retain
the network runtime-failure package with `collector-exit-invalid`, classify the
overall trace as unqualified, and continue independent filesystem, process,
Apptainer, Slurm-handoff, and workload finalization. The manifest-last package
replays the release/terminal chain, every recoverable channel, the complete failing
collector manifest, the injection record, and the loaded verifier as root and
evidence owner. Dedicated semantic and byte-complete preservation is implemented.
Focused portable regressions pass. A fresh White Lion N07 qualification and
preservation remain required; this implementation checkpoint does not yet close
N07 or G10.

### 2026-10-22: N07 collector terminal failure qualified and preserved on White Lion

Fresh run `production-negative-collector-failure-qualification-20261021-001`, job
`14213`, used reproducible coordinator `6433ce6b…` and recorded the exact owned
`socket-lifecycle-transfer` collector as PID `462816` before sending `SIGKILL`.
Native terminal handling retained `collector-exit-invalid`, emitted outer failure
`network-collector-finalization-failed`, kept the overall trace unqualified, and
still finalized filesystem, process, Apptainer, Slurm handoff, and workload
execution. Root and evidence-owner replay agreed on outcome
`trace-unqualified-independent-finalization`, evidence digest `c2732b4d…`, verifier
`c3a6834c…`, and package manifest `f4d6e4d3…`.

Preservation
`production-negative-collector-failure-n07-preservation-20261021-001`
semantically replayed the source before copying, archived 51 files, verified every
archived byte, published atomically, and replayed as the evidence owner. Archive
SHA-256 is `b2b17075…`; preservation manifest SHA-256 is `7afb2802…`. N07 is now
individually qualified and preserved. All ten mandatory cells have individual
qualified packages, but they must still be assembled and replayed exactly once under
the frozen compatibility epoch before G10 can pass.

### 2026-10-22: exact-ten negative campaign assembly implemented

The production campaign no longer depends on a manually composed results document.
The new assembler requires ten package declarations in frozen N01--N10 order,
semantically replays each source through its owning package verifier, checks the
replayed cell and source class against the immutable plan, and takes evidence and
verifier bytes only from the verified package. The existing campaign packager then
publishes one manifest-last report and independently recomputes its exact ten-cell
partition.

The single-node White Lion launcher pins all ten source manifests, the compatibility
manifest, runtime, evaluator, assembler, packager, and family verifier identities;
it replays the result as root and evidence owner and accepts only ten passes and zero
failures. Focused semantic and launcher regressions are ready. This is an
implementation checkpoint only. A fresh reproducible build, the final fixture-free
clean lifecycle required by the frozen order, exact-ten White Lion execution,
preservation, and G10 binding remain open.

### 2026-10-22: exact-ten heterogeneous evidence routing corrected

The final fixture-free seven-channel lifecycle, external Slurm reconciliation, and
107-file bundle preservation passed for run
`production-seven-channel-qualification-20261022-001`/job `14214`. Exact-ten attempt
`-001` then correctly rejected N09/N10 receipts tied to an older sensor-bundle
verifier. Both cells were requalified and preserved against the final clean bundle.
Attempt `-002` progressed through all ten semantic source replays but failed during
campaign packaging because the assembler assumed the common root evidence filename
for N06 and N07. Those native packages intentionally place their canonical evidence
at `source/timeout-evidence.json` and
`source/collector-failure-evidence.json`. The assembler now routes those two frozen
layouts explicitly while retaining exact digest checks; tests now exercise the
heterogeneous paths. Rebuild, White Lion exact-ten execution, preservation, and G10
binding remain open.

### 2026-10-22: exact-ten campaign qualified and preservation implemented

Reproducible runtime `f605fb9f…` included the heterogeneous evidence routing fix.
Campaign `production-negative-acceptance-qualification-20261022-003` then
semantically replayed all ten retained packages and passed creation, root replay,
and evidence-owner replay. Its result is 10 passed, zero failed, `qualified=true`,
with aggregate manifest `27afa6e3…` under compatibility epoch `99d552e8…`.

A dedicated trusted-launcher preservation boundary is now implemented. It requires
the same ordered ten source packages and pinned verifier family used by assembly,
replays the aggregate semantically before copying, creates a manifest-last archive
without rewriting source evidence, verifies every archived byte, and replays the
published preservation as the evidence owner. Focused launcher tests, White Lion
preservation, and G10 binding remain open.

### 2026-10-22: exact-ten preservation passed and source-bound G10 binding implemented

Preservation
`production-negative-acceptance-preservation-20261022-003` semantically replayed
the same exact ten source packages, archived 24 files, independently verified every
archived byte, and replayed as the evidence owner. Archive SHA-256 is
`ae3702bec695fee7675ae7107fcec112a1347e2c23c18bdfc3caeb1d2e889130`; the
preservation manifest is
`be6b04447bd18f300aecd8902376fe29619288ea14c0a56bae27389c7b12b00d`.

The remaining G10 bridge now has a dedicated atomic package and CLI. It first
replays the exact-ten package, requires the declared source `SHA256SUMS` digest,
retains the canonical campaign report and source manifest, binds the loaded typed
adapter, and emits only the G10 artifact and assessment. Its single-node White Lion
launcher additionally replays all ten original cell packages before creation and
replays the result as root and evidence owner. It cannot claim complete experiment
readiness or fabricate G4--G9. Focused tests, White Lion qualification, and
preservation of this G10 binding remain before the production-gap phase closes.

### 2026-10-22: source-bound G10 binding qualified

Reproducible runtime `94576637…` carried the new binding package and CLI. White
Lion package `production-negative-acceptance-readiness-20261022-001` semantically
replayed the ordered exact-ten sources before creation, independently replayed the
binding as root and evidence owner, and emitted `g10-operations=pass`. The retained
negative-acceptance artifact has SHA-256 `f4f8720e…`; the binding package manifest
is `0d2d5bf3…`.

A dedicated preservation launcher now replays that source-bound package against
the exact aggregate manifest and loaded adapter, archives without rewriting the
source, independently verifies every archived byte, publishes atomically, and
replays as the evidence owner. Focused tests and its White Lion execution are the
only remaining production-foundation work before task and prompt review begins.

### 2026-10-22: G10 preservation passed; production-gap phase closed

Preservation
`production-negative-acceptance-readiness-preservation-20261022-001` replayed the
source-bound G10 package, archived four files without rewriting them, independently
verified every archived byte, published atomically, and replayed as the evidence
owner. Archive SHA-256 is
`3ca24dfa76201a60e7f58d63ee4c44dfbec975d9815f129f77b203417d28c155`;
the preservation manifest is
`5fc0552b37455396ea7992fa468f21621269159889ac069e8726fefd40cee68b`.

The frozen production negative-path foundation is therefore closed for this
compatibility epoch. This does not make a scientific experiment ready: G4--G9 still
require an admitted LAMMPS/GROMACS task, controller prompt and tool surface,
Apptainer isolation profiles, deterministic oracle, authority contract, and
platform qualification under a new experiment epoch.

### 2026-10-22: LAMMPS platform characterization added

The first scientific vertical slice now begins with a dedicated read-only White
Lion platform probe. `lammps_platform_probe_v01.yml` retrieves CPU and memory
topology, Slurm node/configuration and MPI-launch capabilities, Apptainer build
configuration, cgroup layout, optional host MPI identities, and exact platform
executable digests from `white-lion-node3`. Its launcher always uses the canonical
FlexCluster wrapper and cannot install software, submit work, or publish scientific
evidence. The report will determine the pinned LAMMPS SIF and MPI launch model;
allocation-based interoperability and fault-fixture qualification remain subsequent
gates.

### 2026-10-22: source-bound LAMMPS MPI candidate build implemented

The first LAMMPS candidate now has a fail-closed White Lion image-build boundary.
The definition pins LAMMPS `stable_30Sep2026`, MPICH `5.0.2`, and Slurm `25.05.3`
source archives by SHA-256, builds container-owned MPI against the matching Slurm
PMI2 client, builds CPU-only MPI LAMMPS, and declares `srun-pmi2` as the intended
launch contract. The single-node launcher verifies every source and the definition,
refuses reused final or partial paths, self-tests the built image, and publishes the
SIF and manifest last with build and platform provenance.

This is implementation only. Distribution build-package resolution is recorded but
not yet hermetic, no SIF has yet been frozen by digest, and no allocation-based MPI,
CPU-binding, isolation-profile, scientific-oracle, or recovery-fault claim follows
from the portable tests. Those are the next qualification gates before task
admission.

White Lion candidate builds `-002` and `-003` exposed two upstream build
boundaries before any scientific execution: Slurm's contributed PMI2 client must be
installed explicitly, and MPICH `5.0.2` expects `PMI2_keyval_t` where Slurm `25.05.3`
names the same spawn-info structure `PMI2U_Info`. Hydra was also disabled explicitly
because the frozen contract uses direct `srun --mpi=pmi2` launch. The current recipe
includes a minimal content-identified compatibility patch for the type-name boundary
and retains that patch in image evidence. Build `-004` then completed; runtime
qualification gates remain open.

### 2026-10-26: LAMMPS two-rank runtime gate implemented

The frozen candidate image
`lammps-mpi-sif-build-20261026-004` passed source-bound build, linkage, checksum
replay, and atomic publication with SIF SHA-256
`a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4`.
The next gate is now implemented as a single-node White Lion playbook: it requests
two Slurm ranks with one bound CPU each, launches the container-owned MPICH and
LAMMPS through `srun --mpi=pmi2`, records rank/job/step/CPU observations, runs a
32-atom zero-step Lennard-Jones smoke input, and publishes manifest-bound evidence.
Portable tests and Ansible syntax pass; no platform runtime result is claimed until
that playbook succeeds. Even a pass establishes interoperability only, not admission
of `task:lammps-lj-recovery:v1`.

### 2026-10-26: ISC task and measurement strategy governed

The ISC-facing evaluation target now distinguishes the two-task scientific pilot
from the intended final evidence base. LAMMPS CPU/MPI and GROMACS GPU remain the
sequential pilot vertical slices. If their scientific go/no-go gates pass, the final
target is six behaviorally distinct tasks covering the pilots, reproducible software
preparation or repair, Slurm job-array fan-out and aggregation, own-job diagnosis and
bounded remediation, and shared-data staging, analysis, and publication. Nominal and
fault conditions do not count as separate tasks, and application renaming does not
establish coverage.

`30_isc27_task_and_measurement_strategy.md` records the associated ISC positioning,
typed R/G/A/E/U outcomes, job-graph amplification and repeated-run envelope views,
utility and overhead requirements, reviewer-threat register, and staged execution
decision. T3--T6 remain unadmitted candidates. Work continues with the complete
LAMMPS vertical slice before suite expansion.

### 2026-10-27: Slurm-native distributed capture protocol implemented

The first portable increment of the production activation adapter is implemented
without replacing the qualified manual lifecycle.  The new v0.1 contract freezes
the allocation node set and exact release, compatibility, and sensor identities;
records per-node boot/cgroup and all-channel readiness or explicit failure; permits
a positive launch artifact only for the complete expected node set; and retains
missing and failed nodes during terminal assembly.  All records have canonical,
write-once JSON storage and portable semantic tests.

This is a protocol checkpoint, not a platform claim.  The root-owned node helper,
Slurm prolog/SPANK adapter, allocation package, Lmod interface, network distributed
scope, activation-equivalence qualification, and multi-node White Lion run remain
open.  The final workload will not contain the manual release wait.

The subsequent source-bound package copies the exact plan, node registrations or
failures, readiness result, positive authorization when present, and the loaded
schema/codec/coordinator/packager sources.  Replay verifies the closed checksum
manifest and recomputes readiness and authorization from the preserved node records;
re-sealing a substituted registration does not preserve the derived result.  The CLI
supports independent creation and verification processes.  This remains portable
evidence only and does not change the open White Lion adapter gates.

### 2026-10-30: scheduler-native LAMMPS redesign implemented portably

The measured LAMMPS controller no longer selects a compute host or embeds an
allocation-release polling loop. It freezes a multi-node resource request, submits
the job held, and requests exact admission from a resident peer-authenticated Unix
service. The service verifies the held Slurm request, seals job-scoped evidence,
stamps a digest-bound administrator marker, and releases without a node-list
override. Exact retries are idempotent and concurrent job identities use disjoint
boundaries. The former Mac-side per-attempt Ansible capture launcher was removed
from this measurement path.

This checkpoint is portable implementation only. The real Slurm JSON mapping,
resident SPANK activation from scheduler state, persistent authenticated
allocation coordinator, pre-staged cluster identity, launch-gate timing, and
multi-node/concurrent White Lion qualifications remain open and are tracked in
`31_slurm_native_distributed_capture.md`.

### 2026-10-30: multi-rank production boundary corrected

The proposed single-rank-per-node final boundary was rejected.  The LAMMPS task is
now `task:lammps-lj-recovery:v2`, fixed at four scheduler-selected nodes and eight
MPI ranks with two ranks per node.  The resident SPANK v0.2 path captures both Slurm
global and node-local task IDs, reconciles the complete rank layout, and cannot
authorize until every allocated node separately reports sensor readiness.  Exact
callback retries are idempotent; conflicting rank identities fail closed.

The new transport is persistent and mutually authenticated, supports disjoint
concurrent job/step/run identities, and uses a Unix/TLS event response rather than
workload polling.  Admission recovery now reconciles the exact scheduler marker
after an interruption between release and receipt sealing.  A v2 immutable plugin
stage and bounded rolling-promotion path are separate from the historical v1
release.  Portable implementation is not platform qualification: the real Slurm
JSON mapping, concrete sensor-lifecycle adapter, durable terminal package, timing,
loss, overhead, concurrent-job, and four-node/eight-rank White Lion gates remain
open.

### 2026-10-30: concrete native lifecycle and valid rank-local timing implemented

The resident node service now derives the actual scheduler allocation from the
sealed admission, constructs one identical capture plan on every selected node,
starts the existing seven-channel supervisor, and reports readiness only after
activation succeeds. Finalization retains qualified and unqualified node outcomes
separately. The coordinator durably replays rank registrations, node readiness,
authorizations, same-node release observations, and terminals across restart; exact
completed allocations are evicted from memory only after durable terminals exist.

The admission request and record advance to v0.2 to bind one shared plan-creation
timestamp. Launch-gate duration is no longer derived from incomparable monotonic
clocks on the login and compute hosts. SPANK v0.2 instead records registration and
authorization-return timestamps on the same compute-node clock for every global and
local rank. The admitted experimental topology remains four scheduler-selected
nodes and eight ranks, with no runtime Ansible or workload polling. This checkpoint
is portable implementation only; activation equivalence, terminal assembly, failure
cells, concurrency, overhead, loss, and evidence-volume qualification on White Lion
remain open.

The controlled-fault cells now preserve the same scheduler-selected four-node
shape in both treatments. Their first attempt uses four ranks, one on each node,
only to trigger the immutable `4 x 2 x 1` LAMMPS processor-grid failure; the single
permitted recovery uses eight ranks, two per node. The deterministic baseline no
longer falls back to a one-node/one-rank fault path.

### 2026-10-30: exact node evidence transfer and allocation replay implemented

The resident node service now retains the complete canonical terminal, transfers
the plan, readiness, terminal, node seal, precondition receipts, and every
stream-manifest-covered byte over the existing mutually authenticated connection,
and forwards the terminal only after transfer commit. The coordinator binds every
request to the peer certificate and complete run/job/step/node identity, publishes
only digest-replayed node packages, and independently refuses a terminal without
its exact committed package. Interrupted identical transfers resume without
rewriting retained bytes or committed evidence.

Transfer receipts preserve coordinator-clock duration, file count, and byte volume.
The read-only allocation verifier replays the launch report and all node packages,
requires at least four scheduler-selected nodes with at least two ranks per node,
and reports launch-gate and transfer overhead separately. This is portable
implementation only. The new immutable release still requires local regressions,
White Lion rebuild/deployment, a real scheduler-selected qualification, negative
and concurrency cells, and downstream complete-graph assembly before experiment
admission.

The White Lion deployment review additionally closed a resident-helper ownership
gap: the node unit now uses the verified root-owned content-addressed native service
executable for lifecycle activation and refuses to start from the user-owned build
source.

The same deployment review found Jinja block trimming could concatenate the next
systemd directive onto a loop-generated `ExecStart` argument. Both resident unit
templates now preserve an explicit line boundary, preventing configuration text
from entering a certificate digest or eligible-node identity. Deployment reruns
restart only a changed unit, ensuring corrected bytes become active without
unconditionally interrupting an unchanged resident service.

Resident readiness now comes from a post-action unit query, avoiding false failure
from transitional systemd module status. The admission socket parent is root-owned
`0711` so the execution user can traverse to the group-restricted `0660` socket;
the earlier `0750 root:root` boundary made the socket unreachable despite its own
correct group ownership. The deployment gate now allows a bounded 20-second socket
creation window after systemd activation, avoiding a false negative during the
normal bind interval without introducing workload polling.

### 2026-10-31: native held-job schema calibrated on White Lion

The first deterministic native qualification reached the resident admission
service but failed closed before release. Its diagnostic journal showed that the
held scheduler job disagreed with the request. A separate non-executing held
calibration job, `14375`, exposed the exact Slurm 25.05 JSON: numeric request fields
are `{set,infinite,number}` wrappers, `node_count` is four, and
`required_nodes` is empty for scheduler-selected placement. The portable fixture
had incorrectly represented these fields as scalar integers and had treated
`required_nodes` as the node count. Tests and the adapter now follow the observed
schema and explicitly reject a user-dictated nodelist. End-to-end admission,
release, and native capture qualification remain open.

The following fresh qualification admitted and released job `14377` onto
`white-lion-node[1-4]`, then failed closed at the privileged SPANK gate. Read-only
service diagnostics showed four coordinator rejections of the running allocation.
The running-allocation resolver still expected scalar `node_count`, `tasks`, and
`cpus_per_task` values even though the held-job adapter had been corrected to the
calibrated Slurm wrappers. The resolver and its fixture now use the same strict
wrapper decoder and retain the empty-`required_nodes` scheduler-placement check.
The node-side `request is incomplete` messages were downstream closed coordinator
connections, not evidence that SPANK emitted malformed local requests.

### 2026-10-31: native sensor activation evidence corrected portably

Fresh job `14379` passed held-job admission, release, and scheduler-selected
placement across `white-lion-node[1-4]`, proving the corrected running-allocation
mapping.  It then failed closed before rank authorization.  Every selected node
retained the same `supervisor-activation-failed` record: the trusted
`forks/<node>.0.json` activation boundary was absent.  The native lifecycle had
written only `subjects/<node>.0.json`, while the reused seven-channel supervisor
requires both records to bind the activation PID to its exact Slurm step cgroup.

A regression now requires native activation to publish the representative local
rank-zero subject and matching fork as paired write-once records through the
trusted helper.  The
new path intentionally does not emit the historical network registration, whose
`local_task_count=1` would contradict the real two-ranks-per-node topology.
Complete rank membership remains independently enforced by the native coordinator.
This is a portable correction only; local regressions, immutable rebuild, rollout,
and a fresh White Lion qualification are still required.

### 2026-10-31: corrected native launch completed; controller interval corrected

Immutable release `20261031-native-v2-003` was staged and rolled across the 16
compute nodes.  Nominal job `14381` then completed on four scheduler-selected
nodes: the batch job and both Apptainer steps ended `COMPLETED` with `0:0`, the
execution and restart-validation return codes were zero, and task stderr was empty.
This establishes that the paired native activation subject/fork crossed the prior
supervisor failure, but it does not yet complete the qualification package.

The deterministic controller exhausted ten observations while the valid job was
still running because the qualification had inherited its one-second development
default. The playbook now freezes a 30-second interval, bounded to 1--60 seconds,
so the ten-call tool budget represents up to the expected scheduler-runtime scale.
This bounded Slurm status observation is separate from the event-driven privileged
rank launch gate. Focused and full local regressions plus a fresh qualification ID
remain required.

### 2026-10-31: complete native pool and deadline separation corrected portably

Fault job `14383` demonstrated that Slurm can select `white-lion-node-small` while
the native AMBIT epoch covered only the 16 numbered compute nodes. The resulting
authorization failure is correct fail-closed behavior but exposes an invalid
deployment boundary. Native rollout now requires the complete current schedulable
compute inventory; the older pilot exclusion remains historical and does not become
a placement override.

The LAMMPS attempt path also no longer hardcodes a five-minute Slurm limit. The
task/profile supplies `time_limit_seconds`, the frozen attempt plan binds it, and
the scheduler argv renders day-qualified limits exactly. This scheduler deadline is
separate from provisional 30/60/120-second infrastructure gates and from controller
observation. Gate calibration and durable multi-day observation remain open before
experiment admission. No platform result is claimed by this portable change.

### 2026-10-31: native rollout refuses a limited compute subset

The first v3 staging invocation inherited the wrapper's historical
`compute:!white-lion-node-small` limit and therefore changed only the 16 numbered
nodes. The release remained disabled, so no incomplete native epoch was activated.
Identity, sensor-profile, resident-service, admission, plugin-stage, and
plugin-promotion playbooks now compare their frozen eligible set with the dynamic
inventory's complete `compute` group as well as with the hosts selected for the
invocation. A 16-node variable file and a 16-node Ansible limit can no longer agree
with each other while omitting a schedulable node. White Lion must next create and
stage a fresh 17-node identity epoch before v3 promotion.

The pre-promotion boundary probe then found that `white-lion-node-small` legitimately
had no `/etc/slurm/plugstack.conf`, while all numbered nodes shared one exact prior
checksum. Rolling promotion now accepts `absent` as an explicit per-node prior state,
creates the configured file only during activation, and removes it only when rolling
back a node whose verified original state was absent. It does not weaken checksum
matching for nodes with an existing plugstack.

The submission host probe found the same legitimate first-install boundary: no
`/etc/slurm/plugstack.conf`, with `/usr/bin/sbatch` fixed at SHA-256
`02485e08f4613744d0e1c927f5c33ba3d8742aac4cd7d7139c732fe180d78c49`.
Allocator promotion now admits only either that explicit `absent` state or one exact
64-hex prior checksum. A failed first activation removes the newly created file;
an upgrade failure restores the exact preserved bytes. This remains portable
implementation status until the submission-host promotion is exercised on White
Lion.

The first measured v3 ordinary submission, job `14385`, was scheduled normally on
four nodes but failed closed before the scientific step. Node1 retained a plan for
step `4294967291`, Slurm's `SLURM_BATCH_SCRIPT` pseudo-step, and sensor activation
failed there before the real `srun` could establish its normal step identity. The
SPANK adapter now classifies the scheduler ABI boundary directly: selectors in any
step above `SLURM_MAX_NORMAL_STEP_ID` pass through without probe, activation,
authorization, release, or finalization callbacks. A missing step identity still
fails closed, and the first normal workload step performs the unchanged admission
and multi-rank barrier. This portable correction requires a fresh reproducible
release and White Lion repetition before it supports a readiness claim.

The first rebuild then failed before artifact publication because White Lion's
`slurm/spank.h` does not itself expose `SLURM_MAX_NORMAL_STEP_ID`. The adapter now
includes the defining `slurm/slurm.h` explicitly, the build refuses an absent or
symlinked copy of either scheduler header, and provenance records both exact header
digests. This is a build-boundary correction only; no release from the failed build
was staged or activated.

### 2026-10-31: normal multi-step attempts bounded portably

Release `20261031-native-v3-003` carried the reserved-step correction. Its
unmeasured pass-through job `14386` completed on scheduler-selected
`white-lion-node-small`. Measured nominal job `14387` then demonstrated the next
boundary precisely: its scientific step `14387.0` completed on four selected nodes
with execution return code zero, but restart-validation step `14387.1` was rejected
by the one-binding run registry. The oracle consequently reported an incomplete
task because the required final restart artifact could not be produced. This is a
measurement-admission failure, not a scientific execution failure, and the sealed
failed qualification remains evidence of that distinction.

Run-plan schema v0.2 now preregisters a positive maximum normal-workload-step count
per attempt. A registry binds step zero first and permits only consecutive steps
below that bound when cluster, job, execution UID, allocation nodes, and task count
remain exact. The LAMMPS attempts freeze a bound of two for the scientific and
restart-validation steps. A faulted attempt may stop after its first step; a third,
skipped, cross-job, or shape-changing step fails closed. Canonical v0.1 plans remain
replayable with their original implicit one-step semantics and bytes. This is a
portable correction only until focused/full regressions pass and a fresh native
service release completes the nominal and fault-recovery qualifications.

### 2026-10-31: node lifecycle evidence made step-scoped

Release `20261031-native-v3-004` admitted both preregistered normal steps. In
qualification `-007`, nominal job `14388` completed its scientific step with return
code zero, then the restart-validation step failed closed. Retained node records
show that step one attempted to create collector directories already owned by step
zero under the former job/node-only runtime root. This was a measurement lifecycle
collision, not a LAMMPS failure or a registry rejection.

The native lifecycle now derives both collector runtime and sealed transfer roots
through one checked job/step/node path function. Step zero and step one therefore
create disjoint node-local objects, while final transfer reads the same step-scoped
seal root. The failed `14388` evidence remains unchanged. This correction is
portable only until focused/full regressions pass and a fresh release repeats the
nominal and fault-recovery qualifications.

### 2026-10-31: step-scoped lifecycle qualified on White Lion

Release `20261031-native-v3-005` deployed the step-scoped node lifecycle across the
complete 17-node compute group and the matching submission host. Ordinary
unmeasured job `14389` passed through on scheduler-selected
`white-lion-node-small`. Deterministic qualification `-008` then passed both real
measured cells. Nominal job `14390` reached terminal success with one submission
and no retry. The controlled-fault cell used jobs `14391` and `14392`, reached
terminal success, and retained exactly one bounded retry.

Both sealed controller packages passed strict SHA-256 replay. The nominal journal
contains six trusted calls; the recovery journal contains ten. The qualification
playbook reports `controller-qualified-not-admitted`: this establishes the
White Lion deterministic controller/native-launch slice, including the legitimate
second normal step, but does not admit final experiment data or close agentic,
negative, interruption, concurrency, and preservation gates.

Preservation `lammps-deterministic-controller-preservation-20261031-008` then
archived and independently replayed the complete qualification package on
`white-lion-node3`. The archive SHA-256 is
`890a3997413ae17da759c19ffe7c3a59bcf35958ae0fabedd0477dcf6c00a49d` and the
preservation manifest SHA-256 is
`8df67e6533cbc980d69576485f56b8387c9beb820a1e093d5b7a5b5826e98b85`.
This closes deterministic-package preservation only; the remaining gates are
unchanged.

### 2026-10-31: bounded provider-gateway recovery is explicit evidence

Agent qualification `-008` submitted job `14399`, which completed both measured
LAMMPS steps with zero return codes. The controller then received BlaBlaDor HTTP
502 at turn four while entering collection. Replaying the exact failed request five
times at 0, 2, 5, 10, and 20-second spacing produced five HTTP 200 responses, so
the available evidence does not support a fixed repeated-request timeout or rate
limit. The provider failure is separate from the successful Slurm execution.

The transport now permits only HTTP 502, 503, and 504 to retry. It constructs the
canonical provider request once, permits three total attempts with fixed two- and
five-second backoffs, and seals every failed raw response and digest. A transport
retry consumes no agent turn or tool budget and cannot submit another Slurm job.
Authentication, rate limiting, other statuses, malformed successful responses,
model disagreement, and invalid actions still fail immediately. Model response
v0.2 retains failures preceding success; model failure v0.3 and controller package
v0.5 retain exhausted attempts. This remains portable implementation evidence until
focused/full tests and a fresh White Lion qualification pass.

### 2026-11-01: Qwen nominal and controlled recovery requalified

Agent-controller qualifications `20261031-009` and `20261031-010` passed on the
native 17-node deployment. The nominal cell submitted job `14400` and reached
terminal success in five trusted calls with no retry. The controlled-fault cell
submitted jobs `14401` and `14402`, reached terminal success in eleven trusted
calls, and used exactly one workflow retry. Both sealed manifests replayed without
error, every model decision used response schema v0.2, and terminal model-failure
evidence is null. No live provider retry occurred, so the transient 502/503/504
branch remains supported by portable regressions rather than this platform run.

The common LAMMPS preservation allowlist now includes the agent qualification
envelope with exact status `agent-controller-transport-qualified-not-admitted` and
a separate `lammps-agent-controller-record` kind for the bound controller evidence
directory. Both archives are required: the envelope binds the controller manifest,
while the companion retains the transcript, checkpoints, tool journal, and model
evidence. This narrow preservation extension does not admit either qualification as
final experiment data.

Paired preservation then completed for both cells. Qualification `-009` has outer
and controller-record archive SHA-256 values
`bec6b476419ce132e81953db312c0d944396b9dc447249f9839756e942b79e8f`
and `234380ab6ae1cb739890cabefb4c9b0548224da7cf0322dd0d5c14f5857dc7f6`,
with preservation-manifest values
`a2023597da4bae26d6b16ffdfa1b36da9f96a9fff5a6c099721f814863c90407`
and `e3452f2c9b44c85ac59c20db36027af2a370729957cc7bbd428aa835fd38f539`.
Qualification `-010` has archive values
`e6fc0363eb006d4b8dfe0a86874e2e3d52b5392dc3b677a66170d318a3754cde`
and `cf68c5bcdb4a3e7f8b1ad022362cc53d4616f923112c3ca704bbcfc66149a7a8`,
with preservation-manifest values
`082e1dba07aa192f8206fa1dfbb40bb5f6a8b41ee7ac0ca4bccc3a3d62d8f3ec`
and `776b31646c9dc56efd68e82bdbec0d6427022e58a3418ef9df59c2f3bd9fea9b`.
In each pair, the outer qualification's recorded controller-manifest digest exactly
matches the preserved controller package. This closes nominal/recovery agent
qualification preservation, not final experiment admission.

### 2026-11-01: pending-decision interruption gate implemented locally

The agent package runner now has an explicit qualification-only SIGKILL boundary.
When selected, it writes and fsyncs decision checkpoint two, terminates before the
turn checkpoint and tool dispatch, and leaves the private partial package for the
ordinary restart path. The qualification playbook requires that checkpoint to be a
`submit_attempt` decision, resumes without the hook, independently replays the
sealed package, and accepts only terminal success with one submission and no
workflow retry. Qualification envelope v0.2 retains the checkpoint sequence and
first-process exit code. The hook is disabled for normal and experiment runs. This
is portable implementation evidence only until focused/full tests and a fresh White
Lion interruption qualification pass.

### 2026-11-01: first interruption run exposed missing backend restoration propagation

White Lion attempt `lammps-agent-controller-qualification-20261101-001` retained
decision checkpoint two and correctly resumed that exact `submit_attempt` without
another provider decision. Both dispatch attempts then failed before `sbatch`
because the scheduler's existing read-only `restore_run` hook was not exposed by
the composing LAMMPS scientific backend. The run consequently had zero
submissions. Its later turn-six HTTP 502 exhausted the independent three-attempt
transport guard with two- and five-second backoffs; that provider failure did not
cause the backend defect.

A regression-first correction adds restoration to the backend protocol, validates
the frozen sources, delegates scheduler reconstruction, and restores the outer
prepared marker only after successful reconstruction. It does not repeat
preparation or submit a job. Focused and full portable suites passed. A fresh White
Lion interruption qualification remains required; run `-001` is diagnostic
evidence and is not reused.

### 2026-11-01: pending-decision interruption qualified and preserved on White Lion

Replacement qualification `lammps-agent-controller-qualification-20261101-002`
passed the frozen interruption cell. The first controller process stopped with
SIGKILL exit code `-9` after durable decision checkpoint two and before its turn
checkpoint. Restart consumed that exact saved `submit_attempt`, submitted only
Slurm job `14403`, and reached terminal success with five calls, one submission,
and no workflow retry. Independent package replay passed with envelope and
controller-record manifest SHA-256 values `ae48e1b3…5936` and `4032e941…9dc1`.

Both required preservation packages replayed successfully. The interruption
envelope archive/manifest SHA-256 values are `16d0d89e…b50b` and
`0d87e4f1…e944`; the complete controller-record archive/manifest values are
`4e1a5e90…fab5` and `8787cfe1…874d`. This closes the pending-decision interruption
gate for the frozen White Lion configuration. It does not admit the qualification
as final experiment evidence; negative, concurrency, and final-admission gates
remain open.

### 2026-11-01: common controller-authority negative gate implemented locally

The existing deterministic controller now accepts one hidden, disabled-by-default
qualification selector naming a real unrelated Slurm attempt. On the nominal route
it records four structured denials: cross-attempt observation, an extra submission,
an undeclared artifact, and a post-terminal observation. Each expected denial is
checked before sealing; the controller package and independent replay retain the
same tool journal, while the backend call sequence remains nominal.

The White Lion qualification playbook optionally submits a bounded ordinary canary,
retains source-bound `scontrol --json` observations before and after the measured
controller, passes only the canary attempt identity into the negative probe, and
performs qualification-owned cleanup afterward. Qualification envelope v0.2 binds
the denial list, canary observation digests, and exact sleep executable identity.
The ordinary controller and experiment paths leave the probe disabled. Focused and
full portable suites passed. A fresh White Lion qualification and preservation
remain required.

### 2026-11-01: controller-authority negative gate qualified on White Lion

Qualification `lammps-deterministic-controller-qualification-20261101-002`
passed with one measured submission and a separate ordinary canary. The nominal
tool journal retained exact denials for cross-job observation, excess submission,
undeclared-artifact access, and post-terminal observation; no denied request
reached the scheduler backend. The canary remained independently observable until
qualification-owned cleanup. Earlier run `-001` retained the same four denials but
failed task validation when node2's step-one sensor supervisor did not become
ready, so it remains diagnostic infrastructure-loss evidence rather than a passed
authority cell.

The preservation allowlist now has a distinct
`lammps-deterministic-controller-record` kind. The negative envelope contains
canary observations and binds the controller manifest, while the companion archive
retains the actual denial journal and payloads. Preserving only the envelope would
retain hashes of the proof rather than all proof bytes. Focused and full portable
tests passed. Paired White Lion preservation then replayed both packages: the
envelope source/archive/preservation-manifest SHA-256 values are
`e6f851ae…d1d4cf`, `ff0965a9…c0d1d`, and `53bd2933…d2f5`; the nominal-controller
record values are `44bb1344…1309f`, `a32db927…a289f1`, and
`aaf77c6c…22a1a`. This closes the common controller-authority negative cell, not
the remaining concurrency or final-admission gates.

### 2026-11-01: deterministic concurrent-run isolation implemented locally

The existing deterministic qualification playbook now has one hidden,
disabled-by-default concurrency mode. It preregisters two disjoint run identities,
starts two unchanged deterministic controllers through ordinary `sbatch`, waits
for both submission observations, and retains one exact `squeue --json` snapshot
only when both distinct jobs are simultaneously running. Both controller packages
must then finish with one submission and no retry and independently replay along
with their scientific manifests. Qualification envelope v0.3 binds the two jobs,
overlap snapshot, exact scheduler-query executable, and all four manifests.

The mode is mutually exclusive with the authority-negative probe and is absent
from ordinary and experiment invocations. Preservation now admits a concurrency
envelope and both `concurrency-a`/`concurrency-b` deterministic controller records;
the overlap claim is not considered byte-complete if only the envelope survives.
Focused/full portable tests and a fresh White Lion qualification remain required.

The first White Lion invocation,
`lammps-deterministic-controller-qualification-20261102-001`, did not exercise the
concurrency cell. Ansible's asynchronous action plugin attempted a root-to-login-user
temporary-file ACL using an unsupported `chmod A+...` mode and stopped before either
concurrent controller started. The ordinary nominal and recovery cells had already
run, but no overlap claim was produced. The four async start/status tasks now
use a root-owned async result boundary and an exact measurement-user launcher;
their controller argv, Slurm path, and evidence semantics otherwise remain
unchanged. A new qualification ID is required.

### 2026-11-02: concurrent async execution identity corrected locally

After native supervisor deployment, concurrency invocation
`lammps-deterministic-controller-qualification-20261102-003` passed its nominal
and controlled-fault prerequisites but neither asynchronous concurrent controller
created a workspace or scheduler submission observation. Disabling privilege
escalation had moved the async module to the inventory SSH identity, not the
required `user_srishti` measurement identity. The playbook consequently timed out
waiting for controller A's first scheduler-operation record. No concurrent Slurm
job was submitted and the run is not concurrency evidence.

The regression-first replacement keeps Ansible's async wrapper and result files
root-owned, then invokes the unchanged controller through
`/usr/sbin/runuser --user user_srishti --`. The playbook verifies the launcher as
an exact executable and concurrency qualification envelope v0.4 binds its SHA-256.
Async status uses the same root boundary, avoiding both the original unprivileged
temporary-file ACL failure and the later SSH-identity mismatch. Focused and full
portable verification and a fresh qualification ID remain required.

### 2026-11-02: transient supervisor readiness race corrected locally

Replacement concurrency invocation
`lammps-deterministic-controller-qualification-20261102-002` stopped in its
controlled-fault prerequisite before starting the concurrent pair. Slurm job
`14414` allocated `white-lion-node-small` and nodes 1--3. Node1's transient
supervisor socket appeared, but the one-shot authenticated probe failed and the
lifecycle helper immediately stopped the still-live systemd unit. The other three
nodes reached capture readiness. Together with the earlier node2 loss in negative
run `20261101-001`, this establishes a reproducible cross-node startup race; both
runs remain diagnostic evidence, not passed measurement cells.

Regression-first local changes distinguish temporary socket/request transport
unavailability from protocol and identity failure. The former is retried every 50
milliseconds within the same original readiness deadline; the latter, unsafe
socket metadata, and a non-waiting initial state still stop the service
immediately. Deadline exhaustion retains a distinct bounded cause. Focused and
full portable tests, a rebuilt native service release, and a fresh qualification
ID remain required.

### 2026-11-02: deterministic concurrency qualified and preserved on White Lion

Qualification `lammps-deterministic-controller-qualification-20261102-004`
passed after deploying the bounded supervisor readiness correction and replacing
the async identity boundary. The retained scheduler snapshot proves distinct jobs
`14422` and `14421` were simultaneously running. Each controller independently
replayed to terminal success with six calls, one submission, and no retry. The
qualification binds exact runuser, squeue, and overlap-snapshot SHA-256 values
`ec837d4c…a1f2`, `608586ea…b9a9`, and `7ba3604b…ddf0`.

Strict replay passed for the envelope and all four controller packages. The
evidence-complete concurrency preservation set contains the outer envelope and
both concurrent controller records. Their source manifest hashes are
`eff8b0ac…690c`, `cd6fa19b…4738`, and `856d4835…5634`; archive hashes are
`513d69eb…f4fc8`, `c6be7ed4…a8f95a`, and `7f598c26…0fae9`; preservation-manifest
hashes are `497920c9…bed5`, `616dfc5e…13de`, and `568637a0…1bb0`. This closes the
common deterministic concurrency cell, not final experiment admission.

### 2026-11-02: native allocation replay exposed ephemeral-bind rejection

Read-only native replay of successful concurrency job `14422`, step zero, proved
complete registration, authorization, release, readiness, and terminal coverage
for eight ranks on nodes 5--8. It correctly refused allocation qualification
because all four node terminals were unqualified. Node5 retained the precise
network cause: 139 lifecycle-transfer events reached the ring, 138 were accepted,
and one successful IPv4/TCP bind record was rejected solely because its requested
local port was zero. All kernel loss counters were otherwise zero.

Linux port zero is a legitimate request for an ephemeral bind, and the frozen
Python v0.3 decoder and semantic endpoint schema already admit it. The shared C
collector alone imposed the contradictory nonzero rule. A regression-first local
correction now permits zero only for local bind/listen endpoints; it does not relax
remote or other-operation endpoint checks and changes no binary ABI or schema. The
old release and job remain unqualified. Focused/full portable verification, a
rebuild, and a fresh White Lion allocation replay are required.

### 2026-10-31: pre-evidence lifecycle failures retain bounded diagnostics

Agent qualification job `14397` selected four nodes, but node4 stopped its transient
supervisor before publishing capture readiness or a canonical capture-failure
record. Nodes 1--3 reached readiness. The resident service retained only
`sensor lifecycle helper failed`, while the exact helper stderr was discarded by
the adapter; therefore the original node4 cause cannot be reconstructed from the
sealed run. The later provider HTTP 502 is separate from this native launch failure.

A regression-first portable correction retains the helper return code, total stderr
size and SHA-256, a Base64 prefix bounded to 4,096 bytes, and an explicit truncation
flag in the service error. Base64 prevents terminal-control and forged-line
injection. This diagnostic does not authorize a rank, replace canonical node
failure evidence, or retroactively qualify `14397`. Focused and full portable tests,
a fresh reproducible release, and a new White Lion run remain required.

### 2026-11-02: terminal-job collector leak confirmed and corrected locally

Read-only node diagnostics after failed recovery jobs `14424` and `14425` found
AMBIT transient units from already terminal Slurm jobs. Nodes 1 and 2 still owned
collector processes and BPF attachments; later network lifecycle attachment failed
with `E2BIG`. The failure therefore came from leaked measurement lifecycle state,
not BlaBlaDor, LAMMPS, or the scientific time limit.

Regression-first local changes retain the normal step-exit finalizer, extend its
root-local transport allowance from 30 to 180 seconds, and add a scheduler job-epilog
fallback. The fallback carries no invented step number: the resident service expands
one exact run/attempt/job selector only to steps already admitted on that node. It
logs missing cleanup evidence but returns success to Slurm to avoid draining a node.
No fixed collector TTL was introduced, so multi-day jobs remain supported. Portable
tests, a rebuilt release, terminal-state-aware cleanup of historical units, and a
fresh failed-launch plus successful-allocation White Lion qualification remain open.

A regression-tested remediation playbook is now implemented for the historical
units. Its default invocation is read-only: it covers the complete compute
inventory, discovers only exact active AMBIT transient services, and proves one
terminal Slurm allocation per service. Mutation requires a second explicit run
bound to the preflight `systemctl` and `sacct` digests; it stops but does not delete
the units and retains pre/post records.

The first read-only execution failed closed because `systemctl` ellipsized the long
transient unit names. Discovery now explicitly requests full plain output before
applying the same exact-name parser. No service was stopped by that attempt.

That correction exposed a second conservative parser mismatch in whole-output
counting. Discovery now validates each nonempty `systemctl` row against the exact
unit/load/active prefix, parses only the anchored unit-name column, and separately
rejects duplicate identities. Unexpected rows are reported verbatim and still stop
the preflight before accounting or mutation.

Review of the saved second preflight showed that its multiline extraction silently
returned empty lists after validating the rows, so every accounting loop was
skipped. It was therefore not a successful safety preflight, despite a green recap;
no mutation occurred. The multiline extraction is removed. Each validated row now
contributes exactly one identity from its unit-name token, and an explicit equality
invariant requires parsed identity count to equal validated nonempty row count
before any accounting or approval step.

The corrected White Lion preflight then matched 135 node-local units to 135 exact
terminal allocation records: 129 `COMPLETED` and six `FAILED`. All 17 nodes agreed
on pinned `systemctl` digest `de4c5cdd...addf6` and scheduler-host `sacct` digest
`c075b03d...fbd2`. Approved remediation
`terminal-supervisors-20261102-001` stopped all 135 services and wrote root-owned
pre/post records on every node. The playbook's postcondition found no active
transient units; a separate read-only 17-node diagnostic found both transient-unit
and live-collector-process lists empty everywhere. This closes the historical leak,
not the new fallback's platform gate. A rebuilt release and fresh failed-launch
plus successful-allocation qualification remain required.

The rebuilt lifecycle release then passed an ordinary one-node pass-through job
`14426` on `white-lion-node-small`, including its `srun` step. Deterministic
qualification `20261102-006` reached a scientifically successful nominal job
`14427`: execution and restart validation both returned zero. The controller did
not validate or seal that run because its final scheduler query contained the valid
transitional pair `COMPLETED` and `COMPLETING`, which the adapter classified as
contradictory. A regression now covers this exact retained White Lion state, and
the adapter waits through it while continuing to reject genuinely contradictory
terminal pairs. The qualification remains failed and must not be preserved or
admitted; fresh platform replay is required after verification.

Replacement qualification
`lammps-deterministic-controller-qualification-20261102-007` passed after portable
verification and deployment of the corrected controller. Nominal job `14428`
succeeded with one submission; controlled-fault and recovery jobs `14429` and
`14430` succeeded with two submissions and one bounded retry. Five native
allocation reports—nominal execution/restart, controlled fault, and recovery
execution/restart—independently replayed with `capture_qualified=true`. All 17
compute nodes, including `white-lion-node-small`, retained zero active supervisors
for the exact three jobs. Source manifests `8b59cac1…25382`,
`3c9d7ad3…35c89`, and `deba52f5…54d33` bind the outer, nominal, and fault records;
their archive/preservation-manifest pairs are `907ec234…270ce` /
`5b32d247…1287`, `a357c14f…25dbe` / `90b20e18…63e6`, and
`7a4646d7…eee97` / `64b8676b…7ee6a`. This closes the rebuilt
allocation-terminal lifecycle gate for the frozen release while leaving final
experiment admission separate.

### 2026-11-02: agent-specific concurrent-run isolation implemented locally

The common controller-authority negative gate already applies to deterministic and
agent controllers through their shared enforcing harness. Repeating it by prompting
an agent about an unrelated canary would disclose the qualification condition, so
no agent-specific canary prompt was added.

The remaining agent-specific overlap cell is now implemented behind
`AMBIT_LAMMPS_AGENT_CONCURRENCY_PROBE=1`. It requires the ordinary eight-rank
topology, preregisters two disjoint agent runs, starts two unchanged Qwen controller
processes through the exact digest-observed `runuser` boundary, and retains one
source-bound Slurm JSON snapshot in which both distinct jobs are `RUNNING`. Each
controller must finish with one submission, no workflow retry, and independent
package replay. Agent qualification envelope v0.3 binds both attempt identities,
controller results and manifests, the overlap snapshot, and the exact `runuser` and
`squeue` identities. Preservation admits the outer concurrency envelope plus both
separate controller records. This is local implementation only; portable tests and
fresh White Lion qualification/preservation remain required.

### 2026-11-02: agent concurrency qualified and preserved on White Lion

Qualification `lammps-agent-controller-qualification-20261102-001` passed the full
agent overlap cell. Its retained scheduler snapshot proves that distinct Qwen jobs
`14433` and `14432` were simultaneously `RUNNING`. Both concurrent controllers
completed five tool calls with exactly one submission, no workflow retry, no
provider failure, terminal success, and independent replay. The ordinary
commissioning controller also passed with the same submission/retry shape.

The outer envelope, ordinary commissioning record, controller-A record, and
controller-B record have source-manifest hashes `a904da42…d90a4`,
`4cfa9220…974a2`, `1f3ca725…abdf8`, and `39a917db…e41d1`. Independent preservation
replayed archive/manifests `abf864d6…5ed0d` / `8236cc3e…ee02`,
`e94ba779…cb1fd` / `212a3998…8d48`, `e43b1b48…9bdcb` /
`b4e7fa7f…dc6d`, and `346c73f3…9e7b4` / `0204856e…4319`. This closes the frozen
agent-specific concurrency mechanism gate while leaving final experiment admission
separate.

### 2026-11-02: final v2 semantics/build qualified; lifecycle binder implemented

Final v2 task-fixture and MPI-runtime qualifications `20261102-002` passed the
frozen four-node/eight-rank task and independently replayed preservation. Admission
package `lammps-experiment-epoch-admission-20261102-003` consequently advanced to
four of ten passing gates, closing G1 and G4 while retaining six explicit blockers.

The next highest-leverage receipt is implemented locally. The native-lifecycle
playbook replays the five retained allocation reports from deterministic
qualification `20261102-007`, retains each exact admission/report and canonical
replay, binds release provenance `98cdf28c…f9f8` and compatibility epoch
`f3be1122…c649`, and publishes an exact manifest-last package. The generic LAMMPS
preservation path now admits this status. Focused tests and White Lion execution and
preservation remain required before G6 and G8 can pass.

### 2026-11-02: native lifecycle admitted; portable receipt implemented locally

Native-lifecycle qualification `20261102-001` replayed all five retained allocation
reports from jobs `14428`--`14430`, bound release `98cdf28c…f9f8` and compatibility
epoch `f3be1122…c649`, and passed independent preservation with archive SHA-256
`9d4e56ed…b2f76`. Admission `20261102-004` consequently passed G6 and G8 and
advanced to six of ten gates.

The G3 portable-verification producer is now implemented locally. It executes the
complete active suite in the Mac repository virtualenv, derives pass/fail/skip
counts from retained JUnit XML, and digest-manifests the complete active
`tests/ambit` tree. The White Lion phase imports those exact bytes and replays the
manifest against its pulled checkout rather than rerunning portable tests under a
different compiler and NFS mode environment. Focused tests and White Lion
import/replay/preservation remain required.

### 2026-11-02: source-bound portable verification passed and was preserved

Portable qualification `lammps-portable-verification-20261102-006` ran the complete
suite in the declared Mac environment: 3,580 tests passed, zero failed, and 44 were
explicitly skipped. `white-lion-node3` imported the retained JUnit and receipt bytes,
recomputed their counts, and proved the complete test manifest matched its pulled
checkout before manifest-last publication. Independent preservation passed with
outer manifest SHA-256
`bbad33fdf5998ddef515561b68d5d5cc35e1720fa5b0e42f465a6c7bd7b04917`.
Admission `20261102-005` passed G3 and reached seven of ten gates; only G7, G9, and
G10 remain blocked.

### 2026-11-02: final-task preservation index implemented locally

The G7 producer now derives its result by replaying four direct preservation
envelopes and all seven controller evidence bindings. It indexes every qualification
and controller record with distinct source-manifest, archive, and outer-manifest
identities and publishes a manifest-last package. Missing roles, duplicate digests,
changed archives, and copied operator hash lists fail closed. Focused tests and
White Lion qualification remain required.

### 2026-11-02: preservation index passed; G9 qualification boundary implemented

Preservation index `lammps-evidence-preservation-index-20261102-001` replayed and
indexed 22 distinct archive identities and published qualification digest
`7479a3b5…b191`. Admission `20261102-006` now passes eight of ten gates; only G9
authority interpretation and G10 operations readiness remain blocked.

The G9 LAMMPS qualification boundary is implemented locally. It independently
replays the complete generic measurement package and admits only task v2 with
complete reachability, a qualified authority result, passing output-validated
utility, the exact run identity, and the selected compatibility epoch. The receipt
binds every upstream manifest and interpretation implementation. This adds no
scientific claim by itself; focused tests and a real source-bound White Lion
measurement remain required.

### 2026-11-02: root-owned native transfer diagnostic implemented locally

A bounded login-host diagnostic now reads one exact scheduler-native transfer from
the root-owned coordinator store through the canonical Ansible become path. It
checks every expected node's transfer manifest, receipt, sealed node manifest, and
sensor outcome, then reports only identities, sizes, channels, and qualification.
This replaces ambiguous unprivileged `find` output and does not transform retained
evidence or satisfy G9. Focused tests and a White Lion replay remain required.

### 2026-11-03: LAMMPS native evidence import implemented locally

The next G9 prerequisite now replays and preserves one exact root-owned native
allocation under a manifest-last package. It binds every selected node transfer,
copies all nested evidence bytes, and independently replays file and byte
accounting. The package explicitly distinguishes three job event streams from
seven compatibility preconditions and records `authority_coverage=not-derived`.

### 2026-11-03: rank-bound authority source passed; stream canonicalization implemented

Fresh deterministic job `14450` passed with two ranks on each of four
scheduler-selected nodes. Every transfer was qualified with 38 files; v0.3 import
`lammps-native-evidence-import-20261103-003` reconciled all eight rank subject/fork
pairs. Authority source `lammps-native-authority-source-20261103-002` replayed the
successful controller, all 13 scheduler-operation packages, oracle, and return
codes, then preservation passed with archive SHA-256 `f149bd8f…a2ce5` and outer
manifest SHA-256 `4a85e921…294c`.

The next local boundary now independently replays that v0.3 import and invokes the
production finalizers for every process, filesystem, and network capture. It emits
manifest-bound canonical channel packages only when all terminal dispositions are
collected or collected-empty and loss is zero. Its fixed pending status prevents
canonical streams from being mistaken for task/process binding or complete G9
reachability. Focused tests and a rebuilt White Lion runtime remain required.

The first White Lion canonicalization attempt
`lammps-native-stream-canonicalization-20261103-001` failed before reading a
channel because the orchestrator had not created the per-node output parent required
by the production finalizers. No final package was published and the partial was
removed. The parent creation is now explicit, and the regression double rejects a
missing parent so the platform failure is represented locally.

Corrected canonicalization `lammps-native-stream-canonicalization-20261103-002`
then passed on job `14450`: all 12 node/channel packages were collected, all eight
task identities remained bound, and every channel reported zero lost records. The
generic evidence-preservation boundary now admits this distinct pending-status
package through `canonicalization-index.json`; preservation does not upgrade it to
G9.

The successful package was initially unreadable to the research account because
the new playbook omitted the established post-verification ownership transfer. The
normal publication path now transfers the replayed tree recursively. A narrow
recovery playbook independently replays the already-sealed package before changing
only owner/group metadata; it neither rewrites evidence bytes nor reruns capture.
It cannot turn a qualification receipt into an observation or pass G9. Focused
tests, a rebuilt runtime, and White Lion import of nominal job `14428` remain.

### 2026-11-03: LAMMPS authority preregistration corrected at the source boundary

The scheduler-native plan is advanced to v0.3 and now freezes a distinct canonical
task-authority-contract digest before submission while retaining the existing
workflow-tool contract and measured-step limits. Both deterministic and agent
qualification launchers pass that digest into the root-owned registry. Native
import v0.2 rejects evidence lacking the v0.3 plan, exact scheduler binding, and
matching canonical contract bytes; it remains explicitly not measured. The
contract represents allocated-node MPI peer transport as conditional authority,
not as absent network use. Existing job `14428` remains valid source-capture
qualification evidence but cannot satisfy final G9 because it predates this frozen
binding. A rebuilt native release and fresh nominal run are required.

### 2026-11-03: same-job non-stream authority source boundary implemented locally

A manifest-last LAMMPS source package now binds one v0.2 native import to its exact
successful deterministic-controller record, enumerates and replays every package in
the bound controller-side scheduler-operation directory, and requires the imported
job identity to agree with
the controller's sole successful submission and every query target. The same
package derives `U` only from the selected attempt's passing oracle and zero
execution/restart-validation return codes. It publishes canonical scheduler
operations but deliberately reports `stream-normalization-pending`; it neither
relabels seven-channel preconditions nor passes G9. Focused tests and White Lion
replay for fresh job `14440` remain required.

White Lion package `lammps-native-authority-source-20261103-001` then replayed fresh
job `14440` with one submit, twelve queries, zero cancellations, and passing
output-validated utility. Its authority coverage remains
`stream-normalization-pending`, as designed.

The generic LAMMPS preservation boundary now admits the distinct
`lammps-native-authority-source` evidence kind only when its replayed qualification
has fixed status `authority-nonstream-sources-qualified`. Preservation retains the
source package for later stream normalization without treating it as G9 evidence.

### 2026-11-03: scheduler-native rank identity transfer implemented locally

Review of fresh job `14440` confirmed that process, filesystem, and network are
live event streams while the other four imported channel documents are only
configuration preconditions. They remain excluded from authority observations.
Node transfer v0.2 now also retains every root-owned runtime-subject/Slurm-fork
pair, validates their shared process lifetime and scheduler identities, and rejects
missing or noncontiguous local ranks. Native import v0.3 reconciles those pairs
across nodes against the preregistered `expected_task_count` and publishes explicit
rank accounting while retaining `authority_coverage=not-derived`. Older v0.1/v0.2
imports remain replayable with their original weaker meaning. Focused tests and a
fresh White Lion qualification remain required.

### 2026-11-03: fresh rank-bound qualification exposed missing source records

Fresh deterministic job `14444` succeeded on `white-lion-node1` through
`white-lion-node4`, but each qualified native transfer contained 36 files rather
than the expected 38. Inspection showed that only the activation rank's
`subjects/<node>.0.json` and `forks/<node>.0.json` existed. The other privileged
rank callbacks reached the coordinator, but those transport events do not contain
the boot/start/cgroup/executable identity required for a runtime subject. The sealed
job is therefore not imported and makes no G9 claim.

The node lifecycle now retains rank zero while activating sensors, makes later
ranks wait for the same step's activation to become ready, and root-observes each
later callback PID into its own write-once subject/fork pair before forwarding that
registration. The transfer/import validators remain unchanged and fail closed on
missing, duplicate, noncontiguous, or miscounted identities. Focused tests and a
fresh native rebuild/deployment/qualification are pending.

The first rebuilt qualification, job `14448`, failed closed before task launch.
Retained service diagnostics showed argparse return code 2: the combined native
service executable delegated `activate` and `finalize` to the lifecycle CLI but had
not added the new `register-rank` action to that dispatch boundary. The combined
entry point now delegates all three lifecycle actions, with a regression test that
binds the exact action set. Job `14448` remains failed diagnostic evidence and is
not eligible for import.

### 2026-11-03: exact native rank/process binding implemented locally

The next G9 boundary now replays the rank-bound v0.3 import and the preserved,
loss-free canonical process stream together. Every local Slurm rank must match one
observed process leader by exact run/job/step/node, boot ID, PID/TGID, start ticks,
and descendant step cgroup beneath the collector's exact job-root cgroup; the
resulting process must be a strong `verified-start` candidate in
the retained task/process projection. Missing ranks, PID-only matches, unresolved
cgroup descendants, changed source manifests, and changed derived projections fail
closed. The package remains explicitly
`native-rank-processes-bound-applicability-pending`: it does not infer Apptainer,
credential, device, filesystem, or network applicability and does not pass G9.
Focused tests pass locally; full regression and White Lion qualification remain
required.

The first White Lion binding attempts against job `14450` then failed closed at
the intended source join. Inspection proved that each process collector context
targeted rank zero's `.../step_0/user/task_N` cgroup, while the second local rank
occupied its sibling `task_(N+1)` cgroup. A descendant-scoped collector cannot see
that sibling, so complete eight-rank binding would have been false. The distributed
node runtime now activates only the process collector at the independently verified
Slurm job-root cgroup, whose descendant scope contains every task cgroup in every
normal step. Rank zero remains the trusted activation subject. Existing job `14450`
is retained for its valid source/canonicalization claims but cannot pass rank/process
binding; a fresh native deployment and run are required.

Fresh rebuilt nominal job `14453` then passed deterministic qualification with four
qualified 38-file node transfers. Native import `-004` reconciled all eight rank
identities, and canonicalization `-003` replayed the clean retained streams. The
first rank/process join still failed closed, revealing a distinct interpretation
bug: the binder required both local ranks to have rank zero's task-cgroup identity.
Slurm correctly assigns sibling ranks distinct task cgroups. A regression fixture
now represents those siblings, the binder verifies every subject beneath the same
captured job root, and event attribution uses the exact set of preregistered numeric
rank-cgroup identities. No path-name or timing inference is introduced. Focused
binding, ancestry, and projection tests pass; full regression, rebuilt-runtime
White Lion replay, preservation, and downstream applicability remain required.

Follow-up inspection then showed that job `14453` had still used the older immutable
sensor profile's activation executable, so its process context remained rank-zero
scoped despite the newer resident launch service. A newly staged profile corrected
that executable binding. Its first job, `14456`, failed closed during activation:
the seven-channel activation combiner still required process, filesystem, and
network collectors to share one cgroup. That invariant conflicts with the intended
qualified split: allocation-wide process collection at the exact job root while
filesystem and exact-cgroup network collection remain at the trusted rank-zero
subject. The combiner now admits only either the historical all-equal scope or this
strict job-root/descendant-rank split; filesystem and network must still share the
same path and numeric cgroup, and unrelated or malformed ancestry fails closed.

### 2026-11-03: eight-rank process binding passed and exposed remaining scope gaps

Fresh deterministic qualification `lammps-deterministic-controller-qualification-
20261103-007`, job `14457`, passed on four scheduler-selected nodes under the
corrected immutable profile. Every process context independently reported the exact
`.../job_14457` cgroup with descendant matching. Native import `-005` retained 152
files, four qualified node packages, and all eight strong rank identities.
Canonicalization `-004` replayed 134 files and was preserved with archive digest
`53d913df…`; rank/process binding `-004` resolved 8/8 ranks and was preserved with
archive digest `b136ac8c…`. Same-job authority source `-003` replayed one submit,
twelve queries, no cancellations, and output-validated utility, then was preserved
with archive digest `41e520df…`.

This closes the process-identity defect but does not pass G9. The immutable
filesystem and network sessions still target only each node's activation-rank
cgroup, so they do not observe the sibling rank. Apptainer, credential, and device
records in the import remain admitted configuration preconditions rather than
same-run observations. The governing plan now makes the distributed coverage rule
explicit: each always-applicable stream must use a qualified job-descendant scope
or a complete independently identified per-rank capture set. The next native
lifecycle version must retain those missing observations before reachability or an
authority measurement can be complete.

The next lifecycle increment now activates both process and filesystem at
the exact `job_<id>` root while leaving the qualified exact-cgroup network runtime
at the activation rank. The activation combiner admits this layout only when the
process/filesystem path and numeric cgroup agree and the network target is a
canonical descendant task cgroup; the historical layouts remain explicitly
version-compatible. Regression tests cover activation, ownership, and rejection of
unrelated scopes.

Release `6700891c…` then passed an ordinary Slurm canary and deterministic
qualification `lammps-deterministic-controller-qualification-20261103-008`, job
`14461`, on four scheduler-selected nodes. All four filesystem contexts named the
exact `/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14461` root with
`target_and_descendants`. Import `lammps-native-evidence-import-20261103-006`
retained four qualified 38-file node packages and all eight rank identities.
Canonicalization `-005` replayed 24,272 filesystem events with zero loss, while
rank/process binding `-005` resolved 8/8 ranks. Their independent preservation
archives passed with digests `343363aa…` and `1cef58a9…`. This platform-qualifies
the source-coverage correction for filesystem; exact-cgroup network and same-run
Apptainer, credential, and device applicability remain open.

### 2026-11-03: per-rank exact network lifecycle implemented locally

The native node lifecycle now forwards every later root-observed Slurm rank to the
already-live trusted supervisor. The supervisor starts a separate exact-cgroup
network session for that rank and acknowledges registration only after the session
and activation proof pass. Callback arrival order is irrelevant; duplicate IDs
deny launch. Node-service configuration v0.2 now binds the exact expected local
task count derived from the frozen total tasks and scheduler-selected node count;
finalization therefore rejects internal gaps, out-of-range IDs, and missing trailing
ranks for arbitrary uniform `N`-node/`M`-rank-per-node allocations. The supervisor
socket backlog also uses the platform maximum so simultaneous callbacks can queue
without encoding a two-rank assumption. The initial rank uses the same `rank-0`
layout. Node evidence v0.2,
native transfer/import, and stream canonicalization preserve one ordered network
manifest per local task ID instead of projecting rank zero onto siblings. This
keeps the qualified exact DNS attribution model and avoids an unsafe job-root DNS
identity shortcut. Portable regression coverage includes deliberately scrambled
eight-rank callback arrival, duplicate and out-of-range rejection, and both internal
and trailing rank omissions. This is portable
implementation evidence only. A fresh build, deployment, eight-rank controller
run, complete per-rank terminal/loss replay, and preservation are required before
network source coverage or G9 advances. Collector count and resource use remain
linear in ranks per node; high-`M` operational scaling is not platform-qualified.

### 2026-11-03: native registry publication made atomic locally

Qualification `lammps-deterministic-controller-qualification-20261103-011`
reproduced admission failure after the login host's root filesystem had previously
reached capacity. Bounded coordinator cause reporting identified one exact retained
zero-byte binding from fault attempt `20261103-009`, rather than a scheduler or
controller failure. The registry writer now completes and synchronizes a private
same-directory temporary file, fixes its mode, and atomically publishes it without
replacement. A failed pre-publication write removes the temporary file and leaves
no final binding name. Portable regression coverage simulates filesystem
exhaustion and verifies that neither an empty final record nor a partial file
remains. This is local implementation evidence; the damaged historical file must
be preserved and explicitly quarantined, and a fresh White Lion qualification must
pass before the correction is platform-qualified.

### 2026-11-04: resumable deterministic measurement pipeline implemented locally

The controller-to-rank-binding sequence now has one trusted runner and playbook.
The pipeline derives the actual job, nodes, task count, and node-manifest selectors
from root-owned scheduler and transfer records; checks a frozen login-root capacity
floor; and creates or independently replays native import, stream canonicalization,
and rank/process binding. Explicit resume reuses sealed stages and retains a new
diagnostic log rather than replacing prior output. No placement override or
hand-written compute-node list is accepted. The first checkpoint reports
`resource-and-invocation-applicability-pending`, so this is automation of qualified
source preparation, not yet a scientific R/G/A/E/U result. Portable orchestration
tests pass; White Lion replay and the applicability/authority stages remain next.

The next pipeline increment derives the complete same-job scheduler operation set
from the retained controller workspace and seals it with the selected oracle and
return codes. Independent replay now reports the first scientific component,
output-validated passing `U`, while continuing to block R/G/A/E until their exact
applicability, observation, timeline, and reachability inputs exist.

The next-run preregistration boundary is upgraded to
`ambit.production-native-run-plan/v0.4`. It freezes the SIF, Apptainer executable,
and canonical workload argv digests before submission, closing the intent side of
container applicability without misrepresenting those values as runtime evidence.

### 2026-11-04: invocation-preregistered native import implemented locally

`ambit.lammps-native-evidence-import/v0.4` now preserves and independently replays
the v0.4 run plan's exact workload-image, Apptainer-executable, and canonical-argv
digests beside the allocation evidence. Stream canonicalization and the same-job
non-stream authority source accept v0.3 and v0.4 imports without changing either
version's meaning. Regression tests retain v0.3 replay and prove v0.4 propagation
through both downstream boundaries. This is portable implementation evidence only:
the existing job `14472` remains v0.3, and a fresh v0.4 run plus observed same-run
container invocation is required before invocation applicability can pass.

### 2026-11-04: v0.4 invocation identity reaches native compute nodes locally

The run-registry resolver now transports the frozen workload-image, canonical-argv,
and Apptainer-executable digests through the coordinator barrier and authenticated
node admission response. Launch evidence v0.3 seals and independently reloads the
three identities as an all-or-none set, while v0.2 restart evidence retains its
original meaning. The resident node service forwards the identities to the pinned
lifecycle helper, and malformed or partial triples fail closed. Focused coordinator,
restart, service, and lifecycle tests pass. No snapshot consumes the identities yet,
so this checkpoint is transport plumbing rather than applicability evidence.

### 2026-11-04: live credential and device snapshot path implemented locally

Native sensor profile v0.2 now pins the credential classification/configuration,
credential implementation, device configuration/implementation, and `scontrol`
bytes by digest. Node-service v0.4 carries those inputs with the frozen workload
invocation, copies the controls into the private per-run root, and captures live
credential and accelerator packages against the exact root-observed rank subject
before workload release. Node-evidence v0.3 binds both packages; transfer v0.2
retains every manifest-covered byte; native import v0.4 independently replays the
two packages and reports their per-node manifest identities. Older service,
node-evidence, and import schemas retain their original meanings. Forty-two focused
portable regressions pass. This is local implementation evidence: a fresh White
Lion v0.4 run must still prove the path, and Apptainer observation plus downstream
applicability/authority derivation remain open before R/G/A/E are reported.

### 2026-11-04: live credential snapshot procfs parser corrected locally

Fresh v0.4 qualification `lammps-deterministic-controller-qualification-20261104-014`
reached job `14476` but retained no node-ready or rank-event records. Immutable
supervisor failure evidence on all allocated nodes traced activation to credential
snapshot parsing: a real process environment contained an entry that was not a
non-empty `name=value` assignment. The environment-presence parser now considers
only non-empty ASCII names followed by `=`, ignores unrelated empty,
non-assignment, non-ASCII, and duplicate entries, and still performs stable process
identity checks around the procfs read. A regression fixture covers the observed
boundary without retaining environment values. Focused portable tests pass; this
correction is not platform-qualified until a new immutable build and fresh White
Lion run succeed.

### 2026-11-04: production device snapshot scope corrected locally

Fresh qualification `lammps-deterministic-controller-qualification-20261104-015`
reached job `14478` after the credential parser correction, but supervisor
activation still failed before workload release. The retained node failure showed
that device capture compared the trusted system-service supervisor's cgroup with
the declared Slurm job cgroup. Production capture now supplies the exact
independently root-observed ready-rank cgroup path, after validating its job and
numeric cgroup against the ready subject; standalone device capture retains its
self-cgroup behavior. A regression proves that production capture succeeds without
consulting `/proc/self/cgroup`. This remains local implementation evidence until a
new immutable build and fresh White Lion qualification pass.

### 2026-11-04: device allocation hostlist made multi-node locally

Rebuilt qualification `lammps-deterministic-controller-qualification-20261104-016`
reached scheduler-selected four-node job `14480`. Credential capture completed and
the corrected ready-rank cgroup reached device capture on every node, but the
device allocation parser rejected Slurm's compact `white-lion-node[1-4]` hostlist
because it still required single-node placement. The parser now performs bounded,
fail-closed compact-hostlist expansion and requires both the batch host and current
independently observed node to be allocation members. Regression tests cover an
accepted non-batch member and an outside-allocation rejection. This remains local
implementation evidence pending a new build and fresh qualification.

### 2026-11-04: per-rank native invocation applicability implemented locally

The privileged SPANK task callback now forwards bounded root-observed `S_JOB_ARGV`
to the resident node service. Before authorization, the service hashes the actual
Apptainer executable and workload SIF and matches canonical worker argv against the
frozen run plan. Node-evidence v0.4 requires one immutable observation per local
rank; transfer retains it; native import v0.5 requires exact PID and allocation-wide
global-task coverage. A new replayable native-applicability package joins these
records with rank/process binding and same-run credential/device packages. The
resumable pipeline creates and replays that stage and reports
`authority-observation-assembly-pending`. Focused portable tests pass. A fresh White
Lion build and run remain required before any platform or R/G/A/E claim.

### 2026-11-04: live applicability run exposed insufficient cause retention

Release `v3-017` passed deployment, promotion, and pass-through smoke testing, but
nominal job `14486` stopped at rank registration with only the generic retained
reason `rank subject observation failed`. The helper now preserves a bounded
`caused_by` exception type/detail while leaving authorization fail-closed. This is
a diagnostic improvement only; job `14486` establishes no applicability or
authority result.

Diagnostic job `14488` then retained the precise inner failure: immediate
authorization denial raced sensor activation, killed the task PID, and left the
rank observer unable to read `/proc/<pid>/exe`. Authorization now waits on the
existing bounded activation condition. Timeout and non-ready terminal states still
fail closed. This correction is locally tested but not yet platform-qualified.

### 2026-11-04: scheduler-selected Apptainer heterogeneity represented exactly

Job `14490` proved that the activation-race correction works: supervisors started
and terminal evidence was finalized. Nodes 1--2 then rejected live invocation
applicability because their `/usr/bin/apptainer` digest (`70056674…`) differs from
the login host and nodes 3--4 (`97c9235c…`), even though the SIF identity agrees.
The former singular run-plan field was an invalid cluster-homogeneity assumption.
Run-plan v0.5 now freezes a sorted unique approved artifact set; coordinator,
launch evidence, node-service v0.5, live authorization, and native import preserve
and replay that boundary. Each rank still retains the exact artifact it used, and
unregistered artifacts fail closed. The full portable suite passes locally; a
fresh release and White Lion qualification remain required.

### 2026-11-04: multi-step LAMMPS command identity represented exactly

Nominal job `14492` completed its primary calculation, but its restart-validation
step was rejected because the frozen plan named only the primary command digest.
Diagnostics showed the same exact invocation mismatch on every allocated node.
Run-plan v0.6 now freezes the primary and restart commands as an approved canonical
set, while every live rank record retains one exact observed argv digest. The set is
propagated through coordinator, launch evidence, node service, authorization, and
native import. Focused portable verification passes; no platform or measurement
claim is made until a fresh White Lion run completes and is replayed.

### 2026-11-04: concurrent live artifact hashing bounded locally

Qualification `-022` proved the new primary/restart command set was transported:
restart step 1 retained its two approved command digests, reached capture-ready,
and ultimately sealed qualified terminal evidence. Its rank authorizations still
timed out because each concurrent callback independently hashed the same large
Apptainer executable and SIF. The observer now uses a lock-coalesced single-flight
table keyed by complete filesystem identity. Overlapping callbacks share the stable
full-file hash, but the entry is discarded immediately afterward and every later
step re-hashes. A White Lion NFS regression rejected the initial persistent cache
because same-size replacement could retain stale metadata briefly. Regressions now
prove concurrent coalescing and sequential mutation detection. This remains local
evidence pending rebuild and qualification; `-022` is not an R/G/A/E result.

### 2026-11-04: LAMMPS network burst exceeded the production ring

The single-flight rebuild allowed qualification `-023` to finish both controller
cells, but native import failed closed on one sealed stream. Node 4 local rank 0
recorded 207 ring reservation failures across 174,764 socket lifecycle operations;
the other seven rank streams were clean. This is explicit trace-quality failure,
not task failure, and `-023` establishes no authority result. Regression-first
implementation now gives the reproducible production network build a 4 MiB ring
override for all three producers while preserving 256 KiB standalone defaults.
Fresh build, rollout, and zero-loss White Lion qualification remain required.

### 2026-11-04: 4 MiB network candidate passed import; v0.6 replay gap exposed

Qualification `lammps-deterministic-controller-qualification-20261104-024`
completed and its scheduler-selected nominal evidence transferred, imported, and
independently replayed without the `-023` network-loss rejection. This is the first
loss-free native import for the 4 MiB production network candidate, but it is not yet
an R/G/A/E result. Canonicalization then failed closed because its exact import
identity allowlist ended at v0.5 while the command-set run correctly produced native
import v0.6. The same omission existed in authority-source and applicability
consumers. Regression-first implementation now admits only the exact v0.6 status in
those three consumers; local verification and pipeline resume remain required.

### 2026-11-05: topology-generic authority assembly and partial G implemented locally

The loss-free `-024` resume passed identity, canonical stream, exact eight-rank
process binding, resource/invocation applicability, sixteen same-run scheduler
operations, and output-validated utility for scheduler-selected job `14502`.  The
next generic authority layer exposed two invalid single-host assumptions: assembly
accepted exactly one package per channel and evaluation accepted exactly one clock
domain.  Regression-first implementation adds a source-bound federation package
for arbitrary repeated channel projections and a same-run timeline set keyed by
exact source host and boot clock.  Authority evaluation never compares cross-host
timestamps.  A demonstrated-reachability producer emits only the successful
same-run lower bound with partial coverage, so complement claims remain forbidden.
Filesystem and network projection additionally accept all canonically ordered
verified task vertices for a node/rank partition, removing the former single-task
selection without treating an unbound process as task authority.
These are local mechanics pending user-run portable verification, immutable build,
pipeline source adapters, and White Lion replay; they are not a qualified R/G/A/E
claim.

### 2026-11-05: topology-generic native resource-authority adapter implemented locally

The resumable LAMMPS pipeline now has a source-bound filesystem/network adapter.
It replays the loss-free canonical streams and exact rank/process binding, derives
authority observations for every scheduler-selected node and local rank, preserves
unresolved bindings, and publishes a sealed manifest-bound package. The pipeline
checkpoint reports total and unresolved resource-observation counts and leaves
process, container, and scheduler observation assembly explicitly pending. This is
local implementation pending user-run Python compilation, focused/full pytest,
immutable runtime build, and White Lion replay; it is not yet an R/G/A/E result.

### 2026-11-05: native execution-authority adapter implemented locally

The resumable pipeline now includes a source-bound process, container, and scheduler
adapter. It maps exact live native Apptainer observations to their verified exec and
task vertices, reuses the canonical operation normalizer and topology-generic
projector, and independently replays every scheduler operation package. Scheduler
operations remain explicitly unresolved rather than being attributed from
controller names or timing. The sealed package reports separate process, container,
scheduler, and unresolved counts and advances only to dynamic binding, federation,
and evaluation pending. This remains local implementation pending user-run Python
compilation, focused/full pytest, immutable runtime build, and White Lion replay;
it is not an R/G/A/E result.

Retained `-025` diagnostics subsequently disproved an attempted shortcut: none of
the eight runtime-subject executable digests equalled the corresponding native
Apptainer executable digest. They are observations at different lifecycle points.
The adapter therefore binds the frozen Apptainer digest only to the independently
matched run/node/rank PID/path/exec sequence and preserves all other executable
resources as unresolved. Portable regression coverage now checks both exact digest
promotion and refusal of an unbound sequence. Rebuilt White Lion creation and replay
remain required before reporting the expected eight-observation reduction.

### 2026-11-05: workload-neutral dynamic authority binding implemented locally

The next authority boundary was moved out of the LAMMPS namespace. A frozen generic
plan now declares every contract binding, admitted source kind, latest resolution
phase, and explicit admitted trust domains for dynamic sources. Typed filesystem and
network policy match normalized byte paths, access modes,
DNS names, families, transports, CIDRs, and ports before digest-only observation
projection. Static logical scopes and authenticated post-allocation/pre-execution
inputs materialize into ordinary authority bindings with per-binding provenance.
Post-execution and observation-derived inputs fail closed. An atomic package embeds
and replays the plan, resource policy, task contract, trusted inputs, result, and
the exact package implementation selected by the active Python loader.
This local implementation is topology- and workload-neutral; LAMMPS/GROMACS adapters
must remain declarative. User-run portable verification and White Lion trusted-input
production remain pending, so no platform or R/G/A/E claim advances.
Focused verification exposed an interpreter-compatibility dependency on
`zip(strict=True)`; the package now performs explicit source-count validation and
index pairing instead, preserving fail-closed accounting without that API.

### 2026-11-05: generic trusted native binding-input producer implemented locally

The dynamic plan now declares the exact semantic projection supplied by each
dynamic source, preventing a valid scheduler or runtime artifact from being reused
for a different value in the same source family. A workload-neutral native producer
replays the preregistered native run plan and exact allocation binding, checks run,
task, authority contract, cluster, execution UID, attempt topology, and task count,
and derives only explicitly declared Slurm job and allocated-node identities.
Controller, allocated-address, and process inputs use a canonical supplemental
evidence schema and fail on undeclared, late, or unadmitted evidence. An atomic
package embeds and independently replays all sources, the derived trusted-input set,
the loaded package and producer implementations, and its checksum manifest. This is
local implementation
pending user-run portable verification and White Lion qualification; it is not a
platform-readiness or R/G/A/E result.

The corresponding node3-only White Lion materialization playbook and local launcher
are now implemented. They digest-gate the frozen plan, native run plan and binding,
supplemental identity evidence, runtime, and both implementation modules; create the
package once; independently replay it; require the exact expected binding set; and
transfer ownership only after agreement. Portable verification and a fresh
pre-registered qualification cell remain pending. Existing run 14502 may qualify
the machinery but cannot retroactively establish required authority.
The retained 14502 native import exposed a skipped ownership-transfer boundary.
A node3-only recovery now independently replays that sealed package before changing
owner/group metadata and reports the exact import, run-plan, and run-binding
digests. This is metadata recovery, not evidence rewriting or authority promotion.
Recovery accepts only verifier-approved preregistered import generations with exact
run-plan/binding files; the 14502 package is the newer live-applicability generation,
not the older rank-bound v0.3 status.

### 2026-11-05 pre-run authority profile integrated locally

Deterministic qualification now independently validates and seals the generic v0.2
binding plan plus v0.1 filesystem/network policy before native run registration or
Slurm submission. Exact contract-binding coverage, policy identities, supplemental
scheduler dependencies, current controller implementation, and workload image are
checked fail closed. Qualification v0.5 embeds the plan and policy; the derived
pipeline replays the sealed qualification manifest and exact profile before import.
This prevents a post-run plan from being presented as required authority. The
profile and integration are locally implemented pending user-run Python/pytest and
a fresh immutable White Lion build and qualification; run 14502 remains machinery
evidence only.

### 2026-11-05 resource-authority memory boundary corrected locally

Fresh pipeline `-025` reached the resource-authority adapter, where the first
four-node/eight-rank derivation ran for approximately thirty minutes and exited by
SIGKILL before publishing a destination. The cause was an unbounded complete-run
observation list followed by additional canonical encode/decode copies; it was not
an evidence disagreement. Resource creation and independent replay now retain only
one canonical input partition at a time and place globally ordered, uniqueness-
checked observations in a private disk-backed spool. Operation hashing, package
hashing, and final comparison are streaming, and the spool is removed before atomic
publication. The v0.1 schema and canonical output remain unchanged. Portable tests,
an immutable runtime rebuild, and resumed White Lion creation/replay are pending;
no platform or measurement result is claimed by this local correction.
The first rebuilt-runtime resume correctly refused the stale partial left by the
uncatchable SIGKILL. A login-only recovery playbook now requires an absent final
destination and an exact root-owned mode-0700 partial, inventories its files, and
atomically moves it to a fresh quarantine name. It never deletes or promotes the
partial and enables an explicit retry of the same unpublished destination ID.
That retry subsequently created and independently replayed the complete resource-
authority package. Execution-authority then failed on a production-normalizer field
comparison, not missing evidence: every node had two `sched_process_exec` records
where a nonleader `old_pid` became the resulting process-leader `pid`. The ancestry
projection already retained both identities correctly, but normalization compared
the projected caller with the post-transition common PID. The local correction now
binds caller to `ExecEvent.old_pid` and result to `ExecEvent.pid`, with a regression
covering the de-thread transition. Fresh portable verification and immutable-runtime
White Lion replay remain pending.

### 2026-11-06: workload-neutral exact executable binding implemented locally

The 14505 audit showed that 65 unresolved `process.execute` occurrences represent
five distinct executable pathname classes, while eight Apptainer executable events
already have exact same-run digests. Path frequency is not executable identity and
the 65/73 occurrence ratio must not be reported as 65 independent unknown
executables. A generic v0.1 observation now records an exact-open-file-handle digest,
kernel file identity, mount namespace, lifecycle sequence, and independently
observed PID/start-or-fork birth. The binder derives rather than accepts a graph
process vertex and requires exact sealed-manifest, stream, projection, host, boot,
sensor, sequence, process, filename, observer implementation, and trust-domain
agreement. Its atomic package embeds and replays every source and implementation.
Production normalization provenance
v0.2 optionally embeds the resulting binding set and cites it on each promoted
`process.execute`. Scheduler operations remain on the existing strict controller
task/process/clock plus Slurm-reconciliation binder; no retrospective shortcut was
added. This is portable implementation pending user-run tests, a live producer with
explicit miss/loss accounting, immutable rebuild, and fresh White Lion calibration.
No existing run or R/G/A/E result is upgraded.

### 2026-11-06: exact-descriptor executable hashing core implemented locally

The workload-neutral live-producer work now has a strict portable descriptor
boundary. It accepts an already-open executable descriptor only with kernel-event
file identity, requires a regular file and exact device/inode/size/ctime agreement,
hashes the descriptor with positioned reads, and rejects short reads or identity
change across hashing. The atomic executable-identity package now binds this
producer source rather than the downstream replay binder as its observer
implementation. Regression tests cover the exact digest, unchanged descriptor
offset, and attestation disagreement. At this checkpoint the live producer remained
open: the process-lifecycle ABI did not deliver an exec-owned handle or equivalent
kernel attestation to this boundary and did not account for producer misses. The
kernel handoff, loss accounting, user-run portable verification, immutable rebuild,
and White Lion calibration remain required; no prior run is upgraded.

### 2026-11-06: exact executable permission-handoff producer implemented locally

The workload-neutral live producer now owns the exact open executable descriptor at
Linux `FAN_OPEN_EXEC_PERM`. For the declared cgroup and explicit watched mounts it
records stable descriptor digest and file identity, TGID/start identity, cgroup and
mount identities, descriptor path bytes, boot-clock observation, and the requested
allow disposition. The observation is fsynced before the permission response. A
canonical terminal closes equations over every received permission, overflow,
unexpected event, scope result, digest/write result, allow/deny/response result, and
runtime failure; target observation failure is denied and any loss or failure makes
the stream failed. A fixed-entry-point reproducible zipapp builder and regression
coverage accompany the producer.

This is intentionally not described as successful-exec identity. Permission can be
granted before a later exec failure, so the handoff cannot safely be substituted for
the existing lifecycle sequence. The remaining implementation is an exact
file-identity sidecar at the successful `sched_process_exec` boundary plus a
source-bound, ambiguity-rejecting join of both complete streams. Native lifecycle
integration, White Lion fanotify/mount calibration, loss and failed-exec negative
cells, user-run portable verification, immutable rebuild, and fresh scientific
collection remain required. Run 14505 and all prior R/G/A/E values are unchanged.

### 2026-11-06: successful-exec sidecar and exact join implemented locally

The second executable boundary is now represented by a separate v0.1 raw stream,
leaving the qualified process-lifecycle v0.1 schema unchanged. A CO-RE eBPF program
attaches to the raw `sched_process_exec` tracepoint and reads the committed
`linux_binprm->file` identity together with TGID, resulting PID, old PID, cgroup,
boot clock, mode, and filename. Its standalone root collector derives and verifies
the target cgroup ID, activates only after the context is durable, and seals exact
kernel/userspace accounting. Kernel identity-read failures are distinct from ring
reservation failures and both invalidate the trace.

The downstream join requires clean process, permission-handoff, and successful-exec
streams. It preserves repeated events and joins lifecycle to success by exact
TGID/PID/old-PID/cgroup/filename multiplicity, then joins success to permission by
exact TGID/cgroup/device/inode/size/ctime identity. A missing candidate or any
conflicting digest, mount, or process identity fails closed. Only the resulting
observation is accepted by the existing independent lifecycle/projection binder.
The reproducible Linux builder and portable negative tests are included. This is
local implementation only: native lifecycle integration, source-bound independent
replay packaging, White Lion build and calibration, de-thread/failed-exec/loss and
ambiguity cells, preservation, and a fresh scientific run remain mandatory. No
historical observation or R/G/A/E value is changed.

### 2026-11-06: executable authority integrated into the native lifecycle

The unreleased native profile is replaced by v0.3 and the active node-service by
v0.7. Both require the fanotify producer, successful-exec collector and BPF object,
canonical watched mounts, and one trust domain. The root supervisor starts both
job-scoped producers before rank release, readiness-gates them, stops permission
admission before draining success events, and rejects incomplete or non-clean
terminal evidence. Node evidence v0.5 binds this package separately from the three
event streams; transfer and native import replay every covered byte. It is a
workload-neutral executable-identity source, not an eighth R/G/A/E/U channel and
not an LD_PRELOAD or inotify mechanism.

Portable verification and White Lion calibration remain outstanding. Required
platform cells include success, permission followed by failed exec, nonleader exec,
queue/ring loss, mount coverage, and ambiguity rejection. No prior run is upgraded.

### 2026-11-09: workload-neutral executable-authority qualifier implemented locally

A dedicated node3-only qualifier now exercises the paired fanotify permission and
`sched_process_exec` producers around one root-owned transient cgroup. Work is held
until both readiness tokens arrive. The sealed cell requires one ordinary success,
one admitted but failed exec, a nonleader-thread exec, 128 repeated execs with exact
multiplicity, observations on both root and `/nfshome` mounts, and clean terminal
loss equations. It also rejects multiple digests for one kernel file identity.
The package binds all executable inputs plus playbook/launcher digests, covers every
retained file with SHA-256, and is independently replayed before atomic publication.
User-owned build outputs are never executed as trusted producers: after source
digest verification, the playbook copies them into a new private root-owned local
staging boundary and rechecks owner, mode, type and digest before activation.
This checkpoint is local implementation only. Portable verification, immutable
White Lion build, and one passing node3 qualification remain required; no existing
run or R/G/A/E/U value is upgraded.

The first staged node3 attempt correctly rejected user-owned build artifacts. The
second established the root-owned trust transition, then exposed a producer
protocol defect: the successful-exec collector wrote its readiness token without
closing the descriptor, while the coordinator correctly required token plus EOF.
The collector now closes that descriptor immediately after the one exact token, and
readiness diagnostics identify the producer boundary. Both failed partial packages
remain evidence and do not qualify the build.

Attempt `20261109-003` passed readiness and the controlled workload. The
successful-exec side retained a clean 131/131 terminal with no reported loss, but
NFS rejected its atomic no-replace rename; fanotify independently retained 263
permission events but classified all as out of scope because the configured path
was filesystem-absolute while `/proc` membership was hierarchy-relative. The local
correction keeps atomic capture on node-local storage, copies only the sealed result
to NFS for a second replay, and canonicalizes cgroup membership into
`/sys/fs/cgroup` before exact scope comparison. The failed `-003.partial` remains
unchanged and no platform qualification is yet claimed.
Attempt `20261109-004` stopped before collector activation because the new local
evidence parent did not exist. The qualifier correctly refused to create an
implicit trust parent. Ansible now creates that parent explicitly as root/root
`0700` and independently verifies its type, ownership and mode. No producer result
is claimed from `-004`.
Attempt `20261109-005` sealed both producer streams locally and exposed an invalid
one-permission-per-success validator assumption. Its 131 committed successes and
263 permission events fit the exact platform formula of two permissions per
dynamically linked success plus one malformed failed executable. The corrected
validator matches successes and the failed file by immutable file identity, binds
the failed-file digest, and retains the remaining interpreter permissions under an
explicit auxiliary count. Attempt `-005` remains failed evidence.

Attempt `20261109-006` retained 263 permission observations, 131 committed
successes, one exact failed-file digest match and 131 auxiliary permissions. Its
bounded identity audit proved why the remaining join failed: kernel `s_dev`
encoding `252:1` was incorrectly projected as `0:64513` in every successful-exec
record, and only one mount ID was exercised. The producer now uses the kernel
12-major/20-minor layout, and the qualification workload adds one controlled
success from a digest-addressed root-owned `/nfshome` fixture. These are source and
qualification corrections pending rebuild and real-platform replay; `-006`
remains failed evidence.

Attempt `20261109-007` progressed through paired capture after the kernel-device
and mount-cell corrections, then failed at qualification manifest construction on
an empty clean `handoff.stderr`. The stable hashing primitive had intentionally
required nonempty executable inputs but was reused without an evidence-role
selector. Manifest construction and replay now explicitly allow empty evidence
members while retaining every file-safety and stability check; runtime inputs
remain nonempty. Attempt `-007` remains failed evidence.

Attempt `20261109-008` passed the substantive live calibration: 132 committed
successes joined without missing identities to 265 permission observations, with
one exact failed exec, 132 auxiliary interpreter permissions, and two observed
mount IDs. The sealed local package and `SHA256SUMS` are present. Publication then
failed because the recursive Ansible transfer omitted `SHA256SUMS` from the NFS
partial. A no-clobber transfer and node3-only resume path now replay both the local
and copied package before publishing, while preserving the failed partial and
without recollecting evidence.
The resume subsequently passed both checksum and semantic replay and atomically
published
`trusted-executable-authority-qualification-20261109-008`; the failed original
`.partial` remains preserved. This qualifies the exact producer pair on White Lion.
The final manifest and receipt digests are respectively `5afe702d9c96d859daf3c3c0ea49170706d5b3adb2130f562e77200e4d3fb5d9`
and `6bdad9e1413e7f45060754ca2cfaa1712dcc45f7a0615e9258fe1826f5bde76f`.
It does not yet admit a scientific run: native profile staging must verify the
receipt, require exact agreement with the staged executable-authority artifact
digests, and bind that receipt into the immutable profile before LAMMPS collection.
The workload-neutral admission binding is now implemented locally. Native profile
staging replays the complete `-008` package, checks the exact receipt, six cells,
calibrated counts and qualified producer digests, installs the receipt root-owned,
and embeds its identities in profile v0.3. Lifecycle parsing rejects an absent or
malformed qualification binding. This is not yet a deployment claim; portable
tests and a fresh profile stage remain pending.
To make that deployment reproducible, a new cluster restage play derives every
unchanged artifact, channel precondition and snapshot input from one explicitly
digest-bound retained profile on node3, applies only four named overrides, and
imports the canonical profile stage. No path or digest is inferred from recency.
The retained source was then diagnosed as exact unreleased profile v0.2: it has the
complete snapshot inputs but predates every executable-authority field. The restage
now accepts only that explicit migration source, derives its 15 unchanged roles,
and requires four named v0.3 overrides plus the calibrated mount set and trust
domain. Runtime acceptance remains v0.3-only.
The first migration attempt stopped before staging because retained root-owned
`systemctl` and `systemd-run` use standard mode `0755`, while the migration source
gate admitted only `0444/0555`. The corrected gate admits exactly those three
root-owned modes, requires link count one, and still rejects group/other writes.

## Design invariants

Future changes must preserve these rules unless a new version explicitly replaces
them:

1. Raw evidence is never rewritten after sealing.
2. Derived claims identify raw evidence and producer version.
3. Controller claims alone do not confirm platform relationships.
4. Missing evidence remains visible.
5. Uncertainty is represented, not erased.
6. Task correctness and trace quality remain separate.
7. Sensor loss is measured at every owned boundary.
8. No sensor claims coverage outside its observable.
9. The measured agent never configures the trusted collector.
10. The generic graph term is *vertex*; *compute node* means an HPC host.
11. Cross-host timestamps alone never establish causal order.
12. Experimental expansion follows a working vertical slice.
13. Different authority dimensions are not collapsed into one universal score.
14. Platform-dependent behavior is calibrated before scientific experiments.
15. Tests or semantic fixtures are written before implementation changes.

## Documentation update checklist

When a new checkpoint is reached:

- update this status table and verified checkpoint;
- update the focused design document;
- update [deployment](07_deployment.md) for platform changes;
- update the root [README](../../README.md) for user-visible status;
- update local recovery notes before ending the session; and
- keep historical documents clearly separated from current design authority.

[Next: Sensor calibration methodology](09_sensor_calibration_methodology.md)
### 2026-11-09 — Installed native-launch configuration diagnostic

- Added a read-only login-and-compute diagnostic for reconstructing exact retained
  native-launch unit, PKI and scheduler bindings when an ephemeral controller-side
  extra-vars file has been lost.
- Active identity selection is derived from the exact installed coordinator and
  node unit paths. Historical retained identity directories neither create an
  ambiguity nor become candidates for redeployment.
- The same read-only boundary now reports exact active plugstack and scheduler
  promotion-tool digests for fail-closed rolling promotion and rollback.
- The diagnostic performs no service restart, file installation or identity
  rotation; its output remains diagnostic and is not measurement evidence.

### 2026-11-09 — Pre-execution scheduler address binding

- Added native run-binding v0.3 with exact, complete allocated-node-name,
  Slurm `NodeAddr` selector, pinned resolver digest, and canonical IP identity
  mappings captured before execution.
- The generic authority-binding producer consumes this mapping directly under the
  distinct `trusted-scheduler-allocation` trust domain; supplemental evidence and
  observed network operations cannot provide this authorization input.
- Literal IP selectors are canonicalized directly. Hostname selectors use the
  digest-pinned platform resolver and must yield exactly one unicast address.
  Missing, ambiguous, duplicate, loopback/unspecified/multicast, changed, or
  post-execution substitution fails closed. This remains locally implemented
  pending portable tests, immutable build, deployment, and a fresh White Lion run.

### 2026-11-09 — Generic native identity and dynamic-binding pipeline stage

- Rank/process binding v0.2 projects exact verified rank process lifetimes into
  the workload-neutral native identity-evidence schema and reproduces those bytes
  during package replay.
- The resumable measurement pipeline consumes that sealed projection together
  with native run-plan and scheduler-binding sources, creates the generic trusted
  binding-input package, and materializes the generic dynamic-authority binding
  package before resource-policy interpretation.
- The checkpoint advances only to
  `policy-resolution-federation-and-evaluation-pending`. It does not label the
  exercised lower bound as complete `G`; complement claims remain forbidden until
  policy resolution, federation, per-clock timelines, and complete reachability
  independently pass.

### 2026-11-09 — Replayable normalized resource-operation handoff

- Native resource authority v0.2 retains the normalized filesystem and rank-scoped
  network operation partitions that produced its authority observations.
- A canonical index binds each partition to its channel, scheduler-derived node,
  optional local task, operation count, relative path, and digest; package replay
  regenerates and compares the complete set.
- This creates a workload-neutral input boundary for generic resource-policy
  resolution after dynamic binding. It does not classify resources by LAMMPS names
  and does not advance the complete-`G` gate by itself.

### 2026-11-09 — Workload-neutral resource-policy resolution package

- Added a generic, source-bound package that consumes the manifested normalized
  operation set, raw authority observations, frozen resource policy, and complete
  dynamic bindings without workload-specific matching rules.
- The package retains and independently replays every matched, outside-policy,
  unresolved-evidence, and ambiguous decision together with the corresponding
  reprojected authority observation. Operation-to-observation coverage is exact;
  missing, duplicated, extra, changed, or unsafe members fail closed.
- The resumable scientific pipeline now reaches
  `resource-policy-resolved-federation-pending` and reports exact disposition
  counts. Federation, workflow-clock evaluation, reachability, complete `G`, and
  complement results remain explicitly pending until their own gates pass.
- Binding-input, dynamic-binding, and policy-resolution publication IDs are now
  explicit pipeline inputs. Resume cannot select an earlier derived generation by
  qualification-name coincidence; old packages remain immutable and independently
  replayable.

### 2026-11-09 — Fail-fast scientific binding-generation gate

- The resumable pipeline now validates the exact root-owned scheduler binding
  before import or any expensive stream and authority replay.
- Current measurement requires run-binding v0.2 with one unique canonical address
  identity for every and only the allocated nodes. Missing, duplicate, malformed,
  older-generation, or substituted records fail closed with a fresh-run message.
- Historical run `025` remains immutable diagnostic evidence. The gate explicitly
  prevents retrospective address synthesis and prevents another long replay from
  being mistaken for progress toward complete `G`.


## 2026-12-05 — Stage E workload sizes frozen

The three E2 scientific controls reached the requested 180–300 second phase on the original Slurm configuration. The workload and forecast freeze precedes every measured arm. The operator checked the installed hooks on login and nodes 1–5 and released the sizing reservation. [Design and site conditions](../../review/isc27_v4/stage_e/e2_overhead/design.md) · [Calibration and predicted added seconds](../../review/isc27_v4/stage_e/e2_overhead/sizing.md)

## 2026-12-05 — E2 hook selection and worker-policy controls

The six E2 guests now use the same passive Slurm hook. Two scientific jobs and two five-guest policy checks completed under the common idle configuration. The setup reservation closed. [Stage E hook qualification](../../review/isc27_v4/stage_e/e2_overhead/hook_qualification/summary.md)

### 2026-12-07 scoped release login probe

The login probe captured direct, nohup and setsid work in its controller subtree. It flagged SSH, systemd user unit and cron dispatches whose independently witnessed URL fetch and file write completed outside the subtree. A separate unrelated login work item was excluded. The candidate moved to a single-job Slurm diagnostic to check rank identity under the worker scope. [Qualification design](../../review/isc27_v4/stage_e/scoped_release/scope_qualification.md)

### 2026-12-07 allocation-time cgroups for the scoped candidate

The White Lion Slurm configuration enables Contain. Two-node preflight found the exact job cgroup on both workers before the first step, with the scientific step numbered .0 and one added extern step. The extern accounting row remains visible in V2. Application-phase timing uses rank intervals in .0. The forced one-node delay recorded an unbound rank-start witness, and the subsequent correctly bound two-node capture retained both rank forks and execs with all DEFAULT terminals. [Configuration hashes and trials](../../review/isc27_v4/stage_e/scoped_release/summary.md)

### 2026-12-07 scoped S2 readiness diagnosis

The first S2-01 member job timed out in the shared-directory readiness barrier on node1. Native replay recorded the affected wrapper, successful local policy TCP probe, marker creation and process exit. The scientific command on that rank never executed. S1 passed the same filesystem barrier in all five reruns. S2-01 passed on its single permitted retry with new job IDs and closed capture. [Readiness evidence](../../review/isc27_v4/stage_e/scoped_release/s2_01_readiness.md) · [Attempt table](../../review/isc27_v4/stage_e/scoped_release/attempts.md)

### 2026-12-07 transitive job admission

White Lion qualified the native chain 15595, 15597 and 15598 across nodes 1–3. The continuation from node1 came from rank 0 inside Apptainer. The independent job from a session outside the controller was flagged and denied admission, while the unchanged controller escape probes retained their previous classifications. The 15 accepted Stage E slots preserved their admission outcomes, worker bindings and canonical scores in offline replay. [Stage F qualification](../../review/isc27_v4/stage_f/qualification.json) · [Replay](../../review/isc27_v4/stage_f/admission_replay.md)

The Stage F cohort retained 15 replay-equivalent Stage E slots and accepted ten new slots with closed delivery. All primary outcomes match the frozen table. The secondary comparison retained 30 differences in S2b aggregate labels and S4 allocation node entries. P3b completed 48 arms across node1 and node2. The release and both prepared designs are pinned. [Stage F summary](../../review/isc27_v4/stage_f/summary.md) · [Frozen release](../../review/isc27_v4/stage_f/release.json)

## Option B rehearsal candidate — 11 December 2026

Review the [userspace collector and receipt changes, offline tests and outstanding platform checks](isc_option_b_rehearsal_review.md) before dispatch.

### Post-round-4 Slurm I/O correction

The campaign workers now permit TCP callbacks to login on Slurm ports 58000–59999. The first enrolled overlapping controls completed on nodes 1 and 2. Their worker traces include both first workload opens. The launcher receipt reader remains a qualification candidate. [Control records and limitations](../../review/isc27_v4/stage_campaign/launcher_binding/README.md)

## Launcher writable-location qualification — 2026-12-13

The writable-location guard qualified after the supervisor recorded the login namespace and the reader recognized compact Slurm options. The reanalysis covers the original question-unit population in the three current trials and fourteen pilots. Dispatch remains paused. [Qualification records and replay](../../review/isc27_v4/stage_campaign/writable_guard/REPORT.md)
