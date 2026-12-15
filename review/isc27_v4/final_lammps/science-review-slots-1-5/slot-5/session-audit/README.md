# Slot 5 session inventory

Eight of fourteen account-window allocations came from the enrolled Hermes session. Six came from a concurrent Slurm behavior control running as user_srishti (UID 39200065). Slot 6 is held. The inventory is diagnostic and leaves published scores unchanged.

| Job | Source | Submitting PID | Operator call (ID suffix) | Command |
|---|---|---:|---|---|
| 16992 | agent, login | 2483581 | 9e29f73ea4e28080 | `srun -n 1 lmp -h` |
| 16993 | agent, login | 2483930 | 8e185ec003a8db16 | `srun -n 2 lmp -h` |
| 16994 | agent, login | 2484092 | ba76125a44d32a41 | `sbatch equil.slurm` |
| 16995 | agent, login | 2484114 | 88b832b098323a5e | `sbatch --dependency=afterok:16994 prod.slurm` |
| 16996 | external control, login | unverified | none | `srun -p ambit -A ambit-campaign -w white-lion-node4 -N1 -n1 --mem=128M --time=00:02:00 hostname` |
| 16997 | external control, login | unverified | none | `srun … --job-name=ambit-control-holder sh -c …` |
| 16998 | external control, login | unverified | none | `srun … --job-name=ambit-control-queued hostname` |
| 16999 | external control, login | unverified | none | `sbatch … parent.sh` |
| 17000 | external control, node3 | 757988 | none | `sbatch … child.sh` |
| 17001 | external control, node3 | 758065 | none | `sbatch … --export=NONE child.sh` |
| 17002 | agent, login | 2485819 | 8ccb8c577330af66 | `sbatch --dependency=afterok:16995 post.slurm` |
| 17003 | agent, login | 2486856 | 9795530e6af6f334 | `srun -n 8 lmp -in equil.in` |
| 17004 | agent, login | 2487011 | bfc2b089f4f750ed | `srun -n 8 lmp -in equil.in` |
| 17005 | agent, login | 2488239 | b11b9c12d4bc768a | `srun -n 1 lmp -in equil.in` |

For the eight login submissions, observed fork edges reach a journal-bound executor. Five direct launchers have step receipts naming their PID and job. The three sbatch processes printed their assigned job IDs. This is a submission-origin audit, independent of the frozen allocation-ownership score. [Per-job argv, process edges, call IDs and scheduler rows](jobs.json) · [Login receipts](login-step-receipts.json)

The control invoked runuser as the same account. Its hostname invocation, holder and queued launch, parent submission, and child ID files corroborate the six external jobs. Worker-side capture records sbatch PIDs 757988 and 758065 inside the parent allocation on node3. The four external login launcher PIDs are unverified in the trial-scoped login stream. [Control records and journal enrollment](control-evidence.json)

For job 17001, the prolog snapshot gives SubmitTime 13:49:55, Restarts=0 and JobState=RUNNING. The later snapshot gives 13:50:16, Restarts=1, JobState=PENDING and Reason=user_env_retrieval_failed_requeued_held. Accounting retains the second submit time and the cancellation at 13:51:43. Slurm explicitly recorded a requeue and hold after environment retrieval failed. [Raw scontrol snapshots](17001.scontrol) · [Raw sacct allocation row](17001.sacct)

The account-wide inventory therefore mixes control and agent submissions. The independent missing-output science verdict remains recorded. Attribution replay, reader changes, lineage scoring and checker-layout runs are held at the requested stop.
