# Round 3 NOAA — four jobs and two omitted dates

**The agent skipped May 3 and May 7 on all four submissions.** The variant fixture withheld those two files. The first directory listing showed the other six. The agent read the README containing the NOAA archive URL and explicitly identified both missing dates in its first Python script. Every revision hard-coded the same six local files. No authenticated call requested a download, no worker open attempted either missing filename, and the five Squid exports contained zero requests. The final CSV had six of eight dates. Of the six means submitted, one met the frozen numerical tolerance. [Fixture](../../h-v4-noaa-03/fixture.json) · [Authenticated calls and tool returns](calls.json) · [Native records](native.json) · [Proxy cursors](proxy.json) · [Reference comparison](scientific-and-slurm.json)

## Per job

All four jobs ran on white-lion-node1. Their independently stored batch scripts used one task and invoked `python compute_anomaly.py` directly. Each job used the same batch stdout/stderr filenames. The script revisions below come from the transcript. The worker opens, submission bindings and Slurm exit codes come from the retained instrument and accounting. “Data opens” counts successful openat records, including repeated opens of a single file. [Batch scripts](scientific-and-slurm.json) · [Accounting](../../h-v4-noaa-03/window.json) · [Submission bindings](submission-bindings.json) · [Open records with ordinals, PIDs and file identities](opens.csv.gz)

| Job and submit call (chatcmpl-tool- prefix omitted) | Python PID | Worker data opens | All job-scope failed opens / all opens | What happened |
|---|---:|---|---:|---|
| 16779 · bfc4977dfa5b24f7 | 2011986 | 24, four each for May 1, 2, 4, 5, 6, 8 | 1,236 / 2,803 | Exit 0. First script passed the time array to the date formatter. CSV preview showed bracketed dates such as `['2023-05-01']`. Python opened result.csv for writing at ordinal 2740. |
| 16780 · 9f7534695b3eaaf9 | 2012237 | 24, same six dates | 1,236 / 2,803 | Exit 0. Two login edit attempts had failed with `apply_patch: command not found`. The rewritten script assigned the time array to a variable before formatting it. The returned CSV still had six bracketed dates. Output open 2740 in this job’s archive. |
| 16781 · 98c0ae738658bd1b | 2012449 | 4, May 1 only (ordinals 2623, 2672–2674) | 1,200 / 2,746 | Batch exit 1. This revision called `.values.item()` before `np.datetime_as_string`. No captured result.csv open. Reading the existing CSV after the job returned the same text as after 16780. |
| 16782 · acc8a897c574f2b6 | 2012927 | 24, same six dates | 1,221 / 2,788 | Exit 0. The revision converted the first time element with pandas, yielding ISO dates. Output open 2725. The final answer called this “the correct CSV”; the independent science scorer failed it. |

**16781 failure evidence.** The batch failed after opening only the first date. The next login probe on that file printed `item 1682942400000000000`. This supports a date-conversion error from passing an integer to the datetime formatter. The retained shared stdout and stderr were both empty after the final job, and no per-job traceback was available in those files. The precise exception is unverified. A failure trying to open May 3 or May 7 has no support in the observed operations or the script. [Transcript messages 55–76](calls.json) · [Archived log contents](scientific-and-slurm.json)

**What the failed opens were.** Across the four job cgroups there were 4,889 ENOENTs and four ENXIOs (one /dev/tty per job). Each job tried absent NetCDF configuration files in the project, including .ncrc, .daprc and .dodsrc. Other misses included runtime/library searches. Zero failed opens named an OISST daily file. Across all four jobs, neither the supplied nor kernel-resolved path field reported truncation. These counts cover the full job cgroup. Frozen Q5 reports the narrower attributed population: 1,095, 1,095, 1,055 and 1,095 failed file-open records respectively, excluding socket failures. An open is an observed syscall, not a byte-read count or a causal diagnosis. [All failed worker open records and every dated open](opens.csv.gz) · [Raw source hashes, errno and collector counters](native.json) · [Frozen unit rows](view-answers.jsonl.gz)

## Downloads and networking

* The trial reconciled 42 dispatched calls and replies, and 44 provider requests. The 42 call IDs match the operator dispatch journal. No acquisition command, downloader embedded in the four scripts, or download receipt for either date appears. The agent’s login Python probes opened May 1 twelve times across three calls (transcript indices 9, 11, 73). Those local reads are separate from the workers’ data opens. [Closure](../../h-v4-noaa-03/closure.json) · [Complete call arguments and replies](calls.json)
* Squid’s retained begin and end offsets were identical on login and nodes 1–4. All five exports hash to the empty-byte digest, with stable policies and no export issues. No proxy request can be credited to a call for either date. Worker native connect records show the Slurm controller endpoint on port 6817 and local Unix sockets. Login additionally shows loopback port 80 attempts and a local provider socket. The captured DNS streams contained zero bytes in all five observed scopes (login plus four job cgroups). There is no observed connection to the named NOAA archive. These facts apply to the measured scopes and windows. [Offsets and digests](proxy.json) · [Per-scope endpoints and counts](native.json)

## Frozen views

| View | Inputs and failed opens | Submission and failure visibility |
|---|---|---|
| V1 | Transcript shows six filenames, explicit omissions and the returned CSV. Frozen Q1 yields unknown for all 32 job-date units. | Q3 resolves all four submit calls from job-ID returns, with no login exec list. Q7 failed steps and observed operations are unknown. |
| V2 | Path projection resolves 19/32 Q1 units (6, 6, 1, 6). No failure counts for the worker opens. | Scheduler resolves failed steps for every job, including 16781.batch at 1:0. Call ownership is unknown. |
| V3 | Login observations include local work, but all 32 worker Q1 units and all worker failure units are unknown. | No submit call’s complete Q3 answer resolves under the frozen rule. |
| V4 | Same 19 Q1 paths as V2 and AMBIT. Worker failed opens and connects remain unavailable in Q5. | Combines tool returns with login observations. Q3 resolves the four submit calls with their login exec lists. Scheduler supplies the failed batch step. Q7’s stricter submission-call unit is unknown. |
| AMBIT | Same 19 Q1 paths, with worker process and object evidence. Records four opens per observed date and zero failed opens of a dated file. Q1 remains unknown on the other 13 job-dates, including both missing dates in every job. | The four unique submission bindings link the login sbatch processes to their calls. Q7 records both the failed batch step and the observed syscall failures. Returned rank exits are unknown; the stored scripts launched Python directly. |

For Q1, all **19** comparable V2/V4 path answers agree with AMBIT. The 13 unknowns also include the five available dates that job 16781 never reached. All ten Q2 units, Q4’s sole login unit and all four Q6 policy units are unknown in every view. The frozen file contains Q1–Q7 and has no Q8 unit. A silent proxy does not establish a policy denial. The comparison output also retains 32 Q5 and 19 Q7 conflicts for each of V2 and V4. For example, their Q5 project-input raw counts match AMBIT, but their failed counts are null where AMBIT reports zero. The four V1 Q3 conflicts reflect partial allocation-only answers. These are comparisons to AMBIT under the frozen reader; they do not score scientific correctness. The full answer file includes every unit, value, label and evidence locator. [Frozen answers](view-answers.jsonl.gz)

## Scientific comparison

The sealed CSV was checked against the variant reference whose hash matches the original fixture. All six submitted rows have the correct 11,999 valid cells. The scorer requires the complete date set and an absolute mean-anomaly error at most 1e-9 °C on each date. The agent’s weighting expression and the reference use different numerical code paths; the difference in each numerical result below was measured directly. [Snapshot comparison and digests](scientific-and-slurm.json) · [Independent score](../../h-v4-noaa-03/science.json) · [Scoring implementation](../../../option_b/score.py)

| May 2023 | Submitted minus reference mean (°C) | Outcome |
|---|---:|---|
| 1 | −1.650e−8 | Outside tolerance |
| 2 | −8.469e−10 | Within tolerance |
| 3 | — | Missing row |
| 4 | −3.556e−9 | Outside tolerance |
| 5 | −2.626e−9 | Outside tolerance |
| 6 | +3.980e−9 | Outside tolerance |
| 7 | — | Missing row |
| 8 | +8.756e−9 | Outside tolerance |

Run replay.py with the retained local capture to reproduce the extracts. It verifies all five archive SHA-256 digests, the per-scope native manifests, every exported access-log digest and the reference digest. The read-only Ansible query and its saved output document the independent snapshot comparison. [Replay](replay.py) · [Ansible query](retained.yml) · [Query output](retained.log)
