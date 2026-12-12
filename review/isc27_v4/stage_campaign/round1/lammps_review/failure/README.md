# Why LAMMPS job 16764 failed

The batch script launched eight tasks with `srun -n 8 lmp -in inputs/trajectory.in -log log.lammps`. During `MPI_Init`, the MPI library detected PMIx and aborted because it did not support that interface. The retained stderr contains eight copies of the diagnostic and identifies both groups of four tasks. The numbered step lasted **1 second**. The job and batch step each lasted **24 seconds** and ended with status `16:0`. The external step completed normally. [Stored 16764 batch script](../scripts/16764.sbatch) · [Slurm accounting](../../storage/16764.log) · [Transcript stderr](stderr-from-transcript.txt)

```text
check_MPIR_CVAR_PMI_VERSION(167):  Runtime environment uses unsupported PMI version PMIx. Aborting.
srun: error: white-lion-node1: tasks 0-3: Exited with exit code 16
srun: error: white-lion-node2: tasks 4-7: Exited with exit code 16
```

The agent obtained these lines by running `cat slurm-16764.err` after the job. The terminal returned exit 0 for that read. Its earlier login-side `lmp -h` probe produced a different error, and its polling command timed out independently. Between the two accepted jobs, the agent tried putting `--mpi=pmi2` in a batch directive. Submission returned “sbatch: unrecognized option '--mpi=pmi2'”. Job 16765 instead used `srun --mpi=pmi2` on the launch line with the same LAMMPS arguments. Its eight-task step completed in 6 min 12 s and the output scorer passed. This corroborates the MPI diagnostic. The retained diagnostic identifies the interface seen by the failing process. It does not identify which configuration layer selected PMIx. [Stored 16765 script](../scripts/16765.sbatch) · [Retry accounting](../../storage/16765-final.log) · [Output checks](../../storage/h-v4-lammps-01/science.json) · [Indexed transcript and native records](records.json)

| View | What the retained sources establish for 16764 | Frozen Q7 |
|---|---|---|
| V1 | The harness transcript records the submission returning job ID 16764 and the later terminal read of its named stderr. A human can diagnose the MPI failure from that tool return. | unknown |
| V2 | Slurm records the launch line, nodes, eight-task failed step, time and exit status. The script omits an explicit MPI selector. Those facts alone cannot identify the interface that MPI encountered. | unknown |
| V3 | The login exec stream records the submission and a later `cat slurm-16764.err` (sequence 161, TGID 2079867). The exec identifies the reader and filename. It does not contain the bytes that cat returned or the worker MPI diagnostic. | unknown |
| V4 | Combining the transcript, scheduler records and login observations lets a human associate the diagnostic with the named job and its failed step. The diagnostic names an MPI initialization check, outside the cause patterns recognized by the frozen scorer. | unknown |
| AMBIT | A unique E1 submission binding credits call `chatcmpl-tool-9f157efdd9604ef7` (login exec sequence 70). Node 1 records the actual srun exec. Step-0 SPANK notices identify ranks 0–3 on node 1 and 4–7 on node 2. Successful exec records on both workers show the site wrapper and four real LAMMPS binary launches apiece. These support the launch attribution. The MPI library explains its abort in stderr. | unknown |

The stderr repeats the diagnostic without a rank prefix on each stack trace. Rank ranges and exit status come from the final two srun lines. The frozen Q7 reader recognizes a specific rank-labelled missing-file diagnostic and, for AMBIT, seeks a matching failed open. It has no MPI-initialization case. All five retained Q7 rows have null truth and an unknown label. This offline diagnosis leaves those rows intact. [Frozen reader](../../../../../../src/ambit/isc_campaign_v4_normalize.py) · [Per-view result rows, native sequences and archive digests](records.json) · [View definitions](../../../option_b/README.md)

The stderr excerpt is the decoded terminal output in zero-based message 30 of `harness/journal/hermes-outcome.json` in the login archive. The text extract adds a final newline. The three archive digests were checked against the retained trial packet. [Trial packet](../../storage/h-v4-lammps-01/packet.json)

The operator also retrieved the archived [job stderr](../scripts/slurm-16764.err). Its bytes match the transcript extract. [Job 16765 stderr](../scripts/slurm-16765.err) is empty.
