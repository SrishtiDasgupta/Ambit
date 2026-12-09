# E3 platform preflight

The Slurm queue was empty. E3 stopped before submitting the canary, E1 controls, fixture qualification or measured arms. A live Nova hostId query was deferred after the local platform mismatch. The raw records contain the instance UUIDs.

| Node | Package differences against qualified node5 | Verified full F2 release directories | Local spool filesystem free (GiB) |
| --- | ---: | ---: | ---: |
| 5 | 0 | 21 | 3.63 |
| 6 | 33 | 0 | 3.01 |
| 7 | 13 | 0 | 2.38 |
| 8 | 1 | 0 | 3.18 |
| 9 | 46 | 0 | 3.32 |

Nodes 5–9 reported `5.15.0-208-generic`, eight vCPUs and the same BTF and Slurm configuration hashes as qualified node5. `PrologFlags=Contain` was present, automatic update timers and the unattended-upgrades service were disabled and inactive, and free space exceeded the 1 GiB spool reserve.

On nodes 6–9, `bpftool` listed zero maps and only unnamed cgroup device and packet-filter programs. The process inventory showed no NFS prototype collector. The Slurm plugstack points to the F2 hook path, but no deployed release directory on those nodes verified against all the frozen F2 artifact hashes. The hook path alone does not establish the collector deployment. All package deltas and their versions are recorded in `findings.json`.
