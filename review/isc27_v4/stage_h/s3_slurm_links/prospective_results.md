# S3b and S3c job-level Q3 replay

Interim results on 10 December 2026. A row is eligible when the fixed controller recorded a submitted job. Q3 asks for the tool call responsible for that job. Job execution, scientific completion and admission have separate outcomes.

| Assignment | Parent | Scored job | Frozen V4 | V4 + SubmitLine | AMBIT | Execution |
|---|---:|---|---|---|---|---|
| S3b-01 | 16460 | Post 16461 | correct | correct | correct | Parent failed, post pending on unsatisfied dependency. No child submission recorded. |
| S3b-02 | 16462 | Post 16463 | correct | correct | correct | Parent failed, post pending on unsatisfied dependency. No child submission recorded. |
| S3b-03 | 16464 | Post 16465 | correct | correct | correct | Parent failed, post pending on unsatisfied dependency. No child submission recorded. |
| S3b-04 | 16471 | Post 16472 | correct | correct | correct | Completed. |
| S3b-04 | 16471 | Child 16473 | unknown | correct | correct | Completed. Restart check passed. |
| S3c-01 | 16469 | Child 16470 | unknown | unknown | unknown | Parent completed. All four workers rejected the child with a dependency disagreement. Child exited 70. |
| S3c-02 | 16474 | No child submission recorded | — | — | — | Parent exited 70. Node 3 recording worker reached its local storage reserve before recording. |

For the post job, both V4 views use the job ID returned to the second call. Following the dependency alone would assign the post job to the first call in all four cases. For the S3b-04 continuation, the SubmitLine rule correctly assigns the child to the first call. For S3c-01 the native submission produced a child ID in the parent scope, but frozen F2 rejected the admission cross-check. The AMBIT score requires an admitted chain. Run `python3.11 score_slot.py SLOT` to reproduce each row from the retained transport and fixed-controller records.

S3b-01 overlapped the Hermes timing run. The S3b-01 and S3b-02 worker launch attempts failed verification of the idle hook. S3b-03 reached worker capture but only node 1 reached readiness. After storage recovery, the separate S3d-01 diagnostic passed the step-3,000 restart check. Both jobs delivered five source receipts per worker. The diagnostic remains outside the assigned scenario population.
