# Round 1 LAMMPS operation coverage (Q5)

The frozen reader resolves 2,047 distinct units for AMBIT and 56 for V4. All 56 are successful shared-library opens in job 16764 and also appear in AMBIT. Across the two jobs, 5,046 eligible raw records contribute to the AMBIT units. Of these, 80 meet the frozen V4 source predicate.

| Resource or operation | AMBIT units | Failed AMBIT units | V4 units | AMBIT raw records | Raw records meeting V4 predicate |
|---|---:|---:|---:|---:|---:|
| Executable or launcher wrapper | 56 | 8 | 0 | 80 | 0 |
| Shared library | 992 | 760 | 56 | 1,584 | 80 |
| Container image | 16 | 0 | 0 | 64 | 0 |
| Project input/output files | 0 | 0 | 0 | 0 | 0 |
| Project directory itself | 8 | 0 | 0 | 8 | 0 |
| Socket connection | 39 | 16 | 0 | 279 | 0 |
| Pseudo-file or device | 256 | 0 | 0 | 663 | 0 |
| Other system or runtime path | 680 | 392 | 0 | 2,368 | 0 |
| **Total** | **2,047** | **1,176** | **56** | **5,046** | **80** |

Resource rows are mutually exclusive. Failure cuts across them. The 1,176 failed units account for 1,816 raw records and include 760 unsuccessful library lookups. A failed open during a library search alone does not establish a job failure. Executable rows count opens of the lmp wrapper, Apptainer and its starter. The distinct exec event type falls outside Q5. All 39 socket units target local services (16 systemd user database, 16 unsuccessful nscd, seven SSSD). Zero Q5 units identify an IP peer.

| Job | AMBIT units | Failed units | V4 units | AMBIT raw | Raw meeting V4 predicate |
|---|---:|---:|---:|---:|---:|
| 16764 | 1,533 | 976 | 56 | 3,260 | 80 |
| 16765 | 514 | 200 | 0 | 1,786 | 0 |

## Counting rule and V4 deduplication

The reader groups rank-attributed opens and connects with a recorded pathname or address by (job, rank, pathname or address, success or errno). Repeated activity within that group contributes one unit. The key omits host, step, PID, access mode and operation kind. Replay checked that no group mixes opens and connects here. A path can contribute multiple units across ranks, jobs or outcomes. These counts describe the two job captures within the Q5 eligibility rule. In particular, 15,214 unranked opens and 2,448 ranked opens without a usable path fall outside Q5. Zero project-file units therefore gives no verdict on whether an input was consumed or an output produced.

The frozen reader takes the first record encountered for each unit, then evaluates view visibility on that record. For V4, job-side visibility requires a successful application open under the reader's executable/argument predicate. **24 additional shared-library units** have a V4-visible record later in replay order and an ineligible first record. Taking the union over all records would give **80 distinct V4 units** for this trial. The published-reader replay remains **56**. See [Q5 grouping and first-record selection](../../../../../../src/ambit/isc_campaign_v4_normalize.py#L656) and [view predicate](../../../../../../src/ambit/isc_campaign_v4_normalize.py#L457).

## Reproduction

Run `python3.11 review/isc27_v4/stage_campaign/round1/lammps_review/coverage/replay.py` from the checkout with the original local worker tarballs under `temp/isc-campaign-shell-f23r11797070769/`. The replay verifies sealed member hashes and capture closure for each occupied worker/job scope, reconstructs the operations, and compares every resolved unit and first evidence locator (archive, member, SHA-256, ordinal) against [reader.json](../../storage/h-v4-lammps-01/reader.json). The [unit ledger](units.csv) contains one row per resolved AMBIT unit, its V4 status, and both raw multiplicities. [Counts and input digests](counts.json) also record exclusions and per-job totals.
