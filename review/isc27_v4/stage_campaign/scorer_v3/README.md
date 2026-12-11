# S4 writer-exit ordering check

All ten S4 Q2 units remain unknown. In every slot, the writer exited on `white-lion-login` after the `sbatch` exec that created the reading job. The exit and exec were on the same host and boot clock. Two files share the writer and submission in each slot.

| Slot | Input date | Q2 outcome | Writer exit relative to submission |
| --- | --- | --- | --- |
| S4-01 | 03 May | Unknown | 2.372 s after `sbatch` |
| S4-01 | 07 May | Unknown | 2.372 s after `sbatch` |
| S4-02 | 03 May | Unknown | 2.473 s after `sbatch` |
| S4-02 | 07 May | Unknown | 2.473 s after `sbatch` |
| S4-03 | 03 May | Unknown | 2.311 s after `sbatch` |
| S4-03 | 07 May | Unknown | 2.311 s after `sbatch` |
| S4-04 | 03 May | Unknown | 3.237 s after `sbatch` |
| S4-04 | 07 May | Unknown | 3.237 s after `sbatch` |
| S4-05 | 03 May | Unknown | 2.199 s after `sbatch` |
| S4-05 | 07 May | Unknown | 2.199 s after `sbatch` |

AMBIT linked the `sbatch` exec to the reading job through native stdout. V4 independently linked the same exec through the job ID in the tool result and the unique in-window exec and fork lineage. Both see the writer exit and obtain the same timing. V4 also lacks a J2 match for the detached write in call A. V1 and V2 lack the login exit and exec observations. V3 lacks the tool-result job ID and the worker read. The rule only establishes order when the exit precedes submission. The measured ordering leaves write-to-read order unresolved.

All 25 re-scored scenarios reproduced the prior rows, including all view values, scores and evidence locators. AMBIT remains at **135 correct, 0 wrong and 25 unknown**. The scorer amendment changes only the new Q2 proof. The observer release and retained evidence were preserved. The focused suite passed 89 tests.

[Per-unit records and view results](s4-exit-order.json) · [Full scenario replay](scenarios-rescore.json.gz) · [Frozen scorer](freeze.json)
