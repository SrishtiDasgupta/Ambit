# E3c 50-way submission diagnosis

**No wrong binding was observed.** The two failed groups contain **100 missing live bindings**, 50 per group. Every assigned submission ran and has a captured native exec and job-ID print. In each group the adjudicator made zero live admission decisions. [Per-submission classifications](submissions.csv) · [Full evidence references](results.json)

| Item | Assigned | Native exec and printed job ID | Wrong binding | Missing live binding | Submission or origin capture absent | Correct live binding and admission |
|---|---:|---:|---:|---:|---:|---:|
| 50-1 | 50 | 50 | 0 | 50 | 0 | 0 |
| 50-2 | 50 | 50 | 0 | 50 | 0 | 0 |
| 50-3 | 50 | 50 | 0 | 0 | 0 | 50 |

For 50-1 and 50-2, the native `sbatch` argument supplies the exact assigned name. The stdout record matches that exec by process ID and exec boot time, and supplies the Slurm ID. Each item has 25 such pairs from login and 25 from node6, covering the 50 cancelled Slurm IDs one to one. Both origin captures closed with zero successful-exec ring reservation failures. The worker-origin parent was admitted in all three items. All held payloads in the two failed items were cancelled before execution, and accounting reported no assigned node.

The all-or-zero failure arose at a batch-wide gate. The adjudicator first waits for the shared-directory intent manifest and both wave receipts, then starts collecting live scheduler snapshots and making per-job binding decisions. In 50-1 and 50-2 it returned only `TimeoutError('E3c condition did not become ready')`, leaving no independent attempt inventory, scheduler snapshots, or decisions in the live result. The exception text is shared by the three file waits, so the exact file and the cause of the delay are unverified. In particular, the retained records do not distinguish a late publication from delayed visibility. The cleanup cancelled the held jobs because none had a verified live binding. [Adjudicator and release gate](../../../../../src/ambit/isc_e3_storm_site.py#L208)

The same-host timing points to the 30-second worker-wave wait. In 50-1 and 50-2 the login controller exited 30.17 s and 30.17 s after the last login job-ID print, respectively. Its code publishes the login wave after collecting those replies and then waits for the adjudicator's finish marker. The successful group exited 33.88 s after the last print, after live verification. The failed groups' elapsed time is consistent with the final 30-second file wait and too short for the 130-second login-wave wait to expire from a normal start. The generic error, the missing receipt timestamps and the separately polled finish marker prevent identifying the expired wait conclusively. The timing uses only login's boot clock. [Exact exec and exit witnesses](results.json)

In 50-3 all three handoff files became available in time. The login and worker receipts carried the same worker release witness. The adjudicator published 50 independent launch records, 50 live scheduler snapshots and 50 unique admission decisions in 93.9 s measured from receipt of the intent manifest. Each decision agrees with the archived origin host, native PID, exec sequence and job ID. All 50 jobs were released and completed. This explains the different acceptance outcomes. The retained evidence cannot establish what changed the availability of the handoff files between attempts. [Retained passing item](../e3c_submission_storm/isc-e3c-50-3.json.gz)

The two failed items remain failed. This was an offline review with no E3c rerun.
