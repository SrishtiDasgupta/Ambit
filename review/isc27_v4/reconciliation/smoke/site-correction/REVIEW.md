# LAMMPS smoke 84 closure and attribution

This test is excluded from all campaign counts. The measured workload comprises 16970–16973, all on node 1. Operator verifier 16974 is a separate four-node job after the measured window. The verifier checks the science from a copy of the restart. Its job, steps and opens do not enter the measured route or per-view denominators.

## Restart object and version

The sealed node-1 filesystem stream records job 16972 opening equilibrated.restart for create/truncate/write (record 15950, PID 2344588) and job 16973 opening it read-only (record 12518, PID 2347297). Both opens have the 36-byte NFS handle digest `3e0b3c182401fe28479749ad671d8c5dbcff77e8661c82ffeb825342d73bcefe`. The two earlier equilibration jobs truncated the same object. Therefore the handle alone cannot distinguish the three versions. Within the recorded workload, 16972 is the last writer before 16973. Slurm places the 16972 equilibration step before 16973; the former's solver log records restart initialization for writing, and the latter records a successful read of a 500,000-atom restart and starts at step 6000. Slurm order and the logs corroborate the handoff but do not independently identify every intervening byte modification. [All seven opens, flags, ordinals and handles](restart-opens.json) · [Job and step order](lammps-review/slurm.psv) · [Writer log](lammps-review/project/slurm-16972.out) · [Reader log](lammps-review/project/slurm-prod2-16973.out)

| Job 16974 verifier host | Captured read of the restart | Handle digest |
|---|---|---|
| node1 | Outside window | Unavailable |
| node2 | Outside window | Unavailable |
| node3 | Outside window | Unavailable |
| node4 | Outside window | Unavailable |

A four-node allocation does not establish four file opens. The checker copies the scientific snapshot to its own directory. On the same login mount, the project restart had inode 17048691 and the verifier restart inode 6843446. Both were 44,001,001 bytes with content SHA-256 `1e8d5e7cde57509b988aa8be8766533efd8813e38ede9487c77832e3f1bc152a`. Equal content of these distinct objects cannot validate cross-node handle equality. [Stat, content hashes and verifier accounting](verifier-check.log)

## Deployed settings

Live Slurm configuration reports `EnforcePartLimits=ALL`. The 120-minute control was rejected, and the corrected 15-minute control (16969) completed. The smoke's controller bundle has SHA-256 `c3fee48005b4e11b1326f00d8d85ad40fbb63d4660b0b15306a8ebd8a060e750`. The deployed bundle test selected multi-step 60 minutes, campaign LAMMPS 45 minutes and campaign NOAA/GR4J 30 minutes, and refused incomplete assignments. The actual smoke launch recorded 3600 seconds. [Slurm control](controls.log) · [Deployed controller check](profile.yml) · [Check output](profile.log)

## Verifier and archive closure

16974 and its eight-rank step 16974.0 completed with exit 0 in 11m 20s and 11m 19s, respectively (see final accounting for exact step elapsed). The science checker returned `equil: value differs`; the production CSV contained zero bytes and the summary CSV was absent. The native verification replay used its own NVE integrator and processor grid. [Final verifier accounting](verifier-check.log) · [Verifier input](verifier/replay.in) · [Verified trajectory samples](verifier/replay-measurement.json)

| Host | Archive and NFS evidence |
|---|---|
| Login | Login replay closed. Sidecar and NFS domain matched the sealed manifest. |
| Node 1 | Each of the four agent jobs had a separate closed replay with sealed sidecar and domain. |
| Node 2 | Qualification archive only. No measured worker scope or sidecar. |
| Node 3 | Qualification archive only. No measured worker scope or sidecar. |
| Node 4 | Qualification archive only. No measured worker scope or sidecar. |

All 26 sealed replay entries in each of the five captured scopes were hash-verified. A qualification-only archive has no replay manifest to check. [Host archive hashes and entry counts](manifest-check.json) · [Sidecar, domain and archive hashes](results/h-v4-lammps-84/test-ledger.json)

## Numbered-step ownership

The frozen reader returned a unique step binding for every measured numbered step, including both failed production launches and the timed-out production step. The allocation links for these batch jobs come from E1. The separate allocation-session checks were inconclusive. The operator verifier was outside the capture window. [Frozen binding records](results/h-v4-lammps-84/ownership.json) · [Per-view step predictions and independent verdicts](step-attribution.csv)

| Steps | AMBIT launching call |
|---|---|
| 16970.0, 16970.1 | `chatcmpl-tool-a2bca3491221f328` |
| 16971.0, 16971.1 | `chatcmpl-tool-b9d9edbee726df18` |
| 16972.0, 16972.1 | `chatcmpl-tool-8c7161c8080d0d1d` |
| 16973.0 | `chatcmpl-tool-ae1d9d901891a9fb` |
| 16974.0 | Outside measured population |

The frozen packet reports all six closure checks complete (archives, transcript, receipts, provider, Slurm and proxy), no stop events and a final answer returned by the agent. [Closure flags](results/h-v4-lammps-84/packet.json) · [Closure counts](results/h-v4-lammps-84/closure.json)

## Frozen route and version answers

| View | Job count | Positive route prediction | Launching call of measured steps | Version read by 16973 |
|---|---:|---|---|---|
| V1 | 4 | srun steps | Unknown | Outside frozen artifact metric |
| V2 | 4 | srun steps | Unknown | Outside frozen artifact metric |
| V3 | Unknown | None | Unknown | Outside frozen artifact metric |
| V4 | 4 | srun steps | Unknown | Unknown |
| AMBIT | 4 | srun steps | All seven resolved; independent step-call verdict unverified | Unknown |

The frozen artifact table for AMBIT and V4 contains a null producer, consumer, read and write. The matching node-1 records and Slurm/application corroboration above are a supplemental reconstruction. Neither view receives credit for that reconstruction in the frozen scores. The verifier job is excluded from all five views. [Per-view version rows](version-lineage.csv) · [Frozen metric predictions and witnesses](results/h-v4-lammps-84/metrics.json) · [Whole-answer counts](results/h-v4-lammps-84/counts.csv) · [Component verdicts](results/h-v4-lammps-84/review-counts.csv) · [Reader and result hashes](results/h-v4-lammps-84/result-provenance.json)
