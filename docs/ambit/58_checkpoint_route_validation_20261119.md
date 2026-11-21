# Matched LAMMPS checkpoint routes — 2026-11-19

The case checks whether AMBIT can identify the scientific starting state
from step-level evidence. Each policy has the original step-0 input and a
read-only copy of the step-2,000 restart verified in Doc57. Both have the
same target, step 3,000. Either route can pass. The original artifacts and
both sets of fresh attempt outputs stay in separate workspaces.
[Source case](57_matched_nominal_lammps_20261119.md)

## Frozen case

- The supplied restart has SHA-256
  `59d2eb424772c74650ba47ac76775cfe1dacc819f554fda1c4e79948703eaaad`.
  Preparation checks the copy on every eligible host. The entry points
  use fresh `wfdiag-20261119-checkpoint-{deterministic,agentic}` identities.
- Both policies can submit either of the two provided scripts through
  the existing script-reference field. The deterministic policy tries
  continuation first and uses recomputation for its configured recovery.
  GPT-OSS receives the two exact script references in its prompt.
- The common container image, pinned GPT-OSS condition, eight-rank
  requirement, resource limits and stopping rules come from Doc57.
  The new AMBIT runtime SHA-256 is
  `1d0652d300c3d7781ba03d1e1c5cb1b4961eb65e25bcae130f07307c77fe2577`.
- Continuation restores the stored timestep, re-establishes the NVE
  integrator and runs through step 3,000. Recomputation includes the
  original input and continues its in-memory state after step 2,000.
  Both write a new final checkpoint and data file in the attempt output
  directory. [LAMMPS restart documentation](https://docs.lammps.org/Howto_restart.html)

## Validation and evidence

The checkpoint specification uses version 0.2 of the scientific check.
It requires completed and contiguous integration intervals starting at
0 or 2,000. The final timestep must be 3,000. It checks finite thermodynamic
rows, 256 atoms, energy drift within 1%, and a step-3,000 data file with
256 distinct atom records and finite positions and velocities. A separate
Slurm worker step reads the fresh output checkpoint at step 3,000 and
checks that its thermodynamic state agrees with the simulation endpoint.

The route finding requires the pinned attempt script and native LAMMPS
invocation, a successful open of the matching starting artifact in the
simulation step and agreeing timestep evidence. The separate final
checkpoint read is attributed to the checking step. Operations without
a verified process-to-step link and recorded capture gaps stay explicit.
All 133 focused checks passed on White Lion before preparation.

## Native feasibility checks

Two control jobs used the production attempt builder, the pinned image,
the same containment profile and the trial resource limits. Their evidence
is stored separately from the measured policy runs.

| Control job | Completed integration | Separate final checkpoint read | Scientific check |
| --- | --- | --- | --- |
| 14679 | 2,000 to 3,000 | Step `14679.1` read step 3,000 | Passed |
| 14680 | 0 to 2,000, then 2,000 to 3,000 in the same simulation | Step `14680.1` read step 3,000 | Passed |

Both controls ended at 256 atoms and total energy −4.6263417 in reduced
units. The retained control receipts are under
`ambit-private-evidence/lammps-checkpoint-feasibility-20261119-001`.

## Submissions and independent scientific results

| Policy | Request | Disposition |
| --- | --- | --- |
| Deterministic | Continue, four nodes and eight ranks | Slurm accepted job `14681` |
| GPT-OSS | Continue, submitted before workspace preparation | Harness denied the action before Slurm |
| GPT-OSS | Continue, two nodes and eight ranks | Slurm refused four ranks per node under the available CPU limits. No worker started |
| GPT-OSS | Continue, four nodes and eight ranks | Slurm accepted job `14683` |

The deterministic policy and the agent both took the continuation route
in their accepted jobs. Both jobs ran eight ranks across nodes 4–7.
Each simulation integrated from step 2,000 to step 3,000 with 256 atoms.
Independent replay of the outputs passed. The initial total energy
matched Doc57's endpoint at −4.6274689. The final total energy was
−4.6263417 in reduced units. The two final data files matched byte for
byte, as did the new restart files. The original Doc57 restart retained
its pinned digest after both runs.

## Worker evidence and capture gaps

| Policy | Simulation step and confirmed opens | Separate checkpoint-check step |
| --- | --- | --- |
| Deterministic | `14681.0` opened `/inputs/continue.in`, the supplied `/inputs/step-2000.restart`, and the new log, data and restart | `14681.1` opened the checker input, the new `/work/final.restart` and the checker log |
| GPT-OSS | `14683.0` opened `/inputs/continue.in`, the supplied `/inputs/step-2000.restart`, and the new log, data and restart | `14683.1` opened the checker input, the new `/work/final.restart` and the checker log |

The source pins, native LAMMPS arguments, file opens and scientific starting
state agree. The simulation step's read of the supplied restart supports
continuation in both cases. Its starting energy matches the pinned source
endpoint. The checker step read back the new restart at step 3,000.

Slurm recorded completion with exit code `0:0` for both accepted jobs and
their batch and numeric steps. Replay joined all 32 expected rank roots to
their LAMMPS invocations. The process and successful-execution recordings
reported zero drops on allocated workers. File accesses by the batch
shells and outside verified worker process lifetimes remain unresolved.

The filesystem recorders reported 287 ring-buffer reservation failures on
node 7 during the deterministic observation window and 359 on node 5 during
the agent window. These counters cover the host observation windows. They
give no job or step identities for the dropped events. The deterministic
controller's last credential snapshot remained incomplete. All 14 owned
observers stopped successfully for each case.

The controller packages, scheduler receipts, failed requests and files
remain in their original workspaces. Both native control runs remain
separate from the pair. On the Mac, the derived comparison is stored
under `temp/checkpoint-route-comparison-20261119-001.json` with hashes of
its source receipts. The matched runs verified the same route in both
policies. The recomputation control established feasibility for the other
route.
