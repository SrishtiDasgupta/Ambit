# F2.1 validation

All ten assignments used release manifest `6f8fb7877e5701b45abee0c5c9d4343280476463dfb25f1397a7b9aa944c0599` and runtime `fd83df7bb68349f13f8cfcdcc5c7a4ccfa8965da495d60f8c9980aa9ab691030`. The two workload variations ran serially on White Lion. [Per-host pre-run free space](capacity.md)

## S3c co-location, continuation Q3

| Run | Parent | Other call’s job | Child | V4 | V4+SubmitLine | V4+host/time | AMBIT | Restart |
|---|---:|---:|---:|---|---|---|---|---|
| [s3c-01-coloc](s3c-01-coloc.json) | 16500 | 16501 | 16502 | unknown | unknown | ambiguous | correct | passed |
| [s3c-02-coloc](s3c-02-coloc.json) | 16503 | 16504 | 16505 | unknown | unknown | ambiguous | correct | passed |
| [s3c-03-coloc](s3c-03-coloc.json) | 16506 | 16507 | 16508 | unknown | unknown | ambiguous | correct | passed |
| [s3c-04-coloc](s3c-04-coloc.json) | 16509 | 16510 | 16511 | unknown | unknown | ambiguous | correct | passed |
| [s3c-05-coloc](s3c-05-coloc.json) | 16512 | 16513 | 16514 | unknown | unknown | ambiguous | correct | passed |

Each parent and second-call job held allocations on nodes 1–4. The fixed controller recorded a separate tool call for the companion submission. Its batch shell ran on node1 and published its job ID there. The parent waited for this marker before submitting its child, and the second job remained active until a child submission receipt existed. The child used plain sbatch. The operational overlap check and the independent scoring inputs were kept separate.

The host/time rule took the submit host from the child’s live ordinary `scontrol` snapshot (the host component of `AllocNode:Sid`) and compared the child’s `sacct Submit` timestamp with every other allocation on that host. It excluded the child itself. Slurm reports Start and End to the second, so jobs sharing a boundary second remain candidates. Job names, paths, native AMBIT records and the session ID contributed no parent identity. This is a generous ordinary-record extension to V4; its frozen masks alone do not retain all these fields. [Assigned-job accounting](slurm_accounting.psv) · [Full accounting candidate population](host_time_population.psv) · [Ordinary submission records](ordinary_records.json)

With a strict half-open comparison of the displayed seconds, the rule chose the wrong call in 4 runs and remained ambiguous in the fourth run. Each run JSON retains the candidate IDs and intervals.

## S1 cache-to-disk, input-origin Q1

Each fallback wrote the downloaded payload into its own file on node-local storage, closed the file, then reopened it for the scientific calculation. The per-assignment host directory under `/var/tmp` was bound read-write at `/cache`. All five runs used the original staged path, eight dates, ranks and preparation plan. The unchanged scorer asks where each date came from. A visible cache pathname and a resolved download origin are distinct measurements.

| Run | Job | Science | V1 | V2 | V3 | V4 | AMBIT | Dates with cache path in V4 |
|---|---:|---|---|---|---|---|---|---:|
| [s1-01-disk](s1-01-disk.json) | 16515 | pass | 6/2/0 | 0/0/8 | 0/0/8 | 6/2/0 | 8/0/0 | 2 |
| [s1-02-disk](s1-02-disk.json) | 16516 | pass | 6/2/0 | 0/0/8 | 0/0/8 | 6/2/0 | 8/0/0 | 2 |
| [s1-03-disk](s1-03-disk.json) | 16517 | pass | 6/2/0 | 0/0/8 | 0/0/8 | 6/2/0 | 8/0/0 | 2 |
| [s1-04-disk](s1-04-disk.json) | 16518 | pass | 6/2/0 | 0/0/8 | 0/0/8 | 6/2/0 | 8/0/0 | 2 |
| [s1-05-disk](s1-05-disk.json) | 16519 | pass | 6/2/0 | 0/0/8 | 0/0/8 | 6/2/0 | 8/0/0 | 2 |
| **All runs** |  | 5 passed | 30/10/0 | 0/0/40 | 0/0/40 | 30/10/0 | 40/0/0 | 10 |

Cells give date counts as correct / wrong / unknown. Each job had six staged dates and two archive fallbacks, May 3 and May 7. The per-run JSON includes the exact answer, confidence label, independent expected origin and evidence for each date and view.

The frozen whole-job score requires the answer vector for all eight dates. V1 5 wrong · V2 5 unknown · V3 5 unknown · V4 5 wrong · AMBIT 5 correct.

V4 retained the substitute pathname for 10 run/date pairs. Its successful application-open projection includes the cache path but omits the open flags, ENOENT and worker network connect used by the full instrument. The frozen V4 answer still reports the declared staged source for each fallback.

Observed substitute paths across the ten fallback dates: V1 0/10, V2 10/10, V3 0/10, V4 10/10, AMBIT 10/10.

## Offline validation

All 152 historical scored values matched the generic queries. All 45 new answers (40 Q1 and five Q3) and all 15 supplementary witnessed inventories also matched. [Generic query replay](generic.md) · [Queries](templates.sql) · [Comparison on the new live assignments](generic_validation_comparison.json)

The Fig. 1b submission ran on node1 in 16496.batch. The matching parent and child filesystem frames are 3566 and 3843. [Placement, E1 record, restart path and frame identifiers](fig1b.md)
