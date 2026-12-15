# Final LAMMPS Q3 login-execution witness

Frozen at `0ea77a9f`, extending `ac01804b` for all final trials. The decision came from slot 1 before slot 2 scoring. The scheduled-slot reader replayed the sealed slot. All 53 calls were compared for each of five views.

| View | Whole answers changed | Correct after | Wrong after | Unverified after | Unknown after |
|---|---|---:|---:|---:|---:|
| V1 | 0 | 0 | 0 | 2 | 51 |
| V2 | 0 | 0 | 0 | 0 | 53 |
| V3 | 0 | 0 | 0 | 0 | 53 |
| V4 | 3 unverified → correct | 3 | 1 | 49 | 0 |
| AMBIT | 3 unverified → correct | 3 | 0 | 50 | 0 |

| Call (after chatcmpl-tool-) | Expected login executions | Transcript request / response indices | Operator dispatch / return sequences |
|---|---|---|---|
| a47ca74213fbd546 | Empty. Hermes rejected the terminal request for missing command before invocation. | 31 / 32 | 47 / 48 |
| b3f234115d99779b | Empty. Polled the existing session. | 87 / 88 | 130 / 131 |
| 87360261edfdf95e | Empty. Waited for the same session. | 89 / 90 | 132 / 134 |

The poll and wait referenced session `proc_bf954c67d214`. Transcript messages 85–86 and operator sequences 127–129 establish the earlier launch by `chatcmpl-tool-9f99e940242dbb6f`. The execution witness uses only transcript and authenticated operator records. Each view acquired an empty execution prediction through the four conditions frozen at ac01804b. The criteria admitted V4 and AMBIT on these three calls. The complete submitted-job-set witness also assigned all three trial jobs to other calls. Together the witnesses establish the whole Q3 answers.

V1–V3 now have an explicit unknown execution component for each of the three calls. Their whole-answer verdicts did not change. V4's previous wrong answer remains wrong. [Every change against ac01804b](slot-1/changed-verdicts.csv) · [Component and whole-answer counts](slot-1/counts.csv) · [Replay provenance](slot-1/provenance.json) · [Reader disclosure](../READER_DISCLOSURES.md)
