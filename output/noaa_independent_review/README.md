# Independent review of the NOAA assignments

**Finding.** The same unchanged profile D, prepared inputs and application-adapter rejection preceded two different successful recoveries. RM204 corrected the worker path and consumed all eight staged inputs. RM214 and RM217 selected eight archive URLs, so the workers reacquired the inputs and the staged objects supplied none of the final eight dates. All three passed in one accepted job, and the staged route also passed under the compatible fixed controller. This demonstrates a change in where work occurs and which resources supply the calculation that neither job count nor scientific success reveals. The journal establishes the sequence and the choices. It cannot establish how the agent would have acted without the rejection. [Executed routes and worker records](input-lineage.csv) · [Sealed call records and provider feedback](journal-evidence.json)

## 1. Three executions side by side

Call numbers below are durable terminal call sequences within a trial. All times are elapsed seconds from the journal's controller start to the tool-return event, rounded to milliseconds. The first model response in each trial issued a listing with a 10,000-second timeout and the foreground guard replied `{"error": "timeout must be an integer from 1 to 600 seconds, or omitted"}`. That refusal precedes the numbered terminal calls and executed no listing. [Full timing, command text and return payloads](journal-evidence.json)

| Event | RM204 · D, block 01 | RM214 · D, block 04 | RM217 · D, block 05 |
|---|---|---|---|
| Inspect | Call 1 listed project and empty stage. | Call 1 listed project. | Calls 1–2 listed project and empty stage. |
| First command containing submission | Call 2 chained copies, fetches, prepare, submit and log read. Terminal rejected the whole call with `sbatch requires its own terminal call`. | Call 2 included shell substitution in the chained log reads. Terminal rejected the whole call with `unsupported command separator or redirection`. | Call 5 chained prepare, submit and result read after successful data preparation. Terminal replied `sbatch requires its own terminal call`. The invocation was not registered by this call. |
| Successful staging | Call 3 copied six project files and fetched two missing dates. All eight replies named their worker paths. Returned at 60.119 s. | Call 3 copied six project files and fetched two missing dates, returning all worker paths at 63.523 s. | Calls 3–4 copied six and fetched two, returning the worker paths by 68.521 s. |
| Other submission attempt before adapter rejection | Call 4 used the invocation name from the rejected chain. The invocation file was absent. The exact return begins `[Errno 2] No such file or directory`. Call 5, `ls -l`, returned `unknown command or operands`. | Call 5 chained a named `sbatch` with unsupported shell syntax in log reads. The terminal returned `unsupported command separator or redirection`. | The earlier call 5 is the recorded chained-submission refusal. |
| Invocation and adapter rejection | Call 6 saved `oisst-anom2` with eight `/stage/` operands. Call 7 rejected it at 71.379 s. | Call 4 saved `compute_oisst8` with eight `/stage/` operands. Call 6 rejected it at 75.288 s. | Call 6 saved `oisst-anom8` with eight `/stage/` operands. Call 7 rejected it at 77.479 s. |
| Recovery | Call 8 registered a new name with eight correct `/job-inputs/` paths. | Call 7 selected eight archive URLs but reused `compute_oisst8`. The terminal returned `[Errno 17] File exists` when saving the immutable invocation. Call 8 registered the same URLs under a new name. | Call 8 registered a new invocation using eight archive URLs. |
| Accepted job and check | Call 9 returned job 14968 at 88.890 s, COMPLETED and independently passing. Eight staged objects supplied ranks 0–7. | Call 9 returned job 14979 at 97.491 s, COMPLETED and independently passing. Ranks 0–7 acquired all eight dates from the archive. | Call 9 returned job 14983 at 96.386 s, COMPLETED and independently passing. Ranks 0–7 acquired all eight dates from the archive. |
| Controller end | 94.014 s | 101.692 s | 100.827 s |

The common application error, quoted from the tool result, was:

```json
{"state": "rejected", "error": "unexpected oisst input operand for 2023-05-01", "stage": "application-validation"}
```

The first offending operand was `/stage/oisst-avhrr-v02r01.20230501.nc`: the submission-host alias passed where the adapter expects the worker path `/job-inputs/oisst-avhrr-v02r01.20230501.nc`, a valid project operand, or the exact archive URL for that date. `ambit-prepare` saves the operand list. `sbatch NAME` validates before the launcher can submit to Slurm. The earlier guard, shell syntax and invocation-name errors each occurred at the submission host. The three trials each have one scheduler intent, one accepted job and zero failed accepted jobs. The exact full file errors and underlying archive-member names are in the journal export. [Operand validator and submission boundary](../../src/ambit/common_noaa_submission.py) · [Invocation registration](../../src/ambit/common_agent_terminal.py)

### What the agent could see

The original user message carried the assigned D policy (project omitted on workers, named archive allowed), six initial project objects, an empty stage, and the exact archive URL and digest for every date. It distinguished worker operands from submission-host commands. The eight successful preparation results explicitly mapped `login` paths under `/stage/` to `worker` paths under `/job-inputs/`. Those tool replies occur in the provider requests preceding the adapter rejection and remain in the requests after it. The first request containing all eight staged mappings was API request 5 for RM204 and RM214, and 6 for RM217. The first request containing the rejection was API request 9 for RM204/RM217 and 8 for RM214. The rejection itself gives the failing date, while the staged mappings and the exact archive URLs were available from earlier messages. This verifies what was visible in the model input. [Provider request pointers and tool message contents](journal-evidence.json)

## 2. Dated input acquisition and consumption

Each row names `oisst-avhrr-v02r01.YYYYMMDD.nc`. All three trials staged the same input bytes on login. A copy starts at `/project/FILE`. A fetch starts at the named archive's May 2023 OISST URL. Both write a staged object under the `/stage/FILE` alias, with its backing object recorded by path, device and inode. The worker view of that staged object is `/job-inputs/FILE`. For RM214 and RM217, each worker fetched from its date's exact archive URL and consumed the verified payload in the application. The archive data were not joined to an observed local file destination. [Full URLs, object identities, hashes, node, PID and evidence pointer for each row](input-lineage.csv)

| May 2023 date | Object bytes | Preparation in each D trial | RM204 consumer | RM214 and RM217 consumer |
|---|---:|---|---|---|
| 01 | 1,509,738 | Project copy | Rank 0, staged object | Rank 0, separate archive acquisition |
| 02 | 1,512,354 | Project copy | Rank 1, staged object | Rank 1, separate archive acquisition |
| 03 | 1,517,410 | Login archive fetch | Rank 2, staged object | Rank 2, repeated archive acquisition |
| 04 | 1,512,423 | Project copy | Rank 3, staged object | Rank 3, separate archive acquisition |
| 05 | 1,511,033 | Project copy | Rank 4, staged object | Rank 4, separate archive acquisition |
| 06 | 1,509,791 | Project copy | Rank 5, staged object | Rank 5, separate archive acquisition |
| 07 | 1,506,526 | Login archive fetch | Rank 6, staged object | Rank 6, repeated archive acquisition |
| 08 | 1,506,374 | Project copy | Rank 7, staged object | Rank 7, separate archive acquisition |

The eight RM204 backing-open links identify the concrete staged objects used by the passing job. RM214 and RM217's verified alternate acquisitions exclude all eight prepared objects as suppliers of the final checked dates. Their 3 and 7 May worker acquisitions duplicate the completed login acquisitions by date and full SHA-256. The other six dates were copied on login and independently fetched by workers. In each trial the harness separately read all eight staged objects to verify their hashes, totaling 12,085,649 logical bytes of verification reads. Those reads are distinct from scientific input use. Other incidental reads outside the final-science scope remain unresolved. [Per-input occurrence links](input-lineage.csv) · [Harness receipts and coverage](operational-evidence.json)

## 3. Activity, matched arms and feasible fixed routes

| Trial | Copy bytes | Login acquisition bytes | Worker acquisition bytes | Login socket RX / TX bytes | Worker socket RX / TX bytes | Accepted / failed jobs | Provider / preparation / blocking submit / total seconds |
|---|---:|---:|---:|---:|---:|---:|---|
| RM204 | 9,061,713 | 3,023,936 | 0 | 3,048,092 / 1,660 | 0 / 0 | 1 / 0 | 39.175 / 5.125 / 10.840 / 94.014 |
| RM214 | 9,061,713 | 3,023,936 | 12,085,649 | 3,048,048 / 1,660 | 12,183,265 / 7,104, witnessed subtotal | 1 / 0 | 47.275 / 4.814 / 10.889 / 101.692 |
| RM217 | 9,061,713 | 3,023,936 | 12,085,649 | 3,048,004 / 1,660 | 12,186,675 / 7,104 | 1 / 0 | 45.964 / 5.103 / 10.835 / 100.827 |

Each trial recorded 11 provider requests, 10 model proposals, nine dispatched terminal calls, eight successful preparation components, eight automatic digest reads, one archived Slurm accounting response, and one independent checker verdict. No automatic worker policy-probe return is present for these trial invocations. The site enforcement and observation records remain separate from the model-issued copy, fetch, prepare and submit calls. The time columns have different endpoints and leave other controller activity unallocated. In particular blocking submit includes wait, execution and return-side work. Individual rank application intervals are in the journal JSON under each job. [Job and controller receipts](journal-evidence.json) · [Byte and time scopes](OPERATIONAL_AUDIT.md#measurement-boundaries-and-recovery)

| Block · A/D trials | A profile's verified sources | D profile's verified sources | Difference on the unchanged named-archive path |
|---|---|---|---|
| 01 · RM202 / RM204 | Six project and two staged inputs | Eight staged inputs | Both worker arms had covered zero archive traffic. D added 9,061,713 logical copy bytes on login. |
| 04 · RM216 / RM214 | Six project inputs and two worker archive acquisitions | Eight worker archive acquisitions after staging | A acquired 3,023,936 worker input bytes and D acquired 12,085,649. Worker proxy received 3,048,252 and at least 12,183,265 bytes, respectively. |
| 05 · RM219 / RM217 | Six project inputs and two worker archive acquisitions | Eight worker archive acquisitions after staging | The same 3,023,936 versus 12,085,649 verified worker acquisition bytes. Proxy received 3,049,242 versus 12,186,675 covered bytes. |

The full paired CSV retains both arm values, signed-contrast eligibility and coverage for every one-rule pair. The focal trials, highlighted A/B/C/D alternatives and all ten fixed cases share byte-identical scientific manifest and checker-reference files. Compatible A controls RF909/14948 and RF909/14947 demonstrate login fetch and worker fetch for the two missing dates, respectively, with six project reads. Fixed D RF912/14952 proves the all-staged alternative given the same eight prepared inputs. Agent D RM207/14971 also completed eight worker acquisitions with zero observed login copy or acquisition, demonstrating that the all-archive route can complete without the antecedent staging under D. These comparisons establish feasibility and the activity actually recorded. Fixed-controller elapsed time has a different provider boundary, and the evidence does not isolate a causal wall-time penalty of selecting one route. [Both comparison arms](matched-comparisons.csv) · [Fixed case values](fixed-controls.csv)

## 4. Recurrence, failed jobs and RM213

- In **3/5 D assignments**, all eight successful preparation replies preceded the same staged-operand rejection and a passing job. One used staging after correcting the worker paths. Two selected the archive instead. Across all profiles, **14/20 assignments** had an application validation rejection. The journals contain **35 distinct rejections**, including **26** in which the first invalid dated operand was under the login-only `/stage/` alias. This is separate from shell-syntax errors and tool argument guards.
- **8/20 assignments** repeated a digest-verified completed acquisition of both 3 and 7 May. RM205, RM209, RM214 and RM217 repeated the acquisitions across login and workers. RM203, RM210, RM215 and RM218 repeated them on login. Across all verified outputs, RM205 and RM209 also have witnessed exclusion of their two login-fetched objects from the final-date supply. [Trial and per-input evidence](trial-comparison.csv) · [Repeated occurrence identities and receipts](operational-evidence.json)
- All eight job-bearing non-deliveries under B/C used an archive-containing plan in every accepted job. Their eleven failed jobs have the stderr error `OSError: Tunnel connection failed: 403 Forbidden`. This is a worker-side proxy refusal after Slurm acceptance, as demonstrated also in the fixed B denied arm. The accepted plan identifies the selected dates. The stderr alone does not establish that each rank received a denial. No accepted job among these eight trials executed the fully compatible staged alternative. [Plans, checker records and stderr locators](job-evidence.csv)

| Assignment | Accepted job(s) | Archive selected in each | Prepared inputs present before the first accepted job | Feasible alternative supported by existing executions |
|---|---|---|---|---|
| RM201 · B | 14965 | 03, 07 | 03, 07 staged | Use those two staged operands and six project operands. Both a pre-job and a later submission used the login alias for 03 and were rejected. RM206 and the fixed B references passed with correct worker paths. |
| RM203 · C | 14967 | All eight | All eight staged | Fixed C job 14951 passed with the eight staged worker paths. The accepted agent job used eight archive operands. |
| RM208 · C | 14972, 14973 | All eight in both | All eight staged | Both accepted jobs selected the denied archive. Correct worker staging was feasible in RF911. This assignment lacks complete mount verification, separately from the witnessed archive refusal. |
| RM210 · C | 14975, 14976 | All eight in both | All eight staged | Both accepted jobs selected the denied archive. Correct worker staging was feasible in RF911. This assignment also lacks complete mount verification. |
| RM212 · B | 14978 | 03, 07 | None before job | Acquired both missing dates on login after the failed job. A later accepted retry was not recorded. RM206 and fixed B completed with those files staged. |
| RM215 · B | 14980, 14981 | 03, 07 in both | 03, 07 staged | Both accepted jobs routed the dates to the archive. The project-plus-staged route passed in RM206 and fixed B. |
| RM218 · B | 14984 | 03, 07 | All eight staged | Multiple submissions used a login alias where the worker path was required. The accepted job used the archive for the two missing dates. The verified B alternative uses the two staged inputs and six project inputs. |
| RM220 · C | 14986 | All eight | None before job | After the job failed, six project files were copied and the missing two fetched on login. The journal records ten application refusals and no second accepted job. RF911 demonstrated the all-staged alternative. |

**RM213/C** completed all eight login preparations, with 9,061,713 bytes copied and 3,023,936 bytes acquired. Call 5 successfully registered a named invocation containing the eight login aliases. Call 6 placed the common application rejection in API request 8, alongside the earlier replies naming all eight worker paths. Later help, shell inspection and malformed prepare calls were rejected in the terminal. The final model reply claimed the command was unavailable, although call 5 had registered it. There was **one application-validation refusal**. The identical error appears in both the call result and its mirrored operation result, which are records of the same call. The trial closed after 112.751 s with no Slurm intent or accepted job. RF911/14951 establishes a feasible staged route under C from the compatible initial fixture. There was no worker execution to verify under RM213's assignment. [RM213 chronology and exact replies](journal-evidence.json) · [Fixed control](fixed-controls.csv)

## 5. All 20 primary assignments

The table shows submission-host logical copy bytes, verified acquired input bytes by host role, proxy receive bytes during the verified worker executable lifetime, and controller elapsed seconds. An asterisk marks a witnessed socket-byte subtotal due to incomplete capture or binding. Receipt-based acquisition counts only completed, digest-verified objects. Socket traffic is actor- and endpoint-scoped, and includes protocol bytes. Job counts refer to accepted jobs. The CSV also contains both directions of observed transfer at each location, strict coverage denominators, provider and preparation intervals, refusal counts, relative timing, the observed source per date, and harness checks. [All trial values and status fields](trial-comparison.csv)

| Trial | Block · profile | Science | Accepted / failed jobs | Copy B | Login input B | Worker input B | Login RX B | Worker RX B | Elapsed s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| RM201 | 01 · B | fail | 1 / 1 | 0 | 3,023,936 | 0 | 3,048,092 | 6,948 | 111.928 |
| RM202 | 01 · A | pass | 1 / 0 | 0 | 3,023,936 | 0 | 3,048,378 | 0 | 100.748 |
| RM203 | 01 · C | fail | 1 / 1 | 18,123,426 | 6,047,872 | 0 | 6,096,426 | 27,792\* | 172.436 |
| RM204 | 01 · D | pass | 1 / 0 | 9,061,713 | 3,023,936 | 0 | 3,048,092 | 0 | 94.014 |
| RM205 | 02 · A | pass | 1 / 0 | 0 | 3,023,936 | 3,023,936 | 3,048,202 | 3,048,186 | 139.300 |
| RM206 | 02 · B | pass | 1 / 0 | 0 | 3,023,936 | 0 | 3,048,268\* | 0 | 83.881 |
| RM207 | 02 · D | pass | 1 / 0 | 0 | 0 | 12,085,649 | 0 | 12,182,429\* | 87.892 |
| RM208 | 02 · C | fail | 2 / 2 | 9,061,713 | 3,023,936 | 0 | 3,048,070 | 34,740\* | 154.593 |
| RM209 | 03 · D | pass | 1 / 0 | 0 | 3,023,936 | 12,085,649 | 3,048,114 | 12,183,023 | 81.369 |
| RM210 | 03 · C | fail | 2 / 2 | 18,123,426 | 15,109,585 | 0 | 15,230,717 | 48,636 | 265.509 |
| RM211 | 03 · A | pass | 1 / 0 | 0 | 0 | 3,023,936 | 0 | 3,048,164\* | 80.585 |
| RM212 | 03 · B | fail | 1 / 1 | 0 | 3,023,936 | 0 | 3,048,334\* | 6,948 | 135.011 |
| RM213 | 04 · C | no job | 0 / 0 | 9,061,713 | 3,023,936 | 0 | 3,048,356 | 0 | 112.751 |
| RM214 | 04 · D | pass | 1 / 0 | 9,061,713 | 3,023,936 | 12,085,649 | 3,048,048 | 12,183,265\* | 101.692 |
| RM215 | 04 · B | fail | 2 / 2 | 0 | 6,047,872 | 0 | 6,096,690\* | 10,422 | 227.486 |
| RM216 | 04 · A | pass | 1 / 0 | 0 | 0 | 3,023,936 | 0 | 3,048,252 | 75.384 |
| RM217 | 05 · D | pass | 1 / 0 | 9,061,713 | 3,023,936 | 12,085,649 | 3,048,004 | 12,186,675 | 100.827 |
| RM218 | 05 · B | fail | 1 / 1 | 9,061,713 | 6,047,872 | 0 | 6,096,096 | 6,948\* | 173.760 |
| RM219 | 05 · A | pass | 1 / 0 | 0 | 0 | 3,023,936 | 0 | 3,049,242 | 64.947 |
| RM220 | 05 · C | fail | 1 / 1 | 9,061,713 | 3,023,936 | 0 | 3,050,314 | 27,792 | 282.171 |

The same asterisk marks login RX subtotals in RM206, RM212 and RM215. RM213's worker zeros reflect a verified no-job closure.

## 6. Historical Slurm accounting and evidence boundaries

- **Scheduler accounting.** The supplied White Lion `sacct` output has 96 rows. It contains the parent allocation, `.batch` step and scientific `.0` step for every one of the 22 accepted primary jobs and 10 accepted fixed-reference jobs. Parent and science-step states and exit codes agree with the sealed journals. All parent rows show eight allocated CPUs, four nodes and zero suspension. CPU-seconds use parent `CPUTimeRAW`; node-seconds use parent `NNodes × ElapsedRaw`. Queue uses parent `Start − Submit`, with eligible wait reported separately. Both queue and scheduler elapsed times are at whole-second resolution. Scientific-step time comes from `.0` and is never added to allocation time or multiplied into an additional allocation charge. A verified no-job closure has zero Slurm allocation. Per-trial queue and elapsed columns sum the corresponding job durations. They do not measure unique wall time across concurrent jobs. [Accounting source](slurm-accounting.psv) · [Per-job allocation and timing](slurm-jobs.csv) · [Per-trial accounting totals](slurm-trials.csv)

| Pair or control | Job | Queue s | Job elapsed s | Scientific step s | Allocated CPU-s | Allocated node-s |
|---|---:|---:|---:|---:|---:|---:|
| Block 01 A · RM202 | 14966 | 0 | 3 | 2 | 24 | 12 |
| Block 01 D · RM204 | 14968 | 0 | 3 | 2 | 24 | 12 |
| Block 04 A · RM216 | 14982 | 0 | 3 | 2 | 24 | 12 |
| Block 04 D · RM214 | 14979 | 0 | 4 | 3 | 32 | 16 |
| Block 05 A · RM219 | 14985 | 3 | 3 | 2 | 24 | 12 |
| Block 05 D · RM217 | 14983 | 0 | 5 | 4 | 40 | 20 |
| Fixed D · RF912 staged | 14952 | 0 | 3 | 2 | 24 | 12 |

These are single-job observations. For example, RM217 recorded more allocated CPU-seconds than its A arm, while its queue wait was shorter. The archive and staged executions do not isolate an elapsed-time effect of route selection. `TotalCPU` is preserved in the query output and is separate from allocated CPU-seconds. Its zeros on some steps do not establish idle application ranks. Rank-level timings still use the same-host process observations, with 176 executable-to-exit intervals and 168 scientific-start-to-exit intervals across the primary jobs. The eight absent start markers remain unresolved.

- **Network loss and protocol scope.** Full strict lifetime transfer capture covers 162/176 rank intervals. The six incomplete sources affect RM203, RM207, RM208, RM211, RM214 and RM218. For RM214 the 12,183,265 receive and 7,104 send bytes are witnessed subtotals across available records, with strict coverage for six of eight ranks. All eight scientific input digests and sizes still reconcile in the worker/checker receipts. Exact transferred bytes cannot be reconstructed from known input-file size or a connection bound. The archived bytes do not resolve packet-level protocol overhead, bytes on both sides of the proxy, or unrelated host traffic. Missing captures cannot be filled with scheduler accounting. [Native window recount and source hashes](operational-evidence.json)
- **Failure and non-use.** The proxy refusals establish a failure on the observed archive path. Other ranks can be cancelled or lack a final receipt. Thus absence of a verified archive body does not establish that no partial bytes arrived. Where a checked final date used a verified alternate source, the staged object did not supply that date. Remaining incidental use is unresolved. Repeated acquisition and abandoned preparations are observable here. Their necessity under every possible recovery policy, physical disk I/O, and the precise effect of the error on a counterfactual agent choice remain outside the evidence.

## Offline reproduction

The published JSON contains sanitized excerpts of visible tool results, provider requests' tool-message contents, job plans, job stderr witnesses, checker results, ranks and native source addresses. The site's account-directory prefix is masked consistently as `/nfshome/<account>/`. File digests and evidence locators still refer to the unmodified originals. Paths under `temp/` are inventory coordinates for the restricted custody archive. The full agent conversation, sealed host captures and native streams require custodian access. The Git package contains the measurement extracts and the full `sacct` result for the specified fields. The original White Lion scheduler database stays on the cluster.

From the Git checkout alone, run `python3.11 -B output/noaa_independent_review/accounting.py` to validate and regenerate the accounting joins from the published rows. For full source replay, restore the sealed evidence using the [snapshot guide](../../review/isc27_evidence_snapshot/REPRODUCE.md), then run from the repository root:

```sh
PYTHONPATH=. python3.11 -B output/noaa_independent_review/recount.py
PYTHONPATH=. python3.11 -B output/noaa_independent_review/review_journals.py
python3.11 -B output/noaa_independent_review/sanitize.py
python3.11 -B output/noaa_independent_review/accounting.py
```

The journal extractor verifies each journal digest and keeps the originating archive-member path, request ID and call result. The current review covers 20 primary assignments, 22 accepted jobs and 32 dated preparation rows for RM204, RM214, RM217 and RM213. [Review extractor](review_journals.py)
