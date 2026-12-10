# Generic answering on retained evidence

The four SQLite query templates operate on relationships among calls, jobs, ranks, processes, file objects and resources. The SQL has no scenario or slot conditions. Each replay uses one run's facts. Query parameters identify the requested input, preparation action, call or inventory scope. [Templates](templates.sql) · [Fact loader](load.sql) · [Run facts](facts/)

| Scored question | Compared answer values | Differences |
|---|---:|---:|
| Q1, input origin | 80 | 0 |
| Q2, preparation produced the consumed object | 30 | 0 |
| Q3, attribution to a call | 27 | 0 |
| Q5, exact inventory | 15 | 0 |

All 152 comparisons use the frozen answer values, including unknowns. One S3 Q3 answer is an ordered pair of jobs. An S4 Q3 answer includes the download, returned job and allocation fields. The 25 frozen S1, S2, S2b, S3 and S4 slots contribute 140 comparisons. The frozen answer tables contain scored units for Q1, Q2, Q3 and Q5. The retained S3b/S3c attempts and F2.1 qualification contribute the other 12. Three S3b attempts and one F2 S3c attempt produced no continuation, so those four units have no answer to compare. The F2 S3c child 16470 remains unknown when querying its historical admission tree. S2b's scientific failures remain in the comparison. [Every comparison and no-submission unit](generic_comparison.json)

**Input facts.** The workload manifest and launch binds identify requested input paths and their meanings. The producer's observed create, the consumer's successful open, and object identity support a local or staged source. For local cache objects, the key includes host, boot, device and inode. Across the shared export, the key is translated path and inode as in the frozen preparation join. The preparation and seed intervals identify which observed create belongs to which action. The NOAA fallback is supported by a missing requested path and the same rank's application connection to the configured endpoint. These are workload-specific input contracts and evidence decoders. The query compares normalized facts independently of the frozen expected answers.

**Call ancestry.** The Q3 query follows edges from each call and checks that a queried subject has one call ancestor. For S4, call spans and host-local fork records establish which call launched the process that created the download. For the Slurm continuations, the independent tool return and native job-ID print identify the root job. The admitted source cgroup supplies the child edge. Each run uses its retained release's admission decision, including rejected edges. Batch-job attribution does not require the submitter to have an MPI rank.

**Scope.** This is an answer-layer replay over reconstructed trees. It tests agreement with retained answers on the scored units. It does not independently qualify the evidence normalizers or establish exhaustive capture. Q5 remains unknown for each of the 15 exact-inventory units. Separately, a fresh count of rank-attributed opens, connects, transfers and DNS events matched all 15 descriptive inventories. [Per-job counts](inventory_comparison.json)

To run a template using the SQLite CLI from this directory:

```sh
sqlite3 :memory: ".parameter set :facts facts/s1-01.json" ".read load.sql" ".read templates.sql" 'select * from q1 order by unit;'
sqlite3 :memory: ".parameter set :facts facts/s4-01-f1.json" ".read load.sql" ".read templates.sql" 'select * from q3 order by subject;'
```
