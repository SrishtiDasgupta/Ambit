# E2 pre-registered overhead prediction

The forecast uses a 240-second OFF application phase. The table gives predicted added wall time per job and the corresponding percentage of that phase. The nominal LAMMPS row assumes 2,000 additional steps. Before measuring any arm, the OFF workload-sizing pilots will determine the fixed step count. The equation and coefficients below are frozen for that update. Each route uses one launch per rank.

| Route | DEFAULT, extra s | DEFAULT, % | FULL, extra s | FULL, % |
|---|---:|---:|---:|---:|
| NOAA | 0.002554 | 0.001064 | 0.003026 | 0.001261 |
| LAMMPS | 0.062067 | 0.025861 | 1.436380 | 0.598492 |
| GR4J | 0.002642 | 0.001101 | 0.003104 | 0.001293 |

For each compute host, multiply attributed operation counts by the median P3b paired ON-minus-adjacent-OFF cost on node1 at 128 MiB and shared placement. Sum those products on each host. The point estimate takes the largest host total and divides it by the number of ranks there. This assumes balanced ranks working concurrently. The JSON also reports the estimate when local ranks serialize their overhead. P3b costs include the effects of enabled hooks even for operations without a dedicated source in DEFAULT.

NOAA uses the eight-rank RF914 login-fetch job 15152. GR4J uses the single-rank E912 grouped job 15157. Both use their historical startup and input counts once. The longer in-memory calculations are assumed to add negligible counted operating-system calls. LAMMPS starts with the eight-rank T001 in-run job 14894. For TCP sends and receives, every additional step adds the median 2,000-step Stage D parent count minus the 12-step T001 count, divided by 1,988. The five parent job IDs and every coefficient are in the generator. Node4 had incomplete transfer evidence, so its slope uses the median over nodes 5–7. Changes in message fragmentation, rank waiting and instrumentation under MPI can change actual costs.

Successful opens use the open/close control, ENOENT the missing-open control, and successful execs the fork/exec/wait control. UNIX stream operations use the UNIX socketpair rates. Failed non-ENOENT opens, non-TCP connects, file and pipe read/write counts, unclassified socket families, login preparation, queue wait and archive closure have no matching job count and price in this model. Their incremental cost is set to zero in the point prediction. This makes the forecast falsifiable but incomplete, especially for FULL. Comparison uses the observed per-run timings and retained failures.

Each route uses six four-arm blocks. For DEFAULT or FULL, each block runs OFF, profile, profile, OFF. Blocks alternate their ordering across profiles as DEFAULT/FULL, FULL/DEFAULT, DEFAULT/FULL. This yields twelve OFF, six DEFAULT and six FULL arms per route. Work, host placement and instrument configuration are frozen before measurement. Retain every assigned slot and its actual duration, including phases outside 180–300 seconds. Report timing with each channel’s evidence closure and guest steal.
