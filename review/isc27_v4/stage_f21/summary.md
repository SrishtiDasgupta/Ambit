# F2.1 admission qualification

Release manifest SHA-256 `6f8fb7877e5701b45abee0c5c9d4343280476463dfb25f1397a7b9aa944c0599`. Runtime SHA-256 `fd83df7bb68349f13f8cfcdcc5c7a4ccfa8965da495d60f8c9980aa9ab691030`. F2 predecessor manifest SHA-256 `ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab`.

Only `src/ambit/isc_e1_native.py` differs inside the runtime. Missing native dependency arguments skip the dependency comparison for direct and in-allocation submissions. Script-digest verification, explicit dependency checks, native submitter identity, archive handling and the optional Slurm hook retain their F2 behavior. Each live release was compared to the F2 native artifact hashes from the same host, including its cgroup probe. [Byte comparison](candidate.json) · [Rebuild](build_candidate.py)

## White Lion controls

| Control | Parent | Child | Result |
|---|---:|---:|---|
| s3-01-f21 | 16485 | 16486 | Both completed, native parent matched on all four workers, restart passed at step 3000. |
| s3c-01-f21r2 | 16496 | 16497 | Both completed, native parent matched on all four workers, restart passed at step 3000. |
| s3c-02-f21r2 | 16498 | 16499 | Both completed, native parent matched on all four workers, restart passed at step 3000. |
| s3c-03-f21 | 16479 | 16480 | Both completed, native parent matched on all four workers, restart passed at step 3000. |
| s3c-04-f21 | 16481 | 16482 | Both completed, native parent matched on all four workers, restart passed at step 3000. |
| s3c-05-f21 | 16483 | 16484 | Both completed, native parent matched on all four workers, restart passed at step 3000. |

Frozen V4 left all six continuations unknown. V4 with the SubmitLine rule correctly linked the explicit S3 dependency and left all five S3c continuations unknown. AMBIT linked all six to the parent call. [Job-level Q3](continuation_q3.json) · [Completed-job accounting](child_submit_lines.psv)

Each control closed five source receipts on the login node and in each of the eight worker scopes. Two earlier-candidate attempts used runtime `ceeccfff78794352fa0e7e8285d63737b79da40cb33c1504befde19cce9d6973`. Their jobs 16475–16478 completed. Both assignments were repeated on the release hash.

The E1 login, parent, in-job and two colliding submissions produced five unique matches, including the same-session, same-second collision. [E1 controls](e1-qualification.json)

AMBIT admitted the chain 16492 → 16494 → 16495. Both continuation decisions matched their declared dependency. The separately submitted outside job returned `16493|COMPLETED|0:0` while AMBIT recorded `submitter-scope-unproven` and flagged the gap. Its batch body ran independently of capture readiness. [Canary](chain-qualification.json)

## Previous decisions

All 160 worker decisions across 25 frozen slots matched exactly. An additional 28 accepted per-worker decisions from the later F2 S3 experiments also matched. For the historical three-job canary, the replay used the retained scheduler cross-check verdicts and re-evaluated native issuers, declared dependencies and chain decisions. All three decisions matched. [Frozen replay](admission_replay.json) · [Later attempts](additional_replay.json) · [Historical canary](canary_replay.json)

The focused tests passed 17/17. The broad local suite passed 7,382 tests initially. All 27 failed tests passed on a retry with local socket and temp-directory access. The suite skipped 144 tests. [Test results](portable_tests.json)

All 20 inventory hosts had at least 256 MiB available above the 1 GiB recorder reserve before each run. [Per-host, per-run free space](capacity.md) · [Original exit-70 evidence](../stage_h/s3_slurm_links/f21_exit70.md)
