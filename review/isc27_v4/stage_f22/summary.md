# F2.2 candidate and qualification

F2.2 selects the submission using the complete job ID printed by an exact native `sbatch` execution. Host, session, UID and scheduler submit-time checks still apply. The parser extracts only argument fields it can interpret confidently and uses them solely to reject contradictions. An unrecognised option, an ambiguous suffix or an unavailable argv does not by itself reject an otherwise witnessed submission. Duplicate prints remain ambiguous. The F2.2 runtime changes one Python member relative to F2.1, and its manifest pins the existing observer bytes. [Candidate manifest](candidate.json) · [Binding implementation](../../../../src/ambit/isc_e1_native.py)

## Offline replay

| Cohort | Decisions compared | Identical F2.1/F2.2 | Evidence boundary |
|---|---:|---:|---|
| S1–S4, S2b, S3b and S3c | 348 | 348 | All 25 accepted frozen slots are represented. Of the 348 compared rows, 340 also had an original recorded decision that matched. Four flags have no separately retained scheduler snapshot. |
| Submission storm | 387 | 387 | Includes retained worker-parent decisions. Groups 50-1 and 50-2 produced no recorded admission decisions. |
| E2b DEFAULT | 180 | 180 | Read the sealed login success streams using the 60 retained archive-terminal pins, then reran the bindings offline. OFF arms have no E1 observation and supply no admission comparison. |
| E3 eight-node canary | 9 | 9 | Replayed the preserved scheduler fields and sealed success streams for the parent and worker-origin submission. |
| E1 controls | 5 | 5 | Includes both same-session collision submissions. |
| Earlier F2 and F2.1 transitive canaries | 0 | — | The six admitted cases have the same native issuer identity and argument checks. The two outside-scope controls have no printed-ID witness. The worker launcher did not retain the full independent live scheduler snapshots, which limits the replay to these checks. |
| E4 parser failure examples | 2 | 0 | Counterfactual replay with synthetic matching scheduler fields and actual native prints. The old parser rejection becomes an admission, as intended. The earlier attempts remain sealed and failed. |

The four scenario flags are worker views of job 16470, the early F2 S3c dependency rejection. The captured argv has no dependency option. F2.1 already stopped requiring one in that case, and the original worker decisions remain in the historical record. The row-level report distinguishes candidate/reference comparisons from comparisons to the original decision and identifies where the independent live snapshot is absent. [Admission replay](admission_replay.json) · [Replay source](replay.py) · [F2 S3c failure](../stage_f21/f2_exit70.json) · [Original E4 failures](../stage_f21/e4_darshan/summary.md#earlier-attempts)

## Live option matrix

The fixed 28-form test used the scoped login observer and Slurm workers on nodes 6–7. All 25 Slurm-accepted forms had a unique E1 binding. Slurm rejected the three fictional options before creating a job, and there was no binding for them. The fixture cancelled the accepted `--export` job 16546 while it was pending and had no node allocation. Its live scheduler and native print still proved its submission binding. The other 24 accepted jobs completed their small bodies. The success stream sealed, and the post-run login configuration hash matched the frozen setting. [Live results](live_results.json)

Twelve applicable original negative controls stayed unbound when replayed against the live witness. The remaining original case removed argv while keeping a matched native print and credible scheduler identity. F2.2 intentionally binds that case. An added control removes the print too, so no binding is possible. The results list all 13 rejection checks and show the original argv-only case separately. None of these synthetic negatives submitted a job.

## Campaign boundary

The campaign pre-mortem is complete as an offline assessment. The exact v4 launcher and its variant-specific entry paths remain under separate review. The requested missing/delayed-binding control must run on that selected launcher. The campaign and its three separate pilot trials remain pending review. [Campaign pre-mortem](campaign_pre_mortem.md)
