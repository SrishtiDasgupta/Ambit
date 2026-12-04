# ISC Stage C

Each table entry is correct / wrong / unknown.

| Scenario | Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S2b | Q1 | — | — | — | — | — | No allocated runs |
| S4 | Q3 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 10 / 0 | 10 / 0 / 0 | Fixed controller timestamps and Slurm accounting |

## S4 detached login work

The independent NOAA checker passed 5 of 5 assigned runs.
Both v3 expectations held. V4 attributed the detached download to the next call under J2. That produced two wrong call answers per run. AMBIT recovered the originating call using the observed fork chain and file creates. The strict per-call-executor reading leaves the download's call attribution unknown.

## S2b historical forcing

The five fixed slots remain unstarted pending verification of an older station copy with a missing evaluation tail. The frozen Stage B results cover the prior S2 configuration.

## Other deliverables

The [RF914 overhead report](overhead/summary.md) lists the paired arms and available timing. The [E1 design](e1_design.md) gives the sensor and scheduler changes, qualification work and estimate.

## Verification

The independent recount verified both captured file creates and the original fork lineage in each of the five S4 runs. Both analysis replays and both independent recounts reproduced identical bytes. The first restoration attempt hit a YAML quoting error after the observers had stopped. The bounded restoration retry verified the exact predecessor on all five hosts.

The final focused check passed 17 tests. The portable suite collected before the final two focused cases were added and reported 7,216 passed, 140 skipped and 7 failed. All seven failures came from expired selectors in the existing native registry fixtures.

From the repository root, `python3.11 -m src.ambit.isc_scenario_stage_c FRESH_DIRECTORY` reproduces the scenario tables. `python3.11 -m src.ambit.isc_scenario_stage_c_recheck NEW_RECHECK_JSON` reproduces the independent raw recount. The comparison and verification text in this report were appended at publication.
