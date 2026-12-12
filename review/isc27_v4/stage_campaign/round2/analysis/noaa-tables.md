# NOAA comparisons

Counts are question units. Each row compares one view with AMBIT. “View only” in a V4 row means V4-only. Agreement and conflict use the frozen scorer, including its path-only comparison for Q1. They compare answers, independently of scientific correctness. Both unknown, incomparable resolved pairs and ineligible units are separate. Q8 is excluded from the frozen unit scorer. A zero-unit question has no comparison.

| Question | View | Units | agree | AMBIT only | view only | conflicting | both unknown | unresolved_pair | N/A |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 | V1 | 8 | 0 | 6 | 0 | 0 | 2 | 0 | 0 |
| Q1 | V2 | 8 | 0 | 6 | 0 | 0 | 2 | 0 | 0 |
| Q1 | V3 | 8 | 0 | 6 | 0 | 0 | 2 | 0 | 0 |
| Q1 | V4 | 8 | 0 | 6 | 0 | 0 | 2 | 0 | 0 |
| Q2 | V1 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V3 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q2 | V4 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| Q3 | V1 | 25 | 0 | 23 | 0 | 1 | 1 | 0 | 0 |
| Q3 | V2 | 25 | 0 | 24 | 0 | 0 | 1 | 0 | 0 |
| Q3 | V3 | 25 | 0 | 24 | 0 | 0 | 1 | 0 | 0 |
| Q3 | V4 | 25 | 24 | 0 | 0 | 0 | 1 | 0 | 0 |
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
| Q7 | V1 | 12 | 0 | 9 | 0 | 0 | 3 | 0 | 0 |
| Q7 | V2 | 12 | 1 | 8 | 0 | 0 | 3 | 0 | 0 |
| Q7 | V3 | 12 | 0 | 9 | 0 | 0 | 3 | 0 | 0 |
| Q7 | V4 | 12 | 1 | 8 | 0 | 0 | 3 | 0 | 0 |
| Q8 | V1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Q5 operation counts

Cells give raw operations / distinct named keys / failed raw operations. Repeated events count in raw totals. Failures are a subset. Missing outcome or visibility gives unknown. Distinct and failed counts are scoped to one job.

| Job | Category | AMBIT | V4 |
|---|---|---:|---:|
| 16767 | executable or wrapper path | 2 / 2 / 2 | unknown / unknown / unknown |
| 16767 | other file | 904 / 881 / 114 | unknown / unknown / unknown |
| 16767 | other project path | 7 / 6 / 3 | unknown / unknown / unknown |
| 16767 | project directory | 2 / 1 / 0 | unknown / unknown / unknown |
| 16767 | project input | 24 / 6 / 0 | unknown / unknown / unknown |
| 16767 | pseudo-file or device | 4 / 4 / 1 | unknown / unknown / unknown |
| 16767 | shared library | 170 / 147 / 41 | unknown / unknown / unknown |
| 16767 | socket connect | 3 / 2 / 2 | unknown / unknown / unknown |
| 16767 | unnamed file | 17 / 0 / 6 | unknown / unknown / unknown |

[Every answer by unit and view](noaa-answers.csv) · [Q5 including failed distinct and unnamed counts](noaa-q5.csv) · [Frozen reader evidence](../h-v4-noaa-02/reader.json)
