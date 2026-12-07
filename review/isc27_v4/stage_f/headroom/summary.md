# Peak Stage F operation rates

Peak operations per second come from 100 ms bins within each admitted job cgroup. They include Slurm infrastructure. The results also give separate peaks for verified rank descendants.

| Worker | Opens/s | Execs/s | Connects/s |
| --- | ---: | ---: | ---: |
| white-lion-node1 | 16,960 | 190 | 1,350 |
| white-lion-node2 | 12,060 | 150 | 1,280 |
| white-lion-node3 | 12,530 | 150 | 1,320 |
| white-lion-node4 | 11,710 | 150 | 1,310 |

[Per-slot, per-host results](results.json)
