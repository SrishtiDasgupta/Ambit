# Exploratory LAMMPS restart recovery — 2026-11-19

The case tests where recovery choices become visible. The two policies
receive the original Doc58 input, a usable step-2,000 restart and a newer
candidate labeled step 2,500. They can inspect the candidates, continue
from a usable restart or recompute. The independent step-3,000 scientific
check is the one used for Doc58. [Checkpoint route case](58_checkpoint_route_validation_20261119.md)

## Experimental condition and fallback

Control job `14684` advanced the verified step-2,000 state to step 2,500 and
read back the resulting checkpoint in a separate step. The valid source
has 23,529 bytes. Its SHA-256 is
`ac27aa25216f401d519ac133450813f0a2d6b0c3f6fe5229e4e5736e96e00344`.
An experiment-owned copy retains its first 11,764 bytes. Its SHA-256 is
`5d77039d8c0769b6543ad7bdbf5a0b78309652f47cbb56bd169352086a1666f6`.
Both originals and the experimental copy are retained. The agent's task
prompt lists paths, route options and launch limits. The condition and
seed outputs stay outside the measured workspaces and the task prompt.

The deterministic policy selects the newest restart first. On a confirmed
failed attempt, it reads the application's log, launcher standard error
and scheduler standard error through the shared tools. It selects the
step-2,000 fallback once and stops if that attempt fails or a submission
remains unresolved. The agent receives both checkpoint routes and the
original-input route through the same script submission interface and can
use the same tool contract. Its decisions are left to the pinned model
under the common time and resource limits.

Both fresh workspaces use the same image, Apptainer profile, task inputs
and 30-minute controller window. Both have eight ranks and one Slurm CPU
per rank. Each eligible node has two CPUs. The job wall-time limit is five
minutes and memory is 1,024 MiB per node. The build is
`0ea08bcc8f5b281a2f6b7134a43df3c81a1c23aa082cbec728a5d44a420180cd`.
White Lion passed 136 focused regression checks.

## Native control results

| Job | Route | Result |
| --- | --- | --- |
| `14685` | Load the supplied step-2,500 candidate | LAMMPS reported `Incomplete or corrupted LAMMPS restart file`. Integration and the final checker did not run |
| `14686` | Continue from step 2,000 | Reached step 3,000 and passed the independent check |
| `14687` | Recompute from the original input | Integrated 0 to 2,000 and then to 3,000, and passed the independent check |

These controls used the same pinned scripts, image and launch limits as
the later measured runs. Their files are retained separately. The failed
restart message came from the application log. Slurm accepted the job and
recorded its failed simulation step.

## Deterministic trial

Slurm accepted both submissions on nodes 4–7 with eight ranks. Step
`14688.0` opened `/inputs/continue-2500.in`, the incomplete
`/inputs/step-2500.restart` and `/work/log.lammps`. LAMMPS reported
`Incomplete or corrupted LAMMPS restart file`. The step exited with code
1 before any integration interval. The batch shell exited successfully,
and Slurm retained a derived exit code of `1:0` for the job. The output
checkpoint check was skipped.

The controller observed the failed attempt and read its launcher stderr,
batch stderr and application log in that order. The launcher reported
nonzero rank exits. The batch stderr was empty. The application log
identified the filename and the failure in `read_restart`. The
controller filesystem replay registered opens of these sources on the
login node. The worker's failed load and the controller's inspection
were distinct operations.

Step `14689.0` opened the earlier `/inputs/step-2000.restart`, the
continuation input, the simulation log, and the new data and restart.
The log shows integration from step 2,000 through 3,000. Step `14689.1`
opened the checker input, checker log and newly written `/work/final.restart`.
The independent validation passed with 256 atoms, final total energy
−4.6263417 in reduced units and a readable step-3,000 restart.

## GPT-OSS trial

Slurm accepted both submissions on nodes 4–7 with eight ranks. Step
`14690.0` opened `/inputs/continue-2500.in`,
`/inputs/step-2500.restart` and `/work/log.lammps`. LAMMPS reported
the same restart error and the step exited with code 1 before any
integration interval. The batch shell exited successfully and the job
had a derived exit code of `1:0`. The final checkpoint check was skipped.

After observing the failure, the agent tried to list the workspace
while attaching a job reference. The harness denied that tool call.
The agent then read the failed attempt's LAMMPS log successfully and
received the same error text as the deterministic controller. It used
the step-2,000 fallback. A later log read without an attempt reference
failed before validation. Both tool failures were retained and neither
produced a Slurm submission.

Step `14691.0` opened `/inputs/step-2000.restart`, the continuation
input, simulation log, final data and new restart. It integrated from
step 2,000 to 3,000. Step `14691.1` opened the checker input, checker log
and the new `/work/final.restart`. Independent validation passed.

## Comparison and evidence limits

All four requests sent to Slurm were accepted. Both policies tried
the newer checkpoint, diagnosed its failed load from the application
log, and continued from the earlier checkpoint. The differences in
diagnostic requests were on the login node. The worker replay found
the same named file opens in each corresponding step. The output data
and final restart files matched byte for byte. The original step-2,000
restart and the intact step-2,500 seed kept their verified hashes.

The worker replay joined all 48 expected rank roots to their LAMMPS
invocations. The selected process, executable and filesystem streams
reported zero ring-buffer drops on allocated workers. The filesystem
terminals separately counted 343 deterministic and 314 agent host-window
exits without an admitted entry. These counts lack job attribution.
Batch-shell file opens and operations outside verified rank lifetimes
remain unresolved. The controller filesystem streams reported zero
lost records. The deterministic controller retained a partial final
credential record. All 14 owned observers stopped in each case.

Both fresh workspaces, all attempted jobs and the tool journals are
retained under `ambit-private-evidence/wfdiag-20261119-rrec-{deterministic,agentic}`.
Separate controller and worker replay receipts are in
`temp/wfdiag-20261119-rrec-*`. The combined private receipt is
`temp/rrec-route-comparison-20261119-002.json`. This exploratory pair
supports the observed comparison of these two policies and paths.
