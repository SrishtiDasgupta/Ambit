# E3b failure diagnosis

All 16 attempted arms have retained records. Five carry explicit failure diagnostics. The combined “F2 artifact, cadence or capture witness mismatch” check fired because **capture lifecycle was incomplete**. Every affected host matched the F2 artifact pins, the 128 MiB filesystem ring and the configured 100 ms cadence. No listed failure was counted as passing. [Per-arm witnesses](results.json)

| Job | Mode and shape | Retained failure | Framed filesystem archive data verified through terminal receipts |
| --- | --- | --- | ---: |
| 15956 | DEFAULT, 4 workers | Node2's open generator rejected the release time and rank 0 subsequently timed out waiting for its result. Node3 recorded all five archive terminals and clean collector exits. Delivery worker 1 exceeded the 5 s stop deadline and was killed without acknowledgement. | 3.720 GiB |
| 15958 | DEFAULT, 8 workers | The workload verdict passed. Node8 recorded all five archive terminals and clean collector exits. Delivery worker 1 exceeded the stop deadline and was killed without acknowledgement. | 9.758 GiB |
| 15961 | DEFAULT, 2 workers | The workload verdict passed. Node1 recorded all five archive terminals and clean collector exits. Delivery worker 0 exceeded the stop deadline and was killed without acknowledgement. | 2.484 GiB |
| 15962 | OFF, 2 workers | Node2's open generator rejected the release time and rank 0 timed out waiting for its result. OFF has no AMBIT archive to close. | — |
| 15965 | DEFAULT, 8 workers | On node3 all five recording readers exited 65 before session stop, with no finalized recording reports or archive terminals. The timed step completed its workload command but timed out on the after gate. Node5 had all five archive terminals and a forced, unacknowledged delivery-worker exit. | 8.587 GiB, excluding node3's unverified filesystem stream |

The two node2 generator errors were exit code 2 on a valid numeric release argument. The generator rejects a release that is already past or more than 60 seconds ahead. The retained failures contain no node2 clock sample from inside the generator, so they do not distinguish a late start from an out-of-range clock sample. On node3 in job 15965, reported available spool space at close was 1,096,830,976 bytes and the unacknowledged backlog was 570,426,164 bytes. The recording-reader exit and missing reports are established. The exact reader error and whether the reserve was crossed earlier are unverified.

## Shared archive throughput

At 64,000 opens/s, 680 framed bytes per open give an offered filesystem payload rate of 41.5, 83.0, 166.0 and 332.0 MiB/s for 1, 2, 4 and 8 workers, before any other channels. For successful DEFAULT arms the observed aggregate publication-window rates were 6.4 and 7.5 MiB/s at one worker, 14.4 MiB/s at two and 28.4 MiB/s at four. The denominator spans the earliest retained commit through the latest archive terminal, so the rate includes idle intervals and drain time.

The earlier node1 writer benchmark measured 53.3 MiB/s during active publication and 23.0 MiB/s end to end at its fastest accepted DEFAULT burst. It did not measure the shared server's aggregate bandwidth. The failed E3b arms lack a complete set of commit-time throughput witnesses, and none has synchronized server-side write or queue counters. The shutdown and backlog records show delivery pressure and bound violations. They cannot establish shared NFS saturation. [Writer benchmark](../../../stage_e/writer/summary.md)

Every observed failure in the retained E3b records produced either a failed workload verdict or explicit capture closure diagnostics. This audit makes no claim about events that an incomplete source could not record.
