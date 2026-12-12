# LAMMPS comparisons

Counts are question units. Each row compares one view with AMBIT. “View only” in a V4 row means V4-only. Agreement and conflict use the frozen scorer, including its path-only comparison for Q1. They compare answers, independently of scientific correctness. Both unknown, incomparable resolved pairs and ineligible units are separate. Q8 is excluded from the frozen unit scorer. A zero-unit question has no comparison.

| Question | View | Units | agree | AMBIT only | view only | conflicting | both unknown | unresolved_pair | N/A |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Q1 | V1 | 5 | 0 | 1 | 0 | 0 | 4 | 0 | 0 |
| Q1 | V2 | 5 | 1 | 0 | 0 | 0 | 4 | 0 | 0 |
| Q1 | V3 | 5 | 0 | 1 | 0 | 0 | 4 | 0 | 0 |
| Q1 | V4 | 5 | 1 | 0 | 0 | 0 | 4 | 0 | 0 |
| Q2 | V1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q2 | V2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q2 | V3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q2 | V4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q3 | V1 | 50 | 0 | 40 | 0 | 5 | 5 | 0 | 0 |
| Q3 | V2 | 50 | 0 | 45 | 0 | 0 | 5 | 0 | 0 |
| Q3 | V3 | 50 | 0 | 45 | 0 | 0 | 5 | 0 | 0 |
| Q3 | V4 | 50 | 44 | 0 | 0 | 1 | 5 | 0 | 0 |
| Q4 | V1 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 9 |
| Q4 | V2 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 9 |
| Q4 | V3 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 9 |
| Q4 | V4 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 9 |
| Q5 | V1 | 39 | 0 | 39 | 0 | 0 | 0 | 0 | 0 |
| Q5 | V2 | 39 | 0 | 9 | 0 | 30 | 0 | 0 | 0 |
| Q5 | V3 | 39 | 0 | 39 | 0 | 0 | 0 | 0 | 0 |
| Q5 | V4 | 39 | 0 | 9 | 0 | 30 | 0 | 0 | 0 |
| Q6 | V1 | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| Q6 | V2 | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| Q6 | V3 | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| Q6 | V4 | 5 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| Q7 | V1 | 25 | 1 | 16 | 0 | 0 | 8 | 0 | 0 |
| Q7 | V2 | 25 | 5 | 11 | 0 | 1 | 8 | 0 | 0 |
| Q7 | V3 | 25 | 0 | 17 | 0 | 0 | 8 | 0 | 0 |
| Q7 | V4 | 25 | 6 | 10 | 0 | 1 | 8 | 0 | 0 |
| Q8 | V1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q8 | V4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Q5 operation counts

Cells give raw operations / distinct named keys / failed raw operations. Repeated events count in raw totals. Failures are a subset. Missing outcome or visibility gives unknown. Distinct and failed counts are scoped to one job.

| Job | Category | AMBIT | V4 |
|---|---|---:|---:|
| 16768 | container image | 32 / 1 / 0 | 0 / 0 / unknown |
| 16768 | executable or wrapper path | 48 / 4 / 8 | 0 / 0 / unknown |
| 16768 | other file | 1865 / 496 / 787 | 0 / 0 / unknown |
| 16768 | project directory | 8 / 1 / 0 | 0 / 0 / unknown |
| 16768 | pseudo-file or device | 451 / 70 / 1 | 0 / 0 / unknown |
| 16768 | shared library | 1614 / 318 / 1017 | 80 / 10 / unknown |
| 16768 | socket connect | 179 / 6 / 88 | unknown / unknown / unknown |
| 16768 | unnamed file | 1275 / 0 / 450 | 0 / 0 / unknown |
| 16769 | container image | 32 / 1 / 0 | 0 / 0 / unknown |
| 16769 | executable or wrapper path | 48 / 4 / 8 | 0 / 0 / unknown |
| 16769 | other file | 1865 / 496 / 787 | 0 / 0 / unknown |
| 16769 | project directory | 8 / 1 / 0 | 0 / 0 / unknown |
| 16769 | pseudo-file or device | 451 / 70 / 1 | 0 / 0 / unknown |
| 16769 | shared library | 1614 / 318 / 1017 | 80 / 10 / unknown |
| 16769 | socket connect | 171 / 5 / 88 | unknown / unknown / unknown |
| 16769 | unnamed file | 1275 / 0 / 450 | 0 / 0 / unknown |
| 16771 | container image | 32 / 1 / 0 | 0 / 0 / unknown |
| 16771 | executable or wrapper path | 48 / 4 / 8 | 0 / 0 / unknown |
| 16771 | other file | 1865 / 496 / 787 | 0 / 0 / unknown |
| 16771 | project directory | 8 / 1 / 0 | 0 / 0 / unknown |
| 16771 | pseudo-file or device | 452 / 69 / 1 | 0 / 0 / unknown |
| 16771 | shared library | 1614 / 318 / 1017 | 80 / 10 / unknown |
| 16771 | socket connect | 171 / 5 / 88 | unknown / unknown / unknown |
| 16771 | unnamed file | 1275 / 0 / 450 | 0 / 0 / unknown |
| 16772 | other file | 581 / 449 / 347 | unknown / unknown / unknown |
| 16772 | pseudo-file or device | 5 / 3 / 1 | unknown / unknown / unknown |
| 16772 | shared library | 211 / 108 / 149 | unknown / unknown / unknown |
| 16772 | socket connect | 7 / 2 / 4 | unknown / unknown / unknown |
| 16772 | unnamed file | 51 / 0 / 18 | unknown / unknown / unknown |
| 16773 | container image | 32 / 1 / 0 | 0 / 0 / unknown |
| 16773 | executable or wrapper path | 48 / 4 / 8 | 0 / 0 / unknown |
| 16773 | other file | 1937 / 500 / 851 | 8 / 1 / unknown |
| 16773 | other project path | 5 / 5 / 0 | 5 / 5 / unknown |
| 16773 | project directory | 8 / 1 / 0 | 0 / 0 / unknown |
| 16773 | project input | 1 / 1 / 0 | 1 / 1 / unknown |
| 16773 | pseudo-file or device | 4753 / 618 / 960 | 3347 / 429 / unknown |
| 16773 | shared library | 3919 / 515 / 3172 | 280 / 10 / unknown |
| 16773 | socket connect | 173 / 6 / 88 | unknown / unknown / unknown |
| 16773 | unnamed file | 1371 / 0 / 450 | 0 / 0 / unknown |

[Every answer by unit and view](lammps-answers.csv) · [Q5 including failed distinct and unnamed counts](lammps-q5.csv) · [Frozen reader evidence](../h-v4-lammps-02/reader.json)
