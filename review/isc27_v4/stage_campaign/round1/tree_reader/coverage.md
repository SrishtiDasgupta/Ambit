# Round 1 job-tree Q5 recount

Raw counts retain repeated events. A distinct named key is the operation, target, transport/port where applicable, and outcome in one job. Records without a usable target are included only in raw counts. The failed column cuts across the resource categories.

| Job | Category | AMBIT raw | AMBIT distinct | AMBIT failed raw | V2 raw | V4 raw |
|---|---|---:|---:|---:|---:|---:|
| 16764 | container image | 32 | 1 | 0 | 0 | 0 |
| 16764 | executable or wrapper path | 48 | 4 | 8 | 0 | 0 |
| 16764 | other file | 1,866 | 496 | 787 | 0 | 0 |
| 16764 | project directory | 8 | 1 | 0 | 0 | 0 |
| 16764 | pseudo-file or device | 453 | 69 | 1 | 0 | 0 |
| 16764 | shared library | 1,614 | 318 | 1,017 | 80 | 80 |
| 16764 | socket connect | 180 | 7 | 88 | unknown | unknown |
| 16764 | unnamed file | 1,275 | 0 | 450 | 0 | 0 |
| 16765 | container image | 32 | 1 | 0 | 0 | 0 |
| 16765 | executable or wrapper path | 48 | 4 | 8 | 0 | 0 |
| 16765 | other file | 1,938 | 500 | 851 | 8 | 8 |
| 16765 | other project path | 4 | 4 | 0 | 4 | 4 |
| 16765 | project directory | 8 | 1 | 0 | 0 | 0 |
| 16765 | project input | 1 | 1 | 0 | 1 | 1 |
| 16765 | pseudo-file or device | 4,723 | 621 | 959 | 3314 | 3314 |
| 16765 | shared library | 3,919 | 515 | 3,172 | 280 | 280 |
| 16765 | socket connect | 193 | 14 | 88 | unknown | unknown |
| 16765 | unnamed file | 1,371 | 0 | 450 | 0 | 0 |
| 16766 | executable or wrapper path | 2 | 2 | 2 | unknown | unknown |
| 16766 | other file | 620 | 485 | 348 | unknown | unknown |
| 16766 | other project path | 3 | 2 | 0 | unknown | unknown |
| 16766 | project directory | 1 | 1 | 0 | unknown | unknown |
| 16766 | pseudo-file or device | 5 | 3 | 1 | unknown | unknown |
| 16766 | shared library | 216 | 109 | 149 | unknown | unknown |
| 16766 | socket connect | 8 | 3 | 4 | unknown | unknown |
| 16766 | unnamed file | 51 | 0 | 18 | unknown | unknown |

V1 and V3 have no worker operation-count source. V2 and V4 supply the application-open projection. Their failed-operation counts remain unknown. GR4J has no V2/V4 application-open witness under this projection. An empty category with a supported channel describes zero observations in the eligible stream. It does not bound all operations performed.

[Per-view raw, distinct, failed and unnamed counts](coverage.csv) · [Per-job totals](coverage-totals.json)
