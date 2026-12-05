# P3 delivery review

**Stage E promotion is on hold.** The delivery comparison passed for 543,644 records (259,994,470 bytes) from one fixed NOAA RF914 and one fixed LAMMPS T001 control. All 60 host/channel streams match their sealed input and direct output byte for byte, including four empty NOAA streams. An additional Stage D successful-exec stream containing site sbatch first-write records also matched. These tests replay the same serialized records through each writer. They establish byte and order preservation at the output boundary.

All sixteen numbered compute hosts have inactive FULL and DEFAULT releases with one collector CPU in their recording policy. Node 1 uses guest CPU 3. Nodes 2–16 use guest CPU 1. Node 4 is the compute host used for the accepted P0 baseline. It has two x86-64 guest CPUs, one thread per guest core, and 15,900 MiB (15.5 GiB) of Slurm-configured memory. The filesystem ring capacity was 16 MiB. The measured login profiles use CPU 15. The live checks read every collector thread’s affinity and placed the load generator on CPU 0 in all three profiles. Slurm still offers both CPUs on nodes 2–16 for jobs. Reserving one would leave one application CPU on each of the four fixed-route nodes, where the existing route places two ranks. The eight-rank route and scheduler allocation have not been requalified. These measurements establish isolated single-worker behavior. Nodes 1–3 also lack the local spool and shared archive directories specified by the staged profiles.

## Sustained loopback TCP

| Host | Profile | Highest verified sustained rate (operations/s) | Offered round trips/s at that point | Clean trials |
| --- | --- | ---: | ---: | ---: |
| white-lion-login | OFF | 396,457 (application only) | — | — |
| white-lion-login | FULL | 127,999 | 64,000 | 4/6 |
| white-lion-login | DEFAULT | 344,891 | unpaced | 6/6 |
| white-lion-node4 | OFF | 448,910 (application only) | — | — |
| white-lion-node4 | FULL | 127,884 | 64,000 | 4/6 |
| white-lion-node4 | DEFAULT | 343,045 | 256,000 | 6/6 |

Each round trip contains one 4 KiB send and one matching receive. Each row uses the lowest achieved rate across three consecutive five-second intervals of the selected trial. These are observed lower bounds on the tested grid. Loss refers to enabled channels with a clean native terminal, zero ring reservation failures and a matching archive receipt. OFF measures throughput without telemetry. DEFAULT cannot measure transfer loss. The rate data include every offered and achieved rate, loss counter, delivery outcome and trial with incomplete evidence.

## Incomplete sustained-rate trials

| Host | Profile | Offered round trips/s | Process | Success | Filesystem | Connect | DNS | Transfer | Missing delivery receipts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| white-lion-login | FULL | 256000 | ≥0 | ≥0 | 0 | 0 | 0 | 24,849 | filesystem, network-connect, network-transfer, process, success |
| white-lion-login | FULL | unpaced | ≥0 | 0 | 0 | 0 | 0 | 34,430 | process |
| white-lion-node4 | FULL | 256000 | ≥0 | 0 | 0 | 0 | 0 | 25,123 | process |
| white-lion-node4 | FULL | unpaced | 0 | 0 | 0 | 0 | 0 | 83,112 | none |

A lower-bound symbol gives the last live kernel counter when the producer’s terminal could not be authenticated. Every clean trial in the preceding table had zero terminal ring reservation failures for every enabled source.

## P0 microbenchmarks repeated

Median elapsed nanoseconds per operation follow. Each timed cell has 100,000 samples after 1,000 warm-up iterations. Results JSON includes the 25th and 75th percentiles and both source inventories. A dagger marks a collector exit during the timed workload. A star marks a fresh supplemental capture used because a preceding workload had already lost a collector. Timings with native losses remain visible.

### white-lion-login

| Operation | OFF | FULL | DEFAULT |
| --- | ---: | ---: | ---: |
| file_write | 629 | 1,366 | 733 |
| file_read | 461 | 1,182 | 541 |
| pipe_write | 433 | 1,199 | 531 |
| pipe_read | 455 | 1,101 | 486 |
| tcp_send | 3,164 | 10,034 | 3,726 |
| tcp_recv | 3,350 | 9,895 | 3,659 |
| udp_sendto | 2,877 | 4,747 | 3,524 |
| udp_recvfrom | 711 | 2,073 | 826 |
| unix_write | 968 | 2,426 | 1,073 |
| unix_read | 921 | 2,278 | 1,023 |
| existing_open_close | 1,486 | 1,834† | 1,731† |
| missing_open | 949 | 1,166† | 1,089† |
| tcp_connect | 9,097 | 23,779* | 16,392* |
| fork_exec_wait | 317,722 | 348,230* | 353,466* |

| Mixed block | Process | Success | Filesystem | Connect | DNS | Transfer | Capture closed cleanly | Delivery receipts missing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| OFF | off | off | off | off | off | off | off | none |
| FULL | 0 | 0 | 0 | 0 | 0 | 127219 | no | none |
| DEFAULT | 0 | 0 | 0 | 0 | 0 | off | no | none |

Counts come from each producer at closure. Process and successful-exec counts come from authenticated last segments. A disabled channel has no loss estimate.

### white-lion-node4

| Operation | OFF | FULL | DEFAULT |
| --- | ---: | ---: | ---: |
| file_write | 627 | 1,350 | 728 |
| file_read | 513 | 1,157 | 538 |
| pipe_write | 430 | 1,152 | 528 |
| pipe_read | 394 | 1,154 | 474 |
| tcp_send | 3,216 | 5,273 | 3,796 |
| tcp_recv | 3,332 | 5,063 | 3,675 |
| udp_sendto | 2,851 | 4,924 | 3,440 |
| udp_recvfrom | 727 | 2,178 | 842 |
| unix_write | 951 | 2,520 | 1,072 |
| unix_read | 988 | 2,429 | 998 |
| existing_open_close | 1,483 | 3,284 | 3,302 |
| missing_open | 947 | 1,811 | 1,819 |
| tcp_connect | 8,701 | 22,596 | 23,257 |
| fork_exec_wait | 297,307 | 331,305 | 328,070 |

| Mixed block | Process | Success | Filesystem | Connect | DNS | Transfer | Capture closed cleanly | Delivery receipts missing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| OFF | off | off | off | off | off | off | off | none |
| FULL | 0 | 0 | 59889 | 0 | 0 | 13172 | no | none |
| DEFAULT | 0 | 0 | 72236 | 0 | 0 | off | no | none |

Counts come from each producer at closure. Process and successful-exec counts come from authenticated last segments. A disabled channel has no loss estimate.

## Effect on delivery writes

- During the FULL TCP workload on white-lion-login, the transfer collector issued 1,086 write syscalls for 71,102,592 bytes in P3. P0 recorded 202,160 writes for 71,160,320 bytes. The byte totals include successfully delivered traffic from the node-wide collector.
- During the FULL TCP workload on white-lion-node4, the transfer collector issued 1,086 write syscalls for 71,102,592 bytes in P3. P0 recorded 192,563 writes for 67,782,176 bytes. The byte totals include successfully delivered traffic from the node-wide collector.

P0 used different CPU placement. This comparison describes write aggregation. End-to-end scientific slowdown requires paired application runs on the chosen Stage E placement.

In the FULL mixed block on white-lion-login, the filesystem writer reported 1 queue overflow, with 25,021,920 bytes written. Zero filesystem ring reservation failures can coexist with this userspace loss.

In the DEFAULT mixed block on white-lion-login, the filesystem writer reported 1 queue overflow, with 36,950,592 bytes written. Zero filesystem ring reservation failures can coexist with this userspace loss.

## Expectations that did not hold

The first fleet inventory hit a privilege-escalation timeout. Its read-only retry succeeded across all 17 hosts. Two early login FULL attempts stopped at the executable identity check before timing. A subsequent FULL setup referenced an unissued candidate manifest, and an initial DEFAULT setup rejected the length of its run name. These pre-workload failures are retained separately in the results.

The native login mixed stress block overflowed the filesystem output queue. Attempt 04 recorded one queue overflow after 29,519,616 accepted bytes. The sampling harness originally lost the rest of that block when the process exited. Recovery retained the failure and measured the source population at both boundaries of each subsequent workload. The rate grid uses fresh captures to keep losses at one offered rate from disqualifying another rate.

A single collector CPU exposed a launch race. During setup, the child still exposed the Python interpreter through procfs. The launcher now waits for that transition before its existing UID and executable digest checks. A synchronous filesystem collector also legitimately emits an empty async-queue diagnostic. Its native terminal and archive receipt remain mandatory.

The accepted P0 transfer and exec kernel objects are retained. The P1 return hook and P2 socket redesign were excluded. DEFAULT omits the combined transfer/lifecycle collector. FULL supplies that selective comparison. Application slowdown on a reserved-core eight-rank route remains unmeasured.

## Verification

The portable suite reported 7 failed, 7277 passed, 140 skipped in 536.76s (0:08:56). The seven pre-existing native-run registry failures concern expired selectors. Writer fault tests cover timeout, close, full buffer, EINTR, short writes, zero writes and ENOSPC. The receipt binds the release artifacts, native reports, raw input controls and per-host placement. Regenerate this review with the retained inputs using `python3.11 -m src.ambit.isc_perf_delivery_report --destination /path/to/fresh-directory`.
