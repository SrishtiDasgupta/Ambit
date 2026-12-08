# Stage H revised designs

Revised on 8 December 2026 after review. Stage H is unstarted. No cluster or provider execution is authorized by this package. The NFS-handle and failed-exec prototypes remain Future Work. The existing NFS login-only follow-up is separate from Stage H. It is still gated on E2b completion, and the prototype cost matrix remains canceled.

| Deliverable | Wednesday cluster time | Proposed work |
| --- | ---: | --- |
| [Hermes replay](hermes_replay.md) | 3.6 h | Actual S1–S4 command sequences, two smoke arms and six timed ABBA blocks. Separate fork/exec-heavy and submission calls. |
| [E3](e3_scaling_storm.md) | 4.6 h | 60 NOAA scaling arms, 16 simultaneous open-rate arms, nine submission storms. |
| [E4 Darshan](e4_darshan.md) | 0.7 h | Nodes 6–9, qualification fixture, one paired-sensor smoke and three paired-sensor evidence runs per route. |
| [T6](t6_node_placement.md) | 2.7 h | Four rounds on node1 and a matched shared-host worker, 32 arms. |
| [Agent campaign v4](agent_campaign_v4.md) | 0 h | Review-only draft for 30 natural trials. Plan 8–17 hours separately after approval. |
| [Second harness](second_harness.md) | 0 h | Existing offline envelope check. No live provider or cluster request. |

The sequential plan totals **11.6 cluster hours**, leaving 0.4 hours at the 12-hour target. Estimate times from the retained workload windows and planned setup and closure costs. Hermes and T6 keep the historical workflow duration. E3a uses its own explicitly qualified short scaling fixture. Nothing is scheduled in parallel with another measured item. The 12-hour cap is a planning target. If qualification or throughput pushes the forecast over, finish any active scientific arm, seal evidence and leave remaining assignments unstarted for review. Do not drop arms or reduce replications to fit the window.

The previous E902 refusal-only Hermes launcher was removed from the current design. The independently pinned E902 response remains usable for the existing offline second-harness check. [Machine assignments](assignments.json) · [Receipt](receipt.json)
