# Stage P observer baseline

Microbenchmark times are median nanoseconds per operation. Each cell has 100,000 timed samples after 1,000 warm-up operations. Quartiles and collector counters are in the results file. These are within-run distributions. The network sensors cover the host cgroup and descendants. Their counters include background traffic and the operator's session. Each paired socket loop makes 101,000 sends and 101,000 receives including warm-up. The local-file loop reuses one 4 KiB region in the page cache. Timings use CLOCK_MONOTONIC.

## white-lion-login

| Operation | OFF | Full | Minus transfer | Minus DNS | Core |
| --- | ---: | ---: | ---: | ---: | ---: |
| file_write | 626 | 1363 | 735 | 1359 | 738 |
| file_read | 462 | 1236 | 553 | 1168 | 551 |
| pipe_write | 430 | 793 | 534 | 780 | 548 |
| pipe_read | 402 | 747 | 516 | 751 | 496 |
| tcp_send | 3167 | 6755 | 3703 | 6681 | 3237 |
| tcp_recv | 3378 | 6837 | 3662 | 6684 | 3438 |
| udp_sendto | 2877 | 6052 | 3478 | 5127 | 3024 |
| udp_recvfrom | 713 | 2582 | 821 | 2378 | 790 |
| unix_write | 954 | 3137 | 1097 | 3232 | 1070 |
| unix_read | 920 | 3023 | 1034 | 2912 | 1019 |
| existing_open_close | 1491 | 3772 | 4887 | 3877 | 3915 |
| missing_open | 948 | 2222 | 2796 | 2318 | 2334 |
| tcp_connect | 13453 | 25330 | 24559 | 25409 | 23432 |
| fork_exec_wait | 1848981 | 1956793 | 1947126 | 1954102 | 1950179 |

Each accepted block restored its preceding hook. Native terminal closure was full=True, minus-transfer=True, minus-dns=True, core=True.

## white-lion-node4

| Operation | OFF | Full | Minus transfer | Minus DNS | Core |
| --- | ---: | ---: | ---: | ---: | ---: |
| file_write | 621 | 1365 | 759 | 1348 | 721 |
| file_read | 460 | 1175 | 565 | 1153 | 543 |
| pipe_write | 434 | 779 | 554 | 1150 | 530 |
| pipe_read | 457 | 749 | 506 | 1085 | 481 |
| tcp_send | 3161 | 5071 | 3760 | 4591 | 3285 |
| tcp_recv | 3293 | 4910 | 3571 | 4673 | 3405 |
| udp_sendto | 2851 | 4779 | 3502 | 4273 | 2978 |
| udp_recvfrom | 722 | 2134 | 825 | 2108 | 804 |
| unix_write | 978 | 1710 | 1061 | 2465 | 1114 |
| unix_read | 948 | 1690 | 1019 | 2397 | 1020 |
| existing_open_close | 1503 | 2178 | 3294 | 3296 | 3373 |
| missing_open | 958 | 1184 | 1819 | 1818 | 1886 |
| tcp_connect | 8739 | 16161 | 23345 | 15666 | 22845 |
| fork_exec_wait | 527455 | 489555 | 511810 | 511049 | 546790 |

Each accepted block restored its preceding hook. Native terminal closure was full=False, minus-transfer=False, minus-dns=False, core=False.

- core had incomplete capture. filesystem had 76128 ring reservation failures and 0 pending update failures among 404291 operations. Missing delivery terminals were []. Its timings include this loss.

- full had incomplete capture. filesystem had 123578 ring reservation failures and 0 pending update failures among 404291 operations. network-transfer had 112633 ring reservation failures and 0 pending update failures among 607535 operations. Missing delivery terminals were []. Its timings include this loss.

- minus-dns had incomplete capture. filesystem had 87533 ring reservation failures and 0 pending update failures among 404291 operations. network-transfer had 196169 ring reservation failures and 0 pending update failures among 607653 operations. Missing delivery terminals were []. Its timings include this loss.

- minus-transfer had incomplete capture. filesystem had 86387 ring reservation failures and 0 pending update failures among 404291 operations. Missing delivery terminals were []. Its timings include this loss.

## Fixed scientific routes

Times cover the foreground scientific step including launch. Collector snapshots span preparation and dispatch as well. Peak RSS is the process-lifetime high-water mark. A missing wake-up rate means the kernel did not export the per-thread counter.

| Route / setting | Pair | OFF s | ON s | Difference s | Slowdown % |
| --- | ---: | ---: | ---: | ---: | ---: |
| noaa-full | 1 | 1.924005 | 2.250762 | 0.326756 | +16.98 |
| noaa-full | 2 | 1.819497 | 2.139538 | 0.320041 | +17.59 |
| noaa-full | 3 | 1.820369 | 2.050221 | 0.229851 | +12.63 |
| noaa-core | 1 | 1.854649 | 1.940349 | 0.085700 | +4.62 |
| noaa-core | 2 | 1.834000 | 1.952702 | 0.118702 | +6.47 |
| noaa-core | 3 | 1.843420 | 1.856716 | 0.013295 | +0.72 |
| lammps-full | 1 | 3.554133 | 3.592971 | 0.038838 | +1.09 |
| lammps-full | 2 | 2.924065 | 3.600068 | 0.676002 | +23.12 |
| lammps-full | 3 | 2.989637 | 3.118775 | 0.129138 | +4.32 |
| lammps-core | 1 | 2.900910 | 3.052912 | 0.152002 | +5.24 |
| lammps-core | 2 | 2.413904 | 3.206469 | 0.792565 | +32.83 |
| lammps-core | 3 | 2.407182 | 3.200972 | 0.793790 | +32.98 |

- noaa-full had 3/3 valid pairs. Mean slowdown was +15.73% (range +12.63% to +17.59%). The mean paired difference was +0.292216 s.
- noaa-core had 3/3 valid pairs. Mean slowdown was +3.94% (range +0.72% to +6.47%). The mean paired difference was +0.072566 s.
- lammps-full had 3/3 valid pairs. Mean slowdown was +9.51% (range +1.09% to +23.12%). The mean paired difference was +0.281326 s.
- lammps-core had 3/3 valid pairs. Mean slowdown was +23.68% (range +5.24% to +32.98%). The mean paired difference was +0.579452 s.

### Expectation that did not hold

The three NOAA core pairs had lower mean paired slowdown than the three full pairs (3.94% and 15.73%). Their OFF arms also differed. Mean OFF times were 1.844 s in the core cohort and 1.855 s in the full cohort. The separate cohorts give descriptive comparisons.

The three LAMMPS core pairs had higher mean paired slowdown than the three full pairs (23.68% and 9.51%). Their OFF arms also differed. Mean OFF times were 2.574 s in the core cohort and 3.156 s in the full cohort. The separate cohorts give descriptive comparisons.


## Application capture health

- ambit-observation-p0-full-lammps-01-1 on white-lion-node4 had collector exits {'network-transfer': 1}, missing delivery terminals [] and audit errors {}. network-transfer had 0 ring drops, 1 aggregate update failures and detailed failure counters ['detail_capture_failures=1', 'detail_unsupported_socket_type=1']

## Interpretation

In the three historical Stage D T001 pairs, the two LAMMPS integration loops themselves took +0.159 s, +0.107 s, +0.094 s longer with the observer. Part of the overhead occurred during the simulation. The remaining foreground time also includes MPI setup, application work outside the two loops and teardown.

- B1 on white-lion-login. FULL minus FULL without transfer was +683 ns per file read, +628 ns per file write, +231 ns per pipe read and +3175 ns per TCP receive. Each contrast includes capture and delivery.
  At that file-read difference, 0.25 s corresponds to roughly 366,032 serial reads. The application runs do not establish such a count on the critical path.
- B1 on white-lion-node4. FULL minus FULL without transfer was +610 ns per file read, +606 ns per file write, +243 ns per pipe read and +1339 ns per TCP receive. Each contrast includes capture and delivery.
  At that file-read difference, 0.25 s corresponds to roughly 409,836 serial reads. The application runs do not establish such a count on the critical path.

- B2. The S3 node 4 failure was one unsupported raw IPv6 send. The component counters reported zero detail-map update failures and zero entry capture failures. Among 2,478,778 records, 2,449,144 were TCP sends or receives with process name lmp, including 514,343 receives returning EAGAIN. This rejects map exhaustion as the diagnosis for that loss. Capacity under other levels of concurrency remains unmeasured.
- B3. The four generic descriptor syscall returns reach a candidate delete before checking scope. Both target hosts observe the root cgroup for network traffic. No out-of-scope savings are identifiable here.
- B4. The qualified E1 raw syscall-exit handler performs its pending-write lookup on every syscall return. All four enabled configurations retain E1. P0 supplies no isolated estimate of its cost.

The socket-only replacement has a compatibility gate. A regression test varied only the numeric descriptor on the same socket receive. The socket identity stayed constant and the normalized operation ID changed. The 400-byte v0.4 record already carries Unix pathname context. Dropping the descriptor or reusing that layout would change what existing readers can establish. The qualified transfer source has no sendmmsg or recvmmsg syscall admission. Adding their per-message operations would also change the population counted by the sensor.

- B5 on white-lion-login. The 6 native collectors used configured CPU allowance [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] and a 16,777,216-byte filesystem ring. Process and filesystem ring polling wakes on data and has a 1 ms timeout. Native collector CPU seconds and peak KiB by role follow. The intervals cover the eight workload blocks, excluding attachment and shutdown.

| Collector | CPU s | Peak KiB |
| --- | ---: | ---: |
| filesystem | 13.85 | 51,776 |
| network-connect | 0.79 | 13,636 |
| network-dns | 0.32 | 13,504 |
| network-transfer | 2.59 | 15,176 |
| process | 16.50 | 16,756 |
| success | 6.37 | 13,416 |

The transfer collector made 202,160 write syscalls for 71,160,320 bytes during the FULL TCP cell on white-lion-login. The counter comes from the collector process itself. Its current callback issues one output write per accepted frame.

- B5 on white-lion-node4. The 6 native collectors used inherited scheduler placement (the release specifies no CPU allowance) and a 16,777,216-byte filesystem ring. Process and filesystem ring polling wakes on data and has a 1 ms timeout. Native collector CPU seconds and peak KiB by role follow. The intervals cover the eight workload blocks, excluding attachment and shutdown.

| Collector | CPU s | Peak KiB |
| --- | ---: | ---: |
| filesystem | 1.80 | 13,600 |
| network-connect | 0.41 | 13,508 |
| network-dns | 0.02 | 13,524 |
| network-transfer | 0.70 | 15,208 |
| process | 2.29 | 16,632 |
| success | 1.44 | 13,460 |

The transfer collector made 192,563 write syscalls for 67,782,176 bytes during the FULL TCP cell on white-lion-node4. The counter comes from the collector process itself. Its current callback issues one output write per accepted frame.

FULL and core differ in both DNS and lifecycle/transfer. Their scientific route comparison cannot isolate one of those sources. The tables compare short foreground steps. Scaling with application duration requires a separate measurement. Open failures, pending operations, source closure, and recording and delivery failures retain their original meanings. Disabled sources cannot answer questions that require their evidence.

The first login OFF setup failed before timing because bpftool was unavailable. The accepted attempts used a read-only libbpf inventory. Each instrumented micro setting has its attached programs checked against the OFF inventory. Both macro cohorts restored the original five passive hooks.

The portable suite ran against the working tree including the E1 candidate tests. Outcome was 7 failed, 7257 passed, 140 skipped in 534.70s (0:08:54). The seven registry tests also failed before Stage P because their run selectors had expired. The collector wake-up counter was unavailable with kernel scheduler statistics disabled. Context switch counts are provided separately. The cluster checks recorded Slurm queue and hook state.

To replay from the retained evidence, run `python3.11 -m src.ambit.isc_perf_report --destination temp/isc-p0-review-replay` from this checkout with a fresh destination. The receipt binds the release manifests, binaries, raw timing inputs and rendered outputs.
