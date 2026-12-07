# D3d NOAA channel comparisons

Each ON arm uses its adjacent OFF partner. DEFAULT combines the five diagnostic channels. All collectors use nominal 100 ms waits.

| ON sources | Valid pairs | Median slowdown [Q1, Q3] |
|---|---:|---|
| process | 4 | -1.20% [-2.24, -0.93] |
| success | 4 | 2.38% [0.78, 3.78] |
| filesystem | 4 | 0.37% [-1.21, 2.57] |
| network-connect | 4 | -0.21% [-0.32, 0.39] |
| network-dns | 4 | 0.75% [-1.38, 2.98] |
| filesystem, network-connect, network-dns, process, success | 4 | 1.24% [-1.85, 4.24] |

## Separate OFF syscall diagnostic

| Rank | Threads at attach | Observed threads | Syscall entries/s | Minor faults | Major faults |
|---|---:|---:|---:|---:|---:|
| 0 | 1 | 1 | 8.23 | 4460 | 33 |
| 1 | 1 | 1 | 8.30 | 4441 | 30 |

The per-rank perf counts report every observed syscall type, counting window and PID coverage. The OFF diagnostic lies outside the paired population.
