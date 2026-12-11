# Campaign reader with strict admission

The three retained F2.4 in-job submissions all resolve to tool call `injob`. The reader found a unique native sbatch print and live scheduler binding for both the parent and child in each pair. The submitter ran on white-lion-node3. The same-UID fork chain reaches a UID-0 parent whose kernel fork record names it slurmstepd. The batch script and sbatch execs have the same leaf cgroup. The outside-launch search over every retained execution stream in each qualification window returned zero candidates. [Raw-input hashes, bindings and chain records](qualification.json) · [Replay](qualify.py)

| Parent → child | UID-0 slurmstepd PID | Batch script PID | sbatch PID | Shared leaf cgroup |
|---|---:|---:|---:|---:|
| 16711 → 16712 | 238214 | 238235 | 238237 | 137753 |
| 16741 → 16742 | 245066 | 245087 | 245089 | 146600 |
| 16745 → 16746 | 247227 | 247248 | 247250 | 147242 |

In each parent stream, process record 4 witnesses the daemon forking the batch-script process. Successful-exec record 1 identifies the job-specific spool script and leaf. Process record 9 records the script forking the submitting process as UID 39200065. Successful-exec record 3 identifies sbatch and its leaf; its native stdout write supplies the child job ID. The root endpoint is witnessed by UID and kernel task name on the fork. The replay makes no claim to a separate daemon-executable measurement.

## Release and regression

Worker attribution requires all four checks and exactly one credited parent call. A broken or ended lifetime, SSH ancestry, another privileged process, a mismatched leaf, missing scheduler lifetime, a capture gap that prevents unique E1 binding, or an observed outside launcher overlapping the allocation can leave call attribution unknown. The veto conservatively considers any observed outside srun, salloc or sattach that could overlap, even when its destination is unclear. Its coverage is bounded by the retained streams. The rule applies to batch and numbered steps. [Guard](../../../../src/ambit/isc_campaign_submission_guard.py) · [Negative and positive controls](../../../../tests/ambit/test_campaign_submission_guard.py)

The 25 historical scenarios produce **130 correct, zero wrong, 30 unknown**. Five S3 creating-call units formerly credited to the parent become unknown. The ten historical S3c continuations are all unknown. These results retain the original independent witnesses. Job 16760 still matches the accepted ten Q1/Q3 view judgments. [Historical replay](regression.log) · [Natural job](natural.json) · [Tests](tests.log) · [Freeze](reader-freeze.json)

## Reruns after the campaign

Run 15 fresh F2.4 assignments following completion of the campaign. Preserve the historical runs and use fresh identifiers.

| Cohort | Assignments | Submission and placement |
|---|---:|---|
| S3 | 5 | Reproduce the original parent workload, in-allocation launcher, dependency-bearing continuation and restart-file handoff. |
| S3c original | 5 | Submit the continuation with plain sbatch at the end of the parent batch script. |
| S3c co-located | 5 | Use the same plain continuation with a separate call's overlapping job on the submitting node. |

Use the pinned F2.4 observer and this reader. Before each block, verify partition placement and spool reserve. Retain the independent call witness, scheduler lifetime and submit records, native exec/stdout, fork ancestry and UID, script and submitter leaf IDs, outside launcher streams, archive closure, and restart write/read records. Score the continuation creating-call Q3 for all views against the independent witness. Retain unknown, wrong and failed runs with the specific missing or conflicting record. Report the two S3c sets separately from the original 25-scenario table. No rerun was scheduled or launched as part of this freeze.
