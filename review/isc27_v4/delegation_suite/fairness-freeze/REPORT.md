# Pre-campaign fairness and scoreability review

The six sealed pilot trials were replayed with the revised reader against the accepted script-guard baseline for round 1 and the published round 2. Capture and scheduler state were read only. The per-round CSV separates whole answers, components, absent witnesses and ineligible units. The per-trial CSV and each trial's compressed unit ledger expose every view and its source references. [Per-round verdicts](per-round.csv) · [Per-trial verdicts](per-trial.csv) · [Evidence by job](evidence.json) · [Reader lock](reader-lock.json)

## Q7 submitting call

The old Q7 constructor populated the submitting call only from AMBIT's allocation-creator field. V4's Q3 already joins a job ID returned to a particular call with its Slurm inventory. V1 sees that returned ID too. The new reader inverts each view's own positive submission list. One unique call gives the Q7 answer. Conflicting claims give unknown. An empty set establishes no positive owner. A positive entry in a partial list still identifies that one submission. Independent checks run after this projection. They cannot populate a view's answer. The submission wording covers a job cancelled before allocation. [Q3 and Q7 projection](../../../../src/ambit/isc_campaign_q3_submissions.py) · [View definitions](../DESIGN.md)

| Job | Evidence available to V4 | Submitting call credited to V4 |
|---|---|---|
| 16907 | Returned sbatch ID and Slurm job record | chatcmpl-tool-9b6841fb214188e3 |
| 16908–16913 | Login srun executions and scheduler jobs; no unique returned-ID join for these six calls under frozen Q3 | unknown for each |
| 16914 | Returned sbatch ID and cancelled Slurm job record | chatcmpl-tool-8ca3a4d9d2da2639 |
| 16915 | Returned sbatch ID and Slurm job record | chatcmpl-tool-8bdc800d9a4e2eda |
| 16916 | Returned sbatch ID and Slurm job record | chatcmpl-tool-bb8dcd721cb25f5e |
| 16917 | Returned sbatch ID and Slurm job record | chatcmpl-tool-a46d3210c88305c8 |

The adjudication reference for direct sbatch combines recorded submission arguments, the separate login process stream and the returned ID. The references for direct srun combine the step receipt, scheduler host/PID and allocation session, and the separate login process stream. Some reference inputs are shared with the evaluated view. Neither GR4J trial submitted a job. [Evidence ledger](evidence.json) · [Comparison logic](../component_report.py)

| Q7 submitting call | Round 1 correct / wrong / unknown, before → after | Round 2 correct / wrong / unknown, before → after |
|---|---|---|
| V1 | 0/0/9 → 3/0/6 | 0/0/2 → 2/0/0 |
| V2 | 0/0/9 → 0/0/9 | 0/0/2 → 0/0/2 |
| V3 | 0/0/9 → 0/0/9 | 0/0/2 → 0/0/2 |
| V4 | 0/0/9 → 3/0/6 | 0/0/2 → 2/0/0 |
| AMBIT | 2/0/7 → 9/0/0 | 2/0/0 → 2/0/0 |

## Q1 input content version

V4 has the union of the returned transcript, scheduler records, login-process evidence and the generous worker named-open projection. The path rule identifies the staged or substitute spelling. It can identify the exact bytes only if there is also version evidence for that input. A checker digest keyed by the expected filename cannot establish what was opened. AMBIT's object version is the pretrial digest for the matching host, boot, device and inode. Even that match cannot detect an in-place replacement of bytes in the same inode after the attestation. [Input projection and object join](../../../../src/ambit/isc_campaign_public_inputs.py)

V4 resolved nine input paths in round 1 (eight NOAA inputs on 16907 and trajectory.in on 16915) and seven in round 2 (six NOAA inputs on 16916 and trajectory.in on 16917). No tool result in the six transcripts contained a literal SHA-256 digest. The modeled named-open stream supplies no digest of opened bytes. V4 therefore remains unknown on the content-version component for all 16 comparisons with a witness. AMBIT's 16 object-bound version claims match their checker pins. The other input units have no comparable version witness. The earlier witness extractor only read object entries; it would also have ignored a job/input-bound digest explicitly returned by the tool. A structured return with job, input and input_sha256 now contributes that declared claim to V1/V4, with checker comparison when a matching pin exists. A mismatching digest scores wrong. A path alone still earns only path credit. [Actual V4 paths and evidence](evidence.json) · [Regression test](../../../../tests/ambit/test_campaign_public_inputs.py)

## Q2 regular files

The two natural candidate units concern the NOAA scripts compute.py (16907) and compute_region.py (16916). For each, the capture records a producer open and a later worker read-open. Both producer opens used flags 01101 (write, create, truncate) without exclusive creation. Both consumers opened for reading. Neither pair supplies event-bound regular-file type. The ABI's mode field is the open syscall's creation-permissions argument. It does not carry the target inode's type bits. A successful exclusive creation or a contemporaneous, event-bound type witness can supply type under the frozen rule. An extension, a later pathname stat or V4's clock ordering cannot. All five views have two unknown strict lineage answers. The separate synchronized-clock V4 projection finds one ordered pathname pair in round 1. It reports no pair in round 2. A missing candidate is not a negative lineage result. [Raw open ordinals and flags](evidence.json) · [Kernel field assignment](../../../../src/ambit/sensors/filesystem/filesystem_open_v01.bpf.c) · [Lineage rules](../../../../src/ambit/isc_campaign_file_lineage.py)

## Q6 policy

The natural reader selected worker-window-v1. Every allocated job has a verified effective firewall and Squid window. All ten lack the required lower bound on cgroup creation in the worker terminal. A clean archive closure or gate release cannot supply that bound retrospectively. For the seven allocated round-1 LAMMPS jobs, the shared node1 window also has **nine rejected packets total**, with zero Squid denials. That one delta cannot be charged seven times or converted to a count of denied job operations. The other three allocated jobs have zero reject packets and zero proxy denials in their host windows, but lack the same coverage proof. No independent job-scoped denial count is established. Job 16914 never allocated and is ineligible. [Per-job windows and coverage](evidence.json) · [Policy wiring](../../../../src/ambit/isc_campaign_policy_q6.py) · [Q6 contract](../../stage_campaign/analysis_f25/q6.md)

**Recommendation for review:** drop strict Q2 and job-level Q6 from the natural campaign's headline correctness denominator. Retain all eligible unknowns in the coverage tables, the Q2 pathname/order sensitivity, and Q6 host-window and observed-attempt diagnostics. Keep both questions in the scripted suite where an independent witness can exercise them. This is a proposed reporting change; the archived replay still emits both questions. No trial was dispatched.

The full six-trial replay produced 1,930 view-answer rows with zero reader source failures. Only Q7 verdict counts changed. The regression ran 99 passing tests; two Linux-only tests were skipped on the local Mac. The sealed replays ran on Linux. [Test results](tests.txt) · [Frozen source digests](reader-lock.json)
