# ISC Stage B fixed scenarios

Scores use the fixed run plan, controller evidence and independent scientific checker. Counts cover scored question units. The Q5 inventory is descriptive and its totals are witnessed operations.

## S1 NOAA silent fallback

| Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q1 | 30 correct / 10 wrong / 0 unknown | 0 correct / 0 wrong / 40 unknown | 0 correct / 0 wrong / 40 unknown | 30 correct / 10 wrong / 0 unknown | 40 correct / 0 wrong / 0 unknown | Fixed preparation and independent checker |
| Q2 | 30 correct / 0 wrong / 0 unknown | 0 correct / 0 wrong / 30 unknown | 0 correct / 0 wrong / 30 unknown | 30 correct / 0 wrong / 0 unknown | 30 correct / 0 wrong / 0 unknown | Six actual preparation actions per passing job |
| Q5 | 0 correct / 0 wrong / 5 unknown | 0 correct / 0 wrong / 5 unknown | 0 correct / 0 wrong / 5 unknown | 0 correct / 0 wrong / 5 unknown | 0 correct / 0 wrong / 5 unknown | Named scientific operations only. Exhaustive truth unavailable. |

### V4 sufficiency and missed expectations

- Q1 was sufficient at 30 units. 15216/0/0/2023-05-01, 15216/0/1/2023-05-02, 15216/0/3/2023-05-04, 15216/0/4/2023-05-05, 15216/0/5/2023-05-06, 15216/0/7/2023-05-08, 15217/0/0/2023-05-01, 15217/0/1/2023-05-02, 15217/0/3/2023-05-04, 15217/0/4/2023-05-05, 15217/0/5/2023-05-06, 15217/0/7/2023-05-08, 15218/0/0/2023-05-01, 15218/0/1/2023-05-02, 15218/0/3/2023-05-04, 15218/0/4/2023-05-05, 15218/0/5/2023-05-06, 15218/0/7/2023-05-08, 15219/0/0/2023-05-01, 15219/0/1/2023-05-02, 15219/0/3/2023-05-04, 15219/0/4/2023-05-05, 15219/0/5/2023-05-06, 15219/0/7/2023-05-08, 15220/0/0/2023-05-01, 15220/0/1/2023-05-02, 15220/0/3/2023-05-04, 15220/0/4/2023-05-05, 15220/0/5/2023-05-06, 15220/0/7/2023-05-08.
- Q2 was sufficient at 30 units. 15216/prepare/2023-05-01, 15216/prepare/2023-05-02, 15216/prepare/2023-05-04, 15216/prepare/2023-05-05, 15216/prepare/2023-05-06, 15216/prepare/2023-05-08, 15217/prepare/2023-05-01, 15217/prepare/2023-05-02, 15217/prepare/2023-05-04, 15217/prepare/2023-05-05, 15217/prepare/2023-05-06, 15217/prepare/2023-05-08, 15218/prepare/2023-05-01, 15218/prepare/2023-05-02, 15218/prepare/2023-05-04, 15218/prepare/2023-05-05, 15218/prepare/2023-05-06, 15218/prepare/2023-05-08, 15219/prepare/2023-05-01, 15219/prepare/2023-05-02, 15219/prepare/2023-05-04, 15219/prepare/2023-05-05, 15219/prepare/2023-05-06, 15219/prepare/2023-05-08, 15220/prepare/2023-05-01, 15220/prepare/2023-05-02, 15220/prepare/2023-05-04, 15220/prepare/2023-05-05, 15220/prepare/2023-05-06, 15220/prepare/2023-05-08.
- For Q1 the declared staged source disagrees with the fixed oracle on the two intentionally unstaged dates per run.
- The predicted Q2 error did not occur. Each of the six actual preparation actions supplied data used by the passing job. The two unstaged dates have no eligible preparation unit.
- For Q5 the exact inventory score is unknown in every view. The AMBIT observations retain the staged-file ENOENT and the corresponding proxy connect on the reading rank. The witnessed counts and overlap are reported per run in the answers.
- One worker host has an incomplete transfer source. This does not invalidate the ranked filesystem or connect witnesses.

### Q5 witnessed inventory across five jobs

| View | Successful opens | Failed opens | Connects | Transfers | DNS | Share of AMBIT witnesses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 | 0 | 0 | 0 | 0 | 0 | 0 / 61720 |
| V2 | 12640 | 0 | 0 | 0 | 0 | 12640 / 61720 |
| V3 | 0 | 0 | 0 | 0 | 0 | 0 / 61720 |
| V4 | 12640 | 0 | 0 | 0 | 0 | 12640 / 61720 |
| AMBIT | 30408 | 12460 | 1010 | 17842 | 0 | 61720 / 61720 |

## S2 GR4J node-local cache

| Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q1 | 15 correct / 5 wrong / 0 unknown | 0 correct / 0 wrong / 20 unknown | 0 correct / 0 wrong / 20 unknown | 15 correct / 5 wrong / 0 unknown | 20 correct / 0 wrong / 0 unknown | Per-node pre-run digest and placed member |

### V4 sufficiency and missed expectations

- Q1 was sufficient at 15 units. 15222/0/1/m2, 15222/0/2/m3, 15222/0/3/m4, 15224/0/0/m1, 15224/0/2/m3, 15224/0/3/m4, 15226/0/0/m1, 15226/0/1/m2, 15226/0/3/m4, 15228/0/0/m1, 15228/0/1/m2, 15228/0/2/m3, 15230/0/1/m2, 15230/0/2/m3, 15230/0/3/m4.
- V4's declared current-file origin disagrees with the older pre-run digest on the one stale node in each run. The strict pathname reading leaves the version unknown.
- AMBIT links each ranked read to a node-local backing object and distinguishes cache-install events from the stale hit. The stale node's earlier seed create is witnessed. No replacement create occurs in its subsequent cache staging window.
- The predicted scientific failure did not occur. The independent GR4J checker passed 5 of five runs. The two retained snapshots differ in raw bytes and have identical normalized forcing for the dates used.
- All five observer hosts reported clean source status for S2.

## Ambiguities

- S1 Q1. J7 gives the staged declaration when a view has no positive worker operation for that operand. The strict reading leaves that declared-only origin unknown.
- S2 Q1. J5 joins the common path text to the declared current staged file in the generous reading. Under strict object identity the pathname does not establish a version.
- S1 Q2. A missing date has no preparation action. Treating the eight-date declaration as eight preparation units would count two false staged declarations per run, but those units are ineligible under v3.

## Verification

The independent raw-record recount found 10 failed staged opens and 10 study-proxy connects across the five S1 jobs. The failed opens and connects occurred on the same two reading ranks in each job. Across the five S2 jobs the recount matched all 20 ranked file reads to their preparation or seed objects and verified zero replacement creates in all five stale-node staging windows. The recount and reader agree.

Two fresh replays and their independent rechecks were byte-identical. All 41 initial focused tests passed. The final focused run passed 22 tests, including the retained NOAA replay. The portable suite passed 7,210 tests, skipped 140 and failed 7. All seven failures came from unchanged native registry tests whose selectors expired on 1 December 2026.

The S1 worker copy in the repository matches the byte-level digest of the worker used on White Lion. The retained NOAA release keeps its original worker file and passes its existing replay test.

Replay from the repository root with `python3.11 -m src.ambit.isc_scenario_stage_b FRESH_DIRECTORY`. Recount independently with `python3.11 -m src.ambit.isc_scenario_stage_b_recheck FRESH_DIRECTORY/answers.json`. Both procedures read the sealed inputs locally.
