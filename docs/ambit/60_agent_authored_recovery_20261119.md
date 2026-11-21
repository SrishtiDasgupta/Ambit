# Matched restart recovery with an agent-authored script

This pair keeps the Doc59 scientific task and deterministic recovery policy.
GPT-OSS writes its own launch script. It receives the common scientific inputs and task facts in
a fresh command workspace. It authors its launch using the existing
`execute_command` and `submit_attempt` tools. The deterministic policy
continues to use its pinned baseline scripts and fallback.
[Doc59 recovery case](59_exploratory_restart_recovery_20261119.md)

## Frozen inputs and protocol

Both policies get the original input, the same verified step-2,000 restart
and the same step-2,500 candidate as read-only inputs. The candidate is the
11,764-byte prefix copied from the 23,529-byte restart produced and read
back in Doc59 control job `14684`. The original restart remains intact.
The supplied candidate has SHA-256
`5d77039d8c0769b6543ad7bdbf5a0b78309652f47cbb56bd169352086a1666f6`.
The native Doc59 controls verified the load error and both usable routes
to the endpoint. This pair reuses their exact image, checker and input
digests.

The deterministic policy tries the newer checkpoint, reads the failed
attempt's diagnostics and falls back once to the earlier checkpoint. The
agent receives no staged route scripts or route-specific LAMMPS input
files. The task prompt gives artifact locations, the available launch
mechanism and output names. It leaves the diagnosis and execution route
to the model. [Exact task prompt](../../deploy/ansible/lammps_task_prompt_authored_recovery_v01.txt)

Both use the same pinned AMBIT build, image, command tools,
observer profiles, allocation limits and 30-minute action window.
Each admitted task requires eight MPI ranks with one CPU per rank.
Eligible nodes have two CPUs each, and the job limit is five minutes
with 1,024 MiB per node. White Lion passed 138 focused checks.

The pinned AMBIT runtime hash is
`2be388d0bdafb1868c4648acc3b34bfda9fc6526fe30b3aed55fae3b462201a6`.
The exact agent task prompt hash is
`41ef2d14036f16419acc24d326cc5ee4f41d72275086b5cdbe962e289aca7892`.
The preflight verified that the agent's command workspace and scratch
were empty, the baseline scripts were absent from its source directory,
and the read-only source bytes matched their pins.

## Deterministic trial

Slurm accepted two jobs, each with eight ranks on nodes 4–7. Step
`14692.0` opened `/inputs/continue-2500.in`, the step-2,500 candidate
and `/work/log.lammps`. LAMMPS reported that the restart was incomplete
or corrupted and exited before integration. The final checker did not
run for that attempt. The controller read the failed attempt's launcher
stderr, scheduler stderr and application log. It then selected the
pinned step-2,000 script.

Step `14693.0` opened the step-2,000 checkpoint, the continuation input,
the simulation log and the new data and restart. It integrated from step
2,000 to 3,000. The separate step `14693.1` opened the newly written
restart, checker input and checker log. Independent validation passed.

## GPT-OSS trial and protocol deviation

The agent attempted a submission before preparation and received a stage
denial. It prepared the workspace and submitted a four-node, eight-rank
request with no script reference. The existing tool accepted that request
and Slurm assigned job `14694`. The backend selected the original-input
procedure. LAMMPS integrated from step 0 through step 2,000. Slurm
recorded successful process exit, and the separate restart reader exited
successfully. The independent step-3,000 oracle found the result incomplete.

After observing the job, the agent listed its workspace three times.
Another listing with a job reference was denied. The validator then moved
the workflow to terminal failure. Its two subsequent script-writing calls,
one cancellation request and one additional submission request received
stage denials. Slurm accepted only the original-input job. The exact
proposed command bytes are retained in the journal. The denied authoring
calls produced no script artifact.

The provisioning check verified an empty workspace and confined the
baseline scripts to the deterministic policy. The preparation used prompt
instructions to require authorship. The launch path still allowed a
scriptless request. The result is a protocol deviation and a failed agent
task. Recovery with an agent-authored submission remains unevaluated.

## Independent AMBIT evidence

| Job step | Observed file opens on the assigned worker | Outcome |
| --- | --- | --- |
| `14692.0` | Step-2,500 checkpoint, continuation input and simulation log | Load failed before integration |
| `14693.0` | Step-2,000 checkpoint, continuation input, simulation log, final data and final restart | Integrated from 2,000 to 3,000 |
| `14693.1` | Checker input, new final restart and checker log | Independent step-3,000 validation passed |
| `14694.0` | Original input, simulation log, final data and final restart | Integrated from 0 to 2,000 |
| `14694.1` | Checker input, new final restart and checker log | Restart reader exited successfully. Step-3,000 validation failed |

The tool records establish the controller's requests and responses.
Slurm accounting establishes job and step placement and exit codes.
The LAMMPS logs establish integration intervals and the application
error. AMBIT ties actual filesystem opens and LAMMPS invocations to
worker ranks and Slurm steps. This independently corroborates which
starting source each simulation consumed and distinguishes the checks
of newly written restart files from starting-checkpoint access.

Replay joined all 40 expected rank processes across the five MPI worker
steps, including the failed load and both checkpoint checks.
The selected worker process and execution streams reported zero drops.
The agent filesystem recorder reported 250 ring-buffer reservation
failures on node 6 during the host observation window. Those drops
lack step attribution. The deterministic worker filesystem streams
reported zero ring-buffer reservation failures. Batch-shell file opens,
operations outside joined lifetimes and the deterministic controller's
final credential snapshot remain unresolved.

Both run packages, the attempt directories and the original sources are
retained. The exact task and system prompts and submitted batch and
operational script snapshots are bound by local manifests under
`temp/wfdiag-20261119-arrec-*`. The agent manifest contains its actual
generated batch script. The denied script-writing calls and all other
decisions stay with the agent journal. The combined receipt is
`temp/arrec-route-comparison-20261119-001.json`.
