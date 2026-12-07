# Stage F comparison

All 25 accepted slots reproduced the frozen primary outcome table. Stage F accepted ten new runs with closed archives and retained the 15 Stage E slots after offline admission replay. The first S2-01 attempt and the Stage E S3-01 capture failure remain in the attempt ledger outside the accepted cohort. [Outcome table](outcome_comparison.json) · [Offline replay](admission_replay.md) · [Attempts](attempts.md)

The secondary byte comparison found 30 differences. In S2b, the five V1 and five V4 aggregate labels changed from `resolved` to `declared`. The corresponding member-level and primary scores agree. In S4, the allocation moved from nodes 4–7 to nodes 1–4, the approved eight-vCPU pool. The node list appears in both the aggregate answer and the nested worker answer for AMBIT and V4, producing 20 changed entries. The raw comparison includes 7,499 answer differences and 230 binding differences. [Canonical and raw comparison](diff.json)
