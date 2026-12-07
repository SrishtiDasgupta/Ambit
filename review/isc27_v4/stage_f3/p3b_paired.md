# P3b paired block reanalysis

The data file contains paired deltas for every operation, host, block and profile in Stage F and F2. The two adjacent comparisons are retained separately. The block estimate averages the two ON minus OFF deltas. [Paired data](p3b_paired.json)

## Node2 OFF medians

| Operation | Stage F | F2 all | F2 DEFAULT and FULL blocks | F2 before ON | F2 after ON |
| --- | ---: | ---: | ---: | ---: | ---: |
| pipe_read | 392.0 | 282.5 | 387.5 | 269.0 | 392.0 |
| file_read | 455.0 | 351.0 | 459.5 | 315.0 | 463.0 |
| tcp_send | 3116.0 | 2144.0 | 3122.0 | 2126.0 | 3132.0 |
| existing_open_close | 1478.5 | 1026.5 | 1485.0 | 1004.0 | 1486.0 |
| fork_exec_wait | 304900.5 | 305725.0 | 305725.0 | 306256.0 | 305194.0 |

All times are ns per operation. Node2 showed two timing bands in both campaigns. Stage F had 5 of 12 OFF arms with file reads below 400 ns. F2 had 10 of 18, while the DEFAULT and FULL subset still had 5 of 12. The six OFF arms added for DEFAULT-outside changed the pooled median. With like-for-like profiles, file reads moved from 455 to 459.5 ns and pipe reads from 392 to 387.5 ns.

The two OFF positions also differ, which the paired data keeps visible. Boot ID, workload binary, guest identity and pre-existing BPF program tags agreed. Measured steal was near zero in both stages. The receipts lack per-arm frequency and physical-host scheduling measurements, so the cause of the two bands remains unresolved.

## F2 block estimates

Each cell uses the two adjacent ON minus OFF pairs from the same block. Values are ns per operation. The JSON has each adjacent comparison and all original operation families.

| Host | Block | Profile | Pipe read | File read | TCP send | Existing open/close | Fork/exec/wait |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| white-lion-node1 | 1 | default | 66.0 | 112.5 | 551.0 | 2880.0 | 46019.0 |
| white-lion-node1 | 2 | full | 735.0 | 786.0 | 8896.0 | 2421.5 | 39158.0 |
| white-lion-node1 | 3 | default-outside | 131.0 | 129.5 | 708.0 | 702.0 | 17288.0 |
| white-lion-node1 | 4 | full | 747.5 | 780.0 | 6234.5 | 2224.0 | 48235.5 |
| white-lion-node1 | 5 | default-outside | 148.0 | 142.5 | 765.5 | 687.0 | 14189.5 |
| white-lion-node1 | 6 | default | 83.0 | 90.5 | 561.5 | 2280.0 | 40230.5 |
| white-lion-node1 | 7 | default-outside | 217.5 | 254.0 | 1082.5 | 695.5 | 18314.0 |
| white-lion-node1 | 8 | default | 82.5 | 91.0 | 587.0 | 2492.0 | 46416.5 |
| white-lion-node1 | 9 | full | 740.5 | 774.5 | 9152.5 | 2556.5 | 46136.5 |
| white-lion-node2 | 1 | default | 89.0 | 93.0 | 564.5 | 2568.0 | 44486.5 |
| white-lion-node2 | 2 | full | 753.5 | 776.5 | 9151.5 | 2886.5 | 36529.5 |
| white-lion-node2 | 3 | default-outside | 214.5 | 231.0 | 1246.5 | 934.0 | 10932.5 |
| white-lion-node2 | 4 | full | 754.5 | 777.5 | 9074.5 | 2483.0 | 33344.0 |
| white-lion-node2 | 5 | default-outside | 162.0 | 161.0 | 743.5 | 705.5 | 11971.5 |
| white-lion-node2 | 6 | default | 156.5 | 145.5 | 1031.5 | 2660.5 | 40928.0 |
| white-lion-node2 | 7 | default-outside | 214.5 | 240.0 | 1292.0 | 917.0 | 14056.5 |
| white-lion-node2 | 8 | default | 153.0 | 192.0 | 1082.0 | 2644.5 | 35970.5 |
| white-lion-node2 | 9 | full | 749.5 | 753.5 | 6416.0 | 2492.5 | 40464.5 |
