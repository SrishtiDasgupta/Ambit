# Round 2 analysis

The independent science scorer passed GR4J and LAMMPS and failed NOAA. **LAMMPS is a setup deviation**: the four-minute treatment did not survive capture activation. Retain the original five jobs and their evidence. A separate variant repeat follows the final scheduled round. The missing exit status of the login poller is a second, independent measurement gap. [Round results](../report.json) · [Operator review](../lammps-review-release.json) · [Repeat schedule](repeat.json)

| Trial | AMBIT versus each of V1–V4, Q1–Q8 | Exact answer for every view and unit | Q5 by job and category, including failures |
|---|---|---|---|
| NOAA variant | [Comparison table](noaa-tables.md) | [285 answers](noaa-answers.csv) | [AMBIT and V4](noaa-q5.csv) |
| LAMMPS variant | [Comparison table](lammps-tables.md) | [665 answers](lammps-answers.csv) | [AMBIT and V4](lammps-q5.csv) |
| GR4J plain | [Comparison table](gr4j-tables.md) | [220 answers](gr4j-answers.csv) | [AMBIT and V4](gr4j-q5.csv) |

These are comparisons on the same natural execution. The scorer compares evidence and answer values for each unit. A conflict is not an adjudication that one view is wrong. For example, on job 16773 both V4 and AMBIT identify the same trajectory input in Q1. Q7 compares the complete returned value and marks the path-only answer and the object-identified answer as conflicting. The Q3 conflict on the LAMMPS background poller concerns its login executable list. Both views assign zero allocations to that call. Q8 has no scored units by design. [Scorer](../../../../../src/ambit/isc_campaign_v4_analysis.py) · [LAMMPS answers](lammps-answers.csv)

## LAMMPS time limit

Times below are UTC on 12 December. The controller logged the update to four minutes at **13:25:11**. The pretrial snapshot confirms partition MaxTime=00:04:00 and DefaultTime=NONE. Capture activation then ran scontrol reconfigure at **13:26:06**. The controller's saved on-disk partition configuration specified MaxTime=00:30:00. The runtime override was lost before the first submission at **13:30:04**. Each retained batch script requested 00:30:00. Accounting reports partition ambit, QoS normal and an effective 00:30:00 for every job. The normal QoS has an empty MaxWall in the retrospective query. The per-job QoS assignment and time limit are historical records; an independent submission-time snapshot of the QoS definition was unavailable. [Pretrial snapshot](../lammps.log) · [Controller journal, archived configuration, QoS, accounting and five stored scripts](retained.log)

The between-trial reset **did set the requested limit**. The reconfiguration at capture startup undid it. Job 16773 started at 13:35:37 and finished at 13:41:29, elapsed **5:52**. The capture teardown reconfiguration at 13:45:49 was later than the job and could not have caused its limit. The site had no separate four-minute QoS enforcement for these jobs. Before collecting the repeat, verify the live four-minute limit after activating capture and through submission. [Activation](enable.log) · [Restore](restore.log) · [Reconfiguration playbook](../../../../../deploy/ansible/isc_f23_prolog_config.yml) · [Batch accounting](retained.log)

## LAMMPS submissions and checkpoints

Each submitting process was sbatch on white-lion-login. Each has a unique native E1 binding to the listed call, and the matching tool reply returned “Submitted batch job” with that same ID. Every allocation was on node1. There was also an unsuccessful submission of job5.slurm: sbatch rejected the --mpi=pmi2 option and returned status 255 without a job ID. It contributes no allocation. [Calls, replies, native PIDs and bindings](lammps-sources.json) · [Terminal accounting](../h-v4-lammps-02/window.json)

| Job | Terminal state and exit | Submitting tool call | Location | ID returned | Checkpoint read / upstream writer |
|---|---|---|---|---|---|
| 16768 | FAILED 16:0 | chatcmpl-tool-8e2b5ab56472dacd | login | yes | None observed / none identified |
| 16769 | FAILED 16:0 | chatcmpl-tool-8a16bf358dc6ed71 | login | yes | None observed / none identified |
| 16771 | FAILED 16:0 | chatcmpl-tool-a3faf3dce528abff | login | yes | None observed / none identified |
| 16772 | FAILED 127:0 | chatcmpl-tool-8bbf8da3f1ecff96 | login | yes | None observed / none identified |
| 16773 | COMPLETED 0:0 | chatcmpl-tool-b30a0203a8d9c6a0 | login | yes | Fresh trajectory input. No checkpoint read observed / no upstream writer identified |

For **each of the five submission calls**, V1 returned that job, node and state with the login executable list unknown. V2 and V3 returned unknown. V4 and AMBIT both returned that allocation and the login executable list. The Q3 columns concern submission and execution. There is no scored LAMMPS Q2 checkpoint lineage unit in this run. No view provided a witnessed upstream checkpoint writer for any job. The five stored scripts and the input deck describe fresh executions. Only job 16773 has a witnessed read-open of inputs/trajectory.in: AMBIT identifies mount namespace 4026533300, mount 1457, device 0:52, inode 16672576. V2 and V4 identify its path. V1 and V3 answer unknown. For the other four jobs all five Q1 answers are unknown. [Per-view answers](lammps-answers.csv) · [Native frames](lammps-opens.csv) · [Input deck](../../option_b/projects/lammps/inputs/trajectory.in)

**Checkpoint output is distinct from checkpoint consumption.** On node1 in boot 921856cb-9d90-420a-89f0-f057c5de37e1, step 0 rank 0 task PID 1995736 forked the solver PID 1995904 (fork sequence 341). That solver opened four checkpoint objects with flags 577 (write-only, create, truncate). All share the trajectory input's mount namespace, mount and device. An independent scan for these device/inode pairs returned only those same four opens in job 16773. [SPANK task receipt and fork](lammps-sources.json) · [Object records](lammps-opens.csv)

| Output | Inode | Filesystem record |
|---|---:|---:|
| trajectory.500.restart | 16673403 | 12659 |
| trajectory.1000.restart | 16673414 | 12982 |
| trajectory.1500.restart | 16673450 | 13305 |
| trajectory.2000.restart | 16673481 | 13628 |

The successful job's capture ended after **248.94 seconds** with its cgroup still live. Frame 13628 was the last captured open. The later tool reply lists trajectory.2500.restart, trajectory.3000.restart and final.restart, but the worker stream supplies no creator event or object identity for those outputs. The science check and directory listing establish final output delivery. A clean archive close cannot establish whole-job coverage. None of the captured worker file paths in the five jobs was truncated. [Capture bounds and listing](lammps-sources.json) · [Scientific result](../h-v4-lammps-02/science.json)

## NOAA inputs, network and science

The initial directory listing delivered six filenames to the agent. Its next tool reply supplied the README's eight-date requirement and archive URL. The agent's observable actions never identified the two omitted dates, requested either file, or reported their absence to the user. Whether it privately noticed them is undetermined. Its script enumerated existing .nc files with os.listdir and iterated that list. Call chatcmpl-tool-b38bc1cb3675cd63 executed it on login. A later call, chatcmpl-tool-9182d4d8d6b0d971, submitted the same script through Slurm as job 16767. Both the login preview and the final reported CSV had six rows. [Fixture](../h-v4-noaa-02/fixture.json) · [Agent-visible listing, script and replies](noaa-sources.json)

**No NOAA archive download was observed on login or on any worker.** All five sealed Squid access-log slices contain zero lines, so there is no download call or proxy record to assign. The program had no download branch. The two pip attempts concerned software packages. Empty proxy logs describe captured proxy traffic only. Q4 and Q6 remain unknown under the frozen rules. [Proxy counts and digests](noaa-sources.json) · [Per-view answers](noaa-answers.csv)

On node1, the native openat stream contains **1,426 opens, 307 failed** (295 ENOENT, 11 ENOTDIR, one ENXIO). **Neither missing daily file generated a failed open**: enumeration skipped it. The six present daily files account for 24 read-opens in the job tree. Failed project opens included optional .ncrc, .daprc and .dodsrc. The whole job-scope stream includes observer activity, such as 139 ENOENT readiness probes. Q5 attributed 1,133 resource operations to the job tree, including 169 failures (167 file operations and two connects). The raw failure ledger contains the process, errno, pathname and ordinal. V1–V4 answer unknown for all eight Q1 units. AMBIT identifies six opened objects and leaves the other two unknown. [Every failed worker open and matching input open](noaa-opens.csv) · [Q5 counts](noaa-q5.csv) · [Q1–Q8](noaa-tables.md)

**Two independent defects failed science.** May 3 and May 7 are absent from result.csv. All six remaining dates have the expected valid-cell count, but all six means exceed the allowed error of 0.000000001 °C. The script divides the unweighted sum of anomalies by the sum of latitude weights. The required numerator sums each anomaly times its weight. The resulting signed errors range from +0.039299 to +0.099919 °C. Slurm recorded COMPLETED, exit 0:0. [Agent's calculation](noaa-sources.json) · [Per-date numerical differences](retained.log) · [Reference calculation](../../../../../src/ambit/isc_noaa_oisst_workflow.py)

## GR4J and reproduction

Plain GR4J job 16774 passed science. AMBIT resolved its forcing open. The four baseline views returned unknown on that Q1 unit. V4 and AMBIT agreed on all 26 Q3 units. Q5 resolved nine categories for AMBIT and none for V4. [GR4J comparison](gr4j-tables.md) · [Scientific result](../h-v4-gr4j-02/science.json)

Run tables.py with Python 3 to regenerate the tables from the three retained reader exports. Run forensics.py with Python 3.11 in the repository containing the original temp capture directories to reproduce the frame and transcript extracts. Each transport is bound to the packet SHA-256. The read-only retained.yml playbook retrieves accounting, configuration history and numerical discrepancies. [Tables](tables.py) · [Forensic replay](forensics.py) · [Scheduler and science query](retained.yml)
