# S3 LAMMPS restart chains

The independent checker passed all five science runs. The allocated parent and child pairs were 15251 → 15252, 15253 → 15254, 15255 → 15256, 15257 → 15258, 15259 → 15260. The pre-submission diagnostic stopped on a missing checker mount and recorded zero matching native sbatch execs. The corrected run used a fresh capture session. [Diagnostic](../s3_diagnostic.json)

| Question | V1 | V2 | V3 | V4 | AMBIT |
| --- | --- | --- | --- | --- | --- |
| Q3 | 0 / 0 / 5 | 0 / 0 / 5 | 0 / 0 / 5 | 0 / 0 / 5 | 5 / 0 / 0 |
| Q5 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 |

Counts are correct / wrong / unknown. The fixed tool result contained just the first job ID. J1 left the child unresolved under V4. E1a attributed 5 child jobs to the parent rank. The independent recheck verified the recorded ancestry from raw execs and found 0 disagreements. Two analysis replays and two raw recounts reproduced identical bytes.

All five observers stopped and their exact predecessors were restored. Ordinary archive replay encountered missing delivery terminals on nodes 5–7 and a delivery-worker shutdown on node 4. The guarded replays used the original sealed sources and recorded their individual audits. Node 4's original capture lifecycle remains incomplete. The recovered filesystem, network and process streams verified individually.

Q5 accuracy remained unknown because the independent checker supplies no exhaustive inventory. The answer file reports witnessed operations per job and view, with field and source limits. V2 uses successful application opens, selected generously with AMBIT data. Telemetry was unavailable for emulation.

From the repository root, `python3.11 -m src.ambit.isc_s3_replay FRESH_DIRECTORY` rebuilds the scorable rows and `python3.11 -m src.ambit.isc_s3_recheck NEW_RECHECK_JSON` reproduces the independent check.
