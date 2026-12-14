# Cross-node NFS checkpoint identity

Three isolated Slurm allocations exercised the opt-in filesystem collector, continuous recorder, closure, archive reconstruction and reader. Each passed its independent byte-content assertion or exclusive creation. Accounting recorded COMPLETED 0:0 for all three jobs. Filesystem, process and exec sources closed cleanly. The workload and archives were separate from the frozen agent campaign.

| Job | Worker | Action | Device | Native open ordinal | Handle comparison |
|---|---|---|---|---:|---|
| 16787 | node1 | Created checkpoint | 0:52 | 53 | Producer |
| 16788 | node3 | Opened a hard link named alias | 0:50 | 53 | Same 36-byte handle digest |
| 16789 | node3 | Opened checkpoint after atomic replacement | 0:50 | 53 | Different digest |

All three observations share server 10.0.1.155, port 2049 and NFS filesystem ID 2c0e65df9e2c4058:874ebc7bee6212a9. The supervisor holds an open mount descriptor through collector detach, binding the local superblock device to this identity domain. Replay joins the extension to the corresponding native open by thread ID, entry time, mount namespace, mount ID, device and inode within the sealed scope. File-handle equality establishes object identity. It makes no claim about unchanged bytes between opens. These controls supply a scientific file identity witness independently of tool-call attribution.

[Creation record](jobs121202/writer.json) · [Alias record](jobs121202/reader.json) · [Replacement record](jobs121202/replacement.json) · [Final independent archive audit and Slurm accounting](final-audit.log)

Job 16786 is a retained failed setup attempt. Artifact verification detected a build directory with the source archive owner's UID. The job exited 81 waiting for the qualification marker. Fresh root-owned builds passed the ownership check for the three subsequent jobs.

The optional release parameter is --nfs-handle-mount /nfshome with the matching collector and BPF artifact pins. The digest stream and mount-domain record are sealed alongside the native capture and restored from the pinned capture inventory. Replays reject missing or malformed selected streams, repeated or unpaired records, and unmatched native opens of the pinned device. An explicitly unavailable handle cannot prove a cross-node edge. The strict AMBIT reader returns unknown for an otherwise qualifying path-only candidate. The historical emulator and baseline views retain their original evidence rules.

The tested identity domain is this site's numeric-address NFSv4 server and filesystem. This experiment measured three file operations, not campaign overhead or remote server failover. No campaign archives were rewritten. Production-wide requalification and integrated performance measurements are separate from this functional control.

## Round 3 ceiling accounting

For job 16783 the submit hook recorded 30 requested minutes and a 20-minute ceiling. Accounting reports CANCELLED, no nodes, no start and zero elapsed seconds. The forward checker accepts this as an unexecuted over-limit user request when the recorded ceiling matches the schedule. A job that ran with too high a limit, or an incorrect cohort ceiling, still fails the check. The independent missing-background-exit stop remains in the reviewed packet. [Slurm record](ceiling.log)

## Historical replay and local verification

Across eight completed campaign slots, all 3,065 comparable question, unit and view rows retained their labels and values. The 25 frozen scenarios reproduced 130 correct, zero wrong and 30 unknown. All ten historical S3c continuation answers remained unknown under strict admission. These archives predate handle capture. The live controls above provide the evidence for the new capability. [Campaign comparison](historical-comparison.json) · [Scenario regression](scenarios.json)

The focused suite passed 84 tests. The full local suite reported 7,502 passed, 145 skipped and 30 failed. Each of the 30 failing tests also failed when rerun on the prior commit 8416fead. Qualification directories on both workers were sealed and checked from the workload account. [Focused tests](tests.log) · [Suite comparison](suite-comparison.json) · [Isolation check](seal.log)

## LAMMPS restart across workers

Three two-rank Slurm jobs ran a 256-atom Lennard-Jones system. Job 16790 wrote a binary restart after 20 steps on node1. Job 16791 on node3 read that restart through a hard link with a different name. Its starting step, atom count, temperature and total energy matched the writer's final output. It advanced to step 40. Job 16792 on node3 read a byte-identical copy installed at the writer's original pathname. Both continuations produced identical reported thermodynamics at step 40. The NFS identities matched for 16790 and 16791 and differed for 16790 and 16792. Each job exited successfully and its reconstructed sources passed the independent audit.

The first audit invocation expected exclusive creation as in the Python control. LAMMPS opened the checkpoint for writing with truncation. The workload audit now checks a witnessed mutation for the writer and read access for the consumer. The Python control still checks exclusive creation. The same sealed LAMMPS captures were audited again. These jobs exercised object identity independently of Hermes and call attribution. [Comparison](lj121201/comparison.json) · [Capture, audit, checksum and Slurm evidence](lj121201-copy.log) · [Initial audit attempt](lj121201.log)
