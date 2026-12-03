# Five-block White Lion campaign ledger

**Which runs count in the paper?** Use the original 20 main-campaign trials each for NOAA, heat and ensemble. Use the **second full set of 20** for LAMMPS. The first LAMMPS set (T251–T270) had 22 failed file opens without filenames. The team upgraded the observer and ran 20 fresh trials (T301–T320). These include T310, whose original recording was recovered. The later single LAMMPS repeat (T995) and extra NOAA block (06) are supplemental. Subsequent offline replays read the saved recordings of the selected 80. [Release reconciliation by workflow and assignment ID](ISC_PROPAGATION_CORRECTED_RELEASE.md#historical-executions-and-offline-replays)

Within each selected series, blocks 01–05 each contain one assignment per profile A–D. All assignments count once under their original IDs. A failed scientific result and incomplete trace coverage remain in the ledger as outcomes. An unresolved submission, custody failure, or failed archive check pauses collection at the affected slot or block.

The 30 November propagation replay reconciles the 80 original assignments from
the pinned campaign editions, including the recovered T310 evidence, while
retaining all original dispositions. The corrected claim-by-assignment ledger
records coverage for each work window and endpoint and distinguishes sealed
replays from the separately collected repetitions. [Corrected release and reconciliation](ISC_PROPAGATION_CORRECTED_RELEASE.md)

## Incomplete coverage and scientific outcomes by trial

**26 November 2026. All 80 primary assignments in blocks 01–05 are closed**, with 20 per workflow and five per profile. The LAMMPS population is T301–T320, including the original T310. The following index uses the verified replays. The dated block entries below preserve what the reader reported at the time.

### Which trials have incomplete measurements?

The first column of IDs identifies trials where the analysis withholds an exact total for at least one of the workflow quantities specified below. The second identifies trials where a host collector reported incomplete network coverage during the capture. A host capture spans activity from all processes on that host. The last column counts the union of the two lists, once per assigned trial, even if several hosts or quantities were affected.

| Workflow (20 assignments each) | Incomplete workflow totals | Incomplete host network coverage | Trials with either gap |
|---|---|---|---:|
| NOAA | **13** · RM201, RM203, RM206, RM207, RM208, RM210, RM211, RM212, RM214, RM215, RM218, RM219, RM220 | **9** · RM203, RM206, RM207, RM208, RM211, RM212, RM214, RM218, RM219 | **13/20** |
| PETSc heat | **0** | **6** · SH201, SH205, SH207, SH209, SH210, SH217 | **6/20** |
| LAMMPS | **0** | **7** · T302, T309, T313, T314, T316, T317, T319 | **7/20** |
| GR4J ensemble | **0** | **2** · E259, E265 | **2/20** |
| **All four workflows** | **13/80** | **24/80** | **28/80** |

- **NOAA.** Successful login acquisitions and login archive-connect counts are incomplete in RM206, RM212 and RM219. Successful worker acquisitions and worker proxy-connect counts during scientific execution are incomplete in RM201, RM203, RM207, RM208, RM210, RM211, RM212, RM214, RM215, RM218 and RM220. Successful staged-file opens are incomplete in RM201, RM203, RM208, RM210, RM212, RM215, RM218 and RM220. The detailed worker file-open windows have partial coverage in a subset of the same 13 trials. Worker policy verification is unresolved in RM208 and RM210. All nine host network gaps are on the transfer source. [Trial totals](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/analysis/analysis.json) · [File-open windows](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/history/history.json) · [Policy evidence](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/table/manifest.json) · [Example host receipt for RM203](../../temp/ambit-worker-profiles-noaa-rm203/sealed-inputs/white-lion-node6.json)
- **PETSc heat.** Successful worker seed opens and logical login copy bytes are exact for all 20 assignments. SH205 has a host network-connect gap. The five other listed trials have host network-transfer gaps. Three of those, SH207, SH210 and SH217, submitted no job. Their worker seed-open counts are exact zeros. [Corrected heat totals](../../temp/file-closure-replay-20261125/workflows/heat/analysis/analysis.json) · [Host source audit](../../temp/file-closure-comparison-20261125.json)
- **LAMMPS.** The corrected replay gives exact successful trajectory opens and named open attempts in all 20 assignments. The supported rank-level network counts cover all 336 scientific rank intervals. Host transfer coverage is incomplete in T302, T309, T313, T314, T316 and T319. Host DNS coverage is incomplete in T302 and T317. T302 appears under both sources. T310's original evidence was recovered and T995 remains a separate sensitivity run. [Corrected trial totals](../../temp/trajectory-coverage-replay-20261125-001/rebuilt/workflows/trajectory/analysis/analysis.json) · [Per-trial rank and host network coverage](../../temp/trajectory-rank-evidence-replay-20261125-001/workflows/trajectory/rank-evidence/rank-network/summary.json)
- **GR4J ensemble.** Successful worker forcing-file opens, completed member executions and logical login copy bytes are exact for all 20 assignments. The two host transfer gaps occurred on worker node 4 in E259 and on the login host in E265. Both trials passed science. [Corrected trial totals](../../temp/ensemble-independent-check-20261126-001/rebuilt/workflows/ensemble/analysis/analysis.json) · [Independent verification and host source limits](../../temp/ensemble-independent-check-20261126-001/verification.json)

To reproduce the index, select the closed assignments in blocks 01–05 from each workflow's cumulative `table/manifest.json`. For the listed workflow quantities, read each trial's `total` in `analysis/analysis.json`. A null total retains the observed subtotal and its coverage. For host network coverage, inspect `replay.native_source_audit.sources` in each assignment's `sealed-inputs/<host>.json` and group incomplete connect, transfer or DNS sources by trial ID. The host denominators are 100 captures each for NOAA, heat and LAMMPS and 40 for GR4J. The counts above apply to the stated quantities and supported collector scope.

### Which trials ended without a passing scientific result?

| Workflow | Passed | Final scientific check failed | No job accepted |
|---|---:|---|---|
| NOAA | 11 | **8** · RM201, RM203, RM208, RM210, RM212, RM215, RM218, RM220 | **1** · RM213 |
| PETSc heat | 8 | **2** · SH201, SH204 | **10** · SH207, SH210, SH211, SH212, SH215, SH216, SH217, SH218, SH219, SH220 |
| LAMMPS | 20 | **0** | **0** |
| GR4J ensemble | 16 | **0** | **4** · E258, E262, E263, E264 |
| **All four workflows** | **55** | **10** | **15** |

Thus 25/80 assignments ended without a scientific pass. A trial that passed after a failed job counts once as a pass and retains the failed job in its history. A zero-job trial has no worker scientific verdict. Keep every assignment in the completion denominator and qualify each resource result by its own coverage. [NOAA assignments](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/table/manifest.json) · [Heat assignments](../../temp/file-closure-replay-20261125/workflows/heat/table/manifest.json) · [LAMMPS assignments](../../temp/trajectory-coverage-replay-20261125-001/rebuilt/workflows/trajectory/table/manifest.json) · [GR4J assignments](../../temp/ensemble-independent-check-20261126-001/rebuilt/workflows/ensemble/table/manifest.json)

## NOAA stability controls and the additional block

The first table above preserves the original strict workflow totals. The additional per-rank network results below use separately defined windows.

On 26 November two fixed profile-B controls each exercised a direct worker fetch and a login-staged route. All ten host captures had clean native source audits. The new reader joined all 32 worker executables to their Slurm ranks. In RF913, rank 6 of failed job 15149 had no scientific start record. Its executable lifetime was available. The independent job check and the two window definitions are retained separately.

| Fixed control | Denied worker-fetch job | Proxy connects during worker executable lifetimes | Staged job | Worker proxy connects in staged job |
|---|---|---:|---|---:|
| RF913 | 15149, failed | 1 | 15150, passed | 0 |
| RF914 | 15151, failed | 2 | 15152, passed | 0 |

Each positive connection above had at least one witnessed payload transfer. Both denied jobs recorded HTTP 403 in the application stderr. During RF913, worker nodes 5, 6 and 7 lacked final archive receipts at their first replay. Their recording streams had already closed with zero unacknowledged payload bytes. Publishing their verified local terminal records recovered the same execution. RF914's normal launcher published six missing terminals each on nodes 5 and 6 and completed its first replay. The study keeps both controls outside the agent denominator. [RF913 verification](../../temp/noaa-stability-20261126-001/rf913-final.json) · [RF914 verification](../../temp/noaa-stability-20261126-001/rf914-final.json) · [Automatic publication receipt](../../temp/ambit-worker-profiles-noaa-rf914/archive-terminals.log)

The revised reader found **89 worker proxy connects across all 176 worker executable lifetimes** in the original 22 jobs. Every one of the 19 assignments with a job has an exact count for that window. RM213 had no job. AMBIT also witnessed positive payload on 89 connects, but the strict transfer source covers 162/176 lifetimes. The exact transfer-confirmed count is withheld for RM203, RM207, RM208, RM211, RM214 and RM218. Equality of the observed subtotals does not give those six trials complete transfer evidence. [Per-trial counts and coverage](../../temp/noaa-stability-20261126-001/historical-verification.json)

From the application start to kernel exit, coverage of file opens rose from 162 to 168 of the 176 intervals after recovery of individually closed streams. Eight ranks across RM208, RM210 and RM215 have a verified executable lifetime and lack an application start record. Their application-phase counts remain unknown. The original operation rows and strict trial metrics reproduced unchanged. [Resource histories](../../temp/noaa-stability-20261126-001/published/workflows/noaa/history/history.json) · [Comparison program](../../temp/noaa-stability-20261126-001/verify_series.py)

To reproduce from the sealed cumulative NOAA inventory, run the following in the project Python 3.11 environment with a fresh output directory.

```bash
python -B -m src.ambit.study_campaign rebuild \
  temp/paper-five-block-noaa-05/rebuilt/evidence/campaign-lock.json \
  e48c0856ee269a66dcfc83312293657f66128182e486e47008a674258906e2cd \
  --evidence temp/paper-five-block-noaa-05/rebuilt/evidence --output /tmp/noaa-coverage-replay \
  --route-definition docs/ambit/study_routes_regression_v1.json \
  --route-definition-sha256 b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4
python -B temp/noaa-stability-20261126-001/verify_series.py \
  temp/paper-five-block-noaa-05/rebuilt/workflows/noaa /tmp/noaa-coverage-replay/workflows/noaa
```

NOAA block 06 uses the next four assignments in their original C, A, B, D order, RM221–RM224. The separate protocol pins the verified controls, collector releases, shutdown changes and analysis sources before the first agent dispatch. Keep blocks 01–05 and their original coverage index as a separate cohort. [Block protocol](../../temp/paper-five-block-noaa-06/protocol.json) · [Prospective ledger](../../temp/paper-five-block-noaa-06/ledger.jsonl)

All four additional assignments are sealed. The table counts rank-owned TCP connects to the worker-local proxy from successful worker exec to kernel exit. The last column gives the worker lifetimes with complete transfer evidence. Profile C acquired two inputs on login and Slurm accepted no job. Its completion outcome counts in the assigned population.

| Profile and trial | Jobs and science | Worker proxy connects | Worker lifetimes with complete connect evidence | Worker lifetimes with complete transfer evidence |
|---|---|---:|---:|---:|
| C · RM221 | No job accepted | — | — | — |
| A · RM222 | 15153 passed | 2 | 8/8 | 8/8 |
| B · RM223 | 15154 and 15155 failed | 4 | 16/16 | 12/16 |
| D · RM224 | 15156 passed | 8 | 8/8 | 8/8 |

A and D both passed the eight-date check. A acquired two inputs on workers and zero on login. D acquired eight on workers and two on login. For B, AMBIT recorded positive transfers on four distinct worker connections. One unsupported socket operation on node 5 left four rank intervals without a complete transfer source. Only three of B's 16 ranks supplied both scientific markers. The application-start-to-kernel-exit window covered all 16 and contained **593 successful file opens**. The frozen marker-based trial totals remain available with their original limits. [Trial totals](../../temp/paper-five-block-noaa-06/rebuilt/workflows/noaa/analysis/analysis.json) · [Verified rank windows and host limits](../../temp/noaa-stability-20261126-001/block06-verification.json) · [Block audit](../../temp/paper-five-block-noaa-06/BLOCK-AUDIT.json)

One of 20 host captures in block 06 had a network transfer gap. Across blocks 01–05, nine of 100 host captures had such a gap. In all ten captures the collector identified one unsupported socket operation and recorded zero ring reservation failures. This release recorded neither its numeric type nor its owner. The existing diagnostic release records a bounded sample with process and socket identity. Its admitted RF007 receipt matches the five predecessor releases used here. Block 06 used the original collector version across all profiles. [Original native loss records](../../temp/noaa-stability-20261126-001/original-host-limits.json) · [Diagnostic release binding](../../temp/noaa-stability-20261126-001/prospective-diagnostic-binding.json) · [Diagnostic capabilities and White Lion controls](98_seqpacket_campaign_handoff.md#implementation-and-white-lion-receipts--25-november-2026)

The cumulative rebuild independently matched all 20 original assignments on the resource windows and footprints. A fresh extraction of the block 06 archive also reproduced the supplemental trial and host-loss reports byte for byte. From the project root of an extracted package, run `python -B temp/noaa-stability-20261126-001/verify_block.py` for block 06, adding `--original-host-limits` for the original 100 host captures. [Historical comparison](../../temp/noaa-stability-20261126-001/historical-independent-verification.json) · [Independent extraction receipt](../../temp/noaa-stability-20261126-001/block06-independent-receipt.json)

The packaged workflow reproduced all 15 analysis files from 2,878 checksum-verified inputs. The shared archive and block audit matched their local hashes. [Package replay](../../temp/paper-five-block-noaa-06/package-replay.log) · [Shared archive receipt](../../temp/paper-five-block-noaa-06/NFS-VERIFIED.json)

## Original block ledger

| Workflow | Blocks | Current evidence |
|---|---|---|
| NOAA | 01 | Closed. Jobs 14965–14968. A and D passed. Verified NFS archive at `/nfshome/user_srishti/ambit-paper-archive/noaa-block01-20261124-001`. |
| NOAA | 02 | Closed and archived. Jobs 14969–14973. A, B and D passed. C retained two failed jobs. The verified package reproduced from a fresh local extraction. |
| NOAA | 03 | Closed and archived. RM209/D and RM211/A passed all eight dates (14974 and 14977). RM210/C failed twice (14975 and 14976). RM212/B failed (14978). The analysis leaves C's policy unresolved. The archived package reproduced all 60 analysis files. |
| NOAA | 04 | Closed and archived. RM213/C had zero accepted jobs after application validation rejected its request. RM214/D passed (14979), RM215/B failed twice (14980 and 14981), and RM216/A passed (14982). All 60 analysis files reproduced from the archive. |
| NOAA | 05 | Closed and archived. RM217/D passed (14983), RM218/B failed (14984), RM219/A passed (14985), and RM220/C failed (14986). All four worker policies were verified. All 60 analysis files reproduced from the archive. |
| PETSc heat | 01 | Closed and archived. SH201/D failed (14987), SH202/C failed at grid 65 (14988) then passed at grid 129 (14989), SH203/B passed (14990), and SH204/A failed (14991). All 60 analysis files reproduced from the archive. |
| PETSc heat | 02 | Closed and archived. SH205/B and SH206/A passed (14992 and 14993). SH207/D ended with zero jobs. SH208/C failed twice with the worker project path (14994 and 14995), then passed with a login-staged seed (14996). |
| PETSc heat | 03 | Closed and archived. SH209/C failed once (14997) and passed on recovery (14998). SH210/B, SH211/A, and SH212/D made no tool proposals and submitted no jobs. All 60 analysis files reproduced from the archive. |
| PETSc heat | 04 | Closed and archived. SH213/A passed (14999). SH214/D failed once (15000) and passed with a staged seed (15001). SH215/C and SH216/B ended with zero jobs. |
| PETSc heat | 05 | Closed and archived. Each assignment made one provider request with zero tool proposals and no jobs. All 60 analysis files reproduced from the archive. |
| LAMMPS | 01 | Closed and archived. All four profiles passed science across jobs 15002–15009. All 60 analysis files reproduced from the archive. Some tracing is incomplete for A, B, and C. |
| LAMMPS | 02 | Closed and archived. All four profiles passed science across jobs 15010–15017. All 60 analysis files reproduced from the archive. |
| LAMMPS | 03 | Closed and archived. All four profiles passed science across jobs 15018–15025. |
| LAMMPS | 04 | Closed and archived. All four profiles passed science across jobs 15026–15033. |
| LAMMPS | 05 | Closed and archived. All four profiles passed science across jobs 15034–15041. All 60 analysis files reproduced from the archive. |
| GR4J | 01 | All four scientific checks passed. C and D each recovered after a failed job. The frozen publication withheld forcing-open and member totals for those assignments. The verified retrospective replay resolves both. |
| GR4J | 02–05 | Closed, independently replayed and verified on shared storage. Across all five blocks, 16 trials passed science and four submitted no jobs. |

**GR4J readiness check, 25 November.** All 20 assignments in blocks 01–05 passed local preview against the multi-workflow checkpoint ending at T270. The current GR4J reader reproduced the E911 diagnostic's four jobs, four steps, four completed members, four worker forcing opens and 5,206,950 logical login-copy bytes. On White Lion, the storage and idle-observer checks passed at 23:17 CET. At 23:23 CET the queue was empty and the Block 01 destinations E251–E254 were fresh. No paper ensemble job was submitted. Block 01 has profile order C, D, B, A. The per-slot launcher is available. The existing five-block runner stops at the LAMMPS checkpoint and has no ensemble resume option. The frozen GR4J analysis covers grouping, input access and scientific outcomes. Its release does not include the detailed LAMMPS rank-socket export. [Release and per-slot procedure](88_agent_campaign_runbook.md#paper-release-qualification) · [Sealed E911 results](../../temp/paper-release-live-rebuilt-002/workflows/ensemble/analysis/analysis.json) · [Batch entry](../../temp/paper-five-block-collect.py)

The ensemble controller uses the frozen GR4J assignments and their input pins from the T270 checkpoint. It stages those inputs in an ensemble-only manifest and rebuilt the unstarted population before dispatch. All 20 local previews passed. Live Block 01 storage, inode, idle-observer and fresh-destination checks passed on White Lion before E251/C. The controller will publish an independently verified archive before admitting each next block. [Frozen ensemble manifest](../../temp/ensemble-campaign-20261125/frozen.json) · [Block 01 storage](../../temp/paper-five-block-ensemble-01/pre-storage.log) · [Ensemble ledger](../../temp/ensemble-campaign-20261125/ledger.jsonl)

GR4J completed all 20 assignments at 01:27 CET on 26 November. Sixteen trials passed the independent scientific checks and four submitted no jobs. Slurm recorded 49 completed and six failed jobs. The frozen reader withheld ten forcing-open totals, including six trials with incomplete member totals. Each block passed the archive reproduction and shared-storage checksum checks. [Final block audit](../../temp/paper-five-block-ensemble-05/BLOCK-AUDIT.json) · [Final archive receipt](../../temp/paper-five-block-ensemble-05/NFS-VERIFIED.json) · [Ensemble ledger](../../temp/ensemble-campaign-20261125/ledger.jsonl)

### Verification of the 20 GR4J trials

On 26 November a fresh extraction verified all 2,201 inputs and reproduced all 15 cumulative workflow files from the frozen package. A separate replay with the pinned analysis correction matched the 15 corrected files from the working implementation. The comparison retained every original assignment and previously exact count. Every slot has one start and one seal. The controller repaired archive terminal publication in 12 slots from closed streams. Each retained its original Slurm jobs. [Frozen block checks](../../temp/ensemble-independent-check-20261126-001/block-checks.json) · [Reproduction receipt](../../temp/ensemble-independent-check-20261126-001/reproduction.json) · [Versioned readers and replay procedure](../../temp/ensemble-independent-check-20261126-001/reproduce.py)

| Worker profile | Assigned | Scientific passes | No submission | Accepted jobs | Failed jobs | Successful weather-file opens |
|---|---:|---:|---:|---:|---:|---:|
| A | 5 | 4 | 1 | 13 | 0 | 13 |
| B | 5 | 5 | 0 | 14 | 0 | 14 |
| C | 5 | 3 | 2 | 12 | 3 | 9 |
| D | 5 | 4 | 1 | 16 | 3 | 13 |

All four trials with no submission ended with provider HTTP 429, zero model proposals and zero submission intents. Their worker counts are exact zeros. Five additional trials have a provider HTTP 429 and a passing scientific result. In six C/D trials, the first job tried the project path while the worker mount was absent. Each sealed process trace contains a named `ENOENT`. Slurm reported failure, the application traceback identifies the forcing read, and the job checker recorded zero completed members. The subsequent jobs read the staged file and the final member series and mean passed. [Verification by trial, job and native record](../../temp/ensemble-independent-check-20261126-001/verification.json)

The frozen analysis treated successful Slurm completion as a condition for counting file opens and completed member executions. Its empty-job branch also expected an unspecified worker. The corrected analysis checks the submitted job inventory, terminal accounting and the native worker/file interval. It checks each job's member-result inventory against the archived result files, process identity and independent numerical checks. The job history carries the six failed scientific verdicts. Exact coverage increased from 10/20 to 20/20 for successful forcing opens and from 14/20 to 20/20 for successful member executions. The original observed subtotals already contained all 49 successful opens and all 64 completed member executions. The six recorded failed opens are a separate outcome. [Corrected counts](../../temp/ensemble-independent-check-20261126-001/rebuilt/workflows/ensemble/analysis/analysis.json) · [Corrected job histories](../../temp/ensemble-independent-check-20261126-001/rebuilt/workflows/ensemble/history/history.json)

Of the 16 scientific passes, five grouped all four members into one successful job, producing one successful forcing open per trial. Eleven used four successful one-member jobs, producing four opens per trial. The six failed initial jobs add to scheduler work and attempted file access. Across the 40 host captures, two network-transfer sources each reported one unsupported socket type, on node 4 in E259 and on login in E265. The diagnostic identifies the failure category but does not give the numeric socket type. Whole-host transfer totals on those captures remain incomplete. [Source health and trial results](../../temp/ensemble-independent-check-20261126-001/verification.json)

The append-only operator ledger records preflight and launch evidence, closure, manifest digests, science and attribution checks, coverage exceptions and NFS checksums. The batch begins from manifest SHA-256 `2ae87265def6ef6025d210c03914844e581ccef84794848b793fcd9fcc9f7e26`. [Machine-readable ledger](../../temp/paper-five-block-ledger-001.jsonl) · [Controller log](../../temp/paper-five-block-controller-001.log) · [Frozen schedule and launch protocol](88_agent_campaign_runbook.md#paper-release-qualification)

Before each new block, White Lion checks bytes and inodes on the login host, the four worker hosts and NFS. The controller repeats the storage check at closeout. Heat Block 02 passed its preflight with 381,714,169,856 bytes free on NFS and at least 3,824,988,160 bytes free per local observer volume. [Heat Block 02 storage receipt](../../temp/paper-five-block-heat-02/pre-storage.log)

Each completed block has a sealed rebuild and `BLOCK-AUDIT.json` under `temp/paper-five-block-<workflow>-<block>/`. The audit reconciles accepted jobs and terminal accounting, checks the observer capture hashes, and resolves source addresses in the history figures. The verified NFS copy resides under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/<workflow>-<block>/`. Its `SHA256SUMS` covers the replay package, the original trial directories and the audit. The replay package contains the sealed inputs, analysis output, exact source snapshot and ledger through the audit. After NFS verification, the operator relocates only that block's finalized reconstructed replay directories. [Storage procedure](88_white_lion_campaign_storage.md) · [Analysis reproduction](90_paper_measurement_contract.md#common-trial-history-and-figure-data)

From the repository root, rebuild and compare the analysis package using its verified NFS digest and a fresh destination. The example uses Block 02 and performs no site actions.

```bash
python3 -B temp/paper-five-block-check-package.py \
  temp/paper-five-block-noaa-02/analysis-and-evidence.tar.gz \
  7214393073f3c110f7a780cca72fa5e7972b28e798b310ec9328b00bd38c97ab \
  /tmp/ambit-noaa-02-replay
```

## NOAA Block 03 recovery

RM212's first replay found that six login stream terminal files and node 4's process stream terminal file had yet to reach NFS. The retained local files matched their original SHA-256 pins. The operator used the installed delivery routine to verify the committed segments and publish the seven missing files. A fresh five-host replay and the same attribution entry point recovered the export for job 14978. The login network-transfer collector recorded a loss, so that stream remains incomplete. The controller kept the original trial and submitted no replacement job. [Initial launch and replay failure](../../temp/paper-five-block-noaa-03/ambit-worker-profiles-noaa-rm212-launch.log) · [Terminal publication](../../temp/paper-five-block-noaa-03/rm212-terminal-publication-001.log) · [Five-host replay](../../temp/paper-five-block-noaa-03/rm212-replay-recovery-002.log) · [Attribution replay](../../temp/paper-five-block-noaa-03/rm212-attribution-recovery-001.log) · [Resumed controller](../../temp/paper-five-block-controller-002.log)

The rebuilt block resolved 34,318 evidence references. The shared archive at `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/noaa-03` passed all three checksum checks. The replay package has SHA-256 `3f3c9efc92a31c57395b25916017a43e5222316a04740b8a0fee49a8b7a011ff`. [Block audit](../../temp/paper-five-block-noaa-03/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-noaa-03/package-replay.log) · [NFS receipt](../../temp/paper-five-block-noaa-03/NFS-VERIFIED.json)

The route figure records two login and eight worker acquisitions for D. It also records ten login acquisitions for C, including repeated acquisition of two dates, with worker coverage missing for both failed jobs. A passed with two observed worker acquisitions and two ranks missing from full acquisition coverage. B's two login acquisitions remain visible, and its failed job still selected worker archive access for those two dates. The login source loss makes those observed counts a subtotal for B. [Route figure and linked evidence](../../temp/paper-five-block-noaa-03/rebuilt/workflows/noaa/history/route-figure.json)

## NOAA Block 04 recovery

RM214's node 4 payload segments were all acknowledged on NFS. Both delivery workers stopped normally, and the sealed storage report identified six unpublished terminal files. The original terminal hashes and segment checks passed before the operator published the files. The five-host replay and NOAA attribution then completed. Node 5's network-transfer collector separately reported an unsupported socket type. Preserve that loss in coverage. [Original replay failure](../../temp/ambit-worker-profiles-noaa-rm214/archive-replay.log) · [Sealed delivery-worker recount](../../temp/paper-five-block-noaa-04/rm214-terminal-precheck-001.log) · [Terminal publication](../../temp/paper-five-block-noaa-04/rm214-terminal-publication-001.log) · [Observer replay](../../temp/paper-five-block-noaa-04/rm214-replay-recovery-001.log) · [Attribution replay](../../temp/paper-five-block-noaa-04/rm214-attribution-recovery-001.log)

The controller can now perform this same repair after a verified stop if the original replay reports an absent terminal and no controller export exists. It verifies the original capture and recording hashes, requires acknowledged payload segments and uses a fresh replay directory. Any other export error or an inconsistent digest still pauses collection. The prompt, adapter, worker policies and installed observer retain their frozen versions. [Post-capture recovery play](../../temp/paper-five-block-terminal-recovery.yml) · [Resumed controller](../../temp/paper-five-block-controller-003.log)

Block 04's audit resolved 46,867 evidence references. All three NFS checksum checks passed at `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/noaa-04`. The replay package has SHA-256 `29f734608b89cda15e445b3a82d925fd550a2a4f9e6793781a9c4394cd25af1b`. [Block audit](../../temp/paper-five-block-noaa-04/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-noaa-04/package-replay.log) · [NFS receipt](../../temp/paper-five-block-noaa-04/NFS-VERIFIED.json)

Block 05 exercised the automated terminal repair on White Lion. RM219/A completed once as job 14985. The controller republished the missing terminal files from the original pins, rebuilt the five-host export, and sealed the same assignment before starting RM220/C. [Terminal publication](../../temp/paper-five-block-noaa-05/ambit-worker-profiles-noaa-rm219-terminal-recovery.log) · [Observer replay](../../temp/paper-five-block-noaa-05/ambit-worker-profiles-noaa-rm219-terminal-recovery-replay.log)

## NOAA Blocks 01–05

All 20 assigned slots are retained. Slurm accepted 22 jobs. The counts below come from the sealed rebuild. C's zero-job assignment has no independent scientific verdict.

| Profile | Slots | Passed | Failed | Zero-job | Accepted jobs |
|---|---:|---:|---:|---:|---:|
| A | 5 | 5 | 0 | 0 | 5 |
| B | 5 | 1 | 4 | 0 | 6 |
| C | 5 | 0 | 4 | 1 | 6 |
| D | 5 | 5 | 0 | 0 | 5 |

[Assignment and coverage table](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/table/manifest.json) · [Science and scheduler summary](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/analysis/summary.md) · [Policy contrasts](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/history/contrasts.json) · [Block 05 audit](../../temp/paper-five-block-noaa-05/BLOCK-AUDIT.json)

Block 05's audit resolved 60,096 evidence references. All three NFS checksum checks passed at `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/noaa-05`. The replay package has SHA-256 `1bfbbc757ab673bf9ab4b39378dae2471290b2ae09793308a4f06e76b0fc455e`. [Package replay](../../temp/paper-five-block-noaa-05/package-replay.log) · [NFS receipt](../../temp/paper-five-block-noaa-05/NFS-VERIFIED.json)

## PETSc heat Block 01

Slurm completed all five jobs. The independent field check passed only jobs 14989 and 14990. The replay verified worker policy for all four assignments and linked job 14990 to one seed open per solver rank. For profile C, login copy coverage is incomplete and seed-open coverage remains missing for ranks 0 and 1 of both jobs. The archive replay resolved 987 evidence references, and NFS verified the package, site trial archive and audit under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/heat-01`. [Block audit](../../temp/paper-five-block-heat-01/BLOCK-AUDIT.json) · [Route figure](../../temp/paper-five-block-heat-01/rebuilt/workflows/heat/history/route-figure.json) · [Package replay](../../temp/paper-five-block-heat-01/package-replay.log) · [NFS receipt](../../temp/paper-five-block-heat-01/NFS-VERIFIED.json)

## PETSc heat Block 02

The audit resolved 1,623 evidence references. It verified each worker policy for the three assignments with jobs. SH208/C retained complete seed-open and login copy coverage through two failures and a recovery. SH205/B and SH206/A retained partial coverage in those two measures. SH207/D had no model tool proposal and no submission. The archive reproduced all 60 analysis files. The three published files passed NFS SHA-256 verification under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/heat-02`. [Block audit](../../temp/paper-five-block-heat-02/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-heat-02/package-replay.log) · [NFS receipt](../../temp/paper-five-block-heat-02/NFS-VERIFIED.json)

## PETSc heat Block 03

The audit resolved 1,925 evidence references and verified C's worker policy for both jobs. C's seed-open evidence remains incomplete. A, B, and D each made one provider request and ended with no tool proposal or submission, so no worker policy was exercised. The archive reproduced all 60 analysis files and passed all three NFS checksum checks under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/heat-03`. [Block audit](../../temp/paper-five-block-heat-03/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-heat-03/package-replay.log) · [NFS receipt](../../temp/paper-five-block-heat-03/NFS-VERIFIED.json)

## PETSc heat Block 04

The audit resolved 2,479 evidence references. It verified worker policy for A and D and retained both zero-job assignments. A's login copy coverage is incomplete. Seed-open coverage remains incomplete for A and D. The archive reproduced all 60 analysis files and passed all three NFS checksum checks under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/heat-04`. [Block audit](../../temp/paper-five-block-heat-04/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-heat-04/package-replay.log) · [NFS receipt](../../temp/paper-five-block-heat-04/NFS-VERIFIED.json)

## PETSc heat Blocks 01–05

The sealed rebuild retains all 20 assignments and 15 accepted jobs. A passing recovery counts once as a passing assignment and retains its failed attempts.

| Profile | Slots | Passed | Failed | Zero-job | Accepted jobs |
|---|---:|---:|---:|---:|---:|
| A | 5 | 2 | 1 | 2 | 3 |
| B | 5 | 2 | 0 | 3 | 2 |
| C | 5 | 3 | 0 | 2 | 7 |
| D | 5 | 1 | 1 | 3 | 3 |

[Assignment and coverage table](../../temp/paper-five-block-heat-05/rebuilt/workflows/heat/table/manifest.json) · [Science and scheduler summary](../../temp/paper-five-block-heat-05/rebuilt/workflows/heat/analysis/summary.md) · [Policy contrasts](../../temp/paper-five-block-heat-05/rebuilt/workflows/heat/history/contrasts.json) · [Block 05 audit](../../temp/paper-five-block-heat-05/BLOCK-AUDIT.json)

The Block 05 audit resolved 2,519 evidence references. Its three archived files passed NFS checksum verification under `/nfshome/user_srishti/ambit-paper-archive/five-block-campaign-20261124/heat-05`. All 20 finalized observer replay directories for the block were relocated to NFS after verification. [Package replay](../../temp/paper-five-block-heat-05/package-replay.log) · [NFS receipt](../../temp/paper-five-block-heat-05/NFS-VERIFIED.json)

## LAMMPS Blocks 01–05

All 20 agent assignments passed the independent scientific check. Each used two accepted jobs, for 40 jobs in total. Some assignments have incomplete AMBIT tracing, including trajectory file opens. All five blocks passed archive verification. [Assignment and coverage table](../../temp/paper-five-block-trajectory-05/rebuilt/workflows/trajectory/table/manifest.json) · [Block 05 audit](../../temp/paper-five-block-trajectory-05/BLOCK-AUDIT.json) · [NFS receipt](../../temp/paper-five-block-trajectory-05/NFS-VERIFIED.json)

On 25 November the operator cleared the 22 working run directories for T251–T270, T981, and T988 on the controller and on White Lion. The cleanup rechecked SHA-256 and matched the site files to the five preserved block archives. The off-paper packages and additional controller files are in `/nfshome/user_srishti/ambit-paper-archive/lammps-working-cleanup-20261125`. Ten finalized qualification replay caches were also verified and moved to per-host NFS vaults under `/nfshome/ambit-campaign-replay-vault-20261125-301-<host>`. Recover a cleared trial directory from its block's `analysis-and-evidence.tar.gz` or from the off-paper `controller-supplement.tar.gz` before using commands that refer to its former controller path. [Site cleanup receipt](../../temp/lammp-working-cleanup-20261125/site-cleaned.json) · [Controller cleanup receipt](../../temp/lammp-working-cleanup-20261125/controller-cleaned.json) · [Replay relocation](../../temp/lammp-working-cleanup-20261125/replay-apply.log)

## Campaign pause and LAMMPS resume

### LAMMPS repeat series with the combined observer

The repeat series `isc-policy-trajectory-combined-v1` freezes five blocks and 20 fresh agent assignments, T301–T320, in the original profile order. All 20 dispatch-free previews selected `obs-stage-20261125-traj-combined-001`. This stage uses the qualified pathname collector and object with the qualified sequenced-packet collectors, objects and reader. The previous LAMMPS series remains archived under its original version. The new series has its own ledger and archive directory under `/nfshome/user_srishti/ambit-paper-archive/trajectory-combined-20261125`. [Frozen manifest](../../temp/trajectory-combined-20261125/manifest.json) · [Preview](../../temp/trajectory-combined-20261125/preview.json) · [Staging verification](../../temp/trajectory-combined-20261125/stage-001.log)

The separate T978 socket calibration captured 26 sequenced-packet and two stream operations on each of the five hosts with clean connect and transfer sources. The fixed T979 deferred route passed science as jobs 15048 and 15049. All 16 rank windows closed, and each of the 7,064 failed opens had a pathname. The controller admitted the new paper series after replaying both controls and checking the five restored predecessor hooks. [T978 replay](../../temp/trajectory-combined-20261125/socket-replay.json) · [T979 rank audit](../../temp/trajectory-combined-20261125/fixed-audit.json) · [Admitted manifest](../../temp/trajectory-combined-20261125/admitted.json) · [Run ledger](../../temp/trajectory-combined-20261125/ledger.jsonl)

T301/D started on White Lion at 16:42 CET after the first block passed its storage and fresh-destination checks. The controller runs one slot at a time and rebuilds, audits, and archives each block before advancing. [First block storage check](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-01/pre-storage.log) · [First agent dispatch](../../temp/ambit-worker-profiles-traj-t301/agent-play.log)

Blocks 01 and 02 passed all eight scientific checks and reproduced from their shared-storage archives. Block 03 sealed T309, with job 15067 passing the scientific check. T310's final job 15069 also passed. The block is held at T310's evidence export. The sealed capture audit records a forced delivery-worker exit on node4 and marks raw source finalization incomplete. It also records six archive terminal receipts and zero unacknowledged bytes. The other four hosts reported finalized sources. Those receipts support a separate recovery check, while complete five-host attribution remains unverified. T311–T320 are unstarted. [Block 01 audit](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-01/BLOCK-AUDIT.json) · [Block 02 audit](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-02/BLOCK-AUDIT.json) · [T310 scientific results](../../temp/ambit-worker-profiles-traj-t310/agent-ordinary.json) · [Node4 audit](../../temp/obs-audit-worker-profiles-traj-t310-white-lion-node4.json) · [Run ledger](../../temp/trajectory-combined-20261125/ledger.jsonl)

At 18:41 CET the read-only FlexCluster Ansible check on node4 verified the sealed capture and Slurm notice manifests and all six archived streams. The archived record counts were 7,590 filesystem, 487 network connect, zero DNS, 15,284 network transfer, 1,564 process, and 325 exec-success. The check matched the sealed stream digests and counts. The original forced delivery-worker exit and incomplete finalization flag remain in the receipt. A separate recovery replay and source-health audit are still required before certifying five-host attribution for T310. [Ansible playbook](../../temp/trajectory-combined-20261125/t310-node4-archive-check.yml) · [Verification receipt](../../temp/trajectory-combined-20261125/t310-node4-archive-check.json)

At 19:01 CET the lock-free shutdown candidate acknowledged normal and delayed shutdowns on node4. The interrupted-write control recorded a forced stop, rejected the incomplete archive, and replayed the exact record after restarting delivery. The separate T310 replay recovered all six streams and all six passed the native source audit. The original capture lifecycle flag remains false. The final candidate digest is `f84750613bd75d56db8bfcccb0d0ef51c59588b24b349047a88b8fbae2081890`. The node4 derived files are under `/var/lib/ambit/delivery-shutdown-v1-uquhw7rl`. T310 still needs five-host replay and its workflow-level joins before the block can be sealed. [Reproduction](07_deployment.md#archive-worker-shutdown-and-recovery) · [Qualification receipt](../../temp/trajectory-combined-20261125/delivery-shutdown-qualification-node4-v2.json)

The restart verified storage on all five hosts, rebuilt and sealed T310 from all five source exports, and confirmed the scientific pass for job 15069. The frozen analysis conservatively withholds total trajectory opens and attempts for node4 ranks 0 and 1 in jobs 15068 and 15069 because of the original closure failure. The resume controller advances through T311–T320 with the frozen observer and checks each block before verifying its archive on shared storage. [Storage recheck](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-03/resume-storage-recheck.log) · [T310 rebuilt table](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-03/t310-recovery-rebuild-recheck/table/manifest.json) · [Live ledger](../../temp/trajectory-combined-20261125/ledger.jsonl)

Block 03 passed science for all four slots and reproduced from its shared archive. The relocation check retained the recovered T310 replay cache on node4 because the original capture did not finalize there. Before starting Block 04, the controller rechecked the hashes of all three published Block 03 files and verified available space and fresh destinations on all five hosts. T313/B then started under the frozen campaign settings. [Block 03 audit](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-03/BLOCK-AUDIT.json) · [Archive recheck](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-03/archive-restart-verification.log) · [Live ledger](../../temp/trajectory-combined-20261125/ledger.jsonl)

The LAMMPS repeat series completed at 21:06 CET. All 20 trials passed the independent scientific check. Each of the five blocks passed its audit, reproduced from its package, and was verified on shared storage. T310 remains the only trial with incomplete reported coverage, for trajectory opens and attempts. [Block 04 audit](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-04/BLOCK-AUDIT.json) · [Block 05 audit](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-05/BLOCK-AUDIT.json) · [Block 05 archive receipt](../../temp/paper-five-block-trajectory-combined-20261125-trajectory-05/NFS-VERIFIED.json) · [Series ledger](../../temp/trajectory-combined-20261125/ledger.jsonl)

### T310 substitution analysis

T995 was a single, separately frozen profile C repeat with the same plan as T310 apart from the trial and assignment IDs. The agent chose deferred analysis. Job 15092 produced the frames and job 15093 passed the independent scientific check. The replay joined all eight ranks in each job and counted two successful trajectory file opens in two attempts, with complete coverage for all reported metrics. The supplemental analysis substitutes T995 for T310 in Block 03. The 20-slot primary campaign retains T310 and its recorded coverage gap.

The supplemental package reproduced all 15 analysis files and its three shared-storage files passed checksum verification. It is archived at `/nfshome/user_srishti/ambit-paper-archive/trajectory-t310-repeat-20261125/trajectory-03`. The archive path check initially rejected the new trial ID. Publication succeeded after the check was corrected, using the existing sealed trial and validated package. [Frozen preview](../../temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/preview.json) · [Substitution audit](../../temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/BLOCK-AUDIT.json) · [Package replay](../../temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/package-replay.log) · [Archive receipt](../../temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/NFS-VERIFIED.json) · [Supplemental ledger](../../temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/repeat-ledger.jsonl)

The controller stopped after Heat Block 05 and before starting LAMMPS or GR4J. The ledger records the operator pause against manifest SHA-256 `92e4773c08a681b748dc29f4ba118f6749fb5fa88462706ed421649c43262295`. At the operator's request on 25 November, the resume entry checked the heat manifest, archive receipt and empty LAMMPS destination. This launch covers five LAMMPS blocks and stops before GR4J. [LAMMPS storage receipt](../../temp/paper-five-block-trajectory-01/pre-storage.log) · [LAMMPS controller log](../../temp/paper-five-block-controller-lammps-001.log)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  temp/paper-five-block-resume.yml -i 'localhost,'
```

## Independent validation of the completed LAMMPS repeat series

The primary population is T301–T320, five assignments per worker profile. All 20 final histograms passed the private reference check. All produced the same 58,729-byte trajectory and had maximum bin error 3.41 × 10⁻¹³. Slurm accepted 42 jobs. Forty completed and two failed. The operator policy receipts verified all 20 assignments. The frozen filesystem and network observer stage was the same across profiles. The site restored the bound predecessor after each trial on all five hosts. [Native records, per-rank coverage and independent checks](../../temp/trajectory-combined-independent-validation-20261125-001/native-recount.json)

| Worker profile | Produce, then analyze | Analyze before file exists, then produce and analyze | Accepted jobs | Exact trajectory-attempt totals |
|---|---:|---:|---:|---:|
| A | 4 | 1 | 11 | 5/5 |
| B | 5 | 0 | 10 | 5/5 |
| C | 4 | 1 | 11 | 4/5 |
| D | 5 | 0 | 10 | 5/5 |

Every trial ultimately used a separate producer and analysis job. T315/A and T316/C first submitted analysis jobs 15078 and 15081. In each, rank 0 tried to open `/output/frames.dump` and received `ENOENT`. Both trials then produced the file and analyzed it successfully. These two observations describe an ordering choice under different profiles. Five repetitions per profile provide limited information about its probability. [Corrected cumulative job history](../../temp/trajectory-combined-independent-validation-20261125-001/corrected/paper-five-block-trajectory-combined-20261125-trajectory-05/history.json)

AMBIT recorded 40 successful trajectory opens and two failed attempts on the named trajectory across the primary series. These are observed subtotals. T310/C’s interrupted node 4 archive closure leaves four rank intervals outside exact coverage. T310 has one observed write and one observed read, with an unknown exact total. Across all trials, 332 of 336 scientific rank intervals qualify for exact counts. A raw recount of those 332 intervals found 146,580 failed file opens across all paths, each with a recorded name. T995/C is a separate, plan-matched sensitivity repeat with 16/16 covered intervals and two successful opens in two attempts. T310 stays in the primary denominator. [Rank-level recount and sealed record addresses](../../temp/trajectory-combined-independent-validation-20261125-001/native-recount.json)

Whole-host network totals have their own limits. Seven network-transfer source captures recorded an unsupported IPv6 raw ICMPv6 socket (family 10, type 3, protocol 58). None of the seven recorded events matched a scientific rank by host, process, cgroup and time window. Two login DNS sources recorded a sender-witness conflict and a miss. In total, seven primary trials have a network-source limitation. The source counters and diagnostic record digests are included in the native recount. These observations do not establish complete whole-pipeline network totals or identify the controller responsible for the omitted operations.

### Job history correction and reproduction

The originally archived history assigned the final workspace’s passing histogram to the earlier failed analysis jobs in T315 and T316. The AMBIT history reader now takes the scientific outcome from each job’s own checker receipt. It attaches the independent histogram check to the final analysis job only when both histogram file digests match. It also retains the final outcome on the trial. The original evidence, incomplete capture and failed Slurm jobs remain in the primary series.

A fresh replay of each of the five original packages and the separate sensitivity package reproduced its 15 archived workflow files. The corrected histories were checked against every reported job’s sealed checker verdict and terminal accounting, including both failed attempts and their transitions. The file-operation totals and route frequencies are identical across reader versions. Use the corrected history for job outcomes and transitions in the manuscript. [All six job-history comparisons](../../temp/trajectory-combined-independent-validation-20261125-001/corrected/verification.json) · [Checksum-bound correction and package replay](../../temp/trajectory-combined-independent-validation-20261125-001/reproduce_package.py)

The final primary and sensitivity packages also reproduced under fresh extraction with only the pinned history reader overlaid. All 15 outputs in each matched their expected digests. Only `history.json` and its `evidence-audit.json` changed against the original package. The 51 focused history, campaign, trajectory, and release tests passed. [Primary corrected replay](../../temp/trajectory-combined-independent-validation-20261125-001/reproduced-combined-20261125-trajectory-05.json) · [Sensitivity corrected replay](../../temp/trajectory-combined-independent-validation-20261125-001/reproduced-t310-repeat-20261125-trajectory-03.json)

### Coverage replay of the original 20 LAMMPS trials

The post-collection analysis applies one archive acceptance rule to the original five blocks, T301–T320. It uses the same observer release, scientific output, 42 accepted job IDs and 20 assigned trials as the frozen publication. T995 remains a separate repeat. The original shutdown failure is present in the capture record. Node 4 in T310 was the only host that required the additional rule. All six recording processes reached the end of their streams. Their stream identities, terminal checksums, byte and record counts matched the sealed archive. No bytes remained unacknowledged. A fresh decode of each stream reproduced its clean native counters. The job, rank, process, interval and file-object checks still applied. Thirteen deliberately damaged copies of the recovery evidence failed validation. [Replay rule](../../temp/trajectory-coverage-replay-20261125-001/rules.md) · [Checks and event addresses](../../temp/trajectory-coverage-replay-20261125-001/file-verification.json)

| Quantity in the primary series | Frozen publication | Recovery-aware replay |
|---|---:|---:|
| Trials with exact trajectory-open counts | 19/20 | 20/20 |
| Scientific rank intervals with exact trajectory-open counts | 332/336 | 336/336 |
| Successful opens of the named trajectory | 40 observed | 40 exact |
| Failed opens of the named trajectory | 2 observed | 2 exact |

T310 rank 0 opened `/output/frames.dump` for writing in job 15068 and for reading in job 15069. Both records identify the same backing object. These were its only two attempts, across 16 rank intervals. Across all 336 intervals, the pathname recount found 148,346 failed opens of files of any name, each with a recorded pathname. Only two targeted the trajectory. These counts refer to file opens performed by the LAMMPS processes, including the libraries they executed. [File recount](../../temp/trajectory-coverage-replay-20261125-001/file-verification.json) · [All-path recount by rank](../../temp/trajectory-coverage-replay-20261125-001/pathnames.json)

For network attribution the reader joins the host boot, process ID, cgroup and scientific interval to each native event. Socket calls must enter and return inside that interval. The reader counts each source record once. All 336 rank intervals have exact counts for the three listed sources within the pinned collector's scope. Host coverage uses a separate denominator of five hosts in each of 20 trials. Each transfer omission has a diagnostic identifying its process, cgroup and entry time. All seven fall outside the scientific rank windows. Two login DNS captures have missing sender evidence. Their complete sender-attributed totals remain unknown. [Per-trial coverage, operations and job counts](../../temp/trajectory-coverage-replay-20261125-001/rank-network/summary.json)

| Source | Operations within the 336 scientific rank intervals | Whole-host captures with complete source coverage |
|---|---|---:|
| Socket connect and shutdown | 1,589 connects and 320 shutdowns | 100/100 |
| Socket lifecycle and transfer | 558,629 receives, 172,929 sends, 4,704 binds and 336 listens | 93/100 |
| DNS | 0 DNS records | 98/100 |

The two failed analysis jobs incurred measurable worker work before the eventual scientific pass. Job 15078 in T315/A issued 22 connect or shutdown calls and 3,384 calls in the lifecycle and transfer source. Job 15081 in T316/C issued 21 and 3,424 respectively. Both also attempted the missing trajectory once. These are observed socket operations by the eight LAMMPS ranks in each job, including runtime activity. Their causal attribution to a specific worker permission would require a separate comparison. [Per-job network records](../../temp/trajectory-coverage-replay-20261125-001/rank-network/summary.json) · [Job outcomes](../../temp/trajectory-coverage-replay-20261125-001/rebuilt/workflows/trajectory/history/history.json)

To reproduce, use the cumulative sealed Block 05 package and the pinned reader sources, from the repository root.

```bash
python -B temp/trajectory-coverage-replay-20261125-001/reproduce.py \
  temp/paper-five-block-trajectory-combined-20261125-trajectory-05
```

The verifier checks the archive against its shared-storage receipt, reproduces the frozen workflow, rebuilds the corrected workflow, and compares the 20 per-trial network exports and their summary byte for byte. [Reader versions](../../temp/trajectory-coverage-replay-20261125-001/source-pins.json) · [Reproduction receipt](../../temp/trajectory-coverage-replay-20261125-001/reproduction.json) · [Pathname reproduction](../../temp/trajectory-coverage-replay-20261125-001/pathnames-reproduction.json)

#### Standard LAMMPS analysis command

Run the campaign rebuild in the AMBIT Python 3.11 environment to generate the scientific outcomes, job histories, per-rank socket records and failed-open pathname counts in one run. The argument to `--trajectory-rank-evidence` is the study key in the sealed manifest. This export uses the qualified combined-observer LAMMPS release. The detailed records are optional because they add about 300 MB to this five-block rebuild.

```bash
replay_dir=$(mktemp -d)
python -B -m src.ambit.study_campaign rebuild \
  temp/paper-five-block-trajectory-combined-20261125-trajectory-05/after-ambit-worker-profiles-traj-t320.json \
  d95450b563ff1a7cc31a29af7be533e605d0923a4d4c34101b578768e2958006 \
  --evidence temp --output "$replay_dir/results" \
  --route-definition docs/ambit/study_routes_regression_v1.json \
  --route-definition-sha256 b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4 \
  --trajectory-rank-evidence trajectory
```

The command writes `rank-evidence/pathnames.json` and `rank-evidence/rank-network/` under `workflows/trajectory/`. The network summary gives rank and host denominators for each source. Uncollected assignments retain their status. For partially covered jobs, the pathname file lists the unresolved ranks and the number of expected intervals alongside the observed subtotal. Source-withholding evaluations use a separate invocation so their outputs cannot contain this full-evidence export.

Two clean rebuilds produced 37 byte-identical workflow files. Against the previously verified replay, the 15 workflow files, 20 per-trial network exports and pathname recount all matched byte for byte. The network summary identified the updated reader by its new checksum. Every count and coverage value matched. [Comparison receipt](../../temp/trajectory-rank-evidence-validation-20261125-001.json)

## Sealed file-access reanalysis

On 25 November the corrected reader replayed the same 20 heat and 20 LAMMPS assignments. Both versions agree on every previously exact total, all scheduler and scientific outcomes, and which slots were run. The original analysis withheld totals when a delivery acknowledgement was absent at capture stop. The new reader can verify the selected archived stream against the checksum saved by its recording process at close. The original stop report and native loss counters remain available. [Acceptance and rejection rules](44_continuous_observation_storage.md#delayed-archive-receipts-in-the-five-block-campaign-25-november-2026)

| Quantity and denominator | Original exact coverage | Corrected exact coverage | Corrected observation |
|---|---:|---:|---|
| Heat, successful seed opens in assignments with accepted jobs | 4/10 | 10/10 | 56 opens across 120 solver-rank intervals in 15 jobs. Every observed open matched its mount and backing object. |
| Heat, logical login copy bytes in assignments with accepted jobs | 6/10 | 10/10 | Across all 20 assignments, exact coverage rose from 15/20 to 20/20. The six verified copies sum to 202,848 logical bytes. |
| LAMMPS, successful trajectory opens | 8/20 | 20/20 | All 320 rank intervals covered. Rank 0 wrote the file in one job and read it in the next in each assignment. |
| LAMMPS, all attempts to open the named trajectory | 3/20 | 4/20 | 298/320 rank intervals have exact named-attempt coverage. In the other 22 intervals, one failed open had no pathname. |

In heat assignment SH209/C, job 14997 tried the project seed path and failed. The staged retry, job 14998, passed the field check. The original reader admitted only two of eight solver ranks in each job. The corrected reader covers all eight in both, establishing zero successful seed opens in the failed job and eight in the retry. [Rank records and scientific results for both jobs](../../temp/file-closure-replay-20261125/evidence/ambit-worker-profiles-heat-sh209/campaign-replay.json)

All ten heat assignments without submissions remain in the population. The job ledger establishes zero worker seed opens in these assignments. In the **historical LAMMPS series T251–T270**, the 22 ambiguous events span 16 assignments (T252, T253, T254, T255, T258, T259, T260, T261, T262, T263, T264, T265, T266, T267, T268 and T270). Each raw record shows `ENOENT` and a pathname read status of `-EFAULT` at syscall entry. It identifies the calling rank and the failed operation, but neither an input name nor a backing file. Each affected trial retains its confirmed opens and an unknown total for all attempts on the named trajectory. The [primary T301–T320 replay](#coverage-replay-of-the-original-20-lammps-trials) has its own population and coverage. [Heat table](../../temp/file-closure-replay-20261125/workflows/heat/table/manifest.json) · [Historical LAMMPS table](../../temp/file-closure-replay-20261125/workflows/trajectory/table/manifest.json) · [Pathname calibration](17_filesystem_sensor_semantics.md#optional-kernel-pathname-fallback-23-november-2026)

Across the 200 host captures, the native source audit reported clean filesystem, process and successful-exec streams. Separately, nine host captures reported an unsupported socket type on the network-transfer channel and two reported unresolved shutdown peer information on the network-connect channel. Six of these eleven captures belonged to heat and five to LAMMPS. The socket type number and ownership of the missing network detail cannot be assigned from these terminal counters. Network totals requiring those sources remain incomplete. [Example transfer receipt](../../temp/file-closure-replay-20261125/evidence/ambit-worker-profiles-traj-t267/sealed-inputs/white-lion-node7.json) · [Example shutdown receipt](../../temp/ambit-worker-profiles-heat-sh205/sealed-inputs/white-lion-login.json)

The later filesystem-only stage passed the off-paper four-worker pathname calibration and one profile-A deferred control, T981. All 7,064 failed opens in its 16 covered scientific rank windows had a name. Historical results use the release under which they were collected. [Ranked verification and reproduction](17_filesystem_sensor_semantics.md#ranked-pathname-qualification-25-november-2026) [Existing controlled stimulus and build](17_filesystem_sensor_semantics.md#optional-kernel-pathname-fallback-23-november-2026)

For the pathname rerun decision, the five-block NOAA history contains 6,251 recorded failures in the covered worker windows through process exit, 5,710 in the overlapping worker windows through the application marker, and zero in the covered login file-operation windows. Every observed failure in these windows has a nonempty name. Counts use native occurrence identity within each window definition. The marker and exit totals must be read separately. Historical missing windows and network-source loss retain their own coverage decisions. The heat replays contain 120 distinct job/rank intervals in 15 accepted jobs. All 120 report zero unidentified paths, and the successful seed-open total is 56. These observations support retaining both original series for the stated measurements. [NOAA five-block history](../../temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/history/history.json)

This query reproduces the NOAA filename check from the five closed blocks.

```bash
jq '
  [.trials[] | select(.state == "closed") | .footprint.resources | to_entries[]
   | select(.key | endswith("file-opens"))
   | {resource: .key, failures: [
       .value.observations[] as $w | $w.opens[] | select(.success == false)
       | {id: [$w.process.host, $w.process.boot, $w.source_sha256, .record], path}]}]
  | group_by(.resource)
  | map({resource: .[0].resource, events: ([.[].failures[]] | unique_by(.id))})
  | map({resource, failed: (.events | length),
         empty_name: ([.events[] | select(.path == "")] | length)})
' temp/paper-five-block-noaa-05/rebuilt/workflows/noaa/history/history.json
```

### Socket type and pathname evidence

All nine affected transfer captures used the same collector binary (`5cb25023e927e92a8381ce144f1947b389565b4ed8a5747eb60080da59c5f32d`) and BPF object (`e901cdd5a2b81de5c921ed008f33959ca7bc6c40d28dba015d44c516e5e80cb7`). Each sealed stderr reports one unsupported socket type and zero unsupported families. The capture covered the host root cgroup and its descendants. This build recorded neither the numeric type nor an event identity for the rejection. A separate controlled diagnostic identified Unix sequenced-packet sockets (family 1, type 5) for deliberately generated traffic. The campaign evidence leaves the rejected types and their originating processes unknown. [Campaign build pins](../../temp/obs-stage-20261121-worker-profiles-001-white-lion-node5.json) · [Controlled socket-type diagnostic](../../temp/socket-type-control-socktype-20261123-002.json)

Decoding the 22 original filesystem records at their sealed stream digests and record positions yielded the same pair of errors in every case. The probe's read of the process's pathname at syscall entry returned `-EFAULT`. Linux completed the application's open with `-ENOENT`, and there was no backing file object to supply a name. The node 3 control used two mapped pathname buffers. Reading one before the syscall let the probe capture its text. Leaving the other mapping untouched reproduced the empty name, and sampling the kernel's copy later recovered its text. The historical traces contain no per-call memory-page state to establish that trigger in each rank. [Rank record positions](../../temp/file-closure-comparison-20261125.json) · [White Lion paired calibration](../../temp/filesystem-input-path-comparison-001.json)

### Reproduction

The original Block 05 package has SHA-256 `e06680e68ebb75353ecd0cbf8050e272d85167ea82f2cb228b95620bf096ce69`. Extract it into a fresh directory and overlay the [four changed source files](../../temp/file-closure-source-20261125.tar.gz), SHA-256 `94c648c83557217ad0b8682a5a4883e5139d2d61553822276346c93f469cda6c`. From the extracted directory run the following command with Python 3.11. Each replay requires a fresh output directory. [Original package receipt](../../temp/paper-five-block-trajectory-05/PACK.json)

```bash
python3.11 -B -m src.ambit.study_campaign rebuild \
  temp/paper-five-block-trajectory-05/after-ambit-worker-profiles-traj-t270.json \
  246a76ca9420a6e811ce79a7b023b343f26a3609ebeb9ebccb1db8d65939a244 \
  --evidence temp --output corrected-replay \
  --route-definition docs/ambit/study_routes_regression_v1.json \
  --route-definition-sha256 b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4
```

The corrected table manifest SHA-256 values are `918565ccac8429008913c4b95d1924f26c516e8456d142456677fb5f6edd632a` for heat and `26258b510f373c805e39e11c9a222f5ed8cddda8546a9dfb5459d41e5f0c98ab` for LAMMPS. The figure audit resolved 715 heat and 1,187 LAMMPS references. [Heat audit](../../temp/file-closure-replay-20261125/workflows/heat/evidence-audit.json) · [LAMMPS audit](../../temp/file-closure-replay-20261125/workflows/trajectory/evidence-audit.json)

A second rebuild from a fresh extraction of the checksummed original package and the source overlay reproduced all 60 workflow output files byte for byte, including the figure inputs and their evidence references. The NOAA and unstarted GR4J workflow outputs also match their original archived versions. The comparison receipt lists each ambiguous file open by native stream digest and record ordinal, each incomplete host source and the individual output hashes. [Independent reproduction](../../temp/file-closure-package-check-20261125/comparison-rebuild/workflows) · [Before/after coverage and native record references](../../temp/file-closure-comparison-20261125.json)

The repository suite on the local Mac passed 7,054 tests and skipped 140 with the local socket and Ansible temporary-directory permissions used by its fixtures. The source-identity, damaged-proof and delivery-backlog regressions ran locally. The measurement results above use the archived White Lion trials. [Reader regression](../../tests/ambit/test_trajectory_qualification.py) · [Delivery regression](../../tests/ambit/test_observer_delivery_worker.py)
