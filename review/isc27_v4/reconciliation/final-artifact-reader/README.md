# Frozen multi-step reader and excluded LAMMPS smoke replay

The metric reader was committed at `2fad78b8` before generating or opening the revised results. It uses the sealed-input normalizer at `65c8bdfe`. Prior smoke results were already known. Smoke 84 remains a test, and operator verifier 16974 is outside its measured window. The same sealed input manifest was used in both analyses. The regression and lineage test run passed all 18 cases. [Reader and export hashes](freeze.json) · [Result hashes](h-v4-lammps-84/result-provenance.json)

| View | Independent step-call verdicts, correct / wrong / unknown | Version of equilibrated.restart opened by 16973 | Sequential continuation reported |
|---|---|---|---|
| AMBIT | 7 / 0 / 0 (previously 7 unverified) | 16972 | 16972 → 16973 |
| V4 | 7 / 0 / 0 (previously 7 unknown) | 16972 | 16972 → 16973 |
| V1 | 0 / 0 / 7 | Outside metric | None |
| V2 | 0 / 0 / 7 | Outside metric | None |
| V3 | 0 / 0 / 7 | Outside metric | None |

The step witness uses Slurm step membership and the scheduler-reported host and PID; it follows the separate process-event stream to the batch script and combines that with the independently witnessed job call. The receiver retained the scheduler snapshots. This shares scheduler records with the predictions. It obtains the expected step call without using AMBIT's launcher-binding verdict. V4 uses its own job-call evidence with scheduler membership and the launcher on the batch host. An external launcher on the same host could defeat that inference. [All 35 step-call comparisons](step-rescore.csv) · [Predictions, verdicts and witness records](h-v4-lammps-84/metrics.json)

AMBIT matched the NFS identity; V4 matched the declared host path. Both found the latest preceding write-open on node 1 in 16972. Each rule withholds the producer if it sees a matching write-open on another host at any time during the trial, including after the read. Overlapping opens without a unique ordering also leave the producer unknown. A write-open and a read-open establish an observed handoff; they do not prove which bytes the application consumed. The producer and consumer calls were `chatcmpl-tool-8c7161c8080d0d1d` and `chatcmpl-tool-ae1d9d901891a9fb`. The two views report the new route, with independent route correctness still unverified. Slurm order and the solver logs corroborate the handoff. [Original records and application corroboration](../smoke/site-correction/REVIEW.md)

The scientific outcome remains failed. This replay changed analysis only. [Closure](h-v4-lammps-84/closure.json) · [Science check](h-v4-lammps-84/science.json)
