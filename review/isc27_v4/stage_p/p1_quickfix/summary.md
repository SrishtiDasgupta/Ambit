# E1 write-return comparison

The median FULL minus OFF cost fell in 8 of 28 host/operation comparisons and rose in 20. These descriptive contrasts come from one block per setting. They do not establish an overall application speedup.

The five kernels verified 165 successful execs and 160 first stdout writes. All five negative controls excluded other executables' stdout. The independent live review reported 5 unique submissions, including the two jobs submitted from one session within the same second.

The quantity in the final column is the change in FULL minus OFF between releases. A negative value means lower measured overhead on P1 for that operation. P0 and P1 ran sequentially. Quartiles describe observations within one block per host and setting.

## white-lion-login

| Operation | P0 OFF ns | P0 FULL ns | P1 OFF ns | P1 FULL ns | Change ns |
| --- | ---: | ---: | ---: | ---: | ---: |
| file_write | 626 | 1363 | 626 | 1362 | -1 |
| file_read | 462 | 1236 | 486 | 1150 | -110 |
| pipe_write | 430 | 793 | 427 | 1144 | +354 |
| pipe_read | 402 | 747 | 389 | 1082 | +348 |
| tcp_send | 3167 | 6755 | 3168 | 11556 | +4800 |
| tcp_recv | 3378 | 6837 | 3372 | 6934 | +103 |
| udp_sendto | 2877 | 6052 | 2889 | 6674 | +610 |
| udp_recvfrom | 713 | 2582 | 748 | 2421 | -196 |
| unix_write | 954 | 3137 | 956 | 3294 | +155 |
| unix_read | 920 | 3023 | 929 | 3199 | +167 |
| existing_open_close | 1491 | 3772 | 1497 | 3788 | +10 |
| missing_open | 948 | 2222 | 959 | 2252 | +19 |
| tcp_connect | 13453 | 25330 | 13116 | 26049 | +1056 |
| fork_exec_wait | 1848981 | 1956793 | 1830637 | 1966066 | +27617 |

On this host the median FULL overhead on a cached 4 KiB read changed from 774 to 664 ns. On the corresponding write it changed from 737 to 736 ns. The TCP send overhead changed from 3588 to 8388 ns.

The FULL capture completed cleanly. Every expected delivery terminal arrived.

In the FULL TCP cell the transfer collector issued 202,154 output writes for 71,158,208 bytes.

## white-lion-node4

| Operation | P0 OFF ns | P0 FULL ns | P1 OFF ns | P1 FULL ns | Change ns |
| --- | ---: | ---: | ---: | ---: | ---: |
| file_write | 621 | 1365 | 633 | 1361 | -16 |
| file_read | 460 | 1175 | 524 | 1155 | -84 |
| pipe_write | 434 | 779 | 429 | 1180 | +406 |
| pipe_read | 457 | 749 | 394 | 1096 | +410 |
| tcp_send | 3161 | 5071 | 3148 | 5075 | +17 |
| tcp_recv | 3293 | 4910 | 3295 | 4861 | -51 |
| udp_sendto | 2851 | 4779 | 2838 | 4797 | +31 |
| udp_recvfrom | 722 | 2134 | 735 | 2076 | -71 |
| unix_write | 978 | 1710 | 944 | 2489 | +813 |
| unix_read | 948 | 1690 | 919 | 2390 | +729 |
| existing_open_close | 1503 | 2178 | 1099 | 3237 | +1463 |
| missing_open | 958 | 1184 | 686 | 1787 | +875 |
| tcp_connect | 8739 | 16161 | 8700 | 16125 | +3 |
| fork_exec_wait | 527455 | 489555 | 594503 | 488011 | -68592 |

On this host the median FULL overhead on a cached 4 KiB read changed from 715 to 631 ns. On the corresponding write it changed from 744 to 728 ns. The TCP send overhead changed from 1910 to 1927 ns.

The FULL capture reported incomplete source capture. Every expected delivery terminal arrived.

- filesystem recorded 66531 ring reservation failures and 0 aggregate pending-update failures among 404291 reported operations. Collector exit code was 1.

- network-transfer recorded 225561 ring reservation failures and 1 aggregate pending-update failures among 607550 reported operations. Collector exit code was 1.

The network collector also identified an unsupported socket with family=10 type=3 protocol=58 operation=5. The component counters and the original diagnostic are retained in results.json.

In the FULL TCP cell the transfer collector issued 138,815 output writes for 48,862,880 bytes.

The candidate changes the E1 write-return attachment. The network sensor still admits descriptor candidates at syscall entry, and the per-frame transfer output path is identical. The scope-check reorder was withheld because it changes cleanup across cgroup migration. P1 measured microbenchmarks and verified scheduler attribution. An application slowdown result requires paired application runs.

All five host configurations matched the preflight after the controls. Both microbenchmark hosts also restored their predecessor hook after each block.

The first live controller launcher returned a local permission error before activation or submission. Bash then executed the same frozen controller. The first attempt log is retained.

The portable suite reported 7 failed, 7258 passed, 140 skipped in 530.29s (0:08:50). The baseline records the existing expired-selector registry failures. The tests added after suite collection were also run in the focused P1 verification, which reported 43 passed in 1.21s.

Offline replay uses a fresh directory with `python3.11 -m src.ambit.isc_perf_e1 publish --destination temp/isc-p1-offline-replay`.
