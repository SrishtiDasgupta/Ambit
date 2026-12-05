# P3b delivery performance on the resized pool

On node1 with the 128 MiB filesystem ring and shared placement, DEFAULT verified 192,888 opens/s and FULL verified 186,844 opens/s across the three two-second intervals. On node1 with the 128 MiB filesystem ring and reserved placement, DEFAULT verified 63,986 opens/s and FULL verified 63,998 opens/s across the three two-second intervals.

DEFAULT includes the process, successful-exec, filesystem, network-connect and DNS collectors. FULL also includes network-transfer v0.3. All performance arms run on node1 and login. The six guests used the qualified E1 and transfer BPF objects.

## Platform and placement

| Host | Flavor | vCPUs | Kernel | Nova hostId |
|---|---|---:|---|---|
| white-lion-login | compute-inhpc.xxlarge | 16 | 5.15.0-203-generic | 022c1d3f9671762540ccbb6b00e357b3454292221f6dbf8afeb4797a |
| white-lion-node1 | compute-inhpc.xlarge | 8 | 5.15.0-204-generic | 60efad846cdde1f5a7a8b15bb2197b61f4081c87ef51868876aae126 |
| white-lion-node2 | compute-inhpc.xlarge | 8 | 5.15.0-204-generic | 022c1d3f9671762540ccbb6b00e357b3454292221f6dbf8afeb4797a |
| white-lion-node3 | compute-inhpc.xlarge | 8 | 5.15.0-204-generic | 022c1d3f9671762540ccbb6b00e357b3454292221f6dbf8afeb4797a |
| white-lion-node4 | compute-inhpc.xlarge | 8 | 5.15.0-204-generic | 022c1d3f9671762540ccbb6b00e357b3454292221f6dbf8afeb4797a |
| white-lion-node5 | compute-inhpc.xlarge | 8 | 5.15.0-204-generic | 022c1d3f9671762540ccbb6b00e357b3454292221f6dbf8afeb4797a |

The guest CPU model is Intel(R) Xeon(R) Silver 4316 CPU @ 2.30GHz.
The flavor and hostId come from Nova and are matched to the UUID returned by guest metadata. Each arm records its guest boot ID, CPU model, kernel, vCPU count and workload-interval steal fraction. The two benchmark hosts ran concurrently and use the shared archive. Timed applications ran under the workload UID on CPU 0 in a fresh observed cgroup. The Slurm allocations independently witnessed the usable CPU masks.

Slurm allocation 15326 for placement-inspect admitted OS CPUs [0, 1, 2, 3, 4, 5, 6, 7] on white-lion-node1.
Slurm allocation 15327 for placement-reserve-a3 admitted OS CPUs [0, 1, 2, 3, 4, 5, 6] on white-lion-node1.
Slurm allocation 15331 for placement-reserve-a4 admitted OS CPUs [0, 1, 2, 3, 4, 5, 6] on white-lion-node1.
Slurm allocation 15329 for placement-restore-a3 admitted OS CPUs [0, 1, 2, 3, 4, 5, 6, 7] on white-lion-node1.
Slurm allocation 15333 for placement-restore-a4 admitted OS CPUs [0, 1, 2, 3, 4, 5, 6, 7] on white-lion-node1.
The reserved five-node allocation 15328 verified CPUs [0, 1, 2, 3, 4, 5, 6] on every resized node.
The restored five-node allocation 15330 verified CPUs [0, 1, 2, 3, 4, 5, 6, 7] on every resized node.
After restoration the Slurm configuration SHA-256 matched its original value on every participating host, including the controller.
The reserved five-node allocation 15332 verified CPUs [0, 1, 2, 3, 4, 5, 6] on every resized node.
The restored five-node allocation 15334 verified CPUs [0, 1, 2, 3, 4, 5, 6, 7] on every resized node.
After restoration the Slurm configuration SHA-256 matched its original value on every participating host, including the controller.

Reserving one of eight vCPUs costs 12.5% of the schedulable CPU count on each compute node. Across nodes 1–5, application capacity falls from 40 to 35 vCPUs. The login control compares host affinity and priority. It has no Slurm allocation capacity. The recording owner, native collectors and delivery helpers inherit the selected affinity. The priority increase in the unreserved arm applies to native collector threads. Because CPU affinity and collector priority change together, the measurement estimates the combined placement effect.

## Open rate and loss onset

Values are achieved opens/s in the slowest of three consecutive bins. Each rate arm alternates successful opens and ENOENT. The pacing clock is checked every 32 attempts. A verified bound requires exact archived witness counts and clean delivery for every enabled source. The onset column gives the first tested offered rate with demonstrated loss. It can differ from the first inconclusive or failed arm.

| Host | Placement | Ring (MiB) | Profile | Highest verified opens/s | First offered opens/s with loss | Achieved opens/s in that failed arm | Affected sources at onset |
|---|---|---:|---|---:|---:|---:|---|
| white-lion-login | reserved | 64 | DEFAULT | 63,997 | 256000 | 255,961 | filesystem |
| white-lion-login | reserved | 64 | FULL | 63,998 | 256000 | 255,993 | filesystem |
| white-lion-login | reserved | 128 | DEFAULT | 63,998 | 256000 | 255,993 | filesystem |
| white-lion-login | reserved | 128 | FULL | 63,998 | 256000 | 255,969 | filesystem |
| white-lion-login | shared | 64 | DEFAULT | 63,997 | unpaced | 195,121 | filesystem |
| white-lion-login | shared | 64 | FULL | 195,854 | 256000 | 208,408 | filesystem |
| white-lion-login | shared | 128 | DEFAULT | 185,533 | none observed | — | — |
| white-lion-login | shared | 128 | FULL | 206,620 | unpaced | 188,257 | filesystem |
| white-lion-node1 | reserved | 64 | DEFAULT | 63,998 | 256000 | 255,993 | filesystem |
| white-lion-node1 | reserved | 64 | FULL | 63,996 | 256000 | 255,993 | filesystem |
| white-lion-node1 | reserved | 128 | DEFAULT | 63,986 | 256000 | 255,992 | filesystem |
| white-lion-node1 | reserved | 128 | FULL | 63,998 | 256000 | 255,993 | filesystem |
| white-lion-node1 | shared | 64 | DEFAULT | 185,235 | 256000 | 217,144 | filesystem |
| white-lion-node1 | shared | 64 | FULL | 185,568 | none observed | — | — |
| white-lion-node1 | shared | 128 | DEFAULT | 192,888 | 256000 | 186,936 | filesystem |
| white-lion-node1 | shared | 128 | FULL | 186,844 | 256000 | 195,567 | filesystem |

| Host | Placement | Ring (MiB) | Profile | First excluded offered opens/s | Filesystem ring failures | Writer overflow incidents | Arms missing delivery terminals |
|---|---|---:|---|---:|---:|---:|---:|
| white-lion-login | reserved | 64 | DEFAULT | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-login | reserved | 64 | FULL | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-login | reserved | 128 | DEFAULT | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-login | reserved | 128 | FULL | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-login | shared | 64 | DEFAULT | 256000 | 0 (6/6) | 1 (6/6) | 1 |
| white-lion-login | shared | 64 | FULL | 256000 | 0 (6/6) | 1 (6/6) | 0 |
| white-lion-login | shared | 128 | DEFAULT | 256000 | 0 (6/6) | 0 (6/6) | 1 |
| white-lion-login | shared | 128 | FULL | unpaced | 0 (6/6) | 1 (6/6) | 0 |
| white-lion-node1 | reserved | 64 | DEFAULT | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-node1 | reserved | 64 | FULL | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-node1 | reserved | 128 | DEFAULT | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-node1 | reserved | 128 | FULL | 256000 | 0 (6/6) | 2 (6/6) | 0 |
| white-lion-node1 | shared | 64 | DEFAULT | 256000 | 0 (6/6) | 1 (6/6) | 0 |
| white-lion-node1 | shared | 64 | FULL | none | 0 (6/6) | 0 (6/6) | 0 |
| white-lion-node1 | shared | 128 | DEFAULT | 256000 | 0 (6/6) | 1 (6/6) | 0 |
| white-lion-node1 | shared | 128 | FULL | 256000 | 0 (6/6) | 1 (6/6) | 0 |

The filesystem ring and writer queue have a combined configured capacity of 128 MiB at the smaller setting and 192 MiB at the larger setting. Counts in parentheses give the number of rate arms with a native counter. The writer records the first overflow and closes the stream as incomplete. The number of missing opens, when available, comes from the workload and archive counts in results.json.

## P0 microbenchmarks

Both placements used the 128 MiB ring for the P0 timings. The operation table reports median nanoseconds across run medians and the inclusive interquartile range. Each timed run used 100,000 iterations after 1,000 warm-up iterations. Each ON run is paired with the adjacent OFF at its end of the ABBA block. Times enter the main table when the scheduled collectors and attached programs were present at both boundaries of the operation. The JSON also reports the subset with clean closure, the subset at or below 5% steal, sample counts and paired differences.

On node1 with shared placement, the median TCP send cost was 3,158, 3,691, 11,713 ns for OFF, DEFAULT and FULL, respectively. On node1 with reserved placement, the median TCP send cost was 3,150, 3,688, 5,287 ns for OFF, DEFAULT and FULL, respectively.

| Host | Placement | Operation | OFF median [Q1, Q3] | DEFAULT median [Q1, Q3] | FULL median [Q1, Q3] |
|---|---|---|---:|---:|---:|
| white-lion-login | reserved | existing_open_close | 1483 [1011, 1492.5] (n=12) | 3451 (n=1) | 3350 (n=1) |
| white-lion-login | reserved | file_read | 454.5 [319.75, 461.25] (n=12) | 544 [541, 586.75] (n=6) | 1194 [1181.5, 1196.75] (n=6) |
| white-lion-login | reserved | file_write | 627 [425.75, 636.25] (n=12) | 737.5 [734, 739.5] (n=6) | 1371 [1367.75, 1376.5] (n=6) |
| white-lion-login | reserved | fork_exec_wait | 312084 [309911, 313500] (n=12) | 354291 (n=1) | 346994 (n=1) |
| white-lion-login | reserved | missing_open | 941 [645.75, 948] (n=12) | 1947 (n=1) | 1858 (n=1) |
| white-lion-login | reserved | pipe_read | 394 [269.5, 404] (n=12) | 495 [490.75, 497.75] (n=6) | 1118.5 [1104, 1139] (n=6) |
| white-lion-login | reserved | pipe_write | 430 [292, 448.75] (n=12) | 537.5 [537, 538] (n=6) | 1146.5 [1143.25, 1152.75] (n=6) |
| white-lion-login | reserved | tcp_connect | 8727.5 [8710, 8759] (n=12) | 19487 (n=1) | 22904 (n=1) |
| white-lion-login | reserved | tcp_recv | 3341.5 [2277.75, 3355.5] (n=12) | 3642.5 [3640.25, 3644.75] (n=6) | 5062.5 [5023.25, 5174.5] (n=6) |
| white-lion-login | reserved | tcp_send | 3158 [2172.5, 3184.5] (n=12) | 3702.5 [3676.25, 3724.25] (n=6) | 5198.5 [5142, 5227.25] (n=6) |
| white-lion-login | reserved | udp_recvfrom | 700 [482.25, 708.75] (n=12) | 807.5 [807, 818.5] (n=6) | 2155.5 [2147.75, 2208.25] (n=6) |
| white-lion-login | reserved | udp_sendto | 2865 [1946.5, 2880] (n=12) | 3454 [3445.25, 3474] (n=6) | 4819.5 [4781.25, 4967.25] (n=6) |
| white-lion-login | reserved | unix_read | 915 [635.75, 925.75] (n=12) | 1019.5 [1017.5, 1027.5] (n=6) | 2350.5 [2320.5, 2389.5] (n=6) |
| white-lion-login | reserved | unix_write | 952 [659.75, 967.75] (n=12) | 1095.5 [1072, 1118.25] (n=6) | 2454.5 [2409.25, 2477.25] (n=6) |
| white-lion-login | shared | existing_open_close | 1486 [1012.75, 1491.25] (n=12) | 4027 [3950, 4050.75] (n=6) | 3915 [3817.75, 3985.25] (n=6) |
| white-lion-login | shared | file_read | 455 [318.75, 465.75] (n=12) | 577.5 [552.75, 606] (n=6) | 1185 [1177.5, 1203] (n=6) |
| white-lion-login | shared | file_write | 626 [432.5, 627] (n=12) | 740.5 [738.5, 741.75] (n=6) | 1362 [1360.25, 1364.5] (n=6) |
| white-lion-login | shared | fork_exec_wait | 313174 [311521, 314820] (n=12) | 356770 [356118, 359905] (n=6) | 356344 [353698, 358729] (n=6) |
| white-lion-login | shared | missing_open | 944 [647, 948.25] (n=12) | 2304 [2259.75, 2325] (n=6) | 2292 [2262.5, 2361.25] (n=6) |
| white-lion-login | shared | pipe_read | 396.5 [271.75, 404.75] (n=12) | 486 [481, 491] (n=6) | 1123.5 [1101, 1151.25] (n=6) |
| white-lion-login | shared | pipe_write | 431 [316.75, 432] (n=12) | 540 [529.75, 557] (n=6) | 1143.5 [1139, 1155.5] (n=6) |
| white-lion-login | shared | tcp_connect | 9085 [8869.75, 13169.5] (n=12) | 24879 [24430.5, 25912.5] (n=6) | 27722.5 [26842.2, 27859.5] (n=6) |
| white-lion-login | shared | tcp_recv | 3353.5 [2277.75, 3361.5] (n=12) | 3670 [3656.5, 3678.25] (n=6) | 11588 [10408, 11703] (n=6) |
| white-lion-login | shared | tcp_send | 3172 [2153.75, 3182.25] (n=12) | 3727 [3698.5, 3731.5] (n=6) | 11738 [10600, 11807.2] (n=6) |
| white-lion-login | shared | udp_recvfrom | 704.5 [480.5, 713.75] (n=12) | 826 [820.25, 828.75] (n=6) | 2413.5 [2339.5, 2417.75] (n=6) |
| white-lion-login | shared | udp_sendto | 2875.5 [1945.25, 2884.5] (n=12) | 3458 [3455, 3467.75] (n=6) | 11581.5 [11437.2, 11700.2] (n=6) |
| white-lion-login | shared | unix_read | 929 [651.75, 958.5] (n=12) | 1024 [1022.25, 1027.25] (n=6) | 2741 [2707.5, 2798.5] (n=6) |
| white-lion-login | shared | unix_write | 954.5 [684, 960] (n=12) | 1069.5 [1066.75, 1074.5] (n=6) | 4488 [3230, 5579.5] (n=6) |
| white-lion-node1 | reserved | existing_open_close | 1483 [1006.75, 1485] (n=12) | unavailable (n=0) | 3334 [3333.5, 3335] (n=3) |
| white-lion-node1 | reserved | file_read | 457.5 [312.75, 463] (n=12) | 549 [542.25, 559.5] (n=6) | 1166.5 [1156.5, 1182.5] (n=6) |
| white-lion-node1 | reserved | file_write | 616.5 [419, 619.75] (n=12) | 725 [721.25, 728.75] (n=6) | 1341.5 [1339.5, 1352.5] (n=6) |
| white-lion-node1 | reserved | fork_exec_wait | 308191 [306922, 308495] (n=12) | unavailable (n=0) | 345604 [344919, 347774] (n=3) |
| white-lion-node1 | reserved | missing_open | 952 [650, 957.25] (n=12) | unavailable (n=0) | 1876 [1872.5, 1877.5] (n=3) |
| white-lion-node1 | reserved | pipe_read | 397 [277, 402.25] (n=12) | 488.5 [476.5, 504.25] (n=6) | 1106.5 [1099.25, 1117.5] (n=6) |
| white-lion-node1 | reserved | pipe_write | 427 [290.75, 432.5] (n=12) | 529.5 [527.5, 530.75] (n=6) | 1144 [1138.5, 1170.5] (n=6) |
| white-lion-node1 | reserved | tcp_connect | 8896 [8773.75, 13092.2] (n=12) | unavailable (n=0) | 22661 [22521, 24484.5] (n=3) |
| white-lion-node1 | reserved | tcp_recv | 3336 [2268.5, 3349] (n=12) | 3652.5 [3610, 3667.25] (n=6) | 5157 [5013.25, 6371] (n=6) |
| white-lion-node1 | reserved | tcp_send | 3149.5 [2143.5, 3166.75] (n=12) | 3688 [3685.75, 3708.25] (n=6) | 5287 [5140.25, 7055.25] (n=6) |
| white-lion-node1 | reserved | udp_recvfrom | 730 [498.75, 735.25] (n=12) | 843 [824.5, 852.5] (n=6) | 2063 [2043.75, 2104.75] (n=6) |
| white-lion-node1 | reserved | udp_sendto | 2895.5 [1987.75, 2905] (n=12) | 3476 [3468, 3493.75] (n=6) | 4743 [4726.25, 4745.5] (n=6) |
| white-lion-node1 | reserved | unix_read | 919.5 [658, 941] (n=12) | 1022.5 [1004.25, 1061] (n=6) | 2386 [2362.25, 2415] (n=6) |
| white-lion-node1 | reserved | unix_write | 949.5 [674.25, 953.25] (n=12) | 1063.5 [1059.25, 1074.5] (n=6) | 2420 [2416.25, 2443.25] (n=6) |
| white-lion-node1 | shared | existing_open_close | 1482 [1362.25, 1485.25] (n=12) | 3797 [3762, 3816.25] (n=6) | 3725 [3651.75, 3766.75] (n=6) |
| white-lion-node1 | shared | file_read | 460.5 [422, 464.75] (n=12) | 553 [551.25, 554.75] (n=6) | 1167.5 [1157.5, 1179.75] (n=6) |
| white-lion-node1 | shared | file_write | 618 [566.5, 619] (n=12) | 739.5 [735.5, 748] (n=6) | 1349 [1342.75, 1362.75] (n=6) |
| white-lion-node1 | shared | fork_exec_wait | 310376 [308528, 313490] (n=12) | 352182 [348598, 354251] (n=6) | 349544 [345924, 356598] (n=6) |
| white-lion-node1 | shared | missing_open | 954 [874.5, 956] (n=12) | 2216 [2161.5, 2268.25] (n=6) | 2139 [2088.5, 2179] (n=6) |
| white-lion-node1 | shared | pipe_read | 397 [357.5, 398.75] (n=12) | 482 [472.75, 484.5] (n=6) | 1092 [1089.25, 1097] (n=6) |
| white-lion-node1 | shared | pipe_write | 427.5 [390.25, 428.5] (n=12) | 529.5 [525.25, 532.25] (n=6) | 1147.5 [1134, 1159.5] (n=6) |
| white-lion-node1 | shared | tcp_connect | 9087.5 [8837.75, 13250.5] (n=12) | 24425.5 [23915.2, 25220.8] (n=6) | 25578.5 [25256.8, 26326.2] (n=6) |
| white-lion-node1 | shared | tcp_recv | 3358.5 [3064.75, 3375] (n=12) | 3659 [3641, 3672.5] (n=6) | 11529 [9014, 11587.8] (n=6) |
| white-lion-node1 | shared | tcp_send | 3157.5 [2889.25, 3163] (n=12) | 3691 [3679.75, 3697] (n=6) | 11713 [11598, 11837] (n=6) |
| white-lion-node1 | shared | udp_recvfrom | 737 [667.75, 747.5] (n=12) | 830.5 [827.25, 844.25] (n=6) | 2337 [2296, 2831.75] (n=6) |
| white-lion-node1 | shared | udp_sendto | 2895 [2656.5, 2911] (n=12) | 3447.5 [3438.5, 3456.5] (n=6) | 11446.5 [8975.25, 11637.8] (n=6) |
| white-lion-node1 | shared | unix_read | 936.5 [851.25, 953.5] (n=12) | 1020 [1016, 1039] (n=6) | 2699.5 [2673.75, 2733.5] (n=6) |
| white-lion-node1 | shared | unix_write | 956.5 [875.5, 963.5] (n=12) | 1064.5 [1063.25, 1096.5] (n=6) | 2748.5 [2723, 2819.75] (n=6) |

## Reserved-CPU timing follow-up

The supplemental ABBA blocks placed TCP connect and fork/exec before the open workload. Each group had six scheduled DEFAULT and FULL runs and twelve OFF runs. Values are median nanoseconds [Q1, Q3] across runs with all scheduled collectors and programs live before and after the operation. Counts show how many runs met that condition. The primary table above retains its original operation order and sample population.

| Host | Operation | OFF | DEFAULT | FULL |
|---|---|---:|---:|---:|
| white-lion-login | existing_open_close | 1006.5 [1004.75, 1012] (n=12) | unavailable (n=0) | unavailable (n=0) |
| white-lion-login | fork_exec_wait | 310232 [309666, 313566] (n=12) | 347953 [344762, 349084] (n=6) | 352400 [348309, 353226] (n=6) |
| white-lion-login | missing_open | 640 [637.75, 647.25] (n=12) | unavailable (n=0) | unavailable (n=0) |
| white-lion-login | tcp_connect | 13099.5 [8736.75, 13179] (n=12) | 17694 [16352, 21682.8] (n=6) | 17557.5 [17453, 21468.2] (n=6) |
| white-lion-node1 | existing_open_close | 1005.5 [1004, 1006] (n=12) | unavailable (n=0) | unavailable (n=0) |
| white-lion-node1 | fork_exec_wait | 311362 [309432, 312200] (n=12) | 343360 [342321, 344914] (n=6) | 343645 [343309, 345112] (n=6) |
| white-lion-node1 | missing_open | 648 [646, 650] (n=12) | unavailable (n=0) | unavailable (n=0) |
| white-lion-node1 | tcp_connect | 13146.5 [8773.5, 13252.5] (n=12) | 21031.5 [18051, 22479] (n=6) | 20026 [17514.5, 22481.2] (n=6) |

Of 24 observer-on follow-up arms, 24 retained the full scheduled profile through TCP connect, 24 through fork/exec and 0 through the open workload. The last count limits the reserved-CPU open latency estimate.

## Expectations and retained failures

Steal time was available for 254 of 256 attempted arms. Of the measured intervals, 0 exceeded 5% aggregate steal. Both /proc/stat samples are retained in results.json for each measured interval. A missing interval is recorded as unavailable.

- Of 16 qualification controls, 14 met all closure and workload checks.
- Of 96 open-rate arms, 72 met all closure and workload checks.
- Of 96 P0 timing arms, 73 met all closure and workload checks.
- Of 48 supplemental reserved-CPU timing arms, 24 met all closure and workload checks.
- white-lion-node4 64 MiB qualification attempt a1 ended with collector readiness timed out. A later successful control is identified separately in results.json.
- white-lion-node5 64 MiB qualification attempt a1 ended with collector readiness timed out. A later successful control is identified separately in results.json.
- 16 operation/profile/placement estimates have fewer than five verified live-profile observations. Their sample counts are explicit in results.json.

The native filesystem writer recorded queue overflow in 65 arms. Each overflow remains visible in the per-arm counters and excludes the arm from a zero-loss bound.
Under shared placement, 48 of 48 rate arms returned a filesystem ring counter. They recorded 0 failed ring reservations. The writer overflowed in 6 arms and 2 arms lacked at least one enabled channel's archive terminal.
The 6 shared rate arms with an open-count mismatch archived 2,168,255 fewer witnessed opens than the workload completed in total.
Under reserved placement, 48 of 48 rate arms returned a filesystem ring counter. They recorded 0 failed ring reservations. The writer overflowed in 16 arms and 0 arms lacked at least one enabled channel's archive terminal.
The 16 reserved rate arms with an open-count mismatch archived 42,498,060 fewer witnessed opens than the workload completed in total.
Open-rate qualification detected loss in 14 of 16 tested host, placement, ring and profile combinations.
In 5 rate grids a higher offered setting passed after an earlier setting was excluded. The three-bin minima and the offered settings identify the tested bounds.
FULL's highest verified open rate was lower than DEFAULT's in 3 of 8 matched comparisons with bounds for both profiles.

P3b measures individual operations and open-stream delivery. Whole-application measurements on the earlier Stage D release averaged 30.7% slowdown over five NOAA pairs and 24.4% over three LAMMPS pairs. Whole-application slowdown on the resized P3b DEFAULT release remains unmeasured. [Stage D paired application times](../../stage_d/overhead/summary.md)

Recompute the results from the committed evidence with `python3.11 -m src.ambit.isc_perf_p3b_review recheck` from the repository root.
