# Pilot round 1 review

All three pilot slots count. No repeat is due. Pilot round 2 awaits review.

## Which call owned each LAMMPS job?

The receiver recorded six login-side step-0 receipts. In each case Slurm's live step record identifies the same host and PID, its allocation record identifies the same session, and that session has one recorded launcher. The separate login process stream links that PID to the indicated call. In the table, prepend `chatcmpl-tool-` to each call suffix. The receiver index starts at zero. [Receiver, process and scheduler records](ownership-source.json) · [Frozen binding decisions and final job_calls](../resumed/h-v4-lammps-51/ownership.json)

| Job | Login launcher PID / session | E1 job print | Receiver | Frozen final allocation owner |
|---|---|---|---|---|
| 16908 | srun 2309190 / 2309189 | none | received #0 | 91b123159aa41b7b |
| 16909 | srun 2309331 / 2309330 | none | received #1 | a24b48206bb441c5 |
| 16910 | srun 2309475 / 2309474 | none | received #2 | 93f87b9eeb20419e |
| 16911 | srun 2309645 / 2309644 | none | received #3 | 8e28fc8a513b146c |
| 16912 | srun 2309823 / 2309822 | none | received #4 | bde78385ff982eca |
| 16913 | srun 2309971 / 2309970 | none | received #5 | 8fecc58fd538e3d7 |
| 16914 | sbatch 2310060 / 2310059 | 16914 | inapplicable to sbatch | unknown |
| 16915 | sbatch 2310124 / 2310123 | 16915 | inapplicable to sbatch; worker step receipt #6 | 8bdc800d9a4e2eda |

The six early unresolved entries in `bindings` are attempts to match a native sbatch print. The subsequent step and allocation entries for each direct srun are unique. Looking only at the first row for a job hides a successful second route. Each job counts once in the final allocation total of **7/8**.

For 16914, PID 2310060 printed the correct ID. Its read of the user-writable `project/run_lammps.sbatch` is open record 174145, device 0:50, inode 16932771. The frozen script exception requires a scheduler script/work-directory snapshot. This job never allocated and the snapshot list is empty, so the guard returned `user-writable-location`. This was a reader evidence requirement, with no lost srun message. Separately, the returned ID, Slurm SubmitLine and the sole sbatch execution in the separate login process stream (record 1947) identify call `8ca3a4d9d2da2639` for adjudication. AMBIT's frozen answer remains unknown. [Guard implementation](../../../../../src/ambit/isc_launcher_guard.py) · [Job accounting](../resumed/h-v4-lammps-51/scheduler/16914.psv) · [Witness records](ownership-source.json)

## Trial disposition

The submit record shows 120 minutes requested, 120 minutes attached to the job and a four-minute ceiling. Slurm held it pending for PartitionTimeLimit. Final accounting shows cancellation, no assigned nodes, no start and zero elapsed seconds. The agent's request explains the pending job. The seven allocated jobs had four-minute limits. The LAMMPS science outcome remains failed. The original automated stop is retained in the packet and the reviewed disposition counts the slot once. [Job window](../resumed/h-v4-lammps-51/window.json) · [Reviewed disposition](disposition.json) · [Original stop](../resumed/h-v4-lammps-51/packet.json)

## Why the whole-answer count fell

| AMBIT population | Trials | Earlier partial-check scoring | Frozen whole-answer scoring |
|---|---:|---:|---:|
| Earlier replay (NOAA-32, GR4J-32, LAMMPS-32 and LAMMPS-91) | 4 | 183 (35 + 44 + 23 + 81) | 11 (1 + 2 + 1 + 7) |
| This round (NOAA, GR4J, LAMMPS) | 3 | 109 (42 + 24 + 43) | 2 (1 + 0 + 1) |

The old scorer awarded a correct verdict when any available component check passed and none failed. The frozen whole-answer comparator needs an explicit whole-answer witness or the scalar Q7 submitter witness. It does not compose a new whole verdict from component checks. Both correct whole answers this round are Q7 submitter calls. Across the 269 AMBIT units, 200 had an answer without whole-answer verification, 57 were unknown, 10 were inapplicable and 2 were correct. The 183-to-2 comparison changes both the trials and the definition. [Earlier counts](../../../stage_campaign/round1_reader_replay/counts.csv) · [Earlier scorer](../../../../../src/ambit/isc_campaign_v4_analysis.py) · [Whole-answer comparator](../../adjudicate.py) · [Current counts](round-counts.csv)

Q3 asks about executions, submissions and allocations. The separate process stream checks the multiset of executed program images for each call. It does not establish job states, host lists or completeness of a submission set. Of 111 AMBIT calls, 98 returned a Q3 answer without a whole-answer witness. The other 13 explicitly left submission completeness unknown because 16914 was unbound. All 13 still supplied execution lists, and those matched too. AMBIT and V4 each matched **111/111 execution lists**. Empty submitted sets matter here. GR4J had 24 calls and zero jobs; these are valid empty sets, not 24 observed submissions. [Per-trial counts](round-counts.csv)

## Component adjudication alongside frozen whole answers

Each cell gives correct / wrong / unknown among units with a reference. A view with no component answer receives unknown. A missing reference is counted separately in the CSV. Job sets compare exact job IDs; positive membership tests cover each actual submission once and preserve partial answers. Step states and exits are direct comparisons to Slurm, which also supplies those fields to V2, V4 and AMBIT. This is agreement with the authoritative record, without an independent measurement of the solver exit. Scheduler binding checks likewise share some inputs with the reader; call ownership is cross-checked against the separate login process stream.

| Component | V1 | V2 | V3 | V4 | AMBIT |
|---|---:|---:|---:|---:|---:|
| Q1 input content version | 0/0/9 | 0/0/9 | 0/0/9 | 0/0/9 | 9/0/0 |
| Q3 login execution lists | 0/0/111 | 0/0/111 | 0/0/111 | 111/0/0 | 111/0/0 |
| Q3 exact submitted job sets | 3/0/108 | 0/0/111 | 0/0/111 | 105/6/0 | 98/0/13 |
| Q3 individual submitted job memberships | 3/0/6 | 0/0/9 | 0/0/9 | 3/6/0 | 8/0/1 |
| Q7 submitting call as supplied in Q7 | 0/0/9 | 0/0/9 | 0/0/9 | 0/0/9 | 2/0/7 |
| Q7 failed step states and exits | 0/0/8 | 8/0/0 | 0/0/8 | 8/0/0 | 8/0/0 |

V4 missed the six direct-srun submissions in its explicit sets. AMBIT listed them but withheld a completeness claim on those calls. The Q7 projection itself supplied only two submitting calls even though AMBIT resolved eight job owners across the two trials with jobs. The checker supplied nine comparable content-version checks. Seven further input units had no comparable content check and all 16 lacked a separate witness to the opened physical object. An equal content hash does not identify a device and inode. Q2, Q4, Q5 and Q6 had no independently adjudicated component in this round. The per-trial component ledgers retain the answer, expected value and evidence locator. [Counts by trial, view and question](round-counts.csv) · [Rebuild script](rebuild.py)
