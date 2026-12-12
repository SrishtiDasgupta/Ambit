# Round 3 disagreements and Q2 clock sensitivity

## Frozen view disagreements

| Question | V1 vs AMBIT | V2 vs AMBIT | V3 vs AMBIT | V4 vs AMBIT | Independent check |
|---|---:|---:|---:|---:|---|
| Q3 | 7 | 0 | 0 | 6 | Slurm allocation records, returned job IDs and the separate login process-lifecycle stream |
| Q5 | 0 | 48 | 0 | 48 | No independent per-process I/O accounting set for the scoped workloads |
| Q7 | 0 | 20 | 0 | 20 | Fixture digests and science scores corroborate input availability or output quality. They do not measure bytes read or exact open counts. |

All other scored questions have zero paired conflicts. An unknown on one side does not count as a conflict. The 74 V4 conflicts are **74 differences between answer values**, rather than 74 independently established errors. The ledger contains both answers for every flagged comparison, including the seven V1 comparisons. [All 149 comparisons](conflicts.csv)

* **Q3.** For five background calls, independently walking fork, exec and exit records from their bound executors reproduced AMBIT's entire observed exec sequence. V4 stopped at the call-return window. Counts were 69, 27 and 71 for LAMMPS and 26 and 26 for GR4J. These checks use a separate event stream from successful-exec counting and share the operator's executor binding. For the sixth V4 conflict, both lists of four execs matched. The tool returned 16783 and Slurm recorded a submitted job that was cancelled before allocation. V4 preserved the submitted job; AMBIT reported no credited allocation. The V1 conflicts include six submissions where both views name the same job but V1 lacks login execs, plus 16783. [Indexed process witnesses](conflicts-execs.json) · [LAMMPS accounting](../h-v4-lammps-03/window.json)
* **Q5.** Among 48 frozen V4 conflicts, raw and distinct counts agreed on 14, only distinct counts agreed on six, and both differed on 28. V4 has no worker failure count. The generous job-scope projection supplies a separate sensitivity result with different scope; neither its extra runtime/helper opens nor missing failures constitute independent evidence that the strict workload count is incorrect. [Per-job and per-category counts](tables-q5.csv)
* **Q7.** All 20 V4 conflicts agree on the observed read-open count. V4 reports paths and AMBIT adds object information. Neither measures bytes consumed. A matching fixture checksum corroborates the staged input's contents, not the identity of the opener. [Compared answers and sources](conflicts.csv)

## Q2 with synchronized clocks

| Workflow | Worker read-capable data-path opens | Frozen V4 resolved / unknown | Frozen AMBIT resolved / unknown | Ordered cross-call pairs | Latest observed producer | Older producer superseded | Byte consumption verified |
|---|---:|---:|---:|---:|---:|---:|---:|
| NOAA | 125 | 0 / 10 | 0 / 10 | 10 | 4 | 6 | 0 |
| LAMMPS | 249 | 0 / 0 | 0 / 0 | 0 | 0 | 0 | 0 |
| GR4J | 0 | 0 / 0 | 0 / 0 | 0 | 0 | 0 | 0 |
| **Total** | **374** | **0 / 10** | **0 / 10** | **10** | **4** | **6** | **0** |

The ten ordered pairs have the same unit identities as the ten frozen unknowns. A sensitivity model that assumes a shared pathname retains the latest observed version, and treats a read-open as use, selects four producers. Six earlier truncations were superseded before the corresponding open. With a requirement for an **actual positive-byte read of the prepared object**, V4 and AMBIT each resolve **zero** of those ten. The file sensor recorded opens, permissions and return values. The trial packets lack per-open byte-transfer evidence. The executed Python scripts, checksums and output scorer cannot independently identify the bytes returned by a specific file descriptor. [Per-pair flags, bounds, writers and consumers](q2-clock.json)

| Reading job | Earlier observed truncations | Latest login open ordinal | Latest-to-consumer margin |
|---|---:|---:|---:|
| 16779 | 1 | 47154 | 24.52 s |
| 16780 | 2 | 49833 | 24.35 s |
| 16781 | 3 | 51681 | 26.32 s |
| 16782 | 4 | 54993 | 25.27 s |

**Population and joins.** The same scan runs on every scheduled slot. It indexes successful creation/truncation opens by login processes and by processes in earlier jobs. It considers successful worker opens with read access; it excludes write-only opens, directory opens, O_PATH, failed opens and software/system paths. It also checks same-job mutations as possible intervening writers. Writer and reader must belong to distinct calls, producer call ordered before consumer call. The sensitivity grants ordinary job-level I/O records with a job tag, access flags, pathname and time across every process in the job's captured scope. Worker membership uses that scope alone. Login call placement uses the harness executor window and login fork records; worker job ownership uses the returned Slurm ID and a unique in-window sbatch. Neither E1 nor worker ancestry is consulted. Local paths match within a host and boot, while cross-host names require a shared path. Mutations from an uncredited call can block a latest-writer assignment. The archived job I/O is an upper-bound proxy for what such site instrumentation could supply.

The index contained worker mutations for jobs 16779–16782 (3, 3, 2, 3), 16784 (26) and 16785 (35). None matched a later job's successful read-open under the cross-call rule. No worker ran in 16783 or GR4J. The ledger includes the worker input path inventory per job, including jobs without any cross-call pair. A synthetic control exercises a positive earlier-job producer on another worker as well as a write-only consumer, a failed open, reversed time and a nonshared path. [Projection code](q2_clock.py) · [Controls](q2_controls.py)

**Clock assumption.** Same-host/boot comparisons use native monotonic times. For each host and boot with successful-exec samples, the cross-host model forms an offset envelope from the minimum of all `realtime_min_ns - boot_ns` and maximum of all `realtime_max_ns - boot_ns`. It adds that envelope to writer-open return time and consumer-open entry time. Only disjoint ranges establish order. The raw hook bounds calibrate a host-local conversion. Using the sampled envelope between samples assumes no larger intervening drift or clock step; comparing realtime across hosts additionally assumes a synchronized wall clock. No retained time-service error certificate bounds cross-host skew. For the ten observed candidates the smallest positive margin was 24.348994089 s. Ordering survives an added relative-clock error below that margin (or symmetric independent ±error below half that margin per host). The full envelope, sample counts and pair bounds are retained in nanoseconds. [Clock inputs and margins](q2-clock.json)
