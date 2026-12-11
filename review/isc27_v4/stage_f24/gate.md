# Allocation gate diagnosis

Job 16607 deliberately withheld its readiness marker. Jobs 16609–16612 timed out on node3 because the recording spool crossed the 1 GiB physical reserve. The recorder stderr documents the reserve error. The jobs still ran after the gap was recorded. When local headroom was restored, the five recovery jobs reached readiness on all four workers. [F2.3 controls and attempts](../stage_f23/qualification/fixed.md)

The concurrency controls submitted waves of one, two and three one-core jobs per node on nodes 1–4. Each job opens one witnessed file, then sleeps eight seconds. Measured overlap reached the intended level on every node. The existing worker watcher holds one observer per node and starts the next capture after the preceding capture and archive finalization. The baseline uses the 55 s gate. The candidate uses a 120 s watchdog and reports an authenticated setup failure immediately when the worker detects it, including a failed per-job spool check. The spool reserve stays at 1 GiB. Causes with no authenticated failure or readiness witness still use the finite fail-open timeout.

| Jobs per node | 55 s ready | 55 s first opens | 120 s ready | 120 s first opens | 120 s median | 120 s p95 | 120 s max |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | 4/4 | 4/4 | 4/4 | 20.85 s | 21.64 s | 21.74 s |
| 2 | 4/8 | 8/8 | 8/8 | 8/8 | 40.90 s | 59.97 s | 61.06 s |
| 3 | 4/12 | 8/12 | 12/12 | 12/12 | 58.15 s | 93.00 s | 93.71 s |

All 24 F2.4 worker archives closed. The 120 s ceiling leaves about 26 s beyond the largest observed hold. That margin is specific to these short controls. A long first allocation can still hold the node's observer beyond the deadline for a following allocation. The candidate keeps the fail-open outcome visible in that case. These are preparation diagnostics. The scientific qualification round follows operator review.

The first control attempt was refused by the standard Hermes terminal before submission because it used shell background syntax. The subsequent attempt used foreground submissions while the Slurm prologs were active. The first 120 s preflight was refused before changing Slurm because its tag was outside the playbook's allowed prefix. The corrected activation used the configured tag family. Both measured windows restored the original Slurm hashes across all 19 hosts. [55 s receipts](gate_55.json) · [120 s receipts](gate_120.json) · [Raw control evidence](gate_evidence/)
