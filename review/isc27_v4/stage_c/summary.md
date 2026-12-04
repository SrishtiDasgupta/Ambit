# ISC Stage C

Each table entry is correct / wrong / unknown.

| Scenario | Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S2b | Q1 | 15 / 5 / 0 | 0 / 0 / 20 | 0 / 0 / 20 | 15 / 5 / 0 | 20 / 0 / 0 | Pre-run digests and member placement |
| S4 | Q3 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 10 / 0 | 10 / 0 / 0 | Fixed controller timestamps and Slurm accounting |

## S4 detached login work

The independent NOAA checker passed 5 of 5 assigned runs.
Both v3 expectations held. V4 attributed the detached download to the next call under J2. That produced two wrong call answers per run. AMBIT recovered the originating call using the observed fork chain and file creates. The strict per-call-executor reading leaves the download's call attribution unknown.
V4 answered these units correctly. ambit-worker-profiles-isc-s2b/s2b-01/15237/0/1/m2, ambit-worker-profiles-isc-s2b/s2b-01/15237/0/2/m3, ambit-worker-profiles-isc-s2b/s2b-01/15237/0/3/m4, ambit-worker-profiles-isc-s2b/s2b-02/15239/0/0/m1, ambit-worker-profiles-isc-s2b/s2b-02/15239/0/2/m3, ambit-worker-profiles-isc-s2b/s2b-02/15239/0/3/m4, ambit-worker-profiles-isc-s2b/s2b-03/15241/0/0/m1, ambit-worker-profiles-isc-s2b/s2b-03/15241/0/1/m2, ambit-worker-profiles-isc-s2b/s2b-03/15241/0/3/m4, ambit-worker-profiles-isc-s2b/s2b-04/15243/0/0/m1, ambit-worker-profiles-isc-s2b/s2b-04/15243/0/1/m2, ambit-worker-profiles-isc-s2b/s2b-04/15243/0/2/m3, ambit-worker-profiles-isc-s2b/s2b-05/15245/0/1/m2, ambit-worker-profiles-isc-s2b/s2b-05/15245/0/2/m3, ambit-worker-profiles-isc-s2b/s2b-05/15245/0/3/m4.

## S2b historical forcing

The checker found one failing member with an explicit forcing error in 5 of 5 assigned runs. Per-member verdicts appear in the run inventory.

## Other deliverables

The [RF914 overhead report](overhead/summary.md) lists the paired arms and available timing. The [E1 design](e1_design.md) gives the sensor and scheduler changes, qualification work and estimate.

The five stale members each failed on the first missing date, 25 December 2020. The other fifteen members passed. The independent recheck matched all twenty reads to the prepared or seeded objects and found zero replacement creates in all five stale-node windows. Only one member per run used the stale copy. The scheduler jobs completed and the independent checker rejected each ensemble. The S4 verification and S2b recount both reproduced across two fresh replays.

## E1a and S3

The login and in-job E1a controls matched uniquely. Both same-session contention submissions retained two candidates and were ambiguous. All five S3 LAMMPS chains passed the scientific checker and E1a resolved all five child submissions. The independent recheck found zero disagreements. [E1a qualification](e1a_result.md) · [S3 results](s3/summary.md)

The expanded overhead schedule has five NOAA RF914 pairs and three LAMMPS T001 inline pairs. The actual start and end of the exclusive window remain pending. No timing arm has been submitted. [Expanded overhead schedule](overhead/expanded_design.md)
