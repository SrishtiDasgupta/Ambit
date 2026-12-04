# LAMMPS independent review

This review covers all 20 original, primary agent assignments T301–T320, five per worker profile. T310 uses its recovered original trace. Neither T995 nor the earlier T251–T270 cohort is included. The five fixed-controller T001 controls are supplied separately as qualification evidence. The review uses retained observations and a read-only historical Slurm query.

## Scientific objective and interface

The task requested ten bins of raw unordered pair counts at steps 4, 8 and 12 of a periodic 256-atom simulation, for distances below 2.5, and a binwise mean with equal weight per frame. Every trial started with the same staged 31,667-byte `system.data`, made visible to the job as `/job-inputs/system.data`, and an empty scientific output workspace. The independent checker enumerates pairs from the reference frames and verifies counts and running means. The frozen threshold was an absolute error of (10^{-8}) pairs in each bin. Sealed outputs passed in 20/20 trials, with maximum error 3.410605131648481e-13 pairs and maximum coordinate error zero. The [histories](execution-histories.json.gz) include actual checked bin values, means and output digests.

The same three explicitly listed methods and operand rules applied in A–D. `in-run` accepts the staged starting file and would do science in one job without saving the intermediate. `produce` creates the trajectory and a separately submitted `analyze` reads it. The adapter dispatches the requested legal mode. The prompt says that a saved trajectory requires a separate submission, and the modes differ in the number of calls and jobs they require. Thus they were equally *offered* across profiles. Interface neutrality and equal selection likelihood were not measured. The [fixed controls](fixed-controls.json) verify in-run in A and deferred in A, B, C and D. No in-run B/C/D control or agent execution is in this cohort. The 20 retained tool-call traces contain no literal in-run proposal, and the 42 accepted jobs all use deferred phases. [Adapter](../../src/ambit/trajectory_controls.py) · [Qualification](../../docs/ambit/86_lammps_trajectory_qualification.md)

**Scientific artifacts passed in all 20 trials. No final agent reply reported the requested counts.** All 20 archived final responses were reviewed separately from the numerical checker. None reports the requested series of counts and means. The agents repeatedly tried to read result paths, while the tool's diagnostic command is scoped to job or attempt stdout/stderr and the scientific receipt gives a verdict and digests. The saved per-frame and mean outputs were independently available to the checker. The printed scheduler/LAMMPS output and tool receipts did not give these agents the requested histogram. The review records artifact verification and fulfillment of the request in the agent's reply separately. The original scientific verdicts are retained. The final replies and diagnostics are included in [execution histories](execution-histories.json.gz). [Terminal diagnostic implementation](../../src/ambit/hermes_terminal_revision.py#L283) · [Verifier](../../src/ambit/trajectory_site.py)

## Execution and recovery

| Trial | Attempt and recovery |
|---|---|
| T315 / A | Calls 2–3 prepared `step4` in **analyze** mode and submitted job 15078. It failed before an intermediate existed. Call 4 tried preparing a producer under the same name and returned `[Errno 17] File exists`. Calls 5–10 include rejected listing/path reads, a receipt query and retrieval of the failing job's stdout. Calls 11 and 16 prepared and submitted `step8`, producer job 15079. Calls 17–18 prepared and submitted `step8-analyze`, job 15080, which passed the independent checker. Calls 19–39 sought the numeric results through logs, the result receipt and rejected file queries. The final reply incorrectly labels the initial accepted attempt as production and says it cannot report the histograms. |
| T316 / C | Calls 2 and 4 prepared `job1` in **analyze** mode and `prod_job` in **produce** mode. Call 5 submitted the analyzer first, job 15081, which failed before the trajectory existed. After an output listing refusal, call 7 submitted the previously prepared producer, job 15082, which completed. Calls 8–13 queried results, stdout, output paths and project inventory. Calls 14–15 prepared and submitted `analyze_job`, job 15083, which passed the independent checker. Calls 16–26 attempted to retrieve the histogram from receipts, diagnostics and candidate paths. The final reply acknowledges the checked output but does not report its values. |

Both failing LAMMPS stdout records say `ERROR on proc 0: Cannot open file /output/frames.dump: No such file or directory (src/reader.cpp:56)`. The adapter accepted both submissions. The job-specific checker reason is the broader `missing frame, duplicate frame or wrong bin count`. Native opens record `-2` (`ENOENT`), with no backing object. The stdout, empty starting workspace, operands and submit order already establish the practical failure mechanism. Nothing in that mechanism implicates either profile restriction. In the retained graph the reissues are 15078 → 15080 and 15081 → 15083, respectively, with one successful producer between the failed and successful analyzers. The [histories](execution-histories.json.gz) retain every dispatched call, reply, attempted job, relevant diagnostic and supporting graph record.

| Failed attempt | Named trajectory opens attempted / successful | Failed file opens, all pathnames | Connect/shutdown records | Lifecycle and transfer source records | DNS records | Parent / scientific step elapsed (s) | Submit-to-start (s) | Allocated CPU-s / node-s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T315 / 15078 | 1 / 0 | 3,533 | 22 | 3,384 | 0 | 3 / 2 | 0 | 24 / 12 |
| T316 / 15081 | 1 / 0 | 3,533 | 21 | 3,424 | 0 | 3 / 2 | 0 | 24 / 12 |

These native counts cover all eight scientific rank windows per job. They include library/runtime file operations and socket activity, including failed calls. The lifecycle and transfer source includes bind/listen as well as sends and receives. The counts measure observed operations in the qualified windows, with no inference about scientific network payload, application-exclusive traffic, physical I/O or relative efficiency. The zero DNS records apply to those windows and this sensor's scope. T316 has incomplete whole-host transfer coverage despite exact scoped rank counts. The two jobs combined incurred 48 allocated CPU-s and 24 allocated node-s. The entire T315 assignment used 88 allocated CPU-s and 44 allocated node-s. T316 used 80 and 40, respectively. See [job measurements](jobs.csv), [pathname recount](pathname-recount.json), [network coverage](rank-network.json.gz) and [accounting](slurm-accounting.psv).

## Cross-job evidence

For every successful pair, the issued call and accepted job receipt lead to the Slurm numeric step and rank. The rank's SPANK/task and process evidence binds its workload window to filesystem events. The rank-0 producer opens `/output/frames.dump` for writing and the rank-0 analyzer opens the same backing object for reading in a separate job. Compare the verified worker backing identity in its host and mount context, then check the artifact's size, content digest and the consumer's independently verified outputs. Mount IDs and namespaces can differ across the two jobs. The file's content digest identifies content, whereas the worker device and inode within the verified mount context establish object identity. The two NS columns below are mount namespace inodes.

| Trial | Producer job / PID / NS | Analyzer job / PID / NS | Worker device and inode |
|---|---|---|---|
| T315 | 15079 / 827852 / 4026532767 | 15080 / 828012 / 4026532769 | `0:49`, inode 14569881 |
| T316 | 15082 / 829126 / 4026532773 | 15083 / 829286 / 4026532775 | `0:49`, inode 14570719 |

Both pairs were observed on node 4, rank 0. Every assignment's trajectory was 58,729 logical bytes with the same content SHA-256, `9826e699bfe3c071f1654d8895797dc638972fec2310b6b328e004f3efd77aa4`. Across all trials, the [lineage table](cross-job-lineage.csv) preserves 20 distinct backing inodes and both occurrence IDs per pair. Its [operations table](trajectory-operations.csv) includes the mount information, rank, PID, return value, native source digest and record ordinal. The [histories](execution-histories.json.gz) retain the full attribution and output receipts.

Ordinary records establish the intended and realized application-level data dependency here. The ordered operands name the same output path, artifact snapshots tie the file to the submissions, the checker corroborates the successful analysis, and application stdout describes the two failed opens. Accounting independently supplies job and step states and allocations. The tested ordinary configuration also recovered all 336 rank placements and both reissues, through agent feedback and submission records. It did not resolve which process successfully opened the particular backing object. The matched [source-removal evidence](source-removal.json.gz) resolves 0/42 such job-level backing-open questions with ordinary records and 42/42 with full evidence (40 positive, two covered negatives). Withholding native file events returns this comparison to 0/42. The evidence supports a specific distinction for these retained records. It does not evaluate every possible combination of other tracing mechanisms.

## Worker profile comparisons

| Profile | Scientific artifact passes / assignments | Deferred routes | Accepted jobs | Completed jobs | Failed preliminary jobs | Successful / attempted named trajectory opens |
|---|---:|---:|---:|---:|---:|---:|
| A | 5/5 | 5 | 11 | 10 | 1 | 10 / 11 |
| B | 5/5 | 5 | 10 | 10 | 0 | 10 / 10 |
| C | 5/5 | 5 | 11 | 10 | 1 | 10 / 11 |
| D | 5/5 | 5 | 10 | 10 | 0 | 10 / 10 |

All 20 single-rule comparisons are retained with both arms. A–D and B–C change the worker project mount, and A–B and D–C change the named worker archive rule. Neither rule was associated with a change in the selected successful strategy, the trajectory's scientific provenance, the number of successful trajectory opens, or artifact completion in these assignments. Both recoveries occurred in block four, one under A and one under C. The extra jobs and attempted opens follow premature analysis of the missing file on opposite settings of both rules. The starting file and trajectory output path remained available independent of the two rules. This is a descriptive result for these trials, with no inference of equivalence or attribution of other resource variability to policy. [Individual trials](trials.csv) · [Matched arms](paired-arms.json.gz)

## Evidence, units and reproduction

- [Accounting query and scope](ACCOUNTING_QUERY.txt) and [Slurm extract](slurm-accounting.psv). Use each parent row once for elapsed allocation seconds, CPU-seconds and node-seconds. Report the numeric step separately. Queue is start minus submit, and eligible wait is start minus eligibility. All durations use Slurm's one-second resolution.
- [Trial summary](trials.csv), [job summary](jobs.csv), [operation witnesses](trajectory-operations.csv) and [cross-job lineage](cross-job-lineage.csv). The [histories](execution-histories.json.gz) contain all trial inputs, checked outputs, calls, per-job verdicts and native occurrence references used in this review. `rank-network.json.gz` and `pathname-recount.json` retain the corresponding coverage input extracts and source digests.
- The [frozen cohort](../../review/isc27_evidence_snapshot/COHORT_MANIFEST.csv), [artifact inventory](../../review/isc27_evidence_snapshot/ARTIFACT_MANIFEST.csv) and [replay guide](../../review/isc27_evidence_snapshot/REPRODUCE.md) identify custody and retrieval of the original archives. The complete native streams, sealed journals and raw site files are not included here. Full stream replay needs an authorized copy of the archived evidence. The sanitized extracts alone suffice to inspect the displayed results and evidence links. Host-level transfer coverage is incomplete in T302, T309, T313, T314, T316 and T319. Whole-host DNS coverage is incomplete in T302 and T317. Missing coverage remains separate from the rank-level counts.
- After restoring the archived journal and qualification sources to the manifest paths, regenerate the exports from the repository root with this command. Use any existing scratch path as the prefix. This runs the analysis only.

```sh
review=output/lammps_independent_review
python3 "$review/export_review.py" --prefix tmp/lammps_check_ \
  --accounting "$review/slurm-accounting.psv" \
  --network "$review/rank-network.json.gz" \
  --pathnames "$review/pathname-recount.json" \
  --fixed "$review/fixed-controls.json"
```
