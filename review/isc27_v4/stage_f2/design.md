# Stage F2 qualification

The S3 controller ends the parent batch immediately after the continuation submission returns. The root-owned admission reader joins the child job to the E1 stdout job ID and the associated `sbatch` exec. It checks the existing host, UID, SID, time, name, command and working-directory fields. For a continuation it checks `afterok:<parent>` in the native exec arguments and compares the SHA-256 of Slurm's stored batch script with the reviewed script at the submitted path.

The admission record preserves the live scheduler value. An absent dependency can be accepted when independent Slurm accounting shows the exact parent completed successfully. That edge is recorded as `cleared by scheduler; matched submission evidence`. A conflicting dependency or script digest rejects the binding. Unavailable proof leaves the binding unresolved.

Run the three-job canary and the five fixed S3 slots. A fresh run needs closed delivery on every observed host and the frozen primary outcome. Keep canonical and raw differences. A pre-body infrastructure failure can be retried once under the original slot with new job IDs. Preserve post-body failures as scored outcomes and stop on a release-caused capture failure. Replay the other 20 accepted slots from their pinned Stage E and F inputs.

P3b uses shared placement, collector nice −5, a 128 MiB filesystem ring and 100 ms polling on node1 and node2. Rotate OFF/ON/ON/OFF blocks across DEFAULT, FULL and DEFAULT with the benchmark in a sibling cgroup outside the observed scope. Each node has three blocks per profile. Require attached DEFAULT programs, an empty observed subtree, unchanged workload timing operands, zero archived operational records and closed delivery for a qualified outside-scope arm.

E2b and Hermes are re-bound for review and remain unstarted.
