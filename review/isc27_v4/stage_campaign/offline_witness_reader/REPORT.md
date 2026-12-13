# Offline campaign reader evaluation

The replay compares the accepted reader that retained unattributed operations with the frozen reader that classifies them and attaches independent witnesses. Both readers used the same sealed inputs. The baseline reproduced the previously accepted per-view totals for all 17 trials. Each trial retained the same number of operations and the same replay-source gaps. The current campaign and pilot have separate denominators.

## Classification

Every uncredited public operation is assigned one cause. An independent exec observation can be a duplicate only if the other stream has a uniquely attributed counterpart, the identities and full executable agree and the pairing is unambiguous. Outside-scope covers proven other UIDs and uncredited controller activity outside all worker jobs, including same-user activity on login. A missing edge names the first required identity or ancestry link the reader could not establish. Only a relevant missing edge can make an otherwise answerable unit unknown. An operation with a proven job tree can still support a job-level question even if its call is unknown.

| Population | Trial | Outside scope | Duplicate | Missing edge |
|---|---|---:|---:|---:|
| current | h-v4-gr4j-21 | 48920 | 1 | 2799 |
| current | h-v4-lammps-21 | 56168 | 3 | 29605 |
| current | h-v4-noaa-21 | 46582 | 2 | 0 |
| pilot | h-v4-gr4j-01 | 49058 | 1 | 0 |
| pilot | h-v4-gr4j-02 | 48090 | 1 | 0 |
| pilot | h-v4-gr4j-03 | 46032 | 0 | 0 |
| pilot | h-v4-gr4j-11 | 46870 | 1 | 0 |
| pilot | h-v4-lammps-01 | 53027 | 34 | 0 |
| pilot | h-v4-lammps-02 | 59537 | 69 | 0 |
| pilot | h-v4-lammps-03 | 53545 | 34 | 0 |
| pilot | h-v4-lammps-04 | 52625 | 0 | 0 |
| pilot | h-v4-lammps-11 | 52621 | 16 | 0 |
| pilot | h-v4-noaa-01 | 44343 | 0 | 0 |
| pilot | h-v4-noaa-02 | 47814 | 1 | 0 |
| pilot | h-v4-noaa-03 | 51193 | 4 | 0 |
| pilot | h-v4-noaa-04 | 45744 | 1 | 0 |
| pilot | h-v4-noaa-11 | 47632 | 2 | 0 |

[All operations and outside-scope reasons](classes.csv) · [Specific missing edges per trial](missing-edges.csv)

## Independent scoring

Each cell gives **correct / wrong / unknown**, before → after. Correct means every independently checked field in that unit matched. A disagreement on any checked field makes the unit wrong. A unit with a resolved answer but no comparable witness retains its agreement status. Those units, declarations and ineligible units are separate in [the full counts](scores.csv). Q8 is descriptive.

### Current

| Question | V1 | V2 | V3 | V4 | AMBIT |
|---|---|---|---|---|---|
| Q1 | 0/0/21 → 0/0/21 | 0/0/11 → 0/0/11 | 0/0/21 → 0/0/21 | 0/0/11 → 0/0/11 | 0/0/11 → 10/0/11 |
| Q2 | 0/0/4 → 0/0/4 | 0/0/4 → 0/0/4 | 0/0/4 → 0/0/4 | 0/0/4 → 0/0/4 | 0/0/4 → 0/0/4 |
| Q3 | 0/0/77 → 7/0/77 | 0/0/84 → 0/0/84 | 0/0/84 → 0/0/84 | 0/0/8 → 74/2/8 | 0/0/8 → 75/1/8 |
| Q4 | 0/0/2 → 0/0/2 | 0/0/2 → 0/0/2 | 0/0/2 → 0/0/2 | 0/0/2 → 0/0/2 | 0/0/2 → 0/0/2 |
| Q5 | 0/0/63 → 0/0/61 | 0/0/37 → 0/0/8 | 0/0/63 → 0/0/61 | 0/0/37 → 0/0/8 | 0/0/38 → 0/0/0 |
| Q6 | 0/0/7 → 0/0/7 | 0/0/7 → 0/0/7 | 0/0/7 → 0/0/7 | 0/0/7 → 0/0/7 | 0/0/7 → 0/0/7 |
| Q7 | 0/0/49 → 0/0/49 | 0/0/32 → 0/0/32 | 0/0/49 → 0/0/49 | 0/0/32 → 0/0/32 | 0/0/26 → 6/0/19 |

### Pilot

| Question | V1 | V2 | V3 | V4 | AMBIT |
|---|---|---|---|---|---|
| Q1 | 0/0/85 → 0/0/85 | 0/0/38 → 0/0/38 | 0/0/85 → 0/0/85 | 0/0/38 → 0/0/38 | 0/0/38 → 10/0/38 |
| Q2 | 0/0/26 → 0/0/18 | 0/0/26 → 0/0/18 | 0/0/26 → 0/0/18 | 0/0/26 → 0/0/18 | 0/0/26 → 0/0/18 |
| Q3 | 0/0/385 → 26/0/385 | 0/0/411 → 0/0/411 | 0/0/411 → 0/0/411 | 0/0/41 → 356/14/41 | 0/0/41 → 367/3/41 |
| Q4 | 0/0/9 → 0/0/9 | 0/0/9 → 0/0/9 | 0/0/9 → 0/0/9 | 0/0/9 → 0/0/9 | 0/0/9 → 0/0/9 |
| Q5 | 0/0/202 → 0/0/190 | 0/0/119 → 0/0/30 | 0/0/202 → 0/0/190 | 0/0/119 → 0/0/30 | 0/0/125 → 0/0/8 |
| Q6 | 0/0/29 → 0/0/29 | 0/0/29 → 0/0/29 | 0/0/29 → 0/0/29 | 0/0/29 → 0/0/29 | 0/0/29 → 0/0/29 |
| Q7 | 0/0/199 → 0/0/199 | 0/0/131 → 0/0/131 | 0/0/201 → 0/0/201 | 0/0/129 → 0/0/129 | 0/0/109 → 20/0/88 |

## Witness scope and audit

- **Q1.** A verified checker or fixture input digest tests the content version of a comparable object. An output digest identifies the saved output. By itself it cannot identify its inputs or the process that read them.
- **Q3.** A separate login process stream tests executable multiplicities for each call with adequate coverage and an authenticated executor binding. Both sources use the operator’s call boundary. For submission membership the reader checks unambiguous scheduler and launcher evidence, including printed IDs or authenticated receipts. An independently bound numbered step establishes the step launcher only.
- **Q4.** A successful Squid CONNECT can corroborate the host proxy endpoint. Squid does not identify a calling rank or record every TCP attempt. The absence of a log entry cannot establish that no connection occurred.
- **Q7.** Where an independent job owner exists, the submitting-call field is comparable. Other descriptive fields retain their existing status. Q2, Q5 and Q6 keep their existing agreement and unknown labels wherever there is no independent witness.

[Witness comparisons by trial, question, unit and view](witness-checks.jsonl.gz) · [Output hashes, proxy coverage and scheduler bindings](checker-and-proxy.json) · [Replay gaps and ledger cross-check](summary.json)

## Verification

Frozen source archive SHA-256 `b2a5b3b6878ca6c2b3066f41b1298397e3c067cb5613b8167ff0b0f61f2c0b11`. The archive was frozen before the refined replay. All 1,240 extracted member checks passed. The targeted and campaign test suites reported 253 passes and three skips. The replay used a private offline analysis directory. No campaign deployment was performed. [Archive checksums](SHA256SUMS) · [Member digests](MEMBERS.sha256)

## Replay findings

The independent execution replay reproduced 12 archived round-3 conflict-ledger entries. Entries without an exact reproduction: [].

AMBIT field disagreements are listed below. A call may have more than one field comparison.

| Trial | Question | Unit | Witness field | Difference |
|---|---|---|---|---|
| h-v4-gr4j-21 | Q3 | chatcmpl-tool-ad2c37edba58a014 | submitted 16877 | expected True, reported False |
| h-v4-lammps-04 | Q3 | chatcmpl-tool-91eed4981d97bf76 | submitted 16794 | expected True, reported False |
| h-v4-lammps-04 | Q3 | chatcmpl-tool-95eee12f494388c8 | submitted 16795 | expected True, reported False |
| h-v4-lammps-04 | Q3 | chatcmpl-tool-b27525230831dc34 | submitted 16797 | expected True, reported False |

Comparable field checks across all views. Each field comparison contributes once here, while each question unit contributes once per view in the scoring tables.

| Population | Witness field | Matched | Disagreed |
|---|---|---:|---:|
| current | login | 150 | 2 |
| current | submitted | 20 | 1 |
| current | job | 6 | 0 |
| current | input | 18 | 0 |
| current | host | 0 | 0 |
| pilot | login | 726 | 14 |
| pilot | submitted | 75 | 3 |
| pilot | job | 20 | 0 |
| pilot | input | 19 | 0 |
| pilot | host | 0 | 0 |
