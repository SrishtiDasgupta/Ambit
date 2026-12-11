# Post-campaign F2.4 reruns

Reserve 35 fresh assignments after the campaign is closed. Retain the original case definitions, independent witnesses, placements and question eligibility. Assign fresh trial and Slurm IDs. The main table has 25 assignments. The two S3c sets form a separate ten-run table.

| Original assignments | Fresh assignments | Conditions to preserve |
|---|---:|---|
| S1-01 through S1-05 | 5 | Original NOAA declared input, staging and fallback. |
| S2-01 through S2-05 | 5 | Original GR4J staging and member jobs, node-specific forcing and rank placement. |
| S2b-01 through S2b-05 | 5 | Preserve each S2b forcing condition, member placement and scientific expectation from its own fixture. |
| S3-01 through S3-05 | 5 | Parent, dependency-bearing continuation, in-allocation launcher and restart handoff. |
| S4-01 through S4-05 | 5 | Original separate calls, download, submission, and file-creation witness. |
| S3c original | 5 | Batch-script submission with plain sbatch. |
| S3c co-located | 5 | Plain continuation plus a separate call's overlapping job on the submitting node. |

Bind each run to the F2.4 capture manifest verified by this readiness control and to the reader freeze in this directory. Before dispatch, verify placement, idle queue and storage headroom. Collect the independent call witness and scheduler records, all enabled native streams, background spawn/return/terminal receipts where applicable, and terminal archive hashes. Verify source semantics for each active capture. For in-job submissions retain E1, complete process ancestry, UID and cgroup records, outside-launch coverage during the parent lifetime, and the checkpoint write/read evidence. Apply the same strict admission rule and score each eligible question for every frozen view. Report per-case wrong and unknown labels, missing evidence, capture failures and scientific failures alongside the original results. Keep every attempted assignment in the ledger. This plan has no queue submissions or scheduled start.

[Main case inventory](../../stage_f2/runs.json) · [Original and co-located S3c definitions](../scorer_v5_review/s3c.py)
