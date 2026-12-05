# Filesystem writer backpressure on White Lion node1

The P3b and candidate writers reproduced all 195,538 records (131,401,536 bytes) across the ten sealed NOAA RF914 and LAMMPS T001 filesystem streams. Each output matched the input digest and closed cleanly. The injected ring reservation failure preserved delivered bytes and closed incomplete.

| Profile | Highest achieved zero-loss opens/s | P3b reference opens/s | Active archive MiB/s at new bound | End-to-end MiB/s |
|---|---:|---:|---:|---:|
| DEFAULT | 191,464 | 192,888 | 53.3 | 23.0 |
| FULL | 211,966 | 186,844 | 54.1 | 21.1 |

Each arm supplies three two-second workload intervals. The bound is the slowest interval in the fastest arm with exact present/missing open counts, all enabled channels clean, and complete archive delivery. It is an achieved point on a finite grid.

| Profile | Offered /s | Achieved /s | Clean | Queue waits | FS ring misses | Archive MiB/s, active / end-to-end |
|---|---:|---:|---|---:|---:|---:|
| DEFAULT | 1000 | 1,000 | yes | 0 | 0 | 15.7 / 0.5 |
| DEFAULT | 4000 | 4,000 | yes | 0 | 0 | 30.9 / 1.7 |
| DEFAULT | 16000 | 15,971 | yes | 0 | 0 | 29.8 / 6.5 |
| DEFAULT | 64000 | 63,998 | yes | 0 | 0 | 48.9 / 19.8 |
| DEFAULT | 256000 | 182,907 | yes | 0 | 0 | 51.4 / 22.6 |
| DEFAULT | unpaced | 191,464 | yes | 0 | 0 | 53.3 / 23.0 |
| FULL | 1000 | 1,000 | yes | 0 | 0 | 15.9 / 0.4 |
| FULL | 4000 | 4,000 | yes | 0 | 0 | 32.7 / 1.5 |
| FULL | 16000 | 15,999 | yes | 0 | 0 | 29.8 / 6.2 |
| FULL | 64000 | 63,998 | yes | 0 | 0 | 44.1 / 20.5 |
| FULL | 256000 | 211,966 | yes | 0 | 0 | 54.1 / 21.1 |
| FULL | unpaced | 183,716 | yes | 2544 | 0 | 48.0 / 22.7 |

Archive throughput uses committed filesystem payload bytes including the eight-byte frame around each record. Active throughput divides bytes by the union of segment publication intervals measured on the archive filesystem. End-to-end throughput includes the source workload, asynchronous drain and archive closure. Both are effective payload rates.

Complete channel counters, placement, steal time, archive intervals and failed arms are recorded in results.json. The two fixed controls were replayed offline. The rate grid ran live on the 8-vCPU node1 with shared CPU placement and collector nice −5.
