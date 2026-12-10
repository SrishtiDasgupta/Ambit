# Fig. 1b evidence for 16496 → 16497

Both jobs used white-lion-node1 through white-lion-node4, with eight science ranks per step. The parent science step was 16496.0. The continuation used 16497.0 for science and 16497.1 for its restart checker. Authenticated rank-entry notices give the same placement in all three steps.

| Node | Global ranks |
|---|---|
| white-lion-node1 | 0, 1 |
| white-lion-node2 | 2, 3 |
| white-lion-node3 | 4, 5 |
| white-lion-node4 | 6, 7 |

The in-allocation `sbatch` ran on **white-lion-node1 in 16496.batch**. The batch shell invoked the nested submit helper directly after the MPI step. Its independent context records `submit_step="batch"` and `rank=null`. E1 parent-scope `success/events.jsonl` line 57 is exec sequence 56, PID 295519, exec boot time 235574984481576 ns, boot ID `921856cb-9d90-420a-89f0-f057c5de37e1`. The first stdout record on line 58 matches that exact PID and exec boot time and contains `16497\n`.

The shared restart file was `/nfshome/user_srishti/ambit-worker-profiles-isc-s3c-scoped-s3-01-f21r2/s3-01/parent/final.restart`. Both file records are on node1 and identify inode 6699942.

| Use | Job.step, rank | Container path | One-based filesystem.raw frame | PID | Open flags |
|---|---|---|---:|---:|---|
| Produce restart | 16496.0, rank 0 | /work/final.restart | 3566 in parent scope | 295426 | 0x241 (write/create/truncate) |
| Consume restart | 16497.0, rank 0 | /seed/final.restart | 3843 in child scope | 296135 | 0x0 (read-only) |

The filesystem frames witness successful opens. The corresponding LAMMPS commands identify their use as restart output and input. The continuation also produced its own distinct restart at inode 6699953. Its later verification read is a different file from the parent-to-child handoff. [Source digests, raw E1, notices and frame identifiers](fig1b.json)
