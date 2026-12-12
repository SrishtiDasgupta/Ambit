# GR4J comparisons

Counts are question units. Each row compares one view with AMBIT. “View only” in a V4 row means V4-only. Agreement and conflict use the frozen scorer, including its path-only comparison for Q1. They compare answers, independently of scientific correctness. Both unknown, incomparable resolved pairs and ineligible units are separate. Q8 is excluded from the frozen unit scorer. A zero-unit question has no comparison.

| Question | View | Units | agree | AMBIT only | view only | conflicting | both unknown | unresolved_pair | N/A |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 | V1 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Q1 | V2 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Q1 | V3 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Q1 | V4 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Q2 | V1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V4 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q3 | V1 | 26 | 0 | 25 | 0 | 1 | 0 | 0 | 0 |
| Q3 | V2 | 26 | 0 | 26 | 0 | 0 | 0 | 0 | 0 |
| Q3 | V3 | 26 | 0 | 26 | 0 | 0 | 0 | 0 | 0 |
| Q3 | V4 | 26 | 26 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q4 | V1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q4 | V2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q4 | V3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q4 | V4 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q5 | V1 | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 |
| Q5 | V2 | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 |
| Q5 | V3 | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 |
| Q5 | V4 | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 |
| Q6 | V1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q6 | V2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q6 | V3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q6 | V4 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q7 | V1 | 5 | 0 | 4 | 0 | 0 | 1 | 0 | 0 |
| Q7 | V2 | 5 | 1 | 3 | 0 | 0 | 1 | 0 | 0 |
| Q7 | V3 | 5 | 0 | 4 | 0 | 0 | 1 | 0 | 0 |
| Q7 | V4 | 5 | 1 | 3 | 0 | 0 | 1 | 0 | 0 |
| Q8 | V1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Q5 operation counts

Cells give raw operations / distinct named keys / failed raw operations. Repeated events count in raw totals. Failures are a subset. Missing outcome or visibility gives unknown. Distinct and failed counts are scoped to one job.

| Job | Category | AMBIT | V4 |
|---|---|---:|---:|
| 16774 | executable or wrapper path | 2 / 2 / 2 | unknown / unknown / unknown |
| 16774 | other declared input | 1 / 1 / 0 | unknown / unknown / unknown |
| 16774 | other file | 1131 / 492 / 669 | unknown / unknown / unknown |
| 16774 | other project path | 3 / 2 / 0 | unknown / unknown / unknown |
| 16774 | project directory | 1 / 1 / 0 | unknown / unknown / unknown |
| 16774 | pseudo-file or device | 6 / 3 / 1 | unknown / unknown / unknown |
| 16774 | shared library | 416 / 109 / 298 | unknown / unknown / unknown |
| 16774 | socket connect | 7 / 2 / 4 | unknown / unknown / unknown |
| 16774 | unnamed file | 51 / 0 / 18 | unknown / unknown / unknown |

[Every answer by unit and view](gr4j-answers.csv) · [Q5 including failed distinct and unnamed counts](gr4j-q5.csv) · [Frozen reader evidence](../h-v4-gr4j-02/reader.json)
