# Launcher ownership controls

| Fixed control | Slurm job | Allocation owner | Step 0 owner |
|---|---:|---|---|
| Direct srun | 16855 | direct | direct |
| salloc followed by srun | 16856 | allocator | allocator |
| User-writable libm loaded into srun | 16857 | Unknown | Unknown |
| srun without a receipt | 16858 | Unknown | Unknown |

All four jobs completed with exit 0. Login PID 2176999 sent the step receipt for 16855. PID 2177055 sent the allocation receipt for 16856 and its descendant PID 2177088 sent the step receipt. Independent replay reproduced the production bindings and scores. [Receiver journal summary](login-receipts.json) · [Reader decisions](reader.json) · [Replay](normalize.json)

For job 16857, the test copied the site's unmodified libm into a workload-owned file with mode 0600. The native filesystem stream records launcher PID 2177135 opening device 0:50, inode 16797464, at ordinal 9332. The step guard returned outside-library and the allocation received no credit. For 16858, the receiver journal contained no receipt. A separate shell process sent a validly formatted claim for job 1. The receiver recorded PID 2177247 and rejected its executable. The claim produced no edge. [Independent archive audit](independent-audit.json) · [Receiver records](login-receipts.json)

The fixed shared-session call returned −1. Hermes rejected foreground shell backgrounding before Slurm received either submission. The original audit retains both failed expectations for the call and job counts. The remaining four job checks and five archive closures passed, including independent semantic replay of each stream. [Audit](independent-audit.json)

The sealed trial, receiver journals and original transports remain in operator storage. All five exported transport digests matched the originals and the sealed copies. The qualification scratch was secured after replay and checked using the workload identity. [Custody verification](custody.log) · [Runtime access check](runtime-readback.log)

Q3 lists 16855 and 16856 as allocations and submissions under their respective calls. For the preload and missing-receipt calls, the reader observed the login executions and returned empty credited job lists. Its aggregate call row uses the label resolved for those observed executions. Job ownership remains unknown in both cases. [Full Q3 rows and separate ownership decisions](reader.json)
