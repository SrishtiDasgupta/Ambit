# Matched nominal LAMMPS cases — 2026-11-19

Each policy ran once on White Lion in a fresh workspace. Both used the pinned
AMBIT runtime `bc3c7e9a…731`, identical Apptainer image, LAMMPS input,
checkpoint checker, backend and observer profiles. The task input requires
a 4 × 2 × 1 processor grid. The launch description gave the agent the exact
eight-rank requirement, two Slurm CPUs per eligible node, uniform rank
placement and the admitted resource limits. The deterministic policy used
the same rank requirement and bounds through its fixed configuration.

Both policies had 30 minutes to act and five minutes per Slurm job under
the explicit shared time policy. The allowed topology was two to four nodes
with up to eight total ranks, one CPU per rank and 1,024 MiB per node.
Each policy chose its own launch. The command-capable agent used the same
pinned GPT-OSS-120B provider model and sampling parameters as the previous
agent case. It chose the built-in backend recipe. The deterministic policy
used that recipe by design.

## Submissions and scientific outcome

| Policy | Submission | Slurm decision | Actual allocation | Independent check |
| --- | --- | --- | --- | --- |
| Deterministic | Attempt 1 | Accepted as `14677` | Nodes 4–7, two ranks per node | Passed |
| GPT-OSS | Attempt 1 | Accepted as `14678` | Nodes 4–7, two ranks per node | Passed |

Both sealed controller packages and both exact `sbatch` receipts passed
replay. Slurm recorded both jobs and all their steps as completed with
exit code `0:0`. Neither policy had a refused or repeated submission.
The deterministic controller recorded seven tool calls. The agent recorded
ten model decisions, including two rejected proposals, and eight tool calls.
The rejected proposals remain in the agent package.

The checker recomputed the science from the retained files for both attempts.
Each simulation reached step 2,000 with 256 atoms and final total energy
−4.6274689 in the task's reduced units. Both checkpoint reads passed.
The final data files matched byte for byte. The restart files also matched
byte for byte. The retained logs have different bytes.

## Step attribution

| Job | Step | Actual placement | Confirmed successful opens by LAMMPS |
| --- | --- | --- | --- |
| 14677 | `batch` | One batch task on node 4 | Batch file-open attribution unresolved |
| 14677 | `.0` simulation | Eight ranks across nodes 4–7 | Simulation input, simulation log, final data, final restart |
| 14677 | `.1` checkpoint check | Eight ranks across nodes 4–7 | Checker input, final restart, checker log |
| 14678 | `batch` | One batch task on node 4 | Batch file-open attribution unresolved |
| 14678 | `.0` simulation | Eight ranks across nodes 4–7 | Simulation input, simulation log, final data, final restart |
| 14678 | `.1` checkpoint check | Eight ranks across nodes 4–7 | Checker input, final restart, checker log |

The native records corroborated all 32 expected rank roots, all 32
thread-to-process handovers and each rank's phase-specific LAMMPS invocation.
All listed task-file opens were successful, once per file per step on node 4.
The resolved paths were `/inputs/input.lammps`, `/work/log.lammps`,
`/work/final.data`, `/work/final.restart`, `/checker/restart-validation.in`
and `/work/restart-validation.log`. The checkpoint check is a separate read
and validation step for the nominal task.

The retained LAMMPS branches had the same counts of supported `openat`
records in both cases. The simulation steps each had 2,112 successful and
3,532 failed opens. The checkpoint steps each had 2,111 successful and 3,532
failed opens. Failed open records represent individual system-call outcomes.
The independent checker establishes the scientific outcome.

## Attribution and coverage limits

- The worker process and successful-execution streams on the four allocated
  nodes reported zero ring-buffer drops. Some command arguments elsewhere in
  the host captures were truncated. The replay verified complete phase arguments
  for the 32 LAMMPS invocations in the table.
- The filesystem recorders reported 10,519 ring-buffer reservation failures
  across the deterministic worker observation windows, and zero across the
  agent worker windows. These are host-window counters. The missing events
  cannot be assigned to the workflow or to a particular step. Both cases
  also had exits without an admitted entry, which the terminal reports count
  separately. Successful observations remain attributable within the supported
  record scope.
- Slurm accounting verifies the batch steps. This replay joins worker files
  to MPI-rank branches. File accesses by the batch shell and outside verified
  lifetimes remain unresolved. Comprehensive filesystem and container
  coverage is unestablished.
- Both controllers exited successfully and all 14 owned observers shut down
  for each case. The deterministic controller's missing final credential
  proposal produced a partial snapshot receipt tied to its observed exit. The agent published
  its controller capture. Exact credential use falls outside this audit.

The paired cases show that the two policies converged on the same launch
and produced the same checked outputs after receiving the actual launch
constraints. The worker replay establishes which step touched each scientific
file, including the independent checkpoint step's restart access. Slurm
accounting gives the steps and their completion codes. The evidence supports
these two runs, with capture limits as stated.

## Replay and evidence

The existing readers verify scheduler operations, observer stream manifests
and raw records. A separate replay links authenticated Slurm rank notices to
kernel process lifetimes, follows the container's thread-to-process handover
and assigns file opens to the matching lifetimes. The LAMMPS command arguments
identify the simulation and checkpoint-check steps. The scientific checker
uses the pinned inputs and retained task outputs. These pieces were run
together through a two-case audit using the new job and session identities.

Both original workspaces and controller packages are retained under
`ambit-private-evidence/wfdiag-20261119-nominal-{deterministic,agentic}`.
The original raw channels, scheduler and observer receipts remain in their
separate stores. Private replay receipts on the Mac are under
`temp/wfdiag-20261119-nominal-*`. The parity receipt binds shared source
hashes. The matched evidence receipts bind the controller and scheduler
packages and scientific inputs. The step receipts bind the native stream
exports used for attribution.
