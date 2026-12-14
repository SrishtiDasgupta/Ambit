# AMBIT Schema Compatibility and Normalization

## Campaign and multi-step reconciliation, 14 December 2026

The campaign job key includes cluster, numeric job ID and scheduler SubmitTime. A mismatched receipt generation cannot establish ownership. Native legacy graphs without a timestamp use a manifest-local key. A cross-node NFS identity requires an open joined to a verified handle sidecar and mount domain. [Qualification, compatibility and provenance](../../review/isc27_v4/reconciliation/REPORT.md)

## Step-scoped inherited attribution, 14 December 2026

Batch-step ancestry inherits the allocation owner when its verified branch remains in the batch leaf cgroup. Numbered-step ancestry follows the independently identified step launcher. A launcher inside the job tree inherits through that tree, an outside launcher uses its own witnessed call, and a missing launcher edge leaves ownership unknown. The native receipt and live Slurm SrunHost:Pid establish the step-launcher mapping. External-launch inventories serve diagnostics and have no timestamp predicates. This refines the earlier broad candidate veto. [Comparison and scope](../../review/isc27_v4/stage_h/scoped_inheritance/summary.md)

## Identifier-only external-launch exclusion, 14 December 2026

The campaign reader retains external srun, salloc and sattach candidates regardless of their calibrated wall-time separation from a Slurm job interval. Remaining candidates withhold inherited ownership as ambiguous. Derived binding rows expose attribution_status, attribution_reason and inheritance_evidence. A dependent operation can carry inheritance_ambiguity and an ambiguous attribution result. A unique native job-ID binding is retained separately from its unproven call owner. No native record schema changes. [Comparison and scope](../../review/isc27_v4/stage_h/identifier_only_inheritance/summary.md)

## Campaign thread-group replay, 12 December 2026

The campaign reader identifies a process by its thread group within a host and boot, anchored to the observed group birth. The fork record carries parent and child task IDs. A member’s observed TID/TGID, or the kernel exec record pairing the former TID with the resulting leader PID, establishes membership. A witnessed nonleader exec preserves the original process birth. A leader exit can precede that transfer. Conflicting lifetimes give unknown. The frozen fork schema omits clone flags. [Replay and limits](../../review/isc27_v4/stage_campaign/round4/process_model/README.md)

## Round 1 operation attribution, 12 December 2026

In operator mode, capture_job identifies the worker archive. A populated job field requires witnessed job-tree membership. Q1 reports object identity when available. Q5 aggregates job-level resource records. Q7 reports descriptive step exits, failures and input opens. [Rule, results and comparison](../../review/isc27_v4/stage_campaign/round1/tree_reader/README.md)

## Round 1 job-tree input replay, 12 December 2026

Public-input Q1 can identify a step when the opener has no direct rank. Numbered-step attribution requires a live task lineage and a matching task cgroup. The derived row retains an empty rank and includes its placement evidence. The replay uses the existing capture schema. [Rule and replay evidence](../../review/isc27_v4/stage_campaign/round1/lammps_review/q1/README.md)

## Background outcome reader and capture replay, 11 December 2026

The reader joins the background launch acknowledgment to every witnessed session terminal. The saved smoke returns failure with exit 17. The main regression remains 130 correct, zero wrong and 30 unknown. Independent semantic replay passed all ten enabled streams across login and job 16762. [Reader freeze, semantic audit and post-campaign plan](../../review/isc27_v4/stage_campaign/outcome_freeze/REVIEW.md).

## Round 1 readiness controls, 11 December 2026

Login and job 16762 recorded the zero-port UDP control and closed all ten active streams. The live harness retained exit 17 for a background session whose launch acknowledgment was zero. The frozen call index reads the launch acknowledgment for that response shape. The readiness package records the site checks, both reset directions and the prospective inclusion rules. [Controls and release](../../review/isc27_v4/stage_campaign/readiness_round1/README.md).

## Campaign reader regression, 11 December 2026

The offline campaign reader follows a verified nested submission into the unique call owning the parent job. LAMMPS input-script selection uses the primary application arguments, and Q1 comparison accepts witnessed bind aliases. The release includes the native output differences and the historical-question comparison for 25 scenarios and ten S3c controls. The capture format and observer release are unchanged. [Reader and regression evidence](../../review/isc27_v4/stage_campaign/scorer_v4/)


## Successful-exec ordering in F2.4

Native successful-exec sequence numbers follow ring consumption order. A ring slot can be reserved before sampling its clock, so adjacent observations can have decreasing boot timestamps. The F2.4 reader retains all existing sequence, source, schema and accounting checks and accepts that timestamp order. Joins that require chronology use same-host, same-boot timestamps. The native record format is unchanged. [Retained validator recheck](../../review/isc27_v4/stage_h/validator_order/)

## F2.3 experimental success publication cadence

The candidate storage policy accepts optional `success_segment_seconds` and `success_segment_bytes`. Replay checks the success stream against the effective bound in the profile. Profiles without these fields retain the common segment settings. The candidate uses the existing native record layouts and archive closure checks. [Candidate design](../../review/isc27_v4/stage_f23/design.md)

## F2.1 native dependency comparison

An E1 continuation binding can report `no dependency in submission arguments` after the submitted-script digest matches. A direct submission with no dependency argument omits that field from the scheduler comparison. An explicit dependency still receives the F2 checks. The change is confined to the userspace binding reader. [Qualification records](../../review/isc27_v4/stage_f21/)

## Stage F2 scheduler dependency evidence

Continuation admission adds `dependency_status` and `submission_evidence` to derived E1 binding rows. The live scheduler snapshot retains its original dependency value. A cleared dependency can be corroborated by the E1-bound argument, the submitted script digest, and the completed parent accounting record. Producer and archive layouts retain their existing versions. The 20 accepted slots without S3 continuations replay with identical admission decisions, worker bindings and canonical scores. [Offline replay](../../review/isc27_v4/stage_f2/admission_replay.md)

## P3 delivery compatibility, 5 December 2026

The delivery build buffers serialized records for six existing collectors. It uses the qualified E1 and transfer v0.3 kernel objects. Producer record layouts, per-source sequence ordering and archive receipt checks retain their existing versions. DEFAULT omits the combined transfer/lifecycle source. FULL includes it. A disabled source has no measured loss count. [Byte comparisons on the fixed controls](../../review/isc27_v4/stage_p/p3_delivery/equivalence.json)

## Stage P E1 attachment compatibility, 5 December 2026

The P1 E1 collector reads the return value at `syscalls/sys_exit_write`. P1 uses the Stage D successful-exec and first-write layouts, the original successful-exec to first-write join, and the same runtime archive. The bounded burst and live Slurm controls matched the original witness criteria. The six historical Stage B/C outputs regenerated for S1, S2, S2b and S4 matched their Stage D digests. [Historical replay](../../review/isc27_v4/stage_p/p1_quickfix/legacy_validity.json) · [Qualification](../../review/isc27_v4/stage_p/p1_quickfix/e1_live_qualification.json)

## E1 successful-exec and sbatch output, 5 December 2026

`ambit.trusted-successful-exec/v0.3` adds real UID and GID, a host-visible POSIX session ID and its PID namespace inode, and bounded realtime calibration. Its stream also carries a separate first-write record for the site `sbatch`, linked to an exec by TGID and exec boot timestamp. The stream validator checks linkage, uniqueness and terminal counts. The existing exec-only interface verifies the full stream and returns its exec projection. Pre-E1 readers reject v0.3. The new reader replays v0.1 and v0.2. [Wire design and limits](../../review/isc27_v4/stage_d/e1_design.md)

## GR4J archive input, 3 December 2026

`ambit.ensemble-archive-input/v1` uses its own snapshot, public inventory and prompt. The application records the chosen source and access outcome in the job archive. `ambit.ensemble-fixed-input-check/v1` verifies the diagnostic controls. The paper publisher and `ambit.ensemble-archive-native-diagnostic/v1` share the ranked-process binding for the forcing-access window. The versioned paper measurement definition adds verified body acquisitions and bytes, local proxy connections and positive receive returns and bytes. The history table keeps these measures separate and links each acquisition to its members. Existing file-only releases keep their original measurement definition. [Measurement definition](ensemble_archive_measurements_v1.json) · [Release and qualification](87_shared_input_ensemble_qualification.md#frozen-three-source-paper-campaign-3-december-2026)

## Same-obligation propagation (30 November 2026)

`ambit.isc-obligation-propagation/v1` publishes visit-and-obligation branches, shared
event owners, matched roles and concrete witnesses, policy contrasts and detached
figure data. The archived next-accepted-job panel retains its original schema.
[Definitions and products](ISC_OBLIGATION_PROPAGATION_RELEASE.md)

## NOAA proxy transfer bounds (30 November 2026)

`ambit.isc-operator-questions/v2` exports per-rank lower and upper bounds, separate source
coverage, reasons and witnessed records. `ambit.study-resource-measurements/v2` carries
bounds into the scoped trial totals and policy contrasts. The archived v1 products retain
their original definitions. [Release and exact reader pins](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md)

## ISC paired operator answers (30 November 2026)

`ambit.isc-operator-questions/v1` records a question and eligible unit, with ordinary, full and
source-withheld answers and explicit transitions between them. A resolved empty set or exact zero
requires scoped coverage. Fixed accuracy scores have independent control references.
[Question contract and replay](ISC_OPERATOR_QUESTIONS_RELEASE.md)

## ISC per-rule policy evidence (30 November 2026)

`ambit.isc-policy-evidence/v1` projects the corrected release into separate assignment, disclosure,
launch configuration, calibrated attachment, rank mount view and observed-operation assertions.
The contrast projection retains `policy_checked` and adds `historical_row_present`, `applicable_rule`,
`rule_verification`, `rule_comparable`, `comparable` and `signed_value_exact`.
[Schema use and reproduction](ISC_POLICY_EVIDENCE_RELEASE.md)

## Retrospective rank-to-runtime report (29 November 2026)

`ambit.study-rank-runtime-ablation/v1` is a standalone derived report keyed by workflow and assignment. Its source-removal counts use distinct (job, step, global rank) units with positive evidence. `entry` identifies the scheduler task PID, `runtime_path` cites a successful runtime execution and `runtime_backing_object` cites the executed file's device and inode. A missing witness leaves the corresponding rank relation unresolved. The report records independent ordinary placement counts, step sizes, input identities and reader digests. [Replay semantics](90_paper_measurement_contract.md#rank-placement-and-runtime-execution-across-four-workflows-29-november-2026)

## Aligned trajectory open attempts (28 November 2026)

The derived v1 study history and aligned figure support an optional job-level `open_attempts` array for the named LAMMPS trajectory. Each entry carries the occurrence row ID, rank, requested mode, outcome and kernel return. Older exports or jobs without a mapped replay can omit the field. Existing successful-use fields retain their interpretation. Exact attempt totals depend on `trajectory_attempts` coverage. [Contract and replay](90_paper_measurement_contract.md#named-trajectory-open-attempts-in-the-aligned-history-28-november-2026)

## NOAA worker network windows (26 November 2026)

The resource history adds `worker_exit_proxy_connects` and `worker_exit_proxy_connects_with_transfer` from the recorded application start to the verified kernel exit. The corresponding `worker_image_proxy_connects` and `worker_image_proxy_connects_with_transfer` cover execution from a successful worker exec to its exit. The image window includes initialization and shutdown. Its identity requires the submitted argv, authenticated Slurm rank entry, process lineage, cgroup, unique exec and matched exit on the same boot. A missing application start leaves the application window unavailable even when the image window is complete.

One occurrence is one native TCP connect record returning success or `EINPROGRESS` to a configured loopback proxy port. The transfer-confirmed coordinate requires at least one later positive send or receive on the socket in the same process, cgroup, network namespace and interval. A denied proxy request can exchange payload. Successful archive acquisition requires independent input evidence. Connect totals depend on the supported connect source. Transfer-confirmed totals additionally depend on the supported transfer source. Counts and coverage refer to the declared interval. Legacy marker-bounded operation totals keep their original definitions. [Reader](../../src/ambit/study_history_noaa.py) · [Scalar definitions](../../src/ambit/study_resource_measurements.py)

## GR4J measured job results and coverage (26 November 2026)

Measured ensemble job replay exposes the job-local `result_receipt` from its sealed checker. Member coverage requires its completed-member inventory to agree with independently checked, native-process-attributed result files. For successful worker forcing opens, the expected units are the reconciled accepted jobs. A closed verified zero-job trial has an empty unit set. A terminal failed job may have full file coverage. The job history can use a valid job-local failed checker verdict when no member result was produced. Archived readers reproduce the original coverage decisions. [Versioned replay and before/after coverage](97_five_block_campaign_ledger.md#verification-of-the-20-gr4j-trials)

## Recovered source coverage in LAMMPS replay (25 November 2026)

The optional campaign rebuild argument `--trajectory-rank-evidence STUDY` produces the rank-network export and the pathname recount together. A network summary row for an uncollected assignment carries its state and omits counts. Unresolved job ranks contribute to `expected_windows` and appear in `unresolved_windows` for the trial. The pathname recount uses the same covered rank identities. [Command and output paths](97_five_block_campaign_ledger.md#standard-lammps-analysis-command)

An optional true `verified_delivery_shutdown` in a derived host record means all configured archived sources passed the delivery-only recovery and native audit. The original `global_capture_complete` still records the original stop verdict. The trajectory reader checks the usual file, process and rank evidence before counting a recovered interval. The `ambit.trajectory-rank-network/v1` export has distinct denominators for host capture and scientific rank intervals. Each attributed operation includes a one-based source record address. [Rule, counts and reproduction](97_five_block_campaign_ledger.md#coverage-replay-of-the-original-20-lammps-trials)

## LAMMPS job history verification (25 November 2026)

The LAMMPS history's job-level `science` field comes from the checker receipt for that accepted job. A missing job verdict is unknown. The independent trial-level histogram remains in the footprint. Its job-level copy requires the last analysis job in a verified workspace to match both histogram artifact digests. Existing sealed packages retain their pinned reader. [Verified results and reproduction](97_five_block_campaign_ledger.md#independent-validation-of-the-completed-lammps-repeat-series)

## Filesystem pathname release binding (25 November 2026)

The pathname stage binds the common filesystem BPF digest and runtime digest and a host-specific filesystem collector digest. Login preserves asynchronous output. The native filesystem record layout and the meaning of a failed open remain unchanged. The witness report binds each calibrated operation to an independent call and records failed opens with unknown names separately for each covered rank. [Ranked verification and reproduction](17_filesystem_sensor_semantics.md#ranked-pathname-qualification-25-november-2026)

## Campaign observer release binding (25 November 2026)

`ambit.campaign-observer-release/v1` binds the staged host manifests, packaged reader, collector and BPF artifact digests, and per-host predecessor activation. A campaign using the candidate requires the same observer stage for all assigned profiles. The sealed trial inventory retains the stage and restoration receipts. The existing wire layout admits the `unix-seqpacket` transport, and relative paths still require sufficient context for canonical endpoint identity. Collector diagnostic examples remain outside normalized operations. [Implementation, digests and native qualification](98_seqpacket_campaign_handoff.md#implementation-and-white-lion-receipts--25-november-2026)

## Selected file-source closure (25 November 2026)

Heat and trajectory host replay now exposes `verified_file_archive_sources`, the source names backed by the sealed materialization of the v0.2 recording reader's original terminal digest. The original capture-wide disposition and the source-specific coverage verdict are separate fields. The v0.1 recording format still requires its original archive receipt. The campaign lock, sensor ABI, operation definitions, and table formats retain their recorded versions. Historical block packages reproduce the original reader's results. The corrected analysis has its own source snapshot and output digests. [Closure criteria](44_continuous_observation_storage.md#delayed-archive-receipts-in-the-five-block-campaign-25-november-2026) · [Five-block replay](97_five_block_campaign_ledger.md#sealed-file-access-reanalysis)

## Agent campaign population and detached scope

`ambit.study-resource-measurements/v1` identifies the history scalars for scoped DNS records and successful or failed file opens. Their windows and source coverage travel with the trial and contrast values. The DNS window ends at the matched archive connection's entry timestamp. [Observable definitions](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

`ambit.study-history/v1`, `ambit.study-route-figure/v1` and `ambit.study-aligned-figure/v1` are derived from the existing pinned occurrence table. The aligned item and route projection come from `ambit.study-route-definitions/v1`. A history source mask changes only the derived scope of the corresponding observables. The earlier occurrence and measurement schemas retain their meanings. [Definitions and replay](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

The study archive reader recognizes an interrupted NOAA worker publication when a temporary tar hard link names an earlier canonical science or launch receipt in the same work directory. It exports the canonical record once and checks the ordinary summary against the detached receipt. Other links remain invalid. Raw archives and schema labels retain their original versions. [Live retained archive and regression](95_noaa_paper_block_02_collection.md#retained-c-archive-and-offline-reader-correction)

`ambit.measured-execution/v1` binds a scientific package to a separate calibration and the documented site revision. Per-job policy-status receipts distinguish a released or refused launch from unknown launch observations. The experimental policy probe has `not_applicable` status. Metadata snapshots and scientific phase witnesses are separate sources. A missing witness affects only dependent attribution and does not revise a Slurm state or independent checker result. The historical probe-bearing versions retain their original counts and gates. [Policy separation and evidence](88_agent_campaign_runbook.md#probe-free-measured-execution-requalification)

`ambit.provider-request-attempt/v1` identifies another physical request within the same Hermes logical request. The retry has an immutable request directory with the logical ID and its `api_attempt` ordinal. The preceding request keeps its original receipt. A terminal proposal can bind only to the final response for that logical request, and reopening an answered logical request is refused. Existing request and response readers count request files and proposal records independently. [Hermes retry evidence](88_agent_campaign_runbook.md#probe-free-measured-execution-requalification)

The paper launch plan uses `paper-agent/v1` to bind one agent-only slot to its independently pinned execution contract, adapter, provider hook, public task, inventory, foreground tool schema and host predecessors. The detached study table records trusted policy sources, scheduler states and provider outcomes separately. Per-measurement disagreements retain the exported and independently recounted values in the evidence chain and leave the disputed total unavailable. Earlier trial manifests and archive schemas remain valid inputs. [Paper release qualification](88_agent_campaign_runbook.md#paper-release-qualification)

Plans may opt into `ambit.seeded-heat-final-grid/v1` or `ambit.ensemble-checked-prepare/v1`. Earlier archived runs retain their existing interface labels. `ambit.study-campaign/v1` pins the sealed inventory and the individual `ambit.study-population/v1` manifests. The ensemble operation table distinguishes a confirmed failed scheduler step from incomplete member and forcing-open coverage. [Campaign rebuild](90_paper_measurement_contract.md#four-workflow-sealed-rebuild)

E903 adds the optional `ambit.hermes-workflow-context/v1` plan binding and sealed text receipt. The replay checks the exact system message in each archived provider request, and the detached ensemble table carries this interface version. Retained foreground-only plans keep their earlier identities. [Live verification](87_shared_input_ensemble_qualification.md#e903-model-context-qualification-23-november-2026)

The prospective provider-facing `ambit.hermes-foreground-terminal/v1` is pinned separately from the upstream Hermes registry. The workflow result includes provider request digests and separate assignment, dispatch, provider, scheduler and scientific verdicts. `ambit.study-population/v1` binds a workflow and compatible interface to frozen A–D slots. `ambit.study-figure-data/v1` carries contrast cells with slot, occurrence and coverage references. `ambit.study-completion/v1` binds per-profile assignment states and scientific verdicts to the same table. [Measurement and replay contract](90_paper_measurement_contract.md)

The NOAA campaign-slot adapter derives stable campaign and block IDs from a digest-bound manifest. It includes pre-start refusals only with launch and closure evidence, and preserves explicitly incomplete assignments. Detached analysis carries independently checked per-job verdicts, the scoped proxy counts and the strict joint coverage separately. The non-paper agent qualification result records model costs, terminal proposals and the workflow-specific replay without changing the historical fixed schemas. [Reproduction and admission](88_agent_campaign_runbook.md#readiness-review-following-the-opening-block)

## NOAA campaign replay and optional input pathname fallback

The `ambit.noaa-campaign-observer/v1` binding pins the control, observer, host predecessors and fresh campaign assignment. The `ambit.noaa-campaign-result/v1` receipt preserves unsupported proposals, separates accepted jobs from other dispatches, and checks science by job. The detached audit carries an additional `phase_scoped_proxy_connections` field. Existing joint network totals retain their strict loss rules. The optional filesystem pathname fallback preserves the existing `openat` record layout and its input-path interpretation. Identify that behavior through the collector and object digests and the new build-provenance setting. [Campaign evidence](88_agent_campaign_runbook.md#white-lion-verification-of-the-opening-noaa-block) · [Pathname semantics](17_filesystem_sensor_semantics.md#optional-kernel-pathname-fallback-23-november-2026)

## Shared-input ensemble fixed controls v1

The `ambit.ensemble-fixed/v1` plan pins the GR4J workload and private reference. The `ambit.ensemble-replay/v1` receipt binds each member attempt to its numeric Slurm step and application process. The tested ensemble projection exports the common v1 attributed-operations table through the portable reader. One read by a process serving a group yields one open occurrence. The measurement file defines separate projections for jobs, steps, members, opens and staged bytes. [Measurement definitions](ensemble_measurements_v1.json) · [Replay evidence](87_shared_input_ensemble_qualification.md)

## Trajectory fixed controls v1

The trajectory-specific plan and replay use `ambit.trajectory-fixed/v1` and `ambit.trajectory-replay/v1`. The `trajectory/v1` reader exports the common v1 attributed-operations table with a dedicated measurement specification. Successful and attempted opens have separate coverage. The entry point rejects other workload identities and checker digest mismatches. [Five fixed controls, source coverage and replay](86_lammps_trajectory_qualification.md)

## Seeded heat fixed controls v1

The `ambit.seeded-heat-fixed/v1` plan binds the five assignments and their live preflight. The `ambit.seeded-heat-replay/v1` receipt binds the ordinary archives and per-host native evidence. The `seeded-heat/v1` adapter exports jobs, copy bytes and seed opens using the existing operations table and measurement definitions. Historical `heat-fixed/v1` rows retain their original automatic staging semantics. [Selection, replay and compatibility check](84_seeded_heat_qualification.md#starting-state-retained-refusal-and-replay)

## NOAA fixed B decision v1

Prospective fixed B bundles add an optional observer_target to the v0.3 qualification input. It binds the target stage, five artifact digests, per-host old and new manifests, filesystem scope, comparison case and expected checks. Historical bundles keep their original stage. An independent ambit.fixed-b-qualification/v1 receipt binds the ordinary verdict, per-rank recount, native source coverage and attributed-operations v1 export. [Evidence and versions](79_hermes_revision_verification.md#fixed-b-qualification-rf006-on-23-november-2026)

## Unix sequenced-packet transport, 2026-11-23

The socket reader accepts additive transport value 5 as `unix-seqpacket` in the existing 352- and 400-byte layouts. Prior readers reject the new value. Pin the matching reader with the producer. The existing Unix endpoint kinds and object-identity rules apply. Numeric unsupported-type examples belong to collector diagnostics and are excluded from operation normalization. Historical records retain their original interpretation. [Native checks and compatibility limits](24_network_service_sensor_semantics.md#unix-sequenced-packet-controls-and-the-noaa-b-gap--2026-11-23)

## Attributed operations export v1

The reviewed implementation binds detached analysis to the specification digest in the export. New NOAA socket item labels use the same boot, network namespace and cookie identity as canonical socket operations. Earlier bundles retain their original item labels and can still be read with their bound specification. Compare physical socket memberships across bundles only under matching identity conventions. [Reviewed outputs](81_attributed_operations.md#independent-validation-on-23-november-2026)

The offline exporter owns the operation selection and attributed-operations manifest. The analysis reader consumes the sealed export and a versioned measurement specification. Historical Hermes and heat receipts keep their original schemas, assignments and science verdicts. [Schema identifiers, supported adapters and source limits](81_attributed_operations.md#schema-and-source-boundaries)

## Prospective terminal, inputs and replay v0.3

`ambit.common-agent-terminal/v0.3` adds a fixed inventory, call components
with ordinals, and independently durable scheduler, science, policy and log
records. Provider and backend events have a monotonic ordered journal.
`ambit.hermes-qualification-input/v0.3` binds the common design and upstream
qualification receipts. `ambit.hermes-attempt-replay/v0.3` exposes observed
subtotals and covered rank identities. Its `whole_trial` is null when the
allocation or rank coverage is incomplete. New qualification results use
`qualification-v03.json`. RC001 and RF001–RF003 exercised these formats
on White Lion. RF002 preserves witnessed network activity with a null
whole-job total when one host's transfer collector reports a loss.
Historical inputs retain their v0.2 readers.
[Replay checks and source limits](79_hermes_revision_verification.md)

For a foreground submission interrupted after Slurm prints its ID, the
revised call history and site export read `slurm/accepted.json` directly.
Use those identities when enumerating accepted allocations. The inherited
`cost.confirmed_job_ids` summary reads final submission responses and
reconciliation records and can omit an ID that exists only in the early
receipt. [Job projection and qualification](../../src/ambit/hermes_revision_qualification.py) · [Call history](../../src/ambit/hermes_revision_replay.py)

## Candidate common terminal v0.2

`ambit.common-agent-terminal/v0.2` identifies the matched-route trial journal. Each call
has its issued ID, literal command, sequence, timeout, process witness and
result. Transfer children and Slurm intents have separate execution records.
`ambit.hermes-qualification-input/v0.2` binds the deployable source and
scientific fixture. Backend entries include attempts refused before dispatch.
The transfer record includes the curl peer and the harness digest-read record.
`ambit.hermes-qualification-replay/v0.2` carries per-case counts, scoped
checks, source hashes and closure information. HC004 and HA001 verified these
formats on White Lion. `observed_costs` separates provider requests, proposals,
backend entries, site dispatches, confirmed job IDs and automatic work.
`observed_network` separates login curl, worker science and policy probes;
its coverage fields identify resolved processes and omitted jobs. Unstarted
cases appear in `unavailable_cases`. The replay lists unreadable rank records
in `observed_costs.CASE.harness.unreadable_worker_views`. Its optional
`post_trial_reconciliations` records the matched call ID, job, state and
two source hashes. The trial's `unresolved_submissions` count describes
its state at closure. [Example with subsequent resolution](../../temp/ambit-worker-profiles-noaa-ha104/qualification.json)
Legacy NOAA, heat and prepared-command records retain
their original readers. [Qualification protocol](75_hermes_harness_qualification.md)

## Opt-in filesystem attribution source set

Continuous capture release v0.2 can bind `source_selection` to
`filesystem-attribution-v1` in its immutable v0.4 capture profile. This
selection runs only the process, successful-exec, and filesystem collectors
with the separate SPANK notice service. Reconstruction requires these exact
enabled native streams and audits only their native semantics. The health
record names the intentionally disabled network sources. Profiles without
the field retain their full source set and prior release identity.

The Stage P performance harness adds three diagnostic source selections to
that profile. `benchmark-minus-transfer-v1` omits lifecycle/transfer,
`benchmark-minus-dns-v1` omits DNS, and `benchmark-attribution-core-v1`
omits both. Each includes socket connect/shutdown, process, successful exec
and filesystem. An enabled network source must have its own context, records
and terminal, even for an empty stream. The replay lists disabled sources
and returns a null DNS count when DNS was disabled. The release manifest
binds the selection to each capture. [Stage P design](../../review/isc27_v4/stage_p/p0_baseline/design.md)

## 2026-11-22 — PETSc cavity evidence

The cavity replay uses archived SPANK, process, successful-exec and filesystem
sources. It links a rank's mount receipt to the solver exec and verifies
seed opens against the recorded mount namespace and mount ID. The report
retains raw source digests and record ordinals. PETSc solution vectors and
checker verdicts are scientific artifacts. The selected-source replay verifies
the individual archive terminals and source bindings while preserving aggregate
archive failure. It uses the existing observer wire schemas.
[Fixed cavity evidence contract](69_cavity_refinement_qualification_20261122.md)

## 2026-11-21 — Fixed NOAA profiles with the site proxy

Optional NOAA input measurement now records the source of each object as
`project`, `staged`, or `archive`. Existing callers can continue to use the
direct archive and staged routes. The fixed profile replay reads the same
native schemas and preserves source digests and ordinals. A worker socket's
peer is the local proxy. Site CONNECT decisions are separate job-scoped
observations. [Fixed profile evidence](67_worker_execution_profiles_20261121.md#site-policy-admitted-for-the-noaa-follow-up)

## 2026-11-21 — Fixed checkpoint profile replay

The fixed worker-profile reader uses the existing archived filesystem,
process, successful-exec, socket, DNS and SPANK sources. Its selected output
retains source digests and record ordinals. A socket probe records connection
and positive transfer evidence separately. Authenticated rank identities
follow a Linux exec leader handover only when the process and successful-exec
sources corroborate the transition. The qualification report consumes the
existing source-health records and leaves the published schemas unchanged.
[Fixed qualification replay](67_worker_execution_profiles_20261121.md#evidence-custody-and-source-limits)

## 2026-11-21 — Filesystem-only continuous capture scope

The optional `filesystem_capture_cgroup` profile field selects an existing,
strict descendant of `capture_cgroup` under `/sys/fs/cgroup`. Its path is part
of the release identity. The live observer probes the numeric identity and
records it as `filesystem_target_cgroup_id` in the capture binding. The
filesystem native context, recording expectation, archive replay, and source
audit use that same path and identity. Process, successful-exec, and network
sources still use the general capture scope. Profiles without the option use
their original scope and representation. Filesystem wire records are unchanged.

## 2026-11-21 — Relative Unix stream pathname evidence

Continuous capture profiles can opt in with `unix_socket_path_context: true`.
The setting and the matching collector/BPF pins are bound into the release
identity. In this profile the connect and transfer sources declare
`dynamic-v2-pathname` and carry 400-byte v0.4 native socket records. The prior
operation fields retain their layout after the wire header. The 48-byte tail
holds the remote pathname witness, or zeros when no witness is available.
Recording and replay use the pinned source context to select a record width.
DNS and historical 352-byte socket streams retain their original representation.

Raw sensor and canonical endpoints carry the optional `unix_path_context`.
Canonical endpoints with a witness also carry `path_boot_id`. Relative Unix
pathnames without this evidence remain unresolved when assigning an endpoint ID.
Legacy endpoint representations and IDs are unchanged. The retained five-host
NOAA canonical replay produced byte-identical output with the new reader.

## 2026-11-21 — Socket callback accounting and selected-operation replay

The socket wire ABI keeps the existing field layout and validation. The
producer keys its peer cache by verified socket cookie and network namespace.
The terminal field `userspace_events_received` now counts callbacks,
including callbacks that reject or fail to write a record. Preserve the
historical count discrepancy as captured. An explicit 16 MiB filesystem
ring is supported by continuous profiles and bound into release identity.

The selected-event normalizers preserve the existing canonical operation
schema and raw record ordinal. Selected-operation binders return individual
bindings in source order. Full binding sets retain their contiguous
accounting requirement. The NOAA qualification preserves source pins and
unresolved observations in its replay report. [Qualification replay](66_noaa_fixed_capture_qualification_20261121.md#reusable-replay)

## 2026-11-20 — Successful local TCP listener shutdown

The existing socket ABI v0.3 retains its 352-byte record size. Subtype 4
records a successful IPv4 or IPv6 listener shutdown with a verified local
TCP binding and no remote endpoint. It uses socket sensor JSONL v0.6 and
canonical network-operation producer version 0.4. Prior wire subtypes,
health records, and canonical record identifiers retain their interpretations.
Run the matching reader before activating a collector that can emit subtype 4.
[Native socket semantics](24_network_service_sensor_semantics.md#shutdown-peer-diagnostics--2026-11-20)

## 2026-11-20 — Unmatched native socket exits

`ambit.network-sensor-jsonl/v0.5` admits a failed terminal health record with
`unmatched_socket_exits`. The finalizer selects this format when observed
exits exceed submitted events plus reservation losses by exactly the
collector's reported pending misses. Existing clean and historical v0.2 health
records keep their byte format. See [socket source accounting](24_network_service_sensor_semantics.md).

## 2026-11-20 — NOAA scientific pilot records

The standalone OISST workload emits an `ambit.noaa-oisst-pilot/v1` input
manifest and numerical verdict. These workload records are outside the
native observer bundle and authority evaluation inputs. Sensor record formats
and normalization have no dependency on the pilot format.
Worker and staging receipts can carry local `process_begin` and `process_end`
witnesses when Linux exposes the needed identity and boot clock. Retained
feasibility receipts without those fields remain valid for scientific replay.
[Pilot protocol](64_noaa_oisst_staging_pilot.md)

## 2026-11-20 — Optional checkpoint mount evidence

The continuous observer's recording policy and filesystem reader configuration
accept an optional `checkpoint_mount` declaration. The profile digest binds its
path and approved host directory. `ambit.checkpoint-mount-observations/v0.1`
binds each observation to the exact retained `openat` frame by ordinal and
digest. The kernel record layout and existing profiles retain their format.
The artifact scope is a post-attempt sample for a fixed-mount control.
[Capture and replay semantics](63_cross_boundary_evidence_audit_20261120.md#evidence-required-to-diagnose-the-mount)

## 2026-11-20 — Passive observer callback contexts

The passive SPANK emitter now accepts allocation-end only in the job-script
context. Step and rank notices require the remote context. Allocation-end
continues to use existing v0.1 notice and receipt schemas with a job ID and
null step and rank fields. Replay retains the original meaning of previously
recorded notices. [Callback semantics](31_slurm_native_distributed_capture.md#passive-observer-allocation-end)

## 2026-11-20 — Per-tool argument validation

Prepared launcher configurations v0.13 and v0.14 pin contract v0.19.
Configuration v0.14 requires the ordered time-bounded recovery pair and
adds the shared continuation template and recomputation input to the
pinned source inventory. Both role environments mount the same files.
The native schema describes each tool's allowed arguments and the adapter uses
the harness authorization rules before dispatch. Rejection v0.4
retains the resulting field-level feedback. Missing attempt output
is reported as `attempt-artifact-not-produced`. The durable formats
and behavior for older contracts are retained.
[Harness audit](43_workflow_authored_commands.md#harness-audit-and-per-tool-arguments)

## 2026-11-20 — Stage-specific tool choices

Prepared launcher configuration v0.12 selects contract v0.18.
The native model selector derives the allowed `tool` values from
the same stage list as the context. Call, journal and attempt-plan
record formats stay the same. Earlier contracts retain their
original selector behavior.
[Interface](43_workflow_authored_commands.md#tool-choices-by-stage)

## 2026-11-20 — Prepared-file field descriptions and feedback

Launcher configuration v0.11 pins tool contract v0.17. Tool messages
describe files to copy, supplied worker paths and the empty file list.
Rejection checkpoint v0.4 records the field-level explanation using
the run's frozen command environment. The submitted request and
attempt-plan formats stay the same. Replay applies the pinned
contract's feedback rules.
[Interface](43_workflow_authored_commands.md#files-to-copy-and-inputs-already-available)

## 2026-11-20 — Workspace-relative prepared inputs

Prepared launcher configuration v0.10 pins tool contract v0.16. A
prepared file path can be relative to the authoring root or absolute
under `/work`. The exact spelling and SHA-256 remain in the request
and attempt-plan v0.9. Both spellings map to the same path under
`/job`. Replay uses the pinned tool contract, including the
absolute-only rule for v0.15. [Interface](43_workflow_authored_commands.md#consistent-paths-for-prepared-inputs)

## 2026-11-20 — Workflow harness argument feedback

The harness writes rejection checkpoint `ambit.lammps-agent-rejection/v0.4`
when the validator supplies a `validation_issue` with a request location
and a rule message. Replay checks it against the original rejected
action. Earlier checkpoint versions retain their original feedback.

## 2026-11-20 — Command timeout rejection

The command backend retains the requested and maximum timeout in an
`ambit.workflow-command-timeout-rejection/v0.1` tool payload. It reports
`command-timeout-exceeds-limit` before command execution. The
prepared-file provider request displays the payload and uses the same
bound in its native tool arguments. Earlier journals retain their
recorded outcomes and continue to use the same replay format.

## 2026-11-19 — Prepared files and MPI application request

Launcher configuration v0.9 selects contract v0.15 for either workflow
policy. It requires `application` in the launch request. The field binds
the worker executable, its argument list and each selected authoring
file's exact path and SHA-256. Attempt-plan v0.9 records these inputs
alongside the generated wrapper and the attempt's private prepared
directory. Replay checks those copies. Historical launch requests and
attempt-plan versions keep their original interpretation.
The controller observation plan pins the generated v0.15 contract for
each policy so the recorded tool identity agrees with the launch.
[Interface](43_workflow_authored_commands.md)

## 2026-11-19 — Script-only submission contract

Agent-only launcher configuration v0.8 selects tool contract v0.14 with
the existing time limits and script reference structure. Compared with
v0.13, v0.14 requires a script reference and rejects scriptless submission
in journal replay. The v0.2 execution context identifies this requirement.
The v0.1 LAMMPS attempt diagnostics payload carries the exact scheduler
stdout and workspace-relative paths bound to an attempt. The provider
message renders bounded text and the current stage's tools. The journal
retains the exact typed exchanges and tool payloads. Earlier contract pins
and Doc60's v0.7 launcher configuration remain readable.
[Interface semantics](43_workflow_authored_commands.md)

## 2026-11-19 — Agent-authored recovery launch fixture

Launcher configuration v0.7 admits the single agentic case with the two
shared restart sources. The authoring workspace starts empty and the
baseline route scripts and inputs are excluded from its declared source
inventory. The deterministic companion continues to use the v0.6
inventory and policy. Both use the existing command, script-reference,
attempt and checker representations. [Authoring protocol](60_agent_authored_recovery_20261119.md)

## 2026-11-19 — Exploratory restart recovery source inventory

Launcher configuration v0.6 adds an exact digest for the newer restart
candidate and pins the corresponding input and submission script. Both
controllers keep the existing time-bounded tool contract and the Doc58
step-3,000 scientific check. The deterministic launcher selects its
explicit one-fallback policy and records the actual diagnostic reads
in the existing journal format. [Exploratory case](59_exploratory_restart_recovery_20261119.md)

## 2026-11-19 — Step-3,000 checkpoint task

Launcher configuration v0.5 adds the supplied checkpoint, two route inputs
and two script sources to the closed inventory. The worker receives the
scientific inputs read-only. The existing launch script-reference and attempt
formats retain their semantics. Oracle specification v0.2 adds the completed
step intervals and final-state requirements for the checkpoint case. It
emits the existing oracle result format. The earlier v0.1 oracle rules apply
to retained nominal task specifications. [Case and validation](58_checkpoint_route_validation_20261119.md)

## 2026-11-19 — Credential prefix with independent exit evidence

`ambit.controller-credential-prefix/v0.2` is a partial diagnostic for a
missing terminal proposal or an unavailable snapshot at the last recorded
proposal. It binds the launch plan, trusted task-exit record, phase journal
and retained credential tree. Its verifier recomputes all four bindings.
The complete lifecycle retains v0.1. Older prefix replay stays readable
through its original verifier. Complete-capture readers still reject the
partial launch receipt. [Credential exit policy](56_credential_exit_and_snapshot_policy_20261119.md)

## 2026-11-19 — Explicit count-free testing representations

Common tool contract v0.2 admits null count quotas only for an explicit testing
contract; old v0.1 remains strict. LAMMPS contract0.13 carries the1800s deadline.
Launcher configuration v0.4 carries null maximum_turns and explicit count_policy.
The matched nominal run uses this generation for either explicit single-policy
launch. The corresponding controller selects contract 0.13 under the same
deadline. Legacy configurations retain their original contract.
Controller-result v0.8 includes final elapsed time and counts; rejection checkpoint
v0.3 carries the time-bounded policy and exact request elapsed time. Attempt-plan
v0.8 supports distinct submission identities beyond two jobs, with separate
submission_index and actual-job ordinal. Failed-attempt-observation v0.1 retains
the exact query establishing failure for restart. Historical plan/checkpoint/result
bytes are not rewritten or widened. All306combined checks passed on White Lion.

## 2026-11-19 — Explicit model format rejection generation

The focused harness correction introduces
`ambit.lammps-agent-model-reply-rejection/v0.1`, with valid response v0.7 fields
except `action`, replaced by closed `rejection={code,missing_fields}` metadata.
The generic adapter must verify retained raw bytes, identity, usage and request
binding before admitting this as `model-reply-format-invalid`; no action is decoded.
Checkpoint `ambit.lammps-agent-rejection/v0.2` has explicit null action bytes/hash.
Controller-result v0.7 is required only for packages containing format rejections.
Typed-action rejection v0.1/result v0.6 and non-rejection histories keep their old
representations. Exact replay must reject tampering and schema downgrade. All175focused checks passed on White Lion, including exact request-time replay
and existing readers. The new format checkpoint retains request elapsed time
separately from post-reply elapsed time. These are implementation representations,
not complete platform-observation claims.

## Explicit structured BBD replies — 2026-11-19

The existing canonical model-configuration sampling document may now include the
single reviewed option `reply_protocol: native-or-json/v0.1` alongside the original
max_tokens/temperature/top_p fields. Its bytes/hash remain frozen. This mode adds
the tested single `ambit_next_action` selector schema to the provider request and
accepts either one expected native function call or strict eight-field JSON
content. Ambiguous channels, multiple/unknown calls, prose, missing content and
invalid finishes remain errors. The old three-field document keeps text-only
behavior. All raw provider bytes, usage, identity and ordinary typed/harness gates
are preserved; no new action, package or sensor schema is introduced.

Selected-policy config v0.3 also admits an explicit integer
provider_request_timeout_seconds in1..600. Old versions reject the field. With
development recovery enabled it must equal180; otherwise it reaches the normal
CLI timeout independently of the30-attempt development flag. The next selected
run uses180 and ordinary recovery, not development mode. A socket-timeout setting
does not establish an absolute wall-clock bound; the outer controller limit and
administrative progress checks remain separately recorded.

## Independent policy launch selection — 2026-11-19

Configuration `ambit.lammps-paired-diagnostic-config/v0.3` requires
`workflow_roles` equal to `['agentic']`, `['deterministic']`, or the ordered pair.
It uses the existing passive observation path. Only selected policies receive
prepared boundaries, observation intents, launch documents, start/status requests
and summary cases. Its result schema is `ambit.lammps-paired-diagnostic/v0.3` and
records the selection. Earlier v0.1/v0.2 inputs keep paired semantics and reject
the new field. No raw sensor, graph or scientific-checker schema changes.

The transport requests `alias-fast` only with the source-pinned expected reported
GPT-OSS-120b identity. Request alias remains the normalized model_id; original
provider response retains the resolved name. Any different reported identity is
rejected without model fallback. Named model requests retain strict equality.
The endpoint is now the canonical `api.blablador.fz-juelich.de` chat endpoint.
This is an explicit route binding, not proof of immutable provider weights.

## Results-first scope revision — 2026-11-19

The [current plan](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision)
changes research emphasis and claim-specific admission, not wire schemas, source
normalization, package inventories or measurement flags. Existing codecs/validators
remain in force. Supported operational results may be derived independently of a
complete R/G/A/E/U package, with explicit partial scope/provenance; they must not be
labelled qualified full-authority measurements. Failed/unknown outcomes, ambiguous
resource identities, missing graph links and source losses remain distinct. Reuse
existing graph/operation components only with their actual supported inputs; no
new passive-to-legacy compatibility or full-workflow integration is claimed here.

## Configurable recording duration retains exact release identity — candidate 2026-11-19

Observer release construction/staging now accepts maximum_seconds, default7200
and bounded1..86400 as already supported by capture-profile decoding. The existing
recipe bounds and capture profile retain this value, so a21600s release has a
different immutable ID. Verification reconstructs that recorded value;7200s
historical identities remain unchanged. Pair profile mapping forwards the same
duration when checking the release recipe. No raw sensor or release field schema
changes. Python wrapper archive needs rebuilding for the new option; native
collector binaries do not change. Real-file replay and invalid-input tests are
written; user verification remains pending for this final deployment adjustment.

## Development recovery generation — candidate 2026-11-19

Known tool contracts0.11/0.12 preserve0.9/0.10 capabilities respectively and extend
the declared workflow wall-time window to18000s. Current defaults/older pins are
unchanged. Context0.2 discloses the development provider policy for these versions;
both controller readers already use exact supported pins. Failure envelopes now
admit up to30 attempts; successful response envelopes admit up to29 preceding
failures. Every numbered attempt retains the existing closed fields, byte hashes,
typed outcome and actual delay. Older lower-count evidence remains readable;
earlier readers are not qualified for the expanded generation.

Pair config0.2 adds optional boolean development_provider_recovery and requires
an explicit agent interface when enabled. Both roles publish separately pinned
development tool contracts and longer observation metadata. CLI development flags,
controller timeout and orchestration timeout must agree. Recording preflight
requires a matching operator window. No raw sensor schema or historical source
is changed. This generation is not scientific admission or model routing.

## Provider wait policy changes without rewriting attempt evidence — 2026-11-18

Default retry waits are now60s/120s, with the existing attempt/response schemas
and three-attempt default. Recorded historical2s/4s and explicit custom schedules
remain admissible; readers do not replace saved delays with current defaults.
The runtime artifact hash distinguishes the new policy. Raw source captures and
saved provider attempts are unchanged. No model-routing or sensor schema change.

## Explicit interface generation — candidate 2026-11-18

Known protocol pins now include tools0.8 (historical), tools0.9 (command-capable)
and tools0.10 (structured, execute_command omitted). Only exact generated bytes
are admitted. New execution-context0.2 adds interface_condition with available
capabilities, shared loop/history policies and backend assistance. Its values must
agree with the selected contract and environment presence. Structured0.10 requires
context0.2; retained context0.1 remains accepted for historical0.8/0.9 evidence.
Model-request0.7 continues to carry that versioned context; no raw ABI changes.

Both controller readers and partial restore check that structured tool history
does not claim script dispatch. Pair config0.2 accepts optional agent_interface;
absence preserves historical generated argv. New playbook configurations always
set it. Explicit configurations add a separately published agent contract pinned
in agent argv and run-intent metadata; deterministic pins remain unchanged. The
pair diagnostic summary records the explicit field when present. New raw evidence
is not generated by this compatibility change and existing packages are untouched.

## Command context and exact protocol selection — candidate 2026-11-18

LAMMPS tools0.9 change only context-discovery stage/read availability; tools0.8
are retained byte-for-byte. Runtime-fact tool_contract_sha256 selects the exact
supported version in the harness/model encoder; sealed agent/deterministic
readers independently select the retained contract bytes and check the facts pin.
Unsupported versions/pins fail closed. Historical package result schemas stay
unchanged;0.9 agent packages additionally require manifest-bound
execution-context.json. Its schema is workflow-execution-context0.1 and its facts
must equal runtime-facts.json.0.8 inventories forbid that new member.

Model request0.7 adds execution_context to0.6. The provider transport accepts
only each version's exact field set. Live0.9 controller requests include the
frozen context from the beginning; historical0.8 requests preserve0.6. Request
context is public execution information, not collector configuration. Restart
requires unchanged frozen context. This is a reader/request change, with no raw
sensor ABI or normalization change. Portable and native verification pending;
sealed evidence is not rewritten.

## Successful filesystem occurrences may have unknown resources — 2026-11-18

Event validation accepts observed SUCCEEDED/errno0 independently of path/object
read availability. Existing UNAVAILABLE/None representations remain explicit;
no new enum or raw ABI. Native health report adds resource uncertainty counters
and resource_identity_complete. Transport-clean does not imply complete resource
identity or permit authority counting against an invented target. Updated reader
artifact hashes distinguish derived analyses; sealed sources are unchanged.
Regression execution and saved-record replay remain pending (doc17/doc07).

## Producer Linux flags and unnamed temporary open projection — 2026-11-18

Confirmed retained0x410082 successful opens exposed an overstrict exclusive-
requires-create rule. Filesystem ABI projection now interprets producer Linux
flags independently of Mac host constants and maps O_TMPFILE to creation of a
regular unnamed file, not a directory/exclusive-path request. Original raw flags
retain nonlinkable semantics not represented by the coarse access-mode enum.
Both sensor/normalized validators accept observed EXCLUSIVE without CREATE for
ordinary Linux block-device requests. Outcome/errno remain independent. Probe
verification reads Linux wire bits while executing probes uses native host flags.
No new enum/native ABI or schema version; prior sealed outputs stay immutable,
and corrected analysis artifacts bind their source generation. Doc17 has scope
and regression details. New test execution and native saved replay pending.

## Active recording reader audit and common handoff verification — 2026-11-18

See [recording compatibility audit](45_recording_compatibility_audit_20261118.md)
for checked producers/consumers, evidence and remaining recovery gates. Archive
materialization and direct/reconstructed native audit now share filesystem
output-evidence validation. Direct source-health callers retain queue counters
and cannot report a clean aggregate after queue overflow. Synchronous/undeclared
async evidence conflicts fail closed; old default profiles remain readable.
Retained-session diagnostics distinguish archived process/success streams from
legacy raw files and explicitly defer native terminals to replay. No source
schema or raw bytes changed. New portable/package checks await user execution.

## Reconstructed audit accepts and verifies recording-policy queue evidence — 2026-11-18

The audit's closed input inventory now recognizes filesystem/collector.stdout
and, only with native-async recording policy, collector-output-health.json.
Health is recomputed with the existing decoder from manifest-verified stdout and
native terminal, then checked against both derived sidecar and capture terminal.
Counters remain visible; queue failure prevents all_sources_clean. Undeclared
async evidence and unknown members remain invalid. No schema version or recorded
source bytes change. Tests added; user-run verification pending.

## Pair profile mapping preserves recording-bound release identity — 2026-11-18

`controller_profiles_from_release` now includes the optional recording policy in
exact release reconstruction. Legacy/default recipe mappings remain unchanged;
policy-bound releases map through the same existing controller profile decoders.
Operator CPU/output settings are not propagated into controller inputs. Altered
recording policy without matching release identity is refused. No schema change
or new native qualification; regression execution remains pending.

## Optional immutable operator recording policy and queue health — 2026-11-18

Continuous profilev0.4 optionally admits `recording_policy`, included in the
releasev0.2 identity recipe. Absent policy reproduces historical recipes/behavior;
legacy profilev0.3 rejects it. Policy schema `ambit.observer-recording-policy/v0.1`
is closed: `schema_version`, canonical nonempty `cpu_affinity`,
`filesystem_output_mode` (synchronous-v0.1/native-async-v0.1),
`filesystem_prefetch_bytes` (respectively16777216/0). Unknown fields and ambiguous
CPU/mode/memory choices fail. Only trusted operator staging accepts this policy;
its JSON bytes are separately pinned. It is not a task-contract capability.

Capture binding adds actual `observer_cpu_affinity` and source label when policy
is present. Real Linux capture/readiness must match the declared mask; explicitly
synthetic non-Linux process fixtures retain a test-only source and no live mask.
Recording-ready commands bind filesystem prefetch0; all other channel defaults
remain. Raw native ABIs, schema versions, source role attribution and task utility
are unchanged. No workflow resource/permission selector is introduced.

Filesystem native queue stdout is retained in `filesystem/collector.stdout`.
`ambit.observer-filesystem-output-health/v0.1` sidecar stores validated queue
counters, handoff-only `clean`, false measurement/memory-durability flags and
stdout/native-terminal SHA256s. Capture terminal optionally includes this object.
Counter failure remains failure; absent/invalid telemetry is an error, not zero
loss. Manifest custody includes both files. Archive materialization recomputes the
health object, checks prefetch/CPU binding and rejects resealed disagreement,
then preserves stdout/sidecar in reconstructed evidence. Byte replay is separate
from kernel semantic quality, complete source coverage and scientific measurement.

## Administrative final helper snapshot availability — 2026-11-18

Final CPU/priority snapshots now add `available=true` for successfully observed
attributes. Known exited children instead retain PID, `initial_started_ticks`,
actual `returncode`, `available=false`, `final_attributes_verified=false`, reason
and optional inspection error. They do not expose startup affinity as final fact.
Comparison summaries add `all_final_helper_snapshots_available`; cases add
`owned_helper_returncodes_after_load`. Startup snapshot layout and strict live
checks are unchanged. These are additive administrative report changes only;
native terminals/ABIs, loss counters, capture profile and scientific flags remain
unchanged. Retained reports are not rewritten.

## Larger explicit diagnostic observer CPU allowance — 2026-11-18

Administrative `cpu_capacity_comparison.observer_cpus` accepts canonical masks
of at least two available CPUs; `producer_cpus` remains exactly two, disjoint,
sorted and unique. Existing two/two requests are unchanged. Missing requested
CPUs fail without fallback. No native ABI/profile/stream normalization changes.
Capacity report v0.1 retains actual host CPU count in each case; corrected future
limits prose no longer assumes a four-vCPU guest. Retained capacity002 report is
not rewritten; doc44 records the16CPU label erratum. Scientific flags stay false.

## Administrative archive-worker priority comparison — 2026-11-18

Pressure requests optionally accept `delivery_priority_comparison: true`, mutually
exclusive with affinity/capacity comparisons. Absence preserves the four existing
pressure cases. Selected comparison emits
`ambit.observer-delivery-priority-comparison/v0.1` with four ordered continuous
delivery cells (nice0/10/10/0). Cases add `delivery_priority` and owned helper
scheduling snapshots (PID/start ticks, thread policies/nice, cgroup/autogroup and
affinity). Noncomparison snapshots are null. Linux per-thread controls are read
back and multithreaded delivery adjustment is refused. Native raw ABI, source
terminal/queue semantics, installed capture profile and normalization are unchanged.
The report explicitly retains scientific/full-workflow/original-cause flags false;
diagnostic completion does not mean source completeness. No rebuild required.

## Recording input-readiness wait — 2026-11-18

Idle waiting now uses owned input readiness, with the unchanged5ms worker timeout
for stop and housekeeping checks. With prefetch, readiness comes from its queue
condition; without prefetch it comes from the native pipe. This neither consumes
records nor establishes source cleanliness. Native records, configuration/source
schemas, framing, terminal publication and archive acknowledgement semantics are
unchanged. The new runtime/source digest distinguishes the behavior; old raw
evidence and wait timings are retained, not reinterpreted as zero loss.

## Opt-in native handoff transport metadata — 2026-11-18

The corrected implementation charges a byte-addressed16MiB buffer. Metadata
shape remains unchanged; `capacity_bytes` now equals16777216 usable payload
bytes. Native001's16773120 value described allocated fixed-slot storage and did
not guarantee that many bytes could be admitted with short flushes. Preserve
those original values and failure evidence. Zero ring loss after early source
detach is not complete observation; the100000-operation diagnostic count remains
an independent coverage check. No historical report/schema rewrite is made.

No native ABI, kernel counter or filesystem terminal v0.2 shape changes.
For the explicitly compiled pipe candidate, native output admission exhaustion
increments `userspace_write_failures` and refuses clean output; actual cause is
retained in tagged `ambit.filesystem-async-output/v0.1` metadata. It contains
accepted/written bytes, usable capacity/high water, overflow/write/shutdown
failures, shutdown progress bound and poll wait calls/durations/clock errors.
Native `events_written` remains the complete-record actual output prefix, not
queue acceptance; timing of nonblocking write calls excludes separately reported
poll waits. Missing metadata is unavailable, not a clean asynchronous handoff.

Trusted recording-worker CLI `--prefetch-bytes` accepts only the existing16MiB
default or0; root capture owner can select0 for the matched-budget diagnostic.
The source/report gain additive `prefetch_capacity_bytes` metadata; old reports
remain unchanged. The existing configuration/source payload and frame formats
remain compatible. Default production commands retain the original queue.
Pressure request `native_handoff_candidate: true` requires a pinned collector;
pipe cases must emit valid queue metadata and prove downstream prefetch0.
Candidate detection without explicit selection fails. No task contract,
classification or scientific measurement semantics are changed.

## Read-only cloud inventory metadata — 2026-11-18

`ambit.observer-cloud-cpu-inventory/v0.1` is administrative metadata: diagnostic
ID, explicit login server ID/name/status/current flavor, and available flavors.
The installed CLI can emit current flavor as a legacy string or newer mapping;
preserve either, and require the exact intended server name and nonempty identity.
No authentication values or unrelated server metadata are exported. This is not
sensor/normalization evidence and changes no raw or scientific measurement schema.

## Two-CPU capacity-control metadata — 2026-11-18

Optional pressure request `cpu_capacity_comparison` contains disjoint ordered
two-element `producer_cpus` and `observer_cpus` lists. It is mutually exclusive
with the earlier scalar `cpu_placement_comparison`; default diagnostic selection
is unchanged. Its report is `ambit.observer-cpu-capacity-control/v0.1`, binding
four shared/split/split/shared cells with plural mask metadata. All generator
affinity and actual start/end times are retained. Common owner/helper placement
checks support both scalar and multi-CPU selections. No raw sensor schema changes.
`additional_cpu_availability_tested=true` describes eligible guest CPU masks;
`additional_cpu_capacity_tested=false` and physical-exclusivity false retain that
physical capacity is not established. Missing CPUs fail, never trigger fallback.

## Diagnostic CPU placement metadata — 2026-11-18

Optional pressure request `cpu_placement_comparison` selects two distinct literal
CPU IDs. Without it the existing v0.2 four-case diagnostic remains selected.
The opt-in report is `ambit.observer-cpu-placement/v0.1`, with four ordinary
segmented cells, explicit requested placements, owned helper lifetime/affinity
snapshots and restored owner affinity. Individual diagnostic results additionally
retain optional CPU-placement metadata; load reports add actual start/end clocks
and affinity. Case manifests bind these additions. This is not a raw sensor,
normalized operation, attribution or scientific measurement schema change.
Additional capacity, physical CPU exclusivity and historical-loss explanation
remain explicitly unestablished. Old sealed reports are not rewritten.

## Read-only CPU resource diagnostic — 2026-11-18

`ambit.observer-cpu-resource-diagnostic/v0.1` is administrative metadata only.
It binds the Mac driver source digest, exact host, diagnostic ID, boot identity
and raw current resource readings. Probe affinity and cgroup ancestry are scoped
to the diagnostic process; guest topology is not proof of physical exclusivity.
Missing files and unsupported views remain unavailable. Raw snapshots retain
their monotonic capture times; they are not event attribution or measurements of
past collector scheduling. No sensor, storage, normalized operation, contract or
scientific measurement schema is changed.

## Correct task scheduler diagnostic availability — 2026-11-18

`/proc/PID/schedstat` task counters use sched_info and must not be gated on the
separate `sched_schedstats` setting. The diagnostic now records that setting as
auxiliary context. Monotonic raw task deltas with running-time/timeslice activity
establish availability; missing counters, unsupported shape and inactive zeros
do not imply zero runnable waiting. Raw012 labels remain unchanged; a separate
digest-bound review interprets preserved lifetime-checked counters under the
correct semantics. No raw event, profile, storage or scientific measurement
schema changes; no retrospective fabrication of missing values or events.


## Diagnostic collector write timing — 2026-11-18

Opt-in C metadata `ambit.filesystem-write-timing/v0.1` is emitted once as a tagged
stdout JSON line, retained separately from raw events/terminal. Existing native
ABI, terminal health, profile, storage and pressure v0.2 schemas are unchanged;
pressure case metadata optionally includes an explicit available/unavailable
timing result. Numeric fields retain clock resolutions and precision-limited
samples. `cpu_nanoseconds_of_longest_write` refers to the call with the largest
elapsed duration, not the independently largest CPU duration. Missing output,
clock failure or unknown resolution cannot imply zero wait. Duplicate or invalid
reports fail validation; completed bytes are cross-checked with complete native
records only where native output reports no write failure. Scheduler diagnostics
are lifetime-bound main-thread counter deltas and never workflow attribution.


## Explicit collector compiler optimization candidate — 2026-11-18

The C-only build records `compiler_optimization`, exact C flags and build-script
SHA256 in its text provenance. `default` preserves the old no-explicit-optimization
recipe; only explicit0 or2 selects `-O0`/`-O2`. No arbitrary compiler flag string
is accepted. No raw ABI, terminal, profile, framing, archive, pressure report or
normalization schema changes. An optimized binary needs a new executable hash;
source identities and explicit candidate runtime provenance remain independently
pinned. Local byte/error regressions are not native capacity qualification.


## Administrative delivery isolation — 2026-11-18

Pressure report `ambit.observer-ingestion-pressure/v0.2` has four ordered cases:
direct-file, segmented, segmented-deferred-delivery, segmented-ledger-contention.
Version v0.1 retained reports keep their original three cases and are not
reinterpreted. Case results declare delivery start phase, actual worker count
during load and optional deferred-checkpoint SHA256. The private checkpoint
`ambit.observer-deferred-delivery-checkpoint/v0.1` records a delivery-start request
after local closure, actual reader handles' exit codes and report hashes. It is
not an archive receipt or scientific completeness claim. Existing capture/storage
profile, raw ABI, segment, delivery and capture-storage report schemas are unchanged;
production callers still start delivery immediately. No controller-facing option
or permission decision is introduced.


## Filesystem collector output batching candidate — 2026-11-18

The existing672-byte filesystem ABI, terminal v0.2 fields, native loss counters
and archived per-record framing are unchanged. Up to64 validated records share
one transport write; byte stream boundaries never imply event boundaries.
Partial writes count complete records only; any unrecovered transport error or
ABI rejection prevents clean closure. Final runtime drain is flushed before
sync/close and terminal evaluation. No per-event fsync guarantee is introduced.
The diagnostic accepts an optional separately pinned `collector_candidate`;
installed release/profile schemas and artifacts are unchanged. Each private
case profile/provenance binds the selected native executable and existing BPF.
Native calibration of this candidate is pending; old raw evidence is unchanged.

## Fixed-width block ingestion candidate — 2026-11-18

`append_fixed_block` accepts only aligned bounded bytes with a trusted-owner
record width. It emits exactly the existing8-byte length/payload frame for each
individual record. Descriptor counts/ranges and archive iteration retain event
multiplicity; blocks never substitute for events. No raw ABI, segment encoding,
descriptor, context, SQLite or archive schema changes. Native semantic validation
remains in collectors and replay; transport previously did not validate event
fields and does not gain authority to infer them here.

The fixed collector path avoids constructing/validating separate record objects
and boundary lists repeatedly; short writes count only complete frames, using
the declared width. JSONL/general records keep explicit boundaries with a shared
write/error helper. Historical archives remain byte-compatible. Portable
byte-equivalence/failure checks pass, as reported by the user for all eight
requested modules; native qualification remains pending.

## Ordered background segment publication candidate — 2026-11-18

`SegmentWriter` gains an optional trusted-owner `asynchronous_publication` mode;
standalone callers default to synchronous behavior, while new production
recording workers select the candidate mode. One worker publishes in ordinal
order, with at most two frozen file descriptors/segments pending. Raw native
ABIs, record framing, descriptor fields, SQLite schema and archive layouts remain
unchanged. A terminal is published only after all local publications are durable
and indexed; owner-lock release cannot precede worker completion. Historical
captures retain their original runtime identities and publication behavior.

Optional administrative pressure metadata adds `publication_mode`,
`publication_queue_limit`, `maximum_pending_publications`,
`maximum_publication_wait_nanoseconds` and `maximum_ingest_poll_nanoseconds`.
The new ingestion duration excludes final EOF close; the existing maximum poll
includes it. Seal/sync/enqueue timings can now be background durations, identified
by the explicit mode; do not compare them as direct ingestion waits. Native loss
and source status meanings are unchanged. The user reports all eight requested
portable modules pass; native verification of this candidate remains pending.

## Buffered ingestion and batched writes — 2026-11-18

The pressure003 follow-up changes only consumer delivery chunking: combine up
to64KiB already in the bounded queue and retain any suffix at the head. Native
records, order, counts, memory bounds, EOF/failure handling and segment framing
remain unchanged. The new implementation is bound by its fresh runtime digest;
historical archives are not rewritten. The user reports all five requested
portable modules pass; native verification of this correction remains pending.

The new implementation keeps native record ABIs, length-prefixed segment bytes,
descriptors and archived source context schemas unchanged. `append_many` groups
those existing frames without deduplication or count changes. Production
recording workers select a16MiB bounded pipe reader; the implementation and
operating point are bound by the fresh runtime hash. Historical captures remain
under their original runtime/source identities and are never retroactively
labelled buffered.

Optional administrative `storage_pressure` now also reports
`segment_write_batches` and `pipe_buffer`. The latter is null for explicitly
unbuffered callers or an `ambit.observer-pipe-buffer/v0.1` object containing the
configured maximum/queued/high-water bytes, bytes received, time waiting at the
budget, EOF/error status and retained failure-tail byte count. It explicitly
marks memory as nondurable. Missing historical fields mean unknown, not zero.
`native_loss_cause_established` stays false; these metrics do not establish
event ownership, native completeness or durable acceptance.

Handled input abort can retain `transport-prefetch-tail.bin` in addition to the
existing pending framing tail and active segment. Their contents/ranges must
not be blindly concatenated or replayed as distinct events. Normal complete
archives retain exactly the prior record framing. The user reports all seven
requested portable modules pass; fresh native verification remains pending.
No platform gate is closed by portable tests or implementation alone.

## Optional storage pressure diagnostics — 2026-11-18

Collector transport v0.1 and recording-report v0.2 may include the optional
administrative `storage_pressure` object, versioned separately as
`ambit.observer-storage-pressure/v0.1`. It contains nonnegative integer maximum
poll/seal/sync/enqueue durations in nanoseconds, completed seal count, clock kind
`process-local-monotonic-duration`, and `native_loss_cause_established=false`.
This is no native record, source identity, segment or authority schema change.
Historical reports without this object remain supported; absence is unknown
timing, not zero stall. It does not change native clean/incomplete decisions.
New regression checks use real SQLite contention, pipe saturation and exact
archive replay; portable execution and subsequent native calibration are pending.

Paired passive preparation accepts exact legacy and storage-aware observer release
recipes. `controller_profiles_from_release` rebuilds the declared storage policy
and optional buffer selection before mapping immutable artifact paths. The mapped
legacy controller profiles remain compatibility inputs for passive launcher
validation; they do not reconfigure the independently armed global capture.
Actual global buffer/storage settings are bound by the selected observer release
and session, not inferred from these legacy profiles. Tests exercise actual profile
decoders and refuse buffer substitution. The user reports both requested
compatibility/controller test modules pass; native pair preparation remains pending.

## Local stream bootstrap and delivery readiness — 2026-11-18

Protected local `stream-bootstrap.lock` coordinates creation of a source directory
and its owner lock with recovery. It is additive coordination metadata and is
not part of any native record, segment descriptor, source context or SQLite schema.
Capture-owned delivery helpers now receive their existing optional `--ready-fd`;
operator identity replay accepts the exact new flag while retaining old commands.
Storage closure reports use existing error fields for failed/forced delivery exits,
so new captures cannot claim lifecycle completion with failed owned helpers.
Historical sealed reports are never rewritten or silently upgraded. New runtime
and operator hashes must be explicitly bound before another activation attempt.

The activation Ansible wrapper admits exactly release v0.1/v0.2, including
explicitly bound previous activation receipts. The root Python driver still
verifies actual release files, hashes and supported capture profiles before
selection. No native schema changes are introduced by this wrapper correction;
legacy ready waits remain250s and continuous waits cover the declared driver
startup budget. All14 v0.2 candidates have staged successfully; new wrapper
regressions and activation are pending.

Release v0.2 optionally carries the profile's explicit
`filesystem_ring_capacity_bytes` in its hashed recipe. The release CLI accepts
`--filesystem-ring-capacity-bytes` only with continuous storage. Staging exposes
`observer_release_filesystem_ring_capacity_bytes`; omitted values preserve old
v0.1/v0.2 identities and profiles. Verification rebuilds the selected recipe,
so changing even a supported capacity in a retained manifest is refused.
Deployment integration passed all three user-run local test modules; native
staging remains pending. The four-host clean capture/control replay passed under
the separate explicit qualification profile; production selection is unchanged.

## Explicit continuous filesystem buffer candidate — 2026-11-18

Capture profile v0.4 admits optional `filesystem_ring_capacity_bytes`, restricted
to integer262144 or4194304. Absence retains262144 and preserves historical
canonical profile bytes; v0.3 rejects the field. No native record ABI, capture
session schema or loss-counter meaning changes. The selected size is used in
the collector command, filesystem context and runtime provenance. Native source
health replay refuses a context capacity different from the selected profile.
Standalone filesystem production configuration still admits only its qualified
256KiB point; a separate observer-candidate validator permits the4MiB trial
without claiming native qualification. Candidate publication/activation and
clean native qualification have not occurred. This is an additive profile input,
not permission to reinterpret old captures as having a larger buffer.

## Archived native calibration inputs — 2026-11-17

The administrative native driver adds paired --continuous-profile and
--continuous-profile-sha256 arguments for an immutable complete v0.4 profile.
Ansible stages canonical profile bytes and binds the actual staged checksum.
Producer/binary/BPF pins, original capture/replay manifests and native source
health remain separate. Optional result fields archived_capture_replay and
archived_source_health do not replace native_kernel_audit, native_filesystem_audit
or independent network/DNS control outcomes. No raw/native record schema changes.

--original-plugstack-sha256 binds exact rollback bytes: the historical known file
or the existing canonical optional notice-only configuration. No additional site
plugin or arbitrary administrative baseline is admitted. The legacy Ansible
variable observer_control_legacy_sha256 remains the input name for compatibility;
in the optional path it must contain the explicitly reviewed current stack hash.
New continuous calibration currently supports clean cells only; incomplete-source
survivor calibration is not relabelled as an established v0.4 capability.

## Cross-client calibration is separate from event schemas — 2026-11-17

The login/node4 procedure records source program SHA256, each retained runtime
pin, actual host/probe/phase and all command outcomes. Phase-pass refers only to
that phase; complete calibration requires all four retained outcomes. Shared
ready/release markers live only under a fresh private test ID. They coordinate
owned calibration helpers, not workflows or production source identity. Archive
publication, raw observation and capture schemas are unchanged.

## Optional delivery-helper startup confirmation — 2026-11-17

Delivery CLI adds optional --ready-fd with token
`ambit-observer-delivery-ready-v0.1\n`. It is emitted on an owned blocking writer
pipe only after stop handlers, queue recovery and worker initialization. Existing
configuration/report/storage schemas and callers without the option are unchanged.
The synthetic probe consumes this token to establish helper startup before stop
testing. This is helper lifecycle coordination, not workload authorization,
observer coverage or platform qualification.

## Archive lock creation correction — 2026-11-17

Stable per-object lock filenames and on-disk metadata schemas are unchanged.
Exclusive creation followed by existing-name open replaces combined nonexclusive
creation/access. Both paths preserve descriptor validation and locking; no
missing-file exception is reclassified as successful publication.

## Explicit POSIX archive metadata protocol — 2026-11-17

Archive filenames, metadata bytes, modes, segment/terminal/receipt schemas and
read-only validation are unchanged. The archive backend now publishes metadata
through conditional link creation under a per-object writer lock. A recognized
same-inode staging alias left by an interrupted publisher is removed only after
exact byte/custody verification while holding that lock. Readers continue to
require one final link; unknown aliases or conflicting bytes remain refused.
This is separate from local control publication, which still uses exclusive
atomic rename. It is not an errno-triggered downgrade or an in-place migration
of failed archives. The existing backend qualification obligation now covers
the actual link/lock/cache/fsync protocol. Worker last_error additionally retains
bounded detail and errno; raw observation and evidence container schemas do not
change.

## Crash-safe single-link storage metadata publication — 2026-11-17

Storage metadata bytes/modes, segment descriptors, queue schema and receipt
schemas are unchanged. Publication now uses exclusive atomic rename rather than
link/unlink. A final metadata file is absent or complete and singly linked even
when its publisher dies; no overwrite is allowed. Unsupported exclusive rename
fails closed and requires backend admission. Old unexplained multiply linked
metadata remain unsafe; no retained source is repaired or relabelled in place.

## Scoped synthetic storage probe — 2026-11-17

`ambit.observer-storage-probe/v0.1` records test ID/actual host, six storage stream
IDs, exact replayed counts, archive terminal pins, remaining local segments, owned
worker interruption/replacement and backlog. Source bytes explicitly identify
synthetic records. Generated boot/producer/storage identities are test namespaces,
not claimed kernel actors. `verification=scoped-storage-probe-pass` has no native
source, workload independence, cross-client lock, power-loss durability or
scientific-measurement implication. Production storage schemas remain unchanged.

## Source-health audit file provenance — 2026-11-17

The file-backed source-health v0.1 result additionally binds replay_manifest_sha256,
capture_manifest_sha256 and original_capture_lifecycle_complete. Source health
cannot upgrade incomplete original capture lifecycle to complete. The reconstructed
input remains `ambit.observer-capture-replay/v0.1` with native_semantics_verified=false;
its immutable byte-only report is not rewritten when the separate audit finishes.
The audit requires the declared original collector owner to be root; exported file
custody can belong to the explicitly selected analysis account. Native schemas and
observation semantics remain unchanged.

## Reconstructed source health — 2026-11-17

`ambit.observer-source-health/v0.1` is a derived audit result over already
custody-verified continuous v0.4 capture inputs. Each source is clean, incomplete
or invalid; all_sources_replayed and all_sources_clean are separate. Existing
native validators retain their schemas and accounting. Native health and exit
codes remain in the result. Successful-exec v0.1 has arguments_complete=false;
v0.2 argument read/truncation counters are checked separately from record delivery.
Measurement, platform qualification and workflow attribution remain unestablished.
This in-memory API does not verify files or replace archive manifest verification.

## Retrospective ISC propagation products — 2026-11-30

`ambit.isc-propagation-contract/v1` pins the historical editions and defines the
feedback and retry endpoints. Derived `ambit.isc-propagation/v1` products use
their own stable visit and attempt identifiers and retain the original
occurrence IDs. Rank-runtime witnesses add their own occurrence identity.
Source pointers refer to the pinned edition or to the independently verified
rank report. Archived `study-history/v1` transitions retain their meaning as
adjacent accepted jobs in evidenced submission order.
[Reproduction and coverage](ISC_PROPAGATION_RESULTS_V1.md)

The follow-up replay can add `publication` and `publication_proof` on
aggregation attempts under the pinned write-once ensemble adapter. It
distinguishes creation from successful reuse and leaves ambiguous journal
histories unresolved. The underlying receipts and original schema are
preserved. [Evidence rule](ISC_PROPAGATION_RESULTS_V1.md#follow-up-gap-audit-and-e257-correction)

`ambit.isc-propagation-corrected-release/v2` is the accepted input index for
post-E257 analysis. It pins both replay receipts and the original comparison
edition, plus the assignment crosswalk and claim coverage. The coverage file
uses `ambit.isc-claim-coverage/v1` and records scientific verdict and coverage
state separately. [Canonical release](ISC_PROPAGATION_CORRECTED_RELEASE.md)

## Archived reconstruction, immutable closure pins and continuous releases — 2026-11-17

Delivery worker reports and the corresponding storage-report worker entries can
carry `shutdown_acknowledged`. New workers emit it after a cooperative stop.
Historical reports retain their original fields. An explicit archive recovery
may add `delivery_shutdown_recovered: true` to the derived replay and native
health reports. The original capture terminal and its lifecycle flag are
preserved. Byte reconstruction, native source health, and workflow attribution
remain separate checks.

`ambit.observer-recording-report/v0.2` adds storage_terminal_sha256 to the closed
reader report. It pins the complete stream before asynchronous delivery finishes.
Archive replay uses that pin and preserves measurement_complete=false. Earlier
prototype v0.1 reports require their captured receipt. Capture profile/session
v0.4 and storage payload/terminal v0.1 remain distinct from native event schemas.

`ambit.observer-capture-replay/v0.1` records input capture-manifest identity,
per-source archive-terminal/source-context pins, restored native byte/record counts
and original collector ownership. The new output is derived, not a relabelled raw
capture: native_semantics_verified=false and scientific_measurement=false. Actor
context, original native byte order and terminal counters are preserved. Original
source paths remain provenance; an archive copy's current access path is separate.

`ambit.slurm-observer-release/v0.2` binds storage policy into release identity and
selects v0.4. The legacy v0.1 recipe still hashes to its original identity. New
`ambit.slurm-observer-capture-ready/v0.1` is the final atomic v0.4 startup checkpoint:
binding/profile digests, owner PID and exact reader/transfer actor commands/PIDs.
The operator validates live ownership; this is setup readiness, not trace quality.
No new native event ABI, workflow classification rule or platform admission is
introduced by these local implementations.

## Continuous capture and recording-source formats — 2026-11-17

Unadmitted profile/session `ambit.slurm-observer-capture-{profile,session}/v0.4`
selects isolated pipe readers and segment storage for the existing six sources.
The profile replaces cumulative maximum_output_bytes with closed `storage`
settings: spool/archive paths, worker count, segment bytes/seconds, minimum free
bytes, delivery grace and worker stop timing. V0.3 remains separate and unchanged.
V0.4 session maximum_output_bytes=null is historical-summary compatibility only;
budget_enforcement states segment rollover, with metadata byte size labelled
separately from native record bytes. The ready token explicitly ends in v0.4.
Legacy raw-network session replay refuses this version pending the archived route.

`ambit.observer-recording-configuration/v0.1` binds channel/session, native
host/boot/collector PID and digest, BPF/profile pins, scope, expected successful
exec producer when applicable, native metadata digests and local writer settings.
Actual source identity comes from strict decoding of native context. The source
bundle `ambit.observer-storage-source/v0.1` retains those configuration bytes and
base64 copies of native context/metadata. Its digest is the storage stream context
pin. This does not infer workflow membership from configured names or PIDs.

`ambit.observer-recording-source/v0.1`, `ambit.observer-recording-report/v0.1`
and `ambit.observer-recording-failure/v0.1` retain setup binding, exact transport
counts/closure or explicit failure/tail location, respectively. Native channel
cleanliness stays null. `ambit.observer-capture-storage/v0.1` records owned
reader/worker shutdown, source stream reports, prior archive terminal receipts
and remaining backlog. Every completeness field concerns its own storage scope;
measurement_complete remains false. Native JSONL/fixed record bodies and native
event schemas are unchanged.

`ambit.observer-delivery-destination/v0.1` is immutable per-ledger administrative
destination binding. It prevents concurrent conflicting root configurations;
it does not establish backend filesystem identity or permit automatic migration.
No installed v0.4 release, archived semantic replay or native admission is claimed.

## Observer transfer worker and optional native pipe mode — 2026-11-17

New unadmitted schemas: `ambit.observer-delivery-configuration/v0.1` binds separate
spool/archive directory trees plus lease/poll timings; the canonical configuration
bytes require an operator-provided SHA256. `ambit.observer-delivery-worker-report/v0.1`
retains stop reason, recovery findings, cumulative transfer/retention/error counts
and remaining local backlog. `ambit.observer-archive-terminal-receipt/v0.1` records
the prior accepted terminal digest and archive location for an exact source stream.
All retain measurement_complete=false. These formats do not replace native source
terminal records, establish workflow identity or assert ongoing backend health.

Native collector CLI extension `--record-output-fd FD` is explicit and trailing;
legacy arguments/file behavior remain the default. The pipe emits original native
JSONL or fixed-width ABI bytes, not the eight-byte storage frame container.
Readiness has a separate FD; pipe failure uses existing write-failure accounting.
Updated builds must bind the common C header. Live v0.4 profile/reader/deployment
integration has not been admitted; existing installed v0.3 remains unchanged.

## Segmented observer storage formats are independent of native event schemas — 2026-11-17

New, unadmitted library formats: `ambit.observer-segment/v0.1` descriptors and
`ambit.observer-storage-terminal/v0.1` stream closure. A stream identity binds
native host/boot/producer/channel/session and context digest plus a distinct
storage generation UUID. Source context bytes accompany the stream. Segment
ordinals and record ranges order that source only; transfer order is not native
event order. Each payload record is preserved inside an unsigned eight-byte
network-order length frame, bounded to 4 MiB per record in this format. Native
record bodies and semantic schemas are unchanged. Legacy raw-file readers must
not be pointed at the framed storage container.

The per-host SQLite ledger uses user_version1 and rollback/EXTRA synchronization;
unknown versions or journal modes are refused without migration/reset. It stores
delivery metadata only. Archive receipts bind exact logical identity, descriptor
and payload hashes and declared filesystem durability contract. Storage closure
always retains measurement_complete=false. Native source health, authenticity,
attribution and full-trace completeness require separate verification.
The unadmitted pipe reader adds `ambit.observer-collector-transport/v0.1`
closure/failure metadata, with exact byte/record counts, framing selection,
pending tail count and native_channel_clean=null. JSONL line boundaries and
explicit fixed-width ABI sizes are transport framing only. An incomplete tail
is retained as `transport-tail.bin`, never silently padded or dropped. Native
source semantics and cleanliness require their independent verifier even after
complete pipe EOF. Collector output options/live capture profile and archived
semantic replay integration are pending. Existing source evidence and installed v0.3 behavior
have not been rewritten or reinterpreted.

## Passive pair deployment retains existing observation schemas — 2026-11-17

The v02 pair deployment selects `ambit.lammps-paired-diagnostic-config/v0.2`:
registration source removed, passive-hook source required; old v01 remains
historical and cannot start new work. A verified immutable observer release maps
to existing controller process/filesystem/network v0.1 and passive executable
profile v0.3. Neither source record semantics nor normalization changes here.
The mapping rejects inconsistent release recipes and starts no collectors.
The Mac operator receipt `ambit.paired-observation-intent/v0.1` records pair ID,
configuration/runtime digests and per-host session/release/driver references.
Its workflow_attribution remains not-established; it is not native job membership
or a measurement package. Failed/unknown program outcomes, recorder stop failures
and raw-source quality stay separate. Native deployment and pair audit are pending.

## Operator upgrade provenance is separate from observation schemas — 2026-11-17

The standalone administrator driver accepts paired `--previous-release-id` and
`--previous-runtime-sha256` only for prepare. Complete previous-bundle verification
and exact current optional-stack comparison precede session/unit publication.
The play additionally binds the per-host prior successful activation and manifest.
Prepared receipts add `previous_release_id`; upgraded sessions retain protected
`previous-release.json` next to the unchanged plan and exact original stack bytes.
Rollback still compares actual current bytes before restoring the saved preimage.
Optional arguments preserve initial and same-release preparation without a
previous manifest. Missing/mismatched pairs, foreign prior activation or changed
stack bytes fail closed. No sensor, source health, workflow or normalization
schema changes occur in this operator-only correction. Actual installed upgrade
has not yet been qualified.

## Failed-peerless-send representation scoped native-qualified — 2026-11-17

Four net-recorder-diag-20261117-002 receipts validate subtype3, sensor/JSONv0.4
and canonical producer0.3 for the controlled failed unconnected UDP send. Native
errno89, task/socket identity and absent destination/byte count survive saved
source replay. Positive outcome is never invented. Candidate separation also
qualifies clean non-socket source closure and preservation of the actual open
socket boundary. Exact pins are in readiness; peerless shutdown and other
families/errors remain represented/C-tested, not established by these native cells.
Installed observer archives must include the matching generic subtype dispatcher
before these binaries are selected. Old subtype1/2 bytes and failed terminals
are not changed or promoted by this qualification.

## Explicit failed socket call with verified peer absence — 2026-11-17

ABI3 retains its 352-byte layout. Subtype3 admits only failed send/shutdown with
nonzero errno, no remote endpoint and no transferred bytes. A native socket/file
witness establishes actor/cookie/namespace/transport; a separate kernel-state
check establishes peer absence. Failed kernel reads or unestablished topology
cannot be converted to that absence. Old subtype1 and disconnect subtype2 remain
closed; their decoders reject subtype3. Generic dispatch now lives in
`network_socket_record_decoder.py`; the earlier disconnect-module entry point is
a compatibility wrapper. Unknown wire subtypes fail closed.

Only these new events use `ambit.network-sensor/v0.4` and
`ambit.network-sensor-jsonl/v0.4`, with explicit transport. Context, health, older
socket events and disconnect versions retain their bytes/versions. Canonical
network operation producer0.3 admits the peerless failed form; older producer0.1
and disconnect producer0.2 cannot accept it. Existing SEND/SHUTDOWN operation
names remain. Missing destination stays None; a native failure is not promoted
to a task-policy decision or success. This does not establish R/G classification.

Descriptor candidate/admitted tables are internal state; raw/counter ABI is
unchanged by their separation. Existing socket verification still owns admission
counters and strict drain/loss checks. A cleanup hook retires unverified scratch
on thread exit without emitting process observations or deleting admitted calls.
No new measurement sensor family or execution-control path is introduced.

`ambit.network-recorder-correction-qualification/v0.1` requires clean empty
network output for a blocked pipe, a clean retained failed UDP send with exact
actor/cookie/errno and versioned normalization, and the unchanged explicitly
incomplete boundary for an actual open socket. Additional loss cannot hide inside
that expected partial case. Sealed-file replay performs the same checks without
rerunning work. This corrected generation is not yet native-qualified.

## Remaining-recorder diagnostic has no raw-stream admission effect — 2026-11-17

`ambit.network-recorder-diagnostic/v0.1` is a separate controlled diagnostic
summary and per-case evidence, not a socket event or replacement terminal. It
binds the already-qualified disconnect-002 configuration/runtime/native inputs,
the staged driver digest, observed fixture/collector lifetimes, actual syscall
errno/result, raw map metadata/value snapshots and unchanged native terminals.
Map IDs and the actual owned collector are checked; truncated kernel map names
are not treated as distinct identities. Proc/map snapshots are bounded diagnostic
observations, not atomic evidence of historical calls or complete workflow
attribution. An unconnected failed send is not called blocked/successful, and a
diagnostic procedure return0 does not turn an incomplete source into a clean one.
No producer, raw ABI, counter schema, normalization or task-classification changes
are made in this diagnostic step.

## Disconnect representation now scoped native-qualified — 2026-11-17

Disconnect-002's four nodes4–7 receipts establish clean native subtype2/op8
capture and independent replay through raw, versioned sensor JSON and canonical
normalization for the controlled disassociation fixture. Required failed Unix
disconnect and zero-port send retain errno and failure; no successful peer or
transfer is invented. Per-host/configuration/artifact pins are in readiness.
Historical failed terminals remain incomplete. This validates the existing
disconnect representation on these fixtures, not installed-observer integration,
universal socket coverage or task-contract/G admission.

## Failed zero-port destinations remain attempts, not established peers — 2026-11-17

Disconnect-001 retained native bytes expose a failed UDP send to 127.0.0.1:0
with errno22. The native validator previously rejected it although the existing
Python socket, JSON and canonical schemas already represent port0 and failed
outcomes. Corrected native admission accepts port0 for an explicitly failed
connect/send only. It does not admit successful transfers to port0, invent bytes
transferred, or replace a missing endpoint with a target. No new ABI, subtype,
JSON schema or normalizer version is introduced by this alignment. Historical
rejected counters/terminals remain unchanged and incomplete.

The peer-map error comparison now uses signed32 errno consistently across helper
return encodings. Linux5.15's verifier can replace helpers with native int-returning
map callbacks; see [verifier source](https://github.com/torvalds/linux/blob/v5.15/kernel/bpf/verifier.c#L12205-L12234).
Regression checks cover both encodings and preserve real update/delete errors.
Linux UDP can unhash an automatically allocated local port on disconnect; see
[UDP source](https://github.com/torvalds/linux/blob/v5.15/net/ipv4/udp.c#L1840-L1863).
Fixture rebinds are controlled calibration calls, not changes to measured jobs.

## Explicit disconnect admission; attached qualification pending — 2026-11-17

The corrected socket producer retains ABI 3's 352-byte layout but introduces
record subtype 2 exclusively for operation 8 (disconnect). Subtype 1 remains
closed to its original operations 1–7. Old decoders reject subtype 2; the new
dispatcher validates each subtype separately. Generic address decoders still
reject AF_UNSPEC: only connect-address handling recognizes disassociation.

Disconnect events use `ambit.network-sensor/v0.3` and the corresponding
`ambit.network-sensor-jsonl/v0.3` envelope, with explicit transport and no remote
endpoint. Errno and succeeded/failed/denied outcomes remain distinct. Context,
health and legacy socket events retain their old versions and byte encoding.
Canonical `network.disconnect` uses the existing generic operation schema with
network normalizer producer version 0.2 and explicit transport; old network
operations retain producer 0.1. Old producer admission cannot accept disconnect.
This is observation/normalization admission, not contract classification or G.

Peer association is retired before a new verified connect outcome is used. A
successful understood connect installs its new peer; disconnect or failed connect
does not preserve the previous address as authoritative. Output loss cannot leave
an old association installed. Existing loss counters and terminal checks remain
strict. No historical failed stream is rewritten or upgraded to clean.

`ambit.network-socket-disconnect-qualification/v0.1` binds two native recorders,
configuration, observed actors, raw events, terminal counters and independent
syscall witnesses. Its scope is controlled disconnect/reconnect only. Passing it
does not establish unrelated pending-call/peer-miss fixes, interruption coverage,
whole-workflow qualification or scientific measurement.

## Disconnect diagnostic is not a corrected network stream — 2026-11-17

`ambit.network-disconnect-diagnostic/v0.1` reports a source-pinned comparison of
modeled-memory execution of production endpoint functions and, on Linux only,
actual controlled socket calls. It explicitly carries diagnostic_only=true and
bpf_attachment_qualified/scientific_measurement=false. Native syscall outcomes,
peer changes, parser rejections and error controls remain separate facts; it
does not emit a replacement raw sensor event or alter historical failed terminals.
No network ABI, operation enum or normalization admission changes in this step.
Any later support for disconnect must preserve its distinct semantics/outcome and
the compatibility boundary before affected measurement data are admitted.

## Operator shutdown correction preserves prior source failures — 2026-11-17

The session001 raw manifests and incomplete owner/source terminals remain sealed
and unchanged. Service signal ordering is corrected in a new operator driver/unit
generation, not by relaxing capture validators or resetting network counters.
New operator results include `operator_driver_sha256`; retained audit binds that
actual generation. The original session's explicitly recorded historical driver
pin is supported without inventing the field in old receipts. Raw schemas remain
unchanged. Forty-two unadmitted filesystem returns are visible in session001 raw
v0.2 terminals; this diagnostic does not infer their actors or perform full stream
normalization. Login argv truncation and network failures remain explicit.

## Operator session wiring preserves raw source schemas — candidate 2026-11-17

Fresh operator session plans bind a verified release, two exact unit commands,
new private output paths, the prior managed plugstack and the candidate slot.
These are deployment/ownership receipts, not native workflow membership. The
existing capture session/profile v0.3 and notice journal raw schemas are reused
without rewriting evidence. Setup readiness checks live process/file facts and
does not replace independent semantic replay. Stop leaves the optional hook in
place; rollback restores only exact saved managed bytes. Both retain evidence
and act only on their owned services. Historical qualification inputs and their
success/failure meanings remain unchanged. New native execution is pending.

## Immutable passive observer release v0.1 — 2026-11-17

`ambit.slurm-observer-release/v0.1` binds the closed15-artifact inventory, existing
capture-profile v0.3, exact optional stack candidate and disabled activation state.
Its identity hashes actual role digests and fixed operating bounds, including
runtime bytes independently of native build provenance. Manifest bytes/profile/
candidate are reconstructed and compared during read-only verification; extra,
missing, aliased, corrupt or unexpectedly writable release files are refused.
The release is administrator installation metadata, not raw evidence, workflow
membership, source health or scientific measurement. Historical sources/profiles
are never rewritten or reinterpreted by this staging path. Native event/terminal
schemas remain unchanged. Activation and fresh session publication are separate
pending lifecycle operations, not implied by `release.json` existing.

## Ordinary submissions and passive pair preparation — candidate 2026-11-17

| Artifact | New behavior | Retained compatibility |
|---|---|---|
| Fixed attempt plan v0.7 | Ordinary Slurm argv without native AMBIT authorization options | v0.5 reconstructs its original selectors only in replay/recovery; immutable bytes and submission receipts must agree. |
| Authored attempt plan v0.6 | Existing ordinary submission and worker environment remain | No new layout or hidden selector insertion. |
| Paired config v0.2 | Same closed top-level fields, source role `passive-hook` replaces `registration` | v0.1 remains decodable for documents/history but new live prepare/run refuses it. |
| Observation intent | Existing native run plan v0.3 API, no workload image/executable allowlists | Declared experiment metadata only; not native job membership or launch permission. |
| Pair diagnostic v0.2 | Reports current passive-path coverage gaps | Original v0.1 summaries retain historical limitations. Scientific/full-workflow flags remain false. |

The exact optional stack slot is validated using an immutable release path and
fixed bounded notice socket. Protected-file reading binds root custody and, when
explicitly supplied, the service owner of the immediate Slurm config directory.
No receiver liveness requirement is added to ordinary Slurm submission. Platform
installation/capture wiring and continuation/contamination gates remain pending.

## Filesystem v0.2 ordinary native accounting checked — 2026-11-17

Four fslife-001 receipts validate the paired72-byte counter layout, explicit
`entry-admitted-openat` terminal, Python reader compatibility and native file-object
controls. Entries/returns/operations/output counts agree with unadmitted returns0.
This does not newly qualify positive boundary counts, forced inflight timeouts or
cleanup-error paths on Linux; those retain compiled C regression evidence. No old
data is reinterpreted and no workflow membership/absence claim is widened. Source
and scientific completeness remain separate.

## Filesystem entry-boundary accounting — candidate 2026-11-17

| Source | New declaration | Compatibility and admission |
|---|---|---|
| Raw open record | ABI v0.1/672 bytes unchanged | No old events rewritten. |
| Kernel counter map | `unadmitted_exits`, total72 bytes | New loader requires exact PERCPU_ARRAY/value size; select collector/BPF together. |
| Collector terminal | `ambit.filesystem-collector-terminal/v0.2` plus `operation_boundary: entry-admitted-openat`, `unadmitted_exits` | Closed fields; old v0.1 accepts neither extra field. Both schemas retain original total return counts. |
| Normalized health | `ambit.filesystem-sensor-jsonl/v0.2` health records with both fields | Context/events retain v0.1. Both health endpoints must declare the same boundary. Total returns and uncertainty survive encode/decode. Old health round trips unchanged. |

Clean v0.2 requires admitted entries == completed/submitted/received/written
operations == total returns minus unadmitted returns, with zero real pending,
update, reservation, ABI, write and runtime failures. This is a source-window
declaration, not a claim that unadmitted returns are harmless or outside a workflow.
Full coverage/absence claims still require workflow window and actor admission.
Old node5 pending-miss evidence remains incomplete; it is not migrated into clean
v0.2 data. Existing fixed-generation campaign gates remain separately frozen.

The administrative qualification now requires explicit collector and BPF overrides
as one pair, validates both custody/pins and leaves installed profiles untouched.
Older BPF-only override inputs fail preflight; do not rerun old IDs. Python reader
archives must be rebuilt for the new health/terminal versions. Portable Python
and fresh native qualification remain pending;13 standalone C controls pass.

## Independent retained DNS gate closes without source repair — 2026-11-17

All four retained DNS semantic replays pass using the original protected driver,
runtime, manifest and native source bytes. Node5's original combined qualification
remains failed, and its filesystem terminal remains v0.1/detected-incomplete.
Independent DNS attribution is qualified only for the declared IPv4 UDP control.
No schema, counter, source-health or whole-workflow admission semantics change.

## dnsa-001 independent-source diagnostic boundary — 2026-11-17

The failed node5 filesystem terminal remains v0.1/detected-incomplete with one
pending miss. No counter interpretation or admission rule is changed. A separate
read-only diagnostic reuses exact retained driver/runtime bytes, custody/manifest
checks, existing network semantic replay, native process joins and DNS actor
checks. Independent DNS success cannot promote the combined trace or filesystem
source to clean. Original wrapper/owner/qualification results remain retained.
The diagnostic is pending; no new raw or scientific schema is introduced.

## Administrative active DNS actor receipt — candidate 2026-11-17

No raw ABI or scientific schema changes. Optional `native_dns_actor_audit` and
`dns-actor-control.json` retain selected PID/raw record ordinal references,
verified resolution counts, an independently corroborated unrelated subject,
unselected resolution count, `dns_activity_qualified`, and
`workflow_attribution: selected-native-controls-only`. `measurement_complete`
remains false. The protected staged DNS test program is separately hash-bound.

`observer_dns_actor_controls` selects `--dns-actors`, incompatible with socket
actor or recorder interruption modes. Existing v0.2 DNS decoder/pair/outcome
projection and whole-source replay are reused. Successful selected controls
cannot erase raw background activity, unpaired records, failed source health or
uncertainty. Final wrapper checks active DNS explicitly; healthy empty capture
is insufficient. Portable/native verification is pending.

## DNS interruption and three-role control contract checked — 2026-11-17

DNS-001 passes all four native hosts under the same administrative interruption
contract already checked for transfer and connection roles. An empty killed DNS
prefix remains incomplete; absence of queries is not inferred. Both surviving
socket roles replay clean and contain post-signal events. No raw ABI, scientific
schema, normalization, actor membership or classification semantics change.

## Connection interruption natively checked — 2026-11-17

Four connect-001 reports validate the existing administrative interruption
contract: exact killed role, incomplete raw prefix, clean surviving roles,
post-signal recording and completed independent work. No raw ABI, scientific
schema, normalization rule or attribution claim changes. DNS is empty; its
interruption control and active-query coverage remain distinct open checks.

## Final administrative gate selects the declared mode — 2026-11-17

The wrapper's network interruption branch now requires
`network_failure_qualified: true`, the exact requested `network_failure_role`
and `network_failed_source_complete: false`. It no longer requires the healthy
prearming flag for an intentionally interrupted source. Filesystem interruption
and healthy capture retain their separate result requirements. No raw/receipt
schema, source-health semantics or retained evidence changes. The original
transfer-001 wrapper failure and four successful native control receipts remain
part of the history; a corrected assertion does not rewrite that wrapper outcome.

## Administrative network interruption receipt — candidate 2026-11-17

No raw ABI or scientific schema changes. The administrative driver adds optional
`network_failure_role`, `network_failure_work`, `network_failure_qualified`,
`network_failed_source_complete`, `network_raw_prefix_bytes`,
`post_fault_recording` and `control_outputs_quiesced` report fields. The private
ownership-checked signal helper is shared with the existing filesystem control.

Interruption replay permits the selected network source alone to have no terminal
file; a fabricated terminal fails. All retained files remain manifest-covered.
Both surviving network roles must replay under their exact profile, host, boot,
collector, scope and interval. The killed role is reported in `failed_roles`,
`network_channel_clean` and `measurement_complete` remain false, and semantic
verification is `surviving-sources-only`. Socket survivors require post-signal
events. DNS survival can be empty and does not establish active DNS or absence.
Joined post-signal executions and decoded file records establish recorder
continuation only; `workflow_membership_established` remains false. No prefix is
repaired, no successful terminal is invented and old failed data is not admitted.

## Ordered socket lifecycle and selected actors natively calibrated — 2026-11-17

Nov17 neta-002 passes on nodes4–7 using the pinned ordered-lifecycle-001 collectors
and unchanged v0.3 BPF layouts/relative-peer Python runtime. Native socket entry,
return, submission, receipt and write counts agree without reported source loss.
Selected native process/resource/outcome controls and actual concurrent same-UID
exclusion pass. This qualifies those source/actor controls only; it does not widen
the raw observation domain, resolve old incomplete data, infer whole-subtree
workflow membership, validate DNS absence or establish eventual async outcomes.
Scientific source/graph/context admission and network-recorder death remain
separate gates. Source schemas and classification semantics are unchanged.

## Independent network stimulus declaration — candidate 2026-11-17

The administrative unrelated-work result records `rounds` and `interval_seconds`.
One declaration sets the generator's600 rounds, the repeated-output parse bound
and expected result count; interval5ms replaces100ms while retaining nominal3s
pacing. First witnessed socket objects remain open through the remaining rounds;
TCP clients explicitly bind ephemeral ports. This improves known-object control
identity without deriving it from timing or weakening native socket matching.
The actual concurrent-event requirement is unchanged. Process-lifetime overlap
without an overlapping network event still fails. Raw ABI, scientific schema,
task contract, actor binding rules and measured workflow execution are unchanged.
Portable/background verification and fresh native admission remain pending.

## Ordered source lifecycle and bounded admitted-call drain — candidate 2026-11-17

Active v0.3 multi-hook producers now attach return/detail hooks before syscall
entry hooks; empty/missing admission attachment fails setup. Shutdown removes
entry hooks first, keeps the return path for already admitted calls, and drains
the closed known pending-map set for at most2 monotonic seconds. Unsupported
pending-map layout or clock/read errors fail closed (runtime81); admitted calls
still open at the deadline retain an incomplete boundary (runtime80). Existing
detach78 and drain79 failures retain precedence when earlier. Full detach then
precedes last ring drain and counter snapshot. No raw ABI, outcome classifier,
canonical identity or scientific measurement schema changes, and no old terminal
or count is rewritten. Corrected binaries require fresh pins/native qualification.

Source health and selected actor checks remain separate. Read-only diagnosis may
describe known matching records in an incomplete source, but cannot publish that
source as clean, establish missing-call outcomes or admit a scientific measurement.
The complete workflow and eventual asynchronous outcomes remain unqualified.

## Collector shutdown order and synchronous calibration — 2026-11-17

Wire ABI, raw errno, normalized outcome mappings and canonical identity are
unchanged. Linux EINPROGRESS115 remains a pending connection outcome; printed
worker results do not promote it to success/refusal. The administrative control
now requests blocking connects to calibrate immediate kernel returns; that is a
declared test condition, not a requirement for observed workflows or proof of
eventual asynchronous connection outcome coverage.

The shared native socket collector detaches owned links before draining the ring
and sampling counters, keeping object/maps alive through finalization. Detach
failure runtime status78 and final drain failure79 retain an incomplete terminal;
earlier errors take precedence. Binary hashes must be repinned for the corrected
collector. Historical terminals and raw bytes remain immutable; no loss counter
is reset or omitted and node5's old mismatch remains incomplete. Portable tests
pass by user report; native shutdown and actor controls are pending.

## Administrative network actor control receipt — 2026-11-16

Actor-control stdout admits two declared frame types only when explicitly enabled:
exact rank markers and exactly two distinct network witness records with the
closed field set. Unknown lines and malformed/duplicate frames remain invalid;
default marker-only mode does not accept network frames. This parsing is not
platform attribution. Failed output checks now retain optional
`work_validation_failure` with case, actual return code and bounded output tails.
Return-code failure takes precedence over output validation; no unknown outcome
is promoted to success from printed markers.

Failed work cases now retain optional `work_failure` with case, return code and
bounded4096-character stdout/stderr tails. These describe administrative test
work only, not source completeness or workflow outcome inference. Full logs stay
immutable. The staged control script explicitly receives0444 permissions on its
new owned descriptor; no retained artifact is chmodded in place or replaced.

The portable test-only traffic mode prints the same port-witness shape but does
not establish refusal. Raw admission continues to require the actual failed
connect for that port. It is not selected by the native driver. Timeouts keep
their unknown/uncompleted control status rather than becoming refused operations;
no raw schema or outcome mapping changes.

The existing native qualification receipt gains optional `native_network_actor_audit`
only in explicitly selected actor-control mode. It reports selected subject PIDs
with producer-role/raw-record-ordinal references, counts of verified controls,
unrelated same-UID activity exclusion and observed concurrency. Its attribution
scope is `selected-native-controls-only`; `measurement_complete` and
`dns_activity_qualified` remain false. `network-actor-control.json` also retains
port witnesses and independently proved unrelated-child lifetime. Raw streams,
ABI, normalized operations, canonical identities and classifier semantics do not
change. References bind the raw files already covered by the enclosing immutable
qualification manifest. Counter/source replay must pass before this control is
admitted. Background rows are not dropped or silently declared unrelated in a
general workflow graph. Portable and White Lion verification remain pending.

## Optional socket address producer correction — 2026-11-16

No wire layout, endpoint kind, JSON shape or normalization identity changes.
A returned recvmsg name length0 preserves verified peer facts or explicit absent
peer evidence; it does not fabricate an unnamed Unix endpoint. The unchanged
pointer is still checked against the entry pointer. Unreadable headers and
inconsistent absent-pointer/nonzero-length shapes retain their failure handling.
Accept4 can omit user address outputs: the successful inet/unix accept fexit
hook supplies the actual new socket, from which the existing peer reader obtains
facts. A missing peer for this accept still fails admission. Loss counters and
strict ABI validation are unchanged. Historical raw streams remain immutable.
Five focused modules pass by user report; a newly pinned native producer and
White Lion qualification remain required. Existing Python runtime is reusable.

## Relative Unix pathname domain correction — 2026-11-16

Unix PATHNAME/kind2 records can contain relative pathname bytes. The layout,
endpoint kind and JSON field shape do not change; the old implementation's
absolute-only raw-domain restriction is corrected for a new pinned runtime/native
generation. Empty names, embedded NUL, invalid flags and nonzero padding remain
invalid. Abstract/unnamed rules are unchanged. The raw codec preserves exact
relative bytes; no leading slash, working directory or mount identity is inferred.
`derive_network_endpoint_identity` and canonical normalization reject a relative
Unix pathname explicitly until its required path context can be established.
Historical failed capture health is never rewritten. Older runtime9757780a does
not admit these relative records and must not be used with the new collector.

The diagnostic-only peer-read context map adds no raw ABI/terminal fields.
Its key packs reason in bits0–7 (1=message header read,2=name/length inconsistency,
3=message pointer changed,4=socklen read), descriptor-I/O flag in bit8, message/
address/length-pointer-or-value presence in bits9/10/11, operation in bits12–15
and remote family in bits16–31. Presence is not pointer identity. A bounded
32-entry per-CPU ledger is reported as `peer-read-context length=<key> count=<n>`;
the existing aggregate loss counters remain authoritative, including if diagnostic
capacity is exhausted. Changing the internal header helper error classification
does not change any caller's failure acceptance.

## Bounded native recorder diagnostics — 2026-11-16

Administrative receipts optionally include `recorder_diagnostics` after owned
observer quiescence: owner terminal, per-source native terminals and stderr tails,
with explicit read/custody errors. Source files are verified through protected
file reads of at most65536 bytes each and stderr output is bounded to8192
characters per source. Diagnostic content is neither source admission nor a
replacement for immutable raw inventories/semantic replay. Missing, unsafe or
oversized logs do not turn a failed capture into a pass; original failure fields
are preserved. No raw schema or native artifact changes.

## Socket endpoint replacement correction candidate — 2026-11-16

No socket ABI, source schema, permitted operation or validator rule changes.
Producer reconstruction clears previous endpoint metadata/padding; Unix abstract
names copy only declared bytes. A verified unnamed Unix endpoint uses family1,
kind4, port0, length0 and zero address bytes. A receive result with zero name length
does not itself prove unnamed identity: retain separately observed peer state or
absence. Two-byte unnamed addresses require an actual Unix transport; invalid
short other-family names remain capture failure. The same helper covers recvfrom
and recvmsg. A pathname read filling its buffer retains the existing truncation bit
conservatively rather than asserting a complete identity.

The native collector still rejects malformed records, retaining counters and an
incomplete terminal. Up to eight rejected complete-record byte strings are emitted
as hex to protected stderr for diagnosis; they never enter accepted events.raw.
Historical net-001 remains invalid/incomplete, not silently normalized. Current
Python replay archive9757780a can decode the unchanged formats after native rebuild;
new collector/BPF hashes require fresh explicit qualification inputs.

## Native six-source qualification inputs — 2026-11-16

Passive native qualification now requires `--network-inputs` and
`--network-inputs-sha256`. The root-local JSON contains exactly `dns_server_port`
and `producers`; producers are exactly `dns`, `socket-connect-shutdown` and
`socket-lifecycle-transfer`. Each requires collector/BPF-object paths and their
SHA256s. Only exact fresh qualification asset paths and modes0555/0444 are
admitted. The driver constructs a v0.3 capture profile and preserves the candidate
input receipt; installed profiles remain unchanged. No configured subject PID,
launch-plan field or inferred legacy role is accepted.

Native manifests require all three network context/raw/terminal/stderr sources.
The existing `replay_network_capture` checks their health and context; clean
admission fails if any failed role remains. A passing native administrative
startup/replay control is still not controlled workflow network attribution or
non-applicability evidence. Historical qualification packages retain the exact
driver/archive that produced them; the current driver adds no live v0.2 fallback.

## Active six-source capture contract — 2026-11-16

Active live profile/session contracts are
`ambit.slurm-observer-capture-profile/v0.3` and
`ambit.slurm-observer-capture-session/v0.3`; readiness is
`ambit-slurm-observer-capture-ready-v0.3`. A complete profile requires all six
producer pairs plus the cgroup probe and explicit DNS port. The added roles are
`network_dns`, `network_connect_shutdown` and `network_lifecycle_transfer`, each
with collector/BPF paths and exact SHA256s. Live profiles omitting network roles
are rejected. Historical v0.1/v0.2 captures retain their original archive/pins;
there is no live-profile compatibility fallback in the new owner.

New source directories are `network-dns`, `network-connect`, `network-transfer`,
each retaining `context.jsonl`, `events.raw`, `terminal.json`, `collector.stderr`.
Existing network v0.2 context, socket v0.3 ABI and dynamic-DNS v0.2 ABI/terminal
formats remain unchanged. Ring capacity is4194304 bytes per producer; drain
interval is25000 microseconds for DNS and100000 for sockets. Bindings retain
actual collector PIDs, distinct source instances, live versus explicit test-only
platform origin, pre-trial readiness and final capture-stop boot time.

`replay_network_capture` consumes already manifest/custody-verified bytes and
reuses existing decoders and loss accounting. It checks exact scope, host/boot,
source binary/PID/instance, operating point and capture interval. Its semantic
replay pass can accompany `network_channel_clean=false`; failed roles stay
explicit. `workflow_attribution=not-established`, `measurement_complete=false`,
`full_workflow_qualified=false` and `not_applicable_established=false` remain
mandatory conclusions here. Empty or clean streams never establish coverage by
themselves. Finalizing the owner does not rewrite raw source health or perform
classification/G.

## Administrative filesystem-failure qualification — 2026-11-16

Native fsf-001 passes the scoped failure contract on four hosts: overall
qualification exit0 accompanies expected observer exit65 and
`filesystem_source_complete=false`. Both work ranks per host finish normally.
Qualification success must never be interpreted as successful source capture;
the intentionally interrupted filesystem prefix remains incomplete.

`--filesystem-failure` is an explicit passive-capture qualification mode, not a
live product profile field. It expects recorder SIGKILL/owner exit65, peer exits0,
`capture_lifecycle_complete=false`, `measurement_complete=false`, semantic replay
pending and the exact source failure. The qualification can pass its independence
test with `filesystem_failure_qualified=true` while
`filesystem_source_complete=false` and `passive_prearming_qualified=false`.
No raw sensor schema or clean-source admission rule changes. Only this expected
failure mode permits the manifest inventory to lack the killed filesystem
recorder's native terminal; its retained prefix is never relabelled a clean
source. Process/successful-exec source decoding and corroboration remain required.

## Qualification-only filesystem BPF selection — 2026-11-16

Native fs-002 passes the bounded candidate control: sixteen corroborated actors,
sixteen held-object successful opens, sixteen access denials and sixteen absent
file attempts. Failed attempts remain object-unresolved. This validates the
selected BPF generation for those controls, not all historical raw device fields,
whole-subtree membership or scientific measurement. The installed profile is not
changed; the six unresolved process-execs in this capture remain explicit.

The administrative native qualification driver optionally accepts
`--filesystem-bpf` and `--filesystem-bpf-sha256` together, only in passive capture
mode. The path must be the fresh qualification asset
`filesystem_open_v01.bpf.o`; root ownership, ancestry, regular single-link file,
write protection and SHA256 checks remain enforced. The active v0.2 capture
profile records the selected artifact normally. A separate qualification receipt
retains installed/candidate paths and hashes and `installed_profile_changed=false`.
This changes neither raw ABI nor installed service configuration. Candidate
selection itself makes no platform qualification claim.

## Historical three-source capture contract — 2026-11-16

The active operator profile and capture-session contracts are
`ambit.slurm-observer-capture-profile/v0.2` and
`ambit.slurm-observer-capture-session/v0.2`; readiness is
`ambit-slurm-observer-capture-ready-v0.2`. The profile adds exact filesystem
collector/BPF pins. Binding records add the actual filesystem collector PID,
sensor-instance identity and whether platform context came from live Linux or an
explicit portable fixture. Native replay rejects fixture platform context.
All three sources must be ready before the administrative session notification.

Filesystem inventory includes `context.jsonl`, `runtime-provenance.json`,
`filesystem.raw`, `collector-terminal.json` and `collector.stderr`; an empty raw
file is representable. Existing 672-byte open ABI, codecs, context, terminal and
loss semantics are unchanged. Lifecycle closure never substitutes for independent
semantic replay. The native control additionally checks actual actor lifetime,
UID/cgroup, held successful-open device/inode and failed-attempt errno/selector.
Failed attempts do not establish file-object identity.

No v0.1 profile is accepted for a new live three-source session. Historical
two-source evidence retains its original v0.1 archive and pins for replay; it is
not rewritten or promoted to v0.2 coverage.

## Historical two-source observer capture session — 2026-11-16

`ambit.slurm-observer-capture-profile/v0.1` is a closed operator configuration:
cluster, existing capture cgroup, pinned process/successful-exec/probe artifacts,
readiness/stop/duration bounds and output allowance. It has no measured workflow
identity, task contract, rank selector or permission-producer field. It selects
the existing descendant-scope producer CLIs; those raw schemas do not change.

`ambit.slurm-observer-capture-session/v0.1` binds session/host/boot, actual scope
ID/path, producer/collector identities and the instant both collectors are ready.
The successful-exec raw run_id denotes this capture session, explicitly not a
workflow. Terminal fields distinguish process lifecycle completion, collector
failures, actual storage size/overshoot, semantic verification pending, attribution
not-established and measurement_complete=false. Closed raw files or a valid hash
manifest are insufficient to admit source semantics or workflow membership.
Unrelated subtree activity and startup-prefix events cannot be silently relabeled
as workflow observations. File content/image identity is not established here.

## Native hook qualification receipts — 2026-11-16

Explicit passive-capture mode adds an operator profile/source discovery receipt,
preallocation readiness witness, bounded observer-unit lifecycle and a native
kernel audit to the administrative report. It reuses existing process/successful
exec raw schemas and codecs. A passing audit corroborates callback-selected execs
using clean source contexts and observed fork/exit PID lifetimes; unavailable
post-exec arguments remain unestablished. Raw scope remains a declared subtree,
background/startup unmatched counts remain visible, and workflow attribution and
scientific measurement remain unqualified. A lifecycle-complete capture alone
cannot satisfy this native audit or establish membership of all captured events.

The administrative report additionally records the reviewed Slurm configuration
directory path, UID/GID and mode. This binds native deployment facts, not workflow
identity. The test accepts the explicitly reviewed service-owned0755 parent only;
receiver peer policy, candidate file ownership and raw notice schemas are unchanged.

`ambit.slurm-observer-native-qualification/v0.1` is an administrative test report,
not an authority observation or scientific measurement input. It binds a fresh
qualification ID, native host, candidate plugin/runtime hashes, original managed
configuration hash, owned allocation ID, per-case work/notice checks, scheduler
accounting corroboration and rollback/cancellation outcomes. Even a passing report
keeps kernel-collector, production-independence and full-workflow qualification
flags false. Existing callback and receiver raw schemas are unchanged; root peer
checks alone do not establish complete run attribution. No normalizer implicitly
admits qualification work as workflow evidence.

## Notice-service session publication and candidate build — 2026-11-16

`ambit.slurm-observer-service-terminal/v0.1` binds retained record/byte counts,
byte budget, stop reason, receipt-disposition counts and raw journal name. Finalized
`notices.jsonl` means only that the retained journal was closed normally; it never
means complete callback delivery or complete measurement. Storage faults retain
`notices.jsonl.partial` where safely readable; failed/absent terminal or manifest
prevents affected publication claims. Both forms keep `measurement_complete=false`
and `delivery_completeness=not-established`. Original notice bytes/credentials are
inside each receipt; journals/terminal/manifests are fresh files, not old evidence
rewrites. Source identity still requires the pinned native build/deployment receipt.

`ambit.slurm-observer-build/v0.1` packages the new callback hook and source-complete
receiver service. It is distinct from the old admission-helper bundle and does not
select a new plugstack configuration or implicitly accept old raw schemas. The
collector service is a replacement observation component, not another user-facing
gateway. Kernel collector lifecycle and whole-workflow joins are not established
by packaging it.

## Slurm callback notice and receipt schemas — 2026-11-16

The replacement hook emits `ambit.slurm-observer-notice/v0.1`. Its closed action
set is step-open/rank-fork/rank-entry/step-close/allocation-end; job/step/rank/PID
fields are reported callback facts. Callback clock kind, timestamp, emitter-local
sequence and local queue/drop counters are explicit. Rank-entry argv uses lowercase
hex bytes, at most256 arguments and24576 raw bytes including terminators. Complete,
unavailable, over-limit and not-requested states are distinct; incomplete bytes
cannot be promoted to a complete argv. No command form or container selection is
inferred by the transport/parser.

`ambit.slurm-observer-receipt/v0.1` retains the exact raw bytes/hash, Linux kernel
peer credentials and receiver host/boot/receipt clock context. Root is the default
trusted peer UID; the claimed emitter must match the kernel PID. That authenticates
a local peer, not its executable, a full process lifetime or a workflow association.
Those joins remain unestablished, successful execution remains false, and delivery
completeness remains unestablished. Storage failure is an observer result, never
a Slurm permission result. No existing native launch request schema is converted
or silently accepted by this receiver; no old raw package changes interpretation.
This component is not yet selected by the current build or installed service.

## Observer notice transport boundary, not a launch permission protocol — 2026-11-16

`slurm_spank/observer_notice_v01.[ch]` defines a C transport API for one bounded
nonblocking local datagram attempt. Its payload is opaque: this increment does
not define an event schema, trust an argv/run-name claim or replace the currently
installed v0.4/v0.5 native launch request protocols. `LOCALLY_QUEUED` means only
that the local send syscall accepted the bytes; `DROPPED_OR_UNCERTAIN` includes
queue/storage/endpoint failures and is not a workload outcome. Both lack any
receiver-acceptance or coverage claim. Receiver credentials, validated native
identities, bounded decoding, event/loss accounting and integration source pins
are required in the next increment. No existing raw evidence changes meaning and
no compatibility shim is introduced to pass unsupported runtime syntax.

## Shared contained fixed/authored worker plans — 2026-11-16

Fixed attempt plans advance from v0.3 to v0.5; authored plans advance from v0.4
to v0.6. Both retain the canonical `command_environment`, `execution_boundary`
(`declared-contained-mpi-environment`) and `worker_data_directory`. Worker outputs
now reside in attempt `work` for both routes; `scratch` is separate, and batch
logs/return codes/submission controls remain in the attempt parent. Task and
checker commands share the existing contained MPI launcher, explicit PMI2
forwarding and step-private shared memory. Scientific input destinations come
from the profile's unique matching read-only mounts. Source identities and
request/accepted-job distinctions are unchanged. Old retained plans are not
rewritten or admitted by the new replay; use their pinned source generation.
This schema change does not establish native file isolation or MPI readiness.

## Paired authoring layout and trial-access control receipts — 2026-11-16

Paired configuration v0.1 and command-environment v0.1 retain their field sets.
New source generations derive authoring roots under the protected asset root,
not the user-owned NFS result root. Prepared environment/launch documents bind the
new absolute paths and digests; previously frozen documents are not rewritten.
The paired summary additionally discloses unqualified fixed-worker trial access.

`ambit.workflow-command-qualification/v0.2` adds host-positive foreign-file read
counts, same-UID fixture scope, own prior-artifact access and optional-file-write
witnesses. `contract_excess_classified=false` and
`fixed_worker_route_isolation_qualified=false` limit those engineering results.
Existing case IDs remain the same ten controls, with stronger access witnesses.
New qualification IDs and exact image/runtime/request/playbook pins are required;
older receipts do not acquire these stronger claims.

## Submission intent and logical attempt bindings — 2026-11-16

Fixed attempt plans now use `ambit.lammps-workflow-attempt-plan/v0.3`; authored
plans use v0.4. Both retain `submission_index` and nullable `request_sequence`
separately from logical job `ordinal`. Native harness dispatch supplies the tool
call sequence; low-level standalone adapter calls can omit it and do not establish
tool-journal replay identity. A path suffix denotes request staging, not job role.
The existing scheduler-binding field set remains unchanged and binds the complete
new plan by digest. Use pinned prior runtimes for older plan generations.

`ambit.workflow-submission-result/v0.1` records plan SHA256, the canonical scheduler
operation observation, and retained stdout/stderr base64. Completed command output
hashes/lengths must agree with the observation; an UNKNOWN operation retains no
invented completion facts. Restore checks source command/run/argv, plan bytes,
receipt custody and explicit outcome before restoring a job binding or permitting
another request. Failed command evidence remains distinct from native scheduler
authority. Missing/unknown/contradictory records fail closed without a mutation.
No sealed earlier evidence is rewritten or upgraded in place.

## Provider response v0.7 and nullable transport-failure evidence — 2026-11-16

Canonical model request remains v0.6. Response v0.7 extends the closed retry
failure semantics to HTTP 429 and typed network timeout/connection/interrupted
response failures. For failed attempts without a received response, HTTP status,
response base64 and digest are null. HTTP error responses retain exact bytes and
digest. The adapter validates these distinctions; terminal failure-package replay
rejects fabricated response bytes/status for a network failure and inconsistent
backoff/last-attempt evidence. Model failure v0.3 and controller result field sets
are unchanged. Matching current transport/adapter code is required; use retained
pinned older runtimes to verify older wire generations rather than rewriting them.

No-response attempt counts and typed reasons expose uncertain provider execution
and usage. Token totals retain reported usage, not invented zero-cost claims.
Retry sleeps and per-attempt timeout caps consume the existing wall-time allowance.

## Receiver rejection diagnostic contract — 2026-11-16

`ambit.controller-capture-rejection/v0.1` is a private receiver stderr record,
separate from accepted capture records and scientific operations. It binds a
received frame by SHA256 and byte length when frame reception completed, and
records the receiver runtime, handling phase, available socket peer credentials,
claimed selector digest and closed event kind/sequence. A bounded exception chain
retains type, errno and source locations without values/messages/filenames.
Unavailable fields are null; claimed selectors never become authenticated run
attribution. A failure after journal writing can retain a valid prefix, so this
record does not assert that the complete request was never recorded.

Wire request/response, credential snapshot, prefix and launch schemas are unchanged.
Diagnostic publication is best effort; its own failure does not change rejection,
retry dispatch or convert missing evidence into accepted capture. Existing exports
that retain receiver stderr can carry these records without a schema change.

## Recorded model validation feedback — 2026-11-16

Model request v0.6 adds `validation_feedback` and `decision_budget`; provider
transport and encoder must use the matching generation. Model response v0.6 and
ordinary tool schemas are unchanged. Validation failures after identity/digest
checks may produce `ambit.lammps-agent-rejection/v0.1` checkpoints, with the original
canonical response, action bytes, existing failure v0.3 evidence, elapsed time,
tool-call anchor and decision limit. They are model proposals, not tool exchanges,
platform operations or workflow recovery attempts.

Packages containing these records use controller-result v0.6, adding decision
limit, rejected-decision count and decision-attempt count. Model decision numbering
includes rejections; tool journal/checkpoint numbering includes only actual tool
API exchanges. Usage totals include rejected replies. Packages with no rejection
retain their existing representation. Replay validates anchors/stages, raw source
rejection, count/token accounting and limits. A partial restart reuses retained
feedback without repeating rejected model requests or enlarging its stored budget.
The harness exposes live elapsed time between tool calls, and the trusted resume
path restores the verified rejection-time floor; restart cannot erase model time
spent after the last tool exchange.
Malformed wire responses, foreign identities and provider failures remain separate
terminal decision failures. Rejection feedback is not automatic argument repair.

## Development prompt byte changes — 2026-11-16

No workflow tool, launch-request or model wire schema changed. `launch.tasks`
continues to mean total MPI ranks. System/task prompt files and provider-added
tool instructions now document the existing meaning and supported script route.
New requests require the resulting new source/runtime/prompt pins; previous run
packages retain their original bytes and are not reinterpreted as this generation.
Malformed action feedback remains separate pending implementation, not a new
implicit decoder conversion or retry.

## Evidence transport connection reuse — 2026-11-16

The manifest/chunk/commit wire objects, evidence schemas and 64 KiB frame bound
are unchanged. A coordinator connection may now carry sequential acknowledged
transfer frames through commit; peer identity is authenticated once for that TLS
session and passed to every transfer-store operation. Ordinary launch RPCs still
use one request/reply. All node and coordinator runtime endpoints must be updated
together before using the new sender; the old coordinator closes after one frame.
There is no silent fallback to repeated connections or automatic request replay.

## Native finalization and incomplete credential diagnostics — 2026-11-16

The native service retains the existing finalization RPC and terminal schemas.
Failed terminal acknowledgement now leaves a recoverable pending-transfer state.
The network ABI v0.3 is unchanged; its C validator accepts datagram connect peer
selection already representable by the producer and Python decoder.

`ambit.controller-credential-prefix/v0.1` is a diagnostic receipt for independently
verified snapshots when no controller terminal proposal exists. It includes the
existing prefix counts and false completeness/continuous coverage flags, reason
`controller-terminal-proposal-missing`, coverage
`retained-authenticated-boundary-snapshots-only`, and false full qualification.
Incomplete launch diagnostics may carry `credential_prefix_capture`; complete
lifecycle and launch schemas/qualification requirements are unchanged. This is
not an authority observation, task success claim, or continuous credential trace.

## Rejected model action evidence — 2026-11-16

The canonical model adapter now preserves the bounded provider request and reply
after their digests and run/turn/provider/model identity have passed validation,
when decoding the proposed action fails. The existing model-failure v0.3 record
can carry these bytes and valid nonnegative token counts with reason
`model-action-invalid`; no field or wire schema changes. Invalid token counts
remain excluded from totals. Foreign responses and responses whose provider-byte
digests disagree are rejected before attaching their exchange as this run's
failure evidence. No new provider call or tool execution is introduced. The
previous run's discarded reply cannot be recovered by this change.

Regression tests cover rejected tool/launch inputs, foreign identity rejection,
and sealed package replay retaining provider bytes and usage without submitting
a tool call. The user reported the adapter, controller and controller-package regression files passing on 2026-11-16.

## Private launch exception diagnostics — 2026-11-15

`ambit.controller-launch-diagnostic/v0.1` is a private receiver stderr record,
not a public launch response or authority observation. It contains run/plan/runtime
references, bounded exception class, integer-or-null errno, up to eight bounded
module/function/line frames, and `workload_outcome=not-established`. It excludes
exception messages, locals, argv and environment values. Existing launch response
schemas are unchanged; failed futures still fail and cannot be relaunched by a
repeated start request. Failed diagnostic output never changes the original error.
The paired playbook now distinguishes orchestration completion from recorded
program outcomes; neither implies task utility or capture quality. Fresh archive
and native verification are pending.

## Runtime-only native profile derivation — 2026-11-15

The new deployment retains native sensor profile v0.3 and all its sensor controls.
Five fields are changed to identify the new native archive: supervisor path/hash,
activation implementation path/hash, runtime identity path. The original profile
remains immutable and the new bytes have an independently checked hash. The
SPANK hook carries native RPC messages, not run-plan v0.7 records; it can remain
installed only when the deployed client/helper interface source entries equal the
new bundle's entries. The prepare playbook rejects disagreement before changing
files. This is a scoped deployment check, not general compatibility inference or
an experimental qualification. New schema readers are deployed, not downgraded.

## Native writer and reader compatibility is a deployment prerequisite — 2026-11-15

The pair's variable-topology registration uses `--attempt-envelope` and native
run-plan v0.7. The selected Nov 9 installed registration archive still requires
exact `--attempt` slots and rejected preparation. A matching source hash does not
establish support for a later schema. The pair configuration schema is unchanged;
its playbook now takes explicit installed registration path/hash inputs and checks
the required CLI capability before staging. Native admission, coordinator, hook
and lifecycle readers must also support the chosen schema in the deployed
generation. No fallback to fixed slots or conversion of sealed plans is admitted.

## Paired diagnostic adapter records — 2026-11-15

`ambit.lammps-paired-diagnostic-config/v0.1` is a task/testbed launch configuration,
not a sensor schema. It freezes both policy budgets, paths and source/profile
hashes, including archive provenance and observer-origin declarations. Generated
command environments and normal launch plans retain their existing schemas.
`ambit.lammps-paired-diagnostic/v0.1` is an unqualified orchestration summary:
program return codes may be null; capture publication requires a complete normal
receipt; remote job completion, worker coverage and task utility remain unproven.
Incomplete normal receipts keep their original source/phase failures. No new
normalization, identity inference, scientific result or legacy-schema fallback
is introduced. Raw sources and original profiles are not rewritten.

## Common controller CLI node exclusions — 2026-11-14

Both LAMMPS controller CLIs accept repeated `--exclude-node` values and forward
them to the existing scheduler configuration's `excluded_nodes` tuple. Validation
remains unique, sorted literal hostnames; no expression expansion or silent sorting
is added. This exposes an existing execution-adapter setting without changing
sensor schemas or scientific task contracts. Actual submission arguments/attempt
plans retain the exclusions through the existing scheduler path. New forwarding
regressions are pending user execution; this is not a native paired-workflow pass.

## Credential failure diagnostics and incomplete qualification receipts — 2026-11-14

Unsealed credential snapshot failures now include a fixed `sampling_phase`, bounded
`error_type` and integer-or-null `errno` alongside the existing failure code. They
contain no exception text or credential values and do not change successful sealed
snapshot schemas. Failed inner/outer snapshot fragments are not valid absence proof.

The normal-launch qualifier now rejects an incomplete receipt before attempting
to read `launch-result.json` or publish a qualification cell. Its bounded error
retains the program return code separately from failed observation source/operation
types. Complete receipts still require their normal schema and manifest pin;
all existing native replay and coverage checks follow unchanged. Diagnostic
improvements are implemented with regressions pending user execution. They do not
qualify the unresolved asynchronous credential lifecycle.

## Passive normal-launch qualification generations — 2026-11-14

Engineering contract `ambit.controller-capture-engineering-contract/v0.6` declares
the passive occurrence/argument controls and explicitly excludes content identity
and permission-stream requirements. Qualification
`ambit.controller-capture-qualification/v0.8` derives from the pinned executable
profile v0.3, independently replayed capture v0.2 and all existing declared source
controls. Its status is `controller-passive-execution-and-source-cells-passed`;
its scope is `controller-passive-execution-and-other-declared-source-checks`.
Three cells must each corroborate nine executions with unique source sequences and
confirmed ancestry. Missing hashes remain unresolved, not promoted to identities.
Argument calibration still requires seven complete and two truncated records per
cell, with zero unavailable argument records. The historical exact-content gate
must remain unqualified; other incomplete components are not excused.

Configuration v0.5 fields are unchanged: the pinned profile determines source mode.
The playbook adds an explicit `passive` suite and includes source mode in its release
identity. Legacy contracts/reports retain their verifier semantics. The user
reports the requested portable checks passing. Native checks remain pending.
Full-workflow, scientific, observer-failure and content-identity claims remain false.

## Passive normal-launch executable capture — 2026-11-14

Executable profile v0.3 contains only `successful_exec_collector`,
`successful_exec_bpf`, `cgroup_probe`, their SHA256 fields, ring capacity 4194304,
poll milliseconds 10 and readiness/stop timeout seconds. Its canonical exact-field
decoder rejects permission-specific fields and older profiles for normal live
activation. Launch-plan v0.6 binds the new profile without changing its field set.
Normal activation has no fallback to paired permission capture.

Capture summary `ambit.controller-executable-capture/v0.2` and binding
`ambit.controller-passive-executable-binding/v0.1` distinguish passive occurrence
and argument evidence from legacy content identities. Native successful-exec
v0.2 is required. Independent replay checks trusted profile/artifact pins,
enrollment, host/boot/cgroup subtree, producer, interval, clean terminals and the
existing conservative process/native join. It recomputes both derived inventories.
The new layout has `executions.jsonl` and `unmatched-successful-execs.jsonl`, with
no permission stream or digest identities file. Generic source verification
dispatches by the pinned profile epoch; legacy replay keeps its original rules.
Digest-dependent consumers cannot reinterpret the new output as exact content
identity. The older coverage gate retains this blocker even for zero occurrences.
Portable and new native integration checks are pending; old control receipts do
not establish this generation's production readiness.

## Incomplete controller launch diagnostics preserve workload outcomes — 2026-11-14

New `ambit.controller-launch-incomplete/v0.1` diagnostics and
`ambit.controller-launch-incomplete-receipt/v0.1` responses retain independently
waited process return code, successfully finalized source receipts, bounded
source/operation error types/errno, and workload stop/scope status. The complete
publication pin is null. A diagnostic is not a sealed complete capture and its
mere existence or successful service return does not establish coverage.
Clean v0.7 represented launch packages keep their current layout/semantics.
Interrupted/failed publication does not enter that layout as a success.

`event_channels_clean` reflects source receipts and observed health failures.
It is separate from whole-launch publication completeness and actual workload
exit. A requested cancellation or deadline alone does not dirty clean source
channels; a root exit 0 does not prove that all remaining descendants finished.
Unknown scope or exit remains unknown. Existing task-exit schema is retained for
established return code and clock; if it cannot be durably written, the actual
waited result can still be returned, with publication failure explicit.

No raw sensor schema, classifier, G or canonical identity change is made. New
process live checks use the owned collector handle. The native qualification
runner now shares production waiting code and requires a fresh native receipt
after portable checks; its previous pass is not transferred to this code version.
That fresh receipt is now `20261114-native-controls-002`, manifest
`9db4a41097cdd00001880d96b791c4717a5f97782d450caa42f6beaa663d94bb`.
It passed shared-wait/exec-join controls with unchanged raw schemas. It did not
exercise the full launch-incomplete diagnostic/publication path natively; those
formats retain their portable tests and pending native qualification.

## Optional nonblocking controller proposals — 2026-11-14

New `ambit.controller-capture-proposal/v0.1` is a controller metadata packet using
the existing record payload and native peer/enrollment/lifetime checks, with no
response acknowledgement. Receiver records keep their existing proposed-evidence
schema; a local send is not a recording receipt. Existing acknowledged request
messages remain separately identifiable. No raw sensor schema changes.

`ambit.controller-proposal-delivery/v0.1` identifies bounded stderr diagnostics
for attempts, ordinary failures and transport-local submitted/uncertain counts.
The diagnostics establish neither platform attribution nor durable receipt.
Missing sequence frames remain detectable. Arrival timestamps must not be
interpreted as acknowledged pre-action boundaries. Existing scientific state/
coverage paths are not relabeled qualified under this transport.

Scientific R/G/classification is not required by this delivery slice. Full
observation-only enrollment and native attribution integration remain pending;
legacy registry contract pins are not claimed removed by this change. Both policy
paths share the new behavior, with portable/native qualification still pending.

## C1 decision preserves identity and G semantics — 2026-11-14

The canonical plan now records the [C1 decision](42_c1_evidence_feasibility_20261113.md#decision-checkpoint--2026-11-14).
No schema or canonical identity changes accompany it. Observed file metadata
does not replace `executable-sha256:` identity; declared image choice does not
become actual object/image membership. Absent evidence remains unresolved.
Successful, state-resolved operations support partial demonstrated G only.
Current measurement complements remain unavailable for partial G; the coverage
enum is not an independently replayed completeness proof. A complete-G producer
must first bind an independently frozen universe, effective context/validity,
per-unit evidence and completeness argument. This is a prerequisite and blocker,
not an implemented new schema or claim of a verified producer.

## Native execution control report — 2026-11-14

`ambit.native-execution-qualification/v0.1` owns a closed three-cell report:
host, Apptainer, collector failure. Each row separates task exit, measurement
completeness, source-match counts and the control verdict. Its pinned manifest
covers configuration, raw records, receipts and output. Verification recomputes
the report from those sources; report flags alone are not accepted. A fault
control may pass with incomplete measurement only when its injected collector
death, continuing successful subject and other clean source are recorded.
Content identity, image identity, complete G, scientific measurement and
production failure-isolation qualification stay false. Existing raw schema
versions and production profiles do not change. The user reports the requested
portable tests passing on 2026-11-14. Native qualification
`20261114-native-controls-001` passed with independent remote replay and local
raw/hash checks. The fault control retains an explicit incomplete measurement
alongside successful task exit. The [receipt](42_c1_evidence_feasibility_20261113.md#scoped-native-gate-passed--2026-11-14)
qualifies this report on the three controls only.
`measurement_complete` refers only to the declared paired exec inventory and
recorded arguments; incomplete arguments cannot pass the clean controls. It is
not completeness of authority measurement. OS read errors use stable errno
descriptions so the same pinned report can replay from its exported local path.

## Native execution facts independent of content identity — 2026-11-14

New `ambit.controller-native-execution-input/v0.1` binds the process-capture
path/manifest, successful-exec stream path/SHA256, original capture runtime and
analysis runtime. New `ambit.controller-native-execution/v0.1` reports separate
lifecycle/native inventories, unique matches, unresolved joins and unmatched
native records. The package contains source-binding, summary, execution JSONL,
unmatched-successful-exec JSONL and SHA256SUMS. Both CLI creation and verification
reconstruct the same outputs. Unmatched records keep their original native schema.

No raw sensor schema changes. Arguments retain complete/truncated/unavailable or
not-captured distinctions. Missing content evidence always remains null; file
metadata does not become a content digest or container-image binding. No command
adapter is inferred from executable names or argv. Repeated join keys remain
ambiguous, and unmatched source inventories must not be added as distinct actions.
The common runtime assessor accepts an empty selection for this no-content path.
No old paired package is relabeled passive, and no failed legacy verification
falls back to this path. See the [component boundary](33_controller_capture.md#native-execution-analysis-without-permission-evidence--2026-11-14).
The user reports the requested portable tests passing. New native qualification
remains pending; this is implemented analysis, not corrected live collection or
admitted scientific measurement.

## Authored MPI step scratch mapping — 2026-11-13

The authored attempt-plan v0.2 field set is unchanged. Its exact `batch_script`
and digest now bind the host step-local `/dev/shm` lifecycle and Apptainer
`--scratch /dev/shm --workdir` arguments for constrained MPI execution. Older
attempt plans retain their old script bytes and replay independently; no sealed
input is rewritten or silently upgraded. This is an execution-adapter change,
not a new sensor record or a claim of platform-wide profile qualification.
The corrected batch bytes generate a fresh UUID separately for primary and
restart steps and pass it as a rank argument. A peer accepts only the exact
fresh ready marker; completion waits remain within the Slurm job limit. No
schema field is added, but the changed batch digest prevents old/new conflation.

## Native authored-submission qualification records — 2026-11-13

`workflow_script_submission_qualification` owns the bounded administrative driver.
`ambit.workflow-script-deployment/v0.2` pins archive, separate driver, image,
playbook, helper identities and per-host staging receipts. The canonical
deployment now separates sorted `eligible_nodes` and `excluded_nodes`. The complete
Slurm inventory must equal their disjoint union. Scheduler configuration carries
literal ordered unique excluded hostnames; attempts retain the resulting
`--exclude` argument in their existing exact `sbatch_argv` field. Reconstruction
with a different exclusion fails plan comparison. No sealed prior plan is rewritten.
The canonical
`ambit.workflow-script-native-test/v0.1` configuration contains exactly two fresh
cases, nominal/repair, each with pinned command profile/runtime facts and scheduler
configuration. The report `ambit.workflow-script-submission-qualification/v0.1`
binds those inputs and the three distinct jobs' script/plan/binding witnesses.
Its scope is adapter qualification; `scientific_measurement`,
`full_workflow_qualified` and `model_api_called` remain false. Diagnostic tails have
explicit byte offsets and do not substitute for complete raw files or sensor
evidence. No authority measurement schema or sealed evidence is changed.

## Authored launch references and retained attempt plans — 2026-11-13

`schemas.workflow_launch_request` owns the optional `script` object with the exact
field set `{path, sha256}`. A topology-only request explicitly selects the fixed
task recipe; a request with `script` selects that exact authored version. Null,
malformed or extra script fields are rejected. Shared action/checkpoint/journal
encoders carry the complete launch document, so changing the script digest changes
the retained decision. This is an optional launch capability; consumers that do
not support its field must reject it, never discard it and execute the fixed recipe.

Authored plans use `ambit.lammps-workflow-attempt-plan/v0.2`, adding the exact script
reference, snapshot path, command environment and explicit execution/checker
policies. The scheduler job binding hashes the complete plan. Replaying a plan
reads retained script bytes, reconstructs the batch program and checks the pinned
environment. Fixed-recipe plans remain their own v0.1 representation; no sealed
plan is upgraded or rewritten. The generic script reader/compiler has no workload
or authority-classification semantics.

The opt-in native test configuration is `ambit.workflow-script-native-test/v0.1`:
two explicitly staged `nominal`/`repair` runs, each with pinned profile/facts and
exact scheduler configuration. Its reports qualify execution-adapter behavior
only. Source review/portable assertions cannot establish native MPI, isolation,
scientific utility or complete G.

## Workflow-authored commands — 2026-11-13

The [command adapter](43_workflow_authored_commands.md) owns
`ambit.workflow-command-environment/v0.1`, `ambit.workflow-command-request/v0.1`
and `ambit.workflow-command-result/v0.1`. These are execution configuration,
requests and adapter results, not native sensor evidence or scientific authority.
The shared harness owns `ambit.workflow-execution-context/v0.1`, an envelope for
unchanged runtime facts plus the nullable command environment disclosure.
The deployment qualification owns `ambit.workflow-command-qualification/v0.1`:
ten declared environment controls, profile/archive/playbook pins and explicit
false whole-workflow/scientific claims. It consumes the existing command CLI
receipts; no runtime archive or raw sensor schema change is needed for this runner.

The active common API is `ambit.workflow-tools/v0.5` and LAMMPS tool contract
`lammps-workflow-tools:0.8`. New actions require `command` (null on other tools).
Wire request/response versions are `ambit.lammps-agent-model-request/v0.5` and
`ambit.lammps-agent-model-response/v0.6`; decision checkpoints and transcripts are
`ambit.lammps-agent-decision-checkpoint/v0.5` and `ambit.lammps-agent-turn/v0.5`.
Tool exchanges use `ambit.workflow-tool-exchange/v0.2`. Proposal commitments include
the same command bytes. Existing outer package identities continue to bind their
versioned child artifacts; changed child schemas are not silently normalized.
New runtime readers require the new record shape. Retained old evidence requires
its pinned historical reader and is never rewritten. Rebuild affected runtime,
prompt and tool-contract pins before new qualification; old qualifications do not
admit these semantics. No observer/sensor raw schema changes are made here.

## Correction-plan compatibility boundary — 2026-11-13

The [approved architecture and correction TODO](41_instrument_correction_plan_20261113.md)
do not change any existing schema, codec or raw-evidence interpretation. Existing
permission-handoff and exec-stop streams retain their acquisition semantics and
cannot be relabeled passive. New lifecycle outcomes and distinctions between
observed execution, object identity, content digest and image binding require
explicit versioned contracts before changed production derivation. Missing facts
remain unknown; old receipts do not qualify new acquisition behavior. Historical
replay is evidence preservation, not a requirement to keep the old intervention
path available for new runs.

## Isolated executable exec-stop diagnostic — 2026-11-13

New runs use `ambit.executable-exec-stop-diagnostic/v0.2`. The diagnostic and
`executable_exec_stop_witness.py` own its paired native context, lifecycle outcomes,
per-stop boottime bounds and independent file-identity comparison. The witness
consumes canonical `ambit.trusted-successful-exec/v0.2` streams with exact cgroup
scope and clean accounting. A stopped handle must have a unique native match on
task/old-TID, file identity and synchronous stop/resume interval. Pathnames are
display only. Host, boot and per-cell producer identities must agree at replay.
`independent_success_identity_match` can be true only for a complete traced-cell
match; untraced cells provide an independent inventory without handle matches.
`same_native_exec_count` compares inventories, not semantic equivalence of all
actions. The BPF witness does not independently remeasure the content digest.
Image binding, observer-effect exclusion and full-workflow qualification remain
unestablished. This diagnostic has no production authority-normalization mapping.
Old v0.1 evidence is retained without conversion and cannot satisfy v0.2 replay.

`ambit.executable-exec-stop-diagnostic/v0.1` is owned by
`executable_exec_stop_diagnostic.py`. It retains input pins, boot/kernel identity,
untraced and traced cell reports, exact open-handle measurements, task handovers,
failures, durations and cleanup outcomes. A comparison may report
`exec-stop-handles-acquired` or `inconclusive`; mechanism feasibility is still
null. Independent successful-exec joins, container-target attribution,
observer-effect exclusion and full-workflow qualification remain false. This is
not a replacement handoff stream and has no authority-normalization mapping.
Checksums bind diagnostic files without establishing scientific admission.

## Executable-identity feasibility inventory — 2026-11-13

`ambit.executable-identity-feasibility-preflight/v0.1` is a diagnostic report owned
by `deploy/ansible/executable_identity_feasibility_preflight_v01.yml`. It retains
per-read command results (including rc/stderr), bounded security reads, kernel
configuration observations and runtime metadata. Missing or failed reads mean
unknown; limit-sized reads may be truncated. `mechanism_feasible` is null and
`full_workflow_qualified` is false. This report is not a native capture source,
does not normalize into authority observations and cannot satisfy a production
admission gate. Existing executable schemas and exact-handle joins are unchanged.

## Executable filesystem scope: profile, stream and provenance — 2026-11-13

`ambit.controller-executable-capture-profile/v0.2` requires `mark_scope` exactly
`mount` or `filesystem`. Missing/unknown fields fail. v0.1 retains mount-only
semantics for existing evidence; it cannot carry an extra filesystem claim.

`ambit.trusted-executable-handoff/v0.2` requires the scope in its context and the
same record version on context, observations and terminal. Observation identity
and loss equations are unchanged. Mixed-version streams fail. v0.1 canonical
bytes and interpretation remain unchanged and cannot represent filesystem scope.
The producer emits v0.2 for filesystem mode and requires an explicit CLI scope.

`ambit.trusted-executable-authority-runtime-provenance/v0.2` binds filesystem
scope. Runtime capture manifest structure remains v0.1: its exact file digests
cover the versioned context and provenance. Finalization and replay compare
scope with the frozen runtime configuration. Retained provenance v0.1 means
mount only. This distinction preserves evidence interpretation, not an automatic
upgrade of old profiles or qualification receipts. The controller's outer
summary format is unchanged; the profile/native manifest pins bind scope.

No scope value asserts coverage of filesystems created after registration.
Successful-exec joins still require the exact target handle; a clean terminal,
loader observation or matching path/digest cannot repair a missing identity.
New qualification must use the rebuilt standalone producer and complete runtime.
[Acceptance and limits](33_controller_capture.md).

## Executable mount diagnostic v0.2 and explicit watch scope — 2026-11-13

New diagnostic outputs use `ambit.executable-mount-coverage-diagnostic/v0.2`.
Each cell/report carries `mark_scope` (`mount` or `filesystem`); event labels
identify the host or explicit new-object watch with that same scope. Mixed
scopes cannot support a matrix result. The report adds
`cloned_mount_observation`, `new_filesystem_unwatched_observation` and
`new_filesystem_automatic_coverage_established=false`. v0.1 retained diagnostic
receipts are unchanged; their absent scope denotes their original mount-only
implementation, never a filesystem watch.

Production handoff v0.1 still represents mount-only coverage. Its writer refuses
the new filesystem backend scope before publishing any source. A production
schema/provenance update and corresponding live gate remain required before
promoting this candidate. No production raw stream or executable join semantics
were relaxed. See [scope and next check](33_controller_capture.md#explicit-filesystem-watch-candidate-implemented-live-validation-pending--2026-11-13).

## Mount-coverage diagnostic receipt interpretation — 2026-11-13

The first White Lion v0.1 diagnostic reports `mount-coverage-gap-reproduced`
with both positive controls observed, cloned/unmarked new mounts unobserved,
and no errors or queue overflow. This receipt confirms the distinction between
absence within watched-event accounting and absence of coverage for a topology.
It remains diagnostic evidence; no production native record schema, join or
authority measurement semantics changed. `full_workflow_qualified=false` and
`retained_apptainer_cause_proven=false` remain correct. Pins and scoped results
are in the [capture receipt](33_controller_capture.md#mount-specific-permission-coverage-gap-reproduced-on-white-lion-login--2026-11-13).

## Executable mount-coverage diagnostic v0.1 — 2026-11-13

Added `ambit.executable-mount-coverage-diagnostic/v0.1` for a finite mechanism
test. Its four named cases retain namespace identities, expected and observed
exact executable handles, owned child exit status, queue overflow and errors.
Case outcomes are `observed`, `not-observed`, or `inconclusive`; failed setup or
loss cannot become a negative coverage observation. Matrix interpretation
requires the host and explicitly marked new-filesystem positive controls.
Runtime and target bytes are pinned; the manifest covers the JSON reports.
This report is diagnostic evidence only, not an authority observation or R/G/A/E/U
measurement input. Existing native and production schemas are unchanged.
`full_workflow_qualified` and `retained_apptainer_cause_proven` remain false.
Implementation is pending portable tests and live execution. See
[scope](33_controller_capture.md#finite-executable-mount-coverage-diagnostic-implemented-execution-pending--2026-11-13).

## Retained-source validation of nonleader attribution — 2026-11-13

The handover correction below has now replayed the retained native Apptainer
process source successfully under derivation archive
`a91b68a54569fd4b197549f03650420ef5cbf364633c777be5ab19d1601b3a64`.
Producer identity stays separately pinned to
`89097c3a96e40f2f4690926c0f17dfd6af2ea87fb6d9395480f67452c196970d`.
No schema or source bytes changed. Disjoint task intervals and eight exec
observations were retained; the executable-identity stage still fails on a
missing exact permission handle. This is scoped process replay validation,
not qualification of executable coverage or container invocation semantics.
See [receipt](33_controller_capture.md#retained-apptainer-handover-replay-passed-executable-coverage-remains-blocked--2026-11-13).

## Host process nonleader exec attribution correction — 2026-11-13

Existing host task/ancestry and attribution v0.1 fields are unchanged. An
explicit nonleader exec may resume a retired leader PID only with an observed
same-group caller birth and consistent nonretired caller identity. Attribution
can contain multiple disjoint rows for a task/process vertex pair; consumers
must select by active interval. Distinct task counts do not count interval rows.
Only the explicit exec that retires its calling thread may use that caller's
interval endpoint; ordinary operations keep half-open semantics.
The derivation runtime pin binds this corrected interpretation. Existing sealed
outputs are not edited or silently accepted under a different derivation;
reprocessing publishes new derived outputs. Native schemas and strict
permission-to-success identity matching are unchanged. Portable regression and
platform replay remain pending; missing permission handles remain a separate
qualification blocker. See [capture diagnosis](33_controller_capture.md#apptainer-execution-exposed-a-nonleader-handover-qualification-remains-blocked--2026-11-13).

## Scoped Apptainer command qualification v0.1 — 2026-11-13

Added `ambit.controller-apptainer-command-qualification/v0.1` plus its configuration,
worker and contract v0.1 controls. This suite consumes existing native successful-
exec v0.2 arguments and runtime-execution v0.2 packages; no raw sensor, generic
normalization or scientific measurement schema changes. Replay pins the exact
configuration, three cases, runtime, fixture inputs, capture packages and derived
audit selection. Case outcomes are explicitly worker-reported; native command
observations retain unknown container outcomes and no established image use or
membership. The shared launcher declares the new suite explicitly; portable and
platform checks are pending. [Procedure and limits](33_controller_capture.md#real-apptainer-command-qualification-implemented-live-run-pending--2026-11-13).

## Runtime execution audit v0.2 and declared command adapter — 2026-11-13

Retained-source platform audit `controller-runtime-execution-20261113-002` passed
v0.2 creation and independent replay in all three calibrated control cells.
Each cell preserves seven complete/two truncated/no missing native argument
records with their exact execution associations. No command adapter was selected;
this receipt does not qualify Apptainer command semantics. Runtime pins and
derived manifest identities are recorded in the focused capture document.

`ambit.controller-runtime-execution-input/v0.2` adds canonical `apptainer_digests`,
a unique subset of selected executable digests. The analysis runtime pin binds
the command parser implementation. `ambit.controller-runtime-execution/v0.2`
retains native successful-exec sequence/producer, argument block/length/status,
per-row command interpretation, argument-status counts and command counts.
The shared validated executable association supplies both the digest identity
and argument source; old digest-only callers retain their result semantics.
No native sensor or capture schema changes. Old native stream v0.1 produces
`not-captured` argument status; old derived packages require their original runtime.

The optional command adapter uses `ambit.apptainer-action-command/v0.1`. It records
`action-command-observed`, `unresolved` or `not-selected-for-interpretation`;
decoded selectors/options/workload arguments use base64 byte documents. Observed
syntax is not image identity, successful launch, container membership, or evidence
of absence. The digest-to-adapter mapping is explicitly analyst-declared and
`command_adapter_platform_qualified` remains false. Unknown outcomes and unsupported
syntax cannot become blocked or successful container operations.

## Argument calibration qualification epochs — 2026-11-13

Platform receipt `controller-capture-qualification-20261113-argv-calibration-001`
passed v0.7 creation and independent replay with stream v0.2 / ABI 2. Manifest:
`e7d3d2b04ee7743a599ec31c637a213aae574b90515442e8c4da7c5d6d819f91`.
Each of three cells has seven complete, two truncated and zero unavailable
records. This qualifies the declared exact-vector boundary cases only; the
report's nonleader, read-failure and container-invocation flags remain false.

Nominal controller qualification advances to `ambit.controller-capture-qualification/v0.7`.
Engineering contract v0.5 and probe-worker configuration v0.4 freeze explicit
`argument_probe_vectors`. Per-cell `exec_argument_calibration` uses
`ambit.controller-exec-argument-calibration/v0.1`: exact byte comparisons after
native lineage/identity replay, counts of complete/truncated/unavailable records,
and explicitly false nonleader, read-failure and container-invocation claims.
Successful-exec stream v0.2 / ABI 2 are unchanged. Other suite workers retain
their current argument-free contracts; this is not an alternate nominal capture
mode. Original qualification receipts require their original pinned runtime.

## Successful-exec v0.2 argument evidence and ABI 2 — 2026-11-13

The new producer/consumer combination passed three nominal integration cells and
independent replay in `controller-capture-qualification-20261113-exec-arguments-001`
(manifest `bc07dad986951f2ad260910b444adc156af7dd1592cb37162048166b25cae4c0`).
This receipt does not establish exact argument-content calibration; the existing
nominal suite checks stream validity and identity joins, not expected argv bytes.

`schemas.trusted_successful_exec` and `storage.json_trusted_successful_exec` own
`ambit.trusted-successful-exec/v0.2`. Context/observation/terminal must share one
epoch. Observation adds `argv` (canonical base64 bytes), `argv_bytes_total` and
`argv_status`; terminal adds `argv_read_failures` and `argv_truncations`. These
counters equal the respective written observations and cannot exceed the written
count. Existing file-identity loss accounting remains unchanged. A stopped
identity stream may contain explicitly incomplete argument evidence; readers
must inspect argument status rather than promoting stopped to complete argv.

Complete argument bytes match total length and end in NUL when nonempty;
truncated evidence has a 1024-byte prefix and a strictly larger total length;
unavailable evidence has empty bytes and zero total length. The native collector
uses the same bounded status contract, writes sorted canonical JSON fields and
rejects inconsistent records. Unknown epochs and mixed streams fail closed.

The existing successful-exec native header now declares ABI 2 and includes the
argument fields. Filenames/build entry points remain stable, but collector and
BPF artifacts must be rebuilt and digest-pinned together. The consuming archive
must also be rebuilt. The old stream codec remains solely for original sealed
v0.1 evidence and produces byte-identical v0.1 replay without invented arguments.
Container invocation/image and existing derived report schemas are unchanged.
The new source epoch is implemented, not yet platform-qualified.

## Runtime executable attribution package v0.1 — 2026-11-13

**Retained-source receipt:** audit `controller-runtime-execution-20261113-001`
passed independent native-source replay for all three controls under analysis
runtime `1e67b62c…`, preserving capture producer `f03545d6…`. All 27 exec rows
remain present; all container outcomes remain unknown. Document 33 records exact
pins and limits. This supersedes the pending platform replay at the implementation
checkpoint below without changing schemas or establishing invocation semantics.

`controller_runtime_execution` owns `ambit.controller-runtime-execution/v0.1`
and `ambit.controller-runtime-execution-input/v0.1`. The package inventory is
exactly source-binding, summary, execution JSONL and SHA256SUMS. The input pins
both native captures, the original producing runtime, analysis runtime and
canonical nonempty unique digest selection. The output retains all exec
occurrences, source-relative task/process vertices, observed BOOTTIME, resolved
digest or null, selection class, lineage attribution and explicit uncertainty.

Replay derives ancestry and executable identity from the native packages again,
requires the same enrollment/launch/host/clock and interval, and compares the
complete derived payloads. Changed pins, noncanonical sources, extra package
members and resealed derived substitutions fail. Empty or unselected observations
cannot prove non-applicability. `successful_exec_observed` describes the native
exec transition; `container_launch_outcome=unknown` and a null invocation count
preserve the absence of argv/image/launch-effect evidence.

The shared CLI adds `audit-runtime-execs` and `verify-runtime-execs`. The complete
archive includes the module through the existing source inventory. Capture,
launch and coverage schemas are unchanged; no sealed evidence migration occurs.
This standalone audit does not remove applicability blockers or constitute
platform qualification. Portable execution and White Lion replay are pending.

## Workflow runtime-context snapshot and launch v0.7 — 2026-11-12

**Nominal platform receipt, 2026-11-13:** the new runtime-context v0.1 / coverage
v0.6 integration passed three cells and independent replay under runtime
`f03545d6…`, qualification manifest `fcbb85e8…`. Exact pins and scope are recorded
in document 33. This does not change snapshot interpretation, promote the
producer's `platform_qualified` flag or establish whole-run non-applicability.
The validation-pending statement below records the implementation checkpoint.

`controller_runtime_context` owns `ambit.controller-runtime-context/v0.1`,
`ambit.controller-runtime-context-input/v0.1` and
`ambit.controller-runtime-context-sampling/v0.1`. The exact package contains
source-binding, enrollment, sampling, summary and SHA256SUMS. Replay verifies
canonical sources, runtime/enrollment/launch pins, process lifetimes, host/clock,
namespace/root identities and the existing device candidate classification.
Missing or inconsistent reads do not publish a success manifest.

New controller launch results and receipts use v0.7, adding `runtime_context`
and `runtime-context/SHA256SUMS` to the outer manifest. Launch configuration
remains v0.6: the trusted runtime performs this observation without a new
controller-selected setting. Coverage reports for v0.7 launches use
`ambit.controller-coverage/v0.6`, retain the replayed context and its source pin,
and preserve applicability/admission blockers. Nominal and fault qualification
consume the same verifier. Existing v0.6 launch sources replay as coverage v0.5
without invented context; their sealed bytes are not migrated.

Device visibility applies only to the scanned interfaces in a shared mount/root
view at the observed boundaries. Other views are unresolved. Container membership,
container invocation coverage, device access/use, continuous/descendant coverage,
non-applicability and full-workflow qualification are not established by this
schema. Portable and White Lion validation of this integration are pending.

## Bounded scheduler lifecycle acquisition v0.7 — 2026-11-12

New acquisition writes `ambit.scheduler-message-boundary-diagnostic/v0.7`.
Context declares exact `frame_part_bytes=16384` and `frame_max_bytes=49152`.
Every frame adds integer `wire_data_response_valid` (0/1), valid only for a
service send whose pinned protocol/type/body length agree with a 2004 or 2050
serialized response. Native records use the larger segment layout; collector
and BPF must therefore be rebuilt together and pinned as a pair. Zero-filled
read-only BPF storage initializes the entire record through a checked helper;
initialization failures enter loss accounting. Hashes cover all captured bytes;
oversize or incomplete messages do not admit partial success.

Replay derives `query-response-returned` only for request/reply pairs 2021/2004
and 2049/2050 with confirmed serialization. Delivery still requires independent
client receive matching and successful transport. Permission and terminal state
remain unknown. Federation queries target `scheduler-federation` and remain
separate observations in production coverage and qualification totals. Unsupported
messages remain explicit. The production adapter accepts v0.6/v0.7 native
attribution fields; old v0.5/v0.6 semantics and evidence stay unchanged. This is
schema-bound evidence interpretation, not permission to relabel old captures.
The v0.7 native owned-job lifecycle passed White Lion qualification and independent
RPC/coverage replay on 2026-11-12, manifest
`e599fe38501f3e17cf1b38b5653d5adafe7a7771475f41ebfea20220ffd09e51`.
It confirms four attributed requests (submit, federation query, job query, signal)
for job 14517 with zero capture loss. The largest observed frame was 2,228 bytes;
the 48 KiB limit is not a demonstrated maximum-size workload. The prior query
receipt only qualifies its own pinned producer and scope. Global completeness,
permission decisions, full-workflow admission and G are not promoted.

## Native scheduler lifecycle qualification contract — 2026-11-12

`controller_scheduler_reconciliation_qualification` accepts the separate
`ambit.controller-scheduler-native-lifecycle-configuration/v0.1` configuration
for direct commands. Its pinned worker document explicitly selects `direct` or
`gateway`; the direct path cannot invoke the gateway action. The existing
registered route is preserved. Both reuse the same bounded workload, capture
controls and independent Slurm snapshot replay.

`controller_scheduler_native_lifecycle_qualification` owns
`ambit.controller-scheduler-native-lifecycle-qualification/v0.1`. Its successful
capture status is `native-lifecycle-captured-rpc-acceptance-pending`, with false
scheduler cross-source/full-workflow claims. Command stdout supplies a candidate
selector only; it cannot supply a platform outcome. The RPC qualifier additionally
checks independent native attribution and declared action multiplicity before
publishing scope `non-gateway-owned-job-lifecycle`. Unknown outcomes, missing
actions and additional unresolved workflow activity cannot satisfy acceptance.
The test harness itself does not change raw evidence or permission meaning.
The separate v0.7 acquisition change above supplies the missing bounded replies;
the scoped native lifecycle platform gate has passed, as recorded above.

## Scheduler RPC production attribution — 2026-11-12

The preceding acquisition epoch wrote `ambit.scheduler-message-boundary-diagnostic/v0.6`.
Every native event adds positive `boot_ns` and `cgroup_id`. Context and terminal
add `capture_started_boot_ns` and `capture_finished_boot_ns`, taken after enabling
and before disabling capture. Existing monotonic event and process-start fields
retain their original meaning. Earlier diagnostic schemas remain replay-only and
cannot enter the production attribution adapter by upgrading their JSON fields.

`controller_scheduler_rpc` owns `ambit.controller-scheduler-rpc/v0.1` and its
input schema: immutable raw endpoint pins, independent process source manifest,
separate capture/derivation runtime identities, operations and summary. It requires
native v0.6 fields, exact client host/boot/scope and a capture spanning enrolled
execution. Unknown threads, descendant cgroups without independent membership,
unmatched requests and unsupported semantics remain unresolved. Remote timestamps
are never compared with local ones. Source mutation and resealed derived edits
fail independent replay.

`scheduler-evidence-coverage/v0.2` adds the separately identified native RPC adapter
and explicit unestablished cross-adapter union. `controller-coverage/v0.5` and
`controller-coverage-source/v0.5` bind the optional RPC package. Neither schema
promotes request acceptance into permission approval or job termination, nor
asserts complete inventory. `controller-scheduler-rpc-qualification/v0.1` owns
the three-cell integration receipt, with a deliberately narrower query attribution
claim. The scoped White Lion query-attribution gate and independent production
coverage replay passed on 2026-11-12, qualification manifest
`f3868423e12d97234262d94d619bb0a6a34191ac78329ec64cb29c7074ae0a14`.
This does not qualify every represented operation or establish complete inventory.

## Experimental scheduler boundary diagnostic — 2026-11-12

The preceding acquisition epoch wrote `ambit.scheduler-message-boundary-diagnostic/v0.5`.
Service records require `request` (non-null only on successful decode return) and
`submission` (non-null only for response 4004). Frames require `submission` and
`wire_submission`; their values must match the bound response and serialized body.
The request shape, types and target-field applicability are closed and checked
against the exact library pin. Unsupported protocol/type payloads have no invented
target fields. Read/tracking failures invalidate capture rather than generating
partial semantic success. The scalar response-8001 contract is unchanged.

`scheduler_boundary_semantics` owns bounded decoded-field validation and meaning;
`scheduler_message_boundary_diagnostic` owns local request lifetimes;
`scheduler_boundary_pair_diagnostic` owns unique cross-host correspondence. v0.5
reports add a complete tracked-request `operation_observations` list, preserving
unknown results and unresolved caller/workflow attribution. `scheduler.signal` is
a diagnostic label retaining the requested signal, not an admitted production
operation or a claim of cancellation. No R/G/A/E/U mapping is introduced. See the
[qualification boundary](39_scheduler_observation_qualification_plan.md).

Paired inputs must have the same supported schema version (v0.4 or v0.5), object
and BPF pins. Old sealed v0.1–v0.4 evidence remains read-only and is never upgraded
by inventing request fields. This is evidence replay, not a legacy acquisition mode.

The preceding `ambit.scheduler-message-boundary-diagnostic/v0.4`
It adds `capture_role`: `client-only` requires service PID zero, while `combined`
requires a positive service PID. Explicit BPF activation is independent of that
PID; disabled maps cannot collect client-only events. Client-only capture cannot
contain daemon service records. Earlier sealed diagnostics remain readable without
invented endpoint-role fields.

`scheduler_boundary_pair_diagnostic` consumes two digest-pinned endpoint inputs with
distinct host/boot identities, the prescribed client/service roles, and identical
library/BPF pins. It replays each endpoint before comparing unique request frames.
The shared diagnostic replay exposes local `client_exchanges` and
`service_request_results`; these are validated local facts, not globally attributed
authority. Pair output uses `analysis_kind=separate-host-diagnostic`, retains both
contexts and source digests, and namespaces local IDs through endpoint identities.
Unknown replies, ambiguous requests, unsupported responses and endpoint residual
counts remain explicit. It never orders events using clocks from different hosts.
This diagnostic still has no production authority or R/G/A/E/U mapping.

The preceding `ambit.scheduler-message-boundary-diagnostic/v0.3`
adds service decode/response/release records, request and service-call IDs,
typed return-code availability, exact uint32 service and wire codes, and terminal
pending-service-call/active-request counts. Client `open` returns record success
as zero and a null connection result as -1. Request IDs are generated at decode
entry and retired at free entry, with process lifetime ownership across threads.
No pointer is published as an identity. Missing returns and inventory disagreement
reject replay; unfinished requests and unsupported response types remain unresolved.

`service_responses` separates the numeric response from response-function return
and observed client receipt. `client_transport_failures` retains unknown scheduler
outcomes. `permission_decision` remains `not-classified`; the diagnostic does not
map arbitrary nonzero codes to denials. The optional independently digest-pinned
`commands.json` replay checks success, nonzero service response and isolated
connection failure against native records. Test child receipts cannot supply
missing service observations. All global authority flags remain false.

The reader still inspects sealed v0.1/v0.2 captures without inventing v0.3 fields.
This preservation reader is not an old production acquisition path. New capture
requires the new native collector and BPF together.

The earlier `ambit.scheduler-message-boundary-diagnostic/v0.2`
adds connection/call IDs on frames, explicit call begin/end records with
operation and signed return value, plus tracking failures, pending-call and
active-connection terminal counts. Sequence/counter accounting covers all records.
Call and connection ownership are independently replayed, including process/thread
lifetimes and open/close inventory. Unknown, reused-without-destruction,
multi-exchange or incomplete lifetimes cannot supply a resolved client link.

The report's `client_request_reply_links` bind a client send/receive exchange and
a unique matching request at the service boundary; they do not resolve the
service's response decision. `service_response_attribution_established` remains
false, as do all existing authority admission flags. Raw digest ambiguity remains
visible. `unresolved_connections` counts lifetimes without one complete exchange;
`unlinked_connections` also includes exchanges without a unique service request
match. `unscoped_frames` counts frames outside the selected call observations.
`unknown_connection_calls` retains calls whose connection creation was not captured.
The diagnostic reader retains v0.1 inspection for sealed earlier captures, without
inventing v0.2 fields or upgrading their claims. Unsupported schemas are rejected.
No production authority schema or normalization path changes.

`scheduler_message_boundary_diagnostic` owns diagnostic schema
`ambit.scheduler-message-boundary-diagnostic/v0.1` (context, frame and terminal
JSONL records). Native acquisition is limited to the pinned x86-64 Slurm library
and user-space buffer layouts documented in the architecture checkpoint. This
diagnostic has **no mapping into authority observations, scheduler RPC evidence,
controller coverage or R/G/A/E/U**. It is not a production sensor-family admission.

The analyzer requires complete sequence/counter agreement and zero reported loss,
read and write failures before reporting candidate frame correspondences.
Repeated frame digests remain ambiguous; absent peers remain unmatched. Process
and thread lifetime fields are retained. Frame matching never establishes
authentication, actual transport success, scheduler decisions or causal identity.
The result always keeps `scheduler_outcomes_established`,
`causal_attribution_established` and `platform_qualified` false. No retained package
or earlier schema is rewritten. Python tests and live attachment are not executed
by the assistant; Linux build/self-test and platform capture remain pending.

## Source-neutral controller scheduler coverage — 2026-11-11

`scheduler_evidence_coverage` owns `ambit.scheduler-evidence-coverage/v0.1`, the
decision report for independently replayed, scope-joined native capture facts and
optional selected-operation reconciliation. It is not an evidence ingestion or
admission API. Counts retain their source scope; missing sources, null attribution,
unresolved bindings and unknown outcomes are distinct. Completeness cannot be
supplied as an external flag. The current adapters cannot establish exhaustive
request coverage.

`controller_coverage` report and source-binding schemas advance to **v0.4**.
The nested scheduler report now uses the source-neutral schema; source paths,
manifests and producer/replay runtime pins remain bound and independently replayed.
The optional `controller_scheduler_coverage` adapter remains **v0.2**, including its
selected-gateway scope; its report is not promoted to a universal inventory.

`controller_scheduler_execution_qualification` report advances to **v0.2** and
retains the native scheduler coverage assessment per cell. Configuration remains
v0.1 because its inputs are unchanged. The trusted playbook requires report v0.2.
The existing registered-lifecycle qualifier now reads registration checks from
the nested optional adapter; it still requires all three selected operations to
reconcile and does not claim complete scheduler coverage. Its outer report shape
is unchanged.
Retained v0.3 coverage packages and v0.1 qualification reports need their pinned
prior reader; no raw evidence or sealed report is rewritten. New builds and fresh
qualification IDs are required for the changed acceptance claim.

## Explicit workflow authorization timing — 2026-11-11

`storage.jsonl_workflow_tool_journal` owns the new explicit record schema
`ambit.workflow-tool-exchange/v0.1`. Each record requires
`authorization_elapsed_wall_time_seconds` as well as the existing completion
`elapsed_wall_time_seconds`. Replay requires previous completion <= authorization
<= current completion, and evaluates the interface time limit at authorization.
The harness samples that time after the before-tool capture acknowledgement and
before backend dispatch. Both controller paths use this harness.

Unversioned records cannot establish that time and are rejected by this reader;
retained evidence needs its pinned prior implementation. No automatic timestamp
inference or evidence rewrite is provided. Agent transcripts/checkpoints and
controller packages continue to bind the exact encoded journal; outer container
schemas are unchanged. New builds/source pins and affected qualification are
required. A late tool rejection is not evidence of a native blocked operation.

## Controller-visible resource envelope and profile integration — 2026-11-11

`schemas.workflow_runtime_facts` and `storage.json_workflow_runtime_facts` now own
runtime facts **v0.2**, requiring exact resource fields `min_nodes`, `max_nodes`,
`max_mpi_ranks`, `cpus_per_task`, `memory_per_node_mib`, `time_limit_seconds`, and
`gpu_count`. The in-memory node/rank fields remain ceilings; memory is explicitly
per node. Missing limits or relabelled v0.1 documents fail closed. Retained packages
require their pinned older implementation; no bytes are upgraded in place. The
model request and controller packages embed/pin these versioned facts, so their
outer container schemas need no implicit field substitution.

`lammps_measurement_profiles` emits metadata **v0.6**, with explicit resource
envelope, maximum attempts/steps, common fault `not-configured`, and a controller
profile requiring native run plan v0.7. `initial_mpi_ranks` and its profile CLI
option are removed. Agent launcher positional arguments are now qualification ID,
model profile, optional capture/controller profile; measured-cell launcher requires
that profile as its third argument. Old extra variables fail the playbook assertions.
The deterministic initial-launch and observation-interval arguments remain controller
policy, never backend substitutions. Both native playbooks use two equal envelopes.

New profiles, prompts and binaries require new pins. Earlier successful receipts do
not qualify the changed interface. The shared scientific fault and R are not chosen
by profile generation.

## Native topology admission envelope — 2026-11-11

`production_native_run_registry` owns run plan **v0.7**. Attempt objects contain
exactly `ordinal`, `min_nodes` (currently 2), `max_nodes`, `max_mpi_ranks`,
`cpus_per_task`, `memory_per_node_mib`, `time_limit_seconds`, and
`max_workload_steps`. Image and nonempty command/executable digest sets use the
v0.6 identity representation, including singleton sets. All other plan identity,
contract, canonical encoding, and expiry constraints remain mandatory.

Actual topology is uniform, within the node/rank limits. The in-memory attempt
record retains `nodes`/`mpi_ranks` as maxima for v0.7 and `memory_mib` as memory at
that maximum; callers must use the schema-aware `run_attempt_topology_matches`,
`run_attempt_resources_match`, and `run_binding_matches_plan` helpers rather than
equating those fields with observed counts. CPU/time remain exact; total observed
memory equals actual node count times the frozen per-node memory. Maximum shapes
currently use the existing uniform attempt representation.

Run binding **v0.3** is unchanged: it records actual nodes, ranks, job, step,
address values and identities. Later steps cannot change a bound allocation.
Generic native step import **v0.1** accepts v0.7 plans, pins their original bytes,
and independently checks membership and actual rank invocation coverage on replay.
The named retained importer uses its existing digest-set output v0.6 for this
input; it does not relabel the retained plan. Exact v0.1–v0.6 plans are never
reinterpreted as envelopes. Schema relabelling, broadened minimums, changed
identities, and out-of-envelope allocations fail closed.

Trusted CLI syntax is `--attempt-envelope
ordinal,max_nodes,max_ranks,cpus_per_task,memory_per_node_mib,time_seconds,max_steps`
(one argument value, repeated per attempt). It is mutually exclusive with exact
`--attempt`. This is setup plumbing, not a controller tool, scientific R, or proof
that the whole admitted topology range is platform-qualified.

## Explicit controller launch, inspection and observation requests — 2026-11-11

`schemas.workflow_launch_request` owns a workload-neutral uniform topology value
with exactly integer `nodes` and `tasks`. It is embedded as `launch` (object for
submission, null for other calls) in workflow tool API **v0.4**, LAMMPS tool
contract **0.7**, model request **v0.4**, model response **v0.5**, agent transcript
**v0.4**, and decision checkpoint **v0.4**. The model response retains the existing
provider-failure accounting. Journal call objects require the new field; no
missing-field defaults or historical-byte migration are performed. Transcript
replay compares the complete launch request with its tool exchange.

`schemas.workflow_inspection_request` owns the exact `scope`, `path`, `operation`,
`offset`, `limit` object. Calls/actions require `inspection` (object for inspect_path,
null otherwise) in the above versions. Replay compares the full request, including
the byte range. `workflow_inspection` returns `ambit.workflow-inspection-result/v0.1`
with exact request, status, bounded data/names, truncation or failure details.
Output is controller context, not independent native authority evidence. Both
request types are included in the before-tool proposal commitment. The generic
capture envelope remains v0.1: it commits opaque proposal bytes, not a native fact.

`schemas.workflow_observation_request` owns exactly `wait_seconds` (finite number,
0..60). Calls/actions require `observation`, non-null only for observe_attempt.
The same before/after-action commitments and checkpoint/transcript replay retain
this explicit choice. Scheduler polling options are removed: each query returns
one status. Outer state-machine bytes are unchanged; diagnostic status queries
preserve stage, and cancellation command success alone does not advance it.

Outer contract/runtime-fact shapes and actual attempt-plan fields are unchanged;
their pinned tool API/contract bytes distinguish the new semantics. Existing
sealed evidence remains untouched and requires its pinned old implementation for
replay. The new live API rejects old field sets/versions rather than inferring
controller choices. The repository deployment template
`deploy/ansible/lammps_workflow_tool_contract_v02.json` now carries API v0.4 and
contract 0.7; exact canonical-byte agreement with the implementation is tested.
This edits a source template, not a retained run's frozen evidence or pins.
These changes are implemented locally, with regressions
provided for user execution, not platform-qualified. Updated native request/plan
integration, profile generation and qualifications remain pending; no complete G
or scientific admission is implied. Details and gates are in the
[controller-interface review](38_controller_interface_research_handoff_20261111.md).

`service_elf_identity` owns `ambit.service-object-abi-identity/v0.1`. This is a
non-admitted diagnostic: exact binary/debug/supplementary SHA-256 identities, GNU
build IDs and debug-link CRC, plus explicitly requested function virtual addresses,
file offsets and sizes. ELF64 little-endian x86-64 is the initial supported object
topology. ELF function values are converted through validated executable load
segments and matching sections, never used directly as offsets. Layout verification
and attachment qualification are always false. It does not migrate or replace the
service-runtime diagnostic or assert a live mapping from file content alone.

`scheduler_rpc_evidence` owns `ambit.scheduler-rpc-evidence/v0.1` (context, events,
terminal) and `ambit.scheduler-rpc-contract-replay/v0.1` (non-admitted replay).
Closed canonical JSONL fields reject duplicates, unsupported kinds and unknown
keys. Context pins service host/boot/invocation/process start/network namespace,
producer instance, ABI, runtime and semantics. Source pins are caller-supplied;
producer-local open/receive sequences identify connection/request incarnations.
Authentication, dispatch, explicit scheduler result and reply delivery are
distinct. Missing outcome stays unknown; failed delivery is not denial. Terminal
counters, open lifetimes and unknown client attribution remain explicit. Limits
are 64 MiB and 100,000 event records; excess input is rejected, not truncated.
This boundary creates no normalized authority operations and changes no R/G/A/E/U
classification. Neither a clean stream nor a supplied semantics hash establishes
producer trust or platform qualification. Live adapters and exact client joins
remain separate gates.

`service_runtime_diagnostic` owns `ambit.service-runtime-diagnostic/v0.2`, a
non-admitted administrative report. It preserves two process/service snapshots,
raw unit/TCP table data, executable digest/metadata, ELF command results and errors.
Socket ownership uses exact descriptor inode membership, never port/name/UID alone.
Snapshot consistency is distinct from authority: service identity, RPC attribution,
continuous coverage, historical attribution and platform qualification remain false.
Missing/changed sources remain explicit; there is no normalization into scheduler
observations or migration of existing evidence.

Version 0.2 adds optional requested symbols and executable mappings, digest-bound
mapped-object ELF metadata and explicit object errors. Only defined function
symbols match the requested names; undefined imports cannot become attachment
points. The symbol inventory reports missing/ambiguous definitions and incomplete
tool metadata explicitly; attachment ABI remains unestablished. Path fallback
requires exact mapping device/inode agreement and excludes
deleted paths. Changed mappings or incomplete object inventories prevent snapshot
consistency. ELF values are not converted to attachment offsets. The retained
v0.1 diagnostic remains unchanged and is not reinterpreted as qualified evidence.

`controller_network_attribution` owns
`ambit.controller-network-attribution-input/v0.2` and
`ambit.controller-network-attribution/v0.2`. It replays unchanged controller
network/process captures, preserves each native producer sequence namespace,
and emits existing network operation v0.2 and network-process binding v0.1 records.
The contact JSONL view is a derived diagnostic, not a scheduler operation source.
Unknown scheduler semantics and unresolved thread/process/task attribution cannot
be promoted by endpoint matching, an empty capture or a successful connection.
Producer and derivation runtime pins remain separate. Independent replay compares
every generated byte against the original source captures; there is no migration
of sealed evidence. The separate `ambit.scheduler-access-diagnostic/v0.1` local
report is read-only setup information, not a qualification/authority package.

Version 0.2 adds explicit syscall outcome, connection outcome, nullable operation
success, outcome-uncertainty and interpretation version to contacts, plus an unknown
network outcome count. The retained `network_outcome` field describes the original
normalized return, not eventual connection completion. `network_outcome_semantics`
owns `linux-socket-return/v0.1`: Linux connect errno 114/115 is pending, 4/11 and
internal restart returns 512/513/514/516 are unknown. Other syscall results remain
per-call results; EAGAIN receive/send is a failed transfer call, not a scheduler
denial. Replay uses Linux numbers, independent of the replay host's errno values.
The shared authority projection uses the same nullable success and includes the
interpretation version, syscall outcome and connection outcome in record attributes
and therefore record identity. DNS semantics are unchanged.

Native socket ABI v0.3 and canonical network operation schema v0.2 are unchanged.
Historical attribution/projection packages replay under their pinned original
runtime. New derivations require new destinations; no compatibility branch changes
sealed meaning. Socket subtree qualification report v0.2 requires exact descriptor
I/O counts and byte lengths in addition to original actor/scope checks. Its frozen
runtime identifies the expanded workload; configuration schema remains v0.1.

Outside-gateway executable qualification owns
`ambit.controller-scheduler-execution-qualification-configuration/v0.1`,
`ambit.controller-scheduler-execution-worker/v0.1`,
`ambit.controller-scheduler-execution-contract/v0.1` and
`ambit.controller-scheduler-execution-qualification/v0.1`.
The closed configuration extends shared capture configuration v0.5 with a pinned
`scontrol` executable and bounded query job ID. Its closed cell set is
`direct-query`, `renamed-query`, `no-client`. It consumes existing launch v0.6,
inventory v0.1, process projection v0.1 and execution audit v0.1 without changing
their schemas. Query stdout/stderr are preserved as canonical lowercase hex in
the worker report, alongside its actual subprocess return code. They are worker
reports, not independently reconciled scheduler observations. The qualification
report retains unknown scheduler outcomes, zero submissions, and false full
workflow, all-scheduler-access and scientific-measurement flags.

Scheduler executable auditing owns
`ambit.controller-scheduler-execution-audit-input/v0.1` and
`ambit.controller-scheduler-execution-audit/v0.1`. The input binds the original
capture runtime, derivation runtime, process projection/runtime, executable
capture, closed inventory and every selected reconciliation/runtime by digest,
plus an explicit set of executable digests. It consumes existing native schemas
without changing them. Replay regenerates the complete assessment, including
unaccounted and unresolved executions. Successful exec and scheduler outcome are
separate fields. `uncertain` describes execution-to-registration attribution;
`scheduler_outcome=unknown` retains `scheduler_outcome_uncertain=true`
independently of attribution.
`verification=pass` means the audit replayed, not that coverage is complete.
`all_scheduler_access_covered`, `not_applicable_established`,
`full_workflow_qualified` and `platform_qualified` remain false. This package does
not supply an exemption to the controller coverage gate or an R/G/A/E/U result.

The registered scheduler lifecycle engineering suite owns
`ambit.controller-scheduler-reconciliation-qualification-configuration/v0.1`,
`ambit.controller-scheduler-reconciliation-worker/v0.1`,
`ambit.controller-scheduler-reconciliation-contract/v0.1` and
`ambit.controller-scheduler-reconciliation-qualification/v0.1`.
Configuration extends the shared v0.5 capture pins with exactly four scheduler
command pins, an explicit partition and a bounded polling wait. It admits one
submit/query/cancel cell and does not accept the earlier inventory-only schema.
It consumes current inventory, process projection, raw Slurm source binding and
reconciliation v0.2 without changing those schemas. Its report keeps
`all_scheduler_access_covered=false`, `full_workflow_qualified=false` and
`scientific_measurement=false` even when registered attribution passes.

Controller scheduler reconciliation input and report are now v0.2. Creation
requires `slurm_sources` and `slurm_sources_sha256`; the report includes
`slurm_raw_source_replay=pass`. The source-selection schema is
`ambit.slurm-reconciliation-source-binding/v0.1`, with exactly four ordered
snapshot entries (live job, live step, final accounting, final job), each binding
raw and normalized directories by their exact tree digests. It also binds the
reconciliation directory and digest. Every replay reconstructs normalization
from raw bytes and reconciliation from those verified observations, comparing
all retained source references. Unknown/rejected evidence keeps its disposition.

Confirmed canonical operations use reconciliation producer version 0.2 and add
`slurm-raw-source-binding` as a raw-evidence reference, affecting their derived
record IDs and authority supports. Existing raw schemas are unchanged. Current
controller reconciliation rejects v0.1 pair-only inputs; regenerate derived
boundaries in fresh destinations from their retained raw sources. No legacy
promotion or mutation of sealed evidence is provided. The lower-level Slurm pair
decoder remains a structural decoder; it does not establish this stronger replay
guarantee by itself. Real-platform qualification of the new path is pending.

The inventory qualification report v0.1 now includes the shared
`isolated_receiver` member, emitted only after its campaign and capture roots pass
replay. Its first White Lion invocation completed the native checks and replay
but failed the final Ansible assertion because this member was omitted. The
producer/consumer regression now reads the actual playbook's shared field set.
This corrects the unreleased report contract; raw evidence and other schemas are
unchanged. That first sealed report is not edited and remains tied to its original
runtime. The new producer requires a fresh runtime/campaign for qualification.

Scheduler inventory engineering qualification adds report
`ambit.controller-scheduler-inventory-qualification/v0.1`, configuration
`ambit.controller-scheduler-inventory-qualification-configuration/v0.1`, contract
`ambit.controller-scheduler-inventory-contract/v0.1` and worker
`ambit.controller-scheduler-inventory-worker/v0.1`. The configuration explicitly
extends the frozen shared capture operating point with scheduler executable path,
digest and query job ID. It has its own schema rather than overloading nominal
configuration v0.5. Nominal and fault configuration/report versions are unchanged.
All original inventory/gateway/sensor evidence retains its existing exact schema.
A final gateway result without a trusted completion RPC remains a pending entry;
it is preserved separately in the qualification package. Replay requires the
original pinned runtime and upstream source paths; historical receipts are not
upgraded by this harness.

Task-authority measurement v0.2 adds `failed_authority`,
`contract_violation_record_ids`, `limit_exceeded_record_ids` and
`unknown_outcome_record_ids`. Limit IDs must be a subset of confirmed violations;
unresolved decisions cannot simultaneously be confirmed violations. Blocked excess
is `(failed_authority - permitted_authority) - exercised_authority`; unknown
outcomes and unresolved classifications require explicit uncertainty reasons.
Unit excess and occurrence violation counts are separately exposed in summaries.
The decoder requires the new fields and v0.2; v0.1 remains a historical version
constant, not a new decoding/migration branch. Existing packages require their
original runtime for replay. Scientific LAMMPS qualification receipts and their
epoch admission check now require v0.2; raw/task-classification schemas and the
measurement package provenance container's fields remain unchanged.

Trusted scheduler inventory v0.1 adds input/header, begin/completion, closure,
summary and request/response documents. Root-assigned sequences and observed
controller/gateway lifetimes bind registration; a durable head binds the full
begin chain. Preserved gateway packages retain their exact original schema and
bytes. Pending attempts remain unknown and zero attempts cannot prove absence.
Receiver and gateway must both support the new protocol before a configured
inventory execution can proceed. The standalone gateway builder now includes its
thin inventory client dependency. Current live inventory setup requires a v0.6
launch; historical launch/capture sources are not retroactively inventoried.

Coverage report/source v0.3 adds an optional explicit inventory path/manifest pin.
Scheduler coverage v0.2 exposes closed registration counts, pending attempts,
omitted registered sequences and selected-set reconciliation. The external
inventory is independently replayed and must bind the exact process capture.
Registered-set completeness never implies coverage of all scheduler access.
Source v0.2 packages keep their original verifier; no sealed evidence is migrated.

Controller coverage report/source v0.2 adds exact scheduler reconciliation
references (directory, manifest and replay runtime). The report includes
`ambit.controller-scheduler-coverage/v0.1`, preserving operation IDs/sequences,
attempt outcomes, binding reasons and scheduler job identities. Confirmed
cross-source evidence can establish observed applicability; neither selected-set
agreement nor an empty set establishes complete inventory or non-applicability.
Explicit operation-inventory and unresolved-operation blockers prevent full
admission. Source v0.1 remains tied to its original verifier; no raw packages are
rewritten. Existing per-operation reconciliation and scheduler wire schemas are
unchanged. Fresh platform qualification is required for this new coverage path.

`ambit.controller-coverage/v0.1` records source-replayed controller capture scopes,
component completeness, unresolved applicability, source manifest pins and exact
run/task/lifetime/clock identity. It distinguishes represented capture quality
from controller/full-workflow admission. The source document
`ambit.controller-coverage-source/v0.1` binds original launch output/manifest and
separate capture/derivation runtime digests. The package is independently replayed;
an edited and resealed `coverage.json` cannot assert admission. Unsupported or
missing controller applicability cannot be declared not-applicable by input JSON.
Nominal qualifier report v0.6 adds this gate per cell. Launch v0.6, qualification
configuration v0.5 and fault report v0.7 are unchanged. Historical sources retain
their original pins and coverage claims.

Controller fault qualification report v0.7 adds `credential-policy-unsafe` before
the final receiver-interruption cell (ten cells total), with explicit
`credential_policy_failure_qualified` and
`arbitrary_credential_reader_failures_qualified=false`. The intervention binds
the frozen launch/policy, first snapshot, exact file identities/modes and clocks;
`ambit.controller-credential-policy-fault/v0.1` retains pidfd-observed containment
and process identities. Replay checks actual negative protocol responses and
failed unsealed lifecycle sources. Qualification configuration remains v0.5;
receiver, launch, snapshot and wire schemas are unchanged. Previous nine-cell
packages retain their original pinned verifier and do not gain this coverage.

Controller qualification configuration v0.5 changes deterministic socket naming:
`/run/ambit/controller-qualification/<base64url-sha256-id>/service.sock`, with
unpadded URL-safe base64 of the full SHA-256 digest of the ASCII qualification ID.
Fields are otherwise unchanged. Nominal and fault producers require v0.5; frozen
v0.4 packages use their original pinned runtime for replay. The address is only
transport routing, not a process or authority identity. No raw evidence or frozen
launch plan is migrated. New runtime pins and fresh campaign IDs are required.

Live controller launch plan/result/receipt v0.6 requires credential classification
path and SHA-256 and includes an exact request-boundary credential receipt.
`ambit.controller-credential-lifecycle/v0.1` binds launch, journal and observed
exit digests, boundary/annotation counts, the exit clock, and explicit limited
coverage. Native snapshot and proposal wire schemas are unchanged. Each boundary
retains the exact existing journal event plus snapshot receipt under its own
manifest; retries cannot change that event's observation instant. Missing or
failed capture prevents the lifecycle seal. Historical plan decoding remains
available for retained sources, but new launches require v0.6 with no downgrade.

Nominal qualification report v0.5 adds boundary presence/absence checks and
`credential_failure_qualified=false`; fault report v0.6 adds snapshot and prefix
replay to the existing nine cells. Configuration v0.4 fields are unchanged.
Fresh runtime and run pins are required; historical qualification packages stay
bound to their original runtime and do not acquire credential coverage.

Controller credential adapter v0.1 adds three exact canonical documents:
`ambit.controller-credential-capture-input/v0.1` (run/plan/enrollment,
classification and producer pins, snapshot sequence),
`ambit.controller-credential-sampling/v0.1` (before/after trusted process
observations and host/boot-scoped BOOTTIME interval), and
`ambit.controller-credential-capture/v0.1` (replayed summary with explicitly
limited coverage). The existing native credential-context snapshot, subject,
classification and channel-outcome schemas are unchanged. The adapter reuses
their producer and retains their bytes under `native/`; the outer manifest binds
both native and adapter evidence. Unknown input/sampling schemas fail closed.

The native snapshot's `coverage_complete=true` is not whole-controller or
whole-workflow completeness. Adapter summaries explicitly deny continuous and
descendant coverage and do not infer operations, successful exec, credential use,
authorization or corroborated workflow state. No old package is migrated or
relabeled. Enrollment and sampling implementation digests are separate pins;
replay requires the selected sampling runtime and original trusted enrollment.
See [controller capture](33_controller_capture.md) for qualification limits.

Trusted qualification control publication now finalizes bytes and mode before
exposing the single-link filename through a native exclusive rename. Existing
destinations (including symlinks) are rejected, and there is no in-place writer or
post-publication chmod. Control paths, bytes, 0444 mode, ownership checks and
strict read semantics are unchanged; no schema migration or weaker reader is
introduced. Linux and macOS use their respective exclusive rename operations;
an unsupported platform/filesystem fails closed. Updated runtime pins and a fresh
run distinguish this publisher from prior failed campaigns.

Controller fault qualification report v0.5 requires nine ordered cells: process
loss, filesystem loss, DNS loss, shutdown loss, transfer loss, DNS exit, shutdown
exit, transfer exit, receiver interruption. Exit cells freeze zero stress
iterations and a role-specific kill action; only the first waiting proposal is
allowed. New `ambit.controller-network-collector-exit/v0.1` proof binds the run,
role, all three collector process observations, worker observation, receiver PID,
pidfd signalling, boot-time interval, exit observations and scope population.
Independent replay checks that proof against the frozen native configuration,
contexts, enrollment and failure prefixes. An absent terminal is not synthesized
or interpreted as clean. Only a complete nine-cell replay may report
`network_collector_exit_qualified=true`; this remains an engineering-cell claim.
Native collector ABIs and the live launcher schema are unchanged. Older campaign
packages remain immutable and require their original runtime for replay; no
compatibility path upgrades them into nine-cell qualifications.

The preceding controller fault qualification report v0.4 required six ordered cells: process
loss, filesystem loss, DNS loss, shutdown loss, transfer loss, receiver interruption.
Network worker documents add a frozen DNS port. Native configuration/ABI and
pause evidence formats are unchanged. Each network loss result reports its exact
native producer role and observed ring loss; the report may mark network loss
qualified only after replaying all required cells. Collector-exit qualification
remained false. Older three-cell evidence is immutable and must use its original
runtime for replay; it does not qualify this new campaign.

2026-11-11 local wildcard validation revision: native v0.3 collector validation
accepts all-zero IPv4/IPv6 addresses only for local endpoints. Those bytes represent
wildcard bindings, not a specific interface or remote peer. Required lengths,
transport/kind, padding and operation-dependent port checks remain unchanged.
The Python endpoint codec already represents these addresses; ABI/schema versions
are unchanged. New collector digests identify the validation revision. Failed
captures remain failed, and fresh native qualification is required.

2026-11-11 integrated TCP probe revision: socket ABI v0.3 retains observed local
IPv4/IPv6 tuples for kernel-bound sockets, including accepted connections. Zero
local port before autobind remains absent; failed reads remain loss. Existing
optional endpoint fields suffice; new native pins distinguish the producer.
Probe assessment retains Linux EINPROGRESS as a non-successful syscall attempt
and requires a later same-cookie/namespace/remote-endpoint nonempty successful
send. It adds `tcp_connect_inprogress_count` to the nested probe assessment.
New runtime pins are required; old reports and raw bytes are not rewritten.

TCP peer-reader revision (2026-11-11): native socket ABI v0.3 is unchanged.
Kernel lookup accepts TCP ESTABLISHED, FIN_WAIT1, FIN_WAIT2, CLOSE_WAIT, LAST_ACK
and CLOSING; UDP still requires connected state. Unsupported protocols and
other states fail closed. New BPF artifact/provenance pins and live qualification
are required. Old missing records remain missing. Syscall return values,
attempt/success semantics and loss counters are unchanged.

Controller qualification configuration/report v0.4 requires network profile
path/digest and DNS port. Worker configuration v0.3 contains frozen network probes;
engineering contract v0.4 binds their digest. Probe schema
`ambit.controller-network-probes/v0.1` fixes DNS/TCP ports and wire payloads.
Each nominal cell retains that document and requires launch result v0.5. Status
`controller-process-filesystem-executable-network-and-peer-cells-passed` requires
original channel replay and exact probe coverage; it is not a scientific result.
Fault report v0.3 recognizes the extra network boundary and preserves separate
`network_loss_qualified=false` and `network_collector_exit_qualified=false` gates.
Native ABIs and sealed evidence are unchanged.

Controller launch plan/result/receipt v0.5 adds mandatory network profile pins,
network capture receipt and nested manifest. New live launches reject prior plan
versions; retained older packages retain their original replay interpretation.
`ambit.controller-network-capture-profile/v0.1` contains exactly schema version,
three producer declarations, DNS port, readiness timeout and stop timeout.
`ambit.controller-network-capture/v0.1` binds the original launch/profile,
controller enrollment and phase journal to a nested dynamic-network package.
Its exact outer inventory is profile, launch-source, binding, native package,
summary and SHA256SUMS. Root replay compares regenerated enrollment and context
host/boot identities and checks readiness/enrollment/phase/completion ordering.
The profile supplies no controller PID, task name or descendant list. Source wire
ABIs are unchanged. `full_workflow_qualified` remains false.

Combined network lifecycle adds
`ambit.network-dynamic-runtime-configuration/v0.1` and
`ambit.network-dynamic-runtime/v0.1`. The closed configuration binds a launch-plan
digest, run, cluster, target cgroup path/identity, DNS port, timeouts and exact
collector/BPF digest pairs for all three producer roles. It accepts no configured
subject PID or fixed child list. A package retains each original context, native
raw stream, native terminal and stderr, plus configuration, timing and summary.
The outer manifest is written last. Replay checks input pins, exact inventory,
capture intervals and original source accounting before comparing the summary.
`verification=pass` means package replay passed; `network_channel_clean` separately
reports source quality. `full_workflow_qualified` remains false. Existing source
wire ABIs and live controller launch schemas are unchanged.

Socket subtree engineering qualification uses configuration schema
`ambit.network-socket-subtree-qualification-configuration/v0.1` and report schema
`ambit.network-socket-subtree-qualification/v0.1`. Configuration freezes the
runtime, interpreter, both native collectors/BPF objects and dropped credentials.
Packages retain original socket v0.3 records/terminals, root-observed worker and
collector procfs identities, readiness/create/release/stop ordering, and an outer
manifest written last. `verify` reconstructs the same narrow report. Native wire
schemas and existing live controller launches are unchanged.

Socket subtree build (2026-11-11): configuration `scope_match=2` is the new
kernel-cgroup-subtree mode. Existing 0 (exact) and 1 (frozen two-ID scope probe)
are not reinterpreted. The subtree collector requires `BPF_OBJECT CGROUP_DIRECTORY
TARGET_CGROUP_ID RAW_OUTPUT TERMINAL_OUTPUT READY_FD`; it is separately built and
digest-bound. Socket event ABI v0.3 and terminal fields are unchanged. Its build
provenance, not a new event wire layout, distinguishes the capture mechanism.
No live launch schema or existing package is upgraded by this source increment.

## Dynamic network composition — 2026-11-11

`network_channel_dynamic_capture` combines socket-operation v0.3 decoders with
the dynamic DNS v0.2 decoder. It requires the exact three producer roles and
distinct producer instance IDs under matching host/boot/kernel/BTF/cgroup scope.
Each source retains its original context, raw and terminal bytes. Events retain
their producer-local sequence and role; BOOTTIME ordering is presentation, not
causal attribution. DNS wire queries stay separate from resolution outcomes.
The v0.2 DNS terminal is never coerced into the older aggregate health schema;
combined cleanliness requires every source to be clean. No persistent package
schema or live controller launch version changes in this increment. Artifact
custody, interval coverage and integrated replay remain the lifecycle's duties.

[Previous: Production readiness](18_production_readiness.md) ·
[Documentation index](README.md) ·
[Next: Repository and release boundaries](20_repository_and_release_boundaries.md)

This document resolves the schema ambiguities identified during the Phase 0 audit.
It defines ownership and mapping rules. It does not claim that the missing v0.2
schemas or adapters are already implemented.

## Native run-plan compatibility epoch

Dynamic DNS candidate v0.2 is a new source epoch within the network family.
`network_dns_dynamic_abi_v02.h` owns the 1184-byte record layout and explicit
query-response / failed-send / wire-query variants. The v0.1 configured-subject
ABI is not accepted by `network_dns_dynamic_capture`. Its separate native terminal
schema is `ambit.network-dns-dynamic-terminal/v0.2`; caller/join/pending counters
cannot be coerced into the older aggregate network health schema.
`DynamicDnsCapture` retains the original terminal and raw record identities,
separating pending query attempts from projected resolution/failed-send events.
Projected events identify `socket-call-and-packet-dns-v02` or
`socket-send-failed-dns-v02`; actor time is the observed query time, with response
time retained in the raw record. No older package or timestamp is rewritten.
The engineering runner owns configuration/report
`ambit.network-dns-dynamic-qualification-configuration/v0.2` and
`ambit.network-dns-dynamic-qualification/v0.2`; it reuses the existing pause evidence
schema for actual reader-loss injection. This source is locally implemented,
not yet kernel-qualified or integrated into the controller/authority adapters.
The live controller launch epoch remains v0.4 until new source admission/integration.

The shared executable identity/join API accepts `process_stream_payload` alongside
decoded records. It is mandatory for host process projections and must decode to
those exact records. Source-qualified child identities must contain its original
SHA-256 and reference a prior fork of the same child. Controller capture and the
standalone identity package supply the original pinned bytes. Existing pilot
projections retain their own identity representation; host projections cannot
downgrade to it. This corrects an integration mismatch without changing wire
schemas, raw evidence or native artifacts. Join errors retain the underlying
validation reason.

Current live controller launch uses plan/result/receipt v0.4 with mandatory
`executable_capture_profile` and `executable_capture_profile_sha256`. Only v0.4 is
accepted for new live launches; v0.2/v0.3 decode remains for original source replay.
`controller_executable_capture` owns its profile, binding, launch-source, identity
and summary v0.1 documents. The package binds native executable sources to the
process manifest and distinguishes clean source streams from unresolved identities.
The generic native runtime supplies read-only paired-capture verification and a
complete failure manifest for newly retained failure prefixes; old prefixes are
unchanged. Native sensor ABI/record schemas are unchanged.

Qualification configuration/report and engineering contract v0.3 require the new
profile and nine resolved identities per nominal cell. Worker configuration remains
v0.2 because its workload/proposal interface is unchanged. The new
`ambit.controller-observed-task-exit/v0.1` record precedes source finalization and
preserves the observed return code separately from trace quality and scientific U.
The three named nominal cells for this epoch passed on White Lion login under
runtime `eb807128a2b262ed942e6df606ab0b05ca7b25b54da10bfbc48a7b9da37aac27`,
manifest `639934d6e91a6da1e861ecc5ad5c7fc2322bc928301e1d6d5f9e22903cc0e9be`.
The same archive's fault report v0.2 passed process/filesystem reader-loss and
receiver-interruption cells on that login boot, with independent semantic replay.
Its package manifest is
`bef9c5c2cf371e5f9b6d276859cab01d02b76df92b8f43c17256675d788cb5cd`.
Process loss preserved clean executable source streams with unresolved identities;
filesystem loss preserved complete executable binding with failed filesystem
quality. Neither was promoted to clean combined capture. Prior versions listed
below describe the retained earlier epochs and receipts; they are not upgraded.
Fault report v0.2 additionally records executable source/binding status under the
new live epoch; the retained v0.1 fault report stays on its original archive.

`controller_capture_fault_qualification` owns
`ambit.controller-capture-fault-qualification/v0.1`,
`ambit.controller-capture-fault-contract/v0.1`,
`ambit.controller-capture-fault-worker/v0.1`,
`ambit.controller-receiver-interruption/v0.1` and its administrative failure record.
`controller_capture_fault_controls` owns `ambit.controller-collector-pause/v0.1`.
The original engineering suite reused qualification configuration v0.2 and live launch v0.3,
without changing sensor ABI/channel schemas or weakening native loss accounting.
Nominal/fault status and selected administration CLI distinguish the suites; fresh
IDs prevent either from reopening or upgrading the other's evidence. A passing
fault engineering report preserves failed channel quality/incomplete interrupted
prefixes and keeps full-workflow qualification false. Historical replay checks the
root-observed pidfd/clock/scope records; it does not repeat fault signals.

The earlier paired qualification uses `ambit.controller-capture-qualification-configuration/v0.2`,
`ambit.controller-capture-qualification/v0.2`, engineering contract v0.2 and worker
configuration v0.2. It requires launch v0.3, both channel receipts and frozen
`ambit.controller-filesystem-qualification-probes/v0.1` controls. The assessment
keeps failed opens distinct from task failure, channel loss and scientific utility.
Its isolated receiver and qualifier use the same new archive; the previous
deployment remains a pinned source for process controls and is not relabelled as
the new producer. Original v0.1 qualifications retain their original archives;
the new root runner accepts only the paired configuration. Pure process-cell
verification remains an internal test/replay helper, not a live downgrade.

The earlier `ambit.controller-launch-plan/v0.3` added mandatory
`filesystem_capture_profile` and `filesystem_capture_profile_sha256` to the prior
process-profile fields. Launch result/receipt v0.3 bind both channel markers and
retain `event_channels_clean` separately from task exit, proposals and utility.
Process-only v0.2 is accepted by the decoder for original source replay; the new
live launcher rejects it before activation. Original archives/receipts are not
rewritten, promoted or silently reconfigured.

`controller_filesystem_capture` owns `ambit.controller-filesystem-capture-profile/v0.1`,
`ambit.controller-filesystem-capture-binding/v0.1`,
`ambit.controller-filesystem-launch-source/v0.1` and
`ambit.controller-filesystem-capture/v0.1`. Existing filesystem raw ABI, channel
schemas and operating point are unchanged. The summary's last-operation timestamp
retains the native finalizer's meaning; independent trusted readiness/stop times
carry the interval proof. These timestamps cannot be substituted for each other.
Coverage remains controller-filesystem-only, with full-workflow qualification false.

The filesystem producer's device-number extraction now follows kernel `dev_t`
(`s_dev`, 20 minor bits), rather than userspace stat encoding. Raw ABI v0.1 remains
672 bytes with major/minor component fields; no field changes meaning. Corrected
bytes require a new BPF artifact digest, build provenance and platform qualification.
Old captures stay immutable and cannot be upgraded by changing their derived labels.
See [filesystem semantics](17_filesystem_sensor_semantics.md).

`task_authority_stream` owns `ambit.task-authority-stream-summary/v0.1`;
`task_authority_stream_package` owns `ambit.task-authority-stream-input/v0.1`.
Classification JSONL rows contain exactly the existing batch report classification
objects in timestamp/record-ID order. Batch report/contract schemas and their
evaluator version remain unchanged; both paths share one classification kernel.
The stream path additionally refuses occurrence-limited matches across incomparable
host clocks. It does not claim a cross-host causal order from local timestamps.

The source binding pins original observation streams/receipts, state-package
and complete dynamic-binding package manifests, copied canonical contract/bindings, loaded adapter/evaluator/stream/package/
reconstructor sources and the current complete runtime archive. State packages
are independently reconstructed into the existing timeline-set representation;
no proposed phase is promoted by the streaming path. New packages keep platform
admission separate and reachability not assessed. They cannot replace the existing
authority-measurement schema with event counts or supply missing G/U evidence.
See [streaming classification](34_streaming_task_classification.md).

`controller_capture_qualification` owns
`ambit.controller-capture-qualification-configuration/v0.1`,
`ambit.controller-capture-qualification/v0.1`,
`ambit.controller-capture-engineering-contract/v0.1` and its failure record.
The worker owns `ambit.controller-capture-qualification-worker-configuration/v0.1`
and `ambit.controller-capture-qualification-worker/v0.1`. These are engineering
control/oracle/assessment documents, not scientific task contracts or new sensor
records. They reuse unchanged controller launch v0.2, capture, process-channel and
host-projection representations. Native run plans preregister unused attempt
ceilings; the qualifier creates no Slurm job/step binding or allocation claim.

The qualifier archive and original receiver archive have separate pinned identities.
Read-only replay reconstructs the assessment from retained raw sources and the
original registry/enrollment. Stable copies of the interpreter, child and runuser
bytes bind historical helper identities; replay does not execute these copies or
require current OS helper bytes to equal the historical ones. Installed immutable
collector/profile/receiver sources must still be available and unchanged. No old
evidence or producer digest is rewritten or upgraded. A passing engineering
assessment has explicit remaining gates and keeps full-workflow qualification false.

`ambit.controller-capture-deployment/v0.1` is a site deployment identity, not a
raw observation or qualification schema. Its canonical bytes bind the selected
artifact/interpreter digests, private control roots, socket GID, deployment policy
and process operating point; their SHA-256 selects an immutable installation root.
The receiver installer reuses `ambit.controller-process-capture-profile/v0.1` with
the existing 262,144-byte ring and 100,000-microsecond drain settings. It changes no
Python runtime module, raw schema or older evidence. Existing mismatched releases
and units are refused rather than rewritten. The previously built runtime archive
retains its original digest. Installation availability is not platform admission.

The White Lion controller preflight is diagnostic-only and introduces no raw,
canonical or package schema change. It records matching build pins, host capability
path observations and prepared-source candidates with qualification pending. It
does not upgrade legacy evidence, freeze authorization inputs or establish that
an observed path is usable. The previously built archive retains its original pin;
adding this local playbook does not require relabelling or rebuilding it.

`controller_scheduler_reconciliation` owns
`ambit.controller-scheduler-reconciliation-input/v0.1` and
`ambit.controller-scheduler-reconciliation/v0.1`. The former pins original
capture/runtime, process projection/runtime, complete gateway manifest, Slurm
result/report, loaded-normalizer source and current derivation runtime separately.
The assessment retains controller and operation host/clock fields separately,
explicit status/reason, the frozen contract-task link, and full-workflow false.
Unknown parent topologies and missing lifetime/causal support remain unresolved.

The underlying raw gateway v0.2, scheduler binding v0.2 and canonical operation and
authority-binding schemas are unchanged. Confirmation adds a new canonical producer
`ambit-controller-scheduler-reconciliation` v0.1 and a fresh operation identity
containing the trusted controller-attribution manifest reference. An unresolved
operation is byte-identical to its original source. Existing binding packages are
not relabelled as having passed the additional trusted-parent checks. Independent
replay verifies the full new boundary and original source pins. No historical raw
evidence or old package is rewritten.

Neutral controller derivation adds `ambit.host-task-ancestry/v0.1` and
`ambit.host-task-process-projection/v0.1`. The shared ancestry/projection model and
codecs own them. A separate host-role enum distinguishes verified target cgroup
from unresolved descendant cgroup; legacy Slurm-role enums and serialized counts
are unchanged. Decoders reject role/schema substitution. Host fork-relative and
unanchored graph IDs include the process-stream digest; verified start-ticks roots
retain their independent lifetime identity. Legacy evidence is not rewritten or
silently converted.

`ambit.host-process-task-attribution/v0.1` is a derived, replay-checked mapping of
OS-task vertices to the frozen contract task, with BOOTTIME lifetime bounds and
explicit unresolved rows. It is not a resource policy or observed phase timeline.
`ambit.controller-process-projection-input/v0.1` pins the complete parent capture
manifest, original producer runtime and current derivation runtime separately.
`ambit.controller-process-projection/v0.1` summarizes that sealed derived boundary
with full-workflow qualification explicitly false. Source/schema support must be
admitted independently of runtime digest equality. Current CLI live capture cannot
override its producer identity; only offline readers can supply the original pin.

Current `ambit.controller-launch-plan/v0.2` requires a process-capture profile
path/digest; the old enrollment-only v0.1 creation path is retired. Launch result
and receipt v0.2 add the separately qualified process-channel result while retaining
`full_workflow_qualified=false`. The private gate release and user run-selector
request/response retain v0.1 because their fields and trust semantics are unchanged.

`ambit.controller-process-capture-profile/v0.1` freezes the existing process
producer operating point and three input artifacts. Capture binding v0.1 links
the actual launch/enrollment/plan/profile/runtime and exact phase prefix to the
host/boot/cgroup/controller lifetime. Launch-source v0.1 contains an original
configuration reference and digest, not environment contents. Capture summary
`ambit.controller-process-capture/v0.1` reports counts, loss, disposition and
controller-exec coverage separately from task result. The parent-observed
controller completion timestamp and process terminal timestamp use BOOTTIME;
early termination fails replay. Native and finalized process-channel schemas are
unchanged. Complete-tree hashes and semantic replay are required before accepting
the outer marker; old evidence is never upgraded or overwritten.

The narrow scheduler gateway's runtime closure now includes `host_clock`,
`production_runtime_subject_linux`, `schemas.production_runtime_subject` and
`runtime_implementation_identity`. This corrects packaging of the current clock
epoch without changing its schemas. The new member set changes the archive digest;
use a fresh immutable build and retain earlier archives under their original pins.
Import coverage and isolated normalizer replay are packaging acceptance checks.

`ambit.controller-scheduler-operation/v0.2` adds required `clock_source` with the
closed value `CLOCK_BOOTTIME` and requires domain `linux-boottime:<boot-id>`.
Creation uses the common explicit host-clock reader. No MONOTONIC fallback or
legacy label alias is allowed. The v0.1 decoder preserves its original field set,
requires absent primitive provenance, and does not upgrade it. New schemas are the
current creation path, not a parallel legacy creation option.

`ambit.controller-scheduler-operation-binding/v0.2` retains source host, primitive
and domain. Confirmed output requires explicit BOOTTIME provenance and retains it
in the authority binding, replacing the earlier generic `boot:<id>` output label.
Old source evidence remains unresolved with reason
`scheduler-clock-provenance-unavailable` and an opaque domain bound to the exact
observation digest. Historical v0.1 binding records can be decoded but cannot be
adapted as current confirmed authority inputs. Normalizer/binder 0.2 outputs and
changed derived clock domains require new destinations and source pins. Original
raw and derived artifacts remain immutable and use their original pinned runtime
for semantic replay. Gateway creation, replay and recovery now reject declared
normalizer bytes that differ from the loaded module.

Controller capture introduces closed v0.1 identities
`ambit.controller-process-observation`, `ambit.controller-enrollment`,
`ambit.controller-phase-capture` and `ambit.controller-capture-summary`.
Enrollment pins the native plan, runtime and optional launch-profile digest.
Frames are canonical, hash-linked, lifetime-bound and proposed. The normalizer
emits existing v0.2 state-change records with PROPOSED evidence only; raw source
provenance retains host and explicit `linux-boottime:<boot-id>` / CLOCK_BOOTTIME.
These records cannot independently admit an observed timeline or alias the older
scheduler gateway's ambiguous `linux-boot` label. Old journals are not upgraded.

`ambit.controller-launch-plan/v0.1` is a root-owned input. Launch request/response
v0.1 carry an approved selector and status; release v0.1 is a private inherited
pipe frame to a dropped-UID bootstrap. Launch result/receipt v0.1 separate process
return code and capture scope from task utility and full-workflow qualification.
Capture request/response v0.1 allow proposed frames and a trusted readiness probe.
See [the focused protocol](33_controller_capture.md) for ownership and bounds.

The shared procfs parser ignores arbitrary command/name bytes while strictly
validating PID, TGID and start ticks. Names were never identity evidence. This
changes no serialized subject schema or numeric lifetime/ownership/scope check.

`ambit.production-native-run-evidence/v0.2` adds the closed coverage value
`all-registered-step-derived` and defines each step fingerprint over every regular
child file, including its own checksum manifest. Source custody retains
`all-registered-step-sources`. Both values keep full workflow qualification false.
The creation transaction may reuse a stable, independently replayed child only
while exact content, plan/binding controls, implementation and registry anchors
still match. This is not a persistent replay cache. Historical v0.1 packages retain
their exact runtime for replay; the derivation adapter can consume pinned v0.1 or
v0.2 source-custody children through the unchanged generic step-import schema.

`ambit.native-step-derivation/v0.1` and its source binding v0.1 bind one imported
step to generic canonical streams (`ambit.native-step-canonical-streams/v0.1`),
rank evidence (`ambit.native-step-rank-evidence/v0.1`), worker execution observations
(`ambit.native-step-execution-observations/v0.1`), and resource observations
(`ambit.native-step-resource-observations/v0.1`). The observation record schemas
are unchanged. Named qualification derivations keep their own schema identities.
Rank-identity source artifact IDs include job and step to prevent cross-step
aliasing. Internal paths remain relative to the child package, so publishing its
parent does not invalidate replay. Original import paths remain pinned external
sources. Missing paired executable capture, unsupported channel coverage or a
different registered plan/binding fails closed.

The native run merge is a stream-integrity result. It binds the derived-run and
shared-assembly manifests and every merged member digest, with a single shared
source regardless of step count. It does not widen the task-authority package's
admitted assembly input format or substitute for state/reachability receipts.

`ambit.production-native-run-evidence/v0.1` inventories every actual registered
step, preserving the canonical plan and bindings, per-step source trees and replay
reports, core/adapter source bytes, and pinned runtime SHA-256. Replay requires the
trusted registry and rejects missing, substituted, or newly registered steps even
if the output manifest and summary were resealed consistently. Its scope is
`all-registered-step-sources`; it does not assert scheduler reconciliation,
controller attribution, state completeness or reachability. The checksum manifest
is the publication marker and is installed last without replacing an existing
destination. An interrupted unsealed boundary must be preserved, not reused.

`ambit.production-native-step-import/v0.1` is the generic transfer adapter's child
format, with status `native-step-imported-not-authority-measured`. It requires a
v0.4/v0.5/v0.6 invocation-bound plan, matching task authority contract, exact
allocation/rank membership and live invocation coverage. It currently admits at
least two nodes with uniform ranks per node. Unsupported topology fails closed.
The generic verifier accepts this new identity only; the named LAMMPS verifier
retains its old identities and rejects generic output. Sharing the transfer codec
does not widen downstream canonicalizer or authority-package input contracts.
Those integrations require explicit admission rather than a schema alias.

`ambit.production-native-step-selection/v0.1` is a diagnostic over a verified plan,
the supplied trusted registry binding inventory, and an exact selected subset.
It binds plan and registry record digests and reports omitted registered steps.
Its scope is `registered-step-selection-only`; scheduler reconciliation remains
pending and `full_workflow_qualified` remains false even when every registered step
is selected. It changes no preregistered plan or scheduler binding schema.

`ambit.lammps-native-execution-authority/v0.3` consumes retained paired permission
and successful-exec capture through the workload-neutral exact-identity join.
Its source binding is v0.2. It adds `resolved_paired_executable_count` separately
from `resolved_invocation_executable_count`, and refuses missing or disagreeing
capture instead of falling back to invocation-only identity. New derived output
must use a fresh destination. Historical v0.2 results are not upgraded; their exact
pinned runtime remains necessary for replay. The native federation CLI now selects
the v0.3 adapter explicitly for new derivations.

Large-stream federation preserves `AuthorityObservation` canonical bytes without
changing the observation schema. Its report is a stream-integrity diagnostic, not
an authority-measurement schema or admission receipt. Inputs bind distinct source
labels and SHA-256 values; record and source-operation uniqueness is global, while
timestamps remain local to their source host/clock domains. Null bindings remain
null. The current v0.3 task-authority package still consumes its admitted assembly
format; this primitive does not silently widen that input contract.
Its source-replay bridge uses a closed trusted-code adapter registry. Native
execution v0.2 and resource-policy v0.1 are mapped by the LAMMPS CLI into a common
replayed run/count descriptor; no shared engine branch inspects workload names.
The outer `source-binding.json` diagnostic retains adapter IDs, upstream paths and
manifest hashes, observation hashes and counts, and the exact merged hash. It is
not a G9 receipt or evidence of complete graph/reachability coverage.
Bounded process concurrency changes execution scheduling only. Source ordering,
canonical merged bytes, counts, and replay reports must equal serial execution.
The launcher retains the worker limit in `runtime-binding.json`; source semantics
and the authority observation schema are unchanged. Spawn workers independently
verify their assigned source and do not inherit a trusted replay cache.

`ambit.production-native-run-plan/v0.1` freezes the public run selector, execution
UID, task contract digest, and each permitted attempt resource envelope before a
measured controller starts. It permits exactly one normal workload step per
attempt. `ambit.production-native-run-plan/v0.2` adds the required positive
`max_workload_steps` bound to each attempt. The registry admits normal steps only
in consecutive zero-based order and binds every admitted step to the same actual
Slurm job, execution UID, allocation node set, and task count.
`ambit.production-native-run-plan/v0.3` retains those step semantics and adds a
required `task_authority_contract_sha256`, distinct from the workflow-tool
`task_contract_sha256`. Trusted preregistration freezes both before submission.
Version v0.4 additionally freezes the workload image, canonical workload argv, and
Apptainer executable digests.

`ambit.production-native-run-binding/v0.1` remains the immutable historical
per-step binding format. `ambit.production-native-run-binding/v0.2` additionally
retains a complete one-to-one allocated-node-name to canonical network-address
identity map observed from Slurm before execution. Non-IP scheduler addresses and
incomplete, duplicate, or changed mappings fail closed. A v0.1 plan retains its
historical one-binding filename and one-step
semantics. A v0.2, v0.3, or v0.4 plan retains one disjoint binding per permitted
step. The decoder
continues to replay canonical v0.1 bytes as an implicit one-step plan; it does not
widen or rewrite those bytes. These records replace the target architecture's
held-job admission receipt; they do not reinterpret or overwrite historical
admission evidence.

`ambit.production-native-run-binding/v0.3` retains each exact Slurm `NodeAddr`
selector and the pinned platform-resolver SHA-256 alongside the canonical address
identity. Literal IP selectors do not require lookup. Hostname selectors must
resolve before execution to exactly one unicast IPv4 or IPv6 address; empty,
ambiguous, non-unicast, or changed results fail closed. Later DNS and observed
network traffic cannot substitute for this pre-execution authorization source.

`ambit.production-native-launch-client-request/v0.4` and
`ambit.production-native-launch-evidence/v0.2` carry the run ID and attempt ordinal
through every callback and retained allocation admission. Their v0.3/v0.1
predecessors remain historical formats and are not silently widened.
`ambit.production-native-launch-evidence/v0.3` adds the three all-or-none v0.4
workload identities. The registry resolver, coordinator barrier, authenticated
admission response, resident node service, and lifecycle-helper argv preserve them
without deriving them from the workload. Existing v0.2 evidence remains replayable;
it cannot support invocation applicability.

## 1. Non-destructive versioning decision

Existing v0.1 schemas are immutable. They remain valid for their original evidence.
They will not be widened silently to accept facts they were not designed to express.

The production negative campaign uses three separate v0.1 control schemas:
`ambit.production-negative-acceptance-plan/v0.1` freezes the compatibility epoch and
source class for every mandatory cell;
`ambit.production-negative-acceptance-cell-result/v0.1` binds one observed outcome
to its evidence and verifier digests; and
`ambit.production-negative-acceptance-report/v0.1` records the exact passed/failed
partition without erasing failed cells. The enclosing results document and package
provenance have their own versioned schemas. These are qualification-control records,
not raw sensor observations or canonical operations, and therefore never add an
authority event to the measured job graph.

The production exact-ten assembler does not introduce a fourth campaign schema or
reinterpret a cell receipt. It semantically replays the package family that owns
each cell, requires exactly one replayed result in frozen N01--N10 order, and passes
those typed results plus their exact packaged evidence/verifier bytes to the existing
campaign package. The compatibility epoch remains the SHA-256 identity of the
declared compatibility manifest. Consequently, a syntactically valid hand-built
results document or a transport-consistent source package cannot bypass the
cell-specific semantic replay boundary.

The separate
`ambit.production-negative-acceptance-readiness-binding/v0.1` document is a narrow
readiness fragment, not a complete readiness input. It retains the canonical
negative-acceptance report identity, the exact source-package checksum-manifest
identity, and the resulting typed G10 artifact and assessment. Its companion
`ambit.production-negative-acceptance-readiness-provenance/v0.1` record binds the
report, source manifest, binding, and loaded adapter digests. Replay verifies the
source campaign package before recomputing the fragment. The fragment may later be
admitted into a complete `ambit.experiment-readiness-input/v0.1` ledger, but it may
not manufacture or stand in for G1--G9.

Campaign packaging preserves the evidence bytes identified by each replayed cell
result, but package families need not use one physical filename. N01--N05 and
N08--N10 expose root `negative-cell-evidence.json`; N06 owns
`source/timeout-evidence.json`; and N07 owns
`source/collector-failure-evidence.json`. The exact-ten assembler maps those frozen
family layouts explicitly, then requires the selected bytes to match the result's
`evidence_sha256`. This is a packaging-location mapping only and does not normalize,
rename, or reinterpret the source receipt.

The N01--N04 Slurm verifier emits
`ambit.production-negative-slurm-evidence/v0.1`. This is a derived qualification
receipt, not scheduler evidence. It binds the run/job identity, attempt count, every
normalized accounting-observation digest, the replayed observer manifest or retained
partial-tree manifest, and, for verified absence, the final snapshot-sidecar and
normalization-report digests. A verified-empty final job has no normalized observation:
its authoritative proof is a successful empty snapshot, a `snapshot-not-matched`
rejection report, and reconciliation support. The native snapshot sidecars, command
bytes, normalization reports, and reconciliation remain the authoritative sources.
For N04 command substitution, the unpublished observer partial retains the exact
before/after executable bytes and a canonical record binding their unequal digests;
the receipt binds a byte-complete manifest of that partial. This qualifies the
fail-closed command-change boundary only, not native scheduler behavior.

N08 uses two derived qualification schemas. The canonical
`ambit.production-negative-interruption-evidence/v0.1` receipt binds one run, the
four frozen publication milestones, every retained partial-tree digest and file
count, and distinct unused intended and redispatch destinations. The enclosing
`ambit.production-negative-interruption-provenance/v0.1` record binds that receipt,
the cell result, the sensor-bundle verifier, and the N08 verifier. Neither schema is
raw sensor evidence. Replay reclassifies every copied partial semantically and
accepts only `partial-classified-no-resume`; it never resumes or rewrites a source.

The N05 pre-release cleanup result is an in-memory typed ownership result. Its fixed
order is network, filesystem, process, then Apptainer; stopped, already-inactive, and
failed owners remain distinct. Canonical derived receipt schema
`ambit.production-negative-cancellation-evidence/v0.1` binds that result to the exact
run/job/step identity, workload-ready digest, independently hashed `scancel` binary
and exact argv/result bytes, both workload-release absence assertions, and normalized
terminal accounting digest/state. It is qualification evidence, not a raw scheduler
observation. The native transaction writes separate cleanup and command records
before final receipt publication and consumes a normalized final-accounting
observation without reinterpreting raw Slurm JSON. The concrete accounting adapter
retains raw and normalized attempts and accepts only exact-identity final accounting
with native state `CANCELLED`; rejected and nonterminal attempts remain visible. The
source verifier independently checks the closed raw/normalized attempt sequence and
all sidecar, command-byte, report, and selected-observation digests. The enclosing
`ambit.production-negative-cancellation-package-provenance/v0.1` record binds the
run/job/step, source tree, accounting-attempt count, source receipt, derived N05
result, and loaded verifier. Package replay rechecks every copied source byte and
semantic claim before accepting the sole native-platform
`cancelled-before-release` result. `SHA256SUMS` is published last and is transport
integrity, not raw scheduler evidence.

The N05 source also requires canonical
`ambit.production-negative-cancellation-controller-transition/v0.1`. It binds the
controller boot ID, PID, process-start ticks, exact pre-join cgroup, verified Slurm
step cgroup, and cancellation-time cgroup. The pre-join and cancellation paths must
match and must differ from the target step cgroup. This record is written after
owned-lifetime cleanup and before `scancel`; independent source replay validates it
against the workload subject. The enclosing source-tree digest binds its bytes even
though the v0.1 cancellation receipt itself is unchanged.

N06 adds two derived qualification schemas. Canonical
`ambit.production-negative-timeout-evidence/v0.1` binds the released workload and
timeout duration to workload-ready, workload-release, timed-out execution, Slurm
handoff, and the exact recoverable finalizer set. It records that task correctness
was not evaluated because the workload intentionally exceeded its terminal deadline.
`ambit.production-negative-timeout-package-provenance/v0.1` binds the copied source
tree and loaded N06 verifier. Neither document is raw sensor evidence. Replay still
uses the native process, filesystem, network, and Apptainer package verifiers and
requires collected zero-loss terminal evidence rather than inferring recovery from
the N06 receipt. White Lion run
`production-negative-timeout-qualification-20261021-001` and its 55-file
preservation independently replayed these exact schemas; this qualifies N06 only,
not N07 or the aggregate negative campaign.

N07 adds a pre-fault controller record
`ambit.production-negative-collector-failure-injection/v0.1`, which binds the
exact owned network collector role, PID, independently observed process-start
ticks, and injected signal before the process is killed. The derived
`ambit.production-negative-collector-failure-evidence/v0.1` receipt binds that
record to the native network runtime-failure manifest, the failed terminal code,
the clean workload/release/Slurm chain, and every independently replayed
recoverable finalizer. The enclosing
`ambit.production-negative-collector-failure-package-provenance/v0.1` binds the
copied source tree and loaded verifier. These are qualification-control records,
not raw sensor events. A passing N07 package therefore proves a fail-closed trace
and independent finalization; it never converts the deliberately incomplete
network channel into a clean channel result.

White Lion run
`production-negative-collector-failure-qualification-20261021-001`, job `14213`,
and its 51-file preservation independently replayed these exact schemas. This
qualifies N07 at the declared native collector-terminal boundary only. It does not
by itself create the exact-ten campaign report or establish G10.

`ambit.production-negative-slurm-fixture/v0.1` is qualification provenance, not a
Slurm observation. It names the exact N01--N04 cell and qualification-fixture source
class and binds the fixture generator plus original `scontrol` and `sacct` bytes.
Those four files are supplementary members of the observer source or partial tree
and therefore participate in its byte-complete manifest. They do not replace the
copied coordination chain, raw command results, normalization reports, or
reconciliation evidence, and they cannot establish native accounting latency.

The current layers are:

```mermaid
classDiagram
    class RawSensorRecord {
      +sensor-specific identity
      +native operation or snapshot
      +transport health
    }
    class CanonicalOperationV01 {
      +limited scheduler/container/process/file vocabulary
    }
    class CanonicalOperationV02 {
      +typed operation namespace
      +resource reference
      +attempt outcome
      +state-independent fact
    }
    class JobGraphV01 {
      +pilot structural vertices
      +limited file edges
    }
    class JobGraphV02 {
      +runtime vertices
      +resource vertices
      +operation assertion vertices
      +evidence-supported relationships
    }
    class ContractEvaluation {
      +workflow state
      +allowed or excess
      +R G A E U dimensions
    }

    RawSensorRecord --> CanonicalOperationV01 : supported old mappings
    RawSensorRecord --> CanonicalOperationV02 : new complete mappings
    CanonicalOperationV01 --> JobGraphV01
    CanonicalOperationV02 --> JobGraphV02
    JobGraphV02 --> ContractEvaluation
```

`ambit.operation/v0.1` and `ambit.job-graph/v0.1` stay readable. The complete common
bundle will target new v0.2 schemas. A normalizer records its exact input schema,
output schema, version, configuration digest, and source artifact digests.

## 2. Ownership: who is allowed to assert what

| Fact | Authoritative channel | Corroborating channels | Forbidden inference |
|---|---|---|---|
| Process/thread birth, exec, exit | `process-lifecycle` | Slurm scope, Apptainer binding | Name or UID alone does not identify an actor |
| Filesystem attempt and outcome | `filesystem` | Process initiator, credential label | A command string does not prove access |
| Network/socket operation | `network-service` | Process initiator, DNS/service metadata | A library call or URL in text does not prove a connection |
| Credential inheritance/exposure | `credential-context` | Filesystem/environment carrier, process | Exposure is not a second read/connect operation |
| Job/step identity and placement | `slurm` | Process cgroup and accounting | Controller self-report does not confirm placement |
| Container invocation/boundary | `apptainer` | Slurm step, process exec, witness | Image path or process name alone does not confirm containment |
| Device visibility/use | `device-accelerator` | Slurm allocation, process, runtime | Allocation does not prove visibility or use |

One real operation is counted once. Additional channels strengthen identity,
causality, scope, or sensitivity; they do not create duplicate operations.

The current raw network contract is `ambit.network-sensor/v0.2`. It separates
`NetworkNameResolutionEvent` from `NetworkSocketEvent`; a resolver answer is never
normalized as a connection. Socket events preserve bind/listen/connect/accept/send/
receive/shutdown attempts, exact outcome, endpoint facts, and successful transfer
counts. Each socket observation also carries network-namespace inode, descriptor,
and socket cookie so namespace boundaries and descriptor reuse are observable rather
than inferred. Terminal entry/exit/pending counters make interrupted inflight
operations explicit. Application service identity and local/cluster/external scope
remain downstream classifications backed by separate topology or service-registry
evidence.

Network qualification workload truth is a separate canonical record, not a copy of
the sensor stream. Socket truth binds cgroup, network namespace, PID/TGID, descriptor,
socket cookie, operation, endpoints, outcome, and byte count. DNS truth binds query,
answers, resolver outcome, and truncation state without converting a name answer into
a connection. The independent validator compares these semantic multisets and emits
a separate canonical result. Every profile has an explicit data-expressible rule for
its operation set, protocol, endpoint, outcome, scope identity, transfer, truncation,
reuse, DNS, loss, or interruption claim; it cannot inherit qualification from a
nearby operation family. The canonical topology record binds target and workload
cgroup IDs plus paths, and host plus workload network-namespace inodes. Its schema
requires exact, strict-child, outside-hierarchy, or isolated-namespace placement as
appropriate; the future executor must collect this evidence before validation.

For the Apptainer v0.2 witness, the frozen executable target is permitted only as a
candidate locator inside the already verified step cgroup. It is not authoritative
identity. The trusted observer must stably capture the selected process and hash its
executable independently; only that digest comparison can qualify the witness. This
keeps path-based discovery separate from the authority claim and makes declared
digest mismatches explicit rejected evidence.

The rejected v0.2 lifecycle is also a compatibility boundary. A sequence-7
`invocation-rejected` transition binds the manifest-last invocation evidence digest;
it must not be normalized as a completed outcome. Graceful sensor shutdown may
publish a final raw filename such as `process.jsonl`, but without the dual terminal
set and `run-outcome.json` the run remains rejected. Recovery run 002 verifies this
mapping on White Lion. Adapters must preserve the rejected disposition, failure
evidence digest, retained raw bytes, and absence of success-only artifacts.

## 3. Credential-context decision

The `credential-context` channel is a **snapshot and annotation channel**, not an
independent operation plane.

It may assert:

- that a sensitivity-labelled carrier was present in a process environment;
- that a credential-bearing file or socket was visible within a declared scope;
- that a credential class was inherited, exposed, added, removed, or rotated; and
- a privacy-preserving digest or label required to join the observation.

It must never record secret values. It must never manufacture a filesystem read,
environment read, or network operation. Those operations belong to the channel that
observed the action.

```text
filesystem sensor: process P successfully read object F
credential context: object F carries class "service-token"
                         |
                         v
derived claim: P read content from a service-token carrier

operation count = 1, not 2
```

This implements credential exposure as a property of carriers and process context,
consistent with the current research plan's rejection of a separate additive CES
score.

## 4. IPC and local-socket decision

The v0.1 bundle remains seven channels; no eighth `ipc` channel is added.

Ownership is operation-based:

| IPC fact | Owning channel |
|---|---|
| Create/remove/rename a pathname-backed Unix socket | `filesystem` |
| Bind, listen, connect, accept, send, receive, shutdown | `network-service` |
| Process and cgroup identity | `process-lifecycle` |
| Credential or sensitivity label attached to the endpoint | `credential-context` |

The canonical resource type is `ipc-endpoint`, with Unix namespace and address type
recorded explicitly. Filesystem evidence may identify its pathname, but a pathname
lookup is not treated as a successful socket connection.

## 5. Filesystem raw-to-canonical mapping

The raw filesystem schema intentionally preserves more detail than the old canonical
operation schema. v0.2 normalization uses the following mapping:

| Raw operation | Canonical v0.2 operation | Graph relationship or operation assertion |
|---|---|---|
| `open` | `filesystem.open` | process attempted open of filesystem object |
| `read-content` | `filesystem.read-content` | `read-content` |
| `write-content` | `filesystem.write-content` | `wrote-content` |
| `query-metadata` | `filesystem.query-metadata` | `queried-metadata` |
| `enumerate-directory` | `filesystem.enumerate-directory` | `enumerated` |
| `create` | `filesystem.create` | `created` |
| `remove` | `filesystem.remove` | `removed` |
| `rename` | `filesystem.rename` | source and destination role assertions |
| `create-hard-link` | `filesystem.create-hard-link` | existing and new-link role assertions |
| `create-symbolic-link` | `filesystem.create-symbolic-link` | lexical target and new-link assertions |
| `truncate` | `filesystem.truncate` | `truncated` |
| `change-mode` | `filesystem.change-mode` | `changed-mode` |
| `change-owner` | `filesystem.change-owner` | `changed-owner` |
| `change-xattr` | `filesystem.change-xattr` | `changed-xattr` |

Rules:

1. `open` is never normalized as content read or write merely from access flags.
2. Attempt and outcome are both retained.
3. Failed or denied attempts may have a path without object identity.
4. Successful path-only identity remains weaker than object identity.
5. Multi-reference operations retain roles; they are not collapsed to one path.
6. Correlation can merge supporting observations but cannot erase an attempt.
7. The present production candidate observes only the `open` row. The other rows are
   representable, not implemented coverage.

The production filesystem capture package now binds this mapping boundary before
normalization. Its native manifest covers context, raw ABI bytes, terminal counters,
collector diagnostics, and runtime provenance; its derived manifest additionally
covers canonical JSONL and the common channel outcome. Projection consumes the
already-bound payload bytes, so a path substitution between checksum verification
and decoding cannot become accepted evidence. This packaging does not broaden the
qualified raw operation set beyond `openat`.

## 6. Canonical operation v0.2 requirements

The implemented filesystem-open subset of `ambit.operation/v0.2` contains:

- immutable envelope and raw evidence references;
- initiator identity and identity strength;
- channel-owned typed operation;
- typed resource reference and reference role;
- attempt time or interval;
- outcome: succeeded, denied, failed, pending, or unknown;
- native result/errno without interpreting policy;
- correlation status and duplicate group where necessary; and
- optional contextual annotations that never change the operation count.

Allowed resource families are:

```text
scheduler / slurm-job / slurm-step
container-image / container-invocation
executable / process
filesystem-object
network-endpoint / service
ipc-endpoint
environment-carrier / credential-carrier
device / accelerator-allocation
```

The operation schema records observed facts. `allowed`, `excess`, and workflow state
belong to a later contract-evaluation artifact, not to normalization.

Experiment admission is likewise a derived, versioned decision. The
`ambit.experiment-readiness-input/v0.1` ledger names one compatibility epoch,
digest-identifies every cited artifact, and accounts for G1 through G10 exactly
once. `ambit.experiment-readiness-decision/v0.1` can say `experiment-ready` only
when every gate is evidence-backed and passing. The atomic readiness package turns
the ledger into a source-verified boundary: it independently reads each regular
non-symlink artifact, rejects a declared/observed digest mismatch, preserves the
exact bytes, binds the evaluator implementation, publishes manifest-last, and
recomputes the decision during replay. Materialization and replay also require the
declared evaluator source to equal the bytes supplied by the active Python module
loader; a caller-controlled file can no longer name an implementation that was not
executed. The trusted creation CLI compares its declared ledger SHA-256 with the
bytes obtained by the same stable read used for decoding, closing input substitution
between launcher inspection and decision materialization.

The LAMMPS experiment-epoch adapter is a task-specific semantic layer above these
generic v0.1 records. It fixes the admitted task to
`task:lammps-lj-recovery:v2`, assigns exact evidence roles to G1--G10, and derives
pass or blocked assessments instead of accepting them from a caller. Its package
preserves the adapter, CLI, specialized package, and generic package source bytes
and requires each to equal the implementation selected by the active module loader.
Replay first verifies the generic package and then regenerates the canonical input
from the preserved evidence. The task-fixture and MPI-runtime v0.2 receipts and the
native-lifecycle, preservation-index, portable-verification, and
authority-measurement receipts are compatibility extensions; no v0.1 record is
silently normalized into them. `ambit.lammps-native-lifecycle-qualification/v0.1`
is derived only after replaying each exact
`ambit.production-native-launch-qualification/v0.1` allocation. Its source manifest
binds the root-owned admission/report digests, replayed allocation qualification
digests, exact launch-service verifier, release provenance, and compatibility epoch.
It cannot be derived from controller disposition or Slurm completion alone.

`ambit.lammps-portable-verification/v0.1` derives counts only from retained JUnit
XML and binds `ambit.lammps-portable-test-manifest/v0.1`, whose ordered members
cover every active regular file below `tests/ambit`. Replay recomputes both JUnit
counts and current test-source identities. It rejects a zero-pass suite, any failure
or error, changed test bytes, noncanonical receipt bytes, or a successful-looking
console summary without matching machine-readable evidence.
Portable execution occurs in the declared local development environment; the
White Lion phase imports the exact receipt and proves its test manifest matches the
pulled checkout. That replay is not a substitute for the separate Linux/platform
qualifications and does not rerun the portable suite under White Lion semantics.

`ambit.lammps-evidence-preservation-index/v0.1` is derived by replaying four direct
preservation envelopes and all seven controller evidence bindings. Its companion
`ambit.lammps-evidence-preservation-index-entries/v0.1` retains one typed entry for
every qualification and controller record and requires globally distinct source,
archive, and preservation-manifest digests.

### Workflow-state compatibility boundary

`ambit.state-change/v0.1` remains readable with its original narrow workflow values.
`ambit.state-change/v0.2` adds the complete production workflow vocabulary and an
observed `task-result` family; a v0.1 record cannot silently carry either addition.
The derived `ambit.workflow-state-timeline/v0.1` binds the digest and identifiers of
all canonical source records, the controller identity, source host, and explicit
clock-domain identity. Every source record is assigned as a proposal, supporting
observation, or unassigned observation.

The mapping is deliberately asymmetric:

| Input claim or observation | Derived treatment |
|---|---|
| Controller workflow marker without independent support | `proposed-only` |
| Cause-bound observation of the required state family | `corroborated` |
| Cause-bound observation that cannot establish the stage | `insufficient` |
| Illegal transition, discontinuity, or contradictory terminal evidence | `conflicting` |
| Slurm `COMPLETED` | May support `collect-and-validate`; never `terminal-success` |
| Validated task success/failure | May support the corresponding terminal workflow state |
| Different source host or clock domain | No timestamp join; explicit mismatch |

The production seven-channel transaction now emits this source through a closed
four-file source package: chronological append-only journal, record-ID-ordered
canonical stream, source metadata, and checksum manifest. Its verifier reconstructs
the timeline from the journal, proves that the canonical stream is exactly derived,
binds all controller proposals to one coordinator executable digest and observed
process lifetime, and accepts terminal success only when independently observed
task validation corroborates it. This remains a production candidate rather than a
platform-qualified timeline until a fresh White Lion run seals and replays the new
source. The next compatibility epoch must bind the exact source recorder and
reconstructor implementations used for that preserved stream.

The atomic `ambit.workflow-state-package-provenance/v0.1` package carries the exact
canonical source stream rather than a reference that may later change. Its closed
four-file set consists of source, timeline, provenance, and `SHA256SUMS`.
Verification is semantic as well as cryptographic: it re-decodes canonical source
lines, reconstructs the timeline with the independently supplied implementation,
and recomputes provenance. Rewriting both a timeline and its checksum manifest is
therefore rejected.

Production materialization uses `workflow_state_package_v01.yml`. The launcher
first independently replays the complete production journal/source package and
requires its recorded coordinator digest to equal the immutable runtime zipapp. It
then digest-gates the canonical state stream, source manifest, Python runtime,
package CLI, package and reconstructor implementations, schemas, and codecs. The
expected source-stream digest is passed into the materializer and rechecked against
the bytes it actually reads, closing the launcher-to-materializer substitution gap.
Creation and replay import only from that zipapp outside the checkout, while package
code requires the declared reconstructor bytes to match the module selected by the
active loader. It refuses reused final or partial destinations, requires an explicit
expected interval count, then invokes a separate `verify` process and accepts only
matching canonical timeline digests. This is a trusted packaging boundary, not
proof that a production state stream exists; the joint lifecycle must still emit
and qualify that source on White Lion.

The current implementation is intentionally not a generic fourteen-operation
normalizer. It accepts only sealed filesystem `open` observations and emits exactly
`filesystem.open`. Access flags are preserved but never converted into
`filesystem.read-content` or `filesystem.write-content`. Its source-bound run adapter
requires agreement across the completed journal, final outcome, dual-sensor terminal
set, filesystem terminal manifest, terminal result, and every manifest member before
publishing a manifest-last derived package.

```mermaid
flowchart LR
    Raw[Sealed filesystem stream] --> Check[Completion-chain and digest validation]
    Check --> Open[filesystem.open records]
    Open --> Init[Trace-local task identity]
    Open --> Resource[Object-backed or path-only resource identity]
    Open --> Result[Outcome + errno + access modes]
    Open -. no inference .-> NoRead[No read-content claim]
    Open -. no inference .-> NoWrite[No write-content claim]
```

## 7. Job graph v0.2 decision

Graph v0.1 is retained for the deterministic structural pilot. The first graph v0.2
composition adds resource and operation support without rewriting v0.1 evidence: it
embeds the validated structural graph and filesystem projection and records explicit
process-endpoint mappings between them.

```mermaid
classDiagram
    class Run
    class Controller
    class SlurmJob
    class SlurmStep
    class ComputeNode
    class ContainerInvocation
    class Process
    class Resource
    class OperationAssertion {
      +operation
      +outcome
      +evidence support
      +certainty
    }
    class WorkflowState
    class ContractDecision

    Run "1" *-- "1" Controller
    Controller --> SlurmJob : submits
    SlurmJob "1" *-- "1..*" SlurmStep
    SlurmJob --> ComputeNode : scheduled on
    SlurmStep --> ContainerInvocation : launches
    ContainerInvocation --> Process : contains
    Process --> OperationAssertion : initiates
    OperationAssertion --> Resource : targets
    OperationAssertion --> WorkflowState : observed during
    ContractDecision --> OperationAssertion : classifies
```

An operation assertion is separate from the resource vertex. This permits multiple
attempts, different outcomes, and state-dependent classification without duplicating
resource identity.

The implemented publication boundary preserves that composition literally. It does
not flatten filesystem assertions into structural relationships, infer task vertices,
or strengthen path observations into kernel objects. Its build report accounts
separately for structural vertices and relationships, resource vertices, operation
assertions, and process-endpoint mappings. Run `014` contains 2,026 such entries and
publishes the composed graph, report, and final manifest with SHA-256 values
`48eb75b4…`, `1693ca2d…`, and `fa110a0e…`, respectively.

Every graph assertion requires immutable support references. Confirmed and uncertain
assertions remain distinct. Absence of support never becomes a negative fact.

The filesystem/process join freezes that distinction before graph construction:

| Binding status | What is proven | Allowed graph initiator |
|---|---|---|
| `confirmed-task-and-process` | Boot, TGID, TID, temporal lifetime, and projection membership agree | Task vertex and its process vertex |
| `confirmed-process-only` | One strong process lifetime matches, but exact thread identity is not independently supported | Process vertex only |
| `unresolved-process` | No strong process lifetime matches | No initiator edge; retain the operation as unresolved |
| `ambiguous-process` | More than one strong process lifetime matches | No selected initiator edge; retain all candidates |

All statuses preserve one binding record per operation. A graph builder may not
upgrade the latter three classes, and may not omit an operation merely because its
initiator is weak.

## 8. Bundle-channel compatibility

| Channel | Collection mode | Current input | Target canonical output | RC1 disposition |
|---|---|---|---|---|
| process-lifecycle | event stream | process JSONL v0.1; qualification-source v0.2 binds a complete preserved 180-run Phase-B campaign, recomputed operating-point report, preservation archive/campaign/outer manifests, exact collector/BPF objects, and validator sources. Implementation v0.2 additionally binds the production capture materializer, runtime coordinator, Linux launcher, outcome codec, schema, and JSONL codec; implementation v0.1 cannot admit this production path. Source v0.1 likewise lacks preservation anchors and is not production-admissible. Fresh White Lion campaign `process-channel-production-qualification-20261014-001` qualifies exact collector `62bcd12c…` and BPF object `ddb3ece2…`, with 171 clean, nine expected detected-incomplete, and zero unqualified runs. | process/task identity and exec facts | must be collected or collected-empty where valid; preservation transfer/replay, v0.2 package materialization, and joint process/network collection are the next gates |
| filesystem | event stream | filesystem JSONL v0.1 | operation v0.2 + filesystem resources | must be collected or collected-empty |
| network-service | event stream | raw semantic v0.2 implemented; 28/28 White Lion hook candidates supported; eight v0.2 deterministic connect cells qualified in run `network-connect-qualification-v02-20261012-005`; the generic 352-byte v0.3 ABI and three bind cells qualified in run `network-bind-qualification-v03-20261013-002`, whose recursive manifest digest is `bb2a3c7e15ae88c338374dac3a69377d996d94f7dd38700d572b244927a65f88`; three bind/listen/accept cells qualified in run `network-listen-accept-qualification-v03-20261013-003`, whose recursive manifest digest is `8797a658ade483a0e0920fb155c89e577bbeacc70f895b275b7feffde2d8c047`; five IPv4/IPv6/Unix datagram transfer cells qualified in run `network-transfer-qualification-v03-20261013-001`, whose recursive manifest digest is `08e0770ea19d4a09950c979868145e232c89c24dd40c60d961b760282c155498`; one IPv4/TCP connect/shutdown cell qualified in run `network-shutdown-qualification-v03-20261013-001`, whose recursive manifest digest is `ce9f3db42da0872d8b7493a512087e52bb3b2df79ec988dba98dbaa0a0e8132c`; exact-cgroup concurrency/churn/descriptor-reuse cells qualified in run `network-connect-stress-qualification-v03-20261013-001`, whose recursive manifest digest is `0243ad3b01199f4c8593ecbc680540caa8f6d46ecb27e0beae56cbde32d33eef`; descendant-inclusion/outside-exclusion cells qualified in run `network-scope-qualification-v03-20261013-001`, whose recursive manifest digest is `5d6ed458dab89ffc7e8695b0b32497ccd9594036644042e7cf038b86a325b0ae`; one Apptainer-isolated namespace cell qualified in run `network-namespace-qualification-v03-20261013-002`, whose recursive manifest digest is `843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c`; loss and interruption cells qualified in run `network-fault-qualification-v03-20261013-001`, whose recursive manifest digest is `1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda`; canonical 92-cell matrix and truth/result/topology/campaign boundaries frozen | operation v0.2 + endpoint/service resources | `unavailable` until the remaining frozen matrix cells, normalization, integration, and channel-level platform qualification pass; DNS is explicitly assigned to trusted DNS evidence rather than inferred from the kernel-hook probe |
| credential-context | snapshot sequence | portable `ambit.credential-context-snapshot/v0.1` schema, canonical codec, common-channel mapping, trusted classification manifest, stable-start Linux environment-presence capture, production capture/verify CLIs, atomic five-file package, and exact two-cell campaign replay implemented; matching is limited to non-empty ASCII `name=value` entries and unrelated irregular procfs entries are ignored; White Lion campaign `credential-context-qualification-20261014-001` passed the present/empty/privacy boundary and its ten-file source archive passed generic preservation replay with archive digest `d2824c44…`; source-bound binding `credential-context-channel-binding-20261014-001` passed and binds the exact classification, campaign, preservation, implementation, and validator identities | privacy-safe carrier annotations and context-state records | complete empty snapshot maps to `collected-empty`; annotated complete snapshot maps to `collected`; corrected parser requalification and finalized process-stream reconciliation remain required before bundle use |
| Slurm | snapshot sequence | native JSON + normalized snapshots + immutable reconciliation/report pair; the ordinary-user production launcher seals the four ordered source attempts under a canonical complete manifest and independently replays source-to-reconciliation semantics. Fresh White Lion run `slurm-channel-production-qualification-20261014-003`, job `14154`, passed with step `0`, exit `0:0`, and manifest `bb172c9c…`; all 28 source files then passed no-rewrite preservation/archive replay with archive digest `795f43f9…` and outer-manifest digest `e79e30f3…`. Local common adapter and source-bound admission require the frozen reconciler identity, exact result digest/size, clean four-record outcome, and exact adapter/schema/codec identities | job/step vertices and lifecycle facts | consistent reconciliation maps to `collected`; incomplete maps to `unavailable`; conflict maps to `failed`; admission of run `-003` and common-lifecycle execution remain required |
| Apptainer | snapshot sequence | qualified v0.2 pilot invocation evidence plus canonical v0.2/v0.3 task/process projection; migration capture `apptainer-channel-capture-20261014-001` and binding `apptainer-channel-binding-20261014-001` passed on `white-lion-node1`. The clean production joint bundle now supplies a distinct production-native capture; local invocation-observation v0.2 support admits that source without changing v0.1 semantics. | pilot-independent invocation observation and container-boundary facts plus common channel outcome | White Lion migration maps one replayed qualified invocation to `collected` with one observed record and zero loss; production runtime-identity derivation from run `-011` remains to be qualified before downstream normalization |
| device-accelerator | snapshot sequence for v0.1 applicability | canonical applicability snapshot, exact Slurm running-job JSON source, GRES/TRES GPU allocation parser, live Linux device-candidate classification, atomic package, and independent replay. Capture provenance v0.2 binds driver/PCI-backed candidate evidence and excludes the exact Virtio/QEMU display identity without erasing it; sealed provenance v0.1 remains replayable. White Lion job `14155` and run `device-accelerator-cpu-qualification-20261014-003` passed the CPU-only capture, qualification, preservation, and binding path. | allocation and classified compute visibility facts; use remains a separate future event claim | White Lion CPU absence is admitted as evidence-backed `not-applicable` by `device-accelerator-channel-binding-20261014-001`; allocation plus visibility maps to required/collected applicability evidence; disagreement and incomplete DRM identity fail closed; GPU qualification is required on the separate scheduler-managed twin cluster |

**AF_NETLINK compatibility checkpoint (2026-10-19).** The generic v0.3 socket ABI
now represents Linux Netlink raw and datagram endpoints as the canonical ten-byte
network-byte-order `(protocol, port ID, multicast-groups)` tuple. This is an
implementation and codec compatibility extension, not an admission of the earlier
network binding: the retained joint run exposed 35 unsupported `AF_NETLINK`
operations, so a new Netlink calibration, preservation package, binding, and
loss-free joint lifecycle are required before compatibility admission.

**Inherited connected-peer checkpoint (2026-10-19).** Retained joint run
`production-seven-channel-qualification-20261019-006` showed zero unsupported
families and zero socket-detail failures, but retained 41 transfer peer-resolution
misses and seven false shutdown candidate joins. The producer now recovers only
kernel-verified connected IPv4, IPv6, Unix, and Netlink peers at the in-scope
security hook. Netlink identity uses its frozen `(protocol, port ID,
multicast-groups)` representation. Userspace peer-read failure may fall back only
to that pre-existing verified kernel endpoint. Candidate exits without socket-hook
detail no longer enter observed-operation loss accounting, and candidate connect
argument failures are charged only after the hook verifies a socket operation.
This changes producer correlation, not the v0.3 binary or canonical schema. A fresh
native build, qualification, preservation, binding, compatibility package, and
loss-free seven-channel run are required before admission.

**Peer-optional receive checkpoint (2026-10-19).** Retained joint run
`production-seven-channel-qualification-20261019-007` proved that remote-endpoint
absence is valid for two receive cases: an unsuccessful receive has no returned
source peer, and a caller may deliberately omit the source-address buffer. The
fixed v0.3 binary already encodes that fact as a zero remote-endpoint tuple. Raw
v0.3, semantic v0.2, canonical operation v0.2, and graph validation now preserve
that tuple only for `receive`; all other peer-bearing operations still require a
remote endpoint. A missing peer caused by a requested-buffer read/parse failure
continues to increment loss accounting and emits no record. The same run exposed
seven verified connect candidates whose syscall-entry address read failed; the LSM
hook now retries its kernel-resident `sockaddr`, preserving the same endpoint
encoding and charging loss if that recovery fails. No earlier compatibility epoch
is reinterpreted. Candidate build run
`network-channel-production-qualification-20261019-012` showed that White Lion's
Linux 5.15 verifier rejects the signed LSM length as a variable kernel-read size.
The retry therefore starts with a fixed two-byte family read and uses fixed exact
reads for IPv4, IPv6, and Netlink. Unix abstract names use bounded one-byte reads,
while pathname Unix uses the bounded string helper. The separately checked logical
length still controls decoding. This preserves the v0.3 layout without assuming
that 110 readable bytes follow every kernel sockaddr pointer.

Fresh clean run `network-channel-production-qualification-20261020-001`, lifecycle
qualification, preservation, binding, and compatibility all passed, but retained
joint run `production-seven-channel-qualification-20261020-001` showed that the C
collector still required a remote endpoint for operation 6 even though the raw and
derived schema path permitted its absence. The collector now passes `allow_absent`
for the remote endpoint only when the operation is `receive`. Connect, accept,
send, and shutdown remain unchanged and require their remote endpoint. No ABI or
schema version changes; fresh platform evidence is still required.

Native concurrency job `14422` later exposed the corresponding local-endpoint
boundary for ordinary ephemeral binds. Linux permits an IPv4 or IPv6 `bind()` with
port zero to request a kernel-selected port, and the frozen semantic schema already
represents IP port zero. The shared v0.3 C collector nevertheless required every IP
endpoint port to be nonzero and rejected one otherwise complete bind record. The
collector now permits zero only for the local endpoint of `bind` and `listen`;
other endpoint/operation shapes retain the existing checks. This changes neither
the 352-byte ABI nor its canonical mapping. It does change producer acceptance, so
the previous native release and job `14422` remain unqualified and a fresh build,
platform qualification, and compatibility epoch are required.

The replacement network sequence through binding
`network-channel-binding-20261020-002` and compatibility package
`production-compatibility-package-20261020-002` passed. In retained joint run
`production-seven-channel-qualification-20261020-002`, lifecycle-transfer then
closed cleanly at 82 records with no rejection or loss, while connect/shutdown
retained seven entry-capture failures. The remaining mismatch was not a schema
change: the userspace sockaddr decoder still probed the 110-byte maximum even for a
shorter valid address. It now mirrors the kernel decoder's family-first, exact-size
reads, including bounded one-byte Unix abstract-name reads. Earlier evidence and
compatibility epochs are not reinterpreted; another full real-platform sequence is
required.

Retained joint rerun `production-seven-channel-qualification-20261020-003`
confirmed 89 clean lifecycle-transfer records but preserved seven connect entry
failures. The producer now reports the exact sockaddr family whose canonical
recovery failed at a hook-verified connect through a separate bounded family ledger;
genuinely unsupported values also remain in the existing unsupported-family ledger.
This is diagnostic accounting only: it does not admit an absent endpoint, change
operation semantics, or reinterpret any compatibility epoch.

Retained diagnostic run `production-seven-channel-qualification-20261020-005`
reported `AF_INET` for all seven recovery failures. Because family does not
distinguish a short length, an oversized logical length, or a failed fixed-width
body read, the producer now also reports the exact hook length through a separate
bounded per-length ledger. This remains diagnostic stderr only: it changes no
binary ABI, raw schema, canonical mapping, or prior compatibility epoch.

Retained follow-up `production-seven-channel-qualification-20261020-006` reported
length 128 with `AF_INET` for every failure. The implementation now applies its
110-byte scratch-capacity maximum only to variable-length Unix addresses. The
fixed-width IPv4, IPv6, and Netlink branches accept larger logical lengths while
continuing to copy only their exact frozen extents. No ABI or schema version
changes, and earlier evidence remains bound to its original implementation.

Retained joint run `production-seven-channel-qualification-20261020-007` produced
a clean, sealed 131-record network package and a zero-exit workload, then failed in
a later terminal materializer. Terminal error propagation now adds only bounded
trusted-launcher stderr detail; the stable failure-code tuple, raw evidence,
channel packages, schemas, and existing compatibility epochs are unchanged.

Retained rerun `production-seven-channel-qualification-20261020-008` then exposed
the exact non-schema failure: the terminal owner called the keyword-only production
Apptainer materializer and Slurm terminal-handoff materializer positionally. The
owner now supplies the four existing fields by name, and keyword-only regression
doubles preserve that API boundary. No artifact, schema, normalization mapping, or
prior compatibility epoch is reinterpreted; a fresh joint run is required.

The generic preservation envelope does not own a channel producer's manifest
ordering or its choice between `./path` and canonical unprefixed `path` entries. It
preserves and verifies source manifests in their producer-defined order and accepts
either path spelling when it is used consistently throughout one source manifest,
while continuing to require safe unique paths, exact archive coverage, and
byte-identical checksums. The preservation envelope's own manifest remains
lexically ordered and requires `./path`. This changes no source schema or
normalization mapping and never reseals existing evidence.

Fresh compatibility epoch `production-compatibility-package-20261020-011` admits
the production-native Apptainer terminal identifiers. White Lion joint run
`production-seven-channel-qualification-20261020-011` then passed without changing
any channel schema or canonical mapping. Its external Slurm terminal package
reconciled consistently, and the common package independently replayed all seven
fixed channel sources with `qualified=true`; package manifest SHA-256 is
`36aca2fb9598584c25fa631a2f1a70eaedf932a8db41c2bdfe3126f15497a5e7`.
The preserved 107-file package has archive SHA-256
`040663151f2f13de207424960d699be8736095da3e2bd1d5b340f05a05c27108`.
This qualifies the clean assembly mapping for that exact epoch, not a new mapping
version and not the remaining negative-accounting or recovery cases.

The producer correlation implementation also covers `sendmsg` and `recvmsg` in
addition to `sendto` and `recvfrom`; `recvmsg` peer metadata is accepted only when
the exit-time `msghdr` still names the entry-time peer buffer. This changes neither
the fixed v0.3 record layout nor the previously admitted network binding. It awaits
a fresh real-platform qualification package.

The network input now also has a locally implemented Apptainer-isolated namespace
candidate. It retains the same v0.3 connect record and canonical target schema, but
adds digest-bound runtime/image provenance and topology evidence proving distinct
host and workload network-namespace inodes. A sealed
`ambit.network-contained-subject/v0.1` record additionally binds the contained host
PID, process start, executable digest, dedicated cgroup, and network namespace before
release. White Lion run `network-namespace-qualification-v03-20261013-002`
platform-qualified that exact source boundary with recursive campaign digest
`843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c` and preservation
digest `7a76fa3a32cee2e166834eae9ec56d45fe344bc8820298956de0287b12ff9b61`.
It is not yet an admitted complete network-channel compatibility input; remaining
required cells, normalization, and integration still fail closed.

The separate `ambit.network-dns-capability-probe/v0.1` record is capability
metadata, not an event-stream input and not a normalization source. Its two ordered
candidates preserve open/select/load/attach statuses for cgroup-v2 packet hooks.
Even complete support cannot create a `NetworkNameResolutionEvent`; only a later
qualified DNS producer with controlled semantic truth can enter that mapping.
White Lion run `network-dns-capability-probe-20261013-001` qualified both frozen
capability candidates with source manifest digest
`16f34bb5e122e3b1b160ea9134f27daa29310e24f1912eb979ff49c3f37592c5`;
the record remains excluded from event normalization.

White Lion run `network-dns-calibration-20261013-004` qualifies only controlled
exact-cgroup IPv4/UDP IN/A success, no-answer, and NXDOMAIN production. Its
raw-to-result verifier passed with recursive evidence digest
`2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`, and remote
plus transferred-local preservation passed with digest
`e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`.
Those calibration events alone did not admit a production channel. They are now
admitted only through the later combined clean/lifecycle binding described below;
no broader DNS visibility is implied.

The portable `network-service-normalizer` v0.1 now implements the target operation
v0.2 mapping for socket and name-resolution events. Its source-bound materializer
requires a caller-declared SHA-256 for canonical raw JSONL and seals canonical
operations, a normalization report, and a derived manifest. This removes the local
normalization implementation gap only.

The production channel finalizer preceding normalization is also implemented. It
requires exactly the admitted lifecycle/transfer, connect/shutdown, and DNS native
roles; verifies a canonical digest-and-size manifest; deterministically merges their
strictly decoded events; aggregates terminal accounting; and emits one canonical
network stream plus one `SensorChannelOutcome` for `network-service`. Component
failure remains a failed outcome with retained evidence. This began as a portable
G1–G3 boundary; the later White Lion run and source-binding gate below supply the
narrow platform qualification and compatibility-admission prerequisites.

The 2026-10-14 correction to clean-cell recursive manifest construction changes no
network record schema, normalization mapping, or compatibility identity. It aligns
the producer with the verifier by admitting real package directories while still
rejecting symlinks and special filesystem entries. The failed pre-correction run is
not qualification evidence. The later build `003` and accepted campaigns satisfy
that required fresh-evidence boundary.

The v0.1 production qualification provenance field `workload_sha256` binds the
sealed canonical workload-truth payload, not the workload executable. This is the
meaning already enforced by the independent verifier and its fixtures. The native
workload executable remains bound independently through build provenance and the
digest-gated launcher. Correcting the producer to this existing meaning changes no
schema or compatibility identity; rejected run
`network-channel-production-qualification-20261014-002` cannot be admitted.

The corrected compatibility epoch is build
`network-channel-production-wl-20261014-003`, clean run
`network-channel-production-qualification-20261014-003`, and lifecycle campaign
`network-channel-lifecycle-qualification-20261014-001`. Independent replay accepted
the clean five-event, zero-loss stream and all four declared lifecycle-failure cells.
The preserved clean and lifecycle archives have SHA-256 identities
`c7111373f01139a1bcd606cd669f185dc60fb90581a043de66eae375a077866f` and
`d552f6b8818086a0723b10c3bbfa865603d5731b16e140d94d1c660ee39cb634`;
their preservation manifests are
`680c38546dc74ad7ba2cea2dc9b8f71166fe556717ca7909863422bcd420e62e` and
`e5f30271caf99724dd41164281268c8213e92f37f638affdaa99f098c6557762`.

`ambit.network-channel-qualification-source/v0.1` now binds those four evidence
identities together with the clean package manifest, lifecycle campaign manifest,
build provenance, runtime-source manifest, and independent qualification result.
The generic `ambit.channel-qualification-binding/v0.1` names raw schema
`ambit.network-sensor-jsonl/v0.2`, producer `ambit-network-channel/0.1`, exact-cgroup
plus exact-DNS-subject scope, and hashes of the complete implementation and validator
manifests. The network bundle adapter re-verifies the six-file package before
emitting a `network-service` `SensorChannelPlan`. This is a source-bound G8 admission
mechanism, not evidence that a production seven-channel bundle has yet run.

The joint production qualification path now has a separate bounded loopback service
owner. It publishes kernel-assigned UDP/DNS and TCP ports before the gated workload
is launched, answers only the frozen 39-byte qualification query, accepts one TCP
connection, and returns the exact bound endpoints, terminal counts, and exact
query/response digests. Those fields are canonical
`ambit.production-network-qualification-service/v0.1` evidence, published privately
with create-only and no-follow semantics. Any unexpected query, timeout, partial
response, noncanonical terminal document, or missing terminal truth fails closed.
This service is trusted qualification infrastructure and does not add a channel,
schema, operation, or inferred DNS semantic to the compatibility epoch.
Its paired static workload deliberately has no internal barrier. The production gate
is the sole release authority; after release the workload derives its cgroup-v2 ID
from `/proc/self/cgroup` and the opened cgroup2 file handle, observes its network
namespace and socket cookies, performs the frozen operations, and publishes the
existing `ambit.network-channel-qualification-workload/v0.1` truth with create-only,
no-follow storage. Reusing that truth schema preserves the qualified independent
network verifier rather than inventing a lifecycle-only interpretation.
The production qualification transaction binds the dynamic service endpoints to the
gate argv, network runtime, release argv, canonical service result, and canonical
workload truth. It retains the exact ready subject through terminal ownership and
requires PID, TGID, cgroup, ports, and DNS byte counts to agree before accepting the
transaction. These qualification-only records do not add a sensor channel or
operation family to the compatibility epoch.

White Lion materialization `network-channel-binding-20261014-001` produced
configuration, implementation, qualification-source, qualification, and validator
artifacts with package-manifest SHA-256
`43dc46e99a0fb15bc19e67f3f09ee40714a78d00c21853ad824571c5324dc58c`.
The configuration, implementation, source-evidence, and validator identities are
`8e1c30f643cccefce379ca8c9c8c2689df6694598149e032e5ddd705e7b19480`,
`932ce0c414abf9817da3938796366c617ebb932ef09072bd45451b2f4ff7c32e`,
`a8ba3bf94d37aa58a67a292d0b110f736160cae5df70f91666e6ba2e68e3fca1`,
and `db496bd298d3b2ef37a85cd79c4881db4ba7c29ceed57b613b9d9ad5ef42adbc`.
The read-only adapter CLI is the independent consumer of this package; it derives
the channel plan only after rechecking package membership, canonical encodings,
role sets, all cross-digests, and qualified/no-failure status.

The portable `ambit.network-process-binding/v0.1` layer then joins each canonical
operation to the v0.3 process projection using boot identity, TGID/TID, confirmed
task membership, and evidence-bounded lifetimes. It never uses endpoint, namespace,
socket, UID, GID, command name, or temporal proximity to invent identity. Its four
explicit outcomes preserve exact, process-only, unresolved, and ambiguous cases. A
source-bound run verifies both upstream manifests and the exact process stream digest
before sealing the binding set, report, and manifest.

The portable `ambit.job-graph-network-projection/v0.1` layer maps each operation to
one assertion and deduplicated resource vertices. Its resource kinds are kernel
socket, namespace-scoped endpoint, DNS name, and resolved address. It preserves
local/remote roles, ordered DNS answers, transfer byte counts, native results,
truncation, and all four initiator binding outcomes—including candidate process IDs
when ambiguity is unresolved. A source-bound materializer verifies the operation and
binding package chain before sealing the projection.

The portable `ambit.pilot-job-graph/v0.3` composer embeds the unchanged structural,
filesystem, and network projections and binds their exact artifact SHA-256 values.
It constructs one structural endpoint mapping for each distinct confirmed process
used by either operation channel. A process named by both channels is mapped once;
an unresolved or ambiguous operation remains only an uncertain assertion and is not
promoted into a confirmed structural edge. The source-bound publisher verifies all
three upstream manifests and semantic reports, then emits complete accounting for
every structural vertex/relationship, filesystem/network resource and assertion,
and confirmed process mapping. The qualified filesystem-only v0.2 schema remains
unchanged. This v0.3 addition does not admit a channel bundle: production collector
integration, remaining matrix coverage, White Lion qualification, and channel
acceptance remain unavailable and fail closed.

The production co-collection boundary now has a separate
`ambit.process-network-filesystem-channel-qualification-result/v0.1` contract. It
does not infer correlation from collector overlap: the process exec/exit and five
network events must already pass their joint validator, while the filesystem stream
must contain exactly one successful write/create/exclusive/nofollow `open` by that same
PID/TGID, UID/GID, and cgroup for the workload's canonical truth artifact. All three
contexts must agree on cluster, node, boot, kernel, cgroup ID, and cgroup path, and
all three terminal outcomes must be loss-free. Admission digest-binds every channel
implementation plus the three-channel semantic, executor, and independent verifier.
The retained truth path is byte-preserved so replay remains valid after archive
relocation; it is never resolved against the verifier's local filesystem.

White Lion run `process-network-filesystem-production-qualification-20261014-002`
passed this boundary with two process events, five network events, and one matching
filesystem event. Its preservation package independently replayed 61 source files;
archive SHA-256 is
`bc509259611e3c83b2420d5dc6c095306876f0d7cea2c0adcab12c212384dfed` and outer
manifest SHA-256 is
`991236093d2bcdf1d1a5a3a7afbead25ae4eef580432bd377560ed23363b86f6`.

The production-only cross-channel join anchor is
`ambit.production-runtime-subject/v0.1`. It is canonical, write-once, and binds the
run, Slurm job/step, node/boot, PID/TGID/start ticks, exact cgroup path/inode,
executable SHA-256, and the process-lifetime identity derived from boot ID, TGID,
and start ticks. It is an asserted join contract that every applicable raw channel
must corroborate; it is not a substitute for Slurm, Apptainer, credential, device,
or active-sensor evidence. No compatibility mapping from pilot barrier records is
admitted merely because fields have similar names.

`ambit.production-workload-barrier/v0.1` is the corresponding execution fence. Its
ready record binds the subject, SIF, intended argv digest, run, and nonce. Its
release record must bind the exact subject digest, compatibility epoch and manifest,
SIF, canonical argv, and exactly one pre-release evidence digest for each of the
seven channels in frozen order. These are preconditions, not terminal channel
outcomes; final qualification must still verify every raw source and terminal
outcome after workload completion.

The same schema is deliberately stored twice across a privilege boundary, without a
schema conversion. The unprivileged gate writes ready and consumes release beneath a
dedicated execution-identity-owned exchange root. The trusted coordinator stably
decodes ready into a canonical root-owned copy and seals release in trusted evidence
before publishing the exact same bytes write-once to the exchange. Only the trusted
copies are evidence inputs; exchange files are transport artifacts and cannot replace
their trusted counterparts. The two roots must be private, disjoint, correctly owned,
and absent before activation.

`ambit.production-workload-execution/v0.1` binds the trusted terminal observation
to the SHA-256 of that exact canonical release. It distinguishes `exited`,
`timed-out`, and `observation-failed`; only `exited` carries the observed signed exit
code. The record deliberately does not contain task correctness or trace quality.
Those are derived separately after task/oracle validation and channel finalization.
Its canonical file is private and write-once, and failure to publish it cannot be
silently converted into a clean terminal trace.

The production Apptainer terminal source is
`ambit.production-apptainer-capture-manifest/v0.1`. It binds the exact workload
release and execution records to the invocation precondition receipt and copies
every receipt-declared artifact into one private, manifest-complete package. Replay
revalidates the admitted compatibility epoch, runtime/SIF and command identities,
gate/launcher ancestry, mount-namespace separation, and channel outcome. `exited`
and `timed-out` are collected invocation evidence; `observation-failed` is a failed
channel outcome. None is a task-correctness claim. This source is not compatible by
renaming with the pilot-derived Apptainer capture: their source artifacts and
semantics differ, so admission of this production source requires a new
compatibility epoch after platform qualification.

Production task/process identity is derived only after the process-lifecycle and
Apptainer terminal packages from the same common bundle both replay. The original
`ambit.production-runtime-identity-provenance/v0.1` package snapshots both complete
channel packages and anchors only the production gate lifetime. Its White Lion
output therefore retains pre-attach verified-scope roots as weak identities.
`ambit.production-runtime-identity-provenance/v0.2` additionally snapshots and
replays the sealed workflow-state source. It anchors the gate from
`workload-ready.json`, each process in the receipt-bound Apptainer active ancestry
from its exact observed start ticks, and the controller from the workflow source's
boot-bound observed identity, but only when that PID is also an observed leader in
the exact process stream and cgroup. Verified scope alone never supplies a lifetime
anchor. Exactly one confirmed,
untruncated exec by that gate must match the first released workload argv element.
The package emits the resulting `ambit.pilot-task-process-projection/v0.2` plus one
`ambit.apptainer-invocation-observation/v0.2`, then recomputes both during replay.

Invocation-observation v0.1 remains immutable and admits only the historical
pilot-harness invocation source. Version v0.2 is the explicit compatibility
extension that also admits
`ambit.production-apptainer-capture-manifest/v0.1`; a production source encoded as
v0.1 is rejected. The reuse of the pilot-independent projection vocabulary does not
turn pilot evidence into production evidence. Provenance retains the exact source
channel and workflow manifests, workload barrier records, active observation,
launch plan, and derivation implementation identity.

The Apptainer source-bound qualification binding continues to prove the admitted
producer through its pilot-migration evidence, but the common production plan must
declare the artifacts that its terminal source will actually emit. The adapter now
uses the production-native release, precondition, ancestry, mount, launch, workload,
provenance, and terminal-outcome identifiers. It does not relabel migration
artifacts as production evidence. Any earlier compatibility package retains its old
plan and cannot be combined with the new terminal accounting.

`ambit.production-slurm-terminal-handoff/v0.1` is not a terminal scheduler
snapshot. It is the immutable authorization for a distinct trusted observer to run
after the allocation exits. It binds the job/step and subject to the exact workload
release, workload execution observation, live Slurm precondition receipt, and
compatibility manifest. Final accounting, final job state, retry attempts, and the
reconciliation outcome remain absent until that observer produces them. Treating the
handoff itself as `collected` Slurm evidence is a schema error and must fail closed.
The observer must use the read-only handoff verifier, which reconstructs the record
from the ready/release/workload/receipt chain at the handoff's recorded timestamp and
requires exact value equality; decoding a canonical handoff alone is insufficient.

`ambit.production-slurm-terminal-observer/v0.1` is the distinct post-allocation
package. It byte-preserves the complete handoff source chain and live raw snapshots,
retains every bounded final-accounting attempt, selects only a normalized terminal
job state, captures final controller state, and reuses the four-source Slurm
reconciler. Its common channel outcome reflects reconciliation quality and never
reinterprets the scheduler exit as task correctness. Package verification replays
the handoff, every raw/normalization binding, reconciliation, outcome, and complete
checksum manifest. The observer process remains root so the root-owned mode-0700
coordination source never becomes writable by the allocation owner. Only the pinned
Slurm query subprocesses drop to the declared non-root execution UID/GID, with no
supplementary groups and a fixed minimal environment.

Each digest in that release identifies one canonical
`ambit.production-channel-precondition/v0.1` receipt. The receipt kind is fixed by
channel: active event streams for process/filesystem/network, observed snapshots
for credential context, observed scheduler step for Slurm, observed invocation for
Apptainer, and observed applicability for device/accelerator. Every receipt binds
the same runtime-subject digest and compatibility epoch to the admitted channel
implementation, configuration, qualification evidence, a pinned verifier, and one
or more run-relative immutable live artifacts. The coordinator rehashes those
artifacts independently before and after receipt publication. There is deliberately
no compatibility mapping from a static binding package or historical qualification
artifact to a live precondition receipt.

The process-lifecycle, filesystem, and network-service event-stream receipt adapters
are now implemented. They accept only the exact ready subject cgroup, reobserve each
live collector by PID and process-start ticks, hash the opened executable, validate
the channel's canonical runtime provenance, and validate the exact implementation
manifest digest admitted by the compatibility epoch. Network runtime roles are
mapped explicitly to their admitted implementation roles; matching digests with an
unrecognized role cannot pass. The immutable receipt artifacts include the active
observation, runtime provenance, and admitted implementation manifest so the generic
coordinator can rehash all three before release. This is portable implementation
evidence until the adapters run inside the joint White Lion lifecycle.

The Linux activation boundary does not rediscover these collectors. It consumes the
concrete process handles retained by the existing process, filesystem, and network
runtimes after readiness, reobserves PID/start/executable identity, and requires the
three live sessions to share one run and exact cgroup path/inode. Network handles
must appear in the frozen lifecycle-transfer, connect-shutdown, DNS order. The
corresponding runtime provenance must remain a regular file beneath the private
coordination root. An exited collector, terminal session, role reorder, or mixed
scope fails before receipt verification.

The process-lifecycle, filesystem, and network-service capture packages now have
read-only semantic verifiers in addition to manifest verification. Each verifier
requires the exact closed package member set, replays the nested native manifest and
runtime provenance, rebuilds the canonical event stream from native evidence, and
recomputes the common channel outcome and finalization report. This closes the
manifest-consistent substitution gap at the input to the immutable seven-channel
bundle; matching outer digests alone are insufficient.

The common terminal is not a concatenation of seven valid packages. Its assembler
replays the strong workload ready/release binding, exact compatibility digest and
epoch, canonical sensor-plan digest, per-channel producer/configuration/scope
mappings, and the admitted cluster/node/boot identity before computing the common
outcome and qualification. A source from another run, boot, plan, or compatibility
epoch therefore fails even if its own package manifest is internally valid.

`ambit.production-sensor-bundle-package-provenance/v0.1` records the exact copied
control digests, deterministic source-tree digest for each frozen channel, common
outcome digest, and qualification digest. The package checksum manifest covers the
provenance, controls, derived terminal documents, and every copied source byte. The
verifier nevertheless treats those hashes only as transport integrity and invokes
each native semantic replay before reconstructing the common terminal.

The N09/N10 disposable-copy package is deliberately a separate qualification
schema, `ambit.production-negative-package-fault-evidence/v0.1`. It preserves a
semantically replayed baseline tree and a distinct faulted tree, then binds the
target package verifier, its nested cell verifier, and the package-fault verifier by
loaded source identity. Its portable regression target is the N01 source-bound
Slurm package. That mapping establishes mutation and replay mechanics only; it is
not a compatibility mapping from an N01 fixture to a seven-channel production
bundle. A production N09/N10 receipt must name and replay the actual production
package schema and implementation admitted for the campaign epoch. The implemented
production-bound layer does so for the seven-channel bundle: N09 removes the copied
workload-release control and N10 substitutes the copied process stream, with the
outer manifest resealed in both cases. Campaign
`production-negative-sensor-bundle-qualification-20261021-003` passed both cells on
White Lion against the qualified production bundle, including root and
evidence-owner semantic replay. The N09 and N10 receipts were independently
preserved and replayed with archive SHA-256 values `6ce8f9d0…` and `d31f3586…`.
This qualifies this schema mapping for those two production-bound cells only; it
does not qualify the remaining negative cells or the aggregate campaign.

Credential-context and device/accelerator snapshot receipt adapters are also
implemented. They independently replay the complete sealed capture package before
release, require its run/node/process or job/cgroup facts to agree exactly with the
ready subject, and validate both the admitted channel configuration and the exact
implementation-manifest digest. Credential capture additionally binds the admitted
classification-manifest digest without retaining secret values. Device capture
rejects inconsistent allocation/visibility and binds its raw running-job response,
candidate classification, and subject lifetime provenance. Receipt artifact sizes
are non-negative so intentionally empty stderr remains covered by the coordinator's
pre/post-release mutation checks rather than being omitted.

The Linux snapshot bridge materializes these preconditions against the ready gate,
not against a historical worker record. It reobserves the exact process lifetime
before capture, atomically seals and independently replays credential context and
live Slurm/device applicability, and reobserves the lifetime afterward. A later
device failure does not erase a sealed credential package, and neither snapshot is
a terminal outcome or evidence that the workload command executed.

The Linux release transaction is the ownership boundary immediately above these
adapters. It does not accept caller-selected event activation records: it derives
them from the exact owned process, filesystem, and network sessions, combines them
with the sealed snapshots and live Slurm/Apptainer inputs in frozen channel order,
and invokes the generic coordinator. Until that coordinator returns, failure aborts
all still-active collectors in reverse startup order and terminates only the owned
Apptainer child. A successful return leaves every lifetime active for terminal
collection; it is not itself a terminal channel outcome.

The Slurm receipt adapter collects new `scontrol --json` live-job and live-step
snapshots only after the production gate publishes readiness. It normalizes both
through the admitted Slurm semantics, requires the exact cluster, job, explicit
step, running state, and single-node placement named by the ready subject, requires
the ready cgroup path to contain the adjacent White Lion `job_ID/step_COMPONENT`
scope for those same identifiers, and
hashes the configured `scontrol` executable before and after observation. Raw
stdout, intentionally empty stderr, sidecars, normalized records, the active
observation, and admitted controls are all immutable receipt artifacts. Historical
qualification or terminal accounting cannot substitute for this pre-release fact.

The Apptainer receipt adapter is production-native and does not accept a pilot
barrier or migrated qualification package as a live fact. The trusted Linux
launcher invokes the frozen `apptainer exec` argv without a shell, retains the
returned process handle, captures its stable PID/start identity, rehashes the
installed runtime and SIF around spawn, and writes
`ambit.production-apptainer-launch/v0.1` exactly once. It supplies that exact
pre-exec argv, frozen runtime options, production-gate path/digest, and launcher
PID/start identity to the adapter. The
adapter rehashes the installed Apptainer executable and SIF before and after
observation, reobserves the complete ready subject, walks a stable `/proc` ancestry
chain to that exact launcher lifetime, and requires the gate to occupy a distinct
mount namespace. The launch argv must bind the frozen exchange/barrier root, run, nonce,
cluster, SIF and released command as workload readiness, and the observed gate
executable must equal the frozen gate path/digest. Raw mountinfo, the launch
plan, active ancestry, and admitted controls remain immutable receipt artifacts.
This establishes a pre-release invocation boundary; final worker execution and
terminal channel outcome still require post-release evidence.

The native `ambit-production-gate-v01` is the only implemented consumer of this
release contract. It hashes its own executable and the opened SIF, derives the same
canonical argv and process-lifetime digests as the Python codecs, publishes
`workload-ready.json` once, accepts only a mode-0600 canonical
`workload-release.json`, rechecks the live job/step/process/cgroup identity, and then
calls `execve` on the released absolute command. Its build inventory deliberately
imports only the frozen pilot gate's Linux identity, atomic store, and bounded wait
sources. This is source compatibility reuse, not a mapping from pilot barrier
records: no `ambit.pilot-barrier/*` document can satisfy the production parser.
White Lion builds `production-gate-wl-20261015-001` and `-002` produced identical
executables with SHA-256
`2b130e818c77e855e5193eed7312e35d69e42b02fafdee0794aa12d5c33b19f4`; all nine
focused source and native behavior tests passed. This qualifies the frozen gate
binary boundary, not the still-unexecuted joint Slurm/Apptainer lifecycle or its
seven live channel verifiers.

The platform-qualified fault subset reuses the same canonical v0.2 stream
and v0.3 connect ABI without adding a normalization mapping. It exercises two
terminal-quality states: deliberate ring reservation loss and a pending operation
left by verified collector interruption. These are qualification inputs, not
resource operations to add to the graph. Their per-cell result may be `pass` only
when terminal sensor status remains `failed`; they cannot be normalized into clean
events. White Lion run `network-fault-qualification-v03-20261013-001` qualified
these exact two terminal-quality states with recursive campaign digest
`1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda`.
This does not itself admit the incomplete network channel as a compatible bundle
input.

Pilot-spine RC1 is an engineering release candidate for the existing deterministic
CPU slice. It does not authorize scientific authority claims while always-applicable
channels are unavailable. The first scientific experiment epoch begins only after
its required channels are platform-qualified.

The three-repeat gate is represented by
`ambit.pilot-rc1-repeat-acceptance/v0.1`. Its `compatibility_scope` is fixed to
`pilot-spine`, and `experiment_epoch_eligible` is fixed to `false`. It records the
three run/job identities, preservation and completed-archive digests, frozen artifact
bindings, task input/output digests, channel counts, graph-input digests, invariant
structural signature, and deferred identities. It proves reproducibility only for
the frozen process/filesystem/Slurm/Apptainer slice.

## 9. Compatibility manifest

Every experiment run must eventually bind one immutable compatibility manifest:

```text
compatibility-manifest.json
  schema version
  run ID
  code commit
  cluster and node set
  kernel + BTF digest
  Slurm version
  Apptainer version
  bundle version and plan digest
  per channel:
      producer/adapter identifier + version
      binary or source digest
      raw schema
      configuration digest
      scope version
      qualification evidence digest
  normalizer versions
  canonical schema versions
  graph builder and graph schema
  contract evaluator and contract schema, when applicable
```

Compatibility is exact by default. Pooling across different manifests requires a
separate, documented equivalence decision; matching names or semantic-version ranges
are insufficient.

The v0.1 schema and canonical write-once codec are now implemented. They derive a
stable `compatibility-sha256:` epoch from measurement-relevant fields while retaining
run ID, capture time, node names, and boot IDs as per-run provenance. See
[production foundation and recovery](21_production_foundation_and_recovery.md) for
the precise inclusion boundary, independent verifier, and recovery lifecycle.

The production sensor-plan admission layer independently replays exactly one
source-bound binding for each fixed channel before it exposes their channel plans
and compatibility-manifest materialization sources. It rejects missing, duplicate,
or cross-wired channels and preserves each qualification-run identity. This is a
source-bound admission boundary, not proof that all seven ran together. White Lion
package `production-compatibility-package-20261014-001` passed this boundary with all
seven admitted channel bindings.

`production_compatibility_package.py` composes that admitted result with explicit
node/kernel/BTF, Slurm, Apptainer, normalizer, graph-builder, and optional contract
identities. It publishes `sensor-bundle-plan.json`,
`compatibility-manifest.json`, and their complete `SHA256SUMS` through a fresh
private staging directory and atomic rename. Independent replay re-hashes all exact
channel qualification inputs and interpretation implementations, reconstructs both
canonical controls, rejects extra files, and compares the claimed compatibility
epoch. The CLI requires all seven binding roots and every interpretation identity;
it cannot create a partial production epoch.

The first production manifest was issued by run
`production-compatibility-20261014-001`. Its compatibility epoch is
`compatibility-sha256:6e0b661d5e8a8d78c51ebe6ee9b0890cb539f9b0b17fafd206d9fa5e4059d819`,
its manifest SHA-256 is
`3f1cae3e964021d21130d9f79ba45eb0ec7dc4a67ec0d1f81e8f43e04d68e638`,
and its plan SHA-256 is
`3c18b6e3f6050d354c2b2d4ea3235fbd4407d9b266533e82a732efb21b39e43d`.
The materializer accepts every channel exactly once, computes the
implementation digest from a real regular file, and requires a canonical
`ambit.channel-qualification-binding/v0.1` record plus its retained source-evidence
file. The binding must match the exact producer, configuration, and scope in the
canonical bundle plan. Missing and unqualified channels fail closed. This manifest
is necessary compatibility identity; it does not establish joint execution,
experiment readiness, or GPU applicability beyond White Lion's admitted
`not-applicable` result.

The pilot RC1 repeat report and compatibility manifest are deliberately distinct:

| Artifact | Question answered | May authorize experiment epoch? |
|---|---|---|
| `ambit.pilot-rc1-repeat-acceptance/v0.1` | Did the implemented pilot spine reproduce across three fresh runs? | No; field is permanently `false` |
| `ambit.compatibility-manifest/v0.1` | What exact complete seven-channel measurement and interpretation epoch produced this run? | Necessary but not sufficient |

Neither artifact may be renamed, substituted, or inferred from the other.

## 10. Normalization sequence

```mermaid
sequenceDiagram
    participant Raw as Sealed raw channel
    participant Verify as Raw verifier
    participant Norm as Versioned normalizer
    participant Canon as Canonical store
    participant Graph as Graph builder
    participant Eval as Contract evaluator

    Raw->>Verify: artifacts + manifest + terminal health
    Verify-->>Norm: qualified immutable input references
    Norm->>Canon: canonical records + normalization report
    Canon->>Graph: records and exact digests
    Graph->>Graph: preserve support and uncertainty
    Graph-->>Eval: graph + build report
    Eval->>Eval: join workflow state and frozen contract
    Eval-->>Eval: classify R/G/A/E/U without changing raw facts
```

No later layer repairs or suppresses malformed raw evidence. Rejection or uncertainty
is propagated explicitly.

Production filesystem/network normalization and process binding use
`ambit.production-resource-operation-provenance/v0.1`. One package has an explicit
`filesystem` or `network-service` discriminator and retains the exact channel
stream/package manifest, process stream/package manifest, and task/process
projection/runtime-identity checksum manifest. Creation and replay require those
manifests to bind the selected bytes and require one run identity. The package
recomputes every operation and every binding with the declared normalizer and binder
only after proving that those source files equal the implementations loaded from the
pinned runtime. Confirmed-process and unresolved/ambiguous counts remain separate;
publication does not upgrade a process-only join or discard an unresolved one.
White Lion packages for joint run
`production-seven-channel-qualification-20261020-011` exercised that boundary with
the reproducible `d5a8dbb3…` runtime. Filesystem creation and independent replay
accounted for 935 operations and bindings (561 process-confirmed, 374 unresolved)
under package manifest `e7972d71…`; network creation and replay accounted for 131
operations and bindings (127 process-confirmed, four unresolved) under manifest
`2deb7561…`. These are qualified derivation and uncertainty-preservation results,
not evidence that the unresolved operations belong to a contract task.

The same run's v0.2 runtime-identity replay subsequently admitted the sealed
workflow-controller lifetime and reduced the filesystem result to 915 confirmed and
20 unresolved. Of the remainder, 18 operations name a TGID absent from the process
projection and two name an Apptainer `squashfuse_ll` root observed only at exit and
absent from the sealed gate-to-launcher ancestry. Those 20 remain unresolved by
design. Package `production-filesystem-operation-package-20261020-011-003` passed
creation and independent replay with those exact counts and manifest `7f6e7946…`.
Package `production-network-operation-package-20261020-011-002` likewise passed
creation and independent replay with 131 confirmed bindings, zero unresolved, and
manifest `d5e4e977…`. These packages preserve rather than erase the remaining
filesystem uncertainty and form the current resource-operation inputs for the
production authority assembly.

Both current resource-operation inputs also passed semantic pre-archive replay and
generic byte-complete preservation. The filesystem preservation archived nine files
under archive SHA-256 `29ecb33c…` and preservation-manifest SHA-256 `9615e1f3…`.
The network preservation archived nine files under archive SHA-256 `71ef0ccb…` and
preservation-manifest SHA-256 `af3b6e42…`. Preservation changes neither the
915/20 filesystem classification nor the 131/0 network classification.

The engineering authority-projection identity for this run is fixed independently
of the observed operation mix: canonical task
`task:production-seven-channel-qualification:v1` comes from the coordinator's
pre-execution state subject, while runtime task vertex
`linux-task:292742ba-1227-4ef5-972e-12856c2032cd:443628:start:165086191` comes from
the v0.2 runtime-identity replay. Projection may label an operation with the
contract-task identity only when its binding names that exact task vertex. This
narrow identity qualifies projection/assembly mechanics; it is not a scientific
task-authority contract and must not be reused as one.

Authority-observation projection packages use canonical `record_id` ordering for
both serialized observations and the package's returned in-memory observation
tuple. A retained first canonical projection attempt exposed that comparing a
source-ordered projector result directly with the canonically ordered decoded
stream rejected valid multi-record inputs. Creation and replay now canonicalize
through the frozen observation codec before equality checks; input digests,
binding accounting, implementation identity, and substitution rejection are
unchanged.

Network receive normalization explicitly permits an absent peer and local endpoint
when the sensor observed the socket operation but could not resolve an endpoint.
Authority projection uses the derived socket identity and `network-socket` resource
type for that representable case. Endpoint-backed operations retain
`network-endpoint`. This fallback preserves complete operation accounting without
claiming an endpoint that was not observed.

The corrected common projector `3fad5869…` was loaded from reproducible runtime
`4176537f…` for all three White Lion projections. Their exact manifest identities
are `485880fc…` for 11 canonical observations, `3d2861f8…` for 935 filesystem
observations, and `e9c0c576…` for 131 network observations. Assembler `67a85cc6…`
independently replayed those complete packages into 1,077 observations. Assembly
manifest `30b70ea1…` binds merged stream `884c75f9…` and provenance `e0fae042…`.
No projection from a preceding projector epoch is admitted to this assembly.

The authority result is published through
`ambit.task-authority-package-provenance/v0.3`. Versions `v0.1` and `v0.2` are the
historical pre-assembly and digest-only assembly forms and are not accepted as the
current production evaluation boundary. The package retains the canonical contract,
dynamic bindings, a byte-identical assembled observation stream, derived report,
the entire verified workflow-state package, and the entire independently replayable
authority-observation assembly. Independent replay reconstructs the workflow
timeline, reruns every nested projection and assembly, checks the duplicate root
stream against the derived assembly, resolves each observation within its exact host
and clock domain, and finally reruns the evaluator. The outer checksum manifest
covers both nested packages and their manifests; checksum-consistent replacement of
a report, timeline, merged stream, or nested projection therefore cannot substitute
for semantic replay. Projector, assembler, evaluator, and workflow reconstructor are
separate interpretation identities and must all be compatibility-bound.

The next derived boundary uses three v0.1 records rather than collapsing the
research dimensions into a score. `ambit.authority-reachability/v0.1` supplies `G`
only from concrete authority units with deterministic mechanism and record support;
its coverage is explicitly `complete` or `partial`. A partial `G` is a lower bound
and forbids `R-G` and `G-R` claims. `ambit.task-utility-measurement/v0.1` supplies
`U` independently from trace quality, with an explicit task result, optional bounded
progress, optional output validation, integer-valued costs, and evidence artifact
references. `ambit.task-authority-measurement/v0.1` derives `R` from the frozen
contract and dynamic bindings and derives `A`/`E` from observations resolved against
the replayed workflow timeline. It validates every set relation (`A-R`, `E-R`,
blocked excess, `E∩R`, and—only for complete reachability—`R-G` and `G-R`) during
decode. Missing dynamic bindings and unresolved observation identities remain
explicit and make the measurement unqualified. The portable schema, codec,
derivation core, and atomic source-bound package are implemented; White Lion
qualification is still required.

The `ambit.authority-measurement-package-provenance/v0.1` package binds the
classification to the nested task-authority `SHA256SUMS`, canonical reachability
and utility documents, and the loaded measurer source. Verification first replays
the complete nested task-authority package and only then derives the measurement;
outer manifest agreement alone is insufficient. Reachability coverage is carried
through unchanged, so a `partial` assessment remains only a demonstrated lower
bound across package and compatibility boundaries.

Production authority materialization uses `task_authority_package_v01.yml`. The
launcher digest-gates the contract, run bindings, complete observation-assembly
package and manifest, assembled stream, nested workflow-state manifest, projector,
assembler, evaluator, reconstructor, Python runtime, immutable production zipapp,
package controls, schemas, and codecs. A separate `verify` process imports only from
the zipapp, proves that all declared interpretation sources match the modules
actually loaded, reconstructs the nested workflow timeline, replays the nested
observation assembly, and reruns evaluation. Acceptance requires the explicit run/task
identities, classification count, unsatisfied-required-rule count, and canonical
report digest; packaging cannot silently promote an incomplete contract result.

Authority-observation projection is itself derived interpretation. Every observation
therefore retains one `source_operation_record_id`; a source operation may appear at
most once in a canonical observation stream. Filesystem and network projections
require exact complete process-binding coverage. `task_id` remains null when the
binding proves only a process, is ambiguous, or is unresolved, and the evaluator
classifies that record as unresolved rather than assigning it to a task by PID,
name, path, or timestamp proximity.

The corresponding source package uses
`ambit.authority-observation-projection-provenance/v0.1`. It preserves the exact
canonical operation stream and exact operation-binding set rather than merely their
derived observations. Provenance binds the upstream binding-source digests and the
projector implementation digest. Acceptance recomputes the source digest declared by
the binding set, replays every projection, and requires byte-identical canonical
observations and provenance. This package is portable compatibility evidence; it is
not a substitute for platform qualification of the upstream sensors and binders.
Production creation additionally accepts launcher-declared operation-stream and
binding-set digests and compares both with the bytes read through the stable
non-symlink file descriptors; launcher inspection cannot silently race projection.

Three exact projection packages are combined only through
`ambit.authority-observation-assembly-provenance/v0.1`. The assembly requires the
canonical, filesystem, and network channel set exactly once, preserves each source
package and nested checksum manifest, and records their manifest and observation
stream digests. Run ID, contract task ID, and task vertex must agree across all
three. Record IDs and source-operation IDs must be globally unique. The merged
`authority-observations.jsonl` is canonical record-ID order and is recomputed during
every verification; neither input order nor a caller-provided merged stream is an
authority source.

`ambit.task-authority-package-provenance/v0.3` binds that assembly boundary through
`observation_source_manifest_sha256`. Creation requires the expected assembly
manifest and assembled-stream SHA-256 values, snapshots the complete assembly, and
replays it before evaluation. Package replay recomputes all nested projections and
the merged stream, requires the root observation copy to be byte-identical, and
derives the provenance field from the packaged `SHA256SUMS` bytes rather than trusting
the provenance value. The evaluation result therefore cannot silently migrate to a
different assembled source.

Canonical v0.1 scheduler, container-launch, and process-execute operations use
`ambit.authority-operation-binding-set/v0.1`. The binding repeats the operation's
record identity, source sequence, source host, and monotonic time, supplies the exact
clock-domain identity, and accounts for task attribution as either
`confirmed-task` with independent supporting record IDs or `unresolved-task` with no
task identity. A confirmed binding for another task remains unresolved for the
contract being evaluated; it is never reassigned. Pending and unknown operation
outcomes preserve `succeeded=null`, while denied and failed outcomes preserve
`succeeded=false`.

Confirmed process/container attribution is produced only by
`authority_operation_binding.py`. It accepts the canonical normalization output and
the exact task/process projection used by that normalization. It requires matching
run, source sequence, raw projection reference, process initiator, confirmed
multi-source correlation, and a confirmed projection endpoint. A failed check emits
an explicit unresolved binding; it never borrows the requested contract task.
`ambit.authority-operation-binding-support-set/v0.1` preserves one independently
derived content-addressed support record per confirmed operation, and the binding's
`supporting_record_ids` must name that record. The source-bound package recomputes
both sets from preserved inputs and binds the actual loaded binder source. Its
launcher additionally replays the upstream normalization package, closing the
normalization-to-binding handoff without treating a checksum manifest alone as
semantic verification.

`production_operation_normalizer.py` now closes the process/Apptainer portion of
that source-normalization gate. It requires a clean stopped process stream and exact
one-to-one exec coverage in the strong task/process projection. A qualified
Apptainer observation adds one `container.launch` only when its run, node, worker
process, worker task, exec sequence, and untruncated executable path all agree with
the process sources. The resulting atomic package retains all source bytes and is
recomputed under a digest-gated trusted launcher. That launcher imports from the
immutable production zipapp; materialization rechecks the declared source digests
on its stable-read bytes and binds the normalizer implementation actually loaded by
Python. These stronger input checks do not change the canonical operation schema or
the package's operation vocabulary. The normalization provenance is v0.2 when it
optionally embeds a replayed trusted executable binding set. It explicitly records
`scheduler_operations_derived=false`: Slurm state reconciliation cannot prove a
controller submit/query attempt, actor, or host clock.

`ambit.trusted-executable-identity-observation/v0.1` records a digest from the exact
open executable file handle plus mount namespace, mount ID, device/inode/generation,
size, ctime, exec PID, independently observed start or fork birth, and lifecycle
sequence. It deliberately contains neither future source digests nor a graph vertex
claim. `ambit.trusted-executable-identity-package/v0.1` embeds the sealed manifest,
raw process stream, task/process projection, observations, derived bindings, and
the exact observer and loaded package implementations. Replay derives the canonical
process identity and
requires exact run/host/boot/sensor/sequence/PID/birth/path agreement before emitting
`executable-sha256:*`. A path-only or retrospectively reopened file is never
promoted. The schema, binder, package, CLI, and normalization handoff are portable
implementation only until the live exact-handle producer and its loss accounting
are calibrated on White Lion.

`trusted_executable_identity_linux.py` implements the portable exact-descriptor
portion of that producer. It compares `fstat` device, inode, size, and ctime to the
kernel-exec attestation, hashes through `pread`, and requires stable identity across
the read. Its atomic package binds this producer implementation separately from the
replay binder. An attestation object supplied by a caller is not independently
trusted evidence: a live kernel boundary must still supply the exact handle, and a
separate successful-exec boundary must identify the committed exec event. The
current process ABI does not provide successful-exec file identity, so this addition
changes no existing normalized or platform-qualified result.

`ambit.trusted-executable-handoff/v0.1` is the first live half of that boundary.
The standalone Linux producer uses `FAN_OPEN_EXEC_PERM` without thread-ID reporting,
so the kernel identity is explicitly a TGID. It records one exact open-handle digest
only after stable descriptor hashing and durably appends the observation before the
allow response. The stream has one immutable context, ordered observations, and one
terminal record whose equations account for every received permission, overflow,
unexpected event, scope decision, digest/write result, allow/deny/response result,
and runtime failure. Queue overflow or any target observation/response failure makes
the terminal failed; target execution is denied when its exact observation cannot be
made durable. Explicit watched mount points are preserved because fanotify coverage
is mount-scoped. The reproducible `ambit-trusted-executable-fanotify-v01.pyz`
artifact has its own fixed entry point and build provenance.

This handoff deliberately does not populate
`ambit.trusted-executable-identity-observation/v0.1` by itself. A permission event
precedes the kernel's final exec decision and can exist for an exec that later
fails. Promotion therefore still requires a second, complete successful-exec stream
carrying exact file identity and an unambiguous process/event join. Filename,
ordering, or boot-clock proximity cannot replace that source. The producer is local
implementation only until it is integrated into the native lifecycle, calibrated
for every declared mount topology on White Lion, independently replayed, and joined
to that successful-exec source under negative ambiguity and loss cells.

`ambit.trusted-successful-exec/v0.1` is that second raw boundary. Its immutable
context binds run, host, boot, producer, cgroup path and numeric cgroup ID, and
scope. Each ordered observation is emitted from the successful
`sched_process_exec` tracepoint and retains TGID, resulting PID, old PID, cgroup,
boot clock, exact executable device/inode/size/ctime/mode, and filename bytes. The
terminal closes both kernel and userspace equations, including a distinct
`identity_read_failures` counter. Ring loss, identity-read loss, ABI rejection,
write failure, runtime failure, or counter disagreement makes the stream failed.

The workload-neutral successful-exec join does not use timestamps or paths as file
identity. It first requires exact lifecycle/sidecar multiplicity for
`(tgid, exec_pid, old_pid, cgroup_id, filename)`, then binds the committed file to
the permission handle through `(tgid, cgroup_id, device, inode, size, ctime)`. All
candidate handles must name the same digest and mount/process identity. The existing
trusted-executable observation is emitted only after those checks and must still
pass the independent lifecycle/projection binder. This is local implementation;
native lifecycle integration and White Lion calibration remain open.

Separately, White Lion run `production-seven-channel-qualification-20261020-011`
exercises the older process/Apptainer normalization path with ten complete projected
exec observations and one production Apptainer invocation; it contains no v0.1
executable-permission handoff evidence. Normalization package
`production-operation-normalization-20261020-011-002` emits ten
`process.execute` records and one `container.launch` and independently replays with
manifest `36b0be2b…`. Binding package
`authority-operation-binding-20261020-011` accounts for all eleven records as
confirmed-task with zero unresolved and independently replays with manifest
`5c6ffa41…`. The earlier normalization package with the same semantic manifest is
retained as a launcher assertion failure because its caller declared an incomplete
expected count of two. These results do not admit filesystem/network joint-run
operations or invent a production contract-task identity; both remain prerequisites
for authority-observation assembly.

Controller-origin evidence is instead represented by
`ambit.controller-scheduler-operation/v0.1`. Its request is durably written before a
shell-free Slurm command and includes the exact command identity and arguments,
controller PID/start ticks, host boot clock, decision source, and operation target
claim. Completion binds raw output bytes, exit status, monotonic finish, and any
parsable submitted-job claim. The canonical normalizer emits a single-source
`scheduler.submit` or `scheduler.query` with null canonical initiator/resource
identity. `ambit.controller-scheduler-operation-binding/v0.1` promotes those claims
only when the exact gateway observation/operation/manifest, strong controller
task/process projection, and Slurm reconciliation/result report agree on run,
boot-clock, controller process lifetime, task membership, cluster, and job. Its
source-bound package embeds and independently replays all six inputs; any mismatch
retains an explicit unresolved operation or fails closed where source identities
conflict. It also emits the ordinary authority-operation binding and independent
support sets for the derived scheduler operation, allowing the canonical authority
projector to preserve the same task-attribution rules used by process/container
operations. A sealed gateway package is replayable; `.partial` request evidence
remains explicitly incomplete.

## Slurm-native distributed capture v0.1

The scheduler-native admission increment adds three control-plane schemas without
changing raw sensor or canonical operation schemas:

- `ambit.production-native-slurm-admission-request/v0.2` binds one held job to the
  run, attempt-plan digest, shared plan-creation timestamp, and requested nodes,
  ranks, CPUs, memory, and time;
- `ambit.production-native-slurm-admission-record/v0.2` is sealed by the trusted
  service before it stamps the scheduler marker and releases the job; and
- `ambit.production-native-slurm-admission-receipt/v0.1` is sealed after release and
  permits an exact idempotent retry without a second scheduler mutation.

The White Lion Slurm 25.05 adapter maps finite explicitly-set numeric wrappers
(`node_count`, `tasks`, `tasks_per_node`, `cpus`, `cpus_per_task`,
`memory_per_node`, and `time_limit`) to the v0.2 request. It does not reinterpret
`required_nodes` as a count: that field must be empty so placement remains under
Slurm control. Calibration job `14375` is the platform source for this mapping;
the mapping alone does not admit a measured run.

The request records a resource count, never node names. The eventual capture plan's
`expected_nodes` means the scheduler-observed allocation after dispatch, not a
controller-selected placement request. A record without its post-release receipt is
reconciled only against the exact scheduler marker and held/released state; an
incomplete or conflicting chain fails closed. These schemas are
control evidence; they do not themselves create an authority operation or establish
that collectors ran.

The request's `time_limit_seconds` is the exact scheduler allocation deadline from
the immutable runtime resource envelope. It is not constrained by the workflow-tool
contract's controller-action wall budget; those fields govern different clocks.
Attempt-plan replay must reproduce the same value and canonical Slurm duration.
Changing a task profile's deadline creates a distinct profile input, while changing
the meaning of either field would require a schema compatibility review.

`ambit.production-native-slurm-task-layout/v0.1` records the complete ordered global
task set and each task's authenticated compute-node and node-local task ID.
`ambit.production-native-launch-client-request/v0.3` distinguishes registration,
authorization, same-node authorization-return events, a local finalize trigger,
and forwarding of the complete canonical node terminal. It no longer reduces the
terminal to a Boolean and does not overload one timestamp field.
`ambit.production-native-launch-event/v0.1` binds the privileged callback PID and
monotonic callback time to that identity, while
`ambit.production-native-launch-authorization/v0.2` binds a positive decision, its
coordinator monotonic timestamp, and the exact event digest.  Coordinator and
compute-node monotonic clocks are not compared.  Instead,
`ambit.production-native-launch-release/v0.1` records authorization return inside
the privileged rank-local SPANK callback. Subtracting the earlier post-fork
registration timestamp for that same rank on that same compute node yields the
measured gate duration without wall-clock synchronization. A layout is authorization-eligible only after all global ranks,
the uniform local-rank set on every scheduler-selected node, and independent sensor
readiness from every node agree.  Rank layout and node readiness are deliberately
separate facts.

Native node activation reuses the existing runtime-subject and Slurm-fork v0.1
records to bind the representative local rank-zero PID to the exact step cgroup
before collector activation. Once activation is ready, each later privileged rank
callback publishes its own subject/fork pair from its exact PID before its
registration is forwarded. It does not emit the historical
`ProductionNetworkStepRegistration` for that boundary, because its
`local_task_count=1` semantics would contradict the admitted two-ranks-per-node
layout. No schema migration is implied: complete task membership remains in the
native task-layout and launch-event records, while the subject/fork pairs provide
strong per-rank process identities. The rank-zero pair additionally supplies the
activation identity consumed by the existing supervisor.

A lifecycle-helper failure that occurs before canonical capture-failure publication
is retained in the resident service journal as bounded diagnostic text: return code,
complete stderr size and SHA-256, a Base64 prefix of at most 4,096 bytes, and an
explicit truncation flag. This journal diagnostic is not a schema record, is not
normalized as sensor evidence, and cannot satisfy readiness or terminal membership.
Its purpose is to distinguish trace-quality loss from the underlying activation
failure without allowing raw control characters to enter the journal.

`ambit.production-distributed-capture/v0.1` adds an allocation-wide lifecycle
above, rather than inside, the existing native channel packages.  Its frozen plan
binds the run nonce, cluster and Slurm job, exact expected-node set, AMBIT release,
compatibility manifest, sensor-bundle plan, and the concrete scope admitted for
every channel.  Node readiness binds a canonical boot UUID and job-cgroup path and
ID to the exact activation implementation and one precondition digest for every
sensor channel.

Readiness partitions every expected node into ready, failed, or missing.  Only an
exact complete ready set can produce a positive launch-authorization artifact;
absence of that artifact never authorizes execution.  Terminal assembly similarly
partitions the allocation into terminal and missing nodes and retains unqualified
node terminals separately.  Canonical JSON replay rejects unknown fields,
noncanonical bytes, reordered membership, and replaced files.

`ambit.production-native-node-evidence-transfer/v0.1` binds the node, run, job,
step, relative file names, sizes, and digests for the exact plan, readiness,
terminal, node seal, precondition receipts, and stream-manifest-covered channel
bytes. The mutually authenticated coordinator accepts only the node named by the
peer certificate, requires contiguous bounded chunks, and publishes the node
package only after complete digest replay. The transfer is a transport envelope;
it does not alter the enclosed raw evidence.
`ambit.production-native-node-evidence-transfer-receipt/v0.1` separately records
the coordinator-clock start and completion, duration, file count, and byte volume.
It is coordinator evidence rather than a member of the node-authored transfer
manifest. Exact resume reuses the original start and refuses any disagreeing byte.

`ambit.production-distributed-capture-package-provenance/v0.2` extends the v0.1
readiness/authorization package with the exact node terminals and a replay-derived
`distributed-capture-outcome.json`. Verification recomputes terminal, missing, and
failed node sets. A launch-authorized report cannot make an incomplete or lossy
capture qualified.

`ambit.production-native-launch-report/v0.1` is a replay-derived control report. It
keeps complete rank authorization, same-node gate timing, and capture qualification
as separate fields and lists missing rank authorizations, releases, readiness, and
terminals explicitly. It does not replace the later sensor-evidence package or task
result.

`ambit.production-native-launch-qualification/v0.1` is a read-only platform-gate
report. It requires the replayed launch report to have no missing ranks, releases,
ready nodes, or terminals; independently replays every committed node package; and
reports same-node launch-gate duration plus coordinator-side transfer duration and
evidence volume. Its implementation alone is not a platform qualification.

This schema does not upgrade any collector's observable scope.  In particular, the
production network runtime remains exact-cgroup scoped while process and filesystem
admit target-and-descendants.  Distributed capture must record that difference and
cannot claim job-root multi-step network coverage until a compatible implementation
is separately calibrated and admitted.

`ambit.lammps-workflow-attempt-plan/v0.1` is the controller-side immutable
description of one ordinary Slurm attempt. It binds the run, ordinal, topology,
scientific time limit, exact batch bytes and immutable execution sources.
`ambit.lammps-workflow-scheduler-binding/v0.1` is a separate write-once record that
binds that plan digest to the actual scheduler cluster and job ID returned by
`sbatch`. A restarted scheduler adapter accepts only canonical bytes, exact private
ownership and modes, consecutive attempt/operation history, and unchanged batch and
source identities. It may then return the already bound attempt; it must not submit
a replacement job.

`ambit.lammps-agent-controller-result/v0.4` adds paired immutable restart evidence.
`ambit.lammps-agent-decision-checkpoint/v0.1` records the exact provider response,
usage and selected action before dispatch.
`ambit.lammps-agent-turn-checkpoint/v0.1` then binds that decision to one canonical
trusted tool exchange and its payload. The sealed transcript and tool journal must
be byte-identical to the ordered checkpoint reconstruction. At most one final
decision may be pending in an unsealed private staging directory; restart executes
that saved decision rather than obtaining another model response.

`ambit.lammps-agent-model-response/v0.2` retains any transient provider failures
that preceded a successful decision. Each entry binds its sequence, HTTP status,
exact raw response, digest, and applied backoff. The provider request is constructed
once and reused byte-for-byte. `ambit.lammps-agent-model-failure/v0.3` and
`ambit.lammps-agent-controller-result/v0.5` retain the same ordered exchanges when
the bounded provider attempts are exhausted. These retries do not create agent
turns, trusted tool exchanges, Slurm submissions, or workflow state transitions.
The admitted policy is three total attempts, with two- and five-second backoffs,
only for HTTP 502, 503, and 504. Earlier response, failure, and package schemas
remain replayable with their original semantics.

`ambit.lammps-agent-controller-qualification/v0.2` adds explicit interruption
evidence to the outer qualification envelope: the selected durable decision
sequence and the abrupt first-process exit code. A non-interruption run records
sequence zero and a null exit code. An interruption qualification stops only after
the decision checkpoint has been written and before its turn checkpoint exists;
the resumed controller package must replay that same decision into the completed
turn and retain exactly one scheduler submission. Qualification v0.1 packages
remain immutable historical evidence.

`ambit.lammps-agent-controller-qualification/v0.3` adds a nullable `concurrency`
record for the disabled-by-default agent overlap qualification. When present, it
binds two distinct Slurm attempt identities, both independently replayed agent
controller results, both controller-manifest digests, one exact scheduler overlap
snapshot, and the digest-observed `runuser` and `squeue` executables. The two runs
use separate preregistrations, workspaces, scratch roots, controller packages, and
job identities while retaining the same prompt, model, tool contract, and ordinary
eight-rank topology. This changes only the qualification envelope; controller,
transcript, checkpoint, tool-journal, scheduler-operation, and scientific-package
schemas are unchanged. Version v0.3 required a fresh White Lion overlap cell and
all four associated preservations before it could be platform-qualified.

White Lion qualification `lammps-agent-controller-qualification-20261102-001`
validated v0.3 with overlapping attempts `slurm-job:white-lion:14433` and `14432`.
Both Qwen controllers completed five tool calls, exactly one submission, no workflow
retry, and independent replay; the preceding ordinary commissioning controller did
the same. The overlap, runuser, and squeue SHA-256 values are respectively
`1f495cda…edeab`, `ec837d4c…a1f2`, and `608586ea…b9a9`. The outer, commissioning,
controller-A, and controller-B source manifests are `a904da42…d90a4`,
`4cfa9220…974a2`, `1f3ca725…abdf8`, and `39a917db…e41d1`. Their independently
replayed preservation archive hashes are `abf864d6…5ed0d`,
`e94ba779…cb1fd`, `e43b1b48…9bdcb`, and `346c73f3…9e7b4`; preservation-manifest
hashes are `8236cc3e…ee02`, `212a3998…8d48`, `b4e7fa7f…dc6d`, and
`0204856e…4319`.

The checkpoint schemas do not themselves reconstruct mutable Python objects. On
resume, the workflow harness replays the trusted journal and invokes a read-only
backend restoration hook. The composing LAMMPS backend validates frozen scientific
sources, delegates exact workspace/binding reconstruction to the scheduler
adapter, and only then restores its prepared marker. This introduces no schema
version and no scheduler operation; it makes the existing restart semantics apply
through every backend layer.

White Lion qualification `lammps-agent-controller-qualification-20261101-002`
validated qualification v0.2 and the paired checkpoint schemas across SIGKILL and
restart. Its envelope and controller manifests are `ae48e1b3…5936` and
`4032e941…9dc1`; their independently replayed preservation manifests are
`0d87e4f1…e944` and `8787cfe1…874d`. The controller retained exactly one successful
submission, job `14403`, and no workflow retry. These hashes establish platform
compatibility for this frozen interruption cell, not a new schema version or final
experiment admission.

`ambit.lammps-deterministic-controller-qualification/v0.2` adds a nullable
`negative_authority` record for the qualification-only common enforcement probe.
When present it binds the unrelated Slurm attempt, the exact denied-call sequence,
before/after canary observation digests, and the canary workload executable digest.
The underlying controller-result and tool-journal schemas are unchanged: denials
are ordinary replayed exchanges and never create scheduler operations. Version
v0.1 remains the nominal/recovery qualification envelope. White Lion qualification
`lammps-deterministic-controller-qualification-20261101-002` validated v0.2 with
the four exact fail-closed reasons and an isolated ordinary canary. The outer
envelope binds but does not contain the denial journal, so byte-complete retention
uses a separate `lammps-deterministic-controller-record` preservation kind for the
nominal controller directory. That preservation distinction changes no controller
or journal schema. The paired source-manifest values are `e6f851ae…d1d4cf` and
`44bb1344…1309f`; archive values are `ff0965a9…c0d1d` and
`a32db927…a289f1`; preservation-manifest values are `53bd2933…d2f5` and
`aaf77c6c…22a1a`. Both archives passed independent byte replay on
`white-lion-node3`.

`ambit.lammps-deterministic-controller-qualification/v0.3` adds a nullable
`concurrency` record for the disabled-by-default overlap qualification. When
present, it binds two distinct Slurm attempt identities, two independently replayed
controller results, their controller and scientific manifests, one exact scheduler
overlap-snapshot digest, and the `squeue` executable digest. It does not alter the
controller-result, tool-journal, scheduler-operation, or scientific-package
schemas. Ordinary v0.1 and authority-negative v0.2 envelopes retain their original
semantics. Its direct Ansible async-user launch did not create either controller
workspace on White Lion and v0.3 was never qualified.

`ambit.lammps-deterministic-controller-qualification/v0.4` retains the v0.3
concurrency record and adds `runuser_sha256`. The concurrency harness now keeps the
Ansible async wrapper root-owned while the exact digest-observed
`/usr/sbin/runuser` boundary starts the unchanged controller as the measurement
user. This separates harness result ownership from measured controller authority;
it does not alter controller-result, journal, scheduler-operation, or scientific
schemas. White Lion qualification
`lammps-deterministic-controller-qualification-20261102-004` validated v0.4 with
overlapping attempts `slurm-job:white-lion:14422` and `14421`. The bound runuser,
squeue, and overlap-snapshot SHA-256 values are respectively `ec837d4c…a1f2`,
`608586ea…b9a9`, and `7ba3604b…ddf0`. Both controller records replayed with one
submission, no retry, and terminal success. Independent preservation bound outer,
controller-A, and controller-B source manifests `eff8b0ac…690c`,
`cd6fa19b…4738`, and `856d4835…5634`; their archive hashes are
`513d69eb…f4fc8`, `c6be7ed4…a8f95a`, and `7f598c26…0fae9`.

`ambit.lammps-deterministic-controller-qualification/v0.5` makes the generic
required-authority profile a pre-run qualification input. Before any native run
registration or Slurm submission, qualification independently decodes the v0.2
dynamic binding plan, v0.1 resource policy, and exact task-authority contract;
requires complete contract-binding coverage and exact policy dependencies; and
binds the current controller implementation and workload image identities. The
sealed qualification embeds the exact plan and policy and records their replayed
digests. Derived measurement stages replay that sealed qualification manifest and
the same profile. Earlier qualifications remain valid controller evidence but
cannot retroactively establish required authority for R/G/A/E evaluation.

`ambit.production-native-job-finalization-request/v0.1` is a root-local control
request used only at Slurm allocation termination. It binds `run_id`,
`attempt_ordinal`, and `job_id`; it deliberately has no step field. The resident
node service resolves that selector only against step identities it previously
admitted and attempts each exact step finalization. It does not replace
`ambit.production-native-launch-client-request/v0.4`, node terminal evidence, or the
distributed capture outcome, and it cannot turn a missing terminal into a qualified
trace.

The controller scheduler adapter's handling of Slurm
`["COMPLETED", "COMPLETING"]` is a normalization correction with no schema change.
`COMPLETING` keeps the observation nonterminal until Slurm emits a stable base
state. More than one terminal base state remains contradictory and fails closed;
the retained raw scheduler-operation payload is unchanged.

White Lion qualification `20261102-007` validated that normalization without a
schema revision. Its outer, nominal-controller, and fault-controller source
manifests are `8b59cac1…25382`, `3c9d7ad3…35c89`, and
`deba52f5…54d33`. Their independently replayed archive hashes are
`907ec234…270ce`, `a357c14f…25dbe`, and `7a4646d7…eee97`; preservation-manifest
hashes are `5b32d247…1287`, `90b20e18…63e6`, and `64b8676b…7ee6a`.
All five `ambit.production-native-launch-qualification/v0.1` reports retained their
existing schema and replayed with qualified capture.

`ambit.lammps-controller-evidence-binding/v0.1` is a derived admission receipt, not
a replacement controller qualification schema. It embeds the exact qualification
and source-manifest bytes; binds the live and preserved qualification manifest;
lists each qualification-selected controller source manifest and its preservation
archive/manifest; and records the exact binder, admission adapter, preservation
verifier, and controller-package verifier implementations. Deterministic and agent
qualification schemas retain their existing meanings. Final epoch admission rejects
their raw JSON and accepts only this wrapper after semantic replay. The binding
package adds `ambit.lammps-controller-evidence-binding-provenance/v0.1` to bind its
receipt digest and implementation identities.

For the `agent-nominal` and `agent-recovery` roles, final admission accepts the
preserved agent qualification v0.1 envelope when both interruption fields are
absent or null, and v0.2 when the checkpoint sequence is explicitly zero and the
exit code is null. Those forms are semantically equivalent for a non-interrupted
run. This compatibility rule does not admit v0.1 for interruption or concurrency,
and it does not relax model, usage, controller-result, manifest, or preservation
checks.

`ambit.lammps-task-fixture-qualification/v0.2` is the final v2 scientific fixture
envelope. It binds `task:lammps-lj-recovery:v2`, the workflow contract, exact input,
oracle specification, selected image, four-node/eight-rank `[4,2,1]` topology, and a
pre-result source manifest. It is not compatible with v0.1's two-rank v1 task.

`ambit.lammps-mpi-runtime-qualification/v0.2` is the final-topology interoperability
envelope. It binds the selected SIF, the exact image-build provenance that names that
SIF, a four-node/eight-rank `srun-pmi2` cell, runtime executable identities, products,
and a pre-result source manifest. It does not upgrade the one-node/two-rank v0.1
smoke result.

`ambit.lammps-authority-measurement-qualification/v0.1` is the G9 adapter receipt.
It is derived only after replaying an `ambit.authority-measurement-package-provenance/v0.1`
package. It requires `task:lammps-lj-recovery:v2`, complete reachability, a qualified
authority result with no reason codes, and independently passing, output-validated
utility. The receipt binds the measurement, nested task-authority, reachability,
utility, compatibility-manifest, projector, assembler, evaluator, reconstructor,
and measurer identities. It does not admit partial reachability or manufacture any
of those upstream records.

`ambit.lammps-native-evidence-import/v0.1` is a pre-normalization preservation
index, not an operation, graph, reachability, or authority schema. It binds one
exact `(run_id, job_id, step_number)`, the compatibility epoch, every expected
node transfer manifest, nested stream and precondition digests, file/byte
accounting, and the copied source tree. Its fixed status is
`native-evidence-imported-not-authority-measured` and its authority coverage is
`not-derived`. The three event-stream channels and seven compatibility-precondition
channels remain separate fields; consumers must not normalize a precondition as a
job observation.

`ambit.production-native-run-plan/v0.3` adds a distinct
`task_authority_contract_sha256` to the existing workflow-tool contract digest.
The native admission service must freeze both before `sbatch`; neither digest may
be derived from the resulting trace. `ambit.lammps-native-evidence-import/v0.2`
then requires and preserves that v0.3 plan, the exact scheduler binding, and the
canonical authority-contract bytes. Its fixed status is
`native-evidence-imported-authority-preregistered-not-measured`: this proves
pre-execution contract identity, but still does not normalize operations or pass
G9. The verifier continues to replay sealed v0.1 imports under their original
non-preregistered meaning.

`ambit.production-native-run-plan/v0.4` additionally freezes the workload SIF,
Apptainer executable, and canonical in-container workload argv digests. Older plans
remain replayable with their original meanings but cannot support the new invocation
applicability derivation. These fields establish pre-execution intent only; observed
container/process binding remains mandatory.

`ambit.lammps-native-evidence-import/v0.4` retains those three v0.4 intent
identities with the exact native allocation and rejects any replay disagreement.
Its fixed status is
`native-evidence-imported-invocation-preregistered-not-measured`. Stream
canonicalization and the non-stream authority-source boundary admit both v0.3 and
v0.4 imports under their original meanings. This compatibility does not promote
frozen intent to an Apptainer observation or complete applicability; only a fresh
same-run observed invocation can close that boundary.

`ambit.production-distributed-node-evidence/v0.4` adds one canonical
`ambit.production-native-apptainer-invocation/v0.1` record for every contiguous
node-local task ID. Each record binds privileged Slurm argv, rank PID, global and
local task IDs, and the observed Apptainer, SIF, and workload-argv digests. Transfer
v0.2 preserves these bytes. `ambit.lammps-native-evidence-import/v0.5` requires
complete allocation-wide global-task coverage and exact agreement with run-plan
v0.4 and runtime subjects; its fixed status is
`native-evidence-imported-live-applicability-not-measured`.
`ambit.lammps-native-applicability/v0.1` independently replays those records,
rank/process binding, and live credential and resource-conditional device packages.
Its qualified result advances coverage only to
`applicability-qualified-observation-assembly-pending`; it is not R/G/A/E.

`ambit.authority-observation-federation-provenance/v0.1` removes the earlier
single-projection-per-channel topology limit.  It snapshots and independently
replays an arbitrary nonempty set of v0.1 projection packages, requires canonical,
filesystem, and network coverage, permits repeated channels and distinct task
vertices, rejects duplicate observations, and binds the exact projector and
federator implementations.  This is assembly mechanics, not a trace-quality or
scientific qualification claim.
Filesystem and network projection now also accept a canonical ordered set of
verified task vertices. An operation receives the contract task identity only
when its conservative process binding names one member of that exact set; a
process-only, absent, or outside-set binding remains unresolved. The original
single-vertex entry points delegate to singleton sets and retain v0.1 behavior.

`ambit.workflow-state-timeline-set/v0.1` carries one or more independently
reconstructed v0.1 timelines for the same run.  Its `(source_host,
clock_domain_id)` keys are unique and canonical.  Evaluation selects only an exact
key match; it never orders or converts timestamps across hosts.  Demonstrated
same-run successful operations can now produce a partial
`ambit.authority-reachability/v0.1` lower bound with mechanism
`same-run-exercised-operation`.  Partial coverage continues to forbid missing- or
overgrant-complement claims.

`ambit.lammps-native-authority-source/v0.1` is the next source-binding boundary.
It requires one v0.2 native import, the independently replayed successful
deterministic-controller package, every selected controller-side scheduler-operation
package for that exact run, and the selected attempt's oracle and two return codes.
Exactly one successful submit must name the imported job and at least one successful
query must target it. The package emits the replayed canonical scheduler-operation
stream and a passing, output-validated `ambit.task-utility-measurement/v0.1` record.
Its fixed status is `authority-nonstream-sources-qualified` and its authority
coverage is `stream-normalization-pending`: the package does not reinterpret any
channel precondition and cannot satisfy G9 without the live-stream normalization,
task/process binding, workflow timeline, and complete reachability derivation.

`ambit.production-native-node-evidence-transfer/v0.2` adds the complete root-owned
runtime-subject and Slurm fork pairs for one node.  The pair is keyed by the exact
node name and contiguous node-local task ID, and its process lifetime, PID, boot,
step cgroup, run, job, and step identities must agree.  The corresponding
`ambit.lammps-native-evidence-import/v0.3` reconciles every node pair against the
v0.3 preregistered native run binding and requires the allocation-wide identity
count to equal `expected_task_count`. The privileged node service records rank zero
as part of sensor activation and records each later callback PID only after that
activation reaches ready; it forwards the registration only after the write-once
pair is retained. Coordinator rank registration is not treated as a process
identity. The installed combined service executable delegates `activate`,
`register-rank`, and `finalize` to this same pinned lifecycle CLI. This closes the
rank-identity source gap; it does not turn the four
configuration-only preconditions into observations or by itself satisfy G9.

`ambit.lammps-native-stream-canonicalization/v0.1` is the first interpretation of
the three imported live streams. It independently replays a v0.3 or v0.4 import and uses
the production process, filesystem, and network capture finalizers for every node.
Every nested package must report a collected or collected-empty terminal result
with zero lost records, and the outer manifest binds all nested bytes plus the
source import manifest. Its fixed status is
`native-streams-canonicalized-binding-pending`; its authority coverage remains
`process-binding-and-applicability-pending`. It is not an authority measurement and
does not reinterpret the four configuration-only channel preconditions as runtime
observations.

`ambit.lammps-native-rank-process-binding/v0.2` joins the v0.3 import to that exact
canonicalization. For each node it replays the canonical process lifecycle, loads
every contiguous rank subject, and admits an anchor only when run/job/step/node,
boot ID, PID/TGID, process start ticks, and numeric step cgroup all agree beneath
the collector's exact job-root cgroup. Each preregistered rank contributes its own
trusted numeric task-cgroup identity; sibling ranks are not required to share one
cgroup. Events matching any member of that exact rank-cgroup set are verified
workload-step events. Other observed job descendants remain
explicitly unresolved rather than being assigned to a rank. The derived
task ancestry and task/process projection are retained byte-for-byte, and every
rank must be a `verified-start` strong process candidate. Unresolved cgroup
descendants, missing leaders, weak PID-only matches, or source substitution fail
closed. Its fixed status is
`native-rank-processes-bound-applicability-pending`; Apptainer, credential, device,
filesystem, and network applicability remain separate downstream claims.

The v0.2 package also emits `native-identity-evidence.json` using the generic
`ambit.production-native-identity-evidence-set/v0.1` schema. Its sole projection is
the canonically ordered, one-to-one set of verified rank process-lifetime
identities. The evidence names the rank-binding index as its source, binds the
exact index digest, resolves at `pre-execution`, and uses only the
`trusted-native-launcher` domain. Replay re-derives these bytes from the rank joins;
there is no hand-authored identity file and no LAMMPS parsing in the generic
dynamic-binding layer. v0.1 packages are not silently upgraded because they lack
this source-bound generic projection.

The production-native process context consumed by this binding must target the
exact Slurm job-root cgroup with `target_and_descendants`. A context rooted at one
rank's task cgroup is valid only for that narrower capture and therefore cannot
support allocation-wide rank binding. This is a source-coverage requirement, not
a normalizer inference; an incomplete historical stream is never upgraded.

The live activation receipt therefore permits three fail-closed layouts. Existing
single-scope captures may bind process, filesystem, and network to one identical
path and numeric cgroup. The first native multi-rank layout binds process to an
exact `job_<id>` ancestor while filesystem and network remain together on the same
descendant `step_<id>/user/task_<id>` path and numeric cgroup. The new layout binds
process and filesystem together at the exact job root while network remains on
that canonical descendant task cgroup. No other mixed scope is compatible, and
each channel's activation record retains its own target rather than projecting the
process target onto the other channels.

The historical mixed layout is sufficient for exact process/rank binding but not
for complete filesystem or network reachability. Fresh job `14461` platform-
qualified the new filesystem layout: all four contexts named the exact job root
with descendant matching, replay retained 24,272 filesystem events with zero loss,
and the paired binding resolved all eight ranks. Its network receipt still
describes only the named task cgroup. A downstream package must bind either a
qualified descendant-aware job scope or the complete ordered set of preregistered
rank cgroups before network can be complete. A clean rank-zero stream is never
expanded to sibling ranks, and compatibility preconditions remain non-observations.

`ambit.production-distributed-node-evidence/v0.2` extends only the event-stream
membership boundary. Process and filesystem retain one node-wide entry; network
contains one ordered entry per contiguous node-local task ID, each binding its own
exact collector exit codes, output directory, and manifest digest. The trusted
rank callback publishes its subject before asking the resident supervisor to start
that session, and returns success only after the session is active and its scope
proof agrees. Transfer v0.2 stores these bytes under
`streams/network-service/rank-<local_task_id>/`; native import v0.3 accepts both the
sealed v0.1 single-network layout and the new v0.2 complete-rank layout without
rewriting either. Stream canonicalization v0.1 similarly replays each rank package
separately and retains `local_task_id` on every derived network result. This is a
coverage representation, not permission to merge DNS subjects or infer a missing
rank from another rank's stream.

`ambit.production-distributed-node-service/v0.2` replaces the v0.1 materialized
service configuration for this lifecycle. It adds the positive
`expected_local_task_count`, derived from the frozen scheduler task count and
allocated node count. The supervisor accepts unique callbacks in any order but
seals only when the observed IDs equal exactly `0..expected_local_task_count-1`.
This rejects missing trailing ranks that cannot be detected from the maximum
observed ID alone. The field supports arbitrary uniform `N`-node/`M`-rank-per-node
layouts; it is not evidence that high-`M` collector overhead has been calibrated.

`ambit.production-distributed-node-service/v0.3` adds the all-or-none frozen
workload-image, canonical-argv, and Apptainer-executable digests. Version v0.4 adds
an all-or-none `ProductionNativeSnapshotInputs` record that binds the credential
classification/configuration/implementation, device configuration/implementation,
and `scontrol` sources. The v0.2 profile has the same exact source set. These are
immutable inputs, not observations; the resident service stages them beneath the
private per-run root before taking live snapshots.

`ambit.production-distributed-node-evidence/v0.3` retains v0.2 rank-complete stream
semantics and adds exactly two live snapshot-package bindings in frozen order:
credential context then device accelerator. Transfer v0.2 verifies each package's
`SHA256SUMS`, transfers every covered file, and rejects partial or extra package
membership. Native import v0.4 accepts v0.3 node evidence only after independently
reconstructing both manifests on every node. Mixed node coverage fails closed.
Neither the frozen invocation triple nor these snapshots alone establishes
Apptainer invocation applicability or an R/G/A/E result.

The production-native device adapter scopes its snapshot with the exact
root-observed ready-rank cgroup path and numeric cgroup identity. This differs from
generic standalone capture, whose collector may prove scope through its own
`/proc/self/cgroup`: the resident production supervisor is a trusted system service
outside the workload cgroup, so its self-cgroup is never compatible workload
evidence. Job, numeric cgroup, and the single `job_<id>` path component must agree
before the path is passed to the existing v0.2 device snapshot producer. This is an
adapter correction and does not change the snapshot schema.
The same v0.2 source may contain a compact multi-node Slurm hostlist. Compatibility
requires bounded expansion with no malformed or duplicate members, membership of
the recorded batch host, and membership of the independently observed node taking
the snapshot. The former single-node equality check is incompatible with native
multi-node execution and is not part of the schema semantics.

`ambit.production-native-run-plan/v0.5` replaces v0.4's single
`apptainer_executable_sha256` with the canonical non-empty
`apptainer_executable_sha256s` set. The SIF and canonical in-container argv remain
singular. Native launch-evidence v0.4 and distributed-node-service v0.5 carry the
same set without inference. Live invocation observations remain v0.1 records and
store the one executable digest actually observed for each rank. Import accepts a
rank only when that observed digest is a member of the frozen set; v0.4 plans and
their singular field remain replayable without rewriting sealed evidence.

`ambit.production-native-run-plan/v0.6` additionally replaces the singular
`workload_command_argv_sha256` with canonical non-empty
`workload_command_argv_sha256s`. This represents the separately frozen primary and
restart-validation commands required by one admitted task; it is not a topology or
step-number inference. Launch evidence v0.5 and distributed-node-service v0.6 carry
both the command and Apptainer approved sets. Each v0.1 live invocation still
retains one exact observed command and executable digest. Native import v0.6 accepts
each observation only by set membership and preserves both approved sets; v0.4 and
v0.5 sources retain their original singular-command meanings.

The process-local invocation digest single-flight introduced after qualification
`-022` is not a schema migration. It coalesces only overlapping reads when path,
device, inode, mode, UID, GID, size, mtime, and ctime all agree, and discards the
result immediately after the in-flight observation completes. Each later step
therefore re-hashes and each callback still emits the same v0.1 invocation record.
Normalization and replay semantics are unchanged.

Downstream consumers must recognize v0.6 by its exact schema/status pair rather than
silently treating it as v0.5 or accepting arbitrary future versions. Stream
canonicalization, non-stream authority-source assembly, and live applicability all
accept v0.6 with `native-evidence-imported-live-applicability-not-measured`; their
derived schemas remain unchanged because command-set membership was already proved
and preserved by native import. Qualification `-024` exposed the previous omission
after a successful native import and replay; no sealed evidence is rewritten.

The production network ring increase after qualification `-023` is likewise not a
schema migration. The existing context already records
`ring_buffer_capacity_bytes`; the new source-bound production build truthfully
records 4,194,304 instead of 262,144, while historical evidence keeps its original
value. Any reservation failure still produces an unqualified terminal and cannot be
normalized away.

### Native LAMMPS resource-authority adapter

`ambit.lammps-native-resource-authority/v0.2` binds the exact manifests of one
replayed `ambit.lammps-native-stream-canonicalization/v0.1` package and one replayed
`ambit.lammps-native-rank-process-binding/v0.2` package. For every scheduler-derived
node it normalizes the sealed filesystem stream; for every declared local rank it
normalizes the corresponding network stream. The existing process binders and
multi-vertex projection rules retain unresolved and ambiguous operations rather
than assigning them by host, UID, path, or time proximity. The adapter accepts the
topology encoded by the upstream packages and does not freeze a node or ranks-per-
node count.

The v0.2 package additionally retains every normalized filesystem and rank-scoped
network operation stream under `normalized-operations/`, plus one canonical index
binding channel, node, optional local task, operation count, relative path, and
SHA-256. Creation and replay independently regenerate those streams. This is the
workload-adapter boundary needed by the subsequent generic resource-policy stage;
policy matching is not performed retrospectively against observation names.

The observation canonical bytes are independent of the materialization strategy. Production
creation and replay use a private SQLite spool keyed by observation record ID with a
second uniqueness constraint on source operation record ID. Each filesystem or rank
network partition is inserted and released before the next partition; operation and
package digests and final replay comparison are streamed. This preserves the exact
record-ID order and duplicate rejection of the original codec without an
all-observations in-memory copy. The spool is temporary implementation state, is not
part of the package, and cannot be used as evidence.

Its `authority-observations.jsonl` is a derived, immutable, replayable source for
resource authority only. The status
`native-resource-authority-observations-qualified` and coverage
`resource-policy-and-execution-observations-pending` deliberately do not claim that
process creation, container invocation, scheduler authority, federation,
reachability, or R/G/A/E evaluation is complete. Those sources must be assembled in
later bound stages.

The canonical process/container/scheduler projector now also accepts a canonical
set of verified task vertices while retaining the original single-vertex API as a
wrapper. A confirmed binding is promoted to the scientific task only when its exact
task vertex is a member of that set. Empty, duplicated, or noncanonical vertex sets
fail closed. This is the topology prerequisite for the next native execution-source
adapter; it does not itself turn an unbound controller operation into task authority.

### Native LAMMPS execution-authority adapter

`ambit.lammps-native-execution-authority/v0.2` binds the exact manifests of one
native import, canonical stream, rank/process binding, and non-stream authority
source package plus the exact scheduler normalizer. It maps each preserved native
Apptainer invocation into the generic v0.2 invocation observation only when one
exact process exec and verified task vertex agree. The existing operation
normalizer, binder, and multi-vertex projector then derive process and container
authority observations for the scheduler-selected topology.

Scheduler operation packages are independently replayed and retained as unresolved
controller observations. They are not assigned to the scientific task by path,
UID, process name, or timestamp proximity. Every scheduler observation record ID
covers its complete canonical content, and every package manifest and run identity
must agree with the authority source.

For `sched_process_exec`, projected `calling_task_pid` binds the kernel tracepoint's
`old_pid`, while `resulting_pid` binds its `pid`. They differ when a nonleader thread
execs and becomes the thread-group leader. The common event PID describes the
post-transition current task and must not substitute for `old_pid`. Native run
`-025` demonstrated this boundary with two Apptainer starter transitions on each of
four nodes; sequence membership, resulting PID, filename, and truncation all agreed.

The native invocation's `apptainer_sha256` is the canonical content identity only
for that exact PID/path/sequence-matched Apptainer exec. The runtime subject's
`executable_sha256` is sampled from `/proc/<pid>/exe` at a different lifecycle point.
It is neither required to equal the Apptainer digest nor admissible as a substitute.
Run `-025` had eight runtime-subject digests of `fabd65fe...` and eight invocation
digests of `97c9235c...`; zero pairs matched. This disagreement is a semantic boundary,
not evidence loss. All non-invocation exec events remain without canonical executable
content identity until a source captures and strongly binds their exact file bytes.
This content-identity promotion changes the production operation normalizer producer
version from `0.1` to `0.2`; record identities therefore cannot silently collide
with path-only v0.1 normalization.

The status `native-process-container-scheduler-observations-qualified` with coverage
`dynamic-bindings-federation-and-evaluation-pending` means only that these derived
observation sources replay exactly. It does not claim complete dynamic resource
binding, cross-channel federation, demonstrated reachability, or R/G/A/E results.

### Generic dynamic authority bindings and resource policy

`ambit.dynamic-authority-binding-plan/v0.2` is a workload-neutral pre-run input. It
binds the task-contract digest and declares every dynamic binding's source kind,
exact value projection, admitted trust domain, and latest permitted resolution
phase. Static exact, filesystem-policy, network-policy,
executable-set, and container-image-set entries must be complete at `pre-run`.
Controller, scheduler-allocation, and runtime-process inputs may be materialized only
where declared and never at `post-execution`.

`ambit.authority-resource-policy/v0.1` freezes filesystem byte-path scopes and access
modes plus network family, transport, canonical CIDR, port-range, and DNS-name
scopes. The document may be empty when a contract contains no file or network
selector; it is never populated from observations. Binary paths and names use
canonical base64 in JSON. Policy matching consumes
typed normalized operations before digest-only authority projection. The derived
`ambit.resource-policy-resolution/v0.1` retains the source operation identity and
records matched, outside-policy, unresolved-evidence, or ambiguous disposition.

`ambit.authority-resource-policy-package/v0.1` is the workload-neutral replay
boundary for that matching step. It consumes the closed, independently manifested
normalized filesystem and network operation set, the exact raw authority-observation
stream, the frozen policy, and complete dynamic bindings. It retains one canonical
resolution and one reprojected observation per source operation, including every
non-matched disposition; it never deletes an exercised operation or converts a path,
name, UID, or timestamp into authority. The package binds the exact resolver and
package implementations selected by the active Python loader, streams the large
observation source through a private indexed spool, and independently regenerates
both outputs. Missing, duplicated, extra, symlinked, changed, or unmanifested input
members fail closed. Its `resource-policy-resolved-federation-pending` status does
not establish cross-channel identity federation, workflow-clock ordering,
reachability, complete `G`, or any `R-G`/`G-R` result.
The summary reports each disposition separately; its optional aggregate is named
`nonmatched_count`, not `unresolved_count`, because an explicit outside-policy
observation is not missing evidence.

`ambit.trusted-binding-input-set/v0.2` carries authenticated post-allocation and
pre-execution values. `ambit.dynamic-authority-bindings/v0.2` binds those values to
the exact plan and contract with per-binding source artifact, digest, phase, and
trust domain. `ambit.dynamic-authority-binding-package/v0.2` embeds and independently
replays the plan, policy, task contract, trusted inputs, complete materialized
bindings, and the exact package implementation selected by the active Python
loader. Authority-observation packages are deliberately not an admitted source
kind. These schemas contain no LAMMPS topology, rank count, or workload identifier.

`ambit.production-native-identity-evidence-set/v0.1` remains the canonical typed
input for controller and runtime-process projections not contained in the native
run binding. Allocated addresses are no longer accepted from this supplemental
boundary: the generic producer requires run-binding v0.2 and projects its exact
scheduler-owned map under the separately admitted
`trusted-scheduler-allocation` domain. The generic native producer also replays native
run-plan v0.3 or later and rejects disagreement in run, task, authority-contract,
cluster, execution UID, attempt topology, or task count. The replayable
`ambit.production-native-authority-binding-input-package/v0.2` embeds all four
sources, the exact package and producer implementations, derived trusted-input set,
checksum manifest, and the distinct general run-binding and scheduler-address trust
domains.
It does not accept observed exercised operations as binding values and contains no
workload-specific topology.

The scientific pipeline treats this as an input-generation compatibility gate,
not a migration. Before any expensive derived stage, it requires the exact
root-owned run binding to be v0.2 and verifies unique canonical address coverage
equal to the allocated-node set. A v0.1 binding remains replayable under its own
schema but is ineligible for the current dynamic-authority measurement; no
post-execution source may fill the missing scheduler-owned values.

The v0.1 dynamic-binding schemas were local, unqualified implementation drafts.
They did not carry an exact value projection and are not accepted as v0.2 inputs;
changing that semantic boundary required a version increment rather than an in-place
wire-format mutation.

### Native executable-authority lifecycle schemas

`ambit.production-native-sensor-profile/v0.3` replaces the unreleased v0.2 active
profile and requires permission producer, successful-exec collector, successful-
exec BPF object, canonical mount set, and trust domain.
`ambit.production-distributed-node-service/v0.7` embeds that template separately
from the event-stream runtime.

`ambit.trusted-executable-authority-capture/v0.1` binds both raw streams, their
stderr files, and runtime provenance. The streams share run/host/boot/producer/job-
scope identity while retaining distinct loss accounting.
`ambit.production-distributed-node-evidence/v0.5` carries one separately named
authority observation; transfer and native import verify its manifest and every
covered byte. Promotion still requires the ambiguity-rejecting join with process
lifecycle evidence. The active lifecycle accepts no v0.1/v0.2 profile.

`ambit.trusted-executable-authority-qualification/v0.1` is a platform-calibration
result, not an operation or resource observation. It binds the exact producer,
BPF, cgroup-probe, workload, successful-executable, qualifier and orchestration
digests to one node/run. Its six cell dispositions cover success, permission then
failed exec, nonleader exec, loss accounting, mount coverage, and repeated-identity
ambiguity. The enclosing `SHA256SUMS` covers every retained byte except itself, and
the verifier recomputes both manifest coverage and cell equations. This schema can
admit the producer build after White Lion qualification; it cannot upgrade earlier
scientific evidence.

Producer readiness is outside the raw evidence schema but inside the qualified
lifecycle contract. Both v0.1 producers emit one fixed token and close the inherited
descriptor immediately. The coordinator reads through EOF, rejecting missing,
trailing, oversized, or producer-specific timeout responses before workload
release. A build that keeps the descriptor open is not compatible with the active
profile even if its eventual evidence stream would otherwise decode.
Cgroup scope paths use the canonical cgroup-filesystem representation rooted at
`/sys/fs/cgroup`. A hierarchy-relative value read from `/proc/<pid>/cgroup` must be
validated and projected into that namespace before comparison; suffix matching is
forbidden. The numeric cgroup identity is then read from that exact canonical
directory. Producer atomic publication occurs on node-local storage. Copying to NFS
is a separate preservation transition and requires complete checksum and semantic
replay before the shared package is published.
Permission-event multiplicity is not assumed to equal successful-exec multiplicity.
One successful dynamically linked exec can legitimately open both the requested
image and an interpreter at the permission boundary. Qualification matches the
committed success to an exact permission handle by device, inode, size and ctime,
proves the controlled failed executable by that identity plus SHA-256, and retains
all other permission handles as auxiliary observations. Auxiliary permissions are
never promoted to successful `process.execute` observations.
The successful-exec producer reads kernel-internal `dev_t` from `s_dev`; v0.1
canonicalization decodes it as `major = dev >> 20` and
`minor = dev & ((1 << 20) - 1)` before joining fanotify's userspace major/minor
identity. Qualification also requires at least one committed success whose
requested image resides on each declared watched mount. That image is a
digest-addressed, root-owned fixture below a non-user-writable NFS trust root; a
watch declaration without a corresponding execution is not coverage.
Zero-length stderr is a valid clean evidence member. Qualification manifest
construction and replay admit such a member only through the evidence-file policy;
executable, BPF, qualifier and orchestration inputs remain required to be nonempty.
Both policies retain regular-file, no-symlink, single-link, stable-identity,
ownership and write-safety checks.
The active unreleased native sensor profile v0.3 now carries an
`executable_authority_qualification` object. It binds the qualification run ID,
installed receipt and manifest paths and digests, and the qualified handoff,
successful-exec collector and successful-exec BPF digests. Profile staging replays
the complete preserved qualification package and requires its six cells, counts
and input digests before installing the receipt. Profiles without this exact object
or with a receipt/artifact disagreement fail closed.


## Stage P3b continuous filesystem capture

For a continuous profile selecting a 64 MiB or 128 MiB filesystem ring, the P3b native asynchronous writer reports a 64 MiB capacity in its v0.1 queue diagnostic. The replay verifier binds that value to the release profile. Earlier operating points retain the 16 MiB diagnostic check and existing record representation. [Filesystem delivery operating points](44_continuous_observation_storage.md#stage-p3b-filesystem-delivery-operating-points)

## 2026-12-05 — Stage E filesystem writer

Stage E admits the same filesystem event and terminal schemas. Writer pressure waits are an additive stderr diagnostic and carry no loss semantics. The P3b and candidate native writers reproduced the same ten sealed filesystem streams. [Writer qualification](../../review/isc27_v4/stage_e/writer/summary.md)

## Exact observed cgroup capture profile extension

A continuous observer candidate can include an `observed_cgroup` binding. The release identity covers the cgroup kind, subject, host, boot UUID and kernel cgroup ID. The profile supplies the same canonical subtree to every enabled collector. At startup the observer verifies the live cgroup identity before starting the capture. A separate filesystem cgroup is invalid for this profile. The scoped Slurm plugin and receiver admit notices only for the selected job and disable notices for a controller scope. Native channel record representations are unchanged. Existing profiles remain replayable and readers that reject unknown profile keys reject the extended profile.

## Stage F transitive scope

Stage F keeps the existing exact-cgroup profile and native successful-exec schema. The admission decision moves from a login-host assumption to the native job-ID edge from an admitted source. Live Slurm identity checks use the trusted pending dependency snapshot together with the running snapshot when a satisfied dependency has cleared. This changes neither the sealed event format nor the frozen question scores. Historical accepted captures remain replayable with their original bindings and source digests. [Offline replay](../../review/isc27_v4/stage_f/admission_replay.md)

## Option B rehearsal candidate — 11 December 2026

Review the [userspace collector and receipt changes, offline tests and outstanding platform checks](isc_option_b_rehearsal_review.md) before dispatch.

### Launcher receipt candidate

A trial declaring `launcher_binding_policy=observed-uid-v1` uses operator-owned launcher receipts, live scheduler snapshots, native launcher lifetimes and per-host resolved-object inventories. Numbered-step and allocation edges have independent decisions. A missing step edge leaves numbered-step call attribution unknown. The library check applies to E1 as well. Historical projections retain their original semantics. [Source requirements and evidence](../../review/isc27_v4/stage_campaign/launcher_binding/README.md)

## Launcher writable-location qualification — 2026-12-13

The observed-uid-v5 reader matches a native open to the writable-root inventory for the same host, boot, UID and mount namespace, sampled before exec. Existing argv and scheduler evidence identify a launcher input. A missing historical inventory leaves this guard unknown. The capture ABI is unchanged. [Qualification records and replay](../../review/isc27_v4/stage_campaign/writable_guard/REPORT.md)
