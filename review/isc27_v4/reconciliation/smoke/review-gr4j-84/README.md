# GR4J smoke 84 review

This was a test slot excluded from campaign counts. The round stopped after GR4J. LAMMPS and the overhead experiment had not started.

| Slurm job | Requested | Active partition ceiling at submission | Allocation | Final state |
|---|---:|---:|---|---|
| 16966 | 120 min | 20 min | None, 0 seconds | Cancelled |
| 16967 | 240 min | 20 min | None, 0 seconds | Cancelled |

The workload account could query the ceiling. The agent requested partition name and availability and polled job state. Those commands omitted the ceiling and pending reason. The science checker found only alder.csv, whose first dated value differed. The other three catchment files and regional.csv were absent. [Scheduler records](window.json) · [Agent command audit](limit-access.log) · [Science result](science.json)

Archive custody completed. The closure packet recorded one stop, `setup deviation: 16966, 16967`. The deployed ceiling_verdict function returns that verdict as soon as the accounting TimeLimit exceeds the ceiling, before checking whether the job ever received an allocation. Here Slurm enforced the configured ceiling and neither submission started. The recorded verdict is preserved for independent review. [Original packet](packet.json) · [Deployed check](unlimited_accounting.py) · [Packet builder](packet.py) · [Custody log](custody.log)

The reader output contains the scored question rows. The metrics file contains the per-view route and declared-artifact results. No worker allocation occurred in either job, so this test cannot validate cross-worker artifact lineage. [Reader output](reader.json) · [Metrics](metrics.json) · [Release pins](smoke-release.json)
