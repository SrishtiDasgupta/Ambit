# LAMMPS reconciliation

Scope is the ten scored trials, including replacements and scientific failures. The previous report used several units of counting. The four comparisons below preserve them.

## 1. What “outside-scope” means

The frozen classifier first skips credited records, matches a batch-print record to its executable to recover UID when possible, and identifies duplicate execution observations. For the remaining records, either a known UID differs from the observed UID (102,839 records), or the record has no job and belongs to the controller cgroup (520,152). These make up all 622,991 outside-scope records. Thus even a process running as the agent account can be outside scope. An open of a harness file alone is insufficient to identify its opener. See `src/ambit/isc_campaign_witnesses.py:10–45` at 73d4baa7 and [counts per slot and rule](outside.csv).

| Observable subclass, in classification order | Records |
|---|---:|
| Connect or shutdown naming the local model-provider socket | 534 |
| Access to a named shell startup file | 200 |
| Operation by an identified Hermes runtime image | 8,180 |
| Access to a Hermes runtime path, with no preceding classification | 363,702 |
| Operation by an identified Lmod image | 27,980 |
| Operation by an identified shell, phase unspecified | 882 |
| Other identified executable | 29,322 |
| Executable unidentified, no matching target above | 192,191 |

The subclasses describe evidence, not intent. The 534 socket operations cannot be interpreted as 534 model requests. The startup-file class includes accesses to system profiles and named per-user shell startup files; an Lmod execution alone does not establish shell initialisation. No collector-specific total can be established. In particular, root activity on a worker does not identify a collector. The script uses the executable on the record itself or the latest recorded exec of the same host, boot, PID and birth before the operation. Without those identifiers it leaves the image unknown. Paths used to subclass file targets are the requested paths. The table therefore does not identify all activity by the harness, model transport, shell startup or collectors.

## 2. Why V4 has both 27 and 31 wrong

The replay reports **27 wrong whole Q3 answers**. The published component table has **31 wrong component answers**. The same 27 call IDs each have a wrong login-execution component. Two calls have a wrong submitted-job set and a wrong membership component. Only the first belongs to the group of 27:

| Slot | Call | Job missing from V4's call set | Wrong components for this call |
|---|---|---|---|
| 1 | chatcmpl-tool-9f99e940242dbb6f | 16977 | login executions, submitted-job set, membership of 16977 |
| 11 | chatcmpl-tool-88fd2ebe5109393f | 17036 | submitted-job set, membership of 17036 |

The 31 wrong components span 28 distinct calls. In slot 11 the frozen replay labels the whole answer **correct** even though the separate component adjudication marks the omitted job wrong. The whole-answer verdict is therefore not a logical AND of the published component verdicts. Both jobs were direct srun submissions from login. [Every wrong component, expected and observed values, whole-call verdict and package row](wrong.csv).

## 3. Why the job counts differ

Accounting lists **37 jobs**. The independent membership block covers **35**. The other two, 17038 and 17039, have scheduler/transcript reconstruction as their witness. [All 37 jobs, witness call, credited calls and both membership verdicts](jobs.csv).

* **AMBIT.** The 34 counts in trees_summary are job-graph owner entries. Job 17041 supplies the difference from 35/35 independent membership answers. Its Q3 answer credits call `chatcmpl-tool-aef3cf484562c2e1` with that submission. The replay cites the native print “Submitted batch job 17041” from TGID 2558213 and labels the job cancelled before allocation. The job graph has no owner entry for it. AMBIT has no credited membership for the two reconstruction-only pending srun jobs.
* **V4.** The 35 counts in trees_summary are positive call/job memberships in Q3. They include both reconstruction-only jobs, correctly placed by V4. The remaining 33 are independently correct. Jobs 16977 and 17036 account for the two independent membership errors. Neither appears as a positive job in any V4 Q3 call set in the final replay.
* For every other job the job-level CSV shows the same credited call and independent membership witness. The AMBIT tree and V4 tree columns in the earlier report were drawn from different published structures.

## 4. What occurred on 441 calls

Each group occurs on 441 of the 509 calls. In failed_ops.csv a row counts a **distinct call, operation kind and errno**, with event multiplicity in its records column. The three groups have very different multiplicities.

| Group | Recorded operations | Calls with exactly one | Range per affected call | Process and target |
|---|---:|---:|---:|---|
| open, ENXIO (6) | 519 | 378 | 1–3 | All opened /dev/tty. Bash accounts for 484. Other recorded images include batch scripts and clear_console. |
| open, ENOENT (2) | 448,612 | 0 | 481–5,953 | Multiple images and paths. Lmod accounts for 247,836; the LAMMPS lmp image for 104,287. Examples include Lmod opening /usr/local/lib/lua/5.2/loadall.so and /usr/local/lib/lua/5.2/posix.so. Some records do not export a name. |
| connect, ENOENT (2) | 6,550 | 0 | 2–280 | Every target was the Unix socket /var/run/nscd/socket. Images include squeue (2,824), bash (914), and Apptainer starter (844). |

[Group totals](failure-groups.csv) and [every observed image and target, with an example record](failures.csv). An executable here is the observed image at the operation; the data do not establish which library routine issued a syscall.

Run `python3 -B reconcile.py` from paper_extra to regenerate the CSVs and execute the consistency checks against the prior totals and original package rows. [Input hashes](inputs.csv). No verdict is recomputed.
