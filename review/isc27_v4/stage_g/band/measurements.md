# Band measurements

Elapsed node time was 120.00 minutes. All 5078 sample invocations are retained.

## Plain workload

| Operation | Phase | Fast | Slow | Intermediate | Unavailable | Slow share | Block slow shares |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| pipe_read | off | 0 | 144 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | off | 0 | 144 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | default | 0 | 132 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | default | 0 | 132 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | after-default | 0 | 401 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | after-default | 0 | 401 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | noop | 0 | 150 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | noop | 0 | 150 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | after-noop | 0 | 192 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | after-noop | 0 | 192 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | runtime-detached | 0 | 120 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | runtime-detached | 0 | 120 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| pipe_read | after-runtime-detached | 0 | 132 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |
| tcp_send | after-runtime-detached | 0 | 132 | 0 | 0 | 100.0% | 100.0% / 100.0% / 100.0% / 100.0% / 100.0% / 100.0% |

## Perf by measured band

Cells are medians for the benchmark invocation. Full counter coverage, unavailable counts and per-block values are in the JSON. Effective GHz uses cycles per unit of guest task-clock.

| Operation | Phase | Band | n | Median ns | cycles | instructions | ipc | effective_ghz | context-switches | cache-misses | dTLB-loads | dTLB-load-misses | iTLB-loads | iTLB-load-misses | ref-cycles |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| pipe_read | off | slow | 144 | 398.50 | 281,049,462.00 | 446,444,805.00 | 1.59 | 2.02 | 10.00 | 47,420.50 | 133,200,249.50 | 6,595.50 | — | 88,738.00 | 313,156,914.00 |
| tcp_send | off | slow | 144 | 3,162.00 | 1,618,399,301.50 | 2,758,604,590.50 | 1.70 | 2.27 | 23.00 | 67,308.00 | 791,336,980.50 | 197,595.50 | — | 4,469,454.50 | 1,620,435,054.00 |
| pipe_read | default | slow | 132 | 484.50 | 327,339,613.00 | 557,253,656.00 | 1.70 | 2.05 | 14.00 | 49,108.50 | 165,368,758.00 | 7,030.50 | — | 89,820.50 | 357,356,244.00 |
| tcp_send | default | slow | 132 | 3,382.00 | 1,698,869,131.50 | 2,908,068,781.00 | 1.71 | 2.27 | 42.50 | 68,857.50 | 836,121,833.50 | 222,424.50 | — | 4,566,285.00 | 1,701,099,826.00 |
| pipe_read | after-default | slow | 400 | 399.00 | 281,985,083.50 | 446,574,043.50 | 1.58 | 2.02 | 12.00 | 49,354.50 | 133,279,531.50 | 6,614.50 | — | 54,431.00 | 314,907,260.00 |
| tcp_send | after-default | slow | 397 | 3,161.00 | 1,621,228,446.00 | 2,758,578,447.00 | 1.70 | 2.27 | 23.00 | 67,311.00 | 791,343,522.00 | 180,341.00 | — | 4,463,499.00 | 1,624,069,652.00 |
| pipe_read | noop | slow | 150 | 398.00 | 281,297,701.00 | 446,395,924.00 | 1.59 | 2.02 | 12.00 | 47,592.00 | 133,186,349.00 | 6,541.50 | — | 67,053.00 | 313,027,424.00 |
| tcp_send | noop | slow | 150 | 3,162.00 | 1,617,021,746.00 | 2,758,732,586.50 | 1.71 | 2.27 | 25.00 | 66,526.50 | 791,403,056.00 | 200,907.50 | — | 4,476,586.50 | 1,620,396,598.00 |
| pipe_read | after-noop | slow | 192 | 399.00 | 280,977,671.50 | 446,772,570.50 | 1.59 | 2.03 | 12.00 | 47,442.50 | 133,331,170.50 | 6,570.00 | — | 61,752.50 | 312,631,502.00 |
| tcp_send | after-noop | slow | 192 | 3,163.00 | 1,617,870,666.00 | 2,758,676,715.00 | 1.71 | 2.27 | 24.00 | 64,730.00 | 791,370,311.50 | 174,150.50 | — | 4,455,831.00 | 1,619,549,554.00 |
| pipe_read | runtime-detached | slow | 120 | 398.00 | 281,340,553.50 | 446,717,075.00 | 1.59 | 2.02 | 14.00 | 48,201.00 | 133,315,911.00 | 6,494.50 | — | 73,517.50 | 313,283,460.00 |
| tcp_send | runtime-detached | slow | 120 | 3,163.00 | 1,622,893,470.50 | 2,759,051,554.00 | 1.70 | 2.26 | 48.00 | 70,045.00 | 791,501,618.00 | 193,384.50 | — | 4,441,630.50 | 1,632,216,436.00 |
| pipe_read | after-runtime-detached | slow | 132 | 399.00 | 281,017,974.00 | 446,770,627.00 | 1.59 | 2.02 | 10.00 | 47,333.00 | 133,323,932.00 | 6,464.00 | — | 39,488.00 | 314,545,470.00 |
| tcp_send | after-runtime-detached | slow | 131 | 3,160.00 | 1,615,373,523.00 | 2,758,654,564.00 | 1.71 | 2.27 | 25.00 | 66,355.00 | 791,346,459.00 | 153,514.00 | — | 4,456,641.00 | 1,617,660,196.00 |

## Post-detach recovery

Times are seconds from verified detachment unless noted. The first fast reading counts as recovery only when followed by two more fast plain readings. If the first sample is already fast, the transition is left-censored at that sample. The recorded OFF window bounds right-censored cases. Late slow readings are reported separately because the return to fast can be temporary.

| Block | Intervention | Operation | Stop to detach verification | First sample | First of three fast | Third fast | Slow samples | Late slow samples | Last slow | Follow-up end |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | default | pipe_read | 2.47 | 0.15 | — | — | 67.00 | — | 356.15 | 356.15 |
| 1 | default | tcp_send | 2.47 | 0.88 | — | — | 67.00 | — | 356.95 | 356.95 |
| 1 | noop | pipe_read | 0.01 | 0.15 | — | — | 32.00 | — | 146.16 | 146.16 |
| 1 | noop | tcp_send | 0.01 | 0.87 | — | — | 32.00 | — | 146.92 | 146.92 |
| 1 | runtime-detached | pipe_read | 3.08 | 0.15 | — | — | 22.00 | — | 86.17 | 86.17 |
| 1 | runtime-detached | tcp_send | 3.08 | 0.87 | — | — | 22.00 | — | 86.89 | 86.89 |
| 2 | default | pipe_read | 2.49 | 0.15 | — | — | 67.00 | — | 356.16 | 356.16 |
| 2 | default | tcp_send | 2.49 | 0.88 | — | — | 67.00 | — | 356.87 | 356.87 |
| 2 | noop | pipe_read | 0.01 | 0.15 | — | — | 32.00 | — | 146.18 | 146.18 |
| 2 | noop | tcp_send | 0.01 | 0.87 | — | — | 32.00 | — | 146.90 | 146.90 |
| 2 | runtime-detached | pipe_read | 1.91 | 0.15 | — | — | 22.00 | — | 86.17 | 86.17 |
| 2 | runtime-detached | tcp_send | 1.91 | 0.87 | — | — | 22.00 | — | 86.94 | 86.94 |
| 3 | default | pipe_read | 2.36 | 0.15 | — | — | 67.00 | — | 356.15 | 356.15 |
| 3 | default | tcp_send | 2.36 | 0.87 | — | — | 67.00 | — | 356.88 | 356.88 |
| 3 | noop | pipe_read | 0.01 | 0.15 | — | — | 32.00 | — | 146.16 | 146.16 |
| 3 | noop | tcp_send | 0.01 | 0.88 | — | — | 32.00 | — | 146.87 | 146.87 |
| 3 | runtime-detached | pipe_read | 1.83 | 0.15 | — | — | 22.00 | — | 86.15 | 86.15 |
| 3 | runtime-detached | tcp_send | 1.83 | 0.88 | — | — | 22.00 | — | 86.87 | 86.87 |
| 4 | default | pipe_read | 2.10 | 0.15 | — | — | 67.00 | — | 356.15 | 356.15 |
| 4 | default | tcp_send | 2.10 | 0.87 | — | — | 67.00 | — | 356.88 | 356.88 |
| 4 | noop | pipe_read | 0.01 | 0.15 | — | — | 32.00 | — | 146.15 | 146.15 |
| 4 | noop | tcp_send | 0.01 | 0.87 | — | — | 32.00 | — | 146.87 | 146.87 |
| 4 | runtime-detached | pipe_read | 2.69 | 0.15 | — | — | 22.00 | — | 86.17 | 86.17 |
| 4 | runtime-detached | tcp_send | 2.69 | 0.87 | — | — | 22.00 | — | 86.90 | 86.90 |
| 5 | default | pipe_read | 2.55 | 0.15 | — | — | 66.00 | — | 350.19 | 350.19 |
| 5 | default | tcp_send | 2.55 | 0.87 | — | — | 66.00 | — | 350.92 | 350.92 |
| 5 | noop | pipe_read | 0.01 | 0.16 | — | — | 32.00 | — | 146.15 | 146.15 |
| 5 | noop | tcp_send | 0.01 | 0.87 | — | — | 32.00 | — | 146.88 | 146.88 |
| 5 | runtime-detached | pipe_read | 2.49 | 0.15 | — | — | 22.00 | — | 86.18 | 86.18 |
| 5 | runtime-detached | tcp_send | 2.49 | 0.87 | — | — | 22.00 | — | 86.90 | 86.90 |
| 6 | default | pipe_read | 2.32 | 0.15 | — | — | 67.00 | — | 356.16 | 356.16 |
| 6 | default | tcp_send | 2.32 | 0.87 | — | — | 67.00 | — | 356.87 | 356.87 |
| 6 | noop | pipe_read | 0.01 | 0.15 | — | — | 32.00 | — | 146.16 | 146.16 |
| 6 | noop | tcp_send | 0.01 | 0.87 | — | — | 32.00 | — | 146.88 | 146.88 |
| 6 | runtime-detached | pipe_read | 1.77 | 0.15 | — | — | 22.00 | — | 86.16 | 86.16 |
| 6 | runtime-detached | tcp_send | 1.77 | 0.88 | — | — | 22.00 | — | 86.88 | 86.88 |
