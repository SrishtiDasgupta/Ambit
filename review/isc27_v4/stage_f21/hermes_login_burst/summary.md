# Hermes login latency on F2.1

24 of 24 measured arms passed and returned 24000 of 24,000 assigned tool calls. Each complete block compares the average of its two DEFAULT arms with the average of its two OFF arms.

| Measure | OFF median (ms) | DEFAULT median (ms) | Mean paired slowdown | 95% CI | One-sided 95% upper bound |
|---|---:|---:|---:|---:|---:|
| end_to_end | 135177.50 | 138394.17 | 2.21% | 1.30% to 3.13% | 2.93% |
| ls | 120.48 | 121.57 | 2.30% | 1.27% to 3.33% | 3.11% |
| cat | 118.11 | 119.50 | 1.90% | 0.76% to 3.05% | 2.80% |
| grep | 118.39 | 119.82 | 1.31% | 0.08% to 2.54% | 2.28% |
| python3 | 159.97 | 163.96 | 2.30% | 0.81% to 3.79% | 3.46% |
| squeue | 137.12 | 140.54 | 2.84% | 1.87% to 3.80% | 3.59% |
| write | 170.23 | 173.75 | 2.43% | 1.63% to 3.22% | 3.05% |

[Block deltas and IQRs](results.json) · [Raw per-command latencies](measured-arms.json.gz)

The earlier F2 block is retained separately. [F2 block receipt](../../stage_h/hermes_login_burst/attempt-03-receipt.json)
