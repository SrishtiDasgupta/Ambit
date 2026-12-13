# Launcher ownership diagnosis

The diagnosis used the sealed current-campaign archives and their operator catalogs before any reader edits. There were three affected LAMMPS steps. Their allocations already had unique login-side sbatch E1 bindings.

| Scheduler object | Launcher | PID / session | Host | Binding record | Rejected guard input |
|---|---|---:|---|---|---|
| 16874.0 | srun | 2122283 / 2122256 | white-lion-node1 | Step receipt received; one possible and one matching sender | FS record 1140, device 252:1 inode 588812 |
| 16875.0 | srun | 2125491 / 2125468 | white-lion-node1 | Step receipt received; one possible and one matching sender | FS record 340, device 252:1 inode 589007 |
| 16876.0 | srun | 2126277 / 2126254 | white-lion-node1 | Step receipt received; one possible and one matching sender | FS record 339, device 252:1 inode 589213 |
| 16877 | sbatch | 2246246 / 2246245 | white-lion-login | E1 observed the print of 16877, exec record 113; sbatch uses no launcher-receiver receipt | FS record 74456, device 0:50 inode 16807320 |

For each worker step, the sole unclassified open was a separate release copy of the AMBIT Slurm plug-in at `/opt/ambit/slurm-observer/<digest>/observer.so`. The catalog classified it as a verified site library and its ctime preceded the launch, but its resolved device/inode was absent from the pre-trial approved identities. The receiver accepted all three receipts. The offline ownership guard subsequently returned `unclassified-open`. Each generation had complete coverage and a recorded final exit.

For 16877 the open was the agent's batch script, `project/run_gr4j.sbatch`. The object had no classification in the retained catalog. No library was identified as outside the approved prefixes. The launcher had a final exit and complete coverage. The offline reader discarded the candidate after its guard failed and then emitted the secondary message “no native print of the job ID.” That message describes its filtered input. The original E1 stream contains the print. The stored job environment passed for all four jobs.

The initiating defect is in prospective guard-evidence provisioning and collection. The kernel captured the opens and identities; the required catalog evidence did not establish them under the frozen rule. The reader's failure to keep a partial result is a separate reporting issue. Pause before the next trial to qualify collection of the deployed plug-in identities and a contemporaneous, identity-bound classification of scripts. An offline path or suffix cannot supply the missing attestation. This analysis made no deployment or scheduler change.

[Per-generation evidence, receipt status, exact paths, process exits and guard ordinals](launcher-evidence.json)

[Original allocation, step and E1 guard decisions](frozen-decisions.json)
