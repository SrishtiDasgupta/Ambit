# Launcher ownership qualification

The installed reader at ccc6ccb3 applies the library check to sbatch, srun and salloc. It needs a complete native launcher lifetime, classified successful opens and independently verified identities for every library. The Slurm job environment is corroborating evidence when available. For both positive interactive controls Slurm supplied no usable environment. [Object guard](prefix-interface.md) · [Installed package and hash](package.log)

| Live control | Jobs | Ownership |
|---|---|---|
| Direct srun | 16855 | Allocation and step 0 credited to direct |
| salloc and nested srun | 16856 | Allocation and step 0 credited to allocator |
| User-writable libm preloaded into srun | 16857 | Unknown for allocation and step |
| Missing receipt | 16858 | Unknown |
| Forged receipt for job 1 | No submitted job | Rejected by sender executable check, no edge |
| Concurrent srun processes in one session | 16859 and 16860 | Both allocation owners unknown, each step 0 credited through its own receipt |

The first run produced four completed jobs. Hermes refused the initial command for the shared-session control before it reached Slurm. The supplemental control used a foreground process to start and wait for both children. Slurm recorded both jobs starting at 22:22:12 UTC and running for 25 seconds on different workers. They shared login session 2180129. The allocation decision for each retained both candidates. The two step decisions matched different native launcher processes. All supplemental checks passed. [Original results and rejected command](../e2e/f23e2e1797113064/REPORT.md) · [Supplemental audit](../e2e/f23e2e1797113803/independent-audit.json) · [Scheduler records](../e2e/f23e2e1797113803/window.json) · [Receiver records](../e2e/f23e2e1797113803/login-receipts.json)

The frozen-scenario regression reproduced 130 correct, zero wrong and 30 unknown. All ten historical S3c continuations remained unknown. Both independent live replays matched the deployed reader. The schedule and the four pilot result trees retain their previous Git contents. [Historical compatibility](historical-regression.md) · [First live replay](../e2e/f23e2e1797113064/normalize.json) · [Supplemental replay](../e2e/f23e2e1797113803/normalize.json)
