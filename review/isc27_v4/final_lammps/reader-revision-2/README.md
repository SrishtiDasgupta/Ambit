# Final LAMMPS Q3 reader, revision 2

Reader freeze `ac01804b` preceded the slot 1 replay and slot 2 scoring. The decision was made after examining slot 1 and applies to all final trials. The normalizer ran on the sealed slot using the archive hashes in the trial manifest. The same 53 calls were scored for each of five views. [Rule disclosure](../READER_DISCLOSURES.md) · [Frozen modules](overlay.json) · [Replay provenance](slot-1/provenance.json)

| View | Correct before → after | Wrong before → after | Unknown before → after |
|---|---:|---:|---:|
| V1 | 2 → 2 | 0 → 0 | 51 → 51 |
| V2 | 0 → 0 | 0 → 0 | 53 → 53 |
| V3 | 0 → 0 | 0 → 0 | 53 → 53 |
| V4 | 49 → 52 | 1 → 1 | 3 → 0 |
| AMBIT | 50 → 53 | 0 → 0 | 3 → 0 |

For each call below, V4 and AMBIT reported an empty submitted-job set. Their set verdict changed from unknown to correct and their whole-answer verdict from unknown to whole answer unverified. Their agreement labels changed from unresolved pair to agree. No login-execution or individual submitted-job membership verdict changed. V1 and V2 lack login process coverage. V3 saw forks during all three windows and lacks the per-call executor evidence that distinguishes those forks from work started by the call.

| Call ID (after chatcmpl-tool-) | Operator dispatch / return sequence | Action |
|---|---|---|
| a47ca74213fbd546 | 47 / 48 | Terminal call rejected before invocation |
| b3f234115d99779b | 130 / 131 | Poll existing session |
| 87360261edfdf95e | 132 / 134 | Wait for that session |

Every new answer records “complete window, none credited”, both journal sequence numbers and sealed capture references. The full answer rows include evidence locators and hashes. The job-set result is scoped to the call. A poll or wait does not acquire the job of the call that launched it. The original slot package remains available for comparison.

[All changed verdicts by call and view](slot-1/changed-verdicts.csv) · [All Q3 component counts before and after](slot-1/counts.csv) · [Replayed answers](slot-1/q3-answers.json.gz) · [Component verdicts with witnesses](slot-1/q3-components.json.gz)
