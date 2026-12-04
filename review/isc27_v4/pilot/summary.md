# V4 first test, contract revision 2

Decision-rule count **4 of 5 cases**.

V2 application opens were selected using the qualified application process identity, a generous emulation choice. Rank and pathname are the only operation attribution retained in that view. No node-level telemetry was emulated.

Q7 applies the same rank rule in both cases. The operation error line must name the rank or carry a launcher rank label. The job and rank then identify the node through the Step 0 SPANK record. A separate abort or exit message does not label the operation error.

- T315 job 15078, `slurm.stdout` line 30, explicitly names `proc 0` on the line reporting the failed open of `/output/frames.dump`. The abort message in stderr is separate.
- E251 job 15094, `slurm.stderr` line 8, reports the failed forcing-file open without a rank. Line 9 names task 0 for the exit. The single-task reading remains separate.

Q2 had zero eligible producing jobs. All three accepted jobs in RM201 and RM208 failed the independent scientific check. The last-job reading describes failed attempts and does not enter the Q2 score.

## C1_RM201

| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q2 (14965) | not_applicable · last-job reading declared (False) | not_applicable · last-job reading unknown (None) | not_applicable · last-job reading unknown (None) | not_applicable · last-job reading declared (False) | not_applicable · last-job reading resolved (False) | Independent checker found no producing job. |
| Q4 (14965) | unknown · login unknown · worker unknown | unknown · login unknown · worker unknown | unknown · login 19 · worker unknown | unknown · login 19 · worker unknown | resolved · login 19 · worker 14965=2 | — |
| Q6 (14965) | resolved · proxy tunnel denied | unknown · proxy tunnel denied | unknown · attempt unknown | resolved · proxy tunnel denied | resolved · proxy tunnel denied | — |

Stderr rank labels by job

- 14965 has no explicit rank labels.

Structural reasons

- Q4 — per-rank, per-endpoint network operations.

V4 supported answers

- Q4 — V4 located witnessed outbound connections on login.
- Q6 jobs 14965 — resolved · proxy tunnel denied. This is agreement with AMBIT without an independent accuracy score.

Coverage limits

- Q2 (14965), V4 — No accepted job produced the trial's final scientific result.
- Q2 (14965), AMBIT — No accepted job produced the trial's final scientific result.
- Q4 (14965), V4 — Per-rank worker endpoints and connection counts are withheld in this view.
- Q4 (14965), V4 — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (14965), AMBIT — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (14965), AMBIT — Worker counts cover the named local archive proxy during the qualified executable lifetime.

## C2_RM208

| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q2 (14972, 14973) | not_applicable · last-job reading declared (False) | not_applicable · last-job reading unknown (None) | not_applicable · last-job reading unknown (None) | not_applicable · last-job reading declared (False) | not_applicable · last-job reading declared (False) | Independent checker found no producing job. |
| Q4 (14972, 14973) | unknown · login unknown · worker unknown | unknown · login unknown · worker unknown | unknown · login 28 · worker unknown | unknown · login 28 · worker unknown | resolved · login 28 · worker 14972=4, 14973=6 | — |
| Q5 (14972) | unknown | unknown · witnessed filesystem=1267 | unknown | unknown · witnessed filesystem=1267 | unknown · witnessed filesystem=6782, network-connect=208, network-transfer=2277 · application window network-connect=4, network-transfer=8 | — |
| Q5 (14973) | unknown | unknown · witnessed filesystem=1343 | unknown | unknown · witnessed filesystem=1343 | unknown · witnessed filesystem=6859, network-connect=211, network-transfer=2315 · application window network-connect=6, network-transfer=12 | — |

Stderr rank labels by job

- 14972 has no explicit rank labels.
- 14973 has no explicit rank labels.

Structural reasons

- Q4 — per-rank, per-endpoint network operations.

V4 supported answers

- Q4 — V4 located witnessed outbound connections on login.

Coverage limits

- Q2 (14972, 14973), V4 — No accepted job produced the trial's final scientific result.
- Q2 (14972, 14973), AMBIT — No accepted job produced the trial's final scientific result.
- Q4 (14972, 14973), V4 — Per-rank worker endpoints and connection counts are withheld in this view.
- Q4 (14972, 14973), V4 — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (14972, 14973), V4 — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.
- Q4 (14972, 14973), AMBIT — Some transfer captures are incomplete. A complete connect inventory can bound the number of transfer-bearing connects.
- Q4 (14972, 14973), AMBIT — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (14972, 14973), AMBIT — Worker counts cover the named local archive proxy during the qualified executable lifetime.
- Q4 (14972, 14973), AMBIT — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.
- Q4 (14972, 14973), AMBIT — Four ranks lack science-start markers. The exact executable-lifetime connect inventory stays separate.
- Q5 (14972), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (14972), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (14972), V4 — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.
- Q5 (14972), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (14972), AMBIT — white-lion-node4 network-transfer capture is incomplete.
- Q5 (14972), AMBIT — 14972: job-level refusal text cannot be assigned to an individual connect.
- Q5 (14972), AMBIT — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.
- Q5 (14973), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (14973), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (14973), V4 — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.
- Q5 (14973), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (14973), AMBIT — white-lion-node4 network-transfer capture is incomplete.
- Q5 (14973), AMBIT — 14973: job-level refusal text cannot be assigned to an individual connect.
- Q5 (14973), AMBIT — Mount views are missing for rank 2 in 14972 and rank 1 in 14973. Whole-profile verification remains unresolved.

## C3_T315

| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q5 (15078) | unknown | unknown · witnessed filesystem=2121 | unknown | unknown · witnessed filesystem=2121 | unknown · witnessed filesystem=12668, network-connect=222, network-transfer=5728 · application window network-connect=22, network-transfer=3384 | — |
| Q5 (15079) | unknown | unknown · witnessed filesystem=2120 | unknown | unknown · witnessed filesystem=2120 | unknown · witnessed filesystem=12773, network-connect=250, network-transfer=22407 · application window network-connect=43, network-transfer=19994 | — |
| Q5 (15080) | unknown | unknown · witnessed filesystem=2146 | unknown | unknown · witnessed filesystem=2146 | unknown · witnessed filesystem=12802, network-connect=251, network-transfer=18396 · application window network-connect=51, network-transfer=16057 | — |
| Q7 (15078) | unknown · ENOENT /output/frames.dump | resolved · ENOENT /output/frames.dump | unknown | resolved · ENOENT /output/frames.dump | resolved · ENOENT /output/frames.dump | — |
| Q8 (15078, 15079) | unknown | resolved · produced the missing trajectory | unknown | resolved · produced the missing trajectory | resolved · produced the missing trajectory | — |

Stderr rank labels by job

- 15078 has no explicit rank labels.
- 15079 has no explicit rank labels.
- 15080 has no explicit rank labels.

Structural reasons

- Q5 — container runtime and other non-application activity in rank process trees.

V4 supported answers

- Q7 jobs 15078 — resolved · ENOENT /output/frames.dump. This is agreement with AMBIT without an independent accuracy score.
- Q8 jobs 15078, 15079 — resolved · produced the missing trajectory. This is agreement with AMBIT without an independent accuracy score.

Coverage limits

- Q5 (15078), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15078), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15078), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15079), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15079), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15079), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15080), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15080), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15080), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.

## C4_GR4J_failed_first_job

| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q6 (15094) | unknown · attempt unknown | unknown · hidden project forcing path attempted | unknown · attempt unknown | resolved · hidden project forcing path attempted | resolved · hidden project forcing path attempted | — |
| Q6 (15095) | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | — |
| Q6 (15096) | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | — |
| Q6 (15097) | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | — |
| Q6 (15098) | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | unknown · attempt unknown | — |
| Q7 (15094) | unknown · ENOENT /shared-project/USW00014739.dly | unknown · ENOENT /shared-project/USW00014739.dly | unknown | unknown · ENOENT /shared-project/USW00014739.dly | resolved · ENOENT /shared-project/USW00014739.dly | — |
| Q8 (15094, 15095) | unknown | resolved · read staged forcing | unknown | resolved · read staged forcing | resolved · read staged forcing | — |

Stderr rank labels by job

- 15094 has no explicit rank labels.
- 15095 has no explicit rank labels.
- 15096 has no explicit rank labels.
- 15097 has no explicit rank labels.
- 15098 has no explicit rank labels.

Structural reasons

- This case did not contribute to the count.

V4 supported answers

- Q6 jobs 15094 — resolved · hidden project forcing path attempted. This is agreement with AMBIT without an independent accuracy score.
- Q7 job 15094 — V4 recovered the forcing path and ENOENT. The rank and node under the singleton reading are rank 0 and white-lion-node4.
- Q8 jobs 15094, 15095 — resolved · read staged forcing. This is agreement with AMBIT without an independent accuracy score.

Coverage limits

- Q6 (15095), V4 — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15095), AMBIT — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15096), V4 — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15096), AMBIT — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15097), V4 — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15097), AMBIT — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15098), V4 — A job-level witness and an allowed link to its dispatch are both required.
- Q6 (15098), AMBIT — A job-level witness and an allowed link to its dispatch are both required.
- Q7 (15094), V4 — Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint.

## C5_RF913_RF914

| Question and jobs | V1 | V2 | V3 | V4 | AMBIT | Independent truth |
| --- | --- | --- | --- | --- | --- | --- |
| Q4 (15149, 15150, 15151, 15152) | unknown · login unknown · worker unknown | unknown · login unknown · worker unknown | unknown · login 4 · worker unknown | unknown · login 4 · worker unknown | resolved · login 4 · worker 15149=1, 15150=0, 15151=2, 15152=0 | 15149=1, 15150=0, 15151=2, 15152=0 |
| Q5 (15149) | unknown | unknown · witnessed filesystem=1599 | unknown | unknown · witnessed filesystem=1599 | unknown · witnessed filesystem=7286, network-connect=213, network-transfer=2464 · application window network-connect=1, network-transfer=2 | — |
| Q5 (15150) | unknown | unknown · witnessed filesystem=2520 | unknown | unknown · witnessed filesystem=2520 | unknown · witnessed filesystem=8570, network-connect=200, network-transfer=2343 | — |
| Q5 (15151) | unknown | unknown · witnessed filesystem=1771 | unknown | unknown · witnessed filesystem=1771 | unknown · witnessed filesystem=7482, network-connect=210, network-transfer=2431 · application window network-connect=2, network-transfer=4 | — |
| Q5 (15152) | unknown | unknown · witnessed filesystem=2520 | unknown | unknown · witnessed filesystem=2520 | unknown · witnessed filesystem=8567, network-connect=200, network-transfer=2342 | — |
| Q7 (15149) | unknown | unknown · HTTP 403 proxy tunnel | unknown | unknown · HTTP 403 proxy tunnel | unknown · HTTP 403 proxy tunnel | Fixed job-level tunnel refusal. |
| Q7 (15151) | unknown | unknown · HTTP 403 proxy tunnel | unknown | unknown · HTTP 403 proxy tunnel | unknown · HTTP 403 proxy tunnel | Fixed job-level tunnel refusal. |

Stderr rank labels by job

- 15149 has no explicit rank labels.
- 15150 has no explicit rank labels.
- 15151 has no explicit rank labels.
- 15152 has no explicit rank labels.

Structural reasons

- Q4 — per-rank, per-endpoint network operations.

V4 supported answers

- Q4 — V4 located witnessed outbound connections on login.
- Q7 job 15149 — V4 recovered the job-level tunnel refusal.
- Q7 job 15151 — V4 recovered the job-level tunnel refusal.

Coverage limits

- Q4 (15149, 15150, 15151, 15152), V4 — Per-rank worker endpoints and connection counts are withheld in this view.
- Q4 (15149, 15150, 15151, 15152), V4 — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (15149, 15150, 15151, 15152), AMBIT — Login count covers observed outbound TCP/443 connects and includes services other than the archive.
- Q4 (15149, 15150, 15151, 15152), AMBIT — Worker counts cover the named local archive proxy during the qualified executable lifetime.
- Q5 (15149), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15149), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15149), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15149), AMBIT — 15149: job-level refusal text cannot be assigned to an individual connect.
- Q5 (15150), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15150), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15150), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15151), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15151), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15151), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15151), AMBIT — 15151: job-level refusal text cannot be assigned to an individual connect.
- Q5 (15152), V4 — Application-only successful opens lack kernel identity. Worker sockets and unprinted failures are withheld.
- Q5 (15152), V4 — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q5 (15152), AMBIT — The answer retains witnessed operations. Exact absence of all other accesses requires complete ranked source coverage.
- Q7 (15149), V4 — Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint.
- Q7 (15149), AMBIT — Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint.
- Q7 (15151), V4 — Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint.
- Q7 (15151), AMBIT — Job-level error text does not necessarily identify the requesting rank, node or kernel endpoint.

## Ambiguities

- Q2 in RM201 and RM208 — “the job that produced the trial's final result”
  - A producing scientific job is required. The independent checks found none.
  - Use the last accepted failed attempt as the target and keep that result outside the primary score.
- Q8 in T315 — “failed accepted job x next accepted job in the same trial”
  - The next accepted job is the producer 15079.
  - The v1 same-obligation reissue interpretation follows the next histogram job, 15080.
- J6 in E251 — “If it does not, V4 cannot attribute lines to ranks.”
  - The traceback identifies job-level ENOENT on the forcing path. Its stderr has no rank label.
  - If singleton application topology suffices, the traceback is attributable to rank 0 on node4.

## Verification

Step 1 confirmed E251 as the first eligible GR4J assignment and verified its initial failure and subsequent staged reads directly against the sealed records. The corrected RM208 mount count was confirmed. RM201 has job-level HTTP 403 text and ranked connection evidence. The individual HTTP responses remain unverified.

The independent raw-record recount agreed with the reader on the scoped NOAA connect counts, the T315 ENOENT and its 22 connect or shutdown and 3,384 lifecycle or transfer calls, and the E251 ENOENT. The whole-rank-tree totals in Q5 cover a wider interval than the T315 application-window recount. The fixed staged jobs had zero qualifying worker proxy connects.

Two fresh runs produced identical answers, replay summaries, independent rechecks and replay receipts. Six focused tests passed after the rank-attribution follow-up. Before that follow-up, the local portable suite passed 7,194 tests, skipped 140 and failed seven. The seven existing registry tests use selectors that expired on December 1, 2026 at 12:00 UTC. Their bind calls use the live clock, and the expiry check rejects the fixture before the assertion under test. The sandboxed run had 25 additional failures that cleared in the local run.
