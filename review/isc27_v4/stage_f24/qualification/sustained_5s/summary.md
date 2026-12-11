# The 5 s sustained control passed

Slurm job `16684` completed and the capture closed on login and nodes 1–4. Native exec evidence spans at least 1,800 seconds on each worker and 1,823 seconds on login. Every host published all five terminals, passed sealed native replay with clean channels, acknowledged both delivery worker shutdowns and reported zero unacknowledged bytes. [Per-host verification](review.json)

| Host | Success segments at 5 s | Success segments at 1 s | Closure at 5 s |
| --- | ---: | ---: | --- |
| Login | 383 | 1,779 | Passed |
| Node1 | 357 | 1,779 | Passed |
| Node2 | 357 | 1,778 | Passed |
| Node3 | 357 | 1,778 | Passed |
| Node4 | 357 | 1,778 | Passed |

All 19 hosts returned to their original Slurm configuration hashes. The formal qualification uses the 5 s freeze. It retains the 120 s fail-open gate, 30 s delivery grace, 15 s delivery worker shutdown ceiling and byte-identical AMBIT runtime. [Restoration](slurm-restoration.json) · [Release and analysis pins](../release_5s/receipt.json) · [Earlier attempt](../sustained_1s/summary.md)
